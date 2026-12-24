#!/usr/bin/env python3
"""IDP Feed schema 8 (Chris 17.12.2026): every fact the five emails state is in Drive in structured form, the emails
unchanged. Feed Patients gains "Updates other" (AC) and "Listed since" (AD) after Updated; three new tabs outside the
diffed Feed tabs: "Feed WA" and "Feed Off List" (rewritten whole each run) and "Feed AS List" (append only). Synthetic
names and lines only.

Usage: test_feed_tabs.py <toolkit idp/idp dir> <workdir> <stage dir of test_stages.py>
Prints "CHECK <name> OK" per check; exit 1 on the first failure; "FEED TABS TESTS OK" at the end.

  F1  schema 8: SCHEMA_VERSION, Feed Patients A..AB unchanged with AC, AD after Updated, the Schema rows and the Meta
      note name the new columns and tabs, run.py reads Feed Patients A1:AE5000 and each new tab as wide as its header
  F2  Feed Patients AC (the pooled 'Update (other)' as the Recap prints it, else the unpooled list) and AD (census
      listed_since, a re-entry later than First seen; else the record's listed_since, else first seen); both blank on a
      departed row; watch and backfill rows padded
  F3  the first run at schema 8: a schema 7 Feed Patients read gets the header A1:AE1, every row its AC and AD, no Feed
      Changes row for them, the FEED NOTE line, no FEED FAILED with --strict while the new tabs are not read (a FEED TAB
      line each); a rerun on the migrated tab writes nothing there; once the read carries AC, AD a missing new tab read
      is FEED FAILED (idp11 --strict) and STAGE FAIL (run.py gate)
  F4  Feed WA: one row per WA line of each Active pid, No, Issue (the {iK} tags), Kind, Text without tags; the ops
      rewrite the tab whole and blank the rows the read shows below; feedcheck --tabs FEED MATCH on the tab as written;
      MISMATCH for a changed cell, a stale row, a wrong header, a missing read
  F5  Feed Off List: one row per census off-list entry, Kind signed off | consult only | AS list, Line = today's
      SIGNED_OFF line from the state (an older or absent one: blank)
  F6  Feed AS List: one row per AS order (frequency, Standing/Once, order no, valid from), stopped and off rows, Delta
      kind new | started | unchanged | stopped | off | once, New to service; no row without a delta of this list; no
      dose and no dash in any cell (checks_R text_fails); append after the rows held; a same-day rerun rewrites its own
      rows in place; a list date an earlier run logged gets nothing; not read: header and rows with the do NOT write
      line; feedcheck: MATCH, a missing row and a duplicate are MISMATCH
  F7  old state loading: a state without '_wa' and 'off_list' gives empty WA rows and blank Off List lines; finalize
      (build on the stage) keeps WA per Active pid and today's SIGNED_OFF lines, the off-list slimming drops '_wa'
  F8  run.py post on the stage: the three op files after Short Points and before the state, the FEED MATCH --tabs verify
      on the last one, the new READS; without the new reads on a schema 7 read: post OK with the FEED TABS block
  F9  the differential filter pinned_tree.without_feed_tabs on synthetic outputs; against the code before this change
      (pinned_tree.BEFORE_FEED_TABS) run.py build and post give the same files once the filter takes schema 8 out
"""
import copy, importlib.util, json, os, re, shutil, subprocess, sys

I, W, STAGE = os.path.abspath(sys.argv[1]), sys.argv[2], os.path.abspath(sys.argv[3])
_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if not os.path.isabs(W) or os.path.abspath(W) in (_REPO, os.path.dirname(_REPO), "/") or os.path.abspath(W).startswith(_REPO + os.sep):
    sys.exit("refusing workdir %r: give an absolute path outside the repository (it is deleted first)" % W)
W = os.path.abspath(W)
shutil.rmtree(W, ignore_errors=True)
os.makedirs(W)
PY = sys.executable
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, I)
import pinned_tree  # noqa: E402
import checks_R  # noqa: E402

os.environ.setdefault("IDP_RECIPIENT", "user@example.invalid")


def ok(name, cond, detail=""):
    if not cond:
        print("CHECK %s FAILED%s" % (name, (": " + str(detail)[-2500:]) if detail else ""))
        sys.exit(1)
    print("CHECK %s OK" % name)


def P(*n):
    return os.path.join(W, *n)


def J(p, o):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump(o, open(p, "w", encoding="utf-8"), ensure_ascii=False)


def load(name, path):
    sp = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


X = load("idp11_ft", os.path.join(I, "idp11.py"))
RUN = load("run_ft", os.path.join(I, "run.py"))
D = "2026-12-17"
TODAY = "17/12/26"
FP = X.TABS["Feed Patients"][0]
OLD_FP = ["pid", "MRN", "Name", "Status", "Room", "Fellow", "UC", "First seen", "Last seen", "Age", "Date of Admission", "CrCl",
          "Weight", "One-liner", "ID issues", "ID plan", "Status line", "Imaging", "Micro recap", "Pendings", "Conflicts",
          "AMS block", "IM", "Steroids", "Lines", "Not applied", "Updates today", "Updated"]   # schema 7, A..AB

# ======================================================================= F1 schema 8
ok("f1_schema_version", X.SCHEMA_VERSION == "9")   # 9: Earlier pid(s) (AE), Chris 24.12.2026, tests/test_earlier_pids.py
ok("f1_feed_patients_appended", FP[:28] == OLD_FP and FP[28:] == ["Updates other", "Listed since", "Earlier pid(s)"] and X.col(len(FP)) == "AE"
   and X.stamp_at(FP) == 27, FP)
sch = X.schema_rows("feed")
txt = json.dumps(sch)
ok("f1_schema_rows", all(any(r[0] == t and r[2] == " | ".join(h) for r in sch) for t, (h, _, _, _) in X.EXTRA_TABS.items())
   and any(r[0] == "Feed Patients" and r[1] == "Updates other (AC), Listed since (AD)" and "Listed since = dd/mm/yy" in r[3] for r in sch)
   and "schema_version 9" in txt, [r for r in sch if r[0].startswith("Feed")])
ok("f1_meta_note", all(t in X.META_NOTE for t in X.EXTRA_TABS) and "Updates other (AC)" in X.META_NOTE
   and X.meta_op(D)["values"][1] == ["schema_version", "9"])
src = open(os.path.join(I, "run.py"), encoding="utf-8").read()
ok("f1_read_range_ae", "'Feed Patients'!A1:AE5000" in src and "A1:AB5000" not in src and "A1:AD5000" not in src)
rd = {t: c for t, c, _ in re.findall(r"'(Feed [A-Za-z ]+)'!A1:([A-Z]+)(\d+)", " ".join(RUN.FEED_TAB_READS))}
ok("f1_new_tab_reads_as_wide_as_headers", rd == {t: X.col(len(h)) for t, (h, _, _, _) in X.EXTRA_TABS.items()}
   and [x[1] for x in RUN.FEED_TAB_FILES] == list(RUN.SCHEMA8_TABS) == [v[1] for v in X.EXTRA_TABS.values()], rd)
ok("f1_updated_last_in_new_tabs", all(h[-1] == "Updated" for h, _, _, _ in X.EXTRA_TABS.values()))


# ======================================================================= a fictional state and census
def fixture():
    st = {"date": D, "patients": {
        "P9001": {"name": "Alpha Feedtab One", "mrn": "900001", "active": True, "first_seen": "2026-12-01", "last_seen": D,
                  "synth": {"one_liner": "60M, test", "issues": [{"dx": "Line infection", "abx": ["Vanco IV q12h 15/12-"]}],
                            "updates": ["17/12: afebrile"], "updates_nonid": ["17/12: physio started"],
                            "updates_nonid_pooled": ["15/12: walked", "17/12: physio started"],
                            "_wa": ["60M, test", "1. Line infection {i1}", "2. Rash {i2}{i1}", "Micro: BCx 15/12 pending",
                                    "Support: RA", "Plan: keep Vanco", "Wound dry"]}},
        "P9002": {"name": "Bravo Feedtab Two", "mrn": "900002", "active": True, "first_seen": "2026-11-01", "last_seen": D,
                  "listed_since": "2026-12-16",
                  "synth": {"one_liner": "70F, test", "issues": [], "updates": [], "updates_nonid": ["17/12: CT done"]}},
        "P9003": {"name": "Charlie Feedtab Three", "mrn": "900003", "active": False, "first_seen": "2026-12-02",
                  "last_seen": "2026-12-16", "signed_off": "2026-12-16", "archived": "2026-12-16",
                  "synth": {"one_liner": "50M", "updates": ["16/12: old"], "_wa": ["should not show"]}},
        "P9004": {"name": "Delta Feedtab Four", "mrn": "900004", "active": False, "first_seen": "2026-12-10",
                  "last_seen": "2026-12-17", "archived": "2026-12-12", "archived_reason": "ID consult in a handoff, not on the ID Active Patients list",
                  "synth": {"one_liner": "40F"}}},
        "off_list": {"date": D, "lines": {"P9003": "Final ID plan 15/12: Mero to 20/12", "P9004": "ID consulted in the ICU doc"}}}
    cen = {"patients": [
        {"pid": "P9001", "name": "Alpha Feedtab One", "room": "701", "group": "7th floor", "fellow": "AB", "mrn": "900001",
         "tags": [], "listed_since": "2026-12-01"},
        {"pid": "P9002", "name": "Bravo Feedtab Two", "room": "ICU2B", "group": "ICU", "fellow": "CD", "mrn": "900002",
         "tags": ["uc"]}],
        "cs_id_offlist": [{"pid": "P9003", "name": "Charlie Feedtab Three", "room": "702", "doc": "signed off"},
                          {"pid": "P9004", "name": "Delta Feedtab Four", "room": "ICU5B", "doc": "icu"},
                          {"pid": "P9005", "name": "Echo Aslist Five", "room": "803", "doc": "AS list"}]}
    return st, cen


ST, CEN = fixture()

# ======================================================================= F2 Feed Patients AC and AD
des = X.build(ST, CEN, None, {"specimens": []}, D)
fp = {r[0]: r for r in des["Feed Patients"]}
ok("f2_rows_30_wide", all(len(r) == 30 for r in des["Feed Patients"]), [len(r) for r in des["Feed Patients"]])
ok("f2_ac_pooled_as_the_recap", fp["P9001"][27] == "15/12: walked ; 17/12: physio started", fp["P9001"][26:])
ok("f2_ac_unpooled_fallback", fp["P9002"][27] == "17/12: CT done", fp["P9002"][26:])
ok("f2_ad_census_listed_since", fp["P9001"][28] == "'01/12/26", fp["P9001"][26:])
ok("f2_ad_reentry_from_the_record", fp["P9002"][28] == "'16/12/26" and fp["P9002"][7] == "'01/11/26", fp["P9002"])
c2 = copy.deepcopy(CEN)
c2["patients"][1]["listed_since"] = "2026-12-17"   # re-entered today: AD today, First seen a month back
ok("f2_ad_reentry_census", X.build(ST, c2, None, {"specimens": []}, D)["Feed Patients"][1][28] == "'17/12/26")
s2 = copy.deepcopy(ST)
s2["patients"]["P9002"].pop("listed_since")
ok("f2_ad_first_seen_fallback", {r[0]: r for r in X.build(s2, CEN, None, {"specimens": []}, D)["Feed Patients"]}["P9002"][28] == "'01/11/26")
ok("f2_departed_blank", fp["P9003"][3].startswith("Off service") and fp["P9003"][27:] == ["", "", ""], fp["P9003"])
s3 = copy.deepcopy(ST)
s3["watch"] = {"P9100": {"mrn": "900100", "name": "Watch Feedtab", "discharged": "2026-12-10"}}
s3["backfill"] = {"P9101": {"mrn": "900101", "name": "Back Feedtab", "first": "2026-11-01", "last": "2026-11-05"}}
b3 = {r[0]: r for r in X.build(s3, CEN, None, {"specimens": []}, D)["Feed Patients"]}
ok("f2_watch_backfill_padded", len(b3["P9100"]) == 30 and len(b3["P9101"]) == 30 and b3["P9100"][27:] == ["", "", ""]
   and b3["P9101"][27:] == ["", "", ""], (b3.get("P9100"), b3.get("P9101")))


# ======================================================================= F3 the first run at schema 8
def feed(nowdir, out, state=None, census=None, extra=(), strict=True):
    sp, cp = os.path.join(out + "_in", "state.json"), os.path.join(out + "_in", "census.json")
    J(sp, state or ST)
    J(cp, census or CEN)
    args = [PY, os.path.join(I, "idp11.py"), "feed", sp, cp, "MISSING", "MISSING", nowdir, out, "--date", D] + \
           (["--strict"] if strict else []) + list(extra)
    r = subprocess.run(args, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def base_now(d, fp_hdr, fp_rows=()):
    os.makedirs(d, exist_ok=True)
    for t, (hdr, _, f) in X.TABS.items():
        J(os.path.join(d, f + ".json"), {"values": [fp_hdr if t == "Feed Patients" else hdr] + (list(fp_rows) if t == "Feed Patients" else [])})
    for f, hdr in (("changes", X.CHANGES), ("evolution", X.EVOLUTION), ("review", X.REVIEW)):
        J(os.path.join(d, f + ".json"), {"values": [hdr]})


# a schema 7 Feed Patients read holding yesterday's rows, as written (Updated 16/12/26), no new tab read
old_rows = [[X.bare(c) for c in r[:27]] + ["16/12/26"] for r in des["Feed Patients"]]
n7 = P("f3", "now7")
base_now(n7, OLD_FP, old_rows)
rc, o = feed(n7, P("f3", "o1"))
ops = json.load(open(P("f3", "o1", "ops.json")))
pops = [x for x in ops if x["range"].startswith("'Feed Patients'")]
chg = [v for x in ops if x["range"].startswith("'Feed Changes'") for v in x["values"]]
ok("f3_strict_ok_without_new_reads", rc == 0 and "FEED FAILED" not in o, o)
ok("f3_header_ae", pops and pops[0] == {"range": "'Feed Patients'!A1:AE1", "values": [FP]}, pops[:1])
wrote = [v for x in pops[1:] for v in x["values"]]
# every row whose AC or AD is not blank is rewritten with them (a departed row's are blank: the cells stay empty)
ok("f3_every_row_gets_ac_ad", sorted(v[:27] + v[28:] for v in wrote) == sorted(r for r in des["Feed Patients"] if any(r[27:]))
   and all(len(v) == 31 and v[27] == TODAY for v in wrote) and len(wrote) == 2, json.dumps(wrote)[:800])
ok("f3_no_feed_changes_rows", not [c for c in chg if c[2] == "Feed Patients"], chg)
ok("f3_feed_note_and_tab_lines", "FEED NOTE: the Feed Patients read has no 'Updates other'" in o
   and all(("FEED TAB %s: " % t) in o for t in X.EXTRA_TABS), o)   # Feed AS List too: its header even with no AS row
# the tab as written: a rerun writes nothing on Feed Patients
ui = X.stamp_at(FP)
n8 = P("f3", "now8")
base_now(n8, FP, [[X.bare(c) for c in r[:ui]] + [TODAY] + [X.bare(c) for c in r[ui:]] for r in des["Feed Patients"]])
for h, f, _, _ in X.EXTRA_TABS.values():
    J(os.path.join(n8, f + ".json"), {"values": [h]})
rc, o = feed(n8, P("f3", "o2"))
ops = json.load(open(P("f3", "o2", "ops.json")))
ok("f3_rerun_writes_nothing", rc == 0 and not [x for x in ops if x["range"].startswith("'Feed Patients'")]
   and "Feed Patients 0" in o and "FEED NOTE" not in o and "FEED TAB " not in o, o)
# schema 8 live (the read carries AC, AD): a missing new tab read stops the feed
os.remove(os.path.join(n8, "as_list.json"))
rc, o = feed(n8, P("f3", "o3"))
ok("f3_live_missing_read_fails", rc == 1 and "FEED FAILED" in o and "as_list.json not read (schema 8 tab" in o
   and "addSheet" in o, o)
# a read saved as an error text (the tab missing): not a read, never a traceback (C1, review 17.12.2026)
open(os.path.join(n8, "as_list.json"), "w").write("Error: Unable to parse range: 'Feed AS List'!A1:M50000")
rc, o = feed(n8, P("f3", "o3e"))
ok("f3_error_text_read_is_not_a_read", rc == 1 and "Traceback" not in o and "as_list.json not read" in o, o)
rc, o = feed(n8, P("f3", "o3f"), strict=False)
ok("f3_error_text_read_not_strict", rc == 0 and "Traceback" not in o and "FEED TAB Feed AS List" in o, o)
# a read saved as the raw tool-result wrapper (an error, or a good read left wrapped) is no read: never an empty read
# that would write the header at A1 and today's rows from row 2 over the log (re-review 17.12.2026)
for k, wrap in enumerate(([{"type": "text", "text": "Error: Unable to parse range: 'Feed AS List'!A1:M50000"}],
                          [{"type": "text", "text": json.dumps({"range": "x", "values": [X.EXTRA_TABS["Feed AS List"][0]]})}],
                          {"range": "x", "values": [{"type": "text"}]})):
    J(os.path.join(n8, "as_list.json"), wrap)
    od = P("f3", "o3w%d" % k)
    rc, o = feed(n8, od)
    ok("f3_wrapper_read_is_not_a_read_%d" % k, X.extra_read(n8, "as_list") is None and RUN.tab8_problem(os.path.join(n8, "as_list.json"))
       and rc == 1 and "as_list.json not read" in o and not os.path.exists(os.path.join(od, "tab_as_list_ops.json")), o)
J(os.path.join(n8, "as_list.json"), {"error": "x", "values": []})
ok("f3_error_result_is_not_a_read", X.extra_read(n8, "as_list") is None)
J(os.path.join(n8, "as_list.json"), {"range": "'Feed AS List'!A1:M50000", "majorDimension": "ROWS"})
ok("f3_empty_tab_is_a_read", X.extra_read(n8, "as_list") == [])
rc, o = feed(n8, P("f3", "o3g"))
aops = json.load(open(P("f3", "o3g", "tab_as_list_ops.json")))
ok("f3_empty_tab_gets_its_header", rc == 0 and aops == [{"range": "'Feed AS List'!A1:M1", "values": [X.EXTRA_TABS["Feed AS List"][0]]}], (o, aops))
rc, o = feed(n8, P("f3", "o3b"), strict=False)
ok("f3_not_strict_still_writes", rc == 0 and "FEED FAILED" not in o and "FEED TABS: rows" in o, o)


# ======================================================================= F4 Feed WA
wa = X.wa_rows(ST, {"P9001", "P9002"})
ok("f4_rows", wa == [["P9001", "1", "", "summary", "60M, test"], ["P9001", "2", "1", "issue", "1. Line infection"],
                     ["P9001", "3", "2,1", "issue", "2. Rash"], ["P9001", "4", "", "micro", "Micro: BCx 15/12 pending"],
                     ["P9001", "5", "", "support", "Support: RA"], ["P9001", "6", "", "plan", "Plan: keep Vanco"],
                     ["P9001", "7", "", "other", "Wound dry"]], wa)
ok("f4_kinds", [X.wa_kind(x, n) for x, n in (("1. a", 1), ("Abx: Mero", 2), ("On: Mero", 2), ("MICRO BCx", 3), ("microbiology: x", 3),
                                            ("Plan:", 4), ("a line", 1), ("a line", 2))]
   == ["issue", "abx", "abx", "micro", "micro", "plan", "summary", "other"])
ok("f4_only_active", not [r for r in wa if r[0] == "P9003"])
hdr = X.EXTRA_TABS["Feed WA"][0]
ops, line, want = X.extra_ops("Feed WA", wa, None, D)
ok("f4_not_read_ops_and_line", ops[0]["range"] == "'Feed WA'!A1:F8" and ops[0]["values"][0] == hdr and len(ops[0]["values"]) == 8
   and all(v[-1] == "'" + TODAY for v in ops[0]["values"][1:]) and "addSheet" in line
   and "the tab there: read 'Feed WA'!A1:F5000 into in/feed_now/wa.json and run post again" in line, (ops, line))
now = [hdr] + [["P0001", "1", "", "summary", "old", "16/12/26"]] * 10
ops, line, want = X.extra_ops("Feed WA", wa, now, D)
vals = [v for o in ops for v in o["values"]]
ok("f4_read_blanks_below", not line and len(vals) == 11 and vals[8:] == [[""] * 6] * 3 and ops[0]["range"] == "'Feed WA'!A1:F11", ops)
ops41, _, _ = X.extra_ops("Feed WA", wa * 6, None, D)
ok("f4_chunks_of_40", [o["range"] for o in ops41] == ["'Feed WA'!A1:F40", "'Feed WA'!A41:F43"], [o["range"] for o in ops41])


def written(ops, base=None):
    """The tab after the ops, as get_values returns it (apostrophes off, trailing blank rows dropped)."""
    g = [list(r) for r in (base or [])]
    for o in ops:
        r1 = int(re.match(r"^'[^']+'!A(\d+)", o["range"]).group(1))
        for i, v in enumerate(o["values"]):
            while len(g) < r1 + i:
                g.append([])
            g[r1 + i - 1] = [X.bare(c) for c in v]
    while g and not any(g[-1]):
        g.pop()
    return {"values": g}


def tabs_dir(name, tabs):
    d = P("f4", name)
    os.makedirs(d, exist_ok=True)
    for t, v in tabs.items():
        J(os.path.join(d, X.EXTRA_TABS[t][1] + ".json"), v)
    return d


def check(want_all, d):
    return X.tabs_check(want_all, d)


offr = X.off_list_rows(ST, CEN, D)
asr = []
W_ALL = {}
T_ALL = {}
for t, rows in (("Feed WA", wa), ("Feed Off List", offr), ("Feed AS List", asr)):
    o_, _, W_ALL[t] = X.extra_ops(t, rows, [X.EXTRA_TABS[t][0]], D)
    T_ALL[t] = written(o_, [X.EXTRA_TABS[t][0]])
ok("f4_feedcheck_match", check(W_ALL, tabs_dir("m", T_ALL)) == [], check(W_ALL, tabs_dir("m", T_ALL)))
bad = copy.deepcopy(T_ALL)
bad["Feed WA"]["values"][3][4] = "2. Rash changed"
ok("f4_mismatch_cell", check(W_ALL, tabs_dir("b1", bad)) == ["Feed WA row 4"], check(W_ALL, tabs_dir("b1", bad)))
bad = copy.deepcopy(T_ALL)
bad["Feed WA"]["values"].append(["P0001", "9", "", "other", "stale", "16/12/26"])
ok("f4_mismatch_stale_row", check(W_ALL, tabs_dir("b2", bad)) == ["Feed WA row 9 (should be cleared)"], check(W_ALL, tabs_dir("b2", bad)))
bad = copy.deepcopy(T_ALL)
bad["Feed Off List"]["values"][0][4] = "Type"
ok("f4_mismatch_header", any(x.startswith("Feed Off List: header") for x in check(W_ALL, tabs_dir("b3", bad))))
d4 = tabs_dir("b4", T_ALL)
os.remove(os.path.join(d4, "wa.json"))
ok("f4_mismatch_no_read", check(W_ALL, d4) == ["Feed WA: no read (wa.json)"], check(W_ALL, d4))

# ======================================================================= F5 Feed Off List
ok("f5_rows", offr == [["P9003", "900003", "702", "Charlie Feedtab Three", "signed off", "Final ID plan 15/12: Mero to 20/12"],
                       ["P9004", "900004", "ICU5B", "Delta Feedtab Four", "consult only", "ID consulted in the ICU doc"],
                       ["P9005", "", "803", "Echo Aslist Five", "AS list", ""]], offr)
s5 = copy.deepcopy(ST)
s5["off_list"]["date"] = "2026-12-16"
ok("f5_old_line_blank", [r[5] for r in X.off_list_rows(s5, CEN, D)] == ["", "", ""])
ok("f5_not_a_feed_patients_row", "P9005" not in fp)

# ======================================================================= F6 Feed AS List
AS = {"list_date": D, "patients": [
    {"mrn": "900001", "name": "ALPHA FEEDTAB ONE", "room": "701", "once_only": False, "standing_drugs": ["Vanco", "Mero"],
     "orders": [{"drug": "Vanco", "freq": "q12h", "once": False, "valid_from": "2026-12-15", "order_no": "11"},
                {"drug": "Mero", "freq": "q8h", "once": False, "valid_from": "2026-12-17", "order_no": "12"},
                {"drug": "Amik", "freq": "x1", "once": True, "valid_from": "2026-12-17", "order_no": "13"}]},
    {"mrn": "900007", "name": "GOLF ASONLY SEVEN", "room": "805", "once_only": False, "standing_drugs": ["Erta"],
     "orders": [{"drug": "Erta", "freq": "OD", "once": False, "valid_from": "2026-12-17", "order_no": "21"}]}]}
DELTA = {"computed": True, "today_date": D, "yday_date": "2026-12-16",
         "new": [{"mrn": "900007", "name": "GOLF ASONLY SEVEN", "room": "805", "drugs": ["Erta"]}],
         "off": [{"mrn": "900002", "name": "BRAVO FEEDTAB TWO", "room": "ICU2B", "drugs": ["Pip", "Fluco"]}],
         "changes": [{"mrn": "900001", "name": "ALPHA FEEDTAB ONE", "room": "701", "started": ["Mero"], "stopped": ["Cefe"], "moved": None}],
         "counts": {"today": 2, "yday": 2, "new": 1, "off": 1, "changed": 1}}
asr = X.as_list_rows(ST, CEN, AS, DELTA, ["900007"])
ok("f6_rows", asr == [
    ["17/12/26", "P9001", "900001", "ALPHA FEEDTAB ONE", "701", "Vanco", "q12h", "Standing", "11", "15/12/26", "unchanged", ""],
    ["17/12/26", "P9001", "900001", "ALPHA FEEDTAB ONE", "701", "Mero", "q8h", "Standing", "12", "17/12/26", "started", ""],
    ["17/12/26", "P9001", "900001", "ALPHA FEEDTAB ONE", "701", "Amik", "x1", "Once", "13", "17/12/26", "once", ""],
    ["17/12/26", "P9001", "900001", "ALPHA FEEDTAB ONE", "701", "Cefe", "", "Standing", "", "", "stopped", ""],
    ["17/12/26", "", "900007", "GOLF ASONLY SEVEN", "805", "Erta", "OD", "Standing", "21", "17/12/26", "new", "Y"],
    ["17/12/26", "P9002", "900002", "BRAVO FEEDTAB TWO", "ICU2B", "Pip", "", "Standing", "", "", "off", ""],
    ["17/12/26", "P9002", "900002", "BRAVO FEEDTAB TWO", "ICU2B", "Fluco", "", "Standing", "", "", "off", ""]], asr)
ok("f6_no_delta_no_rows", X.as_list_rows(ST, CEN, AS, {"computed": False, "reason": "x"}, []) == []
   and X.as_list_rows(ST, CEN, AS, dict(DELTA, as_missing=True), []) == []
   and X.as_list_rows(ST, CEN, AS, dict(DELTA, today_date="2026-12-16"), []) == []
   and X.as_list_rows(ST, CEN, None, DELTA, []) == [])
dosey = copy.deepcopy(AS)
dosey["patients"][0]["orders"][0]["desc"] = "VANCOMYCIN %d MG IV" % 1000   # a description with a dose never reaches a cell
cells = [c for r in X.as_list_rows(ST, CEN, dosey, DELTA, ["900007"]) + wa + offr for c in r]
ok("f6_no_dose_no_dash", not [f for c in cells for f in checks_R.text_fails(c, "cell")] and len(cells) > 100, cells)
ahdr = X.EXTRA_TABS["Feed AS List"][0]
held = [ahdr] + [["16/12/26", "P9001", "900001", "A", "701", "Vanco", "q12h", "Standing", "11", "15/12/26", "unchanged", "", "16/12/26"]] * 3
ops, line, want = X.extra_ops("Feed AS List", asr, held, D)
ok("f6_append_after_held", not line and [o["range"] for o in ops] == ["'Feed AS List'!A5:M11"] and want["list_date"] == "17/12/26"
   and all(v[-1] == "'" + TODAY and v[0] == "'17/12/26" for v in ops[0]["values"]), ops)
after = written(ops, held)
ops2, _, want2 = X.extra_ops("Feed AS List", asr[:5], after["values"], D)   # a same-day rerun with fewer rows
ok("f6_same_day_rerun_in_place", [o["range"] for o in ops2] == ["'Feed AS List'!A5:M11"] and ops2[0]["values"][5:] == [[""] * 13] * 2
   and [v[:-1] for v in ops2[0]["values"][:5]] == [[X.cell(c) for c in r] for r in asr[:5]], ops2)
logged = [list(r) for r in after["values"]]
for r in logged[4:]:
    r[-1] = "16/12/26"   # the same list date, logged by yesterday's run (the list came in twice)
ops3, _, want3 = X.extra_ops("Feed AS List", asr, logged, D)
ok("f6_logged_earlier_nothing", ops3 == [] and want3.get("logged") == "earlier" and want3["rows"] == [], (ops3, want3))
ops4, line4, want4 = X.extra_ops("Feed AS List", asr, None, D)
ok("f6_not_read_line", "read 'Feed AS List'!A1:M50000 into in/feed_now/as_list.json and run post again" in line4 and "addSheet" in line4
   and ops4[0] == {"range": "'Feed AS List'!A1:M1", "values": [ahdr]} and ops4[1]["range"] == "'Feed AS List'!A2:M8", (ops4[:2], line4))
ok("f6_empty_nothing", X.extra_ops("Feed AS List", [], held, D)[0] == [])
# no AS row today (no delta): the tab is still created and headed (else it is never made and the read stays missing)
o0, l0, _ = X.extra_ops("Feed AS List", [], None, D)
o1, l1, _ = X.extra_ops("Feed AS List", [], [], D)
ok("f6_no_rows_header_anyway", o0 == o1 == [{"range": "'Feed AS List'!A1:M1", "values": [ahdr]}] and "addSheet" in l0 and l1 == "", (o0, o1, l0))
# the grid and read cap: a row past 50000 stops the feed with a clear FAIL text
try:
    X.extra_ops("Feed AS List", asr, [ahdr] + [["01/01/26"] + [""] * 12] * 49996, D)
    lim = ""
except X.TabLimit as e:
    lim = str(e)
ok("f6_row_cap", "row 50004 would pass its 50000 row grid" in lim, lim)
WA2 = dict(W_ALL, **{"Feed AS List": want})
T2 = dict(T_ALL, **{"Feed AS List": after})
ok("f6_feedcheck_match", check(WA2, tabs_dir("a1", T2)) == [], check(WA2, tabs_dir("a1", T2)))
bad = copy.deepcopy(T2)
del bad["Feed AS List"]["values"][6]
ok("f6_mismatch_missing_row", check(WA2, tabs_dir("a2", bad)) == ["Feed AS List list date 17/12/26: 6 row(s) in the tab, 7 expected"],
   check(WA2, tabs_dir("a2", bad)))
bad = copy.deepcopy(T2)
bad["Feed AS List"]["values"].append(list(bad["Feed AS List"]["values"][5]))
ok("f6_mismatch_duplicate", check(WA2, tabs_dir("a3", bad)) == ["Feed AS List list date 17/12/26: 8 row(s) in the tab, 7 expected"],
   check(WA2, tabs_dir("a3", bad)))
bad = copy.deepcopy(WA2)
bad["Feed AS List"]["as_inputs"] = False
ok("f6_mismatch_feed_without_as_inputs", any("ran without --as-today and --delta" in x for x in check(bad, tabs_dir("a5", T2))))
ok("f6_old_rows_not_checked", check(WA2, tabs_dir("a4", dict(T2, **{"Feed AS List": {"values": after["values"]}}))) == [])

# feedcheck from the command line with --tabs (and without: the six tabs only, as before)
fd = P("f6", "cli")
des8 = X.build(ST, CEN, None, {"specimens": []}, D)
base_now(fd, FP)
for t, (h, _, f) in X.TABS.items():   # every diffed tab as written
    u = X.stamp_at(h)
    J(os.path.join(fd, f + ".json"), {"values": [h] + [[X.bare(c) for c in r[:u]] + [TODAY] + [X.bare(c) for c in r[u:]] for r in des8[t]]})
for t, v in T2.items():
    J(os.path.join(fd, X.EXTRA_TABS[t][1] + ".json"), v)
J(P("f6", "desired.json"), des8)
J(P("f6", "tabs.json"), WA2)
fc = lambda *x: subprocess.run([PY, os.path.join(I, "idp11.py"), "feedcheck", P("f6", "desired.json"), fd, "--date", D] + list(x),
                               capture_output=True, text=True)
r1, r2 = fc("--tabs", P("f6", "tabs.json")), fc()
ok("f6_feedcheck_cli", r1.returncode == 0 and "FEED MATCH" in r1.stdout and r2.returncode == 0, r1.stdout + r1.stderr)
J(os.path.join(fd, "wa.json"), {"values": T2["Feed WA"]["values"][:-1]})
r3 = fc("--tabs", P("f6", "tabs.json"))
ok("f6_feedcheck_cli_mismatch", r3.returncode == 1 and "MISMATCH Feed WA row 8" in r3.stdout and "FEED FAILED" in r3.stdout, r3.stdout)

# the feed command end to end: the three op files and the desired file
n9 = P("f6", "now9")
base_now(n9, FP)
for h, f, _, _ in X.EXTRA_TABS.values():
    J(os.path.join(n9, f + ".json"), {"values": [h]})
J(P("f6", "as.json"), AS)
J(P("f6", "delta.json"), DELTA)
J(P("f6", "nts.json"), ["900007"])
rc, o = feed(n9, P("f6", "o9"), extra=["--as-today", P("f6", "as.json"), "--delta", P("f6", "delta.json"), "--new-to-service", P("f6", "nts.json")])
tw = json.load(open(P("f6", "o9", "feed_tabs_desired.json")))
ok("f6_feed_command", rc == 0 and "FEED TABS: rows Feed WA 7, Feed Off List 3, Feed AS List 7" in o and "FEED TAB " not in o
   and all(os.path.exists(P("f6", "o9", "tab_%s_ops.json" % f)) for f in ("wa", "off_list", "as_list"))
   and tw["Feed AS List"]["list_date"] == "17/12/26", o)
ok("f6_no_feed_changes_for_new_tabs", not [v for x in json.load(open(P("f6", "o9", "ops.json"))) if x["range"].startswith("'Feed Changes'")
                                          for v in x["values"] if v[2] in X.EXTRA_TABS])

# ======================================================================= F7 old state loading, finalize
old = copy.deepcopy(ST)
old.pop("off_list")
for r in old["patients"].values():
    r["synth"].pop("_wa", None)
ok("f7_old_state_empty_rows", X.wa_rows(old, {"P9001", "P9002"}) == [] and [r[5] for r in X.off_list_rows(old, CEN, D)] == ["", "", ""])
rc, o = feed(n9, P("f7", "o"), state=old)
ok("f7_old_state_feed_ok", rc == 0 and "Feed WA 0" in o, o)
SX = P("stage")
shutil.copytree(STAGE, SX)
r = subprocess.run([PY, os.path.join(I, "run.py"), "build", "--date", "2026-09-07", "--long-date", "07 September 2026", "--work", SX],
                   capture_output=True, text=True)
sn = json.load(open(os.path.join(SX, "out", "state_new.json")))
sys.path.insert(0, SX)
syn = load("synth_ft", os.path.join(SX, "synth.py"))
cen = json.load(open(os.path.join(SX, "out", "census.json")))
act = {c["pid"] for c in cen["patients"]}
ok("f7_finalize_keeps_wa", r.returncode == 0 and all(sn["patients"][p]["synth"].get("_wa") == list(syn.WA.get(p) or []) for p in act)
   and any(sn["patients"][p]["synth"].get("_wa") for p in act), r.stdout[-800:])
ok("f7_finalize_off_list", sn.get("off_list") == {"date": "2026-09-07", "lines": {o["pid"]: syn.SIGNED_OFF[o["pid"]] for o in cen["cs_id_offlist"]}}
   and sn["off_list"]["lines"], sn.get("off_list"))
ok("f7_slimmed_records_drop_wa", all("_wa" not in (rec.get("synth") or {}) for p, rec in sn["patients"].items() if p not in act))

# ======================================================================= F8 run.py post on the stage
r = subprocess.run([PY, os.path.join(I, "run.py"), "post", "--date", "2026-09-07", "--work", SX], capture_output=True, text=True)
idx = open(os.path.join(SX, "out", "post_ops", "INDEX.txt")).read()
names = sorted(os.listdir(os.path.join(SX, "out", "post_ops")))
ok("f8_post_ok", r.returncode == 0 and "STAGE OK: post" in r.stdout, r.stdout[-1500:])
# right after the feed ops and before Feed Schema and Meta (Meta last_run is the 'feed complete' signal Gemini waits for)
ok("f8_files_after_feed_ops", [n[3:] for n in names if n != "INDEX.txt"][:5] == ["feed_ops.json", "feed_wa.json", "feed_off_list.json",
                                                                                "feed_as_list.json", "feed_schema.json"]
   and names[-2:] == ["12_state_parts.json", "INDEX.txt"] and "FEED MATCH (its Meta op is replaced by 05)" in idx, names)
nn = {n[3:-5]: n[:2] for n in names if n != "INDEX.txt"}
ok("f8_match_verify_on_the_last", re.search(r"\n%s \| %s_feed_as_list\.json \| .*then re-read the Feed tabs \(.*'Feed AS List'!A1:M50000 -> as_list\.json\) "
                                            r"and run idp11\.py feedcheck out/feed/feed_desired\.json in/feed_now --date 2026-09-07 --tabs "
                                            r"out/feed/feed_tabs_desired\.json: FEED MATCH" % (nn["feed_as_list"], nn["feed_as_list"]), idx)
   and "--tabs" not in idx.split("\n%s | " % nn["feed_wa"])[0], idx)
ok("f8_reads_rows", all(("%s | %s_%s.json | ops 1..1 | get_values '%s'!" % (nn[w], nn[w], w, t)) in idx for w, _, t in RUN.FEED_TAB_FILES), idx)
ok("f8_no_tab_block_when_read", "FEED TABS (" not in idx and "FIRST see FEED TABS" not in idx)
ok("f8_mismatch_remedy", "A mismatch: re-read the three schema 8 tabs into in/feed_now, run python3 $T/idp11.py feed out/state_new.json "
   "out/census.json" in idx and "--as-today in/as_today.json --delta out/delta.json --new-to-service out/new_to_service.json "
   "--tabs-now in/feed_now once, then write the ops of out/feed/tab_<file>_ops.json" in idx, idx)
op = json.load(open(os.path.join(SX, "out", "post_ops", "%s_feed_off_list.json" % nn["feed_off_list"])))
ok("f8_off_list_op", op[0]["range"] == "'Feed Off List'!A1:G3" and [v[5] for v in op[0]["values"][1:]] == [syn.SIGNED_OFF[o["pid"]] for o in cen["cs_id_offlist"]], op)
# a schema 7 read with no new tab read: post OK, the FEED TABS block names what the writer does first
SY = P("stage7")
shutil.copytree(SX, SY)
for d in ("feed_now", "feed_before"):
    for f in ("wa", "off_list", "as_list"):
        p = os.path.join(SY, "in", d, f + ".json")
        if os.path.exists(p):
            os.remove(p)
    p = os.path.join(SY, "in", d, "patients.json")
    if os.path.exists(p):
        v = json.load(open(p))
        v["values"][0] = OLD_FP
        J(p, v)
r = subprocess.run([PY, os.path.join(I, "run.py"), "post", "--date", "2026-09-07", "--work", SY], capture_output=True, text=True)
idx7 = open(os.path.join(SY, "out", "post_ops", "INDEX.txt")).read() if r.returncode == 0 else ""
ok("f8_schema7_read_post_ok_tab_block", r.returncode == 0
   and "\nFEED TABS (before op 1 of 01_feed_ops.json; nothing is written yet): load the tool with ToolSearch "
       "select:mcp__Google_Sheets__update_spreadsheet,mcp__Google_Sheets__batch_clear_values" in idx7
   and "\n01 | 01_feed_ops.json | IDP Feed <id: spec section 2> | 5 call(s) | FIRST see FEED TABS below; then chkw" in idx7
   and all(("\n%s: no tab '%s' on the feed: update_spreadsheet " % (t, t)) in idx7 for t in X.EXTRA_TABS)
   and "FIRST see FEED TABS" not in idx7.split("\n02 | ")[1].split("\n\n")[0]
   and "  feed: FEED NOTE: the Feed Patients read has no" in r.stdout, r.stdout[-1500:] + idx7[-2500:])
# the migration day: AC and AD may lie past a 28 column grid; the writer widens it first, once (appendDimension)
ok("f8_schema7_read_grid_line", "\nFeed Patients grid (one time; nothing to do once it has 31 columns): before op 1 of the feed ops "
   "the writer runs get_spreadsheet on the feed; 'Feed Patients' gridProperties.columnCount under 31: update_spreadsheet "
   "{\"appendDimension\"" in idx7 and "Feed Patients grid" not in idx, idx7[:3000])


def apply_tab_ops(work, nn_of):
    """Emulate the writer: every schema 8 tab file of out/post_ops written onto in/feed_now/<file>.json, read back."""
    for what, fname, tab in RUN.FEED_TAB_FILES:
        if what not in nn_of:
            continue
        ops_ = json.load(open(os.path.join(work, "out", "post_ops", "%s_%s.json" % (nn_of[what], what))))
        p_ = os.path.join(work, "in", "feed_now", fname + ".json")
        base = X.extra_read(os.path.dirname(p_), fname) or []
        J(p_, written(ops_, base))


def post_names(work):
    return {n[3:-5]: n[:2] for n in os.listdir(os.path.join(work, "out", "post_ops")) if n != "INDEX.txt"}


# A (review 17.12.2026): the migration day, tabs not read; the writer creates them (empty reads), post runs again from
# in/feed_now (in/feed_before is prep's snapshot and never sees them)
for f in ("wa", "off_list", "as_list"):
    J(os.path.join(SY, "in", "feed_now", f + ".json"), {"range": "'%s'!A1:A2" % f, "majorDimension": "ROWS"})
r = subprocess.run([PY, os.path.join(I, "run.py"), "post", "--date", "2026-09-07", "--work", SY], capture_output=True, text=True)
idx7b = open(os.path.join(SY, "out", "post_ops", "INDEX.txt")).read() if r.returncode == 0 else ""
n7 = post_names(SY)
a7 = json.load(open(os.path.join(SY, "out", "post_ops", "%s_feed_as_list.json" % n7.get("feed_as_list", "xx")))) if "feed_as_list" in n7 else []
ok("a_rerun_after_addsheet_reads_feed_now", r.returncode == 0 and "FEED TABS (" in idx7b and "no tab 'Feed WA'" not in idx7b
   and a7 and a7[0]["range"].startswith("'Feed AS List'!A1:M") and a7[0]["values"][0] == X.EXTRA_TABS["Feed AS List"][0],
   (r.stdout[-800:], idx7b[-1500:], a7[:1]))
# an in-day rerun: the tabs as the first post wrote them are in in/feed_now; fewer rows today must blank the rest
SR = P("stage_rerun")
shutil.copytree(SX, SR)
n0 = post_names(SR)
apply_tab_ops(SR, n0)
first_as = json.load(open(os.path.join(SR, "out", "post_ops", "%s_feed_as_list.json" % n0["feed_as_list"])))
st_ = json.load(open(os.path.join(SR, "out", "state_new.json")))
wpid = next(p_ for p_ in sorted(st_["patients"]) if len((st_["patients"][p_].get("synth") or {}).get("_wa") or []) >= 2)
st_["patients"][wpid]["synth"]["_wa"] = st_["patients"][wpid]["synth"]["_wa"][:-1]   # one WA line fewer
json.dump(st_, open(os.path.join(SR, "out", "state_new.json"), "w"))
ast = json.load(open(os.path.join(SR, "in", "as_today.json")))
pk = next(q for q in ast["patients"] if len(q.get("orders") or []) >= 1 and not any(x["mrn"] == q["mrn"] for x in json.load(open(os.path.join(SR, "out", "delta.json"))).get("new") or []))
pk["orders"] = pk["orders"][:-1]   # one AS order fewer
json.dump(ast, open(os.path.join(SR, "in", "as_today.json"), "w"))
r = subprocess.run([PY, os.path.join(I, "run.py"), "post", "--date", "2026-09-07", "--work", SR], capture_output=True, text=True)
n1 = post_names(SR)
wa1 = json.load(open(os.path.join(SR, "out", "post_ops", "%s_feed_wa.json" % n1["feed_wa"])))
as1 = json.load(open(os.path.join(SR, "out", "post_ops", "%s_feed_as_list.json" % n1["feed_as_list"])))
wrows = [v for o_ in wa1 for v in o_["values"]]
arows = [v for o_ in as1 for v in o_["values"]]
first_rng = first_as[0]["range"]
ok("a_rerun_as_list_in_place", r.returncode == 0 and [o_["range"] for o_ in as1] == [first_rng] and arows[-1] == [""] * 13
   and sum(1 for v in arows if any(v)) == sum(1 for o_ in first_as for v in o_["values"]) - 1, (r.stdout[-600:], [o_["range"] for o_ in as1], first_rng))
ok("a_rerun_wa_blanks_to_feed_now", wrows[-1] == [""] * 6 and len(wrows) == len(X.extra_read(os.path.join(SR, "in", "feed_now"), "wa")), len(wrows))
apply_tab_ops(SR, n1)
tc = X.tabs_check(json.load(open(os.path.join(SR, "out", "feed", "feed_tabs_desired.json"))), os.path.join(SR, "in", "feed_now"))
ok("a_rerun_tabs_match", tc == [], tc)
# schema 8 live and a new tab read missing: the run.py gate stops prep and post
SZ = P("stage8")
shutil.copytree(SX, SZ)
for d in ("feed_now", "feed_before"):
    p = os.path.join(SZ, "in", d, "as_list.json")
    if os.path.exists(p):
        os.remove(p)
r = subprocess.run([PY, os.path.join(I, "run.py"), "post", "--date", "2026-09-07", "--work", SZ], capture_output=True, text=True)
ok("f8_live_missing_read_stage_fail", r.returncode == 1 and "STAGE FAIL: feed reads" in r.stdout and "as_list.json missing" in r.stdout, r.stdout[-800:])

# ======================================================================= F9 the differential filter, and against the code before
ok("f9_filter_plain_outputs_unchanged", pinned_tree.without_feed_tabs({"out/a.json": b"1", "out/post_ops/INDEX.txt": b"x"})
   == {"out/a.json": b"1", "out/post_ops/INDEX.txt": b"x"})
syn_out = {
    "out/state_new.json": json.dumps({"off_list": {}, "patients": {"P1": {"synth": {"_wa": ["a"], "x": 1}}}}).encode(),
    "out/feed/tab_wa_ops.json": b"[]", "out/feed/feed_tabs_desired.json": b"{}",
    "out/post_ops/08_short_points.json": b"[1]", "out/post_ops/09_feed_wa.json": b"[1]", "out/post_ops/10_feed_as_list.json": b"[1, 2]",
    "out/post_ops/11_state_parts.json": b"[]",
    "out/post_ops/INDEX.txt": ("NN | file | target | calls | verify\n08 | 08_short_points.json | x\n09 | 09_feed_wa.json | x\n"
                               "10 | 10_feed_as_list.json | x\n11 | 11_state_parts.json | y (its Meta op is replaced by 11)\n\nREADS (4 get_values for 5 op(s)): NN | file\n"
                               "09 | 09_feed_wa.json | ops 1..1 | get_values 'Feed WA'!A1:F2 | z\n"
                               "01 | 01_feed_ops.json | ops 1..1 | get_values 'Feed Patients'!A2:AD12 | chkw-range out/post_ops/01_feed_ops.json 1 1 in/readback/01_1-1.json\n"
                               "\nFEED TABS (1 tab(s) not read): NN | file | first\n10 | 10_feed_as_list.json | do\n\nA failed write").encode()}
f = pinned_tree.without_feed_tabs(syn_out)
ok("f9_filter", sorted(f) == ["out/post_ops/08_short_points.json", "out/post_ops/09_state_parts.json", "out/post_ops/INDEX.txt", "out/state_new.json"]
   and json.loads(f["out/state_new.json"]) == {"patients": {"P1": {"synth": {"x": 1}}}}
   and f["out/post_ops/INDEX.txt"].decode() == ("NN | file | target | calls | verify\n08 | 08_short_points.json | x\n09 | 09_state_parts.json | y (its Meta op is replaced by 09)\n\n"
                                                "READS (3 get_values for 2 op(s)): NN | file\n01 | 01_feed_ops.json | ops 1..1 | get_values "
                                                "'Feed Patients'!A2:AB12 | chkw-range out/post_ops/01_feed_ops.json 1 1 in/readback/01_1-1.json\n\nA failed write"),
   {k: v[:600] for k, v in f.items()})

ref = pinned_tree.BEFORE_FEED_TABS
MAIN = pinned_tree.extract(_REPO, ref, P("main_tree"), paths=())


def outputs(d):
    res = {}
    for root, dirs, fs in os.walk(d):
        dirs[:] = [x for x in dirs if x not in ("stage_logs", "readback")]
        for fn in fs:
            res[os.path.relpath(os.path.join(root, fn), d)] = open(os.path.join(root, fn), "rb").read()
    return res


def stage(tk, dd, fp_hdr=None):
    """build and post on a fresh copy of the stage (Feed Patients read with header fp_hdr when given)."""
    shutil.rmtree(dd, ignore_errors=True)
    shutil.copytree(STAGE, dd)
    if fp_hdr:
        for d in ("feed_now", "feed_before"):
            p = os.path.join(dd, "in", d, "patients.json")
            if os.path.exists(p):
                v = json.load(open(p))
                v["values"][0] = fp_hdr
                J(p, v)
    res = {}
    for st, args in (("build", ["build", "--date", "2026-09-07", "--long-date", "07 September 2026"]), ("post", ["post", "--date", "2026-09-07"])):
        r = subprocess.run([PY, os.path.join(tk, "run.py")] + args + ["--work", dd], capture_output=True, text=True)
        res[st] = (r.returncode, outputs(dd), r.stdout + r.stderr)
        if r.returncode:
            break
    return res


if MAIN:
    # the code before reads a schema 7 Feed Patients tab; this code a schema 8 one (the migration itself is F3)
    m1, m2, br = stage(MAIN, P("d_main1"), OLD_FP), stage(MAIN, P("d_main2"), OLD_FP), stage(I, P("d_branch"))
    for st in ("build", "post"):
        mo, m2o, bo = (pinned_tree.without_short_points(x[st][1]) for x in (m1, m2, br))
        noisy = {k for k in set(mo) | set(m2o) if mo.get(k) != m2o.get(k)}
        noisy |= {k for k in set(mo) | set(bo) if k.startswith("in/")}   # the input read differs by its header (7 vs 8) on purpose
        diff = sorted(k for k in set(mo) | set(bo) if k not in noisy and mo.get(k) != bo.get(k))
        print("DIFF vs %s (%s): %d files compared, %d left out (%s), %d differences"
              % (ref[:7], st, len(set(mo) - noisy), len(noisy), ", ".join(sorted(noisy))[:300], len(diff)))
        ok("f9_%s_identical" % st, m1[st][0] == br[st][0] == 0 and not diff,
           (diff[:10], [(k, mo.get(k, b"")[:300], bo.get(k, b"")[:300]) for k in diff[:2]], m1[st][2][-300:], br[st][2][-300:]))
else:
    print(pinned_tree.skip_note(ref, "f9"))

print("FEED TABS TESTS OK")
