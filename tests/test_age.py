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
  5. idp11.feed_age and ams_blocks.prefill: the AS age wins over the AMS block; no AS age keeps the block's age.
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
})
census = {
    "P1": {"pid": "P1", "mrn": "900001", "as_age": "61", "as_age_mrn": "900099"},   # name match took another row
    "P2": {"pid": "P2", "mrn": "900002", "as_age": "70", "as_age_mrn": "900077"},   # AS row under another MRN only
    "P3": {"pid": "P3", "mrn": "", "as_age": "45", "as_age_mrn": "900003"},         # no MRN known: the name match
    "P4": {"pid": "P4", "mrn": ""},                                                  # not on the AS list
    "P5": {"pid": "P5", "mrn": "900005"},                                            # nothing anywhere
}
as_list = {"patients": [{"name": "ANN EXAMPLE", "mrn": "900001", "age": "72 Y"},
                        {"name": "BEN EXEMPLAR", "mrn": "900077", "age": "70"},
                        {"name": "NO AGE ROW", "mrn": "900005", "age": ""}]}
n = match.age_from_as(census, reg, as_list)
ok("age_mrn_wins", census["P1"]["age"] == 72 and census["P1"]["age_source"] == "AS list (MRN)" and census["P1"]["as_age"] == "72 Y",
   json.dumps(census["P1"]))
ok("age_other_mrn_dropped", census["P2"]["age"] == 50 and census["P2"]["age_source"] == "one-liner" and census["P2"]["as_age"] is None,
   json.dumps(census["P2"]))
ok("age_name_match_kept", census["P3"]["age"] == 45 and census["P3"]["age_source"] == "AS list (name)", json.dumps(census["P3"]))
ok("age_kept_as_given", census["P4"]["age"] == 81 and census["P4"]["age_source"] == "one-liner", json.dumps(census["P4"]))
ok("age_none", census["P5"]["age"] is None and census["P5"]["age_source"] == "", json.dumps(census["P5"]))
ok("age_counts", n["replaced"] == 1 and n["dropped"] == 1 and n["AS list (MRN)"] == 1, json.dumps(n))

# ---------------- 2. one_liner_age ----------------
ok("one_liner_prefix", match.one_liner_age("72M, HTN; adm 01/11") == 72 and match.one_liner_age("80 yo F, CKD") == 80
   and match.one_liner_age("HTN, son 45M; adm 01/11") is None and match.one_liner_age("") is None)
ok("age_int", match.age_int("72 Y") == 72 and match.age_int(72) == 72 and match.age_int("?") is None and match.age_int("") is None
   and match.age_int("15 D") is None and match.age_int("3mo") is None and match.age_int("40 yrs") == 40)

# ---------------- 3. match.py on the day-2 fixture ----------------
M = os.path.join(W, "match")
shutil.copytree(os.path.join(D2, "in"), os.path.join(M, "in"))
asp = os.path.join(M, "in", "as_today.json")
a = json.load(open(asp, encoding="utf-8"))
alpha = [p for p in a["patients"] if p["mrn"] == "100001"]
ok("fixture_alpha_on_as", bool(alpha) and all(p["age"] == "70" for p in alpha))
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
                    "--update-text", "in/id_email.txt"], cwd=M, capture_output=True, text=True)
ok("match_runs", r.returncode == 0, r.stdout[-500:] + r.stderr[-1500:])
cen = json.load(open(os.path.join(M, "out", "census.json"), encoding="utf-8"))
cp = {c["pid"]: c for c in cen["patients"]}
A1 = next(c for c in cen["patients"] if c["name"] == "Alpha Tester One")
ok("census_age_from_as", A1["age"] == 71 and A1["age_source"] == "AS list (MRN)", "%s %s" % (A1.get("age"), A1.get("age_source")))
ok("census_age_as_given", all(c["age_source"] in ("one-liner", "") for c in cen["patients"] if not c.get("mrn")))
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
                    "--update-text", "in/id_email.txt"], cwd=M2, capture_output=True, text=True)
fl = open(os.path.join(M2, "out", "flags.txt"), encoding="utf-8").read()
ok("handoff_age_kept_apart_flag", r.returncode == 0 and ("age: %s Alpha Tester One: a floors handoff row with a similar name states age 70, "
                                                         "the AS list says 80: kept apart" % A1["pid"]) in fl, fl[-800:])

# ---------------- 4. validate_synth and the run item ----------------
synth = os.path.join(D2, "synth.py")
r = subprocess.run([sys.executable, os.path.join(I, "validate_synth.py"), synth, os.path.join(M, "out", "census.json"), "2026-09-07"],
                   capture_output=True, text=True)
lines = [l for l in r.stdout.splitlines() if l.startswith("WARN [note] age: ")]
ok("validate_age_not_error", r.returncode == 0 and " 0 errors" in r.stdout, r.stdout[-800:])
ok("validate_age_warn", len(lines) == 1 and "Alpha Tester One (708B, %s): one_liner says 70, the AS list says 71 (AS list (MRN))" % A1["pid"] in lines[0]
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
print("AGE TESTS OK")
