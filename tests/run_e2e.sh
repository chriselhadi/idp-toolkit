#!/usr/bin/env bash
# Two-day end-to-end dry run on fictional data. Usage: tests/run_e2e.sh [workdir]
# Day 1 (2026-09-06) starts cold; day 2 (2026-09-07) runs on day 1's out/state_new.json.
# Every check prints "CHECK <name> OK" or stops the run with exit 1. Success ends with "E2E OK: <workdir>".
set -euo pipefail
T=$(cd "$(dirname "$0")/.." && pwd); I="$T/idp/idp"; W=${1:-/tmp/idp_e2e}
case "$W" in
  /*) ;;
  *) echo "refusing workdir '$W': give an absolute path (it is deleted first)"; exit 1 ;;
esac
case "$W/" in
  "$T"/*|/|"$(dirname "$T")/") echo "refusing workdir '$W': it must be outside the repository"; exit 1 ;;
esac
rm -rf "$W"; mkdir -p "$W"
# 06.12.2026: the one allowed recipient comes from configuration (idp/idp/recipient.py); a synthetic address for tests
export IDP_RECIPIENT="user@example.invalid"
D1="$W/d1"; D2="$W/d2"; CH="$W/chain"
export TMPDIR="$W/tmp"; mkdir -p "$TMPDIR"   # drive_state.py leaves mkdtemp dirs behind; keep them in the workdir

fail() { echo "CHECK $1 FAILED${2:+: $2}"; exit 1; }
pycheck() { python3 "$T/tests/e2e_checks.py" "$@" || exit 1; }
# grepcheck <name> <fixed string> <file>
grepcheck() { if grep -qF -- "$2" "$3"; then echo "CHECK $1 OK"; else fail "$1" "'$2' not in $3"; fi; }
# build <label> <ISO date>: runs build.py in the current day dir, must end with BUILD OK
build() {
  local out
  out=$(python3 "$I/build.py" . "$1" --date "$2" --as-today in/as_today.json --ams in/ams.json 2>&1) || { echo "$out" | tail -25; fail "build_$2" "build.py exited non-zero"; }
  echo "$out" | tail -3
  grep -qx "BUILD OK" <<<"$out" || fail "build_$2" "no BUILD OK"
  echo "CHECK build_$2 OK"
}
# dosecheck <name> <python lines appended to a copy of synth.py>: the copy must fail validation with a dose error
dosecheck() {
  local f="synth_dose_$1.py" out rc=0
  { cat synth.py; printf '\n%s\n' "$2"; } > "$f"
  out=$(python3 "$I/validate_synth.py" "$f" out/census.json 2026-09-06) || rc=$?
  grep -m2 "dose" <<<"$out" || true
  [ "$rc" -eq 1 ] || fail "$1" "validate_synth.py exited $rc, expected 1"
  grep -q "ERROR .*dose '" <<<"$out" || fail "$1" "no dose error reported"
  echo "CHECK $1 OK"
}

# ---------------- Day 1: 2026-09-06, cold start ----------------
python3 "$T/tests/test_one_liner.py" || exit 1
python3 "$T/tests/make_fixture.py" "$D1" 2026-09-06
cd "$D1"
python3 "$I/parse_as.py" in/as.eml in/as_today.json | tee as_parse.txt
grepcheck as_source_d1 "source=attachment:AS list 06.09.2026.XLSX" as_parse.txt
pycheck as_rows_today 2026-09-06 100090 100011
python3 "$I/as_gate.py" in/as_today.json MISSING 2026-09-06 | tee as_gate.txt
grepcheck as_gate_ok "AS GATE OK" as_gate.txt
python3 "$I/as_gate.py" in/as_today.json in/as_today.json 2026-09-06 > as_gate2.txt || true
grepcheck as_gate_identical "identical to yesterday's list (noted)" as_gate2.txt
python3 "$I/as_gate.py" in/as_today.json MISSING 2026-09-08 > as_gate3.txt || true
grepcheck as_gate_not_today "AS GATE WAIT" as_gate3.txt
python3 "$I/match.py" MISSING in/as_today.json in/wards.json in/ams.json out --date 06.09.2026 --roster in/roster.txt
pycheck roster_lines
pycheck blank_bed_keeps_roster_room
cp "$T/tests/synth_fixture.py" synth.py
build "06 September 2026" 2026-09-06
pycheck synth_extras
out=$(python3 "$I/validate_synth.py" synth.py out/census.json 2026-09-06) || fail main_synth_dose_free "validate_synth.py failed"
grep -q "dose" <<<"$out" && fail main_synth_dose_free "$out"
echo "CHECK main_synth_dose_free OK"
dosecheck dose_in_im_detail 'SYNTH[PID["Alpha Tester One"]]["im_detail"].append("Lovenox 40 SC OD")'
dosecheck dose_in_abx_note 'SYNTH[PID["Alpha Tester One"]]["issues"][0]["abx"][0] = "Mero IV q8h 03/09- (2g)"'

# Golf left and came back: slim his record the way finalize slims an off-list one, then re-pack the
# day-1 state so the Drive chain below starts from exactly the state day 2 reads.
python3 - out/state_new.json <<'EOF'
import json, sys
p = sys.argv[1]; s = json.load(open(p, encoding="utf-8"))
pid = next(k for k, r in s["patients"].items() if r["name"] == "Golf Tester Seven")
for k in ("issues", "abx_other", "vitals", "pendings"):
    s["patients"][pid]["synth"].pop(k)
json.dump(s, open(p, "w", encoding="utf-8"), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
print("slimmed %s in the day-1 state" % pid)
EOF
python3 "$I/state_io.py" pack out/state_new.json out/state_parts

# ---------------- Day 2: 2026-09-07, state from day 1 ----------------
python3 "$T/tests/make_fixture.py" "$D2" 2026-09-07
cd "$D2"
python3 "$I/email_roster.py" in/id_email.txt in/roster.txt --yday "$D1/in/roster.txt" | tee email_roster.txt
grepcheck email_roster_consult_note "Lima Tester Ten (new)" in/roster.txt
grepcheck email_roster_off "OFF today (named yesterday, not in today's email): 707A RANIYA Kilo JULIET" email_roster.txt
python3 "$I/parse_as.py" in/as.eml in/as_today.json | tee as_parse.txt
grepcheck as_source_d2 "source=attachment:AS list 07.09.2026.XLSX" as_parse.txt
pycheck as_rows_today 2026-09-07 100011 100010
python3 "$I/match.py" "$D1/out/state_new.json" in/as_today.json in/wards.json in/ams.json out --date 07.09.2026 --roster in/roster.txt --update-text in/id_email.txt
pycheck roster_lines
pycheck blank_bed_keeps_roster_room
pycheck spelling_variant_no_new_pid "$D1/out/state_new.json"
cp "$T/tests/synth_fixture.py" synth.py
build "07 September 2026" 2026-09-07
grepcheck slimmed_record_renders "302 Golf Tester Seven: previous record was slimmed" out/wa_diff.txt
pycheck synth_extras
python3 "$I/id_list.py" in/roster.txt --state "$D1/out/state_new.json" --date 2026-09-07 --email in/id_email.txt > id_list.txt
grep -A1 -x "CCU / CSU:" id_list.txt > id_list_ccu.txt || true
grepcheck id_list_ccu_group "CCU2 Hotel Tester Eight MJ" id_list_ccu.txt
python3 "$I/archive_split.py" out/archive_notes.txt out/archive 2026-09-07 || fail archive_notes_dose_free "archive_split.py refused a note"
# 14.12.2026: an update email never removes, so nobody leaves on day 2 (RANIYA, left out of the email's roster block,
# stays): no archive note today. The splitter itself on one fictional note:
[ ! -s out/archive_notes.txt ] && [ ! -s out/archive/manifest.tsv ] && echo "CHECK archive_notes_none_day2 OK" \
  || fail archive_notes_none_day2 "an archive note on day 2: $(head -c 300 out/archive_notes.txt)"
printf 'ARCHIVE  707A  RANIYA Kilo JULIET  (MRN 100011)\n  first seen by ID 2026-09-06, last seen 2026-09-06\n  59F, 7th fl\n' > archive_one.txt
python3 "$I/archive_split.py" archive_one.txt archive_one 2026-09-07 || fail archive_notes_dose_free "archive_split.py refused a note"
grepcheck archive_notes_split "Archive 2026-09-07 100011 RANIYA KILO JULIET" archive_one/manifest.tsv

# cross-day verification and the daily export (dashboard bundle + research tables)
python3 "$I/verify_days.py" "$D1/out/state_new.json" out/state_new.json out/census.json in/as_today.json MISSING out --date 2026-09-07 --synth synth.py | tee verify.txt
grepcheck verify_ok "VERIFY OK" verify.txt
python3 - out/state_new.json bad_state.json <<'PY'
import json, sys
s = json.load(open(sys.argv[1], encoding="utf-8"))
pid = next(k for k, r in s["patients"].items() if r["name"] == "Alpha Tester One")
s["patients"][pid]["synth"]["micro"] = []
s["patients"][pid]["synth"]["issues"][0]["abx"] = []
json.dump(s, open(sys.argv[2], "w", encoding="utf-8"))
PY
python3 "$I/verify_days.py" "$D1/out/state_new.json" bad_state.json out/census.json in/as_today.json MISSING verify_bad --date 2026-09-07 > verify_bad.txt || true
grepcheck verify_catches_dropped_drug "BLOCK E_DRUG_DROPPED:P0001:Mero" verify_bad.txt
grepcheck verify_catches_dropped_culture "BLOCK E_MICRO_DROPPED:P0001:2026-09-04 ucx" verify_bad.txt
grepcheck verify_catches_as_drug "BLOCK E_AS_DRUG_NOT_RUNNING:P0001:Mero" verify_bad.txt
python3 "$T/tests/make_ams_fixture.py" in/ams_fixture.xlsx
python3 "$I/ams_check.py" in/ams_fixture.xlsx out/state_new.json out/census.json out --date 2026-09-07 | tee ams_check.txt
grepcheck ams_check_links "AMS CHECK OK: 3 of 11 census patients linked" ams_check.txt
grepcheck ams_open_course "X_AMS_COURSE_OPEN:P0001:vanco" out/ams_check.json
grepcheck ams_culture_missing "X_AMS_CULTURE_NOT_ON_LIST:P0001:2026-09-05 blood" out/ams_check.json
grepcheck ams_finalised_active "X_AMS_FINALISED_BUT_ACTIVE:P0002" out/ams_check.json
grepcheck ams_course_not_in_sheet "X_COURSE_NOT_IN_AMS:P0003:erta" out/ams_check.json
grepcheck ams_culture_not_in_sheet "X_CULTURE_NOT_IN_AMS:P0001:2026-09-04 urine" out/ams_check.json
# micro digests (Daily_Cultures) read into structured results; a final culture missing from micro is an error
mkdir -p in/cultures
cat > "in/cultures/Cultures 2026-09-06.txt" <<'TXT'
*Daily Report 06/09/2026*
- 5001 *Alpha Tester One* (b. _1956_ | _708B_): Blood: GNB in 1 of 2 sets
- 5002 *Echo Tester Five*: Urine: >100,000 col/ml GNB

*Micro Digest 06/09/2026*
*Alpha Tester One* (DOB _01/01/1956_ | MRN _100001_ | _R708B_)
- [PRELIM] *Blood I* (SID _900101_, coll. _05/09_, DR 5001): flagged ⊕ 06/09, GNB.
- [POS] *Urine* (SID _900102_, coll. _04/09_): >100,000 col/ml. Final 06/09.
  - *_E. coli_ (ESBL)*: *S:* _Mero, Erta_, *R:* _Ceftri, Cipro_

*Verify*
- 900101: second set not photographed.
TXT
cat > "in/cultures/Cultures 2026-09-07.txt" <<'TXT'
*Micro Digest 07/09/2026*
*Alpha Tester One* (DOB _01/01/1956_ | MRN _100001_ | _R708B_)
- [POS] *Blood I* (SID _900101_, coll. _05/09_, DR 5001): GNB. Final 07/09. Updated 07/09 (was PRELIM).
  - *_Klebsiella pneumoniae_*: *S:* _Mero_, *R:* _Ceftri_
- [SCREEN -] *Rectal* and *Nasal* (coll. _06/09_): all negative.
TXT
python3 "$I/cultures.py" in/cultures out/census.json out --date 2026-09-07 | tee cultures.txt
grepcheck cultures_ok "CULTURES OK: 2 files, 3 specimens" cultures.txt
grepcheck cultures_organism_phenotype "E. coli (ESBL)" out/cultures_packets.txt
grepcheck cultures_packet "05/09 Blood I Klebsiella pneumoniae (R Ceftri; S Mero)" out/cultures_packets.txt
python3 "$I/verify_days.py" "$D1/out/state_new.json" out/state_new.json out/census.json in/as_today.json out/cultures.json verify_cx --date 2026-09-07 > verify_cx.txt || true
grepcheck verify_culture_missing "BLOCK E_CULTURE_MISSING:P0001:900101" verify_cx.txt
# an archive-only result with no organism (a negative) must not break the reader, and is not a blocking finding
printf 'SID\tPatient\tDOB\tMRN\tUnit\tSpecimen\tCollected\tStatus\tResult\tOrganism\tAST S\tAST R\tAST notes\tSign-off\tDaily Report no.\tFirst reported\tLast updated\n900199\tAlpha Tester One\t01/01/1956\t100001\tR708B\tUrine\t06/09\tNEG\t\t\t\t\t\t07/09\t\t\t\n' > in/cx_archive.tsv
python3 "$I/cultures.py" in/cultures out/census.json out_cxa --date 2026-09-07 --archive in/cx_archive.tsv | tee cultures_archive.txt
grepcheck cultures_archive_only_row "CULTURES OK: 2 files, 4 specimens" cultures_archive.txt
python3 "$I/verify_days.py" "$D1/out/state_new.json" out/state_new.json out/census.json in/as_today.json out_cxa/cultures.json verify_cxa --date 2026-09-07 > verify_cxa.txt || true
if grep -q "BLOCK E_CULTURE_MISSING:P0001:900199" verify_cxa.txt; then fail culture_negative_not_blocking "a negative blocked"; else echo "CHECK culture_negative_not_blocking OK"; fi

# edits made in the app: collected from their Drive files, applied to the blocks and to the AMS rows book
mkdir -p in/edits_dl
cat > in/edits_dl/e1.json <<'JSON'
{"v":1,"id":"t-1","pid":"P0001","at":"2026-09-06T20:01:00Z","by":"CH","kind":"patient","fields":{"weight":"72 kg","Creatinine":"1.2 mg/dL","Attending":"Dr Test"}}
JSON
cat > in/edits_dl/e2.json <<'JSON'
{"v":1,"id":"t-2","pid":"P0001","at":"2026-09-06T20:02:00Z","by":"CH","kind":"abx","key":{"drug":"Vancomycin","start":"03/09/26"},"fields":{"Date ended":"03/09/26","Released by ID":"Yes"}}
JSON
cat > in/edits_dl/e3.json <<'JSON'
{"v":1,"id":"t-3","pid":"P0001","at":"2026-09-06T20:03:00Z","by":"CH","kind":"culture","key":{"date":"04/09/26","specimen":"Urine"},"fields":{"Preliminary Results":"Final","Organism":"E. coli ESBL","Antibiogram":"R: Ceftriaxone; S: Meropenem"}}
JSON
cat > in/edits_dl/e4.json <<'JSON'
{"v":1,"id":"t-4","pid":"P0001","at":"2026-09-06T20:04:00Z","by":"CH","kind":"patient","fields":{"notes":"Mero 1 g q8h"}}
JSON
cat > in/edits_dl/e5.json <<'JSON'
{"v":1,"id":"t-5","pid":"P0001","at":"2026-09-06T20:05:00Z","by":"CH","kind":"finalise"}
JSON
cp in/edits_dl/e1.json in/edits_dl/e1_duplicate.json
python3 "$I/edits.py" collect in/edits_dl in/edits.json | tee edits.txt
grepcheck edits_collect "EDITS OK: 5 edits" edits.txt
python3 "$I/edits.py" digest in/edits.json out/census.json > edits_digest.txt
grepcheck edits_digest "708B Alpha Tester One abx [drug Vancomycin, start 03/09/26]" edits_digest.txt
python3 "$I/ams_blocks.py" in/ams_fixture.xlsx out/state_new.json out/census.json out --date 2026-09-07 --edits in/edits.json | tee ams_blocks.txt
grepcheck ams_blocks_ok "4 app edits applied, 1 refused" ams_blocks.txt
python3 - out/ams_blocks.json <<'PY'
import json, sys
b = json.load(open(sys.argv[1]))["patients"]
a = b["P0001"]
h = {x: i for i, x in enumerate(a["header"])}
r0 = a["rows"][0]
assert r0[h["weight"]] == "72 kg" and r0[h["Creatinine"]] == "1.2 mg/dL" and r0[h["Attending"]] == "Dr Test", "patient edit not applied"
v = [r for r in a["rows"] if r[h["Actual antibiotics"]] == "Vancomycin"][0]
assert v[h["Date ended"]] == "03/09/26" and v[h["Released by ID"]] == "Yes", "abx edit not applied"
u = [r for r in a["rows"] if "UCx" in r[h["Culture results/Notes"]] or "Urine" in r[h["Culture results/Notes"]]]
assert u and u[0][h["Organism"]] == "E. coli ESBL", "culture edit not applied"
assert not any("1 g" in c for r in a["rows"] for c in r), "a dose reached the block"
assert a["ready_to_finalise"] and any(t["field"] == "Discharge Abx" for t in a["todo"]), "finalise checklist missing"
assert a["refused"] and "dose" in a["refused"][0]["why"]
assert b["P0013"]["status"] == "new" and b["P0013"]["location"] is None, "new patient has no drafted block"
assert "\t" in a["tsv"] or "	" in a["tsv"]
print("CHECK ams_blocks_edits OK")
PY
python3 "$I/ams_rows.py" in/ams_fixture.xlsx out/state_new.json out --date 2026-09-07 --fellow CH --census out/census.json --edits in/edits.json | tee ams_rows.txt
grepcheck ams_rows_shared "AMS ROWS OK" ams_rows.txt
python3 - out/AMS_rows_2026-09-07.xlsx <<'PY'
import openpyxl, sys
ws = openpyxl.load_workbook(sys.argv[1])["AMS rows"]
vals = [str(c.value) for row in ws.iter_rows() for c in row if c.value is not None]
assert "72 kg" in vals and "READY TO FINALISE" in " ".join(vals), "app edits missing from the AMS rows book"
print("CHECK ams_rows_has_edits OK")
PY
python3 "$I/checks_R.py" ams out/AMS_rows_2026-09-07.xlsx | tee checks_ams.txt
grepcheck ams_rows_checks_R "CHECKS R OK" checks_ams.txt
# every resident's blocks in one book (Y2): Chris's sheet unchanged, the others grouped by fellow, both checked
mkdir -p out_all
python3 "$I/ams_rows_all.py" in/ams_fixture.xlsx out/state_new.json out_all --date 2026-09-07 --fellow CH --census out/census.json --edits in/edits.json | tee ams_rows_all.txt
grepcheck ams_rows_all_ok "AMS ROWS ALL OK" ams_rows_all.txt
python3 - out/AMS_rows_2026-09-07.xlsx out_all/AMS_rows_2026-09-07.xlsx <<'PY'
import sys, openpyxl
one, allb = openpyxl.load_workbook(sys.argv[1]), openpyxl.load_workbook(sys.argv[2])
assert allb.sheetnames == ["AMS rows", "Other residents", "Summary"], allb.sheetnames
grid = lambda ws: [[c.value for c in r] for r in ws.iter_rows()]
assert grid(one["AMS rows"]) == grid(allb["AMS rows"]), "Chris's sheet differs from ams_rows.py"
labels = [r[0] for r in grid(allb["Other residents"]) if isinstance(r[0], str) and r[0].startswith("Fellow: ")]
titles = [r[0] for r in grid(allb["Other residents"]) if isinstance(r[0], str) and "|" in r[0]]
assert labels and titles, "no other resident's blocks"
assert not any("CH" == l.split(": ")[1] for l in labels), "Chris listed among the others"
print("CHECK ams_rows_all_layout OK (%d groups, %d blocks)" % (len(labels), len(titles)))
PY
python3 "$I/ams_rows_all.py" --check out_all/AMS_rows_2026-09-07.xlsx | tee ams_rows_all_check.txt
grepcheck ams_rows_all_check "AMS ROWS ALL OK" ams_rows_all_check.txt
python3 "$I/export.py" . --date 2026-09-07 | tee export.txt
grepcheck export_ok "EXPORT OK: 11 patients," export.txt
grepcheck export_ams_link "Main sheet Sep 2026,3,4,0" "out/export/tables/patient_days 2026-09-07.csv"
grepcheck export_ams_culture "2026-09-07,P0001,Main sheet Sep 2026,4,2026-09-05,blood" "out/export/tables/ams_cultures 2026-09-07.csv"
python3 "$I/export.py" . --date 2026-09-07 --out export_split --part-chars 5000 | tee export_split.txt
grepcheck export_split_parts "IDP Dashboard 2026-09-07 (part 1 of" export_split.txt
python3 - export_split out/export <<'PY'
import glob, json, os, re, sys
def day(folder):
    """The day's file, whole or in parts, joined in part order."""
    ps = glob.glob(os.path.join(folder, "IDP Dashboard 2026-09-07*.json"))
    ps.sort(key=lambda p: int(re.search(r"part (\d+) of", p).group(1)) if "part" in p else 0)
    return ps, json.loads("".join(open(p, encoding="utf-8").read() for p in ps))
parts, joined = day(sys.argv[1])
_, whole = day(sys.argv[2])
joined.pop("generated"); whole.pop("generated")
assert joined == whole, "parts do not rejoin to the whole file"
for t in glob.glob(os.path.join(sys.argv[1], "tables", "*(part 1 of*).csv")):
    assert open(t).readline() == open(t.replace("part 1 of", "part 2 of")).readline(), "a table part lost its header"
print("CHECK export_split_rejoins OK (%d parts)" % len(parts))
PY
grepcheck export_mero_course "2026-09-07,P0001,Mero,IV,q8h,Urosepsis,True,2026-09-03,False,,4,1" "out/export/tables/abx_courses 2026-09-07.csv"
python3 - "$I" out/export <<'PY'
import glob, json, os, re, sys
sys.path.insert(0, sys.argv[1])
import export
ps = sorted(glob.glob(os.path.join(sys.argv[2], "IDP Dashboard 2026-09-07*.json")),
            key=lambda p: int(re.search(r"part (\d+) of", p).group(1)) if "part" in p else 0)
text = "".join(open(p, encoding="utf-8").read() for p in ps)
full, _ = export.build(".", "2026-09-07")
for p in full["patients"]:
    if p.get("ams_block"): p["ams_block"].pop("log", None)
for o in full["off_list_blocks"]: o["block"].pop("log", None)
back = export.unslim(json.loads(text))
back.pop("generated"); full.pop("generated")
assert back == full, "the app cannot rebuild the full record from the slim file"
size = len(json.dumps(full, ensure_ascii=False, separators=(",", ":")))
assert len(text) < 0.75 * size, "the slim file is not smaller (%d vs %d)" % (len(text), size)
print("CHECK export_slim_round_trip OK (%d -> %d chars)" % (size, len(text)))
PY

# a day whose upload failed is rebuilt from Drive: the state, that day's tables and the AMS workbook
mkdir -p "$W/rebuild"
python3 "$I/rebuild_day.py" "$W/rebuild" --date 2026-09-07 --state out/state_new.json --tables out/export/tables \
    --workbook in/ams_fixture.xlsx --edits in/edits.json | tee rebuild.txt
grepcheck rebuild_ok "REBUILD OK: 2026-09-07, 11 patients" rebuild.txt
python3 - "$I" out/export "$W/rebuild/out/export" <<'PY'
import glob, json, os, re, sys
sys.path.insert(0, sys.argv[1])
import export
def day(folder):
    ps = sorted(glob.glob(os.path.join(folder, "IDP Dashboard 2026-09-07*.json")),
                key=lambda p: int(re.search(r"part (\d+) of", p).group(1)) if "part" in p else 0)
    return export.unslim(json.loads("".join(open(p, encoding="utf-8").read() for p in ps)))
a, b = day(sys.argv[2]), day(sys.argv[3])
pa, pb = {p["pid"]: p for p in a["patients"]}, {p["pid"]: p for p in b["patients"]}
assert set(pa) == set(pb), "the rebuilt day lists other patients"
for pid in pa:
    for k in ("name", "mrn", "room", "group", "fellow", "new", "issues", "courses", "micro", "pendings", "status", "ams"):
        assert pa[pid][k] == pb[pid][k], "%s: %s differs after the rebuild" % (pid, k)
    # age, CrCl and admission date are prefilled from the AS list, which the state does not keep
    h = a["patients"][0]["ams_block"]["header"] if a["patients"][0].get("ams_block") else []
    skip = {h.index(x) for x in ("Age", "CrCl", "Date of Admission") if x in h}
    cells = lambda p: [[c for i, c in enumerate(r) if i not in skip] for r in (p.get("ams_block") or {}).get("rows", [])]
    assert cells(pa[pid]) == cells(pb[pid]), "%s: AMS block differs" % pid
assert [f["id"] for f in a["verification"]["findings"]] == [f["id"] for f in b["verification"]["findings"]]
assert b["run_status"].startswith("REBUILT"), "the rebuilt day does not say so"
print("CHECK rebuild_matches_original OK (%d patients)" % len(pa))
PY

# the upload goes to the app as bytes (no retyping): a stand-in for the app's upload address answers with Drive's md5
python3 "$I/export.py" . --date 2026-09-07 --out export_whole --part-chars 0 | tee export_whole.txt
grepcheck export_whole_one_file "IDP Dashboard 2026-09-07.json" export_whole.txt
cat > fake_app.py <<'PY'
import hashlib, http.server, json, sys, urllib.parse
class H(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        body = self.rfile.read(int(self.headers["Content-Length"]))
        if q.get("ticket") != ["ab" * 16]:
            out, code = {"ok": False, "error": "no valid ticket"}, 403
        else:
            stored = body[:-1] + b" " if q["name"][0].startswith("verification") else body  # a corrupted copy
            out, code = {"ok": True, "id": "x", "size": len(stored), "md5": hashlib.md5(stored).hexdigest()}, 200
        b = json.dumps(out).encode(); self.send_response(code); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def log_message(self, *a): pass
s = http.server.HTTPServer(("127.0.0.1", 0), H); print(s.server_port, flush=True); s.serve_forever()
PY
python3 fake_app.py > fake_port.txt & FAKE=$!
for _ in 1 2 3 4 5 6 7 8 9 10; do [ -s fake_port.txt ] && break; sleep 0.2; done
APPURL="http://127.0.0.1:$(cat fake_port.txt)"
python3 "$I/idp_upload.py" send --ticket "$(printf 'ab%.0s' $(seq 16))" --app "$APPURL" "export_whole/IDP Dashboard 2026-09-07.json" "export_whole/tables/patient_days 2026-09-07.csv" | tee upload_ok.txt
grepcheck upload_ok "UPLOAD OK: 2 of 2 files" upload_ok.txt
python3 "$I/idp_upload.py" send --ticket "$(printf 'ab%.0s' $(seq 16))" --app "$APPURL" "export_whole/tables/verification 2026-09-07.csv" > upload_bad.txt || true
grepcheck upload_md5_mismatch_caught "UPLOAD FAILED: 1 of 1 files" upload_bad.txt
python3 "$I/idp_upload.py" send --ticket "$(printf 'cd%.0s' $(seq 16))" --app "$APPURL" "export_whole/IDP Dashboard 2026-09-07.json" > upload_noticket.txt || true
grepcheck upload_ticket_refused "no valid ticket" upload_noticket.txt
kill $FAKE 2>/dev/null || true

# ---------------- Drive state chain: day-1 full state + day-2 patch ----------------
mkdir -p "$CH"; cd "$CH"
python3 "$I/drive_state.py" patch "$D1/out/state_new.json" "$D2/out/state_new.json" patch | tee patch.txt
grepcheck state_patch "PATCH OK" patch.txt
python3 "$I/drive_state.py" unpackchain "$D1/out/state_parts" patch rebuilt.json | tee chain.txt
grepcheck state_chain "CHAIN OK: base 2026-09-06 + 1 patch(es) 2026-09-07 -> state dated 2026-09-07" chain.txt
pycheck chain_equal rebuilt.json "$D2/out/state_new.json"

# ---------------- Layout rules (amendment AD / overlay 9, 18-19.10.2026) ----------------
python3 "$T/tests/test_idp9.py" "$I" "$W/idp9" || fail idp9_layout "tests/test_idp9.py failed"

# ---------------- Regressions: AMS block ends, export size, word rooms on the roster, shared rooms ----------------
python3 "$T/tests/test_fixes.py" "$I" "$W/fixes" "$D2" || fail fixes "tests/test_fixes.py failed"

# ---------------- Notes evolve, never rewritten (28.11.2026): evolve, Evolution and Gemini Review tabs, recon ----------------
cd "$D2"
python3 "$I/idp10.py" evolve synth.py "$D1/out/state_new.json" out_evolve --date 2026-09-07 | tee evolve.txt || fail evolve_day2 "unexplained changes in the unchanged fixture"
grepcheck evolve_day2 "EVOLVE OK: 0 changes explained, 0 unexplained" evolve.txt
python3 "$T/tests/test_evolve.py" "$I" "$W/evolve" "$D2" || fail evolve "tests/test_evolve.py failed"

# ---------------- Chris answers the ID Reconciliation email (28.11.2026): item keys, --resolved, --learned, recon_reply ----------------
python3 "$T/tests/test_recon_reply.py" "$I" "$W/recon_reply" || fail recon_reply "tests/test_recon_reply.py failed"

# ---------------- Stage commands, membership, AS deadline, learned rules, coverage gate (28.11.2026) ----------------
python3 "$T/tests/test_stages.py" "$I" "$W/stages" "$D1" "$D2" || fail stages "tests/test_stages.py failed"

# ---------------- Round 2 toolkit fixes T1-T10 (28.11.2026): feed read gate, prep re-run, chain, full base, sendcheck ----------------
python3 "$T/tests/test_stages_r2.py" "$I" "$W/stages_r2" "$W/stages/stage" "$D1" "$D2" || fail stages_r2 "tests/test_stages_r2.py failed"

# ---------------- Reconciliation routing (29.11.2026): four routes out of the email, Gemini hold counter, card culture lines ----------------
python3 "$T/tests/test_recon_routing.py" "$I" "$W/recon_routing" "$W/stages/stage" || fail recon_routing "tests/test_recon_routing.py failed"
python3 "$T/tests/test_culture_alerts.py" "$I" "$W/culture_alerts" "$W/stages/stage" || fail culture_alerts "tests/test_culture_alerts.py failed"
# ---------------- VITAL CULTURES in the ID Reconciliation email; no IDP Culture Alerts Drive file (Chris 13.12.2026) ----------------
python3 "$T/tests/test_vital_cultures.py" "$I" "$W/vital_cultures" "$W/stages/stage" || fail vital_cultures "tests/test_vital_cultures.py failed"

# ---------------- Run speedups (29.11.2026): ward rows link to their patient; coalesced Sheets ops, chkw-range ----------------
python3 "$T/tests/test_speedups.py" "$I" "$W/speedups" || fail speedups "tests/test_speedups.py failed"

# ---------------- Age from the AS list (30.11.2026): by MRN, the source recorded, one_liner prefix run item ----------------
python3 "$T/tests/test_age.py" "$I" "$W/age" "$D1" "$D2" || fail age "tests/test_age.py failed"

# ---------------- Pediatrics Handoff, the fifth ward doc (05.12.2026): parser rules, CLI, prep wiring ----------------
python3 "$T/tests/test_peds.py" "$I" "$W/peds" "$W/stages/stage" "$D1" "$D2" || fail peds "tests/test_peds.py failed"

# ---------------- Fellow-edited service list text as a source (06.12.2026): extract, prep, build warning, vs main ----------------
python3 "$T/tests/test_fellow.py" "$I" "$W/fellow" "$W/stages/stage" || fail fellow "tests/test_fellow.py failed"
python3 "$T/tests/test_freq.py" "$I" "$W/freq" "$W/stages/stage" || fail freq "tests/test_freq.py failed"
python3 "$T/tests/test_wa_format.py" "$I" "$W/wa_format" "$W/stages/stage" || fail wa_format "tests/test_wa_format.py failed"
# ---------------- Segments with their own frequency, no doses (stage 2 of the dose and frequency design, 10.12.2026) ----------------
python3 "$T/tests/test_segments.py" "$I" "$W/segments" "$W/stages/stage" "$D2" || fail segments "tests/test_segments.py failed"
python3 "$T/tests/test_phonetic.py" "$I" "$W/phonetic" "$W/stages/stage" || fail phonetic "tests/test_phonetic.py failed"
python3 "$T/tests/test_year_boundary.py" "$I" "$W/year_boundary" "$W/stages/stage" || fail year_boundary "tests/test_year_boundary.py failed"
# ---------------- Antimicrobials under 24 hours left out of a new patient's Recap (Chris 10.12.2026) ----------------
python3 "$T/tests/test_short_courses.py" "$I" "$W/short_courses" "$W/stages/stage" "$D1" "$D2" || fail short_courses "tests/test_short_courses.py failed"

# ---------------- App removals stick (10.12.2026): every service list file, exact matching, one question per run ----------------
python3 "$T/tests/test_app_removals.py" "$I" "$W/app_removals" || fail app_removals "tests/test_app_removals.py failed"

# ---------------- Absence drop (Chris 10.12.2026): 2 complete runs absent from every source; pause, seeding, re-run ----------------
python3 "$T/tests/test_absence.py" "$I" "$W/absence" || fail absence "tests/test_absence.py failed"

# ---------------- Toolkit fixes (12.12.2026): AS age unit, room '?', recover, memos, sendcheck ----------------
python3 "$T/tests/test_fixes_1212.py" "$I" "$W/fixes_1212" "$W/stages/stage" || fail fixes_1212 "tests/test_fixes_1212.py failed"

# ---------------- AS gate: a list only in the quoted part of a reply/forward is dated by the quoted header (13.12.2026) ----------------
python3 "$T/tests/test_as_gate_quoted.py" "$I" "$W/as_gate_quoted" || fail as_gate_quoted "tests/test_as_gate_quoted.py failed"

# ---------------- Historical, unverified cultures (Chris 13.12.2026): own tagged packet, clashes dropped, no leak; vs the code before it ----------------
python3 "$T/tests/test_historical_cultures.py" "$I" "$W/historical_cultures" "$W/stages/stage" || fail historical_cultures "tests/test_historical_cultures.py failed"

# ---------------- An update email never removes a patient (Chris 14.12.2026); vs the code before it ----------------
python3 "$T/tests/test_no_email_removals.py" "$I" "$W/no_email_removals" "$D1" "$D2" || fail no_email_removals "tests/test_no_email_removals.py failed"

# ---------------- Short Points, the IDP Feed tab the AMS app reads (Chris 16.12.2026): gate, op, vs the code before it ----------------
python3 "$T/tests/test_short_points.py" "$I" "$W/short_points" "$W/stages/stage" || fail short_points "tests/test_short_points.py failed"

# ---------------- IDP Feed schema 8 (Chris 17.12.2026): Feed WA, Feed Off List, Feed AS List, Feed Patients AC and AD; vs the code before it ----------------
python3 "$T/tests/test_feed_tabs.py" "$I" "$W/feed_tabs" "$W/stages/stage" || fail feed_tabs "tests/test_feed_tabs.py failed"

# ---------------- Auto-close of Gemini disputes (Chris 18.12.2026): off service after 2 runs, a spec rule after 3; vs the code before it ----------------
python3 "$T/tests/test_gemini_autoclose.py" "$I" "$W/gemini_autoclose" "$W/stages/stage" || fail gemini_autoclose "tests/test_gemini_autoclose.py failed"

# ---------------- Membership rules (Chris 16.12.2026): sign-off by app or plan text, signed off is not gone, AS newcomer, readmission ----------------
python3 "$T/tests/test_membership_rules.py" "$I" "$W/membership_rules" || fail membership_rules "tests/test_membership_rules.py failed"

# ---------------- Removed patients with a Cs ID tag: no question, no ID list (Chris 19.12.2026); mutants; vs the code before it ----------------
python3 "$T/tests/test_removed_csid.py" "$I" "$W/removed_csid" "$D1" "$D2" || fail removed_csid "tests/test_removed_csid.py failed"

# ---------------- A removed patient new on the AS list returns without a question (Chris 20.12.2026); mutants; vs the code before it ----------------
python3 "$T/tests/test_removed_as_readd.py" "$I" "$W/removed_as_readd" "$D1" "$D2" || fail removed_as_readd "tests/test_removed_as_readd.py failed"

# ---------------- Feed CrCl and Weight from the AS list only (Chris 22.12.2026); mutants; vs the code before it ----------------
python3 "$T/tests/test_feed_as_facts.py" "$I" "$W/feed_as_facts" || fail feed_as_facts "tests/test_feed_as_facts.py failed"

# ---------------- Feed Patients Earlier pid(s), schema 9 (Chris 24.12.2026); mutants; vs the code before it ----------------
python3 "$T/tests/test_earlier_pids.py" "$I" "$W/earlier_pids" "$W/stages/stage" || fail earlier_pids "tests/test_earlier_pids.py failed"

# ---------------- An update email never reopens an old record when the patient has a newer one (Chris 22.12.2026), and every other row goes to the newer one; mutants; vs the code before it ----------------
python3 "$T/tests/test_newer_record.py" "$I" "$W/newer_record" "$D1" "$D2" || fail newer_record "tests/test_newer_record.py failed"

# ---------------- The allowed recipient from configuration, fail closed (06.12.2026) ----------------
python3 "$T/tests/test_recipient.py" "$I" "$W/recipient" || fail recipient "tests/test_recipient.py failed"

# ---------------- The state patch is built on the unmerged chain state (23.12.2026): state_merge, absence-reset ----------------
python3 "$T/tests/test_patch_base.py" "$I" "$W/patch_base" "$W/stages/stage" || fail patch_base "tests/test_patch_base.py failed"

# ---------------- Gemini disputes of a merged record follow it to the live pid (Chris 23.12.2026) ----------------
python3 "$T/tests/test_merged_disputes.py" "$I" "$W/merged_disputes" || fail merged_disputes "tests/test_merged_disputes.py failed"

# ---------------- Recipient headers checked strictly: every recipient header, one plain address (07.12.2026) ----------------
python3 "$T/tests/test_recipient_headers.py" "$I" "$W/recipient_headers" || fail recipient_headers "tests/test_recipient_headers.py failed"

# ---------------- run.py sendcheck enforces the recipient rule on the sent-message readback (07.12.2026) ----------------
python3 "$T/tests/test_sendcheck_recipient.py" "$I" "$W/sendcheck_recipient" || fail sendcheck_recipient "tests/test_sendcheck_recipient.py failed"

# ---------------- Preliminary cultures, mixed results, bracketed rooms, drugs that are off, missing MRNs (28.12.2026) ----------------
python3 "$T/tests/test_prelim_off_mrn.py" "$I" "$W/prelim_off_mrn" || fail prelim_off_mrn "tests/test_prelim_off_mrn.py failed"

echo "E2E OK: $W"
