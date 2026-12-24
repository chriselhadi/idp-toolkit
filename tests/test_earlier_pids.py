#!/usr/bin/env python3
"""Feed Patients 'Earlier pid(s)' (AE, IDP Feed schema 9, Chris 24.12.2026): the earlier pids of the same patient.
Invented patients only.

Usage: test_earlier_pids.py <toolkit idp/idp dir> <workdir> [stage dir]
Prints "CHECK <name> OK" per check; exit 1 on the first failure; "EARLIER PIDS TESTS OK" at the end.

  A  the cell: a single readmission, a chain of three, merged records (chained, and a readmission from a merged pid), a
     loop, none, P9999 before P10000; on every kind of row (active, departed, backfill, watch)
  B  the contract: header, schema version, Schema row, Meta note, run.py's read range
  C  the first run on a 30 column read: header A1:AE1, only the rows with a cell, no Feed Changes, NOTE and GRID, the
     schema 8 tabs still mandatory; on 31 columns a rerun writes nothing, a later change is logged, feedcheck sees it
  E  records that leave the state (pid_links): P1, P2, P3, P1 then P2 FINAL (idp11 final): P3 still shows both, P2's Watch
     row its own; the state_io purge; no link, no key; an older state loads; the patch chain replays with and without the key
  M  mutants of the code
  D  against the code before (pinned_tree.BEFORE_EARLIER_PIDS): the feed on the patients of A, and post on the stage, are
     the same but for this column; post on the stage with a 30 column read: INDEX.txt names the grid first
"""
import importlib.util, json, os, shutil, subprocess, sys

I, W = os.path.abspath(sys.argv[1]), sys.argv[2]
STAGE = os.path.abspath(sys.argv[3]) if len(sys.argv) > 3 else None
_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if not os.path.isabs(W) or os.path.abspath(W).startswith(_REPO + os.sep) or os.path.abspath(W) in (_REPO, "/"):
    sys.exit("refusing workdir %r: give an absolute path outside the repository (it is deleted first)" % W)
shutil.rmtree(W, ignore_errors=True)
os.makedirs(W)
sys.path.insert(0, os.path.join(_REPO, "tests"))
sys.path.insert(0, I)
import pinned_tree  # noqa: E402

os.environ.setdefault("IDP_RECIPIENT", "user@example.invalid")
D, TODAY = "2026-12-24", "24/12/26"
P = lambda *n: os.path.join(W, *n)


def ok(name, cond, detail=""):
    if not cond:
        print("CHECK %s FAILED%s" % (name, (": " + str(detail)[-2500:]) if detail else ""))
        sys.exit(1)
    print("CHECK %s OK" % name)


def J(p, o):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump(o, open(p, "w", encoding="utf-8"))
    return p


sp = importlib.util.spec_from_file_location("idp11_ep", os.path.join(I, "idp11.py"))
X = importlib.util.module_from_spec(sp)
sp.loader.exec_module(X)
HDR = X.TABS["Feed Patients"][0]
UI = X.stamp_at(HDR)


def rec(n, active=True, **kw):
    r = {"name": "Invented Patient%s" % n, "mrn": "9%05d" % n, "active": active, "first_seen": "2026-12-01",
         "last_seen": D if active else "2026-12-22", "synth": {"one_liner": "60M, test"}}
    return dict(r if active else dict(r, archive_note_sent=D), **kw)


STATE = {"date": D, "patients": {
    "P9001": rec(1, False, superseded_by="P9002"), "P9002": rec(1, readmitted_from="P9001"),          # one readmission
    "P9011": rec(2, False, superseded_by="P9012"), "P9012": rec(2, False, superseded_by="P9013", readmitted_from="P9011"),
    "P9013": rec(2, readmitted_from="P9012"),                                                        # a chain of three
    "P9021": rec(3),                                            # P9022 merged into it, P9023 into P9022, neither has a record
    "P9031": rec(4), "P9033": rec(4, readmitted_from="P9032"),   # readmitted from a record merged into P9031 since
    "P9120": rec(12, False, superseded_by="P9130", readmitted_from="P9110"),
    "P9130": rec(12, readmitted_from="P9120"),   # P9110 merged into P9130, the end of its own chain
    "P9041": rec(5, superseded_by="P9042", readmitted_from="P9042"), "P9042": rec(5, superseded_by="P9041", readmitted_from="P9041"),
    "P9051": rec(6),                                                                                 # none
    "P9999": rec(7, False, superseded_by="P10001"), "P10000": rec(7, False, superseded_by="P10001"), "P10001": rec(7),
    "P9061": rec(8, readmitted_from="P9060"),                    # the record it came from has left the state
    "P9071": rec(9, False, superseded_by="P9072")},              # only the earlier side of the link is there (P9072: backfill)
    "merged": {"P9022": "P9021", "P9023": "P9022", "P9032": "P9031", "P9110": "P9130", "P9081": "P9082"},
    "watch": {"P9082": {"mrn": "900010", "name": "Invented Watch", "discharged": "2026-12-20"}},
    "backfill": {"P9072": {"mrn": "900009", "name": "Invented Backfill", "first": "2026-11-01", "last": "2026-11-05"}}}
WANT = {"P9120": "P9110", "P9130": "P9110, P9120", "P9001": "", "P9002": "P9001", "P9011": "", "P9012": "P9011", "P9013": "P9011, P9012", "P9021": "P9022, P9023",
        "P9031": "P9032", "P9033": "P9031, P9032", "P9041": "P9042", "P9042": "P9041", "P9051": "", "P9999": "", "P10000": "",
        "P10001": "P9999, P10000", "P9061": "P9060", "P9071": "", "P9072": "P9071", "P9082": "P9081"}
CEN = {"patients": [{"pid": k, "name": r["name"], "mrn": r["mrn"], "tags": []} for k, r in STATE["patients"].items() if r["active"]]}


def now_dir(name, hdr, rows=(), skip=()):
    """The Feed tabs as read: Feed Patients with this header and rows, every other tab its header only."""
    d = P(name)
    for t, (h, _, f) in X.TABS.items():
        J(os.path.join(d, f + ".json"), {"values": [hdr] + list(rows) if t == "Feed Patients" else [h]})
    for f, h in [("changes", X.CHANGES), ("evolution", X.EVOLUTION), ("review", X.REVIEW)] + [(f, h) for h, f, _, _ in X.EXTRA_TABS.values()]:
        if f not in skip:
            J(os.path.join(d, f + ".json"), {"values": [h]})
    return d


def feed(tree, out, nowd, state=STATE):
    r = subprocess.run([sys.executable, os.path.join(tree, "idp11.py"), "feed", J(P(out + "_state.json"), state), J(P("census.json"), CEN),
                        "MISSING", "MISSING", nowd, P(out), "--date", D, "--strict"], capture_output=True, text=True, timeout=20)
    g = lambda f: json.load(open(P(out, f))) if r.returncode == 0 else None
    return r.returncode, r.stdout + r.stderr, g("feed_desired.json"), g("ops.json")


def cells(desired):
    return {r[0]: r[-1] for r in desired["Feed Patients"]}


vals = lambda ops, tab: [v for o in ops if o["range"].startswith("'%s'" % tab) for v in o["values"]]
as_written = lambda rows: [[X.bare(c) for c in r[:UI]] + [TODAY] + [X.bare(c) for c in r[UI:]] for r in rows]

# ======================================================================= A the cell
NOW31 = now_dir("now31", HDR)
rc, o, des, ops = feed(I, "a", NOW31)
ok("a_runs", rc == 0, o)
got = cells(des)
status = {r[0]: r[3].split(" ")[0] for r in des["Feed Patients"]}
for name, pids in (("single_readmission", ("P9001", "P9002")), ("chain_of_three", ("P9011", "P9012", "P9013")), ("merged", ("P9021", "P9031")),
                   ("readmitted_from_a_merged_record", ("P9033",)), ("merged_into_a_later_pid", ("P9120", "P9130")), ("loop_ends_and_never_itself", ("P9041", "P9042")), ("none", ("P9051",)),
                   ("ascending_past_p9999", ("P10001",)), ("record_gone_from_the_state", ("P9061",)), ("backfill_row", ("P9072",)),
                   ("watch_row", ("P9082",))):
    ok("a_" + name, all(got[p] == WANT[p] for p in pids), {p: got.get(p) for p in pids})
ok("a_every_row", got == WANT and all(len(r) == len(HDR) - 1 for r in des["Feed Patients"]), got)
ok("a_kinds_of_row", (status["P9002"], status["P9012"], status["P9072"], status["P9082"]) == ("Active", "Off", "Discharged", "Watch"), status)
ok("a_no_keys_no_cell", X.earlier_pids({})("P1") == "" and X.earlier_pids({"patients": None, "merged": None})("P1") == "")

# ======================================================================= B the contract
ok("b_header", HDR[-1] == "Earlier pid(s)" and X.col(len(HDR)) == "AE" and HDR[28:30] == ["Updates other", "Listed since"] and UI == 27, HDR)
ok("b_version_schema_meta", X.SCHEMA_VERSION == "9" and "Earlier pid(s) (AE)" in X.META_NOTE and X.META_NOTE == X.cell(X.META_NOTE)
   and all(t in s for s in (X.META_NOTE, next(r[3] for r in X.schema_rows("feed") if r[1] == "Earlier pid(s) (AE)"))
           for t in ("ne block per pid; never join the blocks of an earlier pid into this one", "empty when none is known; a stay whose record left the state before the readmission is not linked"))
   and [r[1] for r in X.schema_rows("feed") if r[0] == "Feed Patients"][1:3] == ["Updates other (AC), Listed since (AD)", "Earlier pid(s) (AE)"])
RSRC = open(os.path.join(I, "run.py"), encoding="utf-8").read()
ok("b_run_reads_ae", "'Feed Patients'!A1:%s5000 -> in/feed_now/patients.json" % X.col(len(HDR)) in RSRC and "once it has %d columns" % len(HDR) in RSRC)

# ======================================================================= C the first run, a rerun, a change
OLD_ROWS = [r[:-1] for r in as_written(des["Feed Patients"])]
NOW30 = now_dir("now30", HDR[:-1], OLD_ROWS)


def first_run(tree, out):
    """{check: right?} of the first schema 9 run on a 30 column read."""
    rc, o, _, ops = feed(tree, out, NOW30)
    if rc:
        return {"runs": False}
    fp = vals(ops, "Feed Patients")
    rc8, o8, _, _ = feed(tree, out + "_no_as", now_dir("now30_no_as", HDR[:-1], OLD_ROWS, skip=("as_list",)))
    return {"runs": True, "header": ops[0] == {"range": "'Feed Patients'!A1:AE1", "values": [HDR]},
            "only_rows_with_a_cell": {r[0]: r[-1] for r in fp[1:]} == {k: v for k, v in WANT.items() if v} and all(len(r) == 31 for r in fp),
            "no_feed_changes": not vals(ops, "Feed Changes"),
            "note_and_grid": "FEED NOTE: the Feed Patients read has no 'Earlier pid(s)' header" in o and "'Feed Patients'!A1:AE5000" in o
                             and "columnCount under 31" in o and "<31 minus that count>" in o,
            "schema_8_tabs_still_mandatory": rc8 == 1 and "as_list.json not read" in o8}


for k, v in first_run(I, "c30").items():
    ok("c_first_run_" + k, v)
FULL = as_written(des["Feed Patients"])
rc, o, _, ops = feed(I, "c31", now_dir("now31_full", HDR, FULL))
ok("c_rerun_writes_nothing", rc == 0 and not vals(ops, "Feed Patients") and not vals(ops, "Feed Changes") and "FEED NOTE" not in o and "FEED GRID" not in o, o)
s2 = json.loads(json.dumps(STATE))
s2["merged"]["P9052"] = "P9051"
rc, o, _, ops = feed(I, "c_change", P("now31_full"), s2)
ok("c_later_change_is_logged", [r[0] for r in vals(ops, "Feed Patients")] == ["P9051"]
   and [r[1:] for r in vals(ops, "Feed Changes")] == [["P9051", "Feed Patients", "P9051", "Earlier pid(s)", "", "P9052"]], ops)


def feedcheck(nowd):
    r = subprocess.run([sys.executable, os.path.join(I, "idp11.py"), "feedcheck", P("a", "feed_desired.json"), nowd, "--date", D],
                       capture_output=True, text=True)
    return r.stdout + r.stderr


ok("c_feed_match", "FEED MATCH" in feedcheck(P("now31_full")))
ok("c_feed_mismatch_without_the_column", "MISMATCH Feed Patients P9013" in feedcheck(NOW30) and "MISMATCH Feed Patients P9051" not in feedcheck(NOW30))

# ======================================================================= E links of records that left the state
def tool(tree, *args):
    r = subprocess.run([sys.executable] + [os.path.join(tree, args[0])] + list(args[1:]), capture_output=True, text=True, timeout=60)
    return r.returncode, r.stdout + r.stderr


def chain_state():
    return {"date": "2026-12-22", "patients": {
        "P9201": rec(1, False, superseded_by="P9202"), "P9202": rec(1, False, superseded_by="P9203", readmitted_from="P9201"),
        "P9203": rec(1, readmitted_from="P9202"), "P9204": rec(2, False)}, "pad": ["x" * 300] * 40}


def final(tree, d, st, pid, day):
    """The state after pid's block is FINAL (idp11 final), dated day."""
    idx = J(os.path.join(d, "index.json"), {"values": [X.INDEX_HDR, ["900001", "Invented", "", "MRN 900001 | %s | 01/12/26 to 22/12/26" % pid,
                                                                     "", "", "", "", "", "Y"]]})
    p = J(os.path.join(d, "%s.json" % day), dict(st, date=day))
    rc, o = tool(tree, "idp11.py", "final", p, idx, "MISSING", "--date", "2026-12-28")
    s = json.load(open(p))
    return s if rc == 0 and pid not in s["patients"] and pid in s["watch"] else {"failed": o}


def links(tree, name):
    """{check: right?} of the chain P9201, P9202, P9203 while its records leave the state."""
    d = P(name)
    s0 = dict(chain_state(), pid_links={"P9205": "P9206"})   # another patient's link, kept by every later write
    s1 = final(tree, d, s0, "P9201", "2026-12-23")
    s2 = final(tree, d, s1, "P9202", "2026-12-24") if "patients" in s1 else s1
    if "patients" not in s2:
        return {"runs": False, "detail": (s1, s2)}
    c0, c1, c2 = ((lambda c: {p: c.get(p) for p in ("P9201", "P9202", "P9203")})(cells(feed(tree, name + "_f%d" % i, NOW31, s)[2])) for i, s in enumerate((s0, s1, s2)))
    # the purge: P9201 and P9202 quiet for more than PURGE_DAYS, with no archive note to wait for
    sp1 = json.loads(json.dumps(s0))
    for p in ("P9201", "P9202"):
        sp1["patients"][p].update(last_seen="2026-12-01", archived_reason="AS list standing therapy")
        sp1["patients"][p].pop("archive_note_sent")
    syn = os.path.join(d, "synth.py")
    open(syn, "w").write("SYNTH = {'P9203': {'name': 'Invented', 'one_liner': '60M', 'issues': [], 'abx_other': [], 'pendings': [], 'updates': []}}\nWA = {}\n")
    rc, o = tool(tree, "state_io.py", "finalize", J(os.path.join(d, "p_in.json"), sp1), syn,
                 J(os.path.join(d, "p_cen.json"), {"patients": [{"pid": "P9203", "name": "Invented", "room": "1", "group": "x"}]}), "MISSING", "2026-12-24", os.path.join(d, "p_out.json"))
    pu = json.load(open(os.path.join(d, "p_out.json"))) if rc == 0 else {}
    pc = cells(feed(tree, name + "_purge", NOW31, pu)[2]) if pu else {}
    # a duplicate merged away: P9215, readmitted from P9214 whose record is gone, merged into P9216
    mp = J(os.path.join(d, "merge.json"), {"date": D, "patients": {"P9215": rec(5, readmitted_from="P9214"), "P9216": rec(5)}})
    rc, _ = tool(tree, "state_merge.py", mp, "P9215", "P9216")
    ms = json.load(open(mp))
    dup_ok = rc == 0 and list(ms["patients"]) == ["P9216"] and cells(feed(tree, name + "_merge", NOW31, ms)[2]).get("P9216") == "P9214, P9215"
    s0["patients"].pop("P9201")   # it left the state before this change: only P9202's own link names it
    lost = final(tree, d, s0, "P9202", "2026-12-24").get("pid_links")
    return {"runs": True, "merged_duplicate": dup_ok, "earlier_record_already_gone": lost == {"P9205": "P9206", "P9201": "P9202", "P9202": "P9203"}, "before": c0 == c1 == {"P9201": "", "P9202": "P9201", "P9203": "P9201, P9202"}, "after_p1_and_p2_final": c2 == {"P9201": "", "P9202": "P9201", "P9203": "P9201, P9202"},
            "key": s2.get("pid_links") == {"P9205": "P9206", "P9201": "P9202", "P9202": "P9203"},
            "purge": pu and not {"P9201", "P9202"} & set(pu["patients"]) and pc.get("P9203") == "P9201, P9202" or (rc, o[-600:], pc)}


L = links(I, "e")
for k, v in L.items():
    ok("e_" + k, v is True, L)
s4 = final(I, P("e4"), chain_state(), "P9204", "2026-12-23")
ok("e_no_link_no_key", "patients" in s4 and "pid_links" not in s4, s4)
ok("e_older_state_loads", "pid_links" not in STATE and cells(feed(I, "e_old", NOW31)[2]) == WANT)
ok("e_link_to_a_merged_record", X.earlier_pids({"merged": {"P9201": "P9207"}, "pid_links": {"P9201": "P9202"}})("P9202") == "P9201, P9207")


def chain(tree, name, states):
    """unpackchain of a full base of the first state and a patch per later one: (exit code, output, state)."""
    d = P(name)
    fs = [J(os.path.join(d, "s%d.json" % i), s) for i, s in enumerate(states)]
    os.makedirs(os.path.join(d, "in"))
    dirs = [os.path.join(d, "base")] + [os.path.join(d, "p%d" % i) for i in range(1, len(fs))]
    out = [tool(tree, "state_io.py", "pack", fs[0], dirs[0])] + [tool(tree, "drive_state.py", "patch", fs[i - 1], fs[i], dirs[i]) for i in range(1, len(fs))]
    for x in dirs:
        for f in os.listdir(x):
            if f.endswith(".txt"):
                shutil.copy(os.path.join(x, f), os.path.join(d, "in", os.path.basename(x) + "_" + f))
    rc, o = tool(tree, "drive_state.py", "unpackchain", os.path.join(d, "in"), os.path.join(d, "out.json"))
    return max([rc] + [c for c, _ in out]), o, json.load(open(os.path.join(d, "out.json")))


S0 = chain_state()
S1 = final(I, P("e5"), S0, "P9201", "2026-12-23")
S2 = final(I, P("e5"), S1, "P9202", "2026-12-24")
rc, o, st = chain(I, "e_chain", [S0, S1, S2])
ok("e_patch_chain_replays_with_the_key", rc == 0 and "CHAIN OK: base 2026-12-22 + 2 patch(es)" in o and "mismatch" not in o and st == S2 and st["pid_links"], o)
rc, o, st = chain(I, "e_base", [S2])
ok("e_full_base_holds_the_key", rc == 0 and "CHAIN OK" in o and st == S2, o)
OLDER = [S0, dict(S0, date="2026-12-23", x=1)]
rc, o, st = chain(I, "e_chain_old", OLDER)
ok("e_older_chain_unchanged", rc == 0 and "+ 1 patch(es)" in o and st == OLDER[1], o)

# ======================================================================= M mutants
SRC = open(os.path.join(I, "idp11.py"), encoding="utf-8").read()


def right(tree, out):
    try:
        rc, _, d, _ = feed(tree, out, NOW31)
    except subprocess.TimeoutExpired:
        return False
    return rc == 0 and cells(d) == WANT and all(first_run(tree, out + "_30").values())


ok("m_the_code_itself_is_right", right(I, "m_self"))
for name, a, b in (
        ("no_merged", '*(state.get("merged") or {}).items(), ', ''),
        ("no_superseded", 'if rec.get("superseded_by"):\n            prev', 'if False:\n            prev'),
        ("no_readmitted", 'if rec.get("readmitted_from"):\n', 'if False:\n'),
        ("readmitted_not_live", "(pid, live_pid(state, old))", "(pid, old)"),
        ("later_pid_kept", " if pid not in walk(q)]", "]"),
        ("one_step", "            todo += new\n", ""),
        ("no_seen_guard", "prev.get(todo.pop(), set()) - seen", "prev.get(todo.pop(), set())"),
        ("lists_itself", "return seen - {pid}", "return seen"),
        ("text_order", "key=lambda p: (len(p), p)))   # P9999", "key=lambda p: p))   # P9999"),
        ("active_only", "+ [earlier(r[0])]", '+ [earlier(r[0]) if r[3] == "Active" else ""]'),
        ("tabs_optional_again", 'SCHEMA8_COLS = ("Updates other", "Listed since")', 'SCHEMA8_COLS = ("Updates other", "Listed since", "Earlier pid(s)")'),
        ("note_on_schema_8_only", "    if lack:   #", "    if lack and not new_tabs_required(a.nowdir):   #"),
        ("fill_logged", " and h not in added:", ":")):
    ok("m_once_" + name, SRC.count(a) == 1, SRC.count(a))
    mt = P("mut_" + name)
    shutil.copytree(I, mt, ignore=shutil.ignore_patterns("__pycache__"))
    open(os.path.join(mt, "idp11.py"), "w", encoding="utf-8").write(SRC.replace(a, b))
    ok("m_killed_" + name, not right(mt, "out_" + name))
    shutil.rmtree(mt)

for name, f, a, b in (
        ("strip_forgets", "idp10.py", "        keep_links(state, pid)\n", ""), ("purge_forgets", "state_io.py", "        keep_links(state, pid)\n", ""),
        ("merge_forgets", "state_merge.py", "    keep_links(st, dup)\n", ""),
        ("link_write_empties_the_key", "state_merge.py", 'state.setdefault("pid_links", {})[pid] =', 'state["pid_links"] = {}\n        state["pid_links"][pid] ='),
        ("no_superseded_link", "state_merge.py", 'if rec.get("superseded_by"):\n', "if False:\n"),
        ("no_readmitted_link", "state_merge.py", 'if rec.get("readmitted_from"):\n', "if False:\n"),
        ("links_not_read", "idp11.py", 'state.get("pid_links") or {}', "{}")):
    src = open(os.path.join(I, f), encoding="utf-8").read()
    ok("m_once_" + name, src.count(a) == 1, src.count(a))
    mt = P("mut_" + name)
    shutil.copytree(I, mt, ignore=shutil.ignore_patterns("__pycache__"))
    open(os.path.join(mt, f), "w", encoding="utf-8").write(src.replace(a, b))
    ok("m_killed_" + name, not all(v is True for v in links(mt, "out_" + name).values()))
    shutil.rmtree(mt)

# ======================================================================= D only this column changes
def outputs(d):
    return {os.path.relpath(os.path.join(root, f), d): open(os.path.join(root, f), "rb").read()
            for root, _, fs in os.walk(d) if "stage_logs" not in root and "readback" not in root for f in fs}


def stage(tree, name, hdr):
    """build and post on a fresh copy of the stage, its Feed Patients read with this header."""
    d = P(name)
    shutil.copytree(STAGE, d)
    for f in ("feed_now", "feed_before"):
        p = os.path.join(d, "in", f, "patients.json")
        if os.path.exists(p):
            v = json.load(open(p))
            v["values"][0] = hdr
            J(p, v)
    for args in (["build", "--date", "2026-09-07", "--long-date", "07 September 2026"], ["post", "--date", "2026-09-07"]):
        r = subprocess.run([sys.executable, os.path.join(tree, "run.py")] + args + ["--work", d], capture_output=True, text=True)
        ok("d_%s_%s" % (name, args[0]), r.returncode == 0, r.stdout[-1500:] + r.stderr[-500:])
    return {k: v for k, v in outputs(d).items() if not k.startswith("in" + os.sep)}


if STAGE:
    s30 = stage(I, "stage30", HDR[:-1])
    idx = s30["out/post_ops/INDEX.txt"].decode()
    ok("d_index_grid_line_first", "| FIRST see FEED TABS below; then chkw" in idx and "\nFEED TABS (before op 1 of 01_feed_ops.json" in idx
       and "\nFeed Patients grid (one time; nothing to do once it has 31 columns): before op 1" in idx and "no tab 'Feed" not in idx, idx[:3000])
OLD = pinned_tree.extract(_REPO, pinned_tree.BEFORE_EARLIER_PIDS, P("before_tree"), paths=("idp/idp", "tools"))
if OLD:
    rc, o, odes, _ = feed(OLD, "old", now_dir("now_old", HDR[:-1]))
    _, _, ndes, _ = feed(I, "new", NOW31)
    ok("d_feed_same_but_for_the_column", rc == 0 and odes == dict(ndes, **{"Feed Patients": [r[:-1] for r in ndes["Feed Patients"]]}), o)
    a, b = (pinned_tree.without_earlier_pids(outputs(P(d))) for d in ("old", "new"))
    ok("d_feed_files_same", a == b and len(a) >= 5, [k for k in set(a) | set(b) if a.get(k) != b.get(k)])
    if STAGE:
        o1, o2, n = (pinned_tree.without_earlier_pids(stage(t, d, h)) for t, d, h in
                     ((OLD, "d_old1", HDR[:-1]), (OLD, "d_old2", HDR[:-1]), (I, "d_new", HDR)))
        noisy = {k for k in set(o1) | set(o2) if o1.get(k) != o2.get(k)}
        diff = sorted(k for k in set(o1) | set(n) if k not in noisy and o1.get(k) != n.get(k))
        print("DIFF: %d files compared, %d left out (%s)" % (len(set(o1) - noisy), len(noisy), ", ".join(sorted(noisy))[:300]))
        ok("d_stage_identical", not diff and "out/feed/ops.json" in set(o1) - noisy, (diff[:10], [(o1.get(k, b"")[:400], n.get(k, b"")[:400]) for k in diff[:2]]))
else:
    print(pinned_tree.skip_note(pinned_tree.BEFORE_EARLIER_PIDS, "d"))

print("EARLIER PIDS TESTS OK")
