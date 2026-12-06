#!/usr/bin/env python3
"""Fellow-edited service list text as a source (06.12.2026). Fictional data only.

Usage: test_fellow.py <toolkit idp/idp dir> <workdir> [<stage dir left by test_stages.py>]
Prints "CHECK <name> OK" per check; exit 1 on the first failure; "FELLOW TESTS OK" at the end.

  F1  extract: fellow_edited (true, 1, "true") linked by pid, else by MRN; false and removed[] entries give nothing;
      a missing or empty handoff gives nothing; Plan first; no dose, no en/em dash, ASCII
  F2  CLI: out/fellow_edits.txt and .json with the label and updated_at, a counts-only PROBE line; no fellow-edited
      text: no files (stale ones removed)
  F3  check: declared = a CHANGES entry with the label as source, or a WAIVED entry whose item is in the fellow text
      or whose reason names the fellow edit; the synth_delta DELTA and NEW dicts and an unlabelled CHANGES entry do not
      count; always exit 0
  F4  run.py prep on the stage: the fellow edits step, its PROBE line, the files; a patient the fellow removed in the
      service list is off the census and has no block
  F5  run.py build: a census pid whose DELTA is a plain update and CHANGES is empty is undeclared: a [note] run item;
      a WAIVED pid is declared; the build still passes
  F6  doses by allowlist: every number goes whole with its attached words except dates, day counters, clock times and
      lab or vital values (both reviews' strings, a keep set, and a seeded fuzz of 3000 dose phrases)
  F7  the Plan block moves as a unit (heading plus bullet or indented lines up to the next heading or blank line);
      CRLF read as one line break; only a top-level Plan heading moves
  F8  header fields (room, name, updated_at) ASCII with no en/em dash in the txt and the json
  F9  run.py prep with no service list removes yesterday's out/fellow_edits.*
  D1  run.py prep and build against main's code: byte-identical outputs when no service list entry is fellow edited,
      and when there is no service list; match.py unchanged
"""
import json, os, re, shutil, subprocess, sys

I, W = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
_W0 = sys.argv[2] if len(sys.argv) > 2 else ""
_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if not os.path.isabs(_W0) or os.path.abspath(_W0) in (_REPO, os.path.dirname(_REPO), "/") or os.path.abspath(_W0).startswith(_REPO + os.sep):
    sys.exit("refusing workdir %r: give an absolute path outside the repository (it is deleted first)" % _W0)
STAGE = os.path.abspath(sys.argv[3]) if len(sys.argv) > 3 else None
shutil.rmtree(W, ignore_errors=True)
os.makedirs(W)
sys.path.insert(0, I)
PY = sys.executable

import fellow_edits as FE  # noqa: E402
from common import find_doses  # noqa: E402


def ok(name, cond, detail=""):
    if not cond:
        print("CHECK %s FAILED%s" % (name, (": " + str(detail)[-2500:]) if detail else ""))
        sys.exit(1)
    print("CHECK %s OK" % name)


def run(*args, cwd=None):
    r = subprocess.run([PY] + [str(x) for x in args], capture_output=True, text=True, cwd=cwd)
    return r.returncode, r.stdout + r.stderr


def entry(pid, mrn, name, fellow, handoff=None, room="401", updated="2026-09-07T07:10:00Z"):
    e = {"room": room, "name": name, "resident": "XX", "new": False, "uc": False, "floor": "4th floor", "mrn": mrn, "pid": pid,
         "source": "run", "updated_at": updated, "fellow_edited": fellow}
    if handoff is not None:
        e["handoff"] = handoff
    return e


TEXT_A = ("Alpha line one: fever settled, cultures 05/09 pending\n"
          "Meropenem 1 g IV q8h D4 – Vanco 15mg/kg q12h stopped\n"
          "Plan: narrow to ceftriaxone 2 g OD if the culture allows, stop day 7")
TEXT_C = "Self-limiting rash\nPlan: no antibiotics\nCovid negative\nPlan: review 08/09"


def service_list(census_pids):
    """A service list for the stage census (pids and MRNs as the census has them)."""
    P = census_pids
    return {"v": 1, "list_date": "2026-09-07", "exported_at": "2026-09-07T07:30:00Z", "exported_by": "fixture",
            "last_edit_at": "2026-09-07T07:20:00Z", "list_text": "fixture list", "handoff_text": "fixture handoff",
            "patients": [entry(P["P0001"][0], P["P0001"][1], "Alpha Tester One", True, TEXT_A),
                         entry(P["P0002"][0], P["P0002"][1], "Bravo Tester Two", False, "Auto text, not edited.\nPlan: as per the run"),
                         entry("P9999", P["P0003"][1], "Charlie Tester Three", True, "Plan: follow the MRN link\nSecond line"),
                         entry(P["P0009"][0], P["P0009"][1], "Oscar Tester Fourteen", True),
                         entry(P["P0013"][0], P["P0013"][1], "Lima Tester Ten", True, TEXT_C),
                         entry("P0777", "900777", "Zulu Notoncensus", True, "Plan: nothing to read")],
            "removed": [dict(entry(P["P0004"][0], P["P0004"][1], "Golf Tester Seven", True, "Plan: removed, never read"),
                             removed_at="2026-09-07T07:15:00Z")]}


# ======================================================================= F1 extract
CEN = [{"pid": "P1", "mrn": "900101", "room": "401", "name": "Ann Example"}, {"pid": "P2", "mrn": "900102", "room": "402", "name": "Ben Example"},
       {"pid": "P3", "mrn": "900103", "room": "403", "name": "Cid Example"}, {"pid": "P4", "mrn": "", "room": "404", "name": "Dee Example"},
       {"pid": "P5", "mrn": "900105", "room": "405", "name": "Eve Example"}, {"pid": "P6", "mrn": "900106", "room": "406", "name": "Fay Example"},
       {"pid": "P7", "mrn": "900107", "room": "407", "name": "Gus Example"}, {"pid": "P8", "mrn": "900108", "room": "408", "name": "Hal Example"}]
SVC = {"patients": [entry("P1", "900101", "Ann Example", True, TEXT_A), entry("P2", "900102", "Ben Example", False, "Plan: auto"),
                    entry("PX", "0900103", "Cid Example", "true", "Plan: by MRN"), entry("P4", "", "Dee Example", True),
                    entry("P5", "900105", "Eve Example", True, "   \n  "), entry("P9", "900109", "Not Oncensus", True, "Plan: x"),
                    entry("P7", "900107", "Gus Example", 1, "Plan: one as a number"),
                    entry("P8", "900108", "Hal Example", "false", "Plan: false as text")],
       "removed": [entry("P6", "900106", "Fay Example", True, "Plan: removed")]}
blocks, n = FE.extract(SVC, CEN)
B = {b["pid"]: b for b in blocks}
ok("f1_linked", set(B) == {"P1", "P3", "P7"} and n["by_pid"] == 2 and n["by_mrn"] == 1 and n["linked"] == 3, (sorted(B), n))
ok("f1_not_edited_removed_empty", "P2" not in B and "P6" not in B and "P4" not in B and "P5" not in B and "P8" not in B
   and n["empty"] == 2 and n["removed"] == 1 and n["not_on_census"] == 1 and n["fellow"] == 6 and n["fellow_loose"] == 2, n)
ok("f1_truthiness", [FE.is_fellow(v) for v in (True, 1, "true", "True", "1", " TRUE ", False, 0, "false", "0", None, "", 2, "yes")]
   == [True] * 6 + [False] * 8)
ok("f1_plan_first", B["P1"]["lines"][0].startswith("Plan: narrow to ceftriaxone") and len(B["P1"]["lines"]) == 3
   and FE.ordered_lines(TEXT_C) == ["Plan: no antibiotics", "Plan: review 08/09", "Self-limiting rash", "Covid negative"],
   B["P1"]["lines"])
allt = " ".join(l for b in blocks for l in b["lines"])
ok("f1_no_dose_no_dash", not find_doses(allt) and not re.search(r"\d\s?(?:g|mg)\b|\d\s?mg/kg", allt) and "–" not in allt
   and "—" not in allt and all(ord(ch) < 128 for ch in allt)
   and "Meropenem D4 - Vanco stopped" in B["P1"]["lines"]
   and B["P1"]["lines"][0] == "Plan: narrow to ceftriaxone if the culture allows, stop day 7", B["P1"]["lines"])
ok("f1_fields", B["P1"]["updated_at"] == "2026-09-07T07:10:00Z" and B["P3"]["pid"] == "P3" and B["P3"]["mrn"] == "900103"
   and B["P1"]["room"] == "401")
ok("f1_dates_kept", "cultures 05/09 pending" in allt)
ok("f1_no_service_list", FE.extract({}, CEN)[0] == [] and FE.extract({"patients": "x"}, CEN)[0] == [])

# ======================================================================= F2 CLI
sp, cp, od = os.path.join(W, "svc.json"), os.path.join(W, "census.json"), os.path.join(W, "out")
os.makedirs(od)
json.dump(SVC, open(sp, "w")); json.dump({"patients": CEN}, open(cp, "w"))
rc, o = run(os.path.join(I, "fellow_edits.py"), sp, cp, od)
txt = open(os.path.join(od, "fellow_edits.txt"), encoding="utf-8").read()
ok("f2_files_and_label", rc == 0 and "=== P1 | 401 | Ann Example | source: Service list, fellow edited 2026-09-07T07:10:00Z" in txt
   and "=== P3 |" in txt and len(json.load(open(os.path.join(od, "fellow_edits.json")))) == 3, o + txt)
pl = [l for l in o.splitlines() if l.startswith("PROBE fellow_edits:")]
ok("f2_probe_counts_only", pl and pl[0] == ("PROBE fellow_edits: 8 service list entries, 6 fellow edited (2 marked as text or number), "
                                            "3 linked to census (2 by pid, 1 by MRN), 1 fellow edited not on census, 2 with empty text, "
                                            "1 removed entries not read; 5 lines, 3 Plan lines") and o.strip().splitlines()[-1] == pl[0]
   and not any(x in o for x in ("Example", "900101", "ceftriaxone")), o)
json.dump({"patients": [dict(q, fellow_edited=False) for q in SVC["patients"]]}, open(sp, "w"))
rc, o = run(os.path.join(I, "fellow_edits.py"), sp, cp, od)
ok("f2_none_no_files", rc == 0 and not os.path.exists(os.path.join(od, "fellow_edits.txt"))
   and not os.path.exists(os.path.join(od, "fellow_edits.json")) and "no fellow-edited text" in o, o)
rc, o = run(os.path.join(I, "fellow_edits.py"), os.path.join(W, "absent.json"), cp, od)
ok("f2_missing_service_list", rc == 0 and "0 service list entries" in o, o)

# ======================================================================= F3 check
dp = os.path.join(W, "synth_delta.py")
open(dp, "w").write("DELTA = {'P1': {'updates': ['no change']}}\nNEW = {'P6': {}}\n"
                     "CHANGES = {'P2': [{'field': 'id_plan', 'kind': 'AMENDED', 'old': 'a', 'new': 'b', "
                     "'source': 'Service list, fellow edited 2026-09-07T07:10:00Z'}], "
                     "'P4': [{'field': 'id_plan', 'kind': 'AMENDED', 'old': 'a', 'new': 'b', 'source': 'ward doc'}]}\n"
                     "WAIVED = {'P5': [{'item': 'PLAN:  keep  as is', 'reason': 'changes nothing'}], "
                     "'P7': [{'item': 'Blood culture 05/09', 'reason': 'not relevant'}], "
                     "'P8': [{'item': 'other text', 'reason': 'the fellow edit adds nothing new'}]}\n")
jp = os.path.join(W, "fe.json")
json.dump([{"pid": p_, "room": "40" + p_[1], "updated_at": "t", "lines": ["Plan: keep as is", "Second line"]}
           for p_ in ("P1", "P2", "P3", "P4", "P5", "P6", "P7", "P8")], open(jp, "w"))
rc, o = run(os.path.join(I, "fellow_edits.py"), "check", dp, jp)
ok("f3_changes_or_matching_waiver", rc == 0 and [l.split()[2] for l in o.splitlines() if l.startswith("FELLOW UNDECLARED")]
   == ["P1", "P3", "P4", "P6", "P7"] and "FELLOW CHECK: 5 of 8 not declared" in o, o)

# ======================================================================= F6 doses (allowlist)
DOSES = {"pip/tazo 4.5 q6h": "pip/tazo", "cotrimoxazole 960 BID": "cotrimoxazole", "Penicillin 24 million IU/day": "Penicillin",
         "Vanco fifteen mg/kg q6h": "Vanco", "one gram IV ceftriaxone": "ceftriaxone", "two grams of ceftriaxone OD": "ceftriaxone OD",
         "five milligrams per kilo": "", "azithro 10 mg/kg day 1 then 5": "azithro day 1", "voriconazole 6 mg/kg x2 then 4": "voriconazole",
         "fluc 400 day 3": "fluc day 3", "Cipro 400 IV, 500 PO": "Cipro", "Amoxiclav 875/125 bid": "Amoxiclav", "SMX-TMP 800/160": "SMX-TMP",
         "Bactrim DS 2 tabs bid": "Bactrim DS", "Gentamicin x2 then 4": "Gentamicin", "teicoplanin 6/kg x3 then 6/kg": "teicoplanin",
         "Flagyl 7.5/kg": "Flagyl", "Isavuconazole 200 x6 then 200 daily": "Isavuconazole", "mero 40 mg per kilo per dose": "mero",
         "Mero 1 g q8h d3": "Mero d3", "Meropenem 1 g IV q8h D4 – Vanco 15mg/kg q12h stopped": "Meropenem D4 - Vanco stopped",
         "half a gram of vanco": "vanco", "Pen G 2.4 MU q4h": "Pen G", "Ceftriaxone 50-75 mg/kg OD": "Ceftriaxone", "2x1g vanco": "vanco",
         "Gent 7mg/kg OD D2": "Gent D2", "Augmentin 1.2g TDS": "Augmentin", "Mero 1": "Mero", "Co-trimoxazole 480 mg OD": "Co-trimoxazole",
         "Plan: stop day 7, then 5 days oral": "Plan: stop day 7, oral"}
KEEP = {"HB 9 g/dL": "HB 9 g/dL", "glucose 180 mg/dL": "glucose 180 mg/dL", "eGFR 45 ml/min": "eGFR 45 ml/min", "day 3 of 7": "day 3 of 7",
        "D7 of 14": "D7 of 14", "D3/7 ceftriaxone": "D3/7 ceftriaxone", "Ceftriaxone started 03/12": "Ceftriaxone started 03/12",
        "CRP 40 mg/L, then 12": "CRP 40 mg/L", "Vanco trough 15-20": "Vanco trough 15-20", "AUC 400-600": "AUC 400-600",
        "UOP 3 cc/kg/h": "UOP 3 cc/kg/h", "BCx 05/09 at 06:00 neg": "BCx 05/09 at 06:00 neg", "T 38.5 at 6pm": "T 38.5 at 6pm",
        "BP 120/80, HR 110 bpm, SpO2 95%": "BP 120/80, HR 110 bpm, SpO2 95%", "K 4.5 Na 135": "K 4.5 Na 135",
        "COVID-19 negative, B12 low": "COVID-19 negative, B12 low", "Albumin 30 g/L": "Albumin 30 g/L", "CRP 80 -> 40 mg/L": "CRP 80 -> 40 mg/L"}
got6 = {k: FE.clean_line(k) for k in DOSES}
ok("f6_doses_go_whole", got6 == DOSES, {k: v for k, v in got6.items() if v != DOSES[k]})
gotk = {k: FE.clean_line(k) for k in KEEP}
ok("f6_labs_dates_counters_kept", gotk == KEEP, {k: v for k, v in gotk.items() if v != KEEP[k]})
PROTECT = re.compile(r"(?i)(?<![\d/])\d{1,2}/\d{1,2}(?:/\d{2,4})?(?![\d/])|(?<![A-Za-z])(?:day|D)\s?\d{1,3}(?:\s*(?:of|/)\s*\d{1,3})?"
                     r"|\d{1,2}[:h]\d\d|\d{1,2}\s?[ap]m|(?:COVID-19|B12|SpO2|CD4|H1N1)")


def leftovers(o):
    """digits outside a date, a day counter, a clock time or a named code (independent of find_doses)."""
    return re.findall(r"\d", PROTECT.sub(" ", o))


ok("f6_no_digit_left", not any(leftovers(v) or find_doses(v) for v in got6.values()), {k: v for k, v in got6.items() if leftovers(v)})
import random  # noqa: E402
rnd = random.Random(20261206)
DRUGS = ["Vancomycin", "Vanco", "Meropenem", "Mero", "pip/tazo", "Piperacillin-Tazobactam", "Ceftriaxone", "Cefotaxime", "Ampicillin",
         "Gentamicin", "Gent", "Amikacin", "Cipro", "Levofloxacin", "Fluconazole", "fluc", "Voriconazole", "Isavuconazole", "Acyclovir",
         "Cotrimoxazole", "Bactrim DS", "SMX-TMP", "Amoxiclav", "Augmentin", "Clindamycin", "Flagyl", "Azithro", "Teicoplanin",
         "Linezolid", "Colistin", "Caspofungin", "Pen G", "Doxy", "Rifampicin", "Ertapenem", "Cefazolin", "Oseltamivir"]
NUMS = ["1", "2", "4.5", "1.2", "0.5", "15", "40", "100", "400", "500", "875/125", "800/160", "50-75", "10 to 20", "50 000", "24 million",
        "fifteen", "one", "two", "half a", "twenty five", "½", "7.5", "960", "6", "3"]
UNITS = ["mg", "g", "grams", "gram", "mg/kg", "mg/kg/day", "mg per kilo per dose", "/kg", "IU", "MU", "units", "IU/kg", "mcg", "ml",
         "tabs", "caps", "vial", "mg/kg/dose", "", "g IV", "mg PO"]
FREQ = ["bid", "tid", "qid", "q6h", "q8h", "q12h", "daily", "OD", "x2", "x3 then 6/kg", "then 5", "then 200 daily", "every 8 hours",
        "TDS", "", "once", "stat"]
CTX = [("", ""), ("D3 ", "D3"), ("day 2 ", "day 2"), ("from 05/09 ", "05/09"), ("", "")]
bad = []
for _ in range(3000):
    pre, must = rnd.choice(CTX)
    ph = "%s%s %s %s %s" % (pre, rnd.choice(DRUGS), rnd.choice(NUMS), rnd.choice(UNITS), rnd.choice(FREQ))
    o = FE.clean_line(ph)
    if leftovers(o) or find_doses(o) or (must and must not in o) or re.search(
            r"(?i)(?<![A-Za-z])(?:mg|mcg|IU|MU|units?|grams?|gram|tabs|caps|vial|ml)\b|/kg|\bthen\b|\bx\d", o):
        bad.append((ph, o))
ok("f6_fuzz_3000_phrases", not bad, bad[:8])

# ======================================================================= F7 Plan block
T7 = "Hx: fever\nPlan:\n - stop vanco\n - narrow to ceftriaxone\nMicro: BCx 05/09 neg\n  indented note\n\nPlan: second block\n- with a bullet\nCovid: neg"
ok("f7_plan_block_unit", FE.ordered_lines(T7) == ["Plan:", "- stop vanco", "- narrow to ceftriaxone", "Plan: second block", "- with a bullet",
                                                 "Hx: fever", "Micro: BCx 05/09 neg", "indented note", "Covid: neg"], FE.ordered_lines(T7))
ok("f7_crlf_and_top_level_only", FE.ordered_lines("A\r\nPlan:\r\n - x\r\n - y\r\nB: z") == ["Plan:", "- x", "- y", "A", "B: z"]
   and FE.ordered_lines("Hx:\n- Plan: old plan inside a list\n  Plan: indented\nPlan: real\n- a")
   == ["Plan: real", "- a", "Hx:", "- Plan: old plan inside a list", "Plan: indented"])
ok("f7_block_ends_at_blank_and_heading", FE.ordered_lines("A\nPlan: x\n  y\n\n  z\nB: w") == ["Plan: x", "y", "A", "z", "B: w"]
   and FE.ordered_lines("Plan: x\nNext line plain\n- bullet") == ["Plan: x", "Next line plain", "- bullet"])

# ======================================================================= F8 header fields
SV8 = {"patients": [entry("P1", "900101", "Ann – Éxample", True, "Plan: x", room="4–1", updated="2026–09–07")]}
b8, _ = FE.extract(SV8, [{"pid": "P1", "mrn": "900101", "room": "", "name": ""}])
o8 = os.path.join(W, "out8"); os.makedirs(o8)
json.dump(SV8, open(os.path.join(W, "sv8.json"), "w")); json.dump({"patients": [{"pid": "P1", "mrn": "900101"}]}, open(os.path.join(W, "c8.json"), "w"))
rc, o = run(os.path.join(I, "fellow_edits.py"), os.path.join(W, "sv8.json"), os.path.join(W, "c8.json"), o8)
raw8 = open(os.path.join(o8, "fellow_edits.txt"), "rb").read() + open(os.path.join(o8, "fellow_edits.json"), "rb").read()
ok("f8_headers_ascii", b8[0]["name"] == "Ann - ?xample" and b8[0]["room"] == "4-1" and b8[0]["updated_at"] == "2026-09-07"
   and all(c < 128 for c in raw8), (b8, raw8[:300]))

# ======================================================================= F4/F5 prep and build on the stage
if STAGE and os.path.isdir(STAGE):
    S = os.path.join(W, "stage")
    shutil.copytree(STAGE, S)
    cen = json.load(open(os.path.join(S, "out", "census.json"), encoding="utf-8"))["patients"]
    PIDS = {c["pid"]: (c["pid"], c.get("mrn") or "") for c in cen}
    json.dump(service_list(PIDS), open(os.path.join(S, "in", "service_list.json"), "w", encoding="utf-8"))
    rc, o = run(os.path.join(I, "run.py"), "prep", "--date", "2026-09-07", "--work", S)
    ok("f4_prep_ok", rc == 0 and "STAGE OK: prep 2026-09-07" in o, o)
    fl = next((l for l in o.splitlines() if l.strip().startswith("fellow edits:")), "")
    ok("f4_probe_line", "PROBE fellow_edits: 6 service list entries, 5 fellow edited (0 marked as text or number), 3 linked to census (2 by pid, 1 by MRN)" in fl
       and "1 with empty text" in fl and "1 removed entries not read" in fl, o)
    cen2 = {c["pid"] for c in json.load(open(os.path.join(S, "out", "census.json"), encoding="utf-8"))["patients"]}
    fe = json.load(open(os.path.join(S, "out", "fellow_edits.json"), encoding="utf-8"))
    ok("f4_blocks", [b["pid"] for b in fe] == [p for p in [c["pid"] for c in cen] if p in ("P0001", "P0003", "P0013")]
       and "P0004" not in cen2 and all(b["pid"] in cen2 for b in fe), ([b["pid"] for b in fe], sorted(cen2)))
    ft = open(os.path.join(S, "out", "fellow_edits.txt"), encoding="utf-8").read()
    ok("f4_text_clean", not find_doses(ft) and "source: Service list, fellow edited 2026-09-07T07:10:00Z" in ft
       and "Auto text" not in ft and "removed, never read" not in ft and all(ord(ch) < 128 for ch in ft), ft)
    # F5: build on a fresh stage copy (its synth_delta.py matches its base) with today's fellow edits file; the stage
    # delta names every census pid, so one undeclared pid is added to the file
    S5 = os.path.join(W, "stage_build")
    shutil.copytree(STAGE, S5)
    sd5 = open(os.path.join(S5, "synth_delta.py"), encoding="utf-8").read()
    ok("f5_fixture_shape", "'P0002'" in sd5 and "CHANGES = {}" in sd5 and "WAIVED = {'P0001'" in sd5.replace('"', "'"))
    fe5 = [{"pid": "P0001", "room": "708B", "name": "x", "updated_at": "2026-09-07T07:10:00Z",
            "lines": ["Plan: x", "Blood I: Klebsiella pneumoniae, narrow when sensitivities are back"]},
           {"pid": "P0002", "room": "ICU4B", "name": "y", "updated_at": "2026-09-07T07:12:00Z", "lines": ["Plan: y"]}]
    json.dump(fe5, open(os.path.join(S5, "out", "fellow_edits.json"), "w", encoding="utf-8"))
    rc, o = run(os.path.join(I, "run.py"), "build", "--date", "2026-09-07", "--long-date", "07 September 2026", "--work", S5)
    rp = os.path.join(S5, "out", "run_items_build.txt")
    ri = open(rp, encoding="utf-8").read() if os.path.exists(rp) else ""
    ok("f5_build_warns_not_gates", rc == 0 and "STAGE OK: build 2026-09-07" in o and "FELLOW CHECK: 1 of 2 not declared" in o
       and "[note] P0002 ICU4B: fellow-edited service list text (Service list, fellow edited 2026-09-07T07:12:00Z) has no CHANGES "
           "entry with that source and no WAIVED entry" in ri and "P0001" not in ri.split("fellow-edited")[0], o[-1500:] + ri)

    # F9: no service list today: yesterday's files go, through run.py prep
    S9 = os.path.join(W, "stage_stale")
    shutil.copytree(STAGE, S9)
    for f in ("fellow_edits.txt", "fellow_edits.json"):
        open(os.path.join(S9, "out", f), "w").write("stale")
    rc, o = run(os.path.join(I, "run.py"), "prep", "--date", "2026-09-07", "--work", S9)
    ok("f9_stale_removed", rc == 0 and not os.path.exists(os.path.join(S9, "out", "fellow_edits.txt"))
       and not os.path.exists(os.path.join(S9, "out", "fellow_edits.json"))
       and "no in/service_list.json: stale out/fellow_edits.txt, out/fellow_edits.json removed" in o, o[-800:])

    # ======================================================================= D1 differential against main
    def main_toolkit():
        """main's whole tree (idp/idp and tools/) in W/main_tree, or (None, None) without git or a main ref."""
        for ref in ("main", "origin/main"):
            d = os.path.join(W, "main_tree")
            os.makedirs(d, exist_ok=True)
            a_ = subprocess.run(["git", "-C", _REPO, "archive", ref], capture_output=True)
            if a_.returncode == 0 and a_.stdout:
                subprocess.run(["tar", "-x", "-C", d], input=a_.stdout, check=True)
                return os.path.join(d, "idp", "idp"), ref
        return None, None

    def outputs(d):
        res = {}
        for root, dirs, files in os.walk(d):
            dirs[:] = [x for x in dirs if x != "stage_logs"]
            for f in files:
                res[os.path.relpath(os.path.join(root, f), d)] = open(os.path.join(root, f), "rb").read()
        return res

    MAIN, ref = main_toolkit()
    if MAIN:
        mm = subprocess.run(["git", "-C", _REPO, "diff", "--quiet", ref, "--", "idp/idp/match.py"]).returncode
        ok("d1_match_py_unchanged", mm == 0)
        res, variants = {}, {"no_fellow": lambda d: json.dump(dict(service_list(PIDS), patients=[dict(q, fellow_edited=False)
                                                                                                 for q in service_list(PIDS)["patients"]]),
                                                               open(os.path.join(d, "in", "service_list.json"), "w")),
                             "no_service_list": lambda d: os.path.exists(os.path.join(d, "in", "service_list.json"))
                             and os.remove(os.path.join(d, "in", "service_list.json"))}
        for v, setup in variants.items():
            for who, tk in (("main1", MAIN), ("main2", MAIN), ("branch", I)):
                d = os.path.join(W, "diff_%s_%s" % (v, who))
                shutil.copytree(STAGE, d)
                setup(d)
                r = subprocess.run([PY, os.path.join(tk, "run.py"), "prep", "--date", "2026-09-07", "--work", d], capture_output=True, text=True)
                res[(v, who)] = (r.returncode, outputs(d))
        bad = []
        for v in variants:
            m1, m2, b = res[(v, "main1")], res[(v, "main2")], res[(v, "branch")]
            noisy = {k for k in set(m1[1]) | set(m2[1]) if m1[1].get(k) != m2[1].get(k)}  # differ between two main runs (times)
            diff = sorted(k for k in set(m1[1]) | set(b[1]) if k not in noisy and m1[1].get(k) != b[1].get(k))
            if m1[0] != b[0] or diff:
                bad.append((v, m1[0], b[0], diff))
            print("DIFF vs %s (%s): %d files compared, %d time-stamped files left out, %d differences"
                  % (ref, v, len(set(m1[1]) - noisy), len(noisy), len(diff)))
        ok("d1_prep_byte_identical_vs_main", not bad, bad)
        # build: the stage as test_stages left it (no fellow-edits file), main against the branch
        resb = {}
        for who, tk in (("main1", MAIN), ("main2", MAIN), ("branch", I)):
            d = os.path.join(W, "diffb_%s" % who)
            shutil.copytree(STAGE, d)
            r = subprocess.run([PY, os.path.join(tk, "run.py"), "build", "--date", "2026-09-07", "--long-date", "07 September 2026",
                                "--work", d], capture_output=True, text=True)
            resb[who] = (r.returncode, outputs(d))
        m1, m2, b = resb["main1"], resb["main2"], resb["branch"]
        noisy = {k for k in set(m1[1]) | set(m2[1]) if m1[1].get(k) != m2[1].get(k)}
        diffb = sorted(k for k in set(m1[1]) | set(b[1]) if k not in noisy and m1[1].get(k) != b[1].get(k))
        print("DIFF vs %s (build): %d files compared, %d time-stamped files left out, %d differences"
              % (ref, len(set(m1[1]) - noisy), len(noisy), len(diffb)))
        ok("d1_build_byte_identical_vs_main", m1[0] == b[0] == 0 and not diffb, (m1[0], b[0], diffb))
    else:
        print("SKIP d1: no main ref")
else:
    print("SKIP f4/f5/d1: no stage dir given (tests/run_e2e.sh passes it)")

print("FELLOW TESTS OK")
