#!/usr/bin/env python3
"""WhatsApp Handout card format (Chris 08.12.2026): numbered issues, an "On:" line of every antimicrobial course with
finished courses struck through, "Micro:" on culture lines. WhatsApp Handout only; the Recap is unchanged.
Synthetic data only.

Usage: test_wa_format.py <toolkit idp/idp dir> <workdir> <stage dir of test_stages.py>
Prints "CHECK <name> OK" per check; exit 1 on the first failure; "WA FORMAT TESTS OK" at the end.

  W1  finished and running courses (a course whose last segment ended before today struck through "~...~", every
      other one plain whatever its note says, a restart included; start order, unknown start last, route unless IV,
      PR included, frequency, no note, no AS-only "~"), a hand-written "on abx:" line replaced in place
  W2  no course ("On: none"), many issues (each its own On: line), no numbered issue (WA WARN, never an
      error), a culture line gets "Micro: " ("cx team" does not), "micro:" in any case is kept, "Micro BCx" gets the colon
  I1  to I14 (Chris 14.12.2026, each numbered issue carries its own antibiotics; mapping gate of the PR 68 review): on
      a card of two or more numbered lines that line up with the synth issues an issue with courses gets its own On:
      line right under it, one without none; a course listed under two issues shown under each; abx_other alone on the
      On: line after the last issue; with issue lines, on "Also on:" after the last issue's own line, not repeated when
      an issue shows it; no numbered issue, one numbered issue or a one-issue card: the single line; struck courses per
      issue; a hand-written On:/Abx:/Also on: line kept, with the collision WA WARN under an issue; a Support: relabel
      under an issue; two lines swapped, an equal count with a substituted issue, a count difference and a tie: the
      single line, labelled "All abx:", one aggregated WA WARN for the run (one numbered line: only with two or more
      issues with a course); the two wrong mappings of the second review rejected (strict row and column dominance);
      the word rules pinned (drug stems, 4 letter prefixes); more than 7 lines fail closed; a shared dx word broken by
      other words stays mapped; rendered
      lines never count toward the 6; the markup rule on each line; validate_synth's advisory WARN
  Y1  (second review) an end date is read against its own segment start: ends 32, 60 and 120 days ahead run; year wrap
      28/12-02/01 struck on 05/01, plain on 02/01; an end today plain, yesterday struck
  M1  'Micro:' only on whole culture words (not blood, urine, stool), never doubled (a line holding 'Micro:' anywhere is
      left as is), 'MICRO - BCx' gets the colon form; '1) x' and '1.x' are numbered lines, '2.5 L' is not; a hand
      written On: line does not count toward the 6 line limit
  P1  (round 5 review, pass-through) a hand-written line (On:, On abx, Abx:, Antibiotics:) stays exactly as written, in
      place, with a WA WARN next to the rendered On: line; one mixing antibiotics and support is warned
  P2  an "On:" line of support words alone gets the label "Support:" (the only change); not "On abx:", not a bare levo;
      two Support: lines are warned; a Support: line is kept as written, never Micro:
  P3  no drug story line is ever dropped
  P4  line count: every synth line once, hand-written lines included
  A5  unnumbered cards: On: after the infection line, one aggregated WA WARN; "1- x" is numbered; Micro: on screens
      and MRSA, not on "Micro- organism"; an unreadable or unparsed course gets a WA WARN
  M3  Micro: edge cases: "Microbiology:" and "Micro-BCx" take the colon form; "micro-organism" and a bare "Micro" do not
  Z1  per-card multiset zero loss over random cards of hand-written and synth fragments (fixed seeds, the regression
      seeds of the round 4 review included): every content word of the old card at least as often on the new one, every
      hand-written line exact (or only relabelled On: -> Support:), only rendered On: lines added (one or more, some
      cards with two issues), every course of the single line of before on one of them
  Z2  a change segment "[route ]freq dates" (PR 56) is read
  D1  against the code before the change (commit pinned in tests/pinned_tree.py), on the stage with one card given a
      hand-written antibiotics line, a support-only On: line, a hand-written Micro: culture line and a drug story line
      with a stop: run.py build gives the
      same files except out/wa_handout.txt, whose changes are the rendered On: lines, the Support: label and Micro:
      prefixes only (pinned_tree.wa_without_card_format); no content word lost on any card; the Recap is byte identical
  D2  against main before each issue's own On: line (pinned_tree.BEFORE_WA_ON_PER_ISSUE), the stage with numbered WA
      cards: only out/wa_handout.txt differs, only in rendered On: lines, every course of each card still shown; the
      Recap is byte identical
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
    "A1": ["70F, DM2, CKD 3", "1. UTI, E. coli ESBL", "on abx: Mero IV q8h 04/12-", "BCx 04/12 neg, UCx 01/12 ESBL",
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
# one numbered issue: the single On: line of every course (PR 68 review)
ok("w1_on_line_finished_struck_running_plain", a1[3] == "On: Bactrim PO TIW 20/11-; ~Ceftriax OD 01/12-04/12~; "
   "~Metro PR TID 01/12-04/12~; Amik OD 01/12-03/12, 05/12-; ~Vanco x1 02/12~; Fluco PO OD 03/12-06/12, 08/12-; Mero q8h 04/12-; "
   "Cipro PO BID 05/12-; Teico q12h 06/12-; Tige q12h ?-", a1)
ok("w1_note_never_strikes_an_open_course", "~Cipro" not in a1[3] and "~Teico" not in a1[3] and "~Amik" not in a1[3], a1[3])
ok("w1_hand_written_line_passes_through", a1[:5] == ["401 Alpha Example One CH", "70F, DM2, CKD 3", "1. UTI, E. coli ESBL", a1[3],
                                                    "on abx: Mero IV q8h 04/12-"]
   and "WA WARN A1: hand-written antibiotics line kept as written next to the rendered On: line" in o, (a1, o))
ok("w2_culture_line_gets_micro", "Micro: BCx 04/12 neg, UCx 01/12 ESBL" in a1 and "Afebrile since 05/12, seen by the cx team" in a1, a1)
b2 = card(txt, "402").splitlines()
ok("w2_no_course_and_micro_kept", b2 == ["402 Bravo Example Two CH", "60M, no immunosuppression", "1. Fever, no source yet", "On: none",
                                       "micro: BCx 06/12 pending", "Plan: watch"], b2)
c3 = card(txt, "403").splitlines()
ok("w2_many_issues_each_its_own_on_line", c3[2:9] == ["1. CAP", "On: Piptazo q6h 01/12-", "2. CLABSI, MRSA", "On: Dapto OD 03/12-",
                                                     "3. Candidemia", "On: Caspo OD 05/12-", "Plan: TEE"], c3)
d4 = card(txt, "404").splitlines()
ok("w2_no_numbered_issue_warns", d4[1:4] == ["45F, healthy", "Cellulitis left leg", "On: Cefazolin q8h 07/12-"]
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
LINES = ["60M, no immunosuppression", "1) Fever, no source yet", "2.Line infection", "no blood products, stool soft, urine output ok",
         "MRSA nares neg, sputum cx 05/12 pending", "MICRO - BCx 06/12 neg"]
o, on, c = b2_card([], "08.12.2026", LINES)
ok("m1_micro_only_on_real_culture_words", c[1:] == ["60M, no immunosuppression", "1) Fever, no source yet", "2.Line infection", "On: none",
                                                    "no blood products, stool soft, urine output ok",
                                                    "Micro: MRSA nares neg, sputum cx 05/12 pending", "Micro: BCx 06/12 neg"], c)
ok("m1_other_numbering_forms", "WA WARN no numbered issue line on 1 card(s) (D4)" in o and "WA ERROR" not in o, o)
o, on, c = b2_card([], "08.12.2026", ["60M", "1. Fever", "Repeat CSF PCR, as in Micro: above", "CSF PCR HSV neg"])
ok("m2_never_doubled", c[1:] == ["60M", "1. Fever", "On: none", "Repeat CSF PCR, as in Micro: above", "Micro: CSF PCR HSV neg"], c)
o, on, c = b2_card([], "08.12.2026", ["60M", "1. Fever", "2.5 L positive balance", "Plan: watch"])
ok("m2_a_decimal_is_not_an_issue_number", c[1:4] == ["60M", "1. Fever", "On: none"], c)
o, _on, _c = b2_card([], "08.12.2026", ["60M", "1. a", "2. b", "3. c", "4. d", "5. e", "6. f"])
ok("m2_seven_real_lines_still_an_error", "WA ERROR B2: 7 lines, max 6 under the header" in o, o)
open(P("synth.py"), "w").write("SYNTH = %r\nWA = %r\n" % (SYNTH, WA))

# Chris 10.12.2026: the antibiotics line is On:, the pressor / oxygen support line is Support:. Round 5 review: a
# hand-written line (On:, On abx, Abx:, Antibiotics:, Support:) passes through exactly as written, in place; the one
# change is the label of an "On:" line made of support words alone, "On:" -> "Support:"
MERO = ["Mero IV q8h 04/12-"]
HAND = "WA WARN B2: hand-written antibiotics line kept as written next to the rendered On: line"
for line in ("On: Mero advised to stop 12/12", "On: no vanco (allergy)", "On abx day 5 of 7", "Abx: held for AKI", "On: Pip and tazo, NE",
             "Antibiotics: Ceftriax IV q6h 01/12-05/12", "On: Mero IV q8h 04/12-", "on: Levo", "On abx: Mero; stress-dose steroids"):
    o, on, c = b2_card(MERO, "08.12.2026", ["60M", "1. Septic shock", line, "Plan: watch"])
    ok("p1_passes_through_exactly: " + line, c[1:] == ["60M", "1. Septic shock", "On: Mero q8h 04/12-", line, "Plan: watch"]
       and HAND in o and "WA OK" in o, (c, o))
o, on, c = b2_card(MERO, "08.12.2026", ["60M", "1. Septic shock", "On: Pip and tazo, NE", "Plan: watch"])
ok("p1_mixed_line_warned", "hand-written line mixes antibiotics and support" in o, o)
for line, swapped in (("On: NE since 06/12, HFNC 40L", "Support: NE since 06/12, HFNC 40L"), ("on:  2L NC, NE 0.1", "Support:  2L NC, NE 0.1"),
                      ("On: norepi 0.1 + vaso", "Support: norepi 0.1 + vaso")):
    o, on, c = b2_card(MERO, "08.12.2026", ["60M", "1. Septic shock", line, "Plan: watch"])
    ok("p2_whole_support_label_swapped: " + line, c[1:] == ["60M", "1. Septic shock", "On: Mero q8h 04/12-", swapped, "Plan: watch"]
       and "labelled Support:" in o and HAND not in o, (c, o))
for line in ("On: levo since 06/12", "On abx: NE", "On: off pressors", "On: NE, Mero"):
    o, on, c = b2_card(MERO, "08.12.2026", ["60M", "1. Septic shock", line, "Plan: watch"])
    ok("p2_no_swap_unless_whole_support_after_on: " + line, line in c and "labelled Support:" not in o, (c, o))
o, on, c = b2_card(MERO, "08.12.2026", ["60M", "1. Septic shock", "Support: NE 0.1", "On: HFNC", "Plan: watch"])
ok("p2_two_support_lines_warned", c[1:] == ["60M", "1. Septic shock", "On: Mero q8h 04/12-", "Support: NE 0.1", "Support: HFNC", "Plan: watch"]
   and "two Support: lines on the card" in o, (c, o))
o, on, c = b2_card(MERO, "08.12.2026", ["60M", "1. Septic shock", "Support: NE since 06/12, NC 2 L, BCx team aware", "Plan: watch"])
ok("p2_support_line_kept_as_written_no_micro", "Support: NE since 06/12, NC 2 L, BCx team aware" in c and "WA WARN B2" not in o, (c, o))
STORY = ["Mero stopped 09/12", "Mero switched to Cefazolin", "Mero for 14 days", "Mero to 14/12", "Mero 01/12-", "Mero PO q8h"]
o, on, c = b2_card(MERO, "08.12.2026", ["60M", "1. Septic shock"] + STORY[:4])
ok("p3_no_drug_story_line_dropped", c[1:] == ["60M", "1. Septic shock", "On: Mero q8h 04/12-"] + STORY[:4], c)
ok("p4_hand_written_lines_count", "WA ERROR B2: 7 lines" in b2_card(MERO, "08.12.2026", ["60M", "1. a", "2. b", "3. c", "4. d", "5. e", "On: Mero"])[0])

# unnumbered cards, issue numbers, Micro:, grammar warnings
o, on, c = b2_card(MERO, "08.12.2026", ["60M", "Septic shock, BCx 04/12 E. coli", "Mero IV 04/12-", "Repeat BCx 06/12 pending", "Plan: watch"])
ok("a5_unnumbered_on_after_the_infection_line", c[1:] == ["60M", "Septic shock, BCx 04/12 E. coli", "On: Mero q8h 04/12-", "Mero IV 04/12-",
                                                          "Micro: Repeat BCx 06/12 pending", "Plan: watch"]
   and "WA WARN no numbered issue line on 2 card(s) (B2, D4)" in o, (c, o))
o, on, c = b2_card(MERO, "08.12.2026", ["60M", "Plan: watch"])
ok("a5_unnumbered_two_lines_on_before_plan", c[1:] == ["60M", "On: Mero q8h 04/12-", "Plan: watch"], c)
o, on, c = b2_card(MERO, "08.12.2026", ["60M", "1- Septic shock", "2- AKI", "Plan: watch"])
ok("a5_dash_issue_number", c[1:] == ["60M", "1- Septic shock", "2- AKI", "All abx: Mero q8h 04/12-", "Plan: watch"] and "WA WARN no numbered issue line on 1 card(s) (D4)" in o, (c, o))
o, on, c = b2_card([], "08.12.2026", ["60M", "1. Fever", "CRE rectal screen neg", "Micro- organism count high", "MRSA neg 05/12", "Plan: watch"])
ok("a5_micro_screens", c[1:] == ["60M", "1. Fever", "On: none", "Micro: CRE rectal screen neg", "Micro- organism count high",
                                 "Micro: MRSA neg 05/12", "Plan: watch"], c)
o, on, c = b2_card(["Mero IV q8h 29/02-", "Vanco IV twice 01/12-"], "08.12.2026")
ok("a5_unreadable_or_unparsed_course_warned", "course start date not readable (check the dates): Mero IV q8h 29/02-" in o
   and "course not in the abx grammar, shown as written (check it): Vanco IV twice 01/12-" in o, o)
o, on, c = b2_card([], "08.12.2026", ["60M", "1. Fever", "Micro organism grew on plate", "Microbiology team to call back",
                                       "Micro 06/12 BCx neg", "Plan: watch"])
ok("r2_bare_micro_only_before_a_culture_word", c[1:] == ["60M", "1. Fever", "On: none", "Micro organism grew on plate",
                                                         "Microbiology team to call back", "Micro: 06/12 BCx neg", "Plan: watch"], c)
ok("r2_start_eleven_months_ago_struck", b2_card(["Mero IV q8h 01/02-10/02"], "05.01.2027")[1] == "On: ~Mero q8h 01/02-10/02~")
ok("r2_under_24h_course_still_on_the_on_line",   # PR 57 hides it from a new patient's Recap; WA On: lists it (open point for Chris)
   b2_card(["Mero IV x1 x1 05/12", "Vanco IV q12h 06/12-"], "08.12.2026")[1] == "On: ~Mero x1 05/12~; Vanco q12h 06/12-")
ok("r2_duplicate_course_shown_once", b2_card(["Mero IV q8h 01/12-", "Mero IV q8h 01/12-"], "08.12.2026")[1] == "On: Mero q8h 01/12-")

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
ok("m3_micro_edge_cases", c[1:] == ["60M", "1. Fever", "On: none", "Microbiology: BCx 06/12 neg", "Micro: BCx 07/12 pending",
                                    "micro-organism count high", "Micro", "Plan: BCx again"], c)
open(P("synth.py"), "w").write("SYNTH = %r\nWA = %r\n" % (SYNTH, WA))

# ======================================================================= I each numbered issue carries its own On: line (Chris 14.12.2026)
def b2_issues(issues, abx_other, wa_b2, day="08.12.2026"):
    """Render with B2's issues ([(dx name, abx lines)]), abx_other and WA lines; returns (stdout, B2's card lines under the header)."""
    e = {"issues": [{"dx": "%s (01/12) | x | -" % dx, "abx": a} for dx, a in issues], "abx_other": abx_other}
    open(P("synth.py"), "w").write("SYNTH = %r\nWA = %r\n" % (dict(SYNTH, B2=e), dict(WA, B2=wa_b2)))
    rc, o, txt = wa(day)
    return o, card(txt, "402").splitlines()[1:]


MERO_I, DAPTO_I, BACT = ["Mero IV q8h 04/12-"], ["Dapto IV OD 05/12-"], ["Bactrim PO TIW 20/11- (proph)"]
o, c = b2_issues([("Septic shock", MERO_I), ("AKI", [])], [], ["60M", "1. Septic shock", "2. AKI", "Plan: watch"])
ok("i1_issue_with_and_without_abx", c == ["60M", "1. Septic shock", "On: Mero q8h 04/12-", "2. AKI", "Plan: watch"]
   and "WA WARN B2" not in o and "single On: line" not in o, (c, o))
o, c = b2_issues([("Septic shock", ["Vanco IV q12h 03/12-", "Mero IV q8h 04/12-"]), ("Line infection", ["Vanco IV q12h 03/12-"])], [],
                 ["60M", "1. Septic shock", "2. Line infection", "Plan: watch"])
ok("i2_shared_course_under_each_issue", c == ["60M", "1. Septic shock", "On: Vanco q12h 03/12-; Mero q8h 04/12-", "2. Line infection",
                                              "On: Vanco q12h 03/12-", "Plan: watch"] and "WA WARN B2" not in o, (c, o))
o, c = b2_issues([("Fever", []), ("AKI", [])], BACT + ["Fluco PO OD 01/12-03/12"], ["60M", "1. Fever", "2. AKI", "Plan: watch"])
ok("i3_abx_other_only_all_abx_line_after_the_last_issue", c == ["60M", "1. Fever", "2. AKI", "All abx: Bactrim PO TIW 20/11-; ~Fluco PO OD 01/12-03/12~",
                                                               "Plan: watch"] and "single On: line" not in o, (c, o))
o, c = b2_issues([("Septic shock", MERO_I), ("CLABSI", DAPTO_I)], BACT, ["60M", "1. Septic shock", "Micro: BCx 04/12 E. coli", "2. CLABSI",
                                                                         "Plan: watch"])
ok("i4_also_on_last_after_the_last_issues_own_line", c == ["60M", "1. Septic shock", "On: Mero q8h 04/12-", "Micro: BCx 04/12 E. coli",
                                                           "2. CLABSI", "On: Dapto OD 05/12-", "Also on: Bactrim PO TIW 20/11-", "Plan: watch"], c)
o, c = b2_issues([("Septic shock", MERO_I), ("AKI", [])], BACT + MERO_I, ["60M", "1. Septic shock", "2. AKI", "Plan: watch"])
ok("i4_last_issue_without_course_also_on_not_repeated", c == ["60M", "1. Septic shock", "On: Mero q8h 04/12-", "2. AKI",
                                                              "Also on: Bactrim PO TIW 20/11-", "Plan: watch"], c)
o, c = b2_issues([("Septic shock", MERO_I), ("CLABSI", DAPTO_I)], ["Bactrim PO TIW 20/11-"], ["60M", "Septic shock", "Plan: watch"])
ok("i5_no_numbered_issue_single_line_as_before", c == ["60M", "Septic shock", "On: Bactrim PO TIW 20/11-; Mero q8h 04/12-; Dapto OD 05/12-",
                                                       "Plan: watch"] and "no numbered issue line on 2 card(s) (B2, D4)" in o, (c, o))
o, c = b2_issues([("UTI", ["Ceftriax IV OD 01/12-04/12", "Mero IV q8h 04/12-"]), ("Line infection", ["Vanco IV x1 x1 02/12"])],
                 ["Metro PR TID 01/12-04/12"], ["60M", "1. UTI", "2. Line infection", "Plan: watch"])
ok("i6_struck_courses_per_issue", c == ["60M", "1. UTI", "On: ~Ceftriax OD 01/12-04/12~; Mero q8h 04/12-", "2. Line infection",
                                        "On: ~Vanco x1 02/12~", "Also on: ~Metro PR TID 01/12-04/12~", "Plan: watch"], c)
ok("i6_course_ending_today_plain_under_its_issue",
   b2_issues([("UTI", ["Mero IV q8h 01/12-07/12"]), ("AKI", [])], [], ["60M", "1. UTI", "2. AKI"], "07.12.2026")[1][2] == "On: Mero q8h 01/12-07/12"
   and b2_issues([("UTI", ["Mero IV q8h 01/12-07/12"]), ("AKI", [])], [], ["60M", "1. UTI", "2. AKI"], "08.12.2026")[1][2]
   == "On: ~Mero q8h 01/12-07/12~")
o, c = b2_issues([("Septic shock", MERO_I), ("CLABSI", DAPTO_I)], [], ["60M", "1. Septic shock", "On: Mero advised to stop 12/12",
                                                                     "2. CLABSI", "Abx: Dapto held for CK", "Plan: watch"])
ok("i7_hand_written_line_under_an_issue_kept_and_warned",
   c == ["60M", "1. Septic shock", "On: Mero q8h 04/12-", "On: Mero advised to stop 12/12", "2. CLABSI", "On: Dapto OD 05/12-",
         "Abx: Dapto held for CK", "Plan: watch"]
   and "WA WARN B2: issue 1: its own On: line goes right under it, above the hand-written antibiotics line kept as written "
       "there (drop it from the synthesis): On: Mero advised to stop 12/12" in o
   and "WA WARN B2: issue 2: its own On: line" in o and HAND in o and "WA OK" in o, (c, o))
o, c = b2_issues([("Septic shock", MERO_I), ("AKI", [])], [], ["60M", "1. Septic shock", "2. AKI", "On: Mero to stop 12/12", "Plan: watch"])
ok("i7_hand_written_line_under_an_issue_without_course", c == ["60M", "1. Septic shock", "On: Mero q8h 04/12-", "2. AKI",
                                                               "On: Mero to stop 12/12", "Plan: watch"]
   and HAND in o and "B2: issue 2: its own On: line" not in o, (c, o))
o, c = b2_issues([("Septic shock", MERO_I), ("AKI", [])], BACT, ["60M", "1. Septic shock", "2. AKI", "Also on: Bactrim PO TIW 20/11-", "Plan: watch"])
ok("i7_hand_written_also_on_line_passes_through", c == ["60M", "1. Septic shock", "On: Mero q8h 04/12-", "2. AKI",
                                                        "Also on: Bactrim PO TIW 20/11-", "Also on: Bactrim PO TIW 20/11-", "Plan: watch"]
   and HAND in o, (c, o))
o, c = b2_issues([("Septic shock", MERO_I), ("AKI", [])], [], ["60M", "1. Septic shock", "On: NE since 06/12, HFNC 40L", "2. AKI", "Plan: watch"])
ok("i8_support_relabel_under_an_issue", c == ["60M", "1. Septic shock", "On: Mero q8h 04/12-", "Support: NE since 06/12, HFNC 40L",
                                              "2. AKI", "Plan: watch"]
   and "labelled Support:" in o and "B2: issue 1: its own On: line" not in o and HAND not in o, (c, o))

# the mapping gate (PR 68 review): only lines that line up with the synth issues get their own On: lines
SINGLE = "On: Bactrim PO TIW 20/11-; Mero q8h 04/12-; Dapto OD 05/12-"
ALL = "All abx: " + SINGLE[4:]   # second review: an unmapped numbered card's single line never reads as one issue's own
o, c = b2_issues([("Septic shock", MERO_I), ("CLABSI", DAPTO_I)], BACT, ["60M", "1. Septic shock", "Plan: watch"])
ok("i9_one_numbered_line_two_issues_with_courses_all_abx_warned", c == ["60M", "1. Septic shock", ALL, "Plan: watch"]
   and "WA WARN single On: line on 1 card(s) (B2: 1 numbered line, 2 synth issues)" in o, (c, o))
o, c = b2_issues([("Septic shock", MERO_I + DAPTO_I)], BACT, ["60M", "1. Septic shock", "Plan: watch"])
ok("i9_one_issue_card_keeps_the_on_line_quiet", c == ["60M", "1. Septic shock", SINGLE, "Plan: watch"] and "WA WARN B2" not in o
   and "single On: line" not in o, (c, o))
o, c = b2_issues([("Septic shock", MERO_I + DAPTO_I), ("AKI", [])], BACT, ["60M", "1. Septic shock", "Plan: watch"])
ok("i9_one_numbered_line_one_issue_with_courses_quiet", c == ["60M", "1. Septic shock", SINGLE, "Plan: watch"]
   and "single On: line" not in o, (c, o))
o, c = b2_issues([("Septic shock", MERO_I), ("CLABSI", DAPTO_I)], BACT, ["60M", "1. CLABSI", "2. Septic shock", "Plan: watch"])
ok("i10_two_lines_swapped_single_line_warned", c == ["60M", "1. CLABSI", "2. Septic shock", ALL, "Plan: watch"]
   and "WA WARN single On: line on 1 card(s) (B2: numbered line 1 shares no word with synth issue 1)" in o, (c, o))
o, c = b2_issues([("Septic shock", MERO_I), ("CLABSI", DAPTO_I)], BACT, ["60M", "1. Septic shock", "2. Pneumonia", "Plan: watch"])
ok("i10_equal_count_substituted_issue_single_line", c == ["60M", "1. Septic shock", "2. Pneumonia", ALL, "Plan: watch"]
   and "(B2: numbered line 2 shares no word with synth issue 2)" in o, (c, o))
o, c = b2_issues([("Septic shock", MERO_I), ("CLABSI", DAPTO_I)], BACT, ["60M", "1. Septic shock", "2. CLABSI", "3. AKI", "Plan: watch"])
ok("i10_count_differs_single_line_warned", c == ["60M", "1. Septic shock", "2. CLABSI", "3. AKI", ALL, "Plan: watch"]
   and "(B2: 3 numbered lines, 2 synth issues)" in o and "renumber" not in o and "number the" not in o, (c, o))
o, c = b2_issues([("Bacteremia", MERO_I), ("Bacteremia", DAPTO_I)], [], ["60M", "1. Bacteremia", "2. Bacteremia", "Plan: watch"])
ok("i11_tie_single_line_warned", c[3] == "All abx: Mero q8h 04/12-; Dapto OD 05/12-" and "(B2: numbered line 2 reads as synth issue 1)" in o, (c, o))
o, c = b2_issues([("Kp bacteremia", MERO_I), ("Bacteremia line related", DAPTO_I)], [],
                 ["60M", "1. Kp bacteremia", "2. Bacteremia, line related, dapto", "Plan: watch"])
ok("i11_shared_dx_word_broken_by_other_words_mapped", c == ["60M", "1. Kp bacteremia", "On: Mero q8h 04/12-", "2. Bacteremia, line related, dapto",
                                                            "On: Dapto OD 05/12-", "Plan: watch"] and "single On: line" not in o, (c, o))
# second review: wrong mappings that a total score alone let through (strict row and column dominance rejects them)
o, c = b2_issues([("Bacteremia", ["Vanco IV q12h 03/12-"]), ("Meningitis", ["Ceftriax IV q12h 03/12-"])], [],
                 ["60M", "1. Bacterial meningitis", "2. S aureus BSI, no meningitis", "Plan: watch"])
ok("i11_review_case_bacteremia_meningitis_rejected", c[3] == "All abx: Vanco q12h 03/12-; Ceftriax q12h 03/12-"
   and "(B2: numbered line " in o, (c, o))
o, c = b2_issues([("CAP", ["Ceftriax IV OD 03/12-"]), ("Pseudomonas UTI", ["Ceftaz IV q8h 04/12-"])], [],
                 ["60M", "1. Pyelo, on ceftazidime", "2. Pneumonia, sputum no pseudomonas, ceftriaxone", "Plan: watch"])
ok("i11_review_case_cap_uti_rejected", c[3] == "All abx: Ceftriax OD 03/12-; Ceftaz q8h 04/12-" and "(B2: numbered line " in o, (c, o))
# the word rules pinned: drug name stems count (a line naming only the drug maps); 4 letter prefixes, not 3 (Bacteremia
# and Back abscess are different words)
o, c = b2_issues([("Sepsis", MERO_I), ("AKI", [])], [], ["60M", "1. Meropenem course", "2. AKI", "Plan: watch"])
ok("i11_drug_stem_maps_the_issue", c == ["60M", "1. Meropenem course", "On: Mero q8h 04/12-", "2. AKI", "Plan: watch"], (c, o))
o, c = b2_issues([("Bacteremia", MERO_I), ("Back abscess", ["Vanco IV q12h 03/12-"])], [], ["60M", "1. Bacteremia", "2. Back abscess"])
ok("i11_four_letter_prefix", c == ["60M", "1. Bacteremia", "On: Mero q8h 04/12-", "2. Back abscess", "On: Vanco q12h 03/12-"], (c, o))
import importlib.util as _ilu  # noqa: E402
_spec = _ilu.spec_from_file_location("wa_align", os.path.join(I, "wa_align.py")); _wal = _ilu.module_from_spec(_spec)
_spec.loader.exec_module(_wal)
_W8 = ["alpha", "bravo", "charlie", "delta", "echo", "foxtrot", "golf", "hotel"]
ok("i11_more_than_seven_lines_fail_closed", _wal.alignment([{"dx": w, "abx": ["Mero IV q8h 04/12-"]} for w in _W8], _W8)
   == (False, "more than 7 numbered lines") and _wal.alignment([{"dx": w, "abx": ["Mero IV q8h 04/12-"]} for w in _W8[:7]], _W8[:7])
   == (True, None))
S3 = dict(SYNTH, B2={"issues": [{"dx": "Septic shock (01/12) | x", "abx": MERO_I}, {"dx": "CLABSI (01/12) | x", "abx": DAPTO_I}], "abx_other": []})
open(P("synth.py"), "w").write("SYNTH = %r\nWA = %r\n" % (S3, dict(WA, B2=["60M", "1. CLABSI", "2. Septic shock"],
                                                                  C3=["55M, AML on chemo", "1. CLABSI, MRSA", "2. CAP", "3. Candidemia"])))
rc, o, txt = wa()
ok("i12_one_aggregated_warning_for_the_run", o.count("single On: line on") == 1 and "single On: line on 2 card(s) (B2: " in o
   and "; C3: numbered line 1 " in o, o)
o, c = b2_issues([("Septic shock", MERO_I), ("CLABSI", DAPTO_I), ("Candida", ["Caspo IV OD 05/12-"])], BACT,
                 ["60M", "1. Septic shock", "2. CLABSI", "3. Candidemia", "Micro: BCx neg", "Plan: watch"])
ok("i13_rendered_lines_do_not_count_toward_six", "WA OK" in o and "lines, max 6" not in o and len(c) == 10, (c, o))
o, c = b2_issues([("Fever", ["odd_course 01/12-"]), ("AKI", [])], [], ["60M", "1. Fever odd", "2. AKI"])
ok("i13_markup_rule_on_an_issue_on_line", "WA ERROR B2: WhatsApp markup in: On: odd_course 01/12-" in o, o)
o, c = b2_issues([("Colitis", ["Mero IV x1 x1 05/12", "Vanco IV q12h 06/12-"]), ("AKI", [])], [], ["60M", "1. Colitis", "2. AKI"])
ok("i13_under_24h_course_listed_under_its_issue", c[2] == "On: ~Mero x1 05/12~; Vanco q12h 06/12-", c)
open(P("synth.py"), "w").write("SYNTH = %r\nWA = %r\n" % (SYNTH, WA))

# validate_synth prints the same check as an advisory WARN (never an error), so the writer fixes the order first
sys.path.insert(0, I)
import validate_synth  # noqa: E402
import types  # noqa: E402
_vm = types.SimpleNamespace(SYNTH={"B2": S3["B2"], "C3": SYNTH["C3"], "A1": SYNTH["A1"]},
                            WA={"B2": ["60M", "1. CLABSI", "2. Septic shock"], "C3": WA["C3"], "A1": WA["A1"]})
_vw = validate_synth.wa_issue_order_warnings(_vm)
ok("i14_validate_synth_advisory_warning", _vw == ["[note] WA issue order: B2: numbered line 1 shares no word with synth issue 1; the "
                                                  "WhatsApp Handout keeps the single line of every course, 'All abx:' (number the "
                                                  "active issues as the synth lists them)"], _vw)
_vm.WA["B2"] = ["60M", "1. Septic shock"]
_vw = validate_synth.wa_issue_order_warnings(_vm)
ok("i14_validate_synth_one_numbered_line_two_issues_with_courses", len(_vw) == 1 and "B2: 1 numbered line, 2 synth issues" in _vw[0], _vw)

# ======================================================================= Z1 per-card zero loss (property test, round 5 review)
import random  # noqa: E402
from collections import Counter  # noqa: E402
_src = open(os.path.join(TOOLS, "wa_handout.py"), encoding="utf-8").read()
_g = {"__file__": os.path.join(TOOLS, "wa_handout.py")}
exec(_src[:_src.index("idl, cen, syn")] + "\n" + _src[_src.index("CULT_WORDS ="):_src.index("def toks(")], _g)
card_body = _g["card_body"]


def content_words(lines):
    """Content-word occurrences of card lines: the labels On, Support, Micro, tildes and issue numbering left out."""
    c = Counter()
    for l in lines:
        l = re.sub(r"^\s*\d+(?:\)|\.(?!\d)|-(?!\d))", " ", l)
        c.update(w for w in (x.lower() for x in re.findall(r"[A-Za-z0-9]+", l)) if w not in ("on", "support", "micro"))
    return c


def lost(old, new):
    a, b = content_words(old), content_words(new)
    return {w: a[w] - b[w] for w in a if a[w] > b[w]}


Z_DRUGS = ["Mero", "Vanco", "Piptazo", "Cefepime", "Fluco", "Levo", "Metro", "Ceftriax", "Amik"]
Z_ROUTES = ["", "IV", "PO", "IM"]
Z_FREQS = ["q8h", "q12h", "OD", "BD", "q6h", "?"]
Z_SEGS = ["05/12-", "01/12-05/12", "28/11-03/12, 06/12-", "?-", "x1 04/12", "~02/12-", "09/12-"]
Z_NOTES = ["", " (renal dose)", " (ESBL)", " (level 15)"]
Z_FRAG = ["Mero", "Mero q8h 05/12-", "Mero IV q8h 05/12-", "Vanco (level 15, held)", "Mero (q8h, renal dose)", "Pip and tazo",
          "held for AKI", "advised to stop", "renal dose", "norepi 0.1", "NE", "levophed weaning", "vaso", "HFNC 40L", "2L NC",
          "room air", "BiPAP", "intubated", "hydrocortisone", "Methylpred", "no vanco (allergy)", "pen allergy", "not on abx",
          "none", "nil", "BCx 05/12 neg", "UCx pending", "MRSA screen neg", "Fluco 06/12-", "Levo", "Levo OD 01/12-",
          "Mero q8h 01/12-05/12", "day 5 of 7", "planned 7 days", "dobutamine", "Mero q8h 05/12- and NE", "Cefepime 28/11-03/12",
          "off pressors", "on NC", "Ceftriax IV q6h 01/12-05/12", "NC 2L"]
Z_LABELS = ["On: ", "On abx ", "On abx: ", "Abx: ", "Antibiotics: ", "on: ", "Support: "]
Z_SEPS = [", ", "; ", " + ", " and ", ","]
Z_OTHER = ["Support: norepi 0.05", "Support: NC 2L", "BCx 05/12 E coli", "Micro: UCx neg", "Plan: 7 days",
           "Mero stopped 05/12, restarted 06/12", "Microbiology: BCx 03/12 neg", "MRSA nares neg", "CSF pending", "Plan: repeat BCx",
           "Renal dose Mero", "Micro BCx 04/12 neg", "MICRO - UCx 02/12 E coli", "CRE rectal screen neg", "Mero 01/12- then Vanco 03/12-"]


def z_case(seed):
    random.seed(seed)
    course = lambda r: "%s%s %s %s%s" % (random.choice(Z_DRUGS), (" " + r) if r else "", random.choice(Z_FREQS),
                                          random.choice(Z_SEGS), random.choice(Z_NOTES))
    courses = [course(random.choice(Z_ROUTES)) for _ in range(random.randint(0, 3))]
    e = {"issues": [{"abx": courses[:2]}], "abx_other": courses[2:]}
    body = ["Name line"]
    numbered = random.random() < .6
    body.append("1. Pneumonia" if numbered else "Pneumonia")
    if numbered and random.random() < .4:
        body.append("2) UTI")
    for _ in range(random.randint(1, 4)):
        if random.random() < .55:
            parts = random.sample(Z_FRAG + [c.split(" (")[0] for c in courses] + courses, random.randint(1, 3))
            x = parts[0]
            for q in parts[1:]:
                x += random.choice(Z_SEPS) + q
            body.append(random.choice(Z_LABELS) + x)
        else:
            body.append(random.choice(Z_OTHER))
    if random.random() < .5:
        body.append("Plan: as discussed")
    if "2) UTI" in body and random.Random(seed * 7 + 1).random() < .7:   # two issues (own stream: the old cases stay)
        r2 = random.Random(seed * 7 + 2)
        a, b = [c for c in courses if r2.random() < .5], [c for c in courses if r2.random() < .5]
        e = {"issues": [{"dx": "Pneumonia (01/12) | x", "abx": a}, {"dx": "UTI (02/12) | x", "abx": b + a[:1]}],
             "abx_other": [c for c in courses if c not in a + b]}
    return body, e


REGRESSION = [233, 15813, 16412, 17242, 16322, 18443, 1299, 1113, 14710]   # seeds that lost words before round 5
_RENDERED = lambda x: x.startswith(("On: ", "Also on: ", "All abx: "))


def body_after(body):
    """The synth lines as card_body writes them, rendered On: lines left out (Micro: and the Support: label applied)."""
    return [x for j, x in enumerate(card_body(list(body), {"issues": [], "abx_other": []}, "2026-12-10")[0]) if x != "On: none"
            or j != card_body(list(body), {"issues": [], "abx_other": []}, "2026-12-10")[2][0]]
_courses = lambda on: [] if on.endswith(": none") else [c.replace("~", "") for c in on.split(": ", 1)[1].split("; ")]


def hand_exact(body, new):
    """Every hand-written line (On:, On abx, Abx:, Antibiotics:, Support:) is on the card exactly as written, or with only
    its "On:" label swapped for "Support:"."""
    for b in body:
        if _g["ON_LINE"].match(b) or _g["SUPPORT_LINE"].match(b):
            sw = _g["ON_COLON"].sub(lambda g: g.group(1) + "Support" + g.group(3), b, count=1)
            if b not in new and sw not in new:
                return False
    return True


bad = []
for seed in REGRESSION + list(range(3000)):
    body, e = z_case(seed)
    new = card_body(list(body), e, "2026-12-10")[0]
    L = lost(body, new)
    at = card_body(list(body), e, "2026-12-10")[2]
    rendered = [new[j] for j in at]
    courses_kept = all(any(c in _courses(r) for r in rendered) for c in _courses(_g["on_line"](e, "2026-12-10")))
    if (L or not hand_exact(body, new) or len(new) != len(body) + len(at) or not at or not all(map(_RENDERED, rendered))
            or not courses_kept or [x for j, x in enumerate(new) if j not in at] != body_after(body)):
        bad.append((seed, L, body, new))
ok("z1_per_card_multiset_zero_loss_%d_cards" % (len(REGRESSION) + 3000), not bad, bad[:3])
for seed in REGRESSION:
    body, e = z_case(seed)
    new = card_body(list(body), e, "2026-12-10")[0]
    ok("z1_regression_seed_%d" % seed, not lost(body, new) and hand_exact(body, new), (body, new))
# PR 56 change segments: "[route ]freq " before a segment's dates
_m = type("M", (), {"group": lambda self, k: "01/12-04/12, PO BID 04/12-06/12"})()
_d = _g["course_dates"](_m, __import__("datetime").date(2026, 12, 10))
ok("z2_change_segment_read", _d == (__import__("datetime").date(2026, 12, 1), __import__("datetime").date(2026, 12, 6)), _d)
_m = type("M", (), {"group": lambda self, k: "01/12-04/12, q12h 06/12-"})()
ok("z2_change_segment_open", _g["course_dates"](_m, __import__("datetime").date(2026, 12, 10))[1] is None)

# pinned_tree.wa_without_card_format takes out only what the format adds: a hand-written line or label lost or changed on
# the branch side is still a difference (mutations m1 to m4)
_m = ("ID Handout 1\n\nER:\n101 A B CH\nLine one\n1. Pneu\nOn: Mero (renal dose)\nOn: HFNC\nMicro: BCx 05/09 neg\n"
      "Micro: awaiting lab call\nBCx neg\nPlan: x\n!! y\n\n102 C D CH\nLine\nPlan: z")
_b = ("ID Handout 1\n\nER:\n101 A B CH\nLine one\n1. Pneu\nOn: Mero q8h 04/12-\nOn: Mero (renal dose)\nSupport: HFNC\n"
      "Micro: BCx 05/09 neg\nMicro: awaiting lab call\nMicro: BCx neg\nPlan: x\n!! y\n\n102 C D CH\nLine\nOn: none\nPlan: z")
_n = lambda t, r: pinned_tree.wa_without_card_format(t, r)
ok("z3_differential_unchanged_card_equal", _n(_m, False) == _n(_b, True), (_n(_m, False), _n(_b, True)))
for name, mut in (("m1_hand_written_on_line_dropped", _b.replace("On: Mero (renal dose)\n", "")),
                  ("m2_hand_written_on_line_changed", _b.replace("On: Mero (renal dose)", "Mero (renal dose)")),
                  ("m3_support_line_changed", _b.replace("Support: HFNC", "Support: HFNC 40L")),
                  ("m3_support_relabel_missing", _b.replace("Support: HFNC", "On: HFNC")),
                  ("m4_culture_micro_label_lost", _b.replace("Micro: BCx 05/09 neg", "BCx 05/09 neg")),
                  ("m4_rendered_micro_prefix_lost", _b.replace("Micro: BCx neg", "BCx neg")),
                  ("m4_other_micro_label_lost", _b.replace("Micro: awaiting lab call", "awaiting lab call"))):
    ok("z3_mutation_caught_" + name, _n(_m, False) != _n(mut, True), name)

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
    # a hand-written antibiotics line with a drug part and a support part, and a drug story line with a stop
    # hand-written lines: an antibiotics line with a drug part and a support part (passed through), a support-only On:
    # line (relabelled Support:), and a drug story line with a stop
    FIX_WA = ["Test patient, line one", "1. Pneumonia", "On: Mero (renal dose), NE since 05/09", "On: HFNC 40L",
              "Micro: BCx 05/09 neg", "Mero stopped 05/09, restarted 06/09"]
    res = {}
    for who, tk in (("main1", MAIN), ("main2", MAIN), ("branch", I)):
        d = os.path.join(W, "build_%s" % who)
        shutil.copytree(STAGE, d)
        for f in ("synth_delta.py", "synth.py"):   # both families of the round 4 review on one card (same for main and branch)
            with open(os.path.join(d, f), "a") as fh:
                fh.write("\nWA[%r] = %r\n" % ("P0001", FIX_WA))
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
    ok("d1_wa_changes_are_on_support_label_and_micro_only",
       pinned_tree.wa_without_card_format("\n".join(bw)) == pinned_tree.wa_without_card_format("\n".join(mw), False)
       and all(l.startswith(("On: ", "Micro: ", "Support: ")) for l in new) and gone == ["On: HFNC 40L"], (gone, new))
    ok("d1_fixture_lines_present", "On: Mero (renal dose), NE since 05/09" in bw and "Support: HFNC 40L" in bw
       and "Micro: BCx 05/09 neg" in bw
       and "Mero stopped 05/09, restarted 06/09" in bw, bw)
    mc, bc = "\n".join(mw).split("\n\n"), "\n".join(bw).split("\n\n")
    per = [(x.splitlines()[0], lost(x.splitlines(), y.splitlines())) for x, y in zip(mc, bc)]
    ok("d1_zero_content_words_lost_per_card", len(mc) == len(bc) and all(x.splitlines()[0] == y.splitlines()[0] for x, y in zip(mc, bc))
       and not [p for p in per if p[1]], [p for p in per if p[1]])
    ok("d1_wa_warn_in_the_build_note", "wa_handout: WA WARN " in b[2] and "STAGE OK: build" in b[2], b[2][-800:])
    ok("d1_recap_unchanged", m1[1]["out/recap_email.txt"] == b[1]["out/recap_email.txt"]
       and m1[1]["out/recap_email.html"] == b[1]["out/recap_email.html"])
else:
    print(pinned_tree.skip_note(ref, "d1"))

# ======================================================================= D2 against main before each issue's own On: line
# (pinned_tree.BEFORE_WA_ON_PER_ISSUE): the stage with numbered WA cards given, the same on both sides: a card whose two
# issues have courses and abx_other (P0004: per-issue lines), a card with one issue (P0001: the same line), and a card
# whose numbered lines are more than its issues (P0002: the single line, warned). run.py build gives the same files
# except out/wa_handout.txt; there only rendered On: lines differ, every course of a card is still shown, the Recap is
# byte identical.
ref2 = pinned_tree.BEFORE_WA_ON_PER_ISSUE
MAIN2 = pinned_tree.extract(_REPO, ref2, os.path.join(W, "main_tree2"), paths=())
if MAIN2:
    D2_WA = {"P0004": ["Test patient, line one", "1. Cellulitis L leg", "2. UTI", "Plan: as per the test"],
             "P0001": ["Test patient, line one", "1. Urosepsis", "Plan: as per the test"],
             "P0002": ["Test patient, line one", "1. HAP", "2. AKI", "Plan: as per the test"]}
    D2_NEW = ("\nNEW['P0004']['issues'].append({'dx': 'UTI (03/09) | resolved | off abx', 'abx': ['Cipro PO BID 03/09-05/09']})\nNEW['P0004']['abx_other'] = ['Fluco PO OD 02/09-']\n")
    res2 = {}
    for who, tk in (("main1", MAIN2), ("main2", MAIN2), ("branch", I)):
        d = os.path.join(W, "build2_%s" % who)
        shutil.copytree(STAGE, d)
        with open(os.path.join(d, "synth_delta.py"), "a") as fh:
            fh.write(D2_NEW)
        for f in ("synth_delta.py", "synth.py"):
            with open(os.path.join(d, f), "a") as fh:
                fh.write("".join("\nWA[%r] = %r\n" % kv for kv in D2_WA.items()))
        r = subprocess.run([PY, os.path.join(tk, "run.py"), "build", "--date", "2026-09-07", "--long-date", "07 September 2026",
                            "--work", d], capture_output=True, text=True)
        res2[who] = (r.returncode, outputs(d), r.stdout + r.stderr)
    m1, m2, b = res2["main1"], res2["main2"], res2["branch"]
    noisy = {k for k in set(m1[1]) | set(m2[1]) if m1[1].get(k) != m2[1].get(k)}
    diffb = sorted(k for k in set(m1[1]) | set(b[1]) if k not in noisy and m1[1].get(k) != b[1].get(k))
    print("DIFF vs %s (build): %d files compared, %d time-stamped files left out, %d differences: %s"
          % (ref2[:7], len(set(m1[1]) - noisy), len(noisy), len(diffb), diffb))
    ok("d2_build_only_the_wa_handout_changes", m1[0] == b[0] == 0 and diffb == ["out/wa_handout.txt"], (diffb, b[2][-800:]))
    mw, bw = m1[1]["out/wa_handout.txt"].decode(), b[1]["out/wa_handout.txt"].decode()
    ok("d2_only_rendered_on_lines_differ", pinned_tree.wa_without_card_format(mw) == pinned_tree.wa_without_card_format(bw)
       and all(l.startswith(("On: ", "Also on: ", "All abx: ")) for l in set(bw.splitlines()) ^ set(mw.splitlines())), (mw, bw))
    mc, bc = mw.split("\n\n"), bw.split("\n\n")
    ons = lambda blk: {c.replace("~", "") for l in blk.splitlines() if l.startswith(("On: ", "Also on: ", "All abx: ")) and not l.endswith(": none")
                       for c in l.split(": ", 1)[1].split("; ")}
    ok("d2_every_course_still_shown_per_card", len(mc) == len(bc) and all(ons(x) == ons(y) for x, y in zip(mc, bc)),
       [(x, y) for x, y in zip(mc, bc) if ons(x) != ons(y)])
    g = card(bw, "302 Golf").splitlines()
    ok("d2_per_issue_lines_on_the_two_issue_card", g[1:8] == ["Test patient, line one", "1. Cellulitis L leg", "On: Augmentin PO BID 01/09-",
                                                              "2. UTI", "On: ~Cipro PO BID 03/09-05/09~",
                                                              "Also on: Fluco PO OD 02/09-", "Plan: as per the test"], g)
    ok("d2_one_issue_card_unchanged", [x for x in bc if "1. Urosepsis" in x] == [x for x in mc if "1. Urosepsis" in x]
       and [x for x in bc if "1. Urosepsis" in x], bc)
    ok("d2_mismatch_card_single_line_warned", [x.replace("\nAll abx: ", "\nOn: ") for x in bc if "2. AKI" in x] == [x for x in mc if "2. AKI" in x]
       and [x for x in bc if "2. AKI" in x] and "\nAll abx: " in [x for x in bc if "2. AKI" in x][0]
       and "WA WARN single On: line on 1 card(s) (P0002: 2 numbered lines, 1 synth issue)" in b[2], b[2][-1500:])
    ok("d2_recap_unchanged", m1[1]["out/recap_email.txt"] == b[1]["out/recap_email.txt"]
       and m1[1]["out/recap_email.html"] == b[1]["out/recap_email.html"])
else:
    print(pinned_tree.skip_note(ref2, "d2"))

print("WA FORMAT TESTS OK")
