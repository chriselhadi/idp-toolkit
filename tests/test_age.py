#!/usr/bin/env python3
"""Age comes from the pharmacy AS list (Chris, 30.11.2026), fictional data only.

Usage: test_age.py <toolkit idp/idp dir> <workdir> <day-1 run dir> <day-2 run dir of the e2e run>
Prints "CHECK <name> OK" per check; exit 1 on the first failure.

  1. match.age_from_as: the AS row with the patient's MRN gives the age (it replaces an age the name match took
     from another row); a name matched AS row under another MRN gives none; no AS age keeps the one-liner's age;
     the source is recorded.
  2. match.one_liner_age reads the prefix only.
  3. match.py on the day-2 fixture with one AS age changed: census age and age_source, the packet AGE line.
  4. validate_synth: a one_liner age prefix that differs from the AS age is a WARN [note] age line, never an error;
     run.write_age_items turns it into out/run_items_build.txt; a matching prefix raises nothing.
  5. idp11.feed_age and ams_blocks.prefill: the AS age wins over the AMS block; no AS age keeps the block's age; a
     cosmetic difference ('70 Y'), a finalised block and an age under 1 year leave the cell as it is.
  6. run.merge_run_items (post) puts out/run_items_build.txt into out/run_items_all.txt.
  7. A rule B re-entry from a Cs ID handoff row gets the AS age by MRN (age_from_as runs after step 2b).
  8. --as-missing: the age comes from the last AS list by MRN, no orders from it.
"""
import json, os, shutil, subprocess, sys

I, W, D1, D2 = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
sys.path.insert(0, I)
_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if not os.path.isabs(W) or os.path.abspath(W) in (_REPO, os.path.dirname(_REPO), "/") or os.path.abspath(W).startswith(_REPO + os.sep):
    sys.exit("refusing workdir %r: give an absolute path outside the repository (it is deleted first)" % W)
shutil.rmtree(W, ignore_errors=True)
os.makedirs(W)


def ok(name, cond, detail=""):
    if not cond:
        print("CHECK %s FAILED%s" % (name, (": " + detail) if detail else ""))
        sys.exit(1)
    print("CHECK %s OK" % name)


import match  # noqa: E402

# ---------------- 1. age_from_as ----------------


class Reg:
    def __init__(self, p):
        self.p = p


reg = Reg({
    "P1": {"name": "Ann Example", "mrn": "900001", "synth": {"one_liner": "60F, DM2; adm 01/11; IM: none."}},
    "P2": {"name": "Ben Example", "mrn": "900002", "synth": {"one_liner": "50M; adm 01/11; IM: none."}},
    "P3": {"name": "Cal Example", "mrn": "", "synth": {"one_liner": "44M; adm 01/11; IM: none."}},
    "P4": {"name": "Dee Example", "mrn": "", "synth": {"one_liner": "81F; adm 01/11; IM: none."}},
    "P5": {"name": "Eve Example", "mrn": "900005", "synth": {}},
    "P6": {"name": "Fay Example", "mrn": "900006", "synth": {"one_liner": "72F; adm 01/11; IM: none."}},
    "P7": {"name": "Gus Example", "mrn": "900007", "synth": {"one_liner": "Infant, bronchiolitis; IM: none."}},
    "P8": {"name": "Hal Example", "mrn": "0900-008", "synth": {}},
    "P9": {"name": "Ivy Example", "mrn": "900009", "synth": {}},
    "PA": {"name": "Jon Example", "mrn": "", "synth": {"one_liner": "33M; IM: none."}},
})
census = {
    "P1": {"pid": "P1", "mrn": "900001", "as_age": "61", "as_age_mrn": "900099", "as_admission": "2026-01-01",
           "room": "999", "room_source": "as"},                                      # name match took another row
    "P2": {"pid": "P2", "mrn": "900002", "as_age": "70", "as_age_mrn": "900077"},   # AS row under another MRN only
    "P3": {"pid": "P3", "mrn": "", "as_age": "45", "as_age_mrn": "900003"},         # no MRN known: the name match
    "P4": {"pid": "P4", "mrn": ""},                                                  # not on the AS list
    "P5": {"pid": "P5", "mrn": "900005"},                                            # nothing anywhere
    "P6": {"pid": "P6", "mrn": "900006"},                                            # '72 Years 3 Months'
    "P7": {"pid": "P7", "mrn": "900007"},                                            # an infant: '0 Y 10 M'
    "P8": {"pid": "P8", "mrn": "0900-008"},                                          # MRN written another way
    "P9": {"pid": "P9", "mrn": "900009", "as_age": "?", "as_age_mrn": "900099"},    # '?' under another MRN: no drop
    "PA": {"pid": "PA", "mrn": "", "as_age": "unknown", "as_age_mrn": "900010"},    # does not parse: kept, no drop
}
as_list = {"patients": [{"name": "ANN EXAMPLE", "mrn": "900001", "age": "72 Y", "admission_date": "2026-11-20",
                         "crcl": "55", "orders": [{"drug": "Mero"}], "standing_drugs": ["Mero"], "room": "708", "group": "7th floor"},
                        {"name": "BEN EXEMPLAR", "mrn": "900077", "age": "70"},
                        {"name": "NO AGE ROW", "mrn": "900005", "age": ""},
                        {"name": "FAY EXAMPLE", "mrn": "900006", "age": "72 Years 3 Months"},
                        {"name": "GUS EXAMPLE", "mrn": "900007", "age": "0 Y 10 M"},
                        {"name": "HAL EXAMPLE", "mrn": "900008", "age": "64"}]}
n = match.age_from_as(census, reg, as_list)
g = lambda pid, k: (census.get(pid) or {}).get(k)
ok("age_mrn_wins", g("P1", "age") == 72 and g("P1", "age_source") == "AS list (MRN)" and g("P1", "as_age") == "72 Y", json.dumps(census.get("P1")))
ok("age_mrn_row_facts", g("P1", "as_admission") == "2026-11-20" and g("P1", "as_crcl") == "55" and g("P1", "room") == "708"
   and g("P1", "as_standing") == ["Mero"], json.dumps(census.get("P1")))
ok("age_other_mrn_dropped", g("P2", "age") == 50 and g("P2", "age_source") == "one-liner" and g("P2", "as_age") is None, json.dumps(census.get("P2")))
ok("age_name_match_kept", g("P3", "age") == 45 and g("P3", "age_source") == "AS list (name)", json.dumps(census.get("P3")))
ok("age_kept_as_given", g("P4", "age") == 81 and g("P4", "age_source") == "one-liner", json.dumps(census.get("P4")))
ok("age_none", g("P5", "age") is None and g("P5", "age_source") == "", json.dumps(census.get("P5")))
ok("age_years_and_months", g("P6", "age") == 72 and g("P6", "age_source") == "AS list (MRN)", json.dumps(census.get("P6")))
ok("age_infant_kept_raw", g("P7", "age") is None and g("P7", "age_source") == "" and g("P7", "as_age") == "0 Y 10 M", json.dumps(census.get("P7")))
ok("age_mrn_format", g("P8", "age") == 64 and g("P8", "age_source") == "AS list (MRN)", json.dumps(census.get("P8")))
ok("age_question_mark_not_dropped", g("P9", "as_age") is None and g("P9", "age_source") == "", json.dumps(census.get("P9")))
ok("age_unparsed_kept", g("PA", "as_age") == "unknown" and g("PA", "age") == 33 and g("PA", "age_source") == "one-liner", json.dumps(census.get("PA")))
ok("age_counts", n.get("replaced") == 1 and n.get("dropped") == 1 and n.get("AS list (MRN)") == 3, json.dumps(n))

# ---------------- 2. one_liner_age, age_int, mrn_norm ----------------
ok("one_liner_prefix", match.one_liner_age("72M, HTN; adm 01/11") == 72 and match.one_liner_age("80 yo F, CKD") == 80
   and match.one_liner_age("72-year-old man, HTN") == 72 and match.one_liner_age("72 year old F") == 72
   and match.one_liner_age("HTN, son 45M; adm 01/11") is None and match.one_liner_age("") is None)
ok("age_int", match.age_int("72 Y") == 72 and match.age_int(72) == 72 and match.age_int("?") is None and match.age_int("") is None
   and match.age_int("72 Years 3 Months") == 72 and match.age_int("72Y 4M 3D") == 72 and match.age_int("40 yrs") == 40
   and match.age_int("15 D") is None and match.age_int("3mo") is None and match.age_int("0 Y 10 M") is None
   and match.age_int("10 mo") is None and match.age_int("unknown") is None)
ok("mrn_norm", match.mrn_norm("MRN 0900-008") == match.mrn_norm("900008") and match.mrn_differs("900008", "900009")
   and not match.mrn_differs("", "900009"))

# ---------------- 3. match.py on the day-2 fixture ----------------
M = os.path.join(W, "match")
shutil.copytree(os.path.join(D2, "in"), os.path.join(M, "in"))
asp = os.path.join(M, "in", "as_today.json")
a = json.load(open(asp, encoding="utf-8"))
alpha = [p for p in a["patients"] if p["mrn"] == "100001"]
ok("fixture_alpha_on_as", bool(alpha) and all(p.get("age") == "70" for p in alpha))
for p in alpha:
    p["age"] = "71"                      # the AS list says 71; the handoff and the one_liner say 70
json.dump(a, open(asp, "w", encoding="utf-8"))
wp = os.path.join(M, "in", "wards.json")
wr = json.load(open(wp, encoding="utf-8"))
for x in wr:
    if x.get("name") == "Alpha Tester One":
        x["text"] = "70M, HTN, CKD3 | Mero q8h since 03/09"      # the handoff states the age in its text
json.dump(wr, open(wp, "w", encoding="utf-8"))
r = subprocess.run([sys.executable, os.path.join(I, "match.py"), os.path.join(D1, "out", "state_new.json"), "in/as_today.json",
                    "in/wards.json", "in/ams.json", "out", "--date", "07.09.2026", "--roster", "in/roster.txt",
                    "--update-text", "in/id_email.txt", "in/service_list.json"], cwd=M, capture_output=True, text=True)
ok("match_runs", r.returncode == 0, r.stdout[-500:] + r.stderr[-1500:])
cen = json.load(open(os.path.join(M, "out", "census.json"), encoding="utf-8"))
A1 = next((c for c in cen.get("patients", []) if c.get("name") == "Alpha Tester One"), {})
ok("census_age_from_as", A1.get("age") == 71 and A1.get("age_source") == "AS list (MRN)", "%s %s" % (A1.get("age"), A1.get("age_source")))
ok("census_age_as_given", all(c.get("age_source") in ("one-liner", "") for c in cen.get("patients", []) if not c.get("mrn")))
pk = open(os.path.join(M, "out", "packets.txt"), encoding="utf-8").read()
ok("packet_age_line", "AGE: 71 (AS list (MRN);" in pk)
ok("no_kept_apart_within_a_year", "kept apart" not in open(os.path.join(M, "out", "flags.txt"), encoding="utf-8").read()
   and not A1.get("orphan"), "ward row 70M not linked to an AS age of 71")
# the AS list says 80, the handoff row 70M: the row is kept apart and the flag says the handoff age may be wrong
M2 = os.path.join(W, "match80")
shutil.copytree(M, M2)
a2 = json.load(open(os.path.join(M2, "in", "as_today.json"), encoding="utf-8"))
for p in a2["patients"]:
    if p["mrn"] == "100001":
        p["age"] = "80"
json.dump(a2, open(os.path.join(M2, "in", "as_today.json"), "w", encoding="utf-8"))
r = subprocess.run([sys.executable, os.path.join(I, "match.py"), os.path.join(D1, "out", "state_new.json"), "in/as_today.json",
                    "in/wards.json", "in/ams.json", "out", "--date", "07.09.2026", "--roster", "in/roster.txt",
                    "--update-text", "in/id_email.txt", "in/service_list.json"], cwd=M2, capture_output=True, text=True)
fl = open(os.path.join(M2, "out", "flags.txt"), encoding="utf-8").read()
ok("handoff_age_kept_apart_flag", r.returncode == 0 and ("age: %s Alpha Tester One: a floors handoff row with a similar name states age 70, "
                                                         "the AS list says 80: kept apart" % A1.get("pid")) in fl, fl[-800:])

# ---------------- 4. validate_synth and the run item ----------------
synth = os.path.join(D2, "synth.py")
r = subprocess.run([sys.executable, os.path.join(I, "validate_synth.py"), synth, os.path.join(M, "out", "census.json"), "2026-09-07"],
                   capture_output=True, text=True)
lines = [l for l in r.stdout.splitlines() if l.startswith("WARN [note] age: ")]
ok("validate_age_not_error", r.returncode == 0 and " 0 errors" in r.stdout, r.stdout[-800:])
ok("validate_age_warn", len(lines) == 1 and "Alpha Tester One (708B, %s): one_liner says 70, the AS list says 71 (AS list (MRN))" % A1.get("pid") in lines[0]
   and "\u2014" not in lines[0] and "\u2013" not in lines[0], "\n".join(lines))
r0 = subprocess.run([sys.executable, os.path.join(I, "validate_synth.py"), synth, os.path.join(D2, "out", "census.json"), "2026-09-07"],
                    capture_output=True, text=True)
ok("validate_age_match_silent", "WARN [note] age:" not in r0.stdout and r0.returncode == 0, r0.stdout[-500:])
import run  # noqa: E402
S = run.Stage("build", M)
k = run.write_age_items(S, r.stdout)
items = open(os.path.join(M, "out", "run_items_build.txt"), encoding="utf-8").read()
ok("run_item_written", k == 1 and items.startswith("[note] age: Alpha Tester One (708B, ") and items.count("\n") == 1, items)
import recon  # noqa: E402
route, _ = recon.run_item_route(items.strip())
ok("run_item_routes_to_note", route == "note", route)
run.write_age_items(S, r0.stdout)
ok("run_item_cleared", open(os.path.join(M, "out", "run_items_build.txt"), encoding="utf-8").read() == "")

# ---------------- 5. Feed Age and the AMS block ----------------
import idp11  # noqa: E402
ok("feed_age_as", idp11.feed_age({"age": 71, "age_source": "AS list (MRN)"}, "70") == "71")
ok("feed_age_as_given", idp11.feed_age({"age": 70, "age_source": "one-liner"}, "69") == "69")
import ams_rows as AR  # noqa: E402
import ams_blocks  # noqa: E402
row = [""] * AR.COLS
row[AR.C_AGE - 1] = "70"
b = AR.Block([row], [[None] * AR.COLS], None)
ams_blocks.prefill(b, {"age": 71, "age_source": "AS list (MRN)", "as_age": "71"})
ok("ams_age_corrected", b.cells[0][AR.C_AGE - 1] == "71" and "Age from the AS list (was 70)" in b.log, json.dumps(b.log))
row = [""] * AR.COLS
row[AR.C_AGE - 1] = "70"
b = AR.Block([row], [[None] * AR.COLS], None)
ams_blocks.prefill(b, {"age": 70, "age_source": "one-liner"})
ok("ams_age_kept", b.cells[0][AR.C_AGE - 1] == "70" and not b.log, json.dumps(b.log))


def block(age):
    r = [""] * AR.COLS
    r[AR.C_AGE - 1] = age
    return AR.Block([r], [[None] * AR.COLS], None)


b = block("70 Y")
ams_blocks.prefill(b, {"age": 70, "age_source": "AS list (MRN)", "as_age": "70"})
ok("ams_age_cosmetic_no_change", b.cells[0][AR.C_AGE - 1] == "70 Y" and not b.changed and not b.log, json.dumps(b.log))
b = block("70")
ams_blocks.prefill(b, {"age": 71, "age_source": "AS list (MRN)", "as_age": "71"}, finalised=True)
ok("ams_age_finalised_kept", b.cells[0][AR.C_AGE - 1] == "70" and not b.log, json.dumps(b.log))
b = block("10 mo")
ams_blocks.prefill(b, {"age": None, "age_source": "", "as_age": "0 Y 10 M"})
ok("ams_age_infant_kept", b.cells[0][AR.C_AGE - 1] == "10 mo" and not b.log, json.dumps(b.log))
b = block("10 mo")
ams_blocks.prefill(b, {"age": 1, "age_source": "AS list (MRN)", "as_age": "1"})
ok("ams_age_subyear_cell_kept", b.cells[0][AR.C_AGE - 1] == "10 mo" and not b.log, json.dumps(b.log))

# ---------------- 6. post: run_items_build.txt reaches run_items_all.txt ----------------
P6 = os.path.join(W, "post_items")
os.makedirs(os.path.join(P6, "out"))
for f, t in (("run_items_prep.txt", "[note] chain item\n"), ("run_items_build.txt", "[note] age: Ann Example (708, P1): one_liner says 70\n"),
             ("run_items.txt", "[membership] agent item\n")):
    open(os.path.join(P6, "out", f), "w", encoding="utf-8").write(t)
S6 = run.Stage("post", P6)
ok("post_merges_build_items", run.merge_run_items(S6) and open(os.path.join(P6, "out", "run_items_all.txt"), encoding="utf-8").read()
   == "[note] chain item\n[note] age: Ann Example (708, P1): one_liner says 70\n[membership] agent item\n")
open(os.path.join(P6, "out", "run_items_build.txt"), "w").write("")
os.remove(os.path.join(P6, "out", "run_items_prep.txt")); os.remove(os.path.join(P6, "out", "run_items.txt"))
ok("post_no_items", run.merge_run_items(S6) is False)


def run_match(d, extra=()):
    return subprocess.run([sys.executable, os.path.join(I, "match.py"), os.path.join(d, "state.json"), "in/as_today.json",
                           "in/wards.json", "in/ams.json", "out", "--date", "07.09.2026", "--roster", "in/roster.txt",
                           "--update-text", "in/id_email.txt", "in/service_list.json"] + list(extra), cwd=d, capture_output=True, text=True)


# ---------------- 7. rule B re-entry from a Cs ID handoff row gets the AS age by MRN ----------------
RB = os.path.join(W, "reentry")
shutil.copytree(os.path.join(D2, "in"), os.path.join(RB, "in"))
st = json.load(open(os.path.join(D1, "out", "state_new.json"), encoding="utf-8"))
cpid = next((k for k, v in st.get("patients", {}).items() if v.get("name") == "Charlie Tester Three"), None)
ok("fixture_charlie", cpid is not None)
st["patients"][cpid].update(active=False, archived="2026-09-05", archived_reason="signed off (test)")
json.dump(st, open(os.path.join(RB, "state.json"), "w", encoding="utf-8"))
ro = os.path.join(RB, "in", "roster.txt")
_keep = [l for l in open(ro, encoding="utf-8") if "Charlie Tester Three" not in l]
open(ro, "w", encoding="utf-8").write("".join(_keep))
em = os.path.join(RB, "in", "id_email.txt")
_keep = [l for l in open(em, encoding="utf-8") if "Charlie" not in l]
open(em, "w", encoding="utf-8").write("".join(_keep))
wp = os.path.join(RB, "in", "wards.json")
wr = json.load(open(wp, encoding="utf-8"))
wr.append({"doc": "floors", "section": "", "room": "425", "name": "Charlie Tester Three", "cells": {"HDR": "80M"},
           "text": "07/09: ID consulted again, fever", "dated_lines": [], "id_consult": True, "uc_id": False, "active": []})
json.dump(wr, open(wp, "w", encoding="utf-8"))
r = run_match(RB)
ok("reentry_match_runs", r.returncode == 0, r.stdout[-500:] + r.stderr[-1500:])
cen = json.load(open(os.path.join(RB, "out", "census.json"), encoding="utf-8"))
C3 = next((c for c in cen.get("patients", []) if c.get("pid") == cpid), {})
fl = open(os.path.join(RB, "out", "flags.txt"), encoding="utf-8").read()
ok("reentry_by_handoff", "re-entered: %s handoff" % cpid in fl and str(C3.get("reentered", "")).startswith("handoff"), fl[-800:])
ok("reentry_age_from_as", C3.get("age") == 80 and C3.get("age_source") == "AS list (MRN)", json.dumps({k: C3.get(k) for k in ("age", "age_source", "mrn")}))

# ---------------- 8. --as-missing: ages from the last list ----------------
AM = os.path.join(W, "as_missing")
shutil.copytree(os.path.join(D2, "in"), os.path.join(AM, "in"))
shutil.copy(os.path.join(D1, "out", "state_new.json"), os.path.join(AM, "state.json"))
y = json.load(open(os.path.join(AM, "in", "as_today.json"), encoding="utf-8"))
for p in y.get("patients", []):
    if p.get("mrn") == "100001":
        p["age"] = "71"
json.dump(y, open(os.path.join(AM, "in", "as_yday.json"), "w", encoding="utf-8"))
r = subprocess.run([sys.executable, os.path.join(I, "match.py"), os.path.join(AM, "state.json"), "MISSING", "in/wards.json",
                    "in/ams.json", "out", "--date", "07.09.2026", "--roster", "in/roster.txt", "--update-text", "in/id_email.txt", "in/service_list.json",
                    "--as-yday", "in/as_yday.json", "--as-missing"], cwd=AM, capture_output=True, text=True)
ok("as_missing_match_runs", r.returncode == 0, r.stdout[-500:] + r.stderr[-1500:])
cen = json.load(open(os.path.join(AM, "out", "census.json"), encoding="utf-8"))
AA = next((c for c in cen.get("patients", []) if c.get("name") == "Alpha Tester One"), {})
ok("as_missing_age_from_last_list", AA.get("age") == 71 and AA.get("age_source") == "AS list (MRN)" and not AA.get("as_orders"),
   json.dumps({k: AA.get(k) for k in ("age", "age_source", "as_orders")}))
print("AGE TESTS OK")
