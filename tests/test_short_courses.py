#!/usr/bin/env python3
"""Antimicrobials under 24 hours in new patients (Chris 10.12.2026). Synthetic names only.

Usage: test_short_courses.py <toolkit idp/idp dir> <workdir> <stage dir of test_stages.py> <e2e day-1 dir> <e2e day-2 dir>
Prints "CHECK <name> OK" per check; exit 1 on the first failure; "SHORT COURSES TESTS OK" at the end.

  T1-T12  datamodel.short_course and hide_short_courses, a whitelist: hidden only when the line is one exact 'x1 dd/mm'
          dose before today and on or before the first day of the listing, its note names a one-shot reason (ER,
          intra-op, RRT, prophylaxis ...), with no sign of continuation, a known drug with no AS order (standing or
          once), not long acting; everything else stays (no note, a dose today, a load before the regimen, several
          days, consecutive days, a one-off after the listing began); keyed on listed_since, never census "new"
  T13-T15 parse_as: a course counted in doses over 1 is standing (freq from the description); ONCE with one dose is
          once; ONCE DAILY / ONCE WEEKLY read as OD / weekly; TWICE DAILY and THREE TIMES DAILY as BID and TID
  T16     the Recap: an issue whose only line is hidden prints with no drug part and no trailing '; '
  T17     validate_synth: a new entry that mentions the hidden drug (updates, one_liner, id_plan, WA) gets one advisory WARN and no error; an 'x1 (ER)'
          line of a drug on a standing AS order gets the check WARN
  T18     run.py build on the stage with a new patient's 'Flagyl x1' line: hidden in the Recap (text, html), render.json,
          logged in out/wa_dropped.txt; synth.py, the state (abx line, abx_history) and the AMS rows keep it
  R2/R3   false drops found in review: a named regimen with one segment, a '~' date, continuation notes (a frequency,
          a date, a duration, cont'd, on going, until, planned, LD, load, iHD, random, TDM, AUC, outside or other hospital,
          transfer, Dialyse, fortgesetzt, weiter, restart, followed by, after ...), brand or unknown names (Tazocin,
          Rocephin, Cefiderocol), long-acting drugs by either name, AS names both ways, a once order on today's AS list,
          an AS list not of today, an unread AS row, no listed_since
  R4      BD / TDS / QDS / b.i.d. / hourly / x5d / course / maintenance / pharmacy / due / again / re-given / kept on,
          full-width text (NFKC), long-term prophylaxis (PJP, CMV, HSV, antifungal, suppression; prophylaxis alone is no
          reason), another hospital's ER dose hidden unless the note says it went on, not_applied as a list
  R5      the whole note must be a one-shot form ('ER', 'intra-op', 'at the RRT', 'other hospital ER' ..., an operative
          reason may name the procedure in one word); any other note stays; whole generics before prefixes; route
          words in not_applied keys; census as_rows: an empty AS list hides nothing
  C4      match.py: listed_since on every census patient (first_seen; a re-entry starts a listing that day and keeps it)
  D1      against the code before the change (commit pinned in tests/pinned_tree.py): run.py prep and build on the
          stage, where no line is under 24 hours, give the same files (the Recap and the WhatsApp Handout byte
          identical) once listed_since is taken out of the JSON files (pinned_tree.without_listed_since)
"""
import json, os, re, shutil, subprocess, sys, types

I, W, STAGE, D1, D2 = [os.path.abspath(x) for x in sys.argv[1:6]]
_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if os.path.abspath(W) in (_REPO, os.path.dirname(_REPO), "/") or os.path.abspath(W).startswith(_REPO + os.sep):
    sys.exit("refusing workdir %r: give an absolute path outside the repository (it is deleted first)" % W)
shutil.rmtree(W, ignore_errors=True)
os.makedirs(W)
PY = sys.executable
sys.path.insert(0, I)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import datamodel  # noqa: E402
import parse_as  # noqa: E402
import common  # noqa: E402
import render  # noqa: E402
import render_wa  # noqa: E402
import validate_synth  # noqa: E402
import pinned_tree  # noqa: E402


def ok(name, cond, detail=""):
    if not cond:
        print("CHECK %s FAILED%s" % (name, (": " + str(detail)[-2500:]) if detail else ""))
        sys.exit(1)
    print("CHECK %s OK" % name)


def J(p):
    return json.load(open(p, encoding="utf-8"))


SC = datamodel.short_course
T = "2026-12-10"

# ======================================================================= T1-T12 the predicate (a whitelist, round 3)
ok("t1_er_shot_hidden", SC("Flagyl x1 x1 08/12 (ER)", T, [], T) and SC("Flagyl x1 x1 08/12 (emergency)", T, [], T))
ok("t1_intra_op_and_rrt_hidden", SC("Ceftriax IV x1 x1 08/12 (intra-op)", T, [], T) and SC("Ecalta IV x1 x1 08/12 (at the RRT)", T, [], T)
   and all(SC("Cefazolin IV x1 x1 08/12 (%s)" % n, T, [], T) for n in ("intraop", "peri-op", "periop", "pre-op", "OR", "theatre",
                                                                      "procedure", "surgical prophylaxis")))
ok("t1_no_note_or_other_note_shown", not SC("Flagyl x1 x1 08/12", T, [], T) and not SC("Flagyl x1 x1 08/12 (single shot)", T, [], T)
   and not SC("Cefazolin IV x1 x1 08/12 (or so)", T, [], T) and not SC("Flagyl x1 x1 08/12 (pulse)", T, [], T)
   and not SC("Flagyl x1 x1 08/12 (dose when febrile)", T, [], T))
ok("t2_dose_today_shown", not SC("Flagyl x1 x1 08/12 (ER)", "2026-12-08", [], "2026-12-08"))
ok("t3_load_then_course_shown", not SC("Mero IV q12h x1 09/12, 10/12-", T, [], T))
ok("t4_by_trough_shown", not SC("Vanco IV x1 x1 09/12 (ER, by trough)", T, [], T))
ok("t5_as_order_shown", not SC("Mero IV x1 x1 09/12 (ER)", T, ["Mero"], T) and SC("Mero IV x1 x1 09/12 (ER)", T, [], T))
ok("t5_vanco_once_ordered_every_day_shown", not SC("Vanco IV x1 x1 09/12 (ER)", T, ["Vanco"], T))   # once-only order: as_orders, as_standing empty
ok("t6_prior_course_shown", not SC("Tavanic x1 x1 09/12 (ER, 6 d outpatient before adm)", T, [], T))
ok("t7_several_days_shown", not SC("Amik x1 x1 24/11, x1 26/11", T, [], T))
ok("t8_consecutive_days_shown", not SC("Vanco PO q6h 23/11-24/11", T, [], T) and not SC("Vanco PO q6h 09/12-09/12", T, [], T))
ok("t9_long_acting_shown", [l for l in ("Dalba x1 x1 05/12 (ER)", "Dalbavancin IV x1 x1 05/12 (ER)", "Orita x1 x1 05/12 (ER)",
    "Fosfo PO x1 x1 05/12 (ER)", "Azithro PO x1 x1 05/12 (ER)", "PenG IM x1 x1 05/12 (ER)", "PenG IV x1 x1 05/12 (ER, benzathine)",
    "Rezafungin IV x1 x1 05/12 (ER)", "Xydalba IV x1 x1 05/12 (ER)", "Orbactiv IV x1 x1 05/12 (ER)", "Kimyrsa IV x1 x1 05/12 (ER)",
    "Extencilline IM x1 x1 05/12 (ER)", "Monurol PO x1 x1 05/12 (ER)") if SC(l, T, [], T)] == [] and SC("PenG IV x1 x1 05/12 (ER)", T, [], T))
ok("t10_after_entry_shown", not SC("Piptazo IV x1 x1 04/12 (ER)", T, [], "2026-12-01"))
ok("t11_before_entry_hidden_later", SC("Ceftriax IV x1 x1 02/12 (intra-op)", T, [], "2026-12-06"))
ok("t1_unreadable_or_ahead_shown", not SC("Mero IV x1 x1 29/02 (ER)", "2027-03-10", [], "2027-03-10")
   and not SC("Mero IV x1 x1 12/12 (ER)", T, [], T) and not SC("not an abx line (ER)", T, [], T) and not SC("Flagyl x1 x1 08/12 (ER)", T, [], None))
# ---- false drops found in review (rounds 2 and 3): each of these stays
ok("r2a_named_regimen_one_segment_shown", not any(SC(l, T, [], T) for l in (
    "Mero IV q8h x1 09/12 (ER)", "Bactrim PO TIW x1 08/12 (ER)", "Fluco PO BIW x1 08/12 (ER)", "Vanco IV q36h x1 08/12 (ER)",
    "Cipro PO OD x1 08/12 (ER)")) and SC("Vanco IV ? x1 08/12 (ER)", T, [], T))
ok("r2b_approximate_date_shown", not SC("Flagyl x1 x1 ~08/12 (ER)", T, [], T))
NOTES = ["x1, q8h from 09/12", "followed by q12h", "load, q12h after", "LD 25mg/kg", "until 12/12", "for 7 days", "planned 14d",
         "cont'd", "cont. by ward", "contd", "on going", "ongoing", "iHD", "HD", "random", "TDM", "AUC", "since 01/12 at outside hospital",
         "transfer", "Dialyse", "fortgesetzt", "weiter", "restart", "still on", "trough", "level 14", "after HD",
         "CRRT", "CVVH", "SLED", "PD", "once then q48h", "then TID", "redose", "to repeat", "next dose due", "prior to adm", "PTA",
         "at home", "continue", "6 d outpatient before adm", "BID", "x1 then OD", "loading"]
ok("r3_continuation_notes_shown", [n for n in NOTES if SC("Mero IV x1 x1 08/12 (ER, %s)" % n, T, [], T)] == [])
ok("r3_known_drug_only", [l for l in ("Tazocin IV x1 x1 08/12 (ER)", "Rocephin IV x1 x1 08/12 (ER)", "Cefid IV x1 x1 08/12 (ER)",
    "Cefiderocol IV x1 x1 08/12 (ER)", "Ceft IV x1 x1 08/12 (ER)") if SC(l, T, [], T)] == []
   and SC("Meropenem IV x1 x1 08/12 (ER)", T, [], T) and datamodel.known_short("Cefid") is None)
ok("r3_cefiderocol_with_standing_order_shown", not SC("Cefiderocol IV x1 x1 08/12 (ER)", T, ["Cefid"], T))
ok("r2e_as_names_both_ways_shown", not SC("Meropenem IV x1 x1 08/12 (ER)", T, ["Mero"], T) and not SC("Mero IV x1 x1 08/12 (ER)", T, ["Meropenem"], T)
   and not SC("Levofloxacin PO x1 x1 08/12 (ER)", T, ["Tavanic"], T) and SC("Meropenem IV x1 x1 08/12 (ER)", T, ["Tavanic"], T)
   and datamodel.drug_canon("MEROPENEM") == datamodel.drug_canon("Mero") == "Mero")
EF = {"issues": [{"dx": "Colitis (08/12) | - | resolved", "abx": ["Flagyl x1 x1 08/12 (ER)"]}], "abx_other": []}
ok("r2f_as_list_not_today_nothing_hidden", datamodel.hide_short_courses(EF, {"listed_since": T}, T, "2026-12-09")[1] == []
   and datamodel.hide_short_courses(EF, {"listed_since": T}, T, "2026-12-10")[1] != [])
ok("r2f_as_row_unread_nothing_hidden", datamodel.hide_short_courses(EF, {"listed_since": T, "as_unread": True}, T, T)[1] == [])
ok("r2f_not_applied_generic_name_kept", datamodel.hide_short_courses(dict(EF, not_applied={"Metronidazole": "x"}), {"listed_since": T}, T, T)[1] == [])
ok("r3_once_order_on_the_as_list_kept", datamodel.hide_short_courses(EF, {"listed_since": T, "as_standing": [],
   "as_orders": [{"drug": "Flagyl", "once": True, "valid_from": "2026-12-10"}]}, T, T)[1] == [])
ok("r3_no_first_seen_nothing_hidden", datamodel.hide_short_courses(EF, {"listed_since": None}, T, T)[1] == [])
ok("r2g_listing_day_dose", not SC("Vanco IV x1 x1 09/12", T, [], "2026-12-09") and SC("Mero IV x1 x1 09/12 (ER)", T, [], "2026-12-09")
   and not SC("Vanco IV x1 x1 09/12 (ER)", "2026-12-09", [], "2026-12-09"))

# ---- round 4: more continuation words, full-width text, long-term prophylaxis, another hospital's ER
R4 = ["BD", "TDS", "QDS", "b.i.d.", "t.i.d.", "8 hourly", "x5d", "x 7 d", "course", "maintenance", "per pharmacy", "dose due 11/12",
      "due tonight", "again tonight", "re-given", "regiven", "kept on", "\uff51\uff18\uff48", "PJP", "CMV", "HSV", "antifungal",
      "suppression", "long-term", "long term"]
ok("r4_continuation_words_shown", [n for n in R4 if SC("Mero IV x1 x1 08/12 (ER, %s)" % n, T, [], T)] == [])
ok("r4_long_term_prophylaxis_shown", [l for l in ("Bactrim PO x1 x1 08/12 (PJP prophylaxis)", "Valganci PO x1 x1 08/12 (CMV prophylaxis)",
    "Fluco PO x1 x1 08/12 (prophylaxis)", "Acyclo PO x1 x1 08/12 (proph)", "Fluco PO x1 x1 08/12 (ER, antifungal prophylaxis)")
    if SC(l, T, [], T)] == [] and SC("Cefazolin IV x1 x1 08/12 (surgical prophylaxis)", T, [], T))
ok("r4_other_hospital_er_hidden", SC("Flagyl x1 x1 08/12 (other hospital ER)", T, [], T) and SC("Flagyl x1 x1 08/12 (SJH ER)", T, [], T)
   and SC("Ceftriax IV x1 x1 08/12 (outside hospital ER)", T, [], T) and not SC("Ceftriax IV x1 x1 08/12 (ER at outside hospital)", T, [], T))
ok("r4_other_hospital_going_on_shown", [n for n in ("other hospital ER, on it since", "ER at outside hospital since 01/12",
    "SJH ER, still on", "other hospital ER, q8h there", "other hospital ER for 3 days", "other hospital ER, on") if SC("Flagyl x1 x1 08/12 (%s)" % n, T, [], T)] == [])
ER_REAL = {"issues": [{"dx": "Colitis (08/12) | - | resolved", "abx": ["Flagyl x1 x1 08/12 (other hospital ER)"]}], "abx_other": []}
ok("r4_real_wording_hidden_for_a_new_patient", datamodel.hide_short_courses(ER_REAL, {"name": "Nora Sample", "listed_since": T}, T, T)[1]
   == ["Flagyl x1 x1 08/12 (other hospital ER)"])
ok("r4_not_applied_as_a_list", datamodel.hide_short_courses(dict(ER_REAL, not_applied=[{"drug": "Metronidazole", "why": "x"}]), {"listed_since": T}, T, T)[1] == []
   and datamodel.hide_short_courses(dict(ER_REAL, not_applied=["Flagyl"]), {"listed_since": T}, T, T)[1] == [])

# ---- round 5: the whole note is the whitelist; generic names; route words in not_applied; an empty AS list
R5 = ["ER, 2nd dose", "ER, 2 doses", "ER, \u00d72", "ER, x2", "ER, tomorrow too", "ER, five days", "ER, one week", "ER, D1 of 7", "ER, day 1",
      "ER, pending cultures", "ER, ward too", "ER, switched to PO", "ER, stepped down to PO", "ER + PO", "ER / PO", "ER; PO at discharge",
      "pulse", "dose when febrile", "ER, q.8.h", "ER, 3x/d", "ER, 2/d", "ER, nocte", "ER, mane", "ER, qAM",
      "ER, \u062b\u0645 \u0645\u0633\u062a\u0645\u0631", "ER, w ba3den PO", "ER y luego sigue", "ER, sepsis", "ER, empiric", "intra-op, ongoing",
      "intra-op, then q8h", "ER, coiling", "single dose", "once", "x1"]
ok("r5_any_other_note_shown", [n for n in R5 if SC("Mero IV x1 x1 08/12 (%s)" % n, T, [], T)] == [])
ok("r5_whitelist_forms_hidden", [n for n in ("ER", "er.", "Emergency", "in the ER", "ER dose", "x1 ER", "intra-op", "intraop", "peri-op",
    "pre-op", "OR", "theatre", "at the RRT", "RRT", "procedure", "surgical prophylaxis", "other hospital ER", "outside hospital ER",
    "SJH ER", "intra-op, coiling", "intra-op, laparotomy", "\uff25\uff32") if not SC("Mero IV x1 x1 08/12 (%s)" % n, T, [], T)] == [])
ok("r5_real_examples_hidden", SC("Flagyl x1 x1 08/12 (other hospital ER)", "2026-12-09", [], "2026-12-09")
   and SC("Mero IV x1 x1 05/12 (ER)", "2026-12-06", ["Zavi"], "2026-12-06") and SC("Ecalta IV x1 x1 28/11 (at the RRT)", "2026-12-06", [], "2026-12-06")
   and SC("Ceftriax IV x1 x1 02/12 (intra-op, coiling)", "2026-12-05", [], "2026-12-05")
   and not SC("Tavanic x1 x1 09/12 (single dose 09/12; 6 d outpatient before adm)", T, [], T))
ok("r5_whole_generic_before_prefix", datamodel.drug_canon("Ceftazidime") == "Ceftaz" and datamodel.drug_canon("Amoxicillin") == "Amox"
   and not SC("Ceftazidime IV x1 x1 09/12 (ER)", T, ["Ceftaz"], T) and not SC("Amoxicillin PO x1 x1 09/12 (ER)", T, ["Amox"], T)
   and not SC("Ampicillin IV x1 x1 09/12 (ER)", T, ["Ampi"], T) and datamodel.drug_canon("Ampic") == "Ampi")
EM = {"issues": [{"dx": "Sepsis (08/12) | - | resolved", "abx": ["Mero IV x1 x1 08/12 (ER)"]}], "abx_other": ["Ceftaz IV x1 x1 08/12 (ER)"]}
ok("r5_not_applied_route_words_and_generic", datamodel.hide_short_courses(dict(EM, not_applied={"Mero IV": "x", "ceftazidime": "y"}),
   {"listed_since": T}, T, T)[1] == [] and len(datamodel.hide_short_courses(EM, {"listed_since": T}, T, T)[1]) == 2)
ok("r5_empty_as_list_hides_nothing", datamodel.as_list_date({"list_date": T, "as_rows": 0}) is None
   and datamodel.as_list_date({"list_date": T}) is None and datamodel.as_list_date({"list_date": T, "as_rows": 3}) == T
   and datamodel.hide_short_courses(EM, {"listed_since": T}, T, datamodel.as_list_date({"list_date": T, "as_rows": 0}))[1] == [])

ok("m1_segment_frequencies_never_hidden", [l for l in ("Augmentin PO TID 01/09-04/09, BID 04/09- (ER)", "Mero IV x1 08/12, q8h 09/12- (ER)",
    "Mero IV q8h x1 08/12 (ER)") if SC(l, T, [], T)] == [])

# hide_short_courses on an entry: census record keys, not census "new"
E = {"issues": [{"dx": "Cholangitis (08/12) | ERCP 09/12 | improving", "abx": ["Mero IV q12h x1 09/12, 10/12-"]},
                {"dx": "Colitis (08/12) | - | resolved", "abx": ["Flagyl x1 x1 08/12 (ER)"]}],
     "abx_other": ["Ceftriax IV x1 x1 07/12 (intra-op)"], "not_applied": {}}
snap = json.dumps(E, sort_keys=True)
e2, hid = datamodel.hide_short_courses(E, {"listed_since": T, "new": False, "as_standing": ["Mero"]}, T, T)
ok("t12_keyed_on_listed_since_not_census_new", hid == ["Flagyl x1 x1 08/12 (ER)", "Ceftriax IV x1 x1 07/12 (intra-op)"]
   and e2["issues"][1]["abx"] == [] and e2["abx_other"] == [] and e2["issues"][0]["abx"] == E["issues"][0]["abx"], (hid, e2))
ok("t12_entry_not_changed", json.dumps(E, sort_keys=True) == snap)
e3, h3 = datamodel.hide_short_courses(E, {"new": True, "as_standing": []}, T, T)
ok("t12_no_listed_since_nothing_hidden", e3 is E and h3 == [])
ok("t12_no_as_list_nothing_hidden", datamodel.hide_short_courses(E, {"listed_since": T}, T, None) == (E, []))
E2 = dict(E, not_applied={"Flagyl": "ID asked to stop it"})
ok("t12_id_rec_drug_kept", datamodel.hide_short_courses(E2, {"listed_since": T}, T, T)[1] == ["Ceftriax IV x1 x1 07/12 (intra-op)"])
EK = {"issues": [{"dx": "Cholangitis (08/12) | x | y", "abx": ["Mero IV q12h 09/12-"]}], "abx_other": []}
ok("t12_nothing_hidden_same_object", datamodel.hide_short_courses(EK, {"listed_since": T}, T, T)[0] is EK)

# ======================================================================= T13-T15 the AS reader
def rows(desc, dur, unit):
    return [{"mrn": "900001", "name": "ANN TEST", "bed": "B708B", "desc": desc, "duration": dur, "duration_unit": unit,
             "valid_from": "20/11/2026", "valid_to": "21/11/2026"}]


p = parse_as.build_patients(rows("INVANZ 1G INJ, I-MUSCULAR, 1 G (ERTAPENEM), Q24H", "20", "DOS"))[0]
ok("t13_counted_doses_standing", not p["orders"][0]["once"] and p["orders"][0]["freq"] == "OD" and not p["once_only"]
   and p["standing_drugs"] == ["Erta"], p["orders"])
p = parse_as.build_patients(rows("MERONEM 1G INJ, I-VENOUS, 1 G (MEROPENEM), ONCE", "1", "DOS"))[0]
ok("t14_once_one_dose", p["orders"][0]["once"] and p["orders"][0]["freq"] == "x1" and p["once_only"] and p["standing_drugs"] == [])
ok("t14_one_dose_as_float_and_blank", parse_as.order_is_once("X (MEROPENEM), Q24H", "1.0", "DOS")
   and parse_as.order_is_once("X (MEROPENEM), Q24H", "", "DOS") and not parse_as.order_is_once("X (MEROPENEM), Q24H", "48", "H")
   and parse_as.order_is_once("X (MEROPENEM), ONCE", "48", "H"))
p = parse_as.build_patients(rows("TAVANIC 500MG TAB, ORAL, 500 MG (LEVOFLOXACIN), ONCE DAILY", "48", "H"))[0]
ok("t15_once_daily_standing_od", not p["orders"][0]["once"] and p["orders"][0]["freq"] == "OD", p["orders"])
ok("t15_freq_readings", [common.freq_short("X, " + t) for t in ("ONCE DAILY", "ONCE A DAY", "ONCE WEEKLY", "ONCE A WEEK",
                                                                "TWICE DAILY", "THREE TIMES DAILY", "ONCE", "DAILY", "Q12H")]
   == ["OD", "OD", "weekly", "weekly", "BID", "TID", "x1", "OD", "q12h"])

# ======================================================================= T16 the Recap block
C = {"pid": "P0901", "room": "708B", "name": "Ann Test", "group": "7th floor", "tags": [], "fellow": "CH", "new": False,
     "listed_since": T, "as_standing": ["Mero"]}
EB = {"one_liner": "60F; adm 08/12 via ER; IM: none active.", "updates": ["new to service today"], "issues": E["issues"],
      "abx_other": [], "micro": [], "vitals": ["afebrile | no pressors | RA"], "pendings": [], "id_plan": []}
eb, hid = datamodel.hide_short_courses(EB, C, T, T)
L = render_wa.block(C, eb, T, [], [])
ok("t16_issue_without_drug", "2. Colitis (08/12). resolved" in L and not any("Flagyl" in x for x in L)
   and "1. Cholangitis (08/12); Mero x1 09/12, 10/12-. improving" in L and not any(x.rstrip().endswith(";") or "; ." in x for x in L), L)
R = render.render_patient(C, eb, T, False)
ok("t16_render_json_lines", not any("Flagyl" in x for x in R) and "2. Colitis (08/12) | - | resolved" in R, R)

# ======================================================================= T17 validate_synth, advisory only
def check(e_extra, cen_extra, wa=None, today="2026-12-10"):
    pid = "P0901"
    e = {"name": "Ann Test", "one_liner": "60F, HTN; adm 08/12 via other hospital ER; IM: none active.",
         "updates": ["new to service today"], "issues": [{"dx": "Colitis (08/12) | - | resolved", "abx": []}],
         "abx_other": [], "micro": [], "vitals": ["afebrile | no pressors | RA"], "pendings": [], "log_im": "", "log_id": "",
         "id_plan": []}
    e.update(e_extra)
    c = {"pid": pid, "name": "Ann Test", "room": "708B", "group": "7th floor", "listed_since": today, "as_standing": []}
    c.update(cen_extra)
    mod = types.SimpleNamespace(SYNTH={pid: e}, WA={pid: wa or ["60F", "1. Colitis", "Plan: watch"]})
    return validate_synth.validate(mod, {"date": today, "list_date": today, "as_rows": 1, "patients": [c]}, today)


FL = {"issues": [{"dx": "Colitis (08/12) | - | resolved", "abx": ["Flagyl x1 x1 08/12 (ER)"]}]}
err, wr = check(dict(FL, updates=["08/12: Flagyl x1 at the other ER"]), {})
hits = [x for x in wr if "under 24 hours" in x]
ok("t17_one_warn_no_error", hits == ["[note] new patient mentions an antimicrobial under 24 hours: P0901 Flagyl (§6.2)"]
   and not [x for x in err if "Flagyl" in x or "24 hours" in x], (err, wr))
err, wr = check(FL, {}, wa=["60F", "1. Colitis, metronidazole at the other ER", "Plan: watch"])
ok("t17_generic_name_in_wa", len([x for x in wr if "under 24 hours" in x]) == 1, wr)
err, wr = check(dict(FL, id_plan=["08/12: no more Flagyl"]), {})
ok("t17_id_plan_mention", len([x for x in wr if "under 24 hours" in x]) == 1, wr)
err, wr = check(FL, {})
ok("t17_no_mention_no_warn", not [x for x in wr if "under 24 hours" in x], wr)
err, wr = check(FL, {"listed_since": "2026-12-06"}, wa=["Flagyl x1"])
ok("t17_carried_patient_no_warn", not [x for x in wr if "under 24 hours" in x], wr)
err, wr = check({"issues": [{"dx": "Colitis (08/12) | - | resolved", "abx": ["Mero IV x1 x1 09/12 (ER)"]}]}, {"as_standing": ["Mero"]})
ok("t5_check_warn_er_dose_on_standing_order", len([x for x in wr if "standing order of it today" in x]) == 1
   and not any("dose" in x for x in wr if "Mero" in x), wr)

# ======================================================================= C4 match.py listed_since
cen = J(os.path.join(STAGE, "out", "census.json"))
ls = {p["name"]: p.get("listed_since") for p in cen["patients"]}
ok("c4_listed_since_every_patient", all(ls.values()) and ls.get("Alpha Tester One") == "2026-09-06"
   and ls.get("Lima Tester Ten") == "2026-09-07", ls)
st = J(os.path.join(STAGE, "out", "state_matched.json"))
ok("r5_census_as_rows", cen.get("as_rows") == sum(1 for p in cen["patients"] if p.get("as_orders")) and cen["as_rows"] > 0, cen.get("as_rows"))
ok("c4_state_unchanged_for_first_listing", not any("listed_since" in r for r in st["patients"].values()))
# a re-entry: Golf archived 05/09 in the day-1 state, back on the day-2 roster
s1 = J(os.path.join(D1, "out", "state_new.json"))
gp = next(k for k, r in s1["patients"].items() if r["name"] == "Golf Tester Seven")
s1["patients"][gp].update(active=False, archived="2026-09-05", archived_reason="signed off (test)")
d = os.path.join(W, "reentry")
shutil.copytree(os.path.join(D2, "in"), os.path.join(d, "in"))
json.dump(s1, open(os.path.join(d, "state.json"), "w", encoding="utf-8"))
r = subprocess.run([PY, os.path.join(I, "match.py"), "state.json", "in/as_today.json", "in/wards.json", "in/ams.json", "out",
                    "--date", "07.09.2026", "--roster", "in/roster.txt", "--update-text", "in/id_email.txt"], cwd=d, capture_output=True, text=True)
c2 = {p["pid"]: p for p in J(os.path.join(d, "out", "census.json"))["patients"]}
s2 = J(os.path.join(d, "out", "state_matched.json"))
ok("c4_reentry_starts_a_listing", r.returncode == 0 and gp in c2 and c2[gp]["listed_since"] == "2026-09-07"
   and s2["patients"][gp].get("listed_since") == "2026-09-07" and s2["patients"][gp]["first_seen"] == "2026-09-06",
   (r.returncode, (c2.get(gp) or {}).get("listed_since"), r.stdout[-500:] + r.stderr[-500:]))
d3 = os.path.join(W, "reentry_day3")
shutil.copytree(os.path.join(D2, "in"), os.path.join(d3, "in"))
shutil.copy(os.path.join(d, "out", "state_matched.json"), os.path.join(d3, "state.json"))
r = subprocess.run([PY, os.path.join(I, "match.py"), "state.json", "in/as_today.json", "in/wards.json", "in/ams.json", "out",
                    "--date", "08.09.2026", "--roster", "in/roster.txt"], cwd=d3, capture_output=True, text=True)
c3 = {p["pid"]: p for p in J(os.path.join(d3, "out", "census.json"))["patients"]} if r.returncode == 0 else {}
ok("c4_listing_kept_next_day", c3.get(gp, {}).get("listed_since") == "2026-09-07"
   and all(c3[k]["listed_since"] == c2[k]["listed_since"] for k in c3 if k in c2), (r.returncode, r.stdout[-500:] + r.stderr[-500:]))


# ======================================================================= T18 the pipeline: build on the stage
def outputs(dd):
    res = {}
    for root, dirs, fs in os.walk(dd):
        dirs[:] = [x for x in dirs if x != "stage_logs"]
        for f in fs:
            res[os.path.relpath(os.path.join(root, f), dd)] = open(os.path.join(root, f), "rb").read()
    return res


def build(tk, dd):
    return subprocess.run([PY, os.path.join(tk, "run.py"), "build", "--date", "2026-09-07", "--long-date", "07 September 2026",
                           "--work", dd], capture_output=True, text=True)


S = os.path.join(W, "t18")
shutil.copytree(STAGE, S)
lima = next(p for p in cen["patients"] if p["name"] == "Lima Tester Ten")
LINE = "Flagyl x1 x1 06/09 (ER)"
LINE2 = "Ecalta IV x1 x1 05/09 (at the RRT)"
sd = open(os.path.join(S, "synth_delta.py"), encoding="utf-8").read()
import runpy  # noqa: E402
NEW = runpy.run_path(os.path.join(S, "synth_delta.py"))["NEW"]
ok("t18_lima_is_new", lima["pid"] in NEW, sorted(NEW))
NEW[lima["pid"]]["issues"].append({"dx": "Colitis (06/09) | - | resolved", "abx": [LINE]})   # an issue with its one line
NEW[lima["pid"]]["abx_other"] = [LINE2]                                                    # and an unlinked one
sd = re.sub(r"^NEW = .*$", lambda m: "NEW = %r" % NEW, sd, count=1, flags=re.M)
open(os.path.join(S, "synth_delta.py"), "w", encoding="utf-8").write(sd)
r = build(I, S)
ok("t18_build_ok", r.returncode == 0 and "STAGE OK: build 2026-09-07" in r.stdout, r.stdout[-1500:] + r.stderr[-800:])
O = lambda f: open(os.path.join(S, "out", f), encoding="utf-8").read()
wa, rec, rech, rj = O("whatsapp.txt"), O("recap_email.txt"), O("recap_email.html"), J(os.path.join(S, "out", "render.json"))
lp = [p for p in rj["patients"] if p["pid"] == lima["pid"]][0]
ok("t18_recap_leaves_them_out", not any(x in t for x in ("Flagyl", "Ecalta") for t in [wa, rec, rech] + lp["lines_recap"] + lp["lines_docx"])
   and "2. Colitis (06/09). resolved" in wa.splitlines() and "Rx (unlinked)" not in wa, [l for l in wa.splitlines() if "Colitis" in l])
ok("t18_logged", all("206 Lima Tester Ten: [under 24 h] %s" % x in O("wa_dropped.txt").splitlines() for x in (LINE, LINE2)),
   O("wa_dropped.txt"))
ok("t18_synth_keeps_them", all(x in open(os.path.join(S, "synth.py"), encoding="utf-8").read() for x in (LINE, LINE2)))
sn = J(os.path.join(S, "out", "state_new.json"))["patients"][lima["pid"]]
ok("t18_state_keeps_them", LINE in sn["synth"]["issues"][-1]["abx"] and LINE2 in sn["synth"]["abx_other"]
   and {"Flagyl", "Ecalta"} <= {h["drug"] for h in sn["abx_history"]}, sn.get("abx_history"))
subprocess.run([PY, os.path.join(_REPO, "tests", "make_ams_fixture.py"), os.path.join(S, "ams.xlsx")], check=True, capture_output=True)
os.makedirs(os.path.join(S, "ams_out"), exist_ok=True)
r = subprocess.run([PY, os.path.join(I, "ams_rows_all.py"), os.path.join(S, "ams.xlsx"), os.path.join(S, "out", "state_new.json"),
                    os.path.join(S, "ams_out"), "--date", "2026-09-07", "--fellow", "CH", "--census", os.path.join(S, "out", "census.json")],
                   capture_output=True, text=True)
import openpyxl  # noqa: E402
book = os.path.join(S, "ams_out", "AMS_rows_2026-09-07.xlsx")
rows_l, on = [], False   # Lima's block (a new patient with no fellow: the other residents' sheet)
for row in (openpyxl.load_workbook(book)["Other residents"].iter_rows(values_only=True) if os.path.exists(book) else []):
    v = [str(x) for x in row if x is not None]
    if v and re.match(r"^\S+  \|  .+  \|  MRN ", v[0]):   # a block's title row: room | name | MRN
        on = "Lima Tester Ten" in v[0]
    if on:
        rows_l += v
ok("t18_ams_rows_keep_it", r.returncode == 0 and any(re.search(r"metronidazole|flagyl", v, re.I) for v in rows_l), (r.stdout[-600:], r.stderr[-600:], rows_l[:30]))
# (the workbook carries it, here in the block's Abx history cell)
# hiding is invisible elsewhere: the Recap is the stage's own Recap plus the new issue line, nothing else moved
B = os.path.join(W, "t18_base")
shutil.copytree(STAGE, B)
rb = build(I, B)
wb = open(os.path.join(B, "out", "whatsapp.txt"), encoding="utf-8").read()
ok("t18_only_the_new_issue_line_moves", rb.returncode == 0 and wb.splitlines() == [l for l in wa.splitlines() if l != "2. Colitis (06/09). resolved"],
   [x for x in set(wb.splitlines()) ^ set(wa.splitlines())])

# ======================================================================= D1 against the code before the change (pinned)
ref = pinned_tree.BEFORE_SHORT_COURSES
MAIN = pinned_tree.extract(_REPO, ref, os.path.join(W, "main_tree"), paths=())
if MAIN:
    for stage, args in (("prep", ["prep", "--date", "2026-09-07"]),
                        ("build", ["build", "--date", "2026-09-07", "--long-date", "07 September 2026"])):
        res = {}
        for who, tk in (("main1", MAIN), ("main2", MAIN), ("branch", I)):
            dd = os.path.join(W, "%s_%s" % (stage, who))
            shutil.copytree(STAGE, dd)
            rr = subprocess.run([PY, os.path.join(tk, "run.py")] + args + ["--work", dd], capture_output=True, text=True)
            res[who] = (rr.returncode, pinned_tree.without_listed_since(outputs(dd)), rr.stdout + rr.stderr)
        res = pinned_tree.without_wa_format_res(res)   # minus the WA card format (PR 53)
        m1, m2, b = res["main1"], res["main2"], res["branch"]
        noisy = {k for k in set(m1[1]) | set(m2[1]) if m1[1].get(k) != m2[1].get(k)}
        diffb = sorted(k for k in set(m1[1]) | set(b[1]) if k not in noisy and m1[1].get(k) != b[1].get(k))
        print("DIFF vs %s (%s): %d files compared, %d time-stamped files left out, %d differences"
              % (ref[:7], stage, len(set(m1[1]) - noisy), len(noisy), len(diffb)))
        ok("d1_%s_byte_identical" % stage, m1[0] == b[0] == 0 and not diffb, (m1[0], b[0], diffb, b[2][-600:]))
        if stage == "build":
            cards = [os.path.join("out", f) for f in ("whatsapp.txt", "recap_email.txt", "recap_email.html", "wa_handout.txt", "render.json")]
            ok("d1_recap_and_wa_handout_byte_identical", all(k in b[1] and k not in noisy and b[1][k] == m1[1][k] for k in cards),
               [k for k in cards if k in noisy or b[1].get(k) != m1[1].get(k)])
else:
    print(pinned_tree.skip_note(ref, "d1"))

print("SHORT COURSES TESTS OK")
