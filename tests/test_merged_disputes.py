#!/usr/bin/env python3
"""Gemini disputes of a merged record follow it to the live pid (Chris 23.12.2026), fictional data only.

Usage: test_merged_disputes.py <toolkit idp/idp dir> <workdir>
Prints "CHECK <name> OK" per check; exit 1 on the first failure; "MERGED DISPUTES TESTS OK" at the end.

  L  state_merge.live_pid: a chain, a loop, a pid that still has a record, no merge, no state
  R  recon over several days, merged by state_merge.py after day 2: the review row, the run item and the Verification
     finding surface under the live pid with their count and key; an answer and an earlier auto-closure hold; a run item
     rewritten with the live pid keeps both; the live patient off service closes the dispute; membership items untouched
  V  idp11 review shows the live pid, reviewreply writes the same ops; run.py prep passes the state
  S  short_points: an old row is a source of the live pid only
  M  mutants of the toolkit fail the scenario
  D  no merge in the state: byte-identical to the code before (pinned_tree.BEFORE_MERGED_DISPUTES)
"""
import json, os, re, shutil, subprocess, sys

I, W = os.path.abspath(sys.argv[1]), sys.argv[2]
_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if not os.path.isabs(W) or os.path.abspath(W).startswith(_REPO + os.sep) or os.path.abspath(W) in (_REPO, os.path.dirname(_REPO), "/"):
    sys.exit("refusing workdir %r: give an absolute path outside the repository (it is deleted first)" % W)
shutil.rmtree(W, ignore_errors=True)
os.makedirs(W)
sys.path.insert(0, os.path.join(_REPO, "tests"))
sys.path.insert(0, I)
import state_merge  # noqa: E402
import pinned_tree  # noqa: E402
import recon  # noqa: E402


def ok(name, cond, detail=""):
    if not cond:
        print("CHECK %s FAILED%s" % (name, (": " + str(detail)[-2500:]) if detail else ""))
        sys.exit(1)
    print("CHECK %s OK" % name)


def J(p, o):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump(o, open(p, "w", encoding="utf-8"), ensure_ascii=False)
    return p


def jl(p):
    return json.load(open(p, encoding="utf-8"))


def run(*args):
    r = subprocess.run([sys.executable] + [str(x) for x in args], capture_output=True, text=True)
    if r.returncode:
        ok("run_" + os.path.basename(str(args[0])), False, r.stdout + r.stderr)
    return r.stdout


# ======================================================================= L the chain
CH = {"merged": {"P9001": "P9002", "P9002": "P9003", "P9011": "P9012", "P9012": "P9011", "P9021": "P9003"},
      "patients": {"P9003": {}, "P9021": {}}}
ok("l_live_pid", [state_merge.live_pid(CH, x) for x in ("P9001", "P9002", "P9003", "P9011", "P9021", "P9099", "")]
   == ["P9003", "P9003", "P9003", "P9011", "P9021", "P9099", ""])
ok("l_no_state", [state_merge.live_pid(x, "P9001") for x in (None, {}, [], {"merged": None})] == ["P9001"] * 4)

# ======================================================================= R recon over several days
HDR = ["Date", "pid", "Patient", "Field", "View", "Statement", "Evidence", "Claude reply", "Claude reason", "Resolved", "Escalated"]
ANS_HDR = ["Key", "Date answered", "Item", "Chris answer", "Applied as", "Until"]
OLD, MID, LIVE = "P9001", "P9002", "P9003"


def row(pid, statement):
    return ["09/12/26", pid, "Alpha Example", "issues", "disagree", statement, "note", "rejected", "Not in the notes", "", "Y"]


# the same points again under the live pid (TWIN, TWIN_ANS), and one new under both (NEW_OLD, NEW_LIVE)
OPEN, ANSWERED, CLOSED = row(OLD, "Fever resolved"), row(OLD, "Mero stopped"), row(OLD, "Still on the list")
TWIN, TWIN_ANS = row(LIVE, OPEN[5]), row(LIVE, ANSWERED[5])
NEW_OLD, NEW_LIVE = row(OLD, "Drain is out"), row(LIVE, "Drain is out")
CLOSED_2, TWIN_CLOSED = row(OLD, "Line is in"), row(LIVE, "Line is in")   # held, then auto-closed just before the merge
ROWS = [OPEN, ANSWERED, CLOSED, CLOSED_2]
FIELDS = [row(OLD, "Not charted"), row(LIVE, "Not charted")[:3] + ["plan"] + row(LIVE, "Not charted")[4:]]   # two fields, two points
MERGED_ROWS = {3: [OPEN, TWIN_ANS, CLOSED, CLOSED_2, ANSWERED, TWIN, TWIN_CLOSED, NEW_OLD, NEW_LIVE] + FIELDS,
               4: [OPEN, TWIN_ANS, CLOSED, CLOSED_2, ANSWERED, TWIN, TWIN_CLOSED, NEW_LIVE] + FIELDS}   # Gemini took the old row away
ITEM = "[gemini] Gemini review row 12, %s Alpha Example lines (rejected): Gemini calls the line removed"
ITEM_ANS = "[gemini] Gemini review row 13, %s Alpha Example micro (rejected): Gemini reads the culture as final"
ITEM_BOTH = "[gemini] Gemini point: %s and %s are one stay, disputed" % (OLD, LIVE)
ITEM_CK = "[gemini] Gemini review row 14, %s Alpha Example plan (rejected): closed by its fact"
ITEM_K = "[gemini] Gemini review row 15, %s Alpha Example plan (rejected): answered by its item key"
ITEM_ORDER = "[gemini] Gemini review row 16, %s Alpha Example plan (rejected): answered old, held live"
ITEM_PAIR = "[gemini] Gemini review row 17, %s and %s (rejected): one bed for two patients"
ITEM_MEMBER = "[gemini] Gemini review row 18, %s Alpha Example (rejected): still listed after the discharge"
OLD2, LIVE2 = "P9011", "P9012"
MERGE = "[membership] merge %s into %s" % (OLD, LIVE)
VQ = "== For Chris (disputed, or open more than 2 days) ==\nrow 7 G-0912-01 disputed %s | Alpha Example Fellow: XX in the source\n" % OLD
VKEY = recon.hold_id("Verification", "verification", "G-0912-01")
rk = lambda r: recon.hold_id("Gemini review", "review", "%s|%s|%s" % (r[0], r[1], r[5]))
ik = lambda t: recon.hold_id("Run", "run_item", t[len("[gemini] "):])
ANSWERS = [[rk(ANSWERED), "11/12/26", "x", "leave it", "applied", ""], [ik(ITEM_ANS % OLD), "11/12/26", "x", "leave it", "applied", ""],
           [recon.run_item_close_key("Run: " + (ITEM_CK % OLD)[9:]), "11/12/26", "x", "", "auto-closed: patient removed after 2 runs", ""],
           [recon.item_key("Run", "run_item", "Run: " + (ITEM_K % OLD)[9:]), "11/12/26", "x", "leave it", "applied", ""],
           [ik(ITEM_ORDER % OLD), "11/12/26", "x", "leave it", "applied", ""],
           [ik(ITEM_PAIR % (OLD, OLD2)), "11/12/26", "x", "leave it", "applied", ""],
           [recon.item_key("Run", "run_item", "Run: " + (ITEM_MEMBER % OLD)[9:]), "11/12/26", "x", "leave it", "applied", ""],
           [rk(CLOSED), "11/12/26", "x", "", "auto-closed: patient removed after 2 runs", ""]]


def scenario(tk, w, merge=True, live_status="Active", rename=True):
    """Four runs of recon, the records merged by state_merge.py before the third -> {day: (recon.json, state, files)}."""
    shutil.rmtree(w, ignore_errors=True)
    st = os.path.join(w, "state.json")
    rec = lambda n: {"name": n, "aliases": [], "mrn": ""}
    J(st, {"date": "2026-12-09", "patients": {OLD: rec("Alpha Example"), MID: rec("Alpha Exampel"), LIVE: rec("Alpha Example"),
                                              OLD2: rec("Bravo Example"), LIVE2: rec("Bravo Example")}})
    open(os.path.join(w, "vqueue.txt"), "w").write(VQ)
    J(os.path.join(w, "census.json"), {"patients": [{"pid": p, "name": "Alpha Example"} for p in ((LIVE,) if live_status == "Active" else ())]
                                       + [{"pid": "P9090", "name": "Zulu Other"}]})
    J(os.path.join(w, "feed", "patients.json"), {"values": [["pid", "MRN", "Name", "Status"], [LIVE, "", "Alpha Example", live_status]]})
    res = {}
    for n, d in enumerate(("2026-12-10", "2026-12-11", "2026-12-12", "2026-12-13"), 1):
        if n == 3 and merge:
            run(os.path.join(tk, "state_merge.py"), st, OLD, MID)
            run(os.path.join(tk, "state_merge.py"), st, MID, LIVE)
            run(os.path.join(tk, "state_merge.py"), st, OLD2, LIVE2)
        census, feed = os.path.join(w, "census.json"), os.path.join(w, "feed")
        extra = ["--census", census, "--feed-dir", feed] if n >= 3 else []   # before the merge nothing counts as gone
        p = LIVE if n >= 3 and rename else OLD   # after the merge the agent writes the live pid
        J(os.path.join(w, "review.json"), {"values": [HDR] + (MERGED_ROWS[n] if n >= 3 and merge else ROWS)})
        J(os.path.join(w, "answered.json"), {"values": [ANS_HDR] + ANSWERS + (
            [[rk(CLOSED_2), "11/12/26", "x", "", "auto-closed: patient removed after 2 runs", ""]] if n >= 3 else [])})
        open(os.path.join(w, "items.txt"), "w").write("\n".join([ITEM % p, ITEM_ANS % p, ITEM_BOTH, MERGE, ITEM_CK % p, ITEM_K % p,
                                                                 ITEM_ORDER % LIVE, ITEM_PAIR % (p, LIVE2 if p == LIVE else OLD2),
                                                                 ITEM_MEMBER % p]) + "\n")
        o = run(os.path.join(tk, "recon.py"), "--date", d, "--out", os.path.join(w, "recon.txt"), "--state", st, "--keep-state",
                "--review", os.path.join(w, "review.json"), "--items", os.path.join(w, "items.txt"), "--vqueue", os.path.join(w, "vqueue.txt"),
                "--resolved", os.path.join(w, "answered.json"), *extra)
        ac = os.path.join(w, "autoclose_rows.json")
        res[n] = {"j": jl(os.path.join(w, "recon.json")), "st": jl(st), "ac": jl(ac) if os.path.exists(ac) else [], "out": o,
                  "files": {f: open(os.path.join(w, f), "rb").read() for f in ("recon.txt", "recon.json", "run_log.txt", "state.json")}}
    return res


def surfaced(r):
    return {x["key"]: x["text"] for x in r["j"]["need"] if x["text"].startswith("Unsolved with Gemini")}


def checks(tk, w):
    """{check: (passed, detail)} of the merged scenario, so the mutants run the same ones."""
    a, c = scenario(tk, os.path.join(w, "active")), scenario(tk, os.path.join(w, "off"), live_status="Off service 11/12/26")
    s, ops = surfaced(a[3]), {}
    v = os.path.join(w, "active")
    J(os.path.join(v, "replies.json"), {"2": {"reply": "partly", "reason": "checked"}})
    J(os.path.join(v, "unanswered.json"), {"values": [HDR, OPEN[:7], ANSWERED]})
    run(os.path.join(tk, "idp11.py"), "review", os.path.join(v, "unanswered.json"), v, "--date", "2026-12-12", "--state", os.path.join(v, "state.json"))
    ro = open(os.path.join(v, "review_open.txt")).read()
    run(os.path.join(tk, "idp11.py"), "reviewreply", os.path.join(v, "replies.json"), os.path.join(v, "unanswered.json"), v, "--date", "2026-12-12")
    ops = jl(os.path.join(v, "review_ops.json"))
    need = [x["text"] for x in a[3]["j"]["need"]]
    return {
        "before_the_merge_held": (not surfaced(a[2]) and OLD in str(a[2]["st"]["recon"]["held"][rk(OPEN)]), a[2]["j"]),
        "row_live_pid_count_key": (s.get(rk(OPEN), "").startswith("Unsolved with Gemini for 3 runs: Gemini review row 2 (%s Alpha" % LIVE)
                                   and OLD not in s[rk(OPEN)], s),
        "verification_live_pid": (s.get(VKEY, "").startswith("Unsolved with Gemini for 3 runs") and LIVE in s[VKEY] and OLD not in s[VKEY], s),
        "item_rewritten_keeps_count": (s.get(ik(ITEM % OLD), "").startswith("Unsolved with Gemini for 3 runs") and LIVE in s[ik(ITEM % OLD)]
                                       and OLD not in s[ik(ITEM % OLD)], s),
        "only_the_open_ones_surface": (set(s) == {rk(OPEN), VKEY, ik(ITEM % OLD), ik(ITEM_BOTH)}, s),
        "answered_and_closed_stay_so": (not re.search("Still on the list|Mero stopped|culture as final|by its fact|by its item key|answered old|one bed|after the discharge",
                                                      json.dumps([a[n]["j"][x] for n in (3, 4) for x in ("need", "routed")])), a[3]["j"]),
        "one_point_two_pids_once": (all([sum(q in x["text"] for x in a[n]["j"]["need"] + a[n]["j"]["routed"]) for q in ("Fever resolved", "Drain is out", "Line is in", "Not charted")]
                                        == [1, 1, 1, 2] for n in (3, 4)), a[4]["j"]),
        "twin_counts": ([[x["runs"] for x in a[n]["j"]["routed"] if q in x["text"]] for q in ("Drain is out", "Line is in") for n in (3, 4)]
                        == [[1], [2], [1], [2]], a[4]["j"]["routed"]),
        "both_pids_named_as_written": (ITEM_BOTH[len("[gemini] "):] in s.get(ik(ITEM_BOTH), ""), s),
        "membership_untouched": ("Run: " + MERGE[len("[membership] "):] in need, need),
        "active_closes_nothing": (not a[3]["ac"] and not a[4]["ac"], (a[3]["ac"], a[4]["ac"])),
        "day_4_counts_on": (surfaced(a[4]).get(rk(OPEN), "").startswith("Unsolved with Gemini for 4 runs"), surfaced(a[4])),
        "off_service_closes": ({x[0]: x[4] for x in c[3]["ac"]} == {
            k: "auto-closed: patient off service after 3 runs" for k in (rk(OPEN), recon.run_item_close_key("Run: " + (ITEM % OLD)[9:]),
                                                                         recon.run_item_close_key("Run: " + ITEM_BOTH[9:]))}
            and all(LIVE in x[2] for x in c[3]["ac"]), c[3]["ac"]),
        "review_open_live_pid": ("row 2 | 09/12/26 | %s Alpha" % LIVE in ro and "row 3 | %s |" % LIVE in ro and OLD not in ro, ro),
        "reply_by_row": (ops == [{"range": "'Gemini Review'!H2:K2", "values": [["partly", "checked", "", "Y"]]}], ops),
    }


SHIPPED, I = I, os.path.join(W, "tk_gone", "idp", "idp")   # patient gone closures ship switched off (Chris 01.01.2027): the scenarios below run with the switch on
shutil.copytree(SHIPPED, I)
_off = open(os.path.join(I, "recon.py"), encoding="utf-8").read()
assert _off.count("AUTOCLOSE_OFF_ON = False") == 1
open(os.path.join(I, "recon.py"), "w", encoding="utf-8").write(_off.replace("AUTOCLOSE_OFF_ON = False", "AUTOCLOSE_OFF_ON = True"))
for k, (c, d) in checks(I, os.path.join(W, "r")).items():
    ok("r_" + k, c, d)
r = scenario(I, os.path.join(W, "r_old"), rename=False)   # the agent still writes the old pid
ok("r_old_spelling_too", set(surfaced(r[3])) == {rk(OPEN), VKEY, ik(ITEM % OLD), ik(ITEM_BOTH)}
   and LIVE in surfaced(r[3])[ik(ITEM % OLD)], surfaced(r[3]))
for x in ("[]", "[1]", '"text"', '{"merged": [], "patients": {}}'):   # a state that is no JSON object, as before this change
    d = os.path.join(W, "r_bad")
    os.makedirs(d, exist_ok=True)
    open(os.path.join(d, "state.json"), "w").write(x)
    J(os.path.join(d, "review.json"), {"values": [HDR] + ROWS})
    open(os.path.join(d, "items.txt"), "w").write(ITEM % OLD + "\n")
    o = run(os.path.join(I, "recon.py"), "--date", "2026-12-12", "--out", os.path.join(d, "recon.txt"), "--state", os.path.join(d, "state.json"),
            "--review", os.path.join(d, "review.json"), "--items", os.path.join(d, "items.txt"))
    ok("r_bad_state " + x[:12], "RECON OK" in o, o)
src = open(os.path.join(I, "run.py"), encoding="utf-8").read()
ok("v_prep_passes_state", re.search(r'"review", S\.p\("in", "feed_now", "review\.json"\).*\n\s*"--state", S\.opt\("in", "state\.json"\)', src))


# ======================================================================= S short points
def short_points(tk, pid, w):
    J(os.path.join(w, "state.json"), {"merged": {OLD: MID, MID: LIVE}, "patients": {LIVE: {"active": True}}})
    J(os.path.join(w, "census.json"), {"patients": [{"pid": LIVE, "tags": []}]})
    J(os.path.join(w, "review.json"), {"values": [HDR, row(OLD, "The drain was removed on the ward")]})
    J(os.path.join(w, "cards.json"), {"cards": {}})
    os.makedirs(w, exist_ok=True)
    open(os.path.join(w, "synth.py"), "w").write("SYNTH = %r\n" % {LIVE: {"conflicts": [], "not_applied": {}, "updates": []}})
    J(os.path.join(w, "sp.json"), [{"pid": pid, "kind": "warning", "original": "The drain was removed on the ward", "short": "Drain out", "suggested": ""}])
    r = subprocess.run([sys.executable, os.path.join(tk, "short_points.py"), "check"] + [os.path.join(w, f) for f in (
        "synth.py", "cards.json", "review.json", "sp.json")] + ["--date", "2026-12-12", "--census", os.path.join(w, "census.json"),
        "--state", os.path.join(w, "state.json")], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


x = short_points(I, LIVE, os.path.join(W, "sp"))
ok("s_live_pid_passes", x[0] == 0 and "SHORT POINTS OK: 1 row(s)" in x[1], x)
x = short_points(I, OLD, os.path.join(W, "sp"))
ok("s_old_pid_fails", x[0] == 1, x)

# ======================================================================= M mutants
MUTANTS = [
    ("single_hop", "state_merge.py", "    while p in merged and p not in patients:\n", "    if p in merged and p not in patients:\n"),
    ("row_shown_as_written", "recon.py", "show=line(live(own))", "show=line(r[1])"),
    ("keys_from_the_live_pid", "recon.py", "kp = row_pid(date, own, point)", "kp = live(own)"),
    ("gone_by_the_old_pid", "recon.py", '"pid": lpid,', '"pid": dpid,'),
    ("closed_reopens", "recon.py", 'dpid in {p.get("pid") for p in cen["patients"]}', 'lpid in {p.get("pid") for p in cen["patients"]}'),
    ("no_old_spelling", "recon.py", "show, text = text, as_known(scope, kind, text)", "pass"),
    ("answers_only", "recon.py", "for known in (resolved, prev_held)", "for known in (resolved,)"),
    ("held_only", "recon.py", "for known in (resolved, prev_held)", "for known in (prev_held,)"),
    ("both_pids_collapse", "recon.py", "if len({live(p) for p in pids}) == len(pids):", "if True:"),
    ("membership_mapped", "recon.py", '            need.append({"n": len(need) + 1, "key": k, "text": show or text})',
     '            need.append({"n": len(need) + 1, "key": k, "text": R_PID.sub(lambda m: live(m.group()), text)})'),
    ("answers_after_held", "recon.py", "for known in (resolved, prev_held)", "for known in (prev_held, resolved)"),
    ("no_close_key", "recon.py", ", run_item_close_key(t)} & set(known)", "} & set(known)"),
    ("no_item_key", "recon.py", "{item_key(scope, kind, t), hold_id(", "{hold_id("),
    ("one_pid_at_a_time", "recon.py", "itertools.product(*([p] + others(p) for p in pids))",
     "[pids] + [[q if x == p else x for x in pids] for p in pids for q in others(p)]"),
    ("tag_ignored", "recon.py", '(route == "gemini" or tagged)', 'route == "gemini"'),
    ("twins_kept", "recon.py", "*r[3:6]), own) != own:", "*r[3:6]), own) != own and False:"),
    ("fields_merged", "recon.py", "live(own), *r[3:6])", "live(own), point)"),
    ("twin_answer_lost", "recon.py", "return h in resolved and h not in autoclosed, 0", "return False, 0"),
    ("twin_count_lost", "recon.py", 'len((prev_held.get(h) or {}).get("dates") or [])', "0"),
    ("closed_twin_counts", "recon.py", "0 if h in autoclosed else len(", "len("),
    ("closed_hides_twin", "recon.py", 'if hold_id("Gemini review", "review", hold) not in autoclosed and points', "if points"),
    ("review_open_as_written", "idp11.py", "[live_pid(st, r[1].strip())]", "[r[1]]"),
]
for name, f, a, b in MUTANTS:
    tk = os.path.join(W, "mut", name)
    shutil.copytree(I, tk, ignore=shutil.ignore_patterns("__pycache__"))
    s = open(os.path.join(tk, f), encoding="utf-8").read()
    ok("m_%s_snippet_once" % name, s.count(a) == 1, s.count(a))
    open(os.path.join(tk, f), "w", encoding="utf-8").write(s.replace(a, b))
    failed = [k for k, (c, _) in checks(tk, os.path.join(W, "mut_run", name)).items() if not c]
    ok("m_%s_killed" % name, failed)
    print("  killed by " + ", ".join(failed))
tk = os.path.join(W, "mut", "short_points")
shutil.copytree(I, tk, ignore=shutil.ignore_patterns("__pycache__"))
s = open(os.path.join(tk, "short_points.py"), encoding="utf-8").read()
ok("m_short_points_snippet_once", s.count("(live_pid(state, p), t)") == 1)
open(os.path.join(tk, "short_points.py"), "w", encoding="utf-8").write(s.replace("(live_pid(state, p), t)", "(p, t)"))
ok("m_short_points_killed", short_points(tk, LIVE, os.path.join(W, "sp"))[0] == 1)

# ======================================================================= D the code before this change
ref = pinned_tree.BEFORE_MERGED_DISPUTES
BEFORE = pinned_tree.extract(_REPO, ref, os.path.join(W, "before_tree"), paths=("idp/idp", "tools"))
if BEFORE:
    old, new = (scenario(tk, os.path.join(W, "d_" + t), merge=False, rename=False) for tk, t in ((BEFORE, "old"), (I, "new")))
    dif = [(n, f) for n in old for f in old[n]["files"] if old[n]["files"][f] != new[n]["files"][f]] + [n for n in old if old[n]["out"] != new[n]["out"]]
    ok("d_no_merge_identical", not dif and surfaced(new[3]), dif)
    was = scenario(BEFORE, os.path.join(W, "d_was"), rename=False)
    ok("d_before_under_the_old_pid", OLD in str(was[3]["ac"]) or OLD in surfaced(was[3]).get(rk(OPEN), ""), was[3]["j"])
else:
    print(pinned_tree.skip_note(ref, "d"))
print("MERGED DISPUTES TESTS OK")
