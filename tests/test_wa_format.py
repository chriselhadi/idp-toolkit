#!/usr/bin/env python3
"""WhatsApp Handout card format (Chris 08.12.2026): numbered issues, an "On:" line of every antimicrobial course with
finished courses struck through, "Micro:" on culture lines. WhatsApp Handout only; the Recap is unchanged.
Synthetic data only.

Usage: test_wa_format.py <toolkit idp/idp dir> <workdir> <stage dir of test_stages.py>
Prints "CHECK <name> OK" per check; exit 1 on the first failure; "WA FORMAT TESTS OK" at the end.

  W1  finished and running courses (a course whose last segment ended before today struck through "~...~", every
      other one plain whatever its note says, a restart included; start order, unknown start last, route unless IV,
      PR included, frequency, no note, no AS-only "~"), a hand-written "on abx:" line replaced in place
  W2  no course ("On: none"), many issues (On: after the last numbered issue), no numbered issue (WA WARN, never an
      error), a culture line gets "Micro: " ("cx team" does not), "micro:" in any case is kept, "Micro BCx" gets the colon
  W3  checks_R text accepts the tilde; a dose or a tilde in a WA line is still a WA ERROR; the rendered On: line gets the
      full markup rule with only its paired strike tildes taken out
  Y1  (second review) an end date is read against its own segment start: ends 32, 60 and 120 days ahead run; year wrap
      28/12-02/01 struck on 05/01, plain on 02/01; an end today plain, yesterday struck
  M1  'Micro:' only on whole culture words (not blood, urine, stool), never doubled (a line holding 'Micro:' anywhere is
      left as is), 'MICRO - BCx' gets the colon form; '1) x' and '1.x' are numbered lines, '2.5 L' is not; a hand
      written On: line does not count toward the 6 line limit
  S1  (Chris 10.12.2026) the antibiotics line is On:, the pressor / oxygen line Support:: a Support: line is kept as
      written (never a Micro: prefix); a hand-written On: line of support only becomes Support: (WA WARN), one of
      antibiotics and support is split, one not recognised is kept as written (WA WARN), one of antibiotics only or
      "none" is replaced (WA WARN when it names a drug that is not a synth course); a duplicate is dropped (WA WARN); Levo is an antibiotic only with a Levo course, Levophed is
      support; a converted line counts toward the 6 line limit, a replaced one does not
  O1  segments in any order: an open segment anywhere runs, closed ones by their latest end
  F1  an end that cannot be read (29/02 in a year without it, a wrap beyond half a year) is plain with a WA WARN
  R2  (round 2 review) an On abx: line is split like an On: line (support kept, an unknown word an antibiotic); an
      antibiotic and another part leave one On: line and the other part on its own line; a bare "Micro" takes the
      colon only before a culture or specimen word or a date; starts read with segdates.seg_start (a start 11 months
      ago is past); the same course twice is shown once
  R3  (round 3 review) an unknown part of an On abx:, Abx: or Antibiotics: line is kept on its own line; a split On:
      line counts once; nothing numbered: the second line is the infection line (no Micro:) and one aggregated WA WARN;
      a drug story line whose courses are all on On: is dropped (one aggregated WA WARN), one with more is kept;
      "adrenal" is not support, "vaso" is; Support: parts merged by token set; "Micro- organism" kept; "MRSA neg" gets Micro:
  M3  Micro: edge cases: "Microbiology:" and "Micro-BCx" take the colon form; "micro-organism" and a bare "Micro" do not
  D1  against the code before the change (commit pinned in tests/pinned_tree.py): run.py build gives the same files
      except out/wa_handout.txt, whose changes are On: lines and Micro: prefixes only; the Recap is byte identical
"""
import json, os, re, shutil, subprocess, sys

I, W, STAGE = os.path.abspath(sys.argv[1]), sys.argv[2], sys.argv[3]
_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if not os.path.isabs(W) or os.path.abspath(W) in (_REPO, os.path.dirname(_REPO), "/") or os.path.abspath(W).startswith(_REPO + os.sep):
    sys.exit("refusing workdir %r: give an absolute path outside the repository (it is deleted first)" % W)
W = os.path.abspath(W)
shutil.rmtree(W, ignore_errors=True)
os.makedirs(W)
PY = sys.executable
TOOLS = os.path.join(os.path.dirname(os.path.dirname(I)), "tools")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pinned_tree  # noqa: E402


def ok(name, cond, detail=""):
    if not cond:
        print("CHECK %s FAILED%s" % (name, (": " + str(detail)[-2500:]) if detail else ""))
        sys.exit(1)
    print("CHECK %s OK" % name)


def P(*n):
    return os.path.join(W, *n)


PATS = [{"pid": "A1", "room": "401", "name": "Alpha Example One"}, {"pid": "B2", "room": "402", "name": "Bravo Example Two"},
        {"pid": "C3", "room": "403", "name": "Charlie Example Three"}, {"pid": "D4", "room": "404", "name": "Delta Example Four"}]
json.dump({"patients": PATS}, open(P("census.json"), "w"))
open(P("idlist.txt"), "w").write("4th floor A:\n401 Alpha Example One CH\n402 Bravo Example Two CH\n403 Charlie Example Three CH\n"
                                 "404 Delta Example Four CH\n")
SYNTH = {
    "A1": {"issues": [{"dx": "UTI (01/12) | x | improving", "abx": ["Ceftriax IV OD 01/12-04/12", "Mero IV q8h 04/12-"]}],
           "abx_other": ["Bactrim PO TIW ~20/11- (proph)", "Vanco IV x1 x1 02/12", "Fluco PO OD 03/12-06/12, 08/12-",
                         "Cipro PO BID 05/12- (stopped 07/12)", "Metro PR TID 01/12-04/12", "Teico IV q12h 06/12- (to be stopped 10/12)",
                         "Amik IV OD 01/12-03/12, 05/12- (stopped 03/12)", "Tige IV q12h ?-"]},
    "B2": {"issues": [{"dx": "Fever (06/12) | x | -", "abx": []}], "abx_other": []},
    "C3": {"issues": [{"dx": "CAP (01/12) | x | -", "abx": ["Piptazo IV q6h 01/12-"]},
                      {"dx": "CLABSI (03/12) | x | -", "abx": ["Dapto IV OD 03/12-"]},
                      {"dx": "Candida (05/12) | x | -", "abx": ["Caspo IV OD 05/12-"]}], "abx_other": []},
    "D4": {"issues": [{"dx": "SSTI (07/12) | x | -", "abx": ["Cefazolin IV q8h 07/12-"]}], "abx_other": []},
}
WA = {
    "A1": ["70F, DM2, CKD 3", "1. UTI, E. coli ESBL", "on abx: Mero since 04/12, Ceftriax before", "BCx 04/12 neg, UCx 01/12 ESBL",
           "Afebrile since 05/12, seen by the cx team", "Plan: Mero 7 d"],
    "B2": ["60M, no immunosuppression", "1. Fever, no source yet", "micro: BCx 06/12 pending", "Plan: watch"],
    "C3": ["55M, AML on chemo", "1. CAP", "2. CLABSI, MRSA", "3. Candidemia", "Plan: TEE"],
    "D4": ["45F, healthy", "Cellulitis left leg", "Micro wound swab 07/12 MSSA", "Plan: 5 d"],
}
open(P("synth.py"), "w").write("SYNTH = %r\nWA = %r\n" % (SYNTH, WA))


def wa(day="08.12.2026"):
    out = P("wa_handout.txt")
    r = subprocess.run([PY, os.path.join(TOOLS, "wa_handout.py"), P("idlist.txt"), P("census.json"), P("synth.py"), out, day],
                       capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr, open(out, encoding="utf-8").read() if os.path.exists(out) else ""


def card(txt, head):
    """The card whose header line starts with head (a group header above it left out)."""
    for b in txt.split("\n\n"):
        L = b.splitlines()
        for i, l in enumerate(L):
            if l.startswith(head):
                return "\n".join(L[i:])
    return ""


rc, o, txt = wa()
ok("w0_renders", rc == 0 and "WA OK: 4 patients" in o, o + txt)
a1 = card(txt, "401").splitlines()
ok("w1_on_line_finished_struck_running_plain", a1[3] == "On: Bactrim PO TIW 20/11-; ~Ceftriax OD 01/12-04/12~; "
   "~Metro PR TID 01/12-04/12~; Amik OD 01/12-03/12, 05/12-; ~Vanco x1 02/12~; Fluco PO OD 03/12-06/12, 08/12-; Mero q8h 04/12-; "
   "Cipro PO BID 05/12-; Teico q12h 06/12-; Tige q12h ?-", a1)
ok("w1_note_never_strikes_an_open_course", "~Cipro" not in a1[3] and "~Teico" not in a1[3] and "~Amik" not in a1[3], a1[3])
ok("w1_on_replaces_hand_written_in_place", a1[:3] == ["401 Alpha Example One CH", "70F, DM2, CKD 3", "1. UTI, E. coli ESBL"]
   and not any("since 04/12" in x for x in a1), a1)
ok("w2_culture_line_gets_micro", "Micro: BCx 04/12 neg, UCx 01/12 ESBL" in a1 and "Afebrile since 05/12, seen by the cx team" in a1, a1)
b2 = card(txt, "402").splitlines()
ok("w2_no_course_and_micro_kept", b2 == ["402 Bravo Example Two CH", "60M, no immunosuppression", "1. Fever, no source yet", "On: none",
                                       "micro: BCx 06/12 pending", "Plan: watch"], b2)
c3 = card(txt, "403").splitlines()
ok("w2_many_issues_on_after_last", c3[2:6] == ["1. CAP", "2. CLABSI, MRSA", "3. Candidemia",
                                               "On: Piptazo q6h 01/12-; Dapto OD 03/12-; Caspo OD 05/12-"], c3)
d4 = card(txt, "404").splitlines()
ok("w2_no_numbered_issue_warns", d4[1:4] == ["45F, healthy", "On: Cefazolin q8h 07/12-", "Cellulitis left leg"]
   and "Micro: wound swab 07/12 MSSA" in d4 and "Micro: Micro" not in "\n".join(d4)
   and "WA WARN no numbered issue line on 1 card(s) (D4)" in o and rc == 0 and "WA OK" in o, (d4, o))
ok("w1_running_on_the_end_day_is_plain", "~" not in wa("04.12.2026")[2].split("On: ")[1].split("\n")[0].split(";")[1], wa("04.12.2026")[2])
rc, o, txt = wa()
r = subprocess.run([PY, os.path.join(I, "checks_R.py"), "text", P("wa_handout.txt")], capture_output=True, text=True)
ok("w3_checks_R_accepts_tilde", r.returncode == 0 and "~" in txt, r.stdout)
WA2 = dict(WA, B2=WA["B2"][:2] + ["Vanco %d %s IV" % (1, "g")])   # a dose built at run time
open(P("synth.py"), "w").write("SYNTH = %r\nWA = %r\n" % (SYNTH, WA2))
rc, o, _ = wa()
ok("w3_dose_in_wa_line_still_an_error", "WA ERROR B2: dose in:" in o, o)
open(P("synth.py"), "w").write("SYNTH = %r\nWA = %r\n" % (SYNTH, dict(WA, B2=WA["B2"][:2] + ["fever spiking ~ daily"])))
rc, o, _ = wa()
ok("w3_tilde_in_a_wa_line_still_an_error", "WA ERROR B2: WhatsApp markup in:" in o, o)
S2 = dict(SYNTH, B2={"issues": [], "abx_other": ["odd_course 01/12-"]})   # an unparsed line with an underscore
open(P("synth.py"), "w").write("SYNTH = %r\nWA = %r\n" % (S2, WA))
rc, o, _ = wa()
ok("w3_full_markup_rule_on_the_on_line", "WA ERROR B2: WhatsApp markup in: On: odd_course 01/12-" in o, o)
open(P("synth.py"), "w").write("SYNTH = %r\nWA = %r\n" % (SYNTH, WA))


def b2_card(abx_other, day, wa_b2=None):
    """Render with B2's courses (and WA lines) replaced; returns (stdout, B2's On: line, B2's card lines)."""
    open(P("synth.py"), "w").write("SYNTH = %r\nWA = %r\n" % (dict(SYNTH, B2={"issues": [], "abx_other": abx_other}),
                                                               dict(WA, B2=wa_b2 or WA["B2"])))
    rc, o, txt = wa(day)
    c = card(txt, "402").splitlines()
    return o, next((x for x in c if x.startswith("On: ")), ""), c


# second review (Chris 08.12.2026): an end date is read against its own segment start, not 31 days around today
o, on, _ = b2_card(["Ceftriax IV OD 04/09-09/10", "Mero IV q8h 04/09-06/11", "Vanco IV q12h 04/09-05/01"], "07.09.2026")
ok("y1_end_dates_32_60_120_days_ahead_are_running", on == "On: Ceftriax OD 04/09-09/10; Mero q8h 04/09-06/11; Vanco q12h 04/09-05/01", (on, o))
o, on, _ = b2_card(["Ceftriax IV OD 04/09-15/10"], "07.09.2026")
ok("y1_review_case_not_struck", on == "On: Ceftriax OD 04/09-15/10", on)
ok("y2_year_wrap_struck_after_the_end", b2_card(["Mero IV q8h 28/12-02/01"], "05.01.2027")[1] == "On: ~Mero q8h 28/12-02/01~"
   and b2_card(["Mero IV q8h 28/12-02/01"], "02.01.2027")[1] == "On: Mero q8h 28/12-02/01"
   and b2_card(["Mero IV q8h 28/12-02/01"], "30.12.2026")[1] == "On: Mero q8h 28/12-02/01")
ok("y2_end_today_plain_yesterday_struck", b2_card(["Mero IV q8h 01/12-07/12"], "07.12.2026")[1] == "On: Mero q8h 01/12-07/12"
   and b2_card(["Mero IV q8h 01/12-07/12"], "08.12.2026")[1] == "On: ~Mero q8h 01/12-07/12~")
LINES = ["60M, no immunosuppression", "1) Fever, no source yet", "2.Line infection", "on abx: none", "no blood products, stool soft, urine output ok",
         "MRSA nares neg, sputum cx 05/12 pending", "MICRO - BCx 06/12 neg"]
o, on, c = b2_card([], "08.12.2026", LINES)
ok("m1_micro_only_on_real_culture_words", c[1:] == ["60M, no immunosuppression", "1) Fever, no source yet", "2.Line infection", "On: none",
                                                    "no blood products, stool soft, urine output ok",
                                                    "Micro: MRSA nares neg, sputum cx 05/12 pending", "Micro: BCx 06/12 neg"], c)
ok("m1_other_numbering_forms_and_on_line_not_counted", "WA WARN B2" not in o and "B2: 7 lines" not in o and "WA OK" in o, o)
o, on, c = b2_card([], "08.12.2026", ["60M", "1. Fever", "Repeat CSF PCR, as in Micro: above", "CSF PCR HSV neg"])
ok("m2_never_doubled", c[1:] == ["60M", "1. Fever", "On: none", "Repeat CSF PCR, as in Micro: above", "Micro: CSF PCR HSV neg"], c)
o, on, c = b2_card([], "08.12.2026", ["60M", "1. Fever", "2.5 L positive balance", "Plan: watch"])
ok("m2_a_decimal_is_not_an_issue_number", c[1:4] == ["60M", "1. Fever", "On: none"], c)
o, _on, _c = b2_card([], "08.12.2026", ["60M", "1. a", "2. b", "3. c", "4. d", "5. e", "6. f"])
ok("m2_seven_real_lines_still_an_error", "WA ERROR B2: 7 lines, max 6 under the header" in o, o)
open(P("synth.py"), "w").write("SYNTH = %r\nWA = %r\n" % (SYNTH, WA))

# Chris 10.12.2026: the antibiotics line is On:, the pressor / oxygen support line is Support:; a hand-written On: line
# that is not antibiotics only is never deleted
MERO = ["Mero IV q8h 04/12-"]
o, on, c = b2_card(MERO, "08.12.2026", ["60M", "1. Septic shock", "On: NE since 06/12, HFNC 40 L", "Plan: watch"])
ok("s1_support_on_line_becomes_support", c[1:] == ["60M", "1. Septic shock", "On: Mero q8h 04/12-", "Support: NE since 06/12, HFNC 40 L",
                                                   "Plan: watch"]
   and "WA WARN B2: hand-written On: line kept as Support: (On: is the antibiotics line): On: NE since 06/12, HFNC 40 L" in o
   and "WA OK" in o, (c, o))
o, on, c = b2_card(MERO, "08.12.2026", ["60M", "1. Septic shock", "Support: NE since 06/12, NC 2 L, BCx team aware", "Plan: watch"])
ok("s1_support_line_kept_as_written_no_micro", c[1:] == ["60M", "1. Septic shock", "On: Mero q8h 04/12-",
                                                         "Support: NE since 06/12, NC 2 L, BCx team aware", "Plan: watch"]
   and "WA WARN B2" not in o, (c, o))
o, on, c = b2_card(MERO, "08.12.2026", ["60M", "1. Septic shock", "on: Mero, NE since 06/12", "Plan: watch"])
ok("s1_mixed_on_line_split", c[1:] == ["60M", "1. Septic shock", "On: Mero q8h 04/12-", "Support: NE since 06/12", "Plan: watch"]
   and "WA WARN B2: hand-written On: line split, its support part kept as Support:" in o, (c, o))
o, on, c = b2_card(MERO, "08.12.2026", ["60M", "1. Septic shock", "Support: NE, RA", "On: NE, RA", "Plan: watch"])
ok("s1_duplicate_support_resolved", c[1:] == ["60M", "1. Septic shock", "On: Mero q8h 04/12-", "Support: NE, RA", "Plan: watch"]
   and "WA WARN B2: hand-written On: line: its support part is already on Support:, dropped: On: NE, RA" in o, (c, o))
o, on, c = b2_card(MERO, "08.12.2026", ["60M", "1. Septic shock", "On: hydrocortisone since 06/12", "Plan: watch"])
ok("s1_unrecognised_on_line_kept_without_label", c[1:] == ["60M", "1. Septic shock", "On: Mero q8h 04/12-", "hydrocortisone since 06/12",
                                                           "Plan: watch"]
   and "WA WARN B2: hand-written On: line: not an antibiotic or support, kept on its own line: On: hydrocortisone since 06/12" in o
   and "WA OK" in o, (c, o))
# round 2 review (10.12.2026)
o, on, c = b2_card(MERO, "08.12.2026", ["60M", "1. Septic shock", "On abx: Mero, NE since 06/12", "Plan: watch"])
ok("r2_on_abx_line_keeps_its_support_part", c[1:] == ["60M", "1. Septic shock", "On: Mero q8h 04/12-", "Support: NE since 06/12", "Plan: watch"]
   and "WA WARN B2: hand-written On: line split, its support part kept as Support:" in o, (c, o))
# round 3 review (10.12.2026)
for line, keep in (("On abx: hydrocortisone", "hydrocortisone"), ("On abx: Mero, hydrocortisone", "hydrocortisone"),
                   ("On abx: Mero; stress-dose steroids", "stress-dose steroids"), ("Abx: Mero, hydrocortisone", "hydrocortisone"),
                   ("Antibiotics: Mero, NE", "Support: NE")):
    o, on, c = b2_card(MERO, "08.12.2026", ["60M", "1. Septic shock", line, "Plan: watch"])
    ok("r3_unknown_part_of_an_abx_label_kept: " + line, c[1:] == ["60M", "1. Septic shock", "On: Mero q8h 04/12-", keep, "Plan: watch"]
       and "WA WARN B2: hand-written On: line" in o, (c, o))
o, on, c = b2_card(MERO, "08.12.2026", ["60M", "1. Septic shock", "2. AKI", "3. Delirium", "On: Mero, NE, hydrocortisone",
                                         "Plan: watch"])
ok("r3_split_on_line_counts_once", "WA ERROR" not in o and c[1:] == ["60M", "1. Septic shock", "2. AKI", "3. Delirium",
                                                                     "On: Mero q8h 04/12-", "Support: NE", "hydrocortisone", "Plan: watch"], (c, o))
o, on, c = b2_card(MERO, "08.12.2026", ["60M", "1. a", "2. b", "3. c", "4. d", "5. e", "On: Mero, NE, hydrocortisone"])
ok("r3_split_on_line_still_counts", "WA ERROR B2: 7 lines, max 6 under the header" in o, o)
o, on, c = b2_card(MERO, "08.12.2026", ["60M", "Septic shock, BCx 04/12 E. coli", "Mero IV 04/12-", "Repeat BCx 06/12 pending", "Plan: watch"])
ok("r3_unnumbered_infection_line_no_micro_story_dropped", c[1:] == ["60M", "On: Mero q8h 04/12-", "Septic shock, BCx 04/12 E. coli",
                                                                     "Micro: Repeat BCx 06/12 pending", "Plan: watch"]
   and "WA WARN no numbered issue line on 2 card(s) (B2, D4)" in o and "WA WARN drug story line dropped on 1 card(s) (B2)" in o, (c, o))
o, on, c = b2_card(MERO, "08.12.2026", ["60M", "1. Septic shock", "Mero 04/12- then Vanco 05/12-", "Mero 04/12-, afebrile since 06/12",
                                         "Plan: watch"])
ok("r3_story_line_with_more_kept", c[1:] == ["60M", "1. Septic shock", "On: Mero q8h 04/12-", "Mero 04/12- then Vanco 05/12-",
                                             "Mero 04/12-, afebrile since 06/12", "Plan: watch"] and "drug story line dropped" not in o, (c, o))
o, on, c = b2_card(MERO, "08.12.2026", ["60M", "1. Adrenal crisis", "On: hydrocortisone for adrenal insufficiency", "Plan: watch"])
ok("r3_adrenal_is_not_support", "hydrocortisone for adrenal insufficiency" in c and not any(x.startswith("Support:") for x in c), c)
o, on, c = b2_card(MERO, "08.12.2026", ["60M", "1. Septic shock", "On: NE + vaso, Mero", "Plan: watch"])
ok("r3_vaso_is_support", c[1:] == ["60M", "1. Septic shock", "On: Mero q8h 04/12-", "Support: NE, vaso", "Plan: watch"], (c, o))
o, on, c = b2_card(MERO, "08.12.2026", ["60M", "1. Septic shock", "Support: NE 0.1", "On: NE, Mero", "On: HFNC, Mero", "Plan: watch"])
ok("r3_support_merged_by_token_set", c[1:] == ["60M", "1. Septic shock", "Support: NE 0.1, HFNC", "On: Mero q8h 04/12-", "Plan: watch"]
   and "already on Support:" in o and "merged into the Support: line" in o, (c, o))
o, on, c = b2_card([], "08.12.2026", ["60M", "1. Fever", "Micro- organism count high", "MRSA neg 05/12", "Plan: watch"])
ok("r3_micro_dash_space_and_mrsa", c[1:] == ["60M", "1. Fever", "On: none", "Micro- organism count high", "Micro: MRSA neg 05/12",
                                             "Plan: watch"], c)
o, on, c = b2_card(MERO, "08.12.2026", ["60M", "1. Septic shock", "On: Mero, hydrocortisone", "Plan: watch"])
ok("r2_mixed_antibiotic_and_other_one_on_line", c[1:] == ["60M", "1. Septic shock", "On: Mero q8h 04/12-", "hydrocortisone", "Plan: watch"]
   and sum(1 for x in c if x.startswith("On:")) == 1 and "kept on its own line: On: Mero, hydrocortisone" in o, (c, o))
o, on, c = b2_card([], "08.12.2026", ["60M", "1. Fever", "Micro organism grew on plate", "Microbiology team to call back",
                                       "Micro 06/12 BCx neg", "Plan: watch"])
ok("r2_bare_micro_only_before_a_culture_word", c[1:] == ["60M", "1. Fever", "On: none", "Micro organism grew on plate",
                                                         "Microbiology team to call back", "Micro: 06/12 BCx neg", "Plan: watch"], c)
ok("r2_start_eleven_months_ago_struck", b2_card(["Mero IV q8h 01/02-10/02"], "05.01.2027")[1] == "On: ~Mero q8h 01/02-10/02~")
ok("r2_duplicate_course_shown_once", b2_card(["Mero IV q8h 01/12-", "Mero IV q8h 01/12-"], "08.12.2026")[1] == "On: Mero q8h 01/12-")
o, on, c = b2_card(MERO, "08.12.2026", ["60M", "1. Septic shock", "On: meropenem since 04/12", "Plan: watch"])
ok("s1_antibiotic_on_line_replaced_silently", c[1:] == ["60M", "1. Septic shock", "On: Mero q8h 04/12-", "Plan: watch"]
   and "WA WARN B2" not in o, (c, o))
o, on, c = b2_card(MERO, "08.12.2026", ["60M", "1. Septic shock", "On: none", "Plan: watch"])
ok("s1_on_none_replaced", c[1:] == ["60M", "1. Septic shock", "On: Mero q8h 04/12-", "Plan: watch"] and "WA WARN B2" not in o, (c, o))
o, on, c = b2_card(MERO, "08.12.2026", ["60M", "1. Septic shock", "On: mero 04/12-, vanco 01/12-", "Plan: watch"])
ok("s1_drug_not_in_synth_replaced_and_warned", c[1:] == ["60M", "1. Septic shock", "On: Mero q8h 04/12-", "Plan: watch"]
   and "WA WARN B2: hand-written On: line names vanco, not a course of the synth; replaced by the rendered line" in o, (c, o))
o, on, c = b2_card(["Levo PO OD 04/12-"], "08.12.2026", ["60M", "1. CAP", "On: levo", "Plan: watch"])
ok("s1_levo_course_is_an_antibiotic", c[1:] == ["60M", "1. CAP", "On: Levo PO OD 04/12-", "Plan: watch"] and "WA WARN B2" not in o, (c, o))
o, on, c = b2_card(MERO, "08.12.2026", ["60M", "1. Septic shock", "On: levo since 06/12", "Plan: watch"])
ok("s1_levo_without_a_course_is_support", "Support: levo since 06/12" in c, c)
o, on, c = b2_card(["Levo PO OD 04/12-"], "08.12.2026", ["60M", "1. CAP", "On: Levophed since 06/12", "Plan: watch"])
ok("s1_levophed_is_support_even_with_a_levo_course", "Support: Levophed since 06/12" in c, c)
o, _on, _c = b2_card(MERO, "08.12.2026", ["60M", "1. a", "2. b", "3. c", "4. d", "5. e", "On: NE"])
ok("s1_converted_support_line_counts", "WA ERROR B2: 7 lines, max 6 under the header" in o, o)
o, _on, _c = b2_card(MERO, "08.12.2026", ["60M", "1. a", "2. b", "3. c", "4. d", "5. e", "On: Mero"])
ok("s1_replaced_antibiotic_line_does_not_count", "WA ERROR" not in o and "WA OK" in o, o)

# segments in any order; an end that cannot be read is never struck and never silent
ok("o1_out_of_order_open_segment_runs", b2_card(["Mero IV q8h 08/12-, 01/12-04/12", "Vanco IV q12h 03/12-"], "10.12.2026")[1]
   == "On: Mero q8h 08/12-, 01/12-04/12; Vanco q12h 03/12-")
ok("o1_out_of_order_closed_by_latest_end", b2_card(["Mero IV q8h 05/12-07/12, 01/12-03/12"], "10.12.2026")[1]
   == "On: ~Mero q8h 05/12-07/12, 01/12-03/12~"
   and b2_card(["Mero IV q8h 05/12-12/12, 01/12-03/12"], "10.12.2026")[1] == "On: Mero q8h 05/12-12/12, 01/12-03/12")
o, on, _c = b2_card(["Mero IV q8h 20/02-29/02"], "10.03.2027")
ok("f1_29_02_in_a_year_without_it_not_struck_warned", on == "On: Mero q8h 20/02-29/02"
   and "WA WARN B2: course end date not readable, shown plain (check the dates): Mero IV q8h 20/02-29/02" in o, (on, o))
ok("f1_29_02_in_a_leap_year_reads", b2_card(["Mero IV q8h 20/02-29/02"], "10.03.2028")[1] == "On: ~Mero q8h 20/02-29/02~")
o, on, _c = b2_card(["Mero IV q8h 01/06-02/01"], "05.01.2027")
ok("f1_wrap_beyond_half_a_year_not_struck_warned", on == "On: Mero q8h 01/06-02/01" and "course end date not readable" in o, (on, o))

# Micro: edge cases
o, on, c = b2_card([], "08.12.2026", ["60M", "1. Fever", "Microbiology: BCx 06/12 neg", "Micro-BCx 07/12 pending",
                                       "micro-organism count high", "Micro", "Plan: BCx again"])
ok("m3_micro_edge_cases", c[1:] == ["60M", "1. Fever", "On: none", "Micro: BCx 06/12 neg", "Micro: BCx 07/12 pending",
                                    "micro-organism count high", "Micro", "Plan: BCx again"], c)
open(P("synth.py"), "w").write("SYNTH = %r\nWA = %r\n" % (SYNTH, WA))

# ======================================================================= D1 against the code before the change (pinned)
ref = pinned_tree.BEFORE_WA_FORMAT
MAIN = pinned_tree.extract(_REPO, ref, os.path.join(W, "main_tree"), paths=())
if MAIN:
    def outputs(d):
        res = {}
        for root, dirs, fs in os.walk(d):
            dirs[:] = [x for x in dirs if x != "stage_logs"]
            for f in fs:
                res[os.path.relpath(os.path.join(root, f), d)] = open(os.path.join(root, f), "rb").read()
        return res
    res = {}
    for who, tk in (("main1", MAIN), ("main2", MAIN), ("branch", I)):
        d = os.path.join(W, "build_%s" % who)
        shutil.copytree(STAGE, d)
        r = subprocess.run([PY, os.path.join(tk, "run.py"), "build", "--date", "2026-09-07", "--long-date", "07 September 2026",
                            "--work", d], capture_output=True, text=True)
        res[who] = (r.returncode, outputs(d), r.stdout + r.stderr)
    m1, m2, b = res["main1"], res["main2"], res["branch"]
    noisy = {k for k in set(m1[1]) | set(m2[1]) if m1[1].get(k) != m2[1].get(k)}
    diffb = sorted(k for k in set(m1[1]) | set(b[1]) if k not in noisy and m1[1].get(k) != b[1].get(k))
    print("DIFF vs %s (build): %d files compared, %d time-stamped files left out, %d differences: %s"
          % (ref[:7], len(set(m1[1]) - noisy), len(noisy), len(diffb), diffb))
    ok("d1_build_only_the_wa_handout_changes", m1[0] == b[0] == 0 and diffb == ["out/wa_handout.txt"], (diffb, b[2][-500:]))
    mw = m1[1]["out/wa_handout.txt"].decode().splitlines()
    bw = b[1]["out/wa_handout.txt"].decode().splitlines()
    gone = [l for l in mw if l not in bw]
    new = [l for l in bw if l not in mw]
    strip = lambda L: [l[7:] if l.startswith("Micro: ") and l[7:] in mw else l for l in L if not l.startswith(("On:", "Support:"))]
    ok("d1_wa_changes_are_on_and_micro_lines", strip(bw) == [l for l in mw if not l.startswith(("On:", "Support:"))]
       and all(l.startswith("On:") for l in gone) and all(l.startswith(("On: ", "Micro: ", "Support: ")) for l in new), (gone, new))
    ok("d1_wa_warn_in_the_build_note", "wa_handout: WA WARN " in b[2] and "STAGE OK: build" in b[2], b[2][-800:])
    ok("d1_recap_unchanged", m1[1]["out/recap_email.txt"] == b[1]["out/recap_email.txt"]
       and m1[1]["out/recap_email.html"] == b[1]["out/recap_email.html"])
else:
    print(pinned_tree.skip_note(ref, "d1"))

print("WA FORMAT TESTS OK")
