#!/usr/bin/env python3
"""Pediatrics Handoff as the fifth ward doc (05.12.2026). Fictional data only (tests/peds_fixture.py).

Usage: test_peds.py <toolkit idp/idp dir> <workdir> [<stage dir left by test_stages.py> <e2e d1 dir> <e2e d2 dir>]
Prints "CHECK <name> OK" per check; exit 1 on the first failure; "PEDS TESTS OK" at the end.

  U1  bed token split from the name: NICU n, PICU n, a 3-digit ward room (with a wing letter), a truncated 2-digit
      token and no token -> room '?'
  U2  cell 0 fields: name up to the glued 'Dr' or label, attending (also after the MRN), co-attending kept, consults,
      DOB / DOA (dd/mm/yyyy), MRN glued to the next label, weight (Wt:, W:, BW in grams -> kg)
  U3  ID consult tag from 'Cs ID' only; the 'ID:' text stays in the row text
  U4  dated lines: the DOA first, never the DOB (it would read as a fresh date); newest dates kept
  U5  age at admission from the DOB first in the row text (a neonate reads None, never the mother's age)
  U6  antimicrobial lines from the medication column by drug name (toolkit list + paediatric and brand names);
      TPN, vitamins, caffeine, steroids, IVIG left out; each line cut at its day counter
  U7  no dose anywhere in the row (common.find_doses finds none); lab values and rates kept
  U8  lines re-split where the export glued them; 'PRNQ4h', 'IVIG', 'nCPAP' kept whole
  U9  sections and groups by bed; the banner, header and rule rows skipped
  U10 CLI: the four-doc call unchanged, a fifth doc optional (MISSING allowed), a wrong argument count refused
  U11 match.ward_lookup: rows link by name and age; the Pediatrics doc owns its rows over a cardio duplicate
  U12 review 05.12: MRN join for Pediatrics rows (same MRN links whatever the name, different MRNs never link),
      age veto (row under 1, patient 2+), mother and neonate, twins; adult docs keep the name rule
  U13 review 05.12: weight never reads as a date; dose ranges and all-caps units stripped; status column keeps lab
      values and urine output; 'Cs: ID', 'Cs IDDr X', labels without colon, 'NVD/CS', bed edge cases, 3-digit years
      and US dates, the year in the dated line cap; more brands; 'Allergy' and 'Took' lines are not antimicrobials
  U14 --stats per slot; run.py ward_read_items: a [note] per missing slot and per failed read
  M1  match.py (e2e fixture): a mother not on a ward row does not take her neonate's row; a removed mother is not
      brought back by a fresh neonate Cs ID row, which goes to out/peds_cs_id.json; no off-list entry from it
  M2  match.py orphan guard per doc: a doc missing today or on the last run is left out; a real fall still stops
  E1  run.py prep reads in/peds.json: the rows reach in/wards.json; a row with a census MRN enriches that packet;
      the Cs ID row becomes one [membership] run item; [note] items for the missing slots (needs the stage dir)
  E2  run.py prep without in/peds.json and no other doc: the existing path, unchanged, no run item
  E3  run.py prep with an in/peds.json that is an error object and the adult docs present: a failed read [note],
      and prep goes on without --allow-orphans
  U15 review round 3: qualifiers kept in antimicrobial lines; /24h, U/kg, 2x1g, Pen G, 1gIV; ID consult forms with
      the false-positive guards; bed forms; decimals are not dates
"""
import json, os, re, shutil, subprocess, sys

I, W = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
_W0 = sys.argv[2] if len(sys.argv) > 2 else ""
_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if not os.path.isabs(_W0) or os.path.abspath(_W0) in (_REPO, os.path.dirname(_REPO), "/") or os.path.abspath(_W0).startswith(_REPO + os.sep):
    sys.exit("refusing workdir %r: give an absolute path outside the repository (it is deleted first)" % _W0)
STAGE = os.path.abspath(sys.argv[3]) if len(sys.argv) > 3 else None
D1 = os.path.abspath(sys.argv[4]) if len(sys.argv) > 4 else None
D2 = os.path.abspath(sys.argv[5]) if len(sys.argv) > 5 else None
shutil.rmtree(W, ignore_errors=True)
os.makedirs(W)
sys.path.insert(0, I)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable

import parse_wards as P  # noqa: E402
import match  # noqa: E402
from common import find_doses  # noqa: E402
import peds_fixture  # noqa: E402
import run as RUNMOD  # noqa: E402


def ok(name, cond, detail=""):
    if not cond:
        print("CHECK %s FAILED%s" % (name, (": " + str(detail)[-2500:]) if detail else ""))
        sys.exit(1)
    print("CHECK %s OK" % name)


def run(*args, cwd=None):
    r = subprocess.run([PY] + [str(x) for x in args], capture_output=True, text=True, cwd=cwd)
    return r.returncode, r.stdout + r.stderr


TODAY = "2026-12-05"
rows = P.parse_peds_rows(peds_fixture.doc(TODAY))
R = {r["mrn"]: r for r in rows}
NICU, PICU, WARD, TRUNC = R.get("900101"), R.get("900102"), R.get("900103"), R.get("900104")
ok("peds_four_patient_rows", len(rows) == 4 and all([NICU, PICU, WARD, TRUNC]), [r.get("name") for r in rows])

# ======================================================================= U1 bed token
B = {h: P.peds_bed(h)[:2] for h in ("NICU 1Baby (X) Y", "NICU 12Baby Y", "PICU 3Zed Q", "PICU Zed Q", "352Yara Q",
                                     "353ABob Q", "353Ada Q", "35 Xavi Q", "Nameonly Person")}
ok("u1_nicu", B["NICU 1Baby (X) Y"] == ("NICU1", "NICU") and B["NICU 12Baby Y"] == ("NICU12", "NICU"), B)
ok("u1_picu", B["PICU 3Zed Q"] == ("PICU3", "PICU") and B["PICU Zed Q"] == ("PICU", "PICU"), B)
ok("u1_ward_room_no_wing_guess", B["352Yara Q"] == ("352", "Paediatric ward") and B["353ABob Q"] == ("353", "Paediatric ward")
   and B["353Ada Q"] == ("353", "Paediatric ward") and P.peds_head("352 A NameDr X Y")["name"] == "A Name", B)
ok("u1_truncated_and_none", B["35 Xavi Q"] == ("?", "Paediatric ward (bed token truncated)")
   and B["Nameonly Person"] == ("?", "Pediatrics (no bed)"), B)

# ======================================================================= U2 cell 0 fields
ok("u2_name_split_from_glued_dr", NICU["name"] == "Baby Testmother Placeholder" and PICU["name"] == "Zed Testcase"
   and WARD["name"] == "Yara Fixturename" and TRUNC["name"] == "Xavi Testrow", [r["name"] for r in rows])
ok("u2_attending", NICU["attending"] == "Dr Alpha Example" and PICU["attending"] == "Dr. Gamma Example", NICU["attending"])
ok("u2_attending_after_mrn", WARD["attending"] == "Dr. Epsilon Example", WARD["attending"])
ok("u2_co_attending_kept", TRUNC["attending"] == "Dr Eta Example (Dr Theta Example)" and TRUNC["uc"] == TRUNC["attending"], TRUNC["attending"])
ok("u2_consults", NICU["consults"] == ["ID Dr Beta Example"] and PICU["consults"] == ["Cardio (Dr. Delta Example)"]
   and WARD["consults"] == ["Dr. Zeta Example"] and TRUNC["consults"] == ["Dr Iota Example"], [r["consults"] for r in rows])
ok("u2_dates_normalised", TRUNC["dob"] == "14/02/2023" and NICU["doa"] == "01/12/2026" and NICU["dob"] == "01/12/2026" and PICU["dob"] == "10/03/2019"
   and PICU["doa"] == "03/12/2026" and TRUNC["doa"] == "05/12/2026", [(r["dob"], r["doa"]) for r in rows])
ok("u2_mrn_glued_to_next_label", [r["mrn"] for r in rows] == ["900101", "900102", "900103", "900104"])
ok("u2_weight", NICU["weight"] == "1450 grams" and NICU["weight_kg"] == 1.45 and PICU["weight"] == "22 kg"
   and WARD["weight"] == "16 kg" and TRUNC["weight"] is None and "Weight: 1450 grams" in NICU["text"], [r["weight"] for r in rows])
ok("u2_doc_name", {r["doc"] for r in rows} == {"Pediatrics"})

# ======================================================================= U3 ID consult
ok("u3_cs_id_tags", NICU["id_consult"] and not PICU["id_consult"] and not WARD["id_consult"] and not TRUNC["id_consult"])
ok("u3_cs_id_glued", P.parse_peds_rows("| 354Ann TestDr Foo BarCs ID DOB: 01/01/2020DOA: 01/12/2026MRN: 900105 | hx | exam | "
                                       "Meropenem 20mg/kg Q8h D1 | ID: keep |")[0]["id_consult"])
ok("u3_id_text_kept", "ID: -keep ampicillin" in NICU["text"] and "ID: -keep ampicillin" in NICU["cells"]["PENDINGS"], NICU["text"][-300:])
ok("u3_no_uc_id", not any(r["uc_id"] for r in rows))

# ======================================================================= U4 dated lines
ok("u4_doa_first", all(r["dated_lines"][0] == "DOA: %s" % r["doa"] for r in rows), [r["dated_lines"][:1] for r in rows])
ok("u4_dob_never_in_text", all(r["dob"] not in r["text"] and r["dob"] not in " ".join(r["dated_lines"][1:])
                               and r["dob"][:5] not in r["text"] for r in (PICU, WARD, TRUNC)), PICU["text"][:300])
ok("u4_freshness_from_clinical_dates", match.row_is_fresh(NICU, TODAY) and match.row_newest(PICU, TODAY).isoformat() == "2026-12-04",
   match.row_newest(PICU, TODAY))
many = "| 351Ann TestDr Foo BarDOB: 01/01/2020DOA: 01/11/2026MRN: 900106 | hx | " + "".join(
    "Labs (%02d/11): wbc %d" % (d, d) for d in range(1, 21)) + "Labs (03/12): wbc 1 | none | none |"
mr = P.parse_peds_rows(many)[0]
ok("u4_newest_kept", any("(03/12)" in x for x in mr["dated_lines"]) and len(mr["dated_lines"]) == 15
   and not any("(01/11)" in x for x in mr["dated_lines"]), mr["dated_lines"])

# ======================================================================= U5 age
ok("u5_age_years_field", [r["age_years"] for r in rows] == [0, 7, 5, 3], [r["age_years"] for r in rows])
ok("u5_age_line_first", NICU["text"].startswith("OTHER: Age at admission: 0 yo") and PICU["text"].startswith("OTHER: Age at admission: 7 yo"),
   NICU["text"][:80])
ok("u5_text_age", match.text_age(NICU["text"]) is None and match.text_age(PICU["text"]) == 7 and match.text_age(WARD["text"]) == 5
   and match.text_age(TRUNC["text"]) == 3, [match.text_age(r["text"]) for r in rows])
ok("u5_age_years", P.age_years("29/02/2020", "28/02/2021") == 0 and P.age_years("29/02/2020", "01/03/2021") == 1
   and P.age_years("01/01/2027", "01/01/2026") is None and P.age_years("bad", "01/01/2026") is None)

# ======================================================================= U6 antimicrobials
ok("u6_nicu_abx", NICU["cells"]["ABX"] == "Ampicillin Q12h D3 / Gentamicin Q24h D3", NICU["cells"].get("ABX"))
ok("u6_picu_abx_brand", PICU["cells"]["ABX"] == "Ceftriaxone div bid D2 / Klacid BID D1", PICU["cells"].get("ABX"))
ok("u6_ward_abx_cut_at_glue", WARD["cells"]["ABX"] == "Ceftriaxone IV once / Clindamycin IV div Q8h D3", WARD["cells"].get("ABX"))
ok("u6_no_abx", "ABX" not in TRUNC["cells"])
words = {w: P.is_abx_word(w) for w in ("Ampi", "Genta", "Vanco", "Mero", "Cefotaxime", "Klacid", "Dalacin", "Linezolid",
                                       "Piperacillin", "Tazobactam", "Oflox", "Nystatin", "Lines", "Line", "PIP", "Levetiracetam",
                                       "Pulmicort", "Caffeine", "Pediavit", "Paracetamol", "Solumedrol", "Ventolin", "IVIG",
                                       "Konakion", "Lipids", "ampoule", "Metronome")}
ok("u6_abx_words", all(words[w] for w in ("Ampi", "Genta", "Vanco", "Mero", "Cefotaxime", "Klacid", "Dalacin", "Linezolid",
                                          "Piperacillin", "Tazobactam", "Oflox", "Nystatin"))
   and not any(words[w] for w in ("Lines", "Line", "PIP", "Levetiracetam", "Pulmicort", "Caffeine", "Pediavit", "Paracetamol",
                                  "Solumedrol", "Ventolin", "IVIG", "Konakion", "Lipids", "ampoule", "Metronome")), words)
ok("u6_combined_name", P.peds_abx(P.peds_lines("Meds Piperacillin-Tazobactam 100mg/kg/dose Q8h D9Pediafer OD")) == ["Meds Piperacillin-Tazobactam Q8h D9"],
   P.peds_abx(P.peds_lines("Meds Piperacillin-Tazobactam 100mg/kg/dose Q8h D9Pediafer OD")))

# ======================================================================= U7 doses
leaks = [(r["mrn"], k, find_doses(v)) for r in rows for k, v in r["cells"].items() if k != "ACTIVE" and find_doses(v)]
ok("u7_no_dose_in_cells", not leaks, leaks)
# the status column keeps lab values and weights; find_doses reads only the weight gain in grams there
act = [(r["mrn"], find_doses(r["cells"].get("ACTIVE", ""))) for r in rows if find_doses(r["cells"].get("ACTIVE", ""))]
ok("u7_status_only_weight_gain", act == [("900101", ["20g"])], act)
ok("u7_no_mg_kg", not any(re.search(r"\d\s?(?:mg|g|meq|ml|cc)\s?/\s?kg", r["text"], re.I) for r in rows)
   and not any(re.search(r"\d\s?(?:mg|mcg|IU)\b(?!\s*\d)(?!\s*/\s*d?L)", r["text"], re.I) for r in rows), [r["text"] for r in rows])
ok("u7_no_dose_in_dated_lines", not any(find_doses(x) for r in rows for x in r["dated_lines"] if "(+" not in x))
ok("u7_history_dose_stripped", "augmentin div BID for 7 days" in WARD["cells"]["HDR"] and "90" not in WARD["cells"]["HDR"], WARD["cells"]["HDR"])
ok("u7_labs_and_rates_kept", "Hb 10 g/dL" in NICU["cells"]["ACTIVE"] and "CO2 22 Mg 2" in NICU["cells"]["ACTIVE"]
   and "CRP 15 mg/L" in NICU["cells"]["ACTIVE"] and "rate 60 cc/hr" in PICU["cells"]["MEDS"], NICU["cells"]["ACTIVE"])
ok("u7_strip_examples", P.peds_strip_doses("Sildenafil 2.5mg/ML 1ml OD") == "Sildenafil OD"
   and P.peds_strip_doses("TFI: 160cc/kg/dayD30%W") == "TFI: D30%W"
   and P.peds_strip_doses("Caffeine loading dose 20 mg/kg once then 5 mg/kg OD D5") == "Caffeine loading dose once then OD D5"
   and P.peds_strip_doses("PULMICORT 0.5MG BID") == "PULMICORT BID",
   [P.peds_strip_doses(x) for x in ("Sildenafil 2.5mg/ML 1ml OD", "TFI: 160cc/kg/dayD30%W", "PULMICORT 0.5MG BID")])

# ======================================================================= U8 glued lines
ok("u8_glue_split", P.peds_lines("Q8h D9Pediafer OD") == ["Q8h D9", "Pediafer OD"]
   and P.peds_lines("BIDMotilium TID") == ["BID", "Motilium TID"] and P.peds_lines("Q4hNSS neb") == ["Q4h", "NSS neb"]
   and P.peds_lines("D3PARACETAMOL PRNADVIL PRN") == ["D3", "PARACETAMOL PRN", "ADVIL PRN"]
   and P.peds_lines("(central)UV line") == ["(central)", "UV line"],
   [P.peds_lines(x) for x in ("BIDMotilium TID", "D3PARACETAMOL PRNADVIL PRN")])
ok("u8_kept_whole", P.peds_lines("NSS Neb PRNQ4h") == ["NSS Neb PRNQ4h"] and P.peds_lines("IVIG once") == ["IVIG once"]
   and P.peds_lines("Resp: nCPAP PEEP 5") == ["Resp: nCPAP PEEP 5"] and P.peds_lines("PULMICORT 0.5MG BID") == ["PULMICORT 0.5MG BID"]
   and P.peds_lines("Mr McDonald") == ["Mr McDonald"] and P.peds_lines("CRP 15 mg/LBlood x") == ["CRP 15 mg/L", "Blood x"],
   [P.peds_lines(x) for x in ("NSS Neb PRNQ4h", "Resp: nCPAP PEEP 5", "CRP 15 mg/LBlood x")])
ok("u8_line_breaks_respected", P.peds_lines("Vancomycin q6h&#10;Meropenem q8h".replace("&#10;", "\n")) == ["Vancomycin q6h", "Meropenem q8h"])

# ======================================================================= U9 sections, groups, noise
ok("u9_sections", [r["section"] for r in rows] == ["NICU", "PICU", "Paediatric ward", "Paediatric ward (bed token truncated)"])
ok("u9_groups", [r["group"] for r in rows] == ["Paeds", "Paeds", "3rd floor", "Paeds"] and [r["room"] for r in rows] == ["NICU2", "PICU3", "352", "?"],
   [(r["room"], r["group"]) for r in rows])
st = {}
P.parse_peds_rows(peds_fixture.doc(TODAY), stats=st)
ok("u9_banner_skipped", st.get("skipped") == 1 and not any("Nursery" in (r["name"] + r["text"]) for r in rows), st)
ok("u9_empty_doc", P.parse_peds_rows("|  |  |  |  |  |\n| :-: | :-: | :-: | :-: | :-: |\n") == [])

# ======================================================================= U11 linking
ok("u11_link_by_name_and_age", match.ward_lookup(rows, "Zed Testcase", age=7)[:1] == [PICU]
   and match.ward_lookup(rows, "Zed Testcase", age=40) == [] and match.ward_lookup(rows, "Baby Testmother Placeholder") == []
   and match.ward_lookup(rows, "Baby Testmother Placeholder", mrn="900101") == [NICU])
cardio = {"doc": "cardio", "name": "Zed Testcase", "doa": "20/11/2026", "text": "", "cells": {}}
cardio2 = {"doc": "cardio", "name": "Zed Testcase Other", "doa": "20/11/2026", "text": "", "cells": {}}
hits = match.ward_lookup([cardio, cardio2, PICU], "Zed Testcase", age=7, mrn="900102")
ok("u11_pediatrics_owns_its_rows", hits[0] is PICU and cardio2 not in hits and "Pediatrics" in match.OWN_DOCS, [h["doc"] for h in hits])

# ======================================================================= U12 MRN join, age veto, mother and neonate, twins
WL = match.ward_lookup
ok("u12_same_mrn_links_whatever_the_name", WL(rows, "Completely Different Name", mrn="900102") == [PICU]
   and WL(rows, "Other Name", mrn="0900102") == [PICU])
ok("u12_same_mrn_beats_text_age", WL(rows, "Other Name", age=60, mrn="900102") == [PICU])
ok("u12_different_mrn_never_links", WL(rows, "Zed Testcase", age=7, mrn="800001") == [])
# the mother: same surname and given name in the neonate row's name
ok("u12_mother_mrn_known", WL(rows, "Testmother Placeholder", age=34, mrn="800002") == [])
ok("u12_mother_mrn_unknown", WL(rows, "Testmother Placeholder", age=34) == [] and WL(rows, "Testmother Placeholder") == [])
ok("u12_neonate_links_by_mrn_only", all(WL([NICU], "Baby Testmother Placeholder", age=a) == [] for a in (None, 0, 1, 2))
   and WL([NICU], "Anything", mrn="900101") == [NICU])
one = dict(PICU, name="Ann Onetest", age_years=1, mrn="900150", text="OTHER: Age at admission: 1 yo (from the DOB)")
ok("u12_age_one_name_rule", WL([one], "Ann Onetest", age=1) == [one] and WL([one], "Ann Onetest", age=2) == [one]
   and WL([one], "Ann Onetest", age=30) == [])
nb0 = dict(PICU, name="Twin A Placeholder", age_years=3, mrn="900151")
ok("u12_twin_named_mrn_only", WL([nb0], "Twin A Placeholder", age=3) == [] and WL([nb0], "x", mrn="900151") == [nb0])
TW = P.parse_peds_rows("\n".join([
    "| NICU 5Baby PlaceholderDr Foo BarDOB: 01/12/2026DOA: 01/12/2026MRN: 900111 | twin A | stable (03/12) | Ampicillin Q12h D2 | - |",
    "| NICU 6Baby PlaceholderDr Foo BarDOB: 01/12/2026DOA: 01/12/2026MRN: 900112 | twin B | stable (03/12) | Gentamicin Q24h D2 | - |"]))
ok("u12_twins_by_mrn", len(TW) == 2 and match.name_sim(TW[0]["name"], TW[1]["name"]) == 1.0
   and WL(TW, "Baby Placeholder", mrn="900111") == [TW[0]] and WL(TW, "Baby Placeholder", mrn="900112") == [TW[1]],
   [t["name"] for t in TW])
adult = {"doc": "floors", "name": "Zed Testcase", "mrn": "800001", "text": "", "cells": {}, "age_years": 0}
ok("u12_owning_only_on_mrn_link", cardio2 in WL([cardio2, PICU], "Zed Testcase", age=7)
   and cardio2 not in WL([cardio2, PICU], "Zed Testcase", age=7, mrn="900102"), [h["doc"] for h in WL([cardio2, PICU], "Zed Testcase", age=7)])
ok("u12_adult_docs_unchanged", WL([adult], "Zed Testcase", age=40, mrn="900102") == [adult])

# ======================================================================= U13 review findings
dl = [r for r in P.parse_peds_rows(peds_fixture.doc(TODAY, ["| 351Ann TestDr Foo BarDOB: 01/01/2026DOA: 01/09/2026MRN: 900107W: 3.12kg "
                                                             "| hx | exam | none | none |"]))
      if r["mrn"] == "900107"][0]
ok("u13_weight_not_a_date", dl["weight"] == "3120 grams" and str(match.row_newest(dl, TODAY)) == "2026-09-01"
   and not re.search(r"\b\d{1,2}[./]\d{1,2}\b", dl["cells"]["OTHER"]), (dl["weight"], match.row_newest(dl, TODAY)))
ok("u13_weight_text", P.weight_text(12.5) == "12500 grams" and P.weight_text(13) == "13 kg" and P.weight_text(0.72) == "720 grams")
DOSES = ["Amoxil 80-90 mg/kg/day div BID D2", "Cefazolin 50-75 mg/kg Q8h", "Vanco 500MGS q6h", "Mero 1 GMS q8h",
         "Acyclovir 10 MCG q8h", "Insulin 2 UNITS SC", "Ceftriaxone 50 to 75 mg/kg OD", "Gentamicin 4-5mg/kg Q24h",
         "Fluids 10-20 ml/kg bolus", "Ampicillin 100 MG/KG/DOSE Q8H"]
outs = [P.peds_strip_doses(" / ".join(P.peds_lines(x))) for x in DOSES]
ok("u13_dose_ranges_and_units", not any(find_doses(o) for o in outs) and not any(re.search(r"\d\s*-\s*(?:/|$|\s[A-Za-z])|\d+\s*to\s*$", o) for o in outs)
   and outs[0] == "Amoxil div BID D2" and outs[2] == "Vanco q6h" and outs[6] == "Ceftriaxone OD", outs)
ok("u13_glue_keeps_unit", P.peds_lines("Vanco 500MGS q6h") == ["Vanco 500MGS q6h"] and P.peds_lines("Mero 1GMS") == ["Mero 1GMS"])
LABS = ["UOP 3 cc/kg/h", "Fibrinogen 1.5 g/L", "Albumin 30 g/L", "IgG 4 g/L", "Hb 10g", "Na 135 mmol K 4.5 meq",
        "Protein 1.2 g/24h", "Ca 9 mg%", "Blood glucose 45 mg", "CW: 1.40 (+20g)", "Labs (04.12): wbc 12, CO2 22 Mg 2"]
ok("u13_status_keeps_labs", [P.peds_strip_status(x) for x in LABS] == LABS, [P.peds_strip_status(x) for x in LABS])
ok("u13_status_strips_drug_doses", P.peds_strip_status("Received ceftriaxone 100 mg/kg in the ER (03/12), CRP 40 mg/L")
   == "Received ceftriaxone in the ER (03/12), CRP 40 mg/L"
   and P.peds_strip_status("Caffeine 20 mg/kg load, UOP 3 cc/kg/h") == "Caffeine load, UOP 3 cc/kg/h",
   P.peds_strip_status("Received ceftriaxone 100 mg/kg in the ER (03/12), CRP 40 mg/L"))
ok("u13_history_lab_conc_kept", P.peds_strip_doses("Albumin 30 g/L, Ca 9 mg%, on augmentin 90mg/kg") == "Albumin 30 g/L, Ca 9 mg%, on augmentin")


def H(c0):
    return P.peds_head(c0)


h1, h2, h3 = H("354Ann TestDr Foo BarCs IDDr Baz QuxMRN: 900120"), H("354Ann TestDr Foo BarCs: ID DOB: 01/01/2020"), H("354Ann TestCs. Infectious diseases MRN 900121")
ok("u13_cs_glued_and_colon", h1["consults"] == ["ID Dr Baz Qux"] and h2["consults"] == ["ID"]
   and P.id_consulted(P.PEDS_LABEL.sub(" ", h1["head"]), h1["consults"]) and P.id_consulted("", h2["consults"])
   and P.id_consulted("", h3["consults"]), (h1["consults"], h2["consults"]))
h4 = H("352Ann TestDr Foo BarMRN 900103 DOB 01/01/2020 DOA 02/12/2026 Weight 16 kg")
ok("u13_labels_without_colon", h4["mrn"] == "900103" and h4["dob"] == "01/01/2020" and h4["doa"] == "02/12/2026"
   and h4["weight_kg"] == 16.0 and h4["name"] == "Ann Test", h4)
h5 = H("352Ann TestDr Foo BarMRN: 900103Wt16kg")
ok("u13_weight_glued", h5["weight_kg"] == 16.0, h5)
h6 = H("NICU 3Baby TestDr Foo Bar born by NVD/CS Mom BG: A+MRN: 900130")
ok("u13_nvd_cs_not_consult", h6["consults"] == [] and h6["mrn"] == "900130", h6["consults"])
BE = {x: P.peds_bed(x)[:2] for x in ("3521Ann Test", "NICU 123Baby Test", "PICU-3Zed Q", "350g Baby Test", "12 beds occupied")}
ok("u13_bed_edges", BE["3521Ann Test"] == ("?", "Pediatrics (bed token unreadable)") and BE["NICU 123Baby Test"] == ("NICU", "NICU")
   and BE["PICU-3Zed Q"] == ("PICU3", "PICU") and BE["350g Baby Test"] == ("?", "Pediatrics (no bed)")
   and BE["12 beds occupied"] == ("?", "Pediatrics (no bed)"), BE)
ok("u13_bed_edge_names", H("NICU 123Baby TestDr Foo Bar")["name"] == "Baby Test" and H("350g Baby TestDr Foo Bar")["name"] == "Baby Test")
ok("u13_banner_not_patient", P.parse_peds_rows("| 12 beds occupied, 3 isolation | note | | | |\n| 12 Beds occupied | note | | | |") == [])
ok("u13_dates", P.norm_date("01/01/202") is None and P.norm_date("12/25/2026") == "25/12/2026" and P.norm_date("31/02/2026") is None
   and P.norm_date("5.7.21") == "05/07/2021")
yr = "| 351Ann TestDr Foo BarDOB: 01/01/2020DOA: 30/12/2026MRN: 900108 | hx | " + "".join(
    "Labs (%02d/12): wbc %d" % (d, d) for d in range(10, 30)) + "Labs (02/01): wbc 1 | none | none |"
yrr = P.parse_peds_rows(yr)[0]
ok("u13_year_in_cap", any("(02/01)" in x for x in yrr["dated_lines"]) and not any("(10/12)" in x for x in yrr["dated_lines"]),
   yrr["dated_lines"])
ok("u13_more_brands", all(P.is_abx_word(w) for w in ("Suprax", "Keflex", "Amoxil", "Clamoxyl", "Orelox", "Ceclor", "Cefzil",
                                                   "Fucidin", "Septra", "Ambisome", "Chloramphenicol", "Neomycin", "Nafcillin",
                                                   "Isoniazid", "Foscarnet")))
ok("u13_allergy_took_not_abx", P.peds_abx(["Allergy: penicillin, augmentin", "Placed on NC Took Augmentin 3.5 days",
                                           "previously on ceftriaxone", "Keflex 25mg/kg Q6h D1"]) == ["Keflex Q6h D1"],
   P.peds_abx(["Allergy: penicillin, augmentin", "Placed on NC Took Augmentin 3.5 days", "Keflex 25mg/kg Q6h D1"]))

# ======================================================================= U15 review round 3
QUAL = ["Stopped Ampicillin 100mg/kg Q8h D5", "D/C Gentamicin today", "Hold Gent 4mg/kg", "Plan to start Meropenem 20mg/kg if febrile",
        "Switched from Ceftriaxone to Augmentin 45mg/kg BID D1", "Discontinued vancomycin", "Completed 7 days of cefotaxime",
        "s/p Klacid", "Off Mero", "Consider Fluconazole 6mg/kg", "Will add Clindamycin"]
ok("u15_qualifiers_kept", P.peds_abx(QUAL) == ["Stopped Ampicillin Q8h D5", "D/C Gentamicin today", "Hold Gent",
                                              "Plan to start Meropenem if febrile", "Switched from Ceftriaxone to Augmentin BID D1",
                                              "Discontinued vancomycin", "Completed 7 days of cefotaxime", "s/p Klacid", "Off Mero",
                                              "Consider Fluconazole", "Will add Clindamycin"], P.peds_abx(QUAL))
ok("u15_exclusions_kept", P.peds_abx(["Allergy: augmentin", "Took Augmentin 3 days", "previously on Mero", "prior cefotaxime"]) == [])
D24 = ["Vanco 500mg/24h", "Fluconazole 100 mg/24 h", "Ceftriaxone 2 g/24h", "1g/24h", "Pen G 50000 U/kg Q6h", "Penicillin G 100000 U/kg Q4h",
       "Vanco 2x1g q12h", "Ceftriaxone 1gIV Q24h D2"]
o24 = [P.peds_strip_doses(" / ".join(P.peds_lines(x))) for x in D24]
INDEP = re.compile(r"\d\s?(?:mg|g|mcg|U|IU|units?)\b(?!\s*/\s*d?L)|\d\s*(?:U|IU)\s*/\s*kg|\d[xX]\d+(?:\.\d+)?\s?(?:g|mg)")
ok("u15_dose_leaks", not any(find_doses(o) or INDEP.search(o) for o in o24)
   and o24 == ["Vanco", "Fluconazole", "Ceftriaxone", "", "Pen G Q6h", "Penicillin G Q4h", "Vanco 2x q12h", "Ceftriaxone IV Q24h D2"], o24)
ok("u15_labs_24h_and_units_kept", P.peds_strip_doses("Protein 1.2 g/24h") == "Protein 1.2 g/24h" and P.peds_strip_doses("ALT 40 U/L") == "ALT 40 U/L")
ok("u15_pen_g_abx", P.peds_abx(["Pen G 50000 U/kg Q6h D2", "Ceftriaxone 1gIV Q24h D2"]) == ["Pen G Q6h D2", "Ceftriaxone IV Q24h D2"],
   P.peds_abx(["Pen G 50000 U/kg Q6h D2"]))
CSX = {"354Ann TestDr Foo BarCsID MRN: 900120": True, "354Ann Test cs ID Dr X MRN 900121": True,
       "354Ann TestCs Neuro, ID MRN 900122": True, "354Ann TestCs Neuro Dr X / ID Dr Y MRN 900123": True,
       "354Ann TestCs Hemato for IDA MRN 900124": False, "354Ann Test born NVD/CS MRN 900125": False,
       "354Ann Test C/S MRN 900126": False, "354Ann Test CSF MRN 900127": False, "354Idris Lucas MRN 900128": False,
       "354Ann LucasDr X Y MRN 900129": False, "354Ann TestDr Foo BarCsIDDOB: 01/01/2020MRN: 900140": True}
got = {k: P.peds_id_consulted(P.PEDS_LABEL.sub(" ", P.peds_head(k)["head"]), P.peds_head(k)["consults"]) for k in CSX}
ok("u15_id_consult_forms", got == CSX, got)
ok("u15_adult_id_consulted_unchanged", not P.id_consulted("", ["Neuro, ID"]) and P.id_consulted("", ["ID Dr X"]))
NB = {"NICU 02Baby": ("NICU2", "NICU"), "Room 352Ann": ("352", "Paediatric ward"), "NICU #3Baby": ("NICU3", "NICU"),
      "PICU:3Zed": ("PICU3", "PICU"), "room 351 Ann": ("351", "Paediatric ward")}
ok("u15_bed_forms", {k: P.peds_bed(k)[:2] for k in NB} == NB, {k: P.peds_bed(k)[:2] for k in NB})
# ======================================================================= U16 review round 4
def main_row_newest(row, today):
    """match.row_newest exactly as on main (the adult docs must read dates as before)."""
    import datetime as _d
    t0 = _d.date.fromisoformat(today); best = None
    txt = (row.get("text") or "") + " " + " ".join(row.get("dated_lines") or [])
    for d, m in re.findall(r"\b(\d{1,2})[./](\d{1,2})\b", txt):
        try:
            x = _d.date(t0.year, int(m), int(d))
        except ValueError:
            continue
        if x > t0 + _d.timedelta(days=2):
            continue
        best = x if best is None or x > best else best
    return best


ADULT_STR = ["CRP 03.12.2026 80", "Hb 03.12.2026", "WBC 3.12.26: 14", "3.12 L knee", "3.12 U/S abd", "3.12 g-tube",
             "lap chole under GA 3.12", "Albendazole 3.12", "T 3.12", "Ca 3.12", "BW: 1.12 kg", "CW 2.12", "CRP 3.12"]
ok("u16_adult_dates_as_on_main", all(match.row_newest({"doc": d, "text": t, "dated_lines": []}, TODAY) ==
                                     main_row_newest({"text": t, "dated_lines": []}, TODAY)
                                     for t in ADULT_STR for d in ("floors", "icu", "cardio", "neuro", None))
   and all(str(match.row_newest({"doc": "floors", "text": t, "dated_lines": []}, TODAY)) == "2026-12-03"
           for t in ADULT_STR[:10]))


def PN(t):
    return match.row_newest({"doc": "Pediatrics", "text": t, "dated_lines": []}, TODAY)


ok("u16_peds_decimals_skipped", all(PN(t) is None for t in ("BW: 1.12 kg", "CRP = 3.12", "Wt 3.12kg", "pH: 3.12 / x",
                                                            "Hb 3.12 g/dL", "sat 3.12%", "CW: 2.12")), [PN(t) for t in ("BW: 1.12 kg", "Wt 3.12kg")])
ok("u16_peds_real_dates_read", all(str(PN(t)) == "2026-12-03" for t in ("CRP 03.12.2026 80", "Hb 03.12.2026", "WBC 3.12.26: 14",
                                                                        "3.12 L knee", "3.12 U/S abd", "3.12 g-tube", "lap chole under GA 3.12",
                                                                        "Albendazole 3.12", "T 3.12", "Ca 3.12", "Labs (03.12): wbc 12",
                                                                        "CXR 03/12: clear")), [PN(t) for t in ADULT_STR])
TRAIL = ["Vanco 15mg/kg Q6h D5 stopped", "Mero 20mg/kg Q8h D3 - D/C today", "Gent 4mg/kg D2 (hold, level high)", "Ampi D5 off",
         "Cefotaxime D7 completed", "Ceftriaxone 75mg/kg D7 then switch to Cefixime PO", "Ampicillin 100mg/kg D3 Gentamicin 4mg/kg D3",
         "Planned: Meropenem if febrile"]
ok("u16_abx_trailing_and_two_drugs", P.peds_abx(TRAIL) == ["Vanco Q6h D5 stopped", "Mero Q8h D3 - D/C today", "Gent D2 (hold, level high)",
                                                          "Ampi D5 off", "Cefotaxime D7 completed", "Ceftriaxone D7 then switch to Cefixime PO",
                                                          "Ampicillin D3", "Gentamicin D3", "Planned: Meropenem if febrile"], P.peds_abx(TRAIL))
ok("u16_abx_status_words_kept", all(any(w in x for x in P.peds_abx(TRAIL)) for w in ("stopped", "D/C", "hold", "completed", "off", "Planned")))
LK = ["Received vancomycin 50,000 units, UOP 3 cc/kg/h", "Ceftriaxone 2 grams IV", "Augmentin 875/125 BID", "Bactrim 160/800 mg BID",
      "Vanco 15/kg q6h", "Pen G 50,000 U/kg given", "Vanco 10 ml given, Na 135", "Vanco 15/kg/dose q6h", "Augmentin 400/57 5ml BID"]
lo = [P.peds_strip_status(x) for x in LK] + [P.peds_strip_doses(x) for x in LK]
OWN = re.compile(r"\d{2,3},\d{3}|\d\s?(?:grams?|ml|cc|U|units?)\b(?!\s*/\s*(?:kg/h|L))|\d{3,}\s?/\s?\d+|\d+\s?/\s?\d{3,}|\d\s?/\s?kg\b(?!/h)")
ok("u16_dose_leaks", not any(find_doses(o) or OWN.search(o) for o in lo), [o for o in lo if find_doses(o) or OWN.search(o)])
ok("u16_ratio_per_dose", P.peds_abx(["Vanco 15/kg/dose q6h"]) == ["Vanco q6h"] and P.peds_abx(["Ceftriaxone 1/7 D1"]) == ["Ceftriaxone 1/7 D1"],
   P.peds_abx(["Vanco 15/kg/dose q6h"]))
ok("u16_status_keeps_non_drug", P.peds_strip_status("Received vancomycin 50,000 units, UOP 3 cc/kg/h") == "Received vancomycin, UOP 3 cc/kg/h"
   and P.peds_strip_status("Vanco 10 ml given, Na 135") == "Vanco given, Na 135" and P.peds_strip_doses("Ceftriaxone 03/12-") == "Ceftriaxone 03/12-")
CS4 = {"354Ann TestCs Neuro (D/C ID) MRN 900141": False, "354Ann TestCs Surgery (ID aware) MRN 900142": False,
       "354Ann TestDr Foo BarcsID MRN 900143": True, "354Ann TestDr Foo Bar cs ID MRN 900144": True,
       "354Ann Test physics ID MRN 900145": False, "354Ann TestCs Neuro, ID MRN 900146": True}
g4 = {k: P.peds_id_consulted(P.PEDS_LABEL.sub(" ", P.peds_head(k)["head"]), P.peds_head(k)["consults"]) for k in CS4}
ok("u16_id_consult_guards", g4 == CS4 and P.peds_head("354Ann TestDr Foo BarcsID MRN 900143")["attending"] == "Dr Foo Bar", g4)
B4 = {"352-Kid": ("352", "Paediatric ward"), "352 - Kid": ("352", "Paediatric ward"), "PICU 3a Kid": ("PICU3A", "PICU"),
      "NICU 0Baby": ("NICU", "NICU"), "NICU 0 Baby": ("NICU", "NICU")}
ok("u16_bed_forms", {k: P.peds_bed(k)[:2] for k in B4} == B4 and P.peds_head("352 - KidDr X Y")["name"] == "Kid"
   and P.peds_head("PICU 3a KidDr X Y")["name"] == "Kid", {k: P.peds_bed(k)[:2] for k in B4})
m1, m2, m3 = (P.peds_head(h) for h in ("351Ann TestMRN: 900 160DOB: 01/01/2020", "351Ann TestMRN: 9001601234DOB: 01/01/2020",
                                       "351Ann TestMRN: 900160 15/11"))
ok("u16_mrn_spaces_and_length", m1["mrn"] == "900160" and m2["mrn"] is None and m2["flags"] == ["MRN with 10 digits not read"]
   and m3["mrn"] == "900160" and m3["flags"] == [], (m1["mrn"], m2["flags"], m3["mrn"]))

# ======================================================================= U17 review round 5
OFF = {"ID signed off": False, "ID (signed off)": False, "ID D/C": False, "ID aware": False, "ID (off)": False,
       "Endo (ID stopped)": False, "Endo, ID stopped": False, "ID": True, "Endo, ID": True}
gO = {c: P.peds_id_consulted("", [c]) for c in OFF}
ok("u17_id_negations", gO == OFF and P.parse_peds_rows("| 354Ann TestDr Foo BarCs ID signed off DOB: 01/01/2020DOA: 01/12/2026MRN: 900180 "
                                                       "| hx | ok (03/12) | none | none |")[0]["id_consult"] is False, gO)
C4 = P.parse_peds_rows("\n".join([
    "| 354Ann TestDr X ExampleCs ID Dr Y (start vanco 15mg/kg)DOB: 01/01/2020DOA: 01/12/2026MRN: 900170 | hx | ok (03/12) | none | none |",
    "| 355Bob TestDr X Example (on vanco 15mg/kg)Cs: ID: on Meropenem 40 mg/kg DOB: 01/01/2020DOA: 01/12/2026MRN: 900171 | hx | ok (03/12) | none | none |"]))
cell0 = " ".join(r["attending"] + " " + " ".join(r["consults"]) for r in C4)
ok("u17_cell0_doses_stripped", len(C4) == 2 and not find_doses(cell0) and not re.search(r"\d\s?mg", cell0)
   and C4[0]["consults"] == ["ID Dr Y (start vanco)"] and C4[1]["attending"] == "Dr X Example (on vanco)" and C4[1]["id_consult"], cell0)
FR = ["Vanco 15mgkg q6h", "Ampicillin 50 milligram/kg Q6h", "Pen G 50 000 IU/kg Q4h"]
fo = [P.peds_abx(P.peds_lines(x)) for x in FR]
ok("u17_dose_fragments", fo == [["Vanco q6h"], ["Ampicillin Q6h"], ["Pen G Q4h"]]
   and not any(re.search(r"\d", x[0]) and re.search(r"\d{2}", x[0]) for x in fo), fo)
NEG = {"Allergy to penicillin, on Ceftriaxone D2": ["Ceftriaxone D2"], "Took Augmentin at home, now Cefotaxime D1": ["Cefotaxime D1"],
       "Penicillin allergy. Ceftriaxone D2": ["Ceftriaxone D2"], "Ceftriaxone D2 (previously Ampicillin)": ["Ceftriaxone D2 (previously Ampicillin)"],
       "No vancomycin": [], "previously on Mero": [], "Allergy: penicillin, augmentin": []}
gN = {k: P.peds_abx(P.peds_lines(k)) for k in NEG}
ok("u17_negation_per_mention", gN == NEG, gN)
VOC = {"Pip-tazo 100mg/kg Q8h D2": ["Pip-tazo Q8h D2"], "Pip/Tazo Q8h": ["Pip/Tazo Q8h"], "TMP-SMX 5mg/kg BID": ["TMP-SMX BID"],
       "Mycostatin 1ml QID": ["Mycostatin QID"], "Miconazole gel": ["Miconazole gel"]}
gV = {k: P.peds_abx(P.peds_lines(k)) for k in VOC}
ok("u17_vocabulary", gV == VOC, gV)
B5 = {"PICU 3 \u00c9lodie": ("PICU3", "PICU"), "NICU 2 baby": ("NICU2", "NICU"), "352 \u00c9lodie": ("352", "Paediatric ward"),
      "12 beds occupied": ("?", "Pediatrics (no bed)")}
ok("u17_bed_accents_lowercase", {k: P.peds_bed(k)[:2] for k in B5} == B5, {k: P.peds_bed(k)[:2] for k in B5})
ok("u17_mrn_hyphen_and_short", P.peds_head("351Ann TestMRN: 900-111DOB: 01/01/2020")["mrn"] == "900111"
   and P.peds_head("351Ann TestMRN: 9001DOB: 01/01/2020")["flags"] == ["MRN with 4 digits not read"])
ok("u17_uc_id_first_attending_only", P.parse_peds_rows("| 354Ann TestDr Foo Bar (Dr Husny Qux)DOB: 01/01/2020DOA: 01/12/2026MRN: 900181 "
                                                       "| hx | ok (03/12) | none | none |")[0]["uc_id"] is False)

# ======================================================================= U10 CLI
FLOORS = "\n".join([
    "# **4th Floor**",
    "| **Patient** | **History** | **Active points** | **Medication** | **Pendings** | **Synthesis by receiver** |",
    "| :-: | :-: | :-: | :-: | :-: | :-: |",
    "| **Omar Placeholder** Room 419 **UC Dr Example** **Cs ID** **DOA: 25/11/26** MRN: 9900123 | 70 yo KTH: HTN, DM. CC: fever "
    "| 1) Fever: cultures sent 27/11 | Anti-microb: Cefepime q8h (27/11-) | F/U cultures 28/11 | stable overnight |"])
fp, pp = os.path.join(W, "floors.json"), os.path.join(W, "peds.json")
json.dump({"fileContent": FLOORS}, open(fp, "w"))
peds_fixture.write(pp, TODAY)
o4, o5m, o5 = (os.path.join(W, n) for n in ("w4.json", "w5m.json", "w5.json"))
rc4, out4 = run(os.path.join(I, "parse_wards.py"), fp, "MISSING", "MISSING", "MISSING", o4, "--probe")
rc5m, out5m = run(os.path.join(I, "parse_wards.py"), fp, "MISSING", "MISSING", "MISSING", "MISSING", o5m)
sp = os.path.join(W, "stats.json")
rc5, out5 = run(os.path.join(I, "parse_wards.py"), fp, "MISSING", "MISSING", "MISSING", pp, o5, "--probe", "--stats=" + sp)
w4 = json.load(open(o4))
ok("u10_four_doc_call_unchanged", rc4 == 0 and w4 == json.loads(json.dumps(P.parse_rows(P.load_text(fp), "floors")))
   and len(w4) == 1 and "wards: 1 rows (floors=1, icu=missing, cardio=missing, neuro=missing)" in out4, out4)
ok("u10_fifth_missing_same_rows", rc5m == 0 and json.load(open(o5m)) == w4 and "peds=missing" in out5m, out5m)
w5 = json.load(open(o5))
ok("u10_fifth_doc_rows", rc5 == 0 and len(w5) == 5 and w5[0] == w4[0] and [r["doc"] for r in w5[1:]] == ["Pediatrics"] * 4
   and "peds=4" in out5 and "PROBE peds: sections" in out5 and "non-patient rows skipped 1" in out5, out5)
rcb, outb = run(os.path.join(I, "parse_wards.py"), fp, "MISSING", o4)
ok("u10_bad_arg_count", rcb != 0 and "Usage" in outb, outb)
ok("u10_probe_no_patient_text", not any(n in out5 for n in ("Testcase", "Placeholder", "900101", "Ampicillin")), out5)

# ======================================================================= U14 stats and read items
stx = json.load(open(sp))
ok("u14_stats", stx["floors"] == {"status": "read", "rows": 1, "table_lines": 3} and stx["peds"]["rows"] == 4
   and stx["peds"]["table_lines"] == 7 and all(stx[k]["status"] == "missing" for k in ("icu", "cardio", "neuro")), stx)
items = RUNMOD.ward_read_items(stx)
ok("u14_missing_slot_notes", len(items) == 3 and all(i.startswith("[note] Ward handoff not read today: the ") for i in items)
   and any("in/icu.json missing" in i for i in items), items)
bad = RUNMOD.ward_read_items({"floors": {"status": "read", "rows": 0, "table_lines": 2}, "icu": {"status": "read", "rows": 3, "table_lines": 40},
                              "cardio": {"status": "read", "rows": 12, "table_lines": 40}, "neuro": {"status": "read", "rows": 2, "table_lines": 9},
                              "peds": {"status": "missing"}})
ok("u14_failed_read_notes", len(bad) == 3 and "floors doc (in/floors.json) gave 0 patient row(s)" in bad[0]
   and "ICU doc (in/icu.json) gave 3 patient row(s) from 40" in bad[1] and "Pediatrics Handoff doc (in/peds.json missing)" in bad[2], bad)
eo = os.path.join(W, "err.json")
json.dump({"error": "File not found", "code": 404}, open(eo, "w"))
rce, oute = run(os.path.join(I, "parse_wards.py"), "MISSING", "MISSING", "MISSING", "MISSING", eo, os.path.join(W, "we.json"), "--stats=" + sp)
ok("u14_error_object_zero_rows", rce == 0 and json.load(open(sp))["peds"] == {"status": "failed", "rows": 0, "table_lines": 0}
   and any("Pediatrics Handoff doc (in/peds.json) gave 0" in i for i in RUNMOD.ward_read_items(json.load(open(sp)))), oute)


# ======================================================================= M1/M2 match.py on the e2e day-2 fixture
def run_match(d, extra=()):
    return run(os.path.join(I, "match.py"), os.path.join(d, "state.json"), "in/as_today.json", "in/wards.json", "in/ams.json", "out",
               "--date", "07.09.2026", "--roster", "in/roster.txt", "--update-text", "in/id_email.txt", *extra, cwd=d)


def peds_row(name, mrn, cs_id=True, room="NICU7"):
    r = P.parse_peds_rows("| %sBaby %sDr Foo Bar%sDOB: 03/09/2026DOA: 03/09/2026MRN: %s | newborn | stable (06/09) | "
                          "Ampicillin 100mg/kg Q12h D3 | pending culture (06/09) |" % (room[:4] + " " + room[4:], name, "Cs ID " if cs_id else "", mrn))
    return r[0]


if D1 and D2 and os.path.isdir(D2):
    st1 = json.load(open(os.path.join(D1, "out", "state_new.json"), encoding="utf-8"))
    # M1a: a mother not on a ward row (her floors row removed) does not take her neonate's row
    MA = os.path.join(W, "mother")
    shutil.copytree(os.path.join(D2, "in"), os.path.join(MA, "in"))
    json.dump(st1, open(os.path.join(MA, "state.json"), "w", encoding="utf-8"))
    wp = os.path.join(MA, "in", "wards.json")
    wr = [w for w in json.load(open(wp, encoding="utf-8")) if w.get("name") != "Alpha Tester One"]
    nb = peds_row("Alpha Tester One", "900201", cs_id=False)
    json.dump(wr + [nb], open(wp, "w", encoding="utf-8"))
    rc, o = run_match(MA)
    ok("m1_match_runs", rc == 0, o[-1500:])
    cen = json.load(open(os.path.join(MA, "out", "census.json"), encoding="utf-8"))
    al = next((c for c in cen.get("patients", []) if c.get("name") == "Alpha Tester One"), {})
    wrj = json.load(open(os.path.join(MA, "out", "ward_rows.json"), encoding="utf-8"))
    ok("m1_mother_not_linked_to_neonate", al and al.get("orphan") and not wrj.get(al["pid"]), (al.get("orphan"), wrj.get(al.get("pid"))))
    ok("m1_neonate_not_a_member", not any(c.get("name", "").startswith("Baby") for c in cen.get("patients", [])))
    # M1b: a removed mother; a fresh Cs ID neonate row with her names brings no one back and lists no one off-list
    RB = os.path.join(W, "removed_mother")
    shutil.copytree(os.path.join(D2, "in"), os.path.join(RB, "in"))
    st = json.loads(json.dumps(st1))
    cpid = next((k for k, v in st.get("patients", {}).items() if v.get("name") == "Charlie Tester Three"), None)
    st["patients"][cpid].update(active=False, archived="2026-09-05", archived_reason="signed off (test)")
    json.dump(st, open(os.path.join(RB, "state.json"), "w", encoding="utf-8"))
    for f, drop in (("roster.txt", "Charlie Tester Three"), ("id_email.txt", "Charlie")):
        fp0 = os.path.join(RB, "in", f)
        open(fp0, "w", encoding="utf-8").write("".join(l for l in open(fp0, encoding="utf-8") if drop not in l))
    asp = os.path.join(RB, "in", "as_today.json")
    asj = json.load(open(asp, encoding="utf-8"))
    asj["patients"] = [q for q in asj.get("patients", []) if (q.get("name") or "").lower() != "charlie tester three"]
    json.dump(asj, open(asp, "w", encoding="utf-8"))
    wp = os.path.join(RB, "in", "wards.json")
    wr = [w for w in json.load(open(wp, encoding="utf-8")) if w.get("name") != "Charlie Tester Three"]
    nb2 = peds_row("Charlie Tester Three", "900202")
    json.dump(wr + [nb2], open(wp, "w", encoding="utf-8"))
    rc, o = run_match(RB)
    ok("m1b_match_runs", rc == 0, o[-1500:])
    cen = json.load(open(os.path.join(RB, "out", "census.json"), encoding="utf-8"))
    fl = open(os.path.join(RB, "out", "flags.txt"), encoding="utf-8").read()
    pk = open(os.path.join(RB, "out", "packets.txt"), encoding="utf-8").read()
    pc = json.load(open(os.path.join(RB, "out", "peds_cs_id.json"), encoding="utf-8"))
    ok("m1b_removed_mother_stays_removed", cpid not in {c["pid"] for c in cen.get("patients", [])} and "re-entered: %s" % cpid not in fl, fl[-600:])
    ok("m1b_no_offlist_from_pediatrics", "Pediatrics" not in fl and "in the Pediatrics doc" not in pk, fl[-600:])
    ok("m1b_cs_id_question", pc == [{"name": "Baby Charlie Tester Three", "mrn": "900202", "room": "NICU7", "tag": "Cs ID"}], pc)
    # the same row with the MRN of a census patient raises no question; one stale (no date in 4 days) neither
    wr2 = wr + [dict(nb2, mrn="100001"), dict(peds_row("Stale Tester", "900203"), text="old (01/08)", dated_lines=["DOA: 01/08/2026"])]
    json.dump(wr2, open(wp, "w", encoding="utf-8"))
    rc, o = run_match(RB)
    ok("m1b_known_mrn_or_stale_no_question", rc == 0 and json.load(open(os.path.join(RB, "out", "peds_cs_id.json"))) == [], o[-800:])
    # a Cs ID row that links by name to a census patient without an MRN raises no question; two rows with one MRN
    # raise one; a UC ID row says UC ID
    golf = P.parse_peds_rows("| 351Golf Tester SevenDr Foo BarCs ID DOB: 01/01/1986DOA: 03/09/2026MRN: 900401 | hx | stable (06/09) "
                             "| Meropenem 1g Q8h D2 | - |")[0]
    uc = dict(P.parse_peds_rows("| 353Uniform TesterDr Foo BarDOB: 01/01/2016DOA: 03/09/2026MRN: 900403 | hx | stable (06/09) "
                                "| none | - |")[0], uc_id=True, id_consult=False)
    json.dump(wr + [golf, nb2, dict(nb2, room="NICU8"), uc], open(wp, "w", encoding="utf-8"))
    rc, o = run_match(RB)
    pc = json.load(open(os.path.join(RB, "out", "peds_cs_id.json"), encoding="utf-8"))
    ok("m1c_linked_no_mrn_no_question_dedup_uc", rc == 0 and pc == [
        {"name": "Baby Charlie Tester Three", "mrn": "900202", "room": "NICU7", "tag": "Cs ID"},
        {"name": "Uniform Tester", "mrn": "900403", "room": "353", "tag": "UC ID"}], pc)
    # malformed --ward-stats never crash match.py
    bad_ok = True
    for k, body in enumerate(("[1, 2]", '{"floors": "x", "peds": 3}', "not json", '{"floors": {"status": 5, "rows": "x"}}')):
        bp = os.path.join(RB, "bad_stats_%d.json" % k)
        open(bp, "w").write(body)
        rc, o = run_match(RB, ["--ward-stats", bp])
        bad_ok = bad_ok and rc == 0
    ok("m1d_malformed_ward_stats", bad_ok, o[-800:])

    # M2: orphan guard. Adult docs: main's rules, byte for byte (see D1). Pediatrics rows: their own 15% fall check.
    def guard_dir(name, wards0, stats0):
        g = os.path.join(W, name)
        shutil.copytree(os.path.join(D2, "in"), os.path.join(g, "in"))
        json.dump(st1, open(os.path.join(g, "state.json"), "w", encoding="utf-8"))
        json.dump(wards0, open(os.path.join(g, "in", "wards.json"), "w", encoding="utf-8"))
        gs = os.path.join(g, "in", "ward_stats.json")
        json.dump(stats0, open(gs, "w"))
        rc, o = run_match(g, ["--ward-stats", gs])
        shutil.copy(os.path.join(g, "out", "state_matched.json"), os.path.join(g, "state.json"))
        return g, gs, rc, o

    def again(g, gs, wards1, stats1, extra=()):
        json.dump(wards1, open(os.path.join(g, "in", "wards.json"), "w", encoding="utf-8"))
        json.dump(stats1, open(gs, "w"))
        return run_match(g, ["--ward-stats", gs] + list(extra))

    base = json.load(open(os.path.join(D2, "in", "wards.json"), encoding="utf-8"))
    extra = [peds_row("Tester P%d" % k, "90030%d" % k, cs_id=False) for k in range(6)]
    allread = {s: {"status": "read", "rows": 1, "table_lines": 3} for s in match.SLOTS}
    G, gs, rc, o = guard_dir("guard", base + extra, allread)
    stm = json.load(open(os.path.join(G, "state.json"), encoding="utf-8"))["run_stats"]
    ok("m2_stats", rc == 0 and stm["ward_rows"] == len(base) and stm["ward_rows_peds"] == 6 and stm["peds_left_out"] is False, stm)
    rc, o = again(G, gs, base + extra[:2], allread)
    ok("m2_peds_fall_stops", rc == 2 and "parsed Pediatrics Handoff rows fell 6 -> 2" in o and "parsed ward rows fell" not in o, o[-900:])
    rc, o = again(G, gs, base, dict(allread, peds={"status": "missing", "rows": 0, "table_lines": 0}))
    ok("m2_peds_missing_left_out", rc == 0 and "ORPHAN ALERT" not in o, o[-900:])
    rc, o = again(G, gs, base, dict(allread, peds={"status": "failed", "rows": 0, "table_lines": 0}))
    ok("m2_peds_failed_left_out", rc == 0 and "ORPHAN ALERT" not in o, o[-900:])
    G2, gs2, rc, o = guard_dir("guard_lastrun", base, dict(allread, peds={"status": "missing", "rows": 0, "table_lines": 0}))
    rc, o = again(G2, gs2, base + extra, allread)
    shutil.copy(os.path.join(G2, "out", "state_matched.json"), os.path.join(G2, "state.json"))
    rc, o = again(G2, gs2, base + extra[:1], allread)
    ok("m2_peds_after_missing_then_fall", rc == 2 and "parsed Pediatrics Handoff rows fell 6 -> 1" in o, o[-900:])
    # (a) adult ICU 2 -> 1: no new stop (main's total rule only)
    icu = [w for w in base if w.get("doc") == "icu"]
    G3, gs3, rc, o = guard_dir("guard_icu", base, allread)
    less = [w for w in base if w is not icu[0]] if icu else base
    rc, o = again(G3, gs3, less, allread)
    ok("m2a_adult_icu_2_to_1_no_new_stop", len(icu) == 2 and rc == 0 and "ORPHAN ALERT" not in o, o[-900:])
    # (b) a missing adult doc stops as on main (its rows fall)
    rc, o = again(G3, gs3, [w for w in base if w.get("doc") != "floors"], dict(allread, floors={"status": "missing", "rows": 0, "table_lines": 0}))
    ok("m2b_missing_adult_doc_stops", rc == 2 and "parsed ward rows fell" in o, o[-900:])
    # (c) the orphan grep never reads in/peds.json: a mother orphan and her neonate's row there
    G4, gs4, rc, o = guard_dir("guard_grep", [w for w in base if w.get("name") != "Alpha Tester One"], allread)
    peds_fixture.write(os.path.join(G4, "in", "peds.json"), "2026-09-07", ["| NICU 9Baby Alpha Tester OneDr Foo BarDOB: 03/09/2026"
                                                                          "DOA: 03/09/2026MRN: 900501 | newborn | ok (06/09) | none | - |"])
    for f in ("floors", "icu"):
        json.dump({"fileContent": "| x |"}, open(os.path.join(G4, "in", f + ".json"), "w"))
    rc, o = again(G4, gs4, [w for w in base if w.get("name") != "Alpha Tester One"][:2], allread)
    gl = [l for l in o.splitlines() if l.strip().startswith("grep ")]
    # main's rule: the grep reads the four adult docs only; the neonate's row in in/peds.json names the mother's
    # surname, and reading it would mark her PRESENT and stop the run
    ok("m2c_grep_never_reads_peds", rc == 0 and "for f in floors icu cardio neuro; do grep" in o and "peds" not in o
       and gl and all(" 0 in 2 ward docs: absent, confirmed" in l for l in gl), o[-1200:])
else:
    print("SKIP m1/m2: no e2e day dirs given (tests/run_e2e.sh passes them)")

def docs_from_rows(wrows):
    """6-column ward docs (Markdown, as read_file_content gives) that parse back to these rows' names and rooms."""
    out = {}
    for r in wrows:
        c = r.get("cells") or {}
        c0 = "**%s** %s%s **DOA: 01/09/26**" % (r["name"], ("Room %s " % r["room"]) if r.get("room") not in (None, "?") else "",
                                                 "**Cs ID**" if r.get("id_consult") else "")
        cells = [c.get("HDR", ""), c.get("ACTIVE", ""), c.get("MEDS", "") or c.get("ABX", ""), c.get("PENDINGS", ""),
                 (c.get("SYNTHESIS", "") + " " + (r.get("text") or "") + " stable overnight, plan unchanged").strip()]
        line = "| " + " | ".join([c0] + [x.replace("|", "/").replace("\n", " ") for x in cells]) + " |"
        out.setdefault(r["doc"], ["| **Patient** | **History** | **Active points** | **Medication** | **Pendings** | **Synthesis** |",
                                  "| :-: | :-: | :-: | :-: | :-: | :-: |"]).append(line)
    return {k: "\n".join(v) for k, v in out.items()}


# ======================================================================= D1 differential against the code before PR 43 (adult docs)
def main_toolkit():
    """The idp/idp files before PR 43, pinned in tests/pinned_tree.py, in W/main_tree, or None when that commit is
    not in the checkout (a SKIP note is printed)."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import pinned_tree
    d = pinned_tree.extract(_REPO, pinned_tree.BEFORE_PEDS, os.path.join(W, "main_tree"), only_py_top=True)
    if d is None:
        print(pinned_tree.skip_note(pinned_tree.BEFORE_PEDS, "d1"))
    return d


def outputs(d):
    import pinned_tree   # on sys.path once main_toolkit ran
    res = {}
    for root, _, files in os.walk(d):
        for f in files:
            res[os.path.relpath(os.path.join(root, f), d)] = open(os.path.join(root, f), "rb").read()
    return res


MAIN = main_toolkit() if D2 and os.path.isdir(D2) else None
if MAIN:
    st1 = json.load(open(os.path.join(D1, "out", "state_new.json"), encoding="utf-8"))
    base = json.load(open(os.path.join(D2, "in", "wards.json"), encoding="utf-8"))
    icu = [w for w in base if w.get("doc") == "icu"]
    cases = {"day2": (st1, base), "icu_2_to_1": (None, [w for w in base if w is not icu[0]]),
             "floors_missing": (None, [w for w in base if w.get("doc") != "floors"]),
             "mother_orphan": (None, [w for w in base if w.get("name") != "Alpha Tester One"][:2])}
    same, diffs = 0, []
    for name, (stx, wx) in cases.items():
        res = []
        for tk in (MAIN, I):
            d = os.path.join(W, "diff_%s_%s" % (name, "main" if tk == MAIN else "branch"))
            shutil.copytree(os.path.join(D2, "in"), os.path.join(d, "in"))
            if stx is None:  # yesterday = the day-2 base run, so the guard has a previous run to compare with
                json.dump(st1, open(os.path.join(d, "state.json"), "w", encoding="utf-8"))
                json.dump(base, open(os.path.join(d, "in", "wards.json"), "w", encoding="utf-8"))
                subprocess.run([PY, os.path.join(tk, "match.py"), "state.json", "in/as_today.json", "in/wards.json", "in/ams.json", "out",
                                "--date", "07.09.2026", "--roster", "in/roster.txt", "--update-text", "in/id_email.txt"], cwd=d, capture_output=True)
                shutil.copy(os.path.join(d, "out", "state_matched.json"), os.path.join(d, "state.json"))
                shutil.rmtree(os.path.join(d, "out"))
                if name == "mother_orphan":
                    peds_fixture.write(os.path.join(d, "in", "peds.json"), "2026-09-07")
            else:
                json.dump(stx, open(os.path.join(d, "state.json"), "w", encoding="utf-8"))
            json.dump(wx, open(os.path.join(d, "in", "wards.json"), "w", encoding="utf-8"))
            r = subprocess.run([PY, os.path.join(tk, "match.py"), "state.json", "in/as_today.json", "in/wards.json", "in/ams.json", "out",
                                "--date", "07.09.2026", "--roster", "in/roster.txt", "--update-text", "in/id_email.txt"],
                               cwd=d, capture_output=True, text=True)
            res.append((r.returncode, r.stdout, __import__("pinned_tree").without_app_removal_keys(__import__("pinned_tree").without_listed_since(
                outputs(os.path.join(d, "out"))))))   # listed_since (10.12.2026) and the absence keys out
        if res[0] == res[1]:
            same += 1
        else:
            diffs.append((name, res[0][0], res[1][0], sorted(k for k in set(res[0][2]) | set(res[1][2]) if res[0][2].get(k) != res[1][2].get(k)),
                          res[0][1] == res[1][1]))
    ok("d1_match_byte_for_byte_vs_main", same == len(cases), diffs)
    # parse_wards: main's four-doc call against the branch's four- and five-doc calls, on adult docs
    pw = os.path.join(W, "diff_parse")
    os.makedirs(pw, exist_ok=True)
    docs = docs_from_rows(base)
    paths = []
    for slot in ("floors", "icu", "cardio", "neuro"):
        if slot in docs:
            json.dump({"fileContent": docs[slot]}, open(os.path.join(pw, slot + ".json"), "w", encoding="utf-8"))
            paths.append(os.path.join(pw, slot + ".json"))
        else:
            paths.append("MISSING")
    rm_ = subprocess.run([PY, os.path.join(MAIN, "parse_wards.py")] + paths + [os.path.join(pw, "wm.json"), "--probe"], capture_output=True, text=True)
    rb4 = subprocess.run([PY, os.path.join(I, "parse_wards.py")] + paths + [os.path.join(pw, "w4.json"), "--probe"], capture_output=True, text=True)
    rb5 = subprocess.run([PY, os.path.join(I, "parse_wards.py")] + paths + ["MISSING", os.path.join(pw, "w5.json"), "--probe"], capture_output=True, text=True)
    wm = open(os.path.join(pw, "wm.json"), "rb").read()
    ok("d1_parse_wards_vs_main", rm_.returncode == rb4.returncode == rb5.returncode == 0 and rm_.stdout == rb4.stdout
       and wm == open(os.path.join(pw, "w4.json"), "rb").read() == open(os.path.join(pw, "w5.json"), "rb").read()
       and rb5.stdout == re.sub(r"(neuro=[^,)]+)\)", r"\1, peds=missing)", rm_.stdout),
       (rm_.stdout[-300:], rb5.stdout[-300:]))
    # row_newest: every adult row and the review strings read as on main
    spec = __import__("importlib.util").util.spec_from_file_location("match_main", os.path.join(MAIN, "match.py"))
    MM = __import__("importlib.util").util.module_from_spec(spec)
    sys.path.insert(0, MAIN)
    spec.loader.exec_module(MM)
    sys.path.remove(MAIN)
    rows_all = [dict(r) for r in base] + [{"doc": "floors", "text": t, "dated_lines": []} for t in ADULT_STR]
    for f in ("w4.json",):
        rows_all += json.load(open(os.path.join(pw, f), encoding="utf-8"))
    nd = sum(1 for r in rows_all for d in ("2026-12-05", "2026-09-07") if match.row_newest(r, d) != MM.row_newest(r, d))
    ok("d1_row_newest_vs_main", nd == 0, nd)
    print("DIFF vs before PR 43 (pinned): %d match cases byte-identical, %d adult rows read for dates, %d differences" % (same, len(rows_all), nd))
else:
    print("SKIP d1: no main ref or no e2e day dirs")


# ======================================================================= E1/E2/E3 prep
if STAGE and os.path.isdir(STAGE):
    S = os.path.join(W, "stage")
    shutil.copytree(STAGE, S)
    w0 = json.load(open(os.path.join(S, "in", "wards.json"), encoding="utf-8"))
    shutil.copy(os.path.join(S, "in", "wards.json"), os.path.join(W, "wards_saved.json"))
    known = ("| 356Alpha T OneDr Foo Bar (on vanco 15mg/kg)Cs ID: on Meropenem 40 mg/kg DOB: 01/01/1956DOA: 03/09/2026MRN: 100001 "
             "| adult row for the test | stable (06/09) "
             "| Meropenem 1g Q8h D3 | culture (06/09) |")
    peds_fixture.write(os.path.join(S, "in", "peds.json"), "2026-09-07", [known])
    rc, o = run(os.path.join(I, "run.py"), "prep", "--date", "2026-09-07", "--work", S, "--allow-orphans")
    ok("e1_prep_ok", rc == 0 and "STAGE OK: prep 2026-09-07" in o, o)
    pl = next((l for l in o.splitlines() if l.strip().startswith("parse_wards:")), "")
    ok("e1_parse_wards_line", "peds=5" in pl and "floors=missing" in pl, o)
    wj = json.load(open(os.path.join(S, "in", "wards.json"), encoding="utf-8"))
    ok("e1_rows_in_wards_json", [r["doc"] for r in wj] == ["Pediatrics"] * 5 and {r["mrn"] for r in wj} == set(R) | {"100001"}, [r.get("doc") for r in wj])
    pk = open(os.path.join(S, "out", "packets.txt"), encoding="utf-8").read()
    fl = open(os.path.join(S, "out", "flags.txt"), encoding="utf-8").read()
    ri = open(os.path.join(S, "out", "run_items_prep.txt"), encoding="utf-8").read().splitlines()
    ab = pk[pk.find("| Alpha Tester One |"):]
    ab = ab[:ab.find("\n===")] if "\n===" in ab else ab
    ok("e1_mrn_link_enriches_packet", "--- ward doc Pediatrics | room 356" in ab and "[ABX] Meropenem Q8h D3" in ab, ab[:900])
    ok("e1_no_offlist_or_flag", "=== OFFLIST" not in pk or "Pediatrics" not in pk[pk.find("=== OFFLIST"):], pk[-800:])
    ok("e1_no_pediatrics_flag", "Pediatrics handoff" not in fl, fl[-800:])
    mem = [l for l in ri if l.startswith("[membership]")]
    ok("e1_membership_item", mem == ["[membership] Pediatrics Handoff row for Baby Testmother Placeholder tagged Cs ID, not on the "
                                     "service: followed by us?"], ri)
    notes = [l for l in ri if l.startswith("[note] Ward handoff not read today")]
    ok("e1_missing_slot_notes", len(notes) == 4 and not any("peds" in n for n in notes), ri)
    ok("e1_no_dose_in_packets", not find_doses(ab) and not re.search(r"\d\s?(?:mg|g)\b", ab) and "(on vanco)" in ab and "ID: on Meropenem" in ab,
       (find_doses(ab), ab[:600]))
    # E2: no in/peds.json and no other ward doc: in/wards.json used as it is (the path before this change)
    os.remove(os.path.join(S, "in", "peds.json"))
    shutil.copy(os.path.join(W, "wards_saved.json"), os.path.join(S, "in", "wards.json"))
    rc, o = run(os.path.join(I, "run.py"), "prep", "--date", "2026-09-07", "--work", S)
    ok("e2_prep_without_peds", rc == 0 and "STAGE OK: prep 2026-09-07" in o and "no ward doc in in/: in/wards.json used as it is" in o, o)
    ok("e2_wards_untouched", json.load(open(os.path.join(S, "in", "wards.json"), encoding="utf-8")) == w0)
    ok("e2_no_run_items", not open(os.path.join(S, "out", "run_items_prep.txt"), encoding="utf-8").read().strip())
    # E3: in/peds.json is an error object and the adult rows come from their docs: a failed read note, and prep goes on
    # WITHOUT --allow-orphans (the failed doc is left out of the guard)
    for slot, text in docs_from_rows(w0).items():
        json.dump({"fileContent": text}, open(os.path.join(S, "in", slot + ".json"), "w", encoding="utf-8"))
    json.dump({"error": "File not found", "code": 404}, open(os.path.join(S, "in", "peds.json"), "w"))
    rc, o = run(os.path.join(I, "run.py"), "prep", "--date", "2026-09-07", "--work", S)
    ri = open(os.path.join(S, "out", "run_items_prep.txt"), encoding="utf-8").read()
    ok("e3_failed_read_no_stop", rc == 0 and "STAGE OK: prep 2026-09-07" in o
       and "[note] Ward handoff read looks failed: the Pediatrics Handoff doc (in/peds.json) gave 0" in ri, ri + o[-1500:])
    wj3 = json.load(open(os.path.join(S, "in", "wards.json"), encoding="utf-8"))
    ok("e3_adult_rows_rebuilt", sorted(r["name"] for r in wj3) == sorted(r["name"] for r in w0), sorted(r["name"] for r in wj3))
    for slot in ("floors", "icu", "cardio", "neuro"):
        if os.path.exists(os.path.join(S, "in", slot + ".json")):
            os.remove(os.path.join(S, "in", slot + ".json"))
    shutil.copy(os.path.join(W, "wards_saved.json"), os.path.join(S, "in", "wards.json"))
    os.remove(os.path.join(S, "in", "peds.json"))
else:
    print("SKIP e1/e2/e3: no stage dir given (tests/run_e2e.sh passes it)")

print("PEDS TESTS OK")
