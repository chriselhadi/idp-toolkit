#!/usr/bin/env python3
"""Owner's requests of 28.12.2026. Invented names and numbers only.

Usage: test_prelim_off_mrn.py <toolkit idp/idp dir> <workdir>
Prints "CHECK <name> OK" per check; exit 1 on the first failure; "PRELIM OFF MRN TESTS OK" at the end.

  A  a culture the archive holds with no sign-off (Stage PRELIM, or Sign-off "No sign-off" when Stage was not read) is
     preliminary in cultures.json, the packets and the Feed; a signed off row stays final; the Feed ops correct a row
     written Final; the coverage gate stops a micro, micro_recap or WA line that gives it as final
  B  a result with a positive and a negative part is never summarised as negative; a card line that mixes them in one comma list is a WARN
  C  checks_R: a bracketed room number or date is no dose, every real dose still fails
  D  '?-dd/mm' (stopped, start not known) and 'OFF' (never started) never read or print as running
  E  a missing MRN is never mentioned in a run item or the reconciliation email; differing MRNs still are
"""
import datetime as dt, json, os, shutil, subprocess, sys

I, W = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if W in (_REPO, os.path.dirname(_REPO), "/") or W.startswith(_REPO + os.sep):
    sys.exit("refusing workdir %r: give a path outside the repository (it is deleted first)" % W)
shutil.rmtree(W, ignore_errors=True)
os.makedirs(W)
sys.path.insert(0, I)
import ams_rows, checks_R, coverage_gate, cultures, datamodel, idp10, idp11, recon, render_wa, run as runpy_, validate_synth  # noqa: E402,E401

REF = dt.date(2026, 9, 7)


def ok(name, cond, detail=""):
    if not cond:
        print("CHECK %s FAILED%s" % (name, (": " + str(detail)[-2500:]) if detail else ""))
        sys.exit(1)
    print("CHECK %s OK" % name)


def P(*a):
    return os.path.join(W, *a)


def dump(o, *a):
    os.makedirs(os.path.dirname(P(*a)), exist_ok=True)
    json.dump(o, open(P(*a), "w", encoding="utf-8"))
    return P(*a)


def py(script, *a):
    r = subprocess.run([sys.executable, script, *a], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


# ------------------------------------------------------------------ A
HEAD = ["SID", "Patient", "DOB", "MRN", "Unit", "Specimen", "Collected", "Status", "Result", "Organism", "AST S", "AST R",
        "AST notes", "Sign-off", "Daily Report no.", "First reported", "Last updated", "Stage"]


def row(sid, spec, coll, status, result, org, sign, stage):
    return [sid, "Alpha Tester", "", "100001", "", spec, coll, status, result, org, "", "", "", sign, "", coll, "05/09/2026", stage]


ROWS = [row("1", "Blood", "03/09/2026", "", "GNB", "", "No sign-off", "PRELIM"),
        row("2", "Urine", "02/09/2026", "POS", "", "E. coli", "Final 04/09/2026", "FINAL"),
        row("3", "Sputum", "01/09/2026", "POS", "", "K. pneumoniae", "No sign-off", "PRELIM"),
        row("4", "Wound", "01/09/2026", "POS", "", "MSSA", "Final 03/09/2026", "FINAL"),
        row("4", "Wound", "01/09/2026", "", "GPC", "", "No sign-off", "PRELIM")]
A = cultures.read_archive(dump({"values": [HEAD] + ROWS}, "cx_archive.json"), REF)
ok("a_stage_prelim", [(s["sid"], s["final"], s["status"], s["final_date"]) for s in A[:3]] ==
   [("1", False, "PRELIM", None), ("2", True, "POS", "2026-09-04"), ("3", False, "POS", None)], A)
old = cultures.read_archive(dump({"values": [r[:17] for r in [HEAD] + ROWS]}, "cx17.json"), REF)   # the read ended at Last updated
ok("a_no_stage_column_reads_sign_off", [s["final"] for s in old] == [s["final"] for s in A], old)
ok("a_blank_sign_off_stays_final", cultures.read_archive(dump({"values": [HEAD[:17], row("9", "Urine", "02/09/2026", "NEG", "No growth", "", "", "")[:17]]},
                                                              "cx_blank.json"), REF)[0]["final"])
open(P("cultures.txt"), "w").write("### Cultures 2026-09-04 (x)\n*Micro Digest 04/09/2026*\n*Alpha Tester* (DOB _01/01/1950_ | MRN _100001_ | _X_)\n"
                                   "- [POS] *Sputum* (SID _3_, coll. _01/09_): *_K. pneumoniae_*. Final 04/09\n"
                                   "- [SCREEN +] *Rectal* (SID _7_, coll. _01/09_): ESBL POS; CRE, yeast negative. No sign-off\n")
CEN = dump({"patients": [{"pid": "P0001", "mrn": "100001", "name": "Alpha Tester", "room": "706", "group": "Other", "tags": []}]}, "census.json")
rc, o = py(os.path.join(I, "cultures.py"), P("cultures.txt"), CEN, P("out"), "--date", "2026-09-07", "--archive", P("cx_archive.json"))
CX = json.load(open(P("out", "cultures.json")))
by = {s["sid"]: s for s in CX["specimens"]}
ok("a_archive_wins_final_over_prelim", rc == 0 and {k: s["final"] for k, s in by.items()} == {"1": False, "2": True, "3": False, "4": True, "7": False}
   and by["3"]["final_date"] is None and by["4"]["organisms"] == ["MSSA"], (o, by))
pk = open(P("out", "cultures_packets.txt")).read()
ok("a_packet_says_prelim", "OPEN 01/09 Sputum prelim K. pneumoniae" in pk and "OPEN 03/09 Blood prelim GNB" in pk and "\n  02/09 Urine E. coli" in pk, pk)
lab = {s["sid"]: idp11.lab_row("P0001", s) for s in CX["specimens"]}
ok("a_feed_status", lab["1"][9] == "Not final, latest 05/09/26" and lab["2"][9] == "Final 04/09/26", lab)
for tag in ("(not signed off, latest 05/09)", "(unsigned)", "prelim"):
    st = idp10.rows_from_state("P0001", {"synth": {"micro": ["03/09 BCx GNB " + tag]}}, "2026-09-07")[0][29]
    ok("a_status_of_tag_" + tag.split()[0].strip("("), st == "Preliminary" and ams_rows.split_micro("03/09 BCx GNB " + tag, REF)[1] == "Preliminary"
       and datamodel.parse_micro("03/09 BCx GNB " + tag, REF)["status"] == "prelim", st)
ok("a_untagged_stays_final", ams_rows.split_micro("03/09 BCx E. coli (final 05/09)", REF)[1] == "Final")
# the Feed holds the row as Final: the ops of the next run rewrite it
now = {t: [h] for t, (h, _, _) in idp11.TABS.items()}
h = idp11.TABS["Feed Cultures"][0]
was = idp11.lab_row("P0001", {**by["1"], "final": True, "final_date": "2026-09-05"})
now["Feed Cultures"].append([idp11.bare(c) for c in was[:h.index("Updated")] + ["06/09/26"] + was[h.index("Updated"):]])
for t, (_, _, f) in idp11.TABS.items():
    dump({"values": now[t]}, "now", f + ".json")
SY = {"name": "Alpha Tester", "one_liner": "70M ; adm 01/09 fever ; IM: none", "issues": [], "abx_other": ["Valac PO BID OFF (never started)"],
      "micro": ["03/09 BCx GNB (not signed off, latest 05/09)"], "vitals": ["afebrile | no pressors | RA"], "pendings": [], "updates": []}
dump({"patients": {"P0001": {"name": "Alpha Tester", "mrn": "100001", "active": True, "first_seen": "2026-09-01", "last_seen": "2026-09-07", "synth": SY}}}, "state.json")
rc, o = py(os.path.join(I, "idp11.py"), "feed", P("state.json"), CEN, "MISSING", P("out", "cultures.json"), P("now"), P("feed"), "--date", "2026-09-07")
FD, OPS = json.load(open(P("feed", "feed_desired.json"))), json.load(open(P("feed", "ops.json")))
fixed = [r for op in OPS if op["range"].startswith("'Feed Cultures'!A2:") for r in op["values"]]
ok("a_wrong_feed_row_corrected", rc == 0 and fixed and fixed[0][1] == "'03/09/26" and "Not final, latest 05/09/26" in fixed[0], (o, OPS))
ok("a_feed_micro_preliminary", [r[4] for r in FD["Feed Micro"]] == ["Preliminary"], FD["Feed Micro"])


def gate(micro, recap="", wa=()):
    open(P("synth.py"), "w").write("SYNTH = %r\nWA = %r\n" % ({"P0001": {**SY, "micro": micro, "micro_recap": recap}}, {"P0001": list(wa)}))
    return py(os.path.join(I, "coverage_gate.py"), P("synth.py"), CEN, P("cov"), "--date", "2026-09-07", "--cultures", P("out", "cultures.json"))


GOOD = ["03/09 BCx GNB (not signed off, latest 05/09)", "02/09 UCx E. coli (final 04/09)", "01/09 wound MSSA", "01/09 Spx K. pneumoniae (not signed off, latest 05/09)"]
ok("a_gate_all_unsigned_ok", gate(GOOD, "BCx 03/09 GNB | UCx 02/09 E. coli (all unsigned)")[0] == 0)
ok("a_gate_closing_tag_ok", gate(GOOD, "BCx 03/09 GNB | UCx 02/09 E. coli (unsigned)")[0] == 0)
miss = gate(GOOD[1:])
ok("a_gate_prelim_must_appear", miss[0] == 1 and "preliminary culture 1" in miss[1], miss)
ok("a_gate_prelim_only_in_updates_is_missed", gate(GOOD[1:] + ["04/09 BCx GNB"])[0] == 1)
ok("a_gate_no_id_counts_as_unfinished", gate(["03/09 BCx pos, no ID"] + GOOD[1:], "BCx 03/09 pos, no ID | UCx 02/09 E. coli", ["Micro: BCx 03/09 pos, no ID"])[0] == 0,
   gate(["03/09 BCx pos, no ID"] + GOOD[1:], "BCx 03/09 pos, no ID | UCx 02/09 E. coli"))
for nm, wa in (("final_date", "Micro: BCx 01/09 neg (final 03/09)"), ("bleed", "Hb drop 03/09, blood transfusion"), ("afebrile", "afebrile since 03/09, improving"),
               ("other_culture", "Micro: UCx 03/09 E. coli; BCx 02/09 neg"), ("prose", "blood in the urine 03/09, wound clean")):
    g = gate(GOOD, "", [wa])
    ok("a_gate_no_false_stop_" + nm, g[0] == 0, g)
CX2 = {"specimens": CX["specimens"] + [{**by["2"], "sid": "8", "specimen": "Blood", "specimen_short": "blood", "collected": "2026-09-03", "organisms": ["E. coli"]}]}
CXP = P("out", "cultures.json"); dump(CX2, "out", "cultures.json")
two = ["03/09 BCx set 1 E. coli (final 04/09)", "03/09 BCx set 2 GNB (not signed off, latest 05/09)"] + GOOD[1:]
ok("a_gate_same_day_final_quiet", gate(two)[0] == 0, gate(two))
g = gate(two, "BCx 03/09 E. coli + GNB | UCx 02/09 E. coli")
ok("a_gate_same_day_prelim_organism_caught", g[0] == 1 and "prelim culture as final 1" in g[1], g)
dump(CX, "out", "cultures.json")
ok("a_gate_tagged_ok", gate(GOOD, "BCx 03/09 GNB (unsigned)", ["Micro: BCx 03/09 GNB, prelim"])[0] == 0, gate(GOOD))
for nm, g in (("micro", gate(["03/09 BCx GNB (final 05/09)"] + GOOD[1:])), ("recap", gate(GOOD, "BCx 03/09 GNB | UCx 02/09 E. coli (unsigned) | wound MSSA")),
              ("wa", gate(GOOD, "", ["Micro: BCx 03/09 GNB"]))):
    ok("a_gate_stops_final_wording_" + nm, g[0] == 1 and "prelim culture as final 1" in g[1], g)

# ------------------------------------------------------------------ B
ls = lambda res, status, org="": idp11.lab_summary({"result": res, "status": status}, org)
s1 = ls("CRE, yeast negative; ESBL POS (red)", "SCREEN+")
ok("b_mixed_screen", s1.startswith("ESBL POS (red)") and "CRE, yeast negative" in s1, s1)
ok("b_mixed_two_sets", ls("Set 1 no growth; set 2 grew GNB", "PRELIM").startswith("set 2 grew GNB"), ls("Set 1 no growth; set 2 grew GNB", "PRELIM"))
ok("b_organism_negative_by_name", ls("Coagulase-negative staphylococcus", "POS") == "Coagulase-negative staphylococcus")
ok("b_all_negative_unchanged", ls("All markers negative; Mac -", "SCREEN-") == "negative" and ls("few PMN, no growth so far", "PRELIM") == "no growth so far")
pm = lambda t: datamodel.parse_micro(t, REF)["status"]
ok("b_parse_micro", [pm(x) for x in ("03/09 RS ESBL pos, CRE neg", "03/09 BCx CoNS 1/2, 1/2 neg", "03/09 UCx lactose-negative GNB", "03/09 MRSA screen neg", "03/09 BCx neg x2")]
   == ["positive", "positive", "positive", "negative", "negative"])
ok("b_parse_micro_marker_lists", [pm("03/09 " + x) for x in ("RS ESBL+, CRE neg", "RS ESBL, CRE neg", "SpCx K. pneumo, AFB smear neg", "BCx 2/2 neg", "BCx neg, rpt 26/12 neg",
   "RS nasal + axilla screens neg")] == ["positive"] * 3 + ["negative"] * 3)

class Mod:
    pass


def mixed(recap):
    m = Mod(); m.SYNTH = {"P0001": {"micro_recap": recap}}
    return validate_synth.mixed_result_warnings(m)


ok("b_mixed_line_warned", all(len(mixed(x)) == 1 for x in ("BCx 03/09 GNB, UCx 03/09 GNB, both lactose neg", "RS 03/09 ESBL pos, NS neg", "RS ESBL+, CRE neg", "RS ESBL, CRE neg", "SpCx K. pneumo, AFB smear neg")))
ok("b_all_neg_quiet", not mixed("BCx 2/2 neg | BCx neg, rpt 26/12 neg"), mixed("BCx 2/2 neg | BCx neg, rpt 26/12 neg"))
ok("b_separate_results_quiet", not mixed("BCx 03/09 GNB | UCx 03/09 neg, screens neg; lactose-negative GNB, 100,000 col/ml"), mixed("BCx 03/09 GNB | UCx 03/09 neg, screens neg; lactose-negative GNB, 100,000 col/ml"))

# ------------------------------------------------------------------ C
checks_R.load_census(W)   # census.json: one patient, Alpha Tester in 706
for t in ("(750 Twice Daily)", "(300 Every Morning)", "Zinnat (500 Twice Daily)", "Unasyn (750 Twice Daily)", "Zinnat (735)", "(735 Twice Daily)", "(735)",
          "(500 With Food)", "(250 Beta Other)"):
    ok("c_dose_words_" + "".join(c for c in t if c.isalnum()), checks_R.text_fails(t, "x"), t)
for t in ("rows (712 and CSU2A today)", "seen in (706)", "(706 Alpha Tester)", "on file (2026-12-26)", "in room (500)", "(250 Alpha Tester)", "(411, 251B)"):
    ok("c_no_dose_" + "".join(c for c in t if c.isalnum()), checks_R.text_fails(t, "x") == [], checks_R.text_fails(t, "x"))
for t in ("(500 mg)", "(1000 mg", "(1000 units)", "Vanco (1000)", "Amik (735)", "Amik IV OD (735)", "dose (735)", "(500)", "(500 today)", "(1250)", "(500, 250)",
          "(706 mg)", "(706 BID)", "(706 proph)", "(706 from 03/09)", "(706 then 500)", "(706 load)", "500 proph", "500 from", "500 then", "500 load"):
    ok("c_dose_" + "".join(c for c in t if c.isalnum()), checks_R.text_fails(t, "x"), t)

# ------------------------------------------------------------------ D
OFF, STOP = "Valac PO BID OFF (never started)", "Fluco PO OD ?-05/09 (home)"
for line in (OFF, STOP):
    r = datamodel.parse_abx(line, REF)
    ok("d_not_running_" + line.split()[0], validate_synth.ABX_RE.match(line) and r["parse_ok"] and not r["running"] and "Ongoing" not in idp10.abx_row(line)[2], r)
ok("d_rows", idp10.abx_row(OFF) == ("Valac PO BID", "", "OFF", "never started") and idp10.abx_row(STOP) == ("Fluco PO OD", "?", "05/09", "home"), idp10.abx_row(STOP))
ok("d_ams_never_ongoing", ams_rows.parse_abx(OFF) is None and ams_rows.parse_abx(STOP)["end"] == "05/09" and not ams_rows.parse_abx(STOP)["start"])
ok("d_recap", render_wa.rx_short([OFF, STOP, "Mero IV q8h 01/09-"], "2026-09-07") == "Mero 01/09-; Fluco PO ?-05/09; Valac PO OFF")
fa = [r for r in FD["Feed Antimicrobials"] if r[1] == "Valac"]
ok("d_feed", fa and fa[0][5:7] == ["OFF", "N"], fa)
E2 = {"P0001": {**SY, "abx_other": [], "issues": [{"dx": "HAP (01/09) | - | on tx", "abx": ["Mero IV q8h 01/09-", OFF, STOP]}]}}
open(P("synth.py"), "w").write("SYNTH = %r\nWA = %r\n" % (E2, {"P0001": ["70M", "1. HAP {i1}"]}))
open(P("idl.txt"), "w").write("706 Alpha Tester CE\n")
rc, o = py(os.path.join(I, "..", "..", "tools", "wa_handout.py"), P("idl.txt"), CEN, P("synth.py"), P("wa.txt"), "07.09.2026")


def _wa_on(line):
    open(P("synth1.py"), "w").write("SYNTH = %r\nWA = %r\n" % ({"P0001": {**SY, "abx_other": [], "issues": [{"dx": "HAP (01/09) | - | on tx", "abx": [line]}]}}, {"P0001": ["70M", "1. HAP {i1}"]}))
    py(os.path.join(I, "..", "..", "tools", "wa_handout.py"), P("idl.txt"), CEN, P("synth1.py"), P("wa1.txt"), "07.09.2026")
    return next((l for l in open(P("wa1.txt")).read().splitlines() if l.startswith("On:")), "")


ok("d_handout", "On: Mero q8h 01/09-; Valac PO OFF; ~Fluco PO OD ?-05/09~" in open(P("wa.txt")).read()
   or "On: Mero q8h 01/09-; ~Fluco PO OD ?-05/09~; Valac PO OFF" in open(P("wa.txt")).read(), open(P("wa.txt")).read() + o)


ok("d_handout_closed_today_struck", _wa_on("Valac PO BID 07/09-07/09") == "On: ~Valac PO BID 07/09-07/09~" and _wa_on("Mero IV x1 x1 07/09") == "On: Mero x1 07/09",
   (_wa_on("Valac PO BID 07/09-07/09"), _wa_on("Mero IV x1 x1 07/09")))


def errs(ab, standing=()):
    m = Mod(); m.SYNTH = {"P0001": {**SY, "abx_other": [ab], "log_im": "", "log_id": "", "id_plan": []}}
    c = json.load(open(CEN)); c["patients"][0]["as_standing"] = list(standing)
    return [x for x in validate_synth.validate(m, c, "2026-09-07")[0] if "abx" in x or "off but" in x or "standing" in x or "segment" in x]


ok("d_validator_accepts", not errs(OFF) and not errs(STOP) and not errs("Fluco PO OD ?- (home)"), errs(OFF) + errs(STOP))
ok("d_validator_open_but_off", errs("Valac PO BID ?- (proph, never started)") and errs("Valac PO BID ?- (stopped 05/09)"))
ok("d_validator_as_list_wins", not errs("Mero IV q8h ?- (stopped 05/09)", ["Mero"]))
ok("d_validator_off_but_on_as_list", errs("Mero IV q8h OFF", ["Mero"]) and not errs("Mero IV q8h OFF", ["Teico"]))
ok("d_validator_running_note_kept", not errs("Teico IV OD 05/09- (q72h next, not started)"))
ok("d_validator_bad_forms", errs("Valac PO BID OFF, 05/09-") and errs("Valac PO BID ?-31/04"))

# ------------------------------------------------------------------ E
Q = {"kind": "readd", "room": "706", "name": "Alpha Tester", "removed_on": "2026-09-01", "detail": "on the AS list"}
for k in ("readd", "dropped", "gone", "plan_note"):
    a, b = runpy_.membership_item({**Q, "kind": k, "mrn": ""}), runpy_.membership_item({**Q, "kind": k, "mrn": "100001"})
    ok("e_item_" + k, "MRN" not in a and " (MRN 100001)" in b and b.replace(" (MRN 100001)", "") == a, (a, b))
R = recon.run_item_route
ok("e_aside_taken_out", R("[membership] 706 Alpha Tester (MRN ?): re-add?") == ("need", "706 Alpha Tester: re-add?")
   and R("[membership] 706 Alpha Tester, no MRN, discharged?") == ("need", "706 Alpha Tester, discharged?"))
ok("e_decision_kept_without_the_mention", R("[decision] CSU2A Alpha Tester: a row has the same name but no MRN, so it is not linked: same patient?")
   == ("need", "CSU2A Alpha Tester: a row has the same name, so it is not linked: same patient?"))
ok("e_missing_goes_to_the_log", [R(x)[0] for x in ("[decision] MRN missing for Alpha Tester: which one?", "[gemini] Verification asks the MRN of two blocks")] == ["note"] * 2)
for a, b in (("[decision] The MRN is missing and the course of Mero is wrong, stop?", "need"), ("[gemini] Review: MRN blank, the UCx organism is wrong too", "gemini"),
             ("[gemini] Review: the UCx organism is wrong; Claude: agreed, MRN missing too", "gemini"), ("[membership] MRN unknown for Alpha Tester: discharged?", "need")):
    r = R(a)
    ok("e_question_kept_" + a[1:14].replace("] ", "_"), r[0] == b and not recon.R_NO_MRN.search(r[1]) and any(w in r[1] for w in ("Mero", "UCx organism", "discharged?")), r)
ok("e_differing_stays", [R(x)[0] for x in ("Two MRNs for Alpha Tester: 1 and 2", "MRNs differ (12 and 13): same patient?", "Alpha Tester (MRN 100001): possibly gone")] == ["need"] * 3)
rv = [["Date", "pid", "", "", "", "Statement", "", "", "", "", "Escalated"], ["06/09/26", "P0001", "a", "b", "c", "The MRN is missing in the register", "", "", "", "", "Y"]]
dump({"recon": {"runs": ["2026-09-05", "2026-09-06"], "read": {"review": ["2026-09-05", "2026-09-06"]}, "held": {}}, "patients": {}}, "rs.json")
open(P("items.txt"), "w").write("[membership] 706 Alpha Tester (MRN ?): re-add?\n[decision] MRN unknown for Alpha Tester\n")
rc, o = py(os.path.join(I, "recon.py"), "--date", "2026-09-07", "--out", P("recon.txt"), "--state", P("rs.json"), "--items", P("items.txt"), "--review", dump({"values": rv}, "review.json"))
t = open(P("recon.txt")).read()
ok("e_email_has_no_missing_mrn", rc == 0 and "706 Alpha Tester: re-add?" in t and "MRN" not in t and "MRN is missing" in open(P("run_log.txt")).read(), t + o)

print("PRELIM OFF MRN TESTS OK")
