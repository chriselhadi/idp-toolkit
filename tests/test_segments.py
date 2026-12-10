#!/usr/bin/env python3
"""Segments with their own frequency and route, no doses: stage 2 of the dose and frequency design (Chris 10.12.2026).
Synthetic names and lines only.

Usage: test_segments.py <toolkit idp/idp dir> <workdir> <stage dir of test_stages.py> <day 2 dir of run_e2e.sh>
Prints "CHECK <name> OK" per check; exit 1 on the first failure; "SEGMENTS TESTS OK" at the end.

  S1  datamodel.parse_abx: per segment route, freq, change, restart; per course the current freq, phase_seg,
      phase_start, phase_days, phase_freq, n_phases (course D plus regimen D: the owner's TIW -> TID example, a loading
      x1, a renal q8h -> q12h, a route switch of the same class, a restart after a gap, MWF and TIW one class); a dose
      in a segment does not read; dates_only, has_change and dates_only_line leave a line with no change byte for byte
  S2  validate_synth: the grammar accepts a change segment '[route ]<freq> <dates>' and refuses a dose in a segment, a
      route-only change (its own message) and a reader alias (MWF); segment order: overlap, a start before the
      previous start, a change after a running segment, a change that restates the same regimen are ERRORs; the same
      faults between bare segments are WARNs only; the dose gate still fires on a synth with a dose in a segment;
      one route set (PR and topical change routes read by datamodel too); a same-class respelling (q8h -> TID) is a
      WARN; a single dose takes no frequency prefix; an undocumented start '?-' closes on the next change's date
  S3  renders: the handout line gets ' (<freq> D<n>)' only when the frequency class changed; the Recap (rx_short)
      prints the frequencies of a changed line, the day counts when the class changed, and an unchanged line as before;
      a changed line's course D counts across New Year (viewed 05/01 and 02/01);
      checks_R text and the WhatsApp Handout dose pattern find no dose in any new form (3-digit D, loading, route switch)
  S4  idp10.abx_row: the first start of a changed line (the old splitter took the change date); ams_rows.parse_abx: the
      current regimen's frequency of a changed line; an old line gives the same result in both (D1)
  S5  Feed: the Segments cell 'dd/mm/yy | route | dose | frequency' joined by ' ; ', the dose field empty; schema 7,
      Segments appended after Updated; a schema 6 tab gets the new header, every row its Segments, no Feed Changes row
      for the new column; feedcheck matches the written tab; run.py reads every Feed tab as wide as its header (A1:I
      for this one); export carries the new columns
  D1  against the code before this change (commit pinned in tests/pinned_tree.py): run.py prep and build on the stage
      give the same files (no line with a regimen change); every old line renders the same handout and Recap text and
      gives the same abx_row; with one TIW -> TID style change written into the stage, only that drug's lines move
"""
import datetime as dt, importlib.util, json, os, re, shutil, subprocess, sys

I, W, STAGE, D2 = os.path.abspath(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4]
_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if not os.path.isabs(W) or os.path.abspath(W) in (_REPO, os.path.dirname(_REPO), "/") or os.path.abspath(W).startswith(_REPO + os.sep):
    sys.exit("refusing workdir %r: give an absolute path outside the repository (it is deleted first)" % W)
W = os.path.abspath(W)
shutil.rmtree(W, ignore_errors=True)
os.makedirs(W)
PY = sys.executable
sys.path.insert(0, I)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import datamodel  # noqa: E402
import pinned_tree  # noqa: E402
import validate_synth  # noqa: E402
import render  # noqa: E402
import render_wa  # noqa: E402


def ok(name, cond, detail=""):
    if not cond:
        print("CHECK %s FAILED%s" % (name, (": " + str(detail)[-2500:]) if detail else ""))
        sys.exit(1)
    print("CHECK %s OK" % name)


def load(name, path):
    sp = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(sp)
    sys.path.insert(0, os.path.dirname(path))
    sp.loader.exec_module(m)
    sys.path.pop(0)
    return m


T = "2026-12-07"
G1, G2 = "%dg" % 1, "%dg" % 2   # dose strings built at run time (repository convention: no dose written in the repository)
REF = dt.date(2026, 12, 7)

# ======================================================================= S1 datamodel
VEC = [  # line, course D, regimen D, phase freq, n_phases, phase start
    ("Bactrim PO TIW 01/10-15/11, TID 15/11- (PJP proph then tx)", 67, 22, "TID", 2, "2026-11-15"),
    ("Mero IV x1 x1 03/12, q8h 03/12-", 4, 4, "q8h", 1, "2026-12-03"),
    ("Mero IV q8h 25/11-30/11, q12h 30/11-", 12, 7, "q12h", 2, "2026-11-30"),
    ("Cipro IV q12h 01/12-04/12, PO BID 04/12-", 6, 6, "BID", 1, "2026-12-01"),
    ("Pip IV q6h 20/11-25/11, 01/12-", 11, 11, "q6h", 1, "2026-11-20"),
    ("Fluco PO OD 01/12-", 6, 6, "OD", 1, "2026-12-01"),
    ("Vanco IV q12h 01/12-05/12, x1 06/12", 4, 4, "q12h", 1, "2026-12-01"),
    ("Mero IV q8h 20/11-25/11, q12h 25/11-30/11, q8h 30/11-", 17, 7, "q8h", 3, "2026-11-30"),
    ("Fluco PO OD 01/11-10/11, BID 20/11-", 26, 17, "BID", 2, "2026-11-20"),
    ("Bactrim PO MWF 01/10-15/11, TIW 15/11-", 67, 67, "TIW", 1, "2026-10-01"),
]
got = [(l, (r["days"], r["phase_days"], r["phase_freq"], r["n_phases"], r["phase_start"]), r["parse_ok"])
       for l in [v[0] for v in VEC] for r in [datamodel.parse_abx(l, REF)]]
bad = [(g, v) for g, v in zip(got, VEC) if g[1] != v[1:] or not g[2]]
ok("s1_course_and_regimen_days", not bad, bad)
r = datamodel.parse_abx("Cipro IV q12h 01/12-04/12, PO BID 04/12-", REF)
ok("s1_segment_regimen", [(s["route"], s["freq"], s["change"], s["restart"]) for s in r["segments"]]
   == [("IV", "q12h", False, False), ("PO", "BID", True, False)] and r["route"] == "IV" and r["freq"] == "BID", r)
r = datamodel.parse_abx("Pip IV q6h 20/11-25/11, 01/12-", REF)
ok("s1_bare_segment_is_a_restart", [(s["freq"], s["change"], s["restart"]) for s in r["segments"]]
   == [("q6h", False, False), ("q6h", False, True)], r)
r = datamodel.parse_abx("Vanco IV q12h 01/12-05/12, x1 06/12, 07/12-", REF)
ok("s1_single_dose_keeps_the_regimen", [(s["freq"], s["single"]) for s in r["segments"]]
   == [("q12h", False), ("x1", True), ("q12h", False)] and r["freq"] == "q12h", r)
r = datamodel.parse_abx("Mero IV q8h 01/12-03/12, %s q8h 03/12-" % G1, REF)
ok("s1_dose_in_segment_does_not_read", r["parse_ok"] is False, r)
OLD = ["Mero IV q8h 03/09-", "Piptazo IV q6h 29/08-02/09, 04/09- (note)", "Vanco IV x1 x1 03/09", "Erta OD ~29/08-", "Mero ? ?-",
       "Fluco PO OD 01/12-03/12,05/12-", "Mero 01/12-", "garbage line"]
ok("s1_unchanged_lines_untouched", all(datamodel.dates_only_line(l) == l and not datamodel.has_change(l.split(" ", 3)[-1]) for l in OLD)
   and all(datamodel.dates_only(x) == x for x in ("03/09-", "29/08-02/09, 04/09-", "x1 03/09", "?-", "01/12-03/12,05/12-")))
ok("s1_change_prefixes_taken_off", datamodel.dates_only("01/10-15/11, TID 15/11-") == "01/10-15/11, 15/11-"
   and datamodel.dates_only_line("Bactrim PO TIW 01/10-15/11, TID 15/11- (PJP)") == "Bactrim PO TIW 01/10-15/11, 15/11- (PJP)"
   and datamodel.split_segment("x1 03/12") == ("", "", "x1 03/12") and datamodel.split_segment("PO BID 04/12-") == ("PO", "BID", "04/12-")
   and datamodel.split_segment(G1 + " q8h 03/12-") is None)

# ======================================================================= S2 validate_synth
NEW_OK = ["Bactrim PO TIW 01/10-15/11, TID 15/11- (PJP proph then tx)", "Mero IV x1 x1 03/12, q8h 03/12-",
          "Cipro IV q12h 01/12-04/12, PO BID 04/12-", "Fluco PO OD 01/11-10/11, BID 20/11-", "Mero IV q8h 01/12-03/12, x1 05/12"]
NEW_BAD = ["Mero IV q8h 01/12-03/12, %s q8h 03/12-" % G1, "Mero IV %s q8h 01/12-" % G1, "Mero IV q8h 01/12-03/12, PO 03/12-",
           "Bactrim PO TIW 01/10-15/11, MWF 15/11-", "Bactrim PO TIW 01/10-15/11, TID15/11-"]
ok("s2_grammar", all(validate_synth.ABX_RE.match(x) for x in NEW_OK) and not any(validate_synth.ABX_RE.match(x) for x in NEW_BAD),
   [x for x in NEW_OK if not validate_synth.ABX_RE.match(x)] + [x for x in NEW_BAD if validate_synth.ABX_RE.match(x)])
ok("s2_route_only_change_named", validate_synth.CHANGE_NO_FREQ.match("Mero IV q8h 01/12-03/12, PO 03/12-")
   and not validate_synth.CHANGE_NO_FREQ.match("Mero IV q8h 01/12-03/12, %s q8h 03/12-" % G1))


def seg_check(line):
    e, w = [], []
    m = validate_synth.ABX_RE.match(line)
    validate_synth.segment_checks(line, m.group("segs"), T, "P9001", e, w)
    return e, w


ORDER = [("Mero IV q8h 01/12-05/12, q12h 03/12-", "segments overlap", True),
         ("Mero IV q8h 01/12-, BID 05/12-", "still running", True),
         ("Mero IV q8h 03/12-05/12, q12h 01/12-", "out of order", True),
         ("Bactrim PO TIW 01/10-15/11, TIW 15/11-", "same regimen continues", True),
         ("Mero IV q8h 01/12-05/12, 03/12-", "segments overlap", False),
         ("Mero IV q8h 01/12-03/12, 03/12-", "same regimen continues", False),
         ("Mero IV q8h 01/12-, 05/12-", "still running", False)]
res = [(l, seg_check(l)) for l, _, _ in ORDER]
bad = [(l, e, w) for (l, want, err), (_, (e, w)) in zip(ORDER, res)
       if not (any(want in x for x in (e if err else w)) and not (w if err else e))]
ok("s2_segment_order_errors_new_forms_warns_old", not bad, bad)
ok("s2_clean_lines_no_finding", all(seg_check(l) == ([], []) for l in NEW_OK), [(l, seg_check(l)) for l in NEW_OK])
ok("s2_change_frequency_canonical_warn", any("write OD" in x for x in seg_check("Mero IV q8h 01/12-03/12, q24h 03/12-")[1]))
# the whole validator on a stage synth: a change segment validates; a dose in a segment is still refused (stage 3 lifts it)
st = os.path.join(W, "val")
shutil.copytree(STAGE, st)
src = open(os.path.join(st, "synth.py"), encoding="utf-8").read()
CENSUS = os.path.join(st, "out", "census.json")


def validate_with(line_from, line_to, name):
    p = os.path.join(st, name)
    open(p, "w", encoding="utf-8").write(src.replace(line_from, line_to))
    r = subprocess.run([PY, os.path.join(I, "validate_synth.py"), p, CENSUS, "2026-09-07"], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


ok("s2_stage_synth_has_line", "'Ceftriax IV OD 04/09-'" in src)
rc, out = validate_with("'Ceftriax IV OD 04/09-'", "'Ceftriax IV q12h 04/09-06/09, OD 06/09-'", "synth_change.py")
ok("s2_validator_accepts_change_segment", rc == 0 and "validate: 0 errors" in out, out[-1500:])
rc, out = validate_with("'Ceftriax IV OD 04/09-'", "'Ceftriax IV q12h 04/09-06/09, %s OD 06/09-'" % G2, "synth_dose.py")
ok("s2_dose_in_segment_still_refused", rc == 1 and "abx grammar" in out and re.search(r"ERROR .*dose '", out), out[-1500:])
rc, out = validate_with("'Ceftriax IV OD 04/09-'", "'Ceftriax IV q12h 04/09-06/09, PO 06/09-'", "synth_nofreq.py")
ok("s2_route_only_change_refused", rc == 1 and "a regimen change restates the frequency" in out, out[-1500:])

# review round 2 (10.12.2026): one route set (PR and topical change routes read), a same-class respelling is a WARN,
# a single dose takes no frequency prefix, an undocumented start '?-' closes on the date of the change after it
ok("s2_one_route_set", validate_synth.ROUTE == "(" + "|".join(datamodel.WRITTEN_ROUTES) + ")"
   and all(datamodel.route_code(r) for r in datamodel.WRITTEN_ROUTES) and datamodel.route_code("topical") == "TOP")
for l, rt in (("Cipro IV q12h 01/12-04/12, PR BID 04/12-", "PR"), ("Cipro IV q12h 01/12-04/12, topical BID 04/12-", "TOP")):
    r = datamodel.parse_abx(l, REF)
    ok("s2_change_route_%s" % rt, validate_synth.ABX_RE.match(l) and seg_check(l) == ([], []) and r["parse_ok"]
       and [(s["route"], s["freq"]) for s in r["segments"]] == [("IV", "q12h"), (rt, "BID")] and r["freq"] == "BID"
       and render_wa.rx_short([l], T) == l.replace("Cipro IV", "Cipro") and render.abx_line(l, T) == l + " D6", (r, render_wa.rx_short([l], T)))
e, w = seg_check("Mero IV q8h 01/12-04/12, TID 04/12-")
ok("s2_same_class_respelling_warns", not e and any("same-class respelling q8h -> TID" in x for x in w)
   and datamodel.parse_abx("Mero IV q8h 01/12-04/12, TID 04/12-", REF)["n_phases"] == 1, (e, w))
ok("s2_single_dose_no_frequency_prefix", not validate_synth.ABX_RE.match("Vanco IV q12h 01/12-03/12, q12h x1 04/12")
   and validate_synth.X1_WITH_FREQ.search("Vanco IV q12h 01/12-03/12, q12h x1 04/12")
   and datamodel.split_segment("q12h x1 04/12") is None and datamodel.split_segment("PO x1 04/12") == ("PO", "", "x1 04/12")
   and validate_synth.ABX_RE.match("Vanco IV q12h 01/12-03/12, PO x1 04/12") and validate_synth.ABX_RE.match("Vanco IV q12h 01/12-03/12, x1 04/12"))
r = datamodel.parse_abx("Mero IV q8h ?-, q12h 03/12-", REF)
ok("s2_undocumented_start_closed_by_change", seg_check("Mero IV q8h ?-, q12h 03/12-") == ([], []) and r["parse_ok"]
   and [(s["start"], s["end"], s["open"]) for s in r["segments"]] == [(None, "2026-12-03", False), ("2026-12-03", None, True)]
   and r["days"] == 4 and r["running"] and any("still running" in x for x in seg_check("Mero IV q8h ?-, 03/12-")[1]), r)
rc, out = validate_with("'Ceftriax IV OD 04/09-'", "'Ceftriax IV q12h 04/09-06/09, OD x1 06/09'", "synth_x1.py")
ok("s2_single_dose_prefix_refused_message", rc == 1 and "a single dose takes no frequency prefix" in out, out[-1500:])

# review round 3 (10.12.2026): a zero-length change and a change with an undocumented start are ERRORs; unit counts
# (tablets, capsules ...) are doses for the gate
e, w = seg_check("Mero IV q8h 01/12-03/12, q12h 03/12-03/12, q8h 03/12-")
ok("s2_zero_length_change_refused", any("ends the day it starts" in x for x in e), (e, w))
e, w = seg_check("Mero IV q8h 01/12-03/12, q12h ?-")
ok("s2_change_with_undocumented_start_refused", any("needs its start date" in x for x in e), (e, w))
# unit counts (round 4): lower-case unit words only (CAP, the pneumonia, never reads), culture vials and a lab drop are
# not doses; a unit count is a WARN, never a build stop; one message per mention (dose strings built at run time)
UNITS = ["%d caps" % 2, "%d puffs" % 2, "%d DS tab" % 1, "%d SS tab" % 1, "%d forte tab" % 1, "%d,%d tabs" % (1, 5), "%dtabs" % 2,
         "%d sachets" % 3, "%d tablets of Bactrim" % 2, "%d tabs" % 2, "%d vial OD" % 1, "%d drops TID" % 2]
NOT_DOSES = ["day %d CAP" % 3, "COVID-%d CAP" % 19, "BCx %d/%d vials" % (2, 2), "%d vial positive" % 1, "Hb %d drop" % 2,
             "BCx %d of %d vials pos" % (1, 2), "%d sets, %d vial grew GPC" % (2, 1), "D%d CAP improving" % 3,
             "Bactrim PO TIW 01/10-15/11, TID 15/11-", "two tabs of info, three tablets"]
ok("s2_unit_counts_are_doses", all(validate_synth.unit_doses(u) for u in UNITS), [u for u in UNITS if not validate_synth.unit_doses(u)])
ok("s2_unit_count_non_doses", not any(validate_synth.doses_in(x) for x in NOT_DOSES), [(x, validate_synth.doses_in(x)) for x in NOT_DOSES if validate_synth.doses_in(x)])
ok("s2_one_message_per_mention", validate_synth.doses_in("Bactrim %d tab" % 2) == ["Bactrim %d" % 2])
rc, out = validate_with("'Ceftriax IV OD 04/09-'", "'Ceftriax IV OD 04/09- (then %s)'" % UNITS[9], "synth_tabs.py")
ok("s2_unit_count_warns_never_stops", rc == 0 and "WARN" in out and "possible dose (unit count)" in out and "validate: 0 errors" in out, out[-1200:])

# ======================================================================= S3 renders
ok("s3_handout_regimen_day", render.abx_line("Bactrim PO TIW 01/10-15/11, TID 15/11- (PJP proph then tx)", T)
   == "Bactrim PO TIW 01/10-15/11, TID 15/11- D67 (TID D22) (PJP proph then tx)"
   and render.abx_line("Mero IV q8h 25/11-30/11, q12h 30/11-", T) == "Mero IV q8h 25/11-30/11, q12h 30/11- D12 (q12h D7)")
ok("s3_handout_same_class_no_regimen_day", render.abx_line("Cipro IV q12h 01/12-04/12, PO BID 04/12-", T)
   == "Cipro IV q12h 01/12-04/12, PO BID 04/12- D6"
   and render.abx_line("Mero IV x1 x1 03/12, q8h 03/12-", T) == "Mero IV x1 x1 03/12, q8h 03/12- D4")
ok("s3_recap_changed_line", render_wa.rx_short(["Bactrim PO TIW 01/10-15/11, TID 15/11- (PJP proph then tx)"], T)
   == "Bactrim PO TIW 01/10-15/11, TID 15/11- D67 (TID D22)"
   and render_wa.rx_short(["Cipro IV q12h 01/12-04/12, PO BID 04/12-"], T) == "Cipro q12h 01/12-04/12, PO BID 04/12-")
ok("s3_recap_unchanged_lines_plain", render_wa.rx_short(["Mero IV q8h 01/12-", "Pip IV q6h 20/11-25/11, 01/12-"], T)
   == "Pip 20/11-25/11, 01/12-; Mero 01/12-")
ok("s3_recap_start_order_uses_first_start", render_wa.rx_short(["Mero IV q8h 05/12-", "Bactrim PO TIW 01/10-15/11, TID 15/11-"], T)
   .startswith("Bactrim PO TIW 01/10-15/11"))

# January (review round 2): the course D of a changed line counts across New Year (datamodel.parse_abx dates)
for day, want in (("2027-01-05", "D96 (TID D51)"), ("2027-01-02", "D93 (TID D48)")):
    l = "Bactrim PO TIW 01/10-15/11, TID 15/11- (PJP proph then tx)"
    ok("s3_january_%s" % day[5:], render.abx_line(l, day) == l.replace(" (PJP", " %s (PJP" % want)
       and render_wa.rx_short([l], day) == l.split(" (")[0] + " " + want and render_wa.drug_text(l, day)[0].endswith(want + " (PJP proph then tx)"),
       (render.abx_line(l, day), render_wa.rx_short([l], day)))
ok("s3_undocumented_first_start_no_repeat", render.abx_line("Mero IV q8h ?-, q12h 03/12-", T) == "Mero IV q8h ?-, q12h 03/12- D4"
   and render_wa.rx_short(["Mero IV q8h ?-, q12h 03/12-"], T) == "Mero q8h ?-, q12h 03/12-")
ok("s3_january_change_in_december", render.abx_line("Mero IV q8h 28/12-30/12, q12h 30/12-", "2027-01-05") == "Mero IV q8h 28/12-30/12, q12h 30/12- D8 (q12h D6)"
   and render.abx_line("Cipro IV q12h 20/12-30/12, PO BID 30/12-", "2027-01-02") == "Cipro IV q12h 20/12-30/12, PO BID 30/12- D13")

# the send-path dose checkers on every new rendered form (a false positive would stop the morning send)
FORMS = ["Bactrim PO TIW 01/10-15/11, TID 15/11- (PJP proph then tx)", "Mero IV x1 x1 03/12, q8h 03/12-", "Cipro IV q12h 01/12-04/12, PO BID 04/12-",
         "Fluco PO OD 01/03-10/08, BID 10/08- (long course)", "Mero IV q8h 25/11-30/11, q12h 30/11-", "Vanco IV q12h 01/12-05/12, x1 06/12"]
txt = "\n".join(f(l) for l in FORMS for f in (lambda x: render.abx_line(x, T), lambda x: render_wa.rx_short([x], T),
                                              lambda x: render_wa.drug_text(x, T)[0])) + "\n"
ok("s3_three_digit_day_rendered", "D281 (BID D119)" in txt, txt)
fp = os.path.join(W, "forms.txt")
open(fp, "w", encoding="utf-8").write(txt)
rc = subprocess.run([PY, os.path.join(I, "checks_R.py"), "text", fp], capture_output=True, text=True)
WAB = re.search(r'\(r"(\\d\+\(\\\.\\d\+\)\?[^"]+)", "dose"\)', open(os.path.join(_REPO, "tools", "wa_handout.py"), encoding="utf-8").read())
ok("s3_send_checks_pass_new_forms", rc.returncode == 0 and "CHECKS R OK" in rc.stdout and WAB and not re.search(WAB.group(1), txt, re.I),
   rc.stdout + rc.stderr + str(WAB))

# ======================================================================= S4 idp10.abx_row
X10 = load("idp10_s", os.path.join(I, "idp10.py"))
ok("s4_abx_row_first_start", X10.abx_row("Bactrim PO TIW 01/10-15/11, TID 15/11- (PJP)") == ("Bactrim PO TIW", "01/10", "Ongoing at discharge", "PJP")
   and X10.abx_row("Cipro IV q12h 01/12-04/12, PO BID 04/12-07/12") == ("Cipro IV q12h", "01/12", "07/12", ""))

AR = load("ams_rows_s", os.path.join(I, "ams_rows.py"))
ok("s4_ams_rows_current_regimen", AR.parse_abx("Bactrim PO TIW 01/10-15/11, TID 15/11-")["freq"] == "TID"
   and AR.parse_abx("Mero IV q8h 25/11-30/11, q12h 30/11-")["freq"] == "q12h"
   and AR.parse_abx("Mero IV q8h 25/11-30/11, q12h 30/11-")["start"] == "25/11"
   and [(x["route"], x["freq"]) for x in (AR.parse_abx(l) for l in ("Cipro IV q12h 01/12-04/12, PO BID 04/12-", "Amika inh q12h 01/12-04/12, IV OD 04/12-",
        "Cipro IV q12h 01/12-04/12, topical BID 04/12-"))] == [("PO", "BID"), ("IV", "OD"), ("topical", "BID")])
ok("s4_ams_rows_one_route_set", [AR.parse_abx(l)["route"] for l in ("Salbu NEB q6h 01/12-", "Mero PR OD 01/12-", "Mtx IT weekly 01/12-",
   "Mupi TOP BID 01/12-", "Mupi topical BID 01/12-", "Mero IV q8h 01/12-", "Amika inh q12h 01/12-")] == ["NEB", "PR", "IT", "topical", "topical", "IV", "INH"])

# ======================================================================= S5 Feed
X = load("idp11_s", os.path.join(I, "idp11.py"))
ok("s5_segments_cell", X.feed_segments("Bactrim PO TIW 01/10-15/11, TID 15/11- (PJP)", T) == "01/10/26 | PO |  | TIW ; 15/11/26 | PO |  | TID"
   and X.feed_segments("Mero IV x1 x1 03/12, q8h 03/12-", T) == "03/12/26 | IV |  | x1 ; 03/12/26 | IV |  | q8h"
   and X.feed_segments("Erta OD ~29/11-", T) == "~29/11/26 |  |  | OD" and X.feed_segments("Mero ? ?-", T) == "? |  |  | ?"
   and X.feed_segments("not a line", T) == "")
ok("s5_dose_field_empty", all(c.split(" | ")[2] == "" for l in NEW_OK for c in X.feed_segments(l, T).split(" ; ")))
ok("s5_schema_7_appended", X.SCHEMA_VERSION == "7" and X.TABS["Feed Antimicrobials"][0][:8] == ["pid", "Drug", "Line", "Issue", "Start", "End",
   "Running", "Updated"] and X.TABS["Feed Antimicrobials"][0][8:] == ["Segments"]
   and any("Segments (schema 7)" in r[3] for r in X.schema_rows("feed") if r[0] == "Feed Antimicrobials"))
RUN = open(os.path.join(I, "run.py"), encoding="utf-8").read()
ok("s5_feed_read_range_widened", "'Feed Antimicrobials'!A1:I20000" in RUN and "'Feed Antimicrobials'!A1:H20000" not in RUN)
# every Feed tab is read as wide as its header (feed treats a narrower header as a migration every day)
RD = dict(re.findall(r"'(Feed [A-Za-z ]+)'!A1:([A-Z]+)\d+", RUN))
ok("s5_feed_reads_as_wide_as_headers", all(RD.get(t) == X.col(len(h)) for t, (h, _, _) in X.TABS.items()), (RD, {t: X.col(len(h)) for t, (h, _, _) in X.TABS.items()}))
# a schema 6 sheet: one changed line written into the day 2 state
fd = os.path.join(W, "feed")
now = os.path.join(fd, "now")
os.makedirs(now)
state = json.load(open(os.path.join(D2, "out", "state_new.json")))
pid = next(p for p, rec in state["patients"].items() if rec.get("active") and any(i.get("abx") for i in (rec.get("synth") or {}).get("issues") or []))
iss = next(i for i in state["patients"][pid]["synth"]["issues"] if i.get("abx"))
drug = iss["abx"][0].split()[0]
iss["abx"][0] = "%s IV q8h 01/09-04/09, q12h 04/09-" % drug
sp = os.path.join(fd, "state_new.json")
json.dump(state, open(sp, "w"))
args = [os.path.join(I, "idp11.py"), "feed", sp, os.path.join(D2, "out", "census.json"), "MISSING", "MISSING", now, os.path.join(fd, "o1"),
        "--date", "2026-09-07"]
r1 = subprocess.run([PY] + args, capture_output=True, text=True)
desired = json.load(open(os.path.join(fd, "o1", "feed_desired.json")))
ab = desired["Feed Antimicrobials"]
mine = [x for x in ab if x[0] == pid and x[1] == drug]
ok("s5_feed_row_segments", r1.returncode == 0 and len(mine) == 1 and mine[0][7] == "01/09/26 | IV |  | q8h ; 04/09/26 | IV |  | q12h" and mine[0][4] == "'01/09" and all(len(x) == 8 for x in ab), (r1.stdout + r1.stderr)[-800:] + json.dumps(mine))
H6 = ["pid", "Drug", "Line", "Issue", "Start", "End", "Running", "Updated"]
json.dump({"values": [H6] + [x[:7] + ["'06/09/26"] for x in ab]}, open(os.path.join(now, "antimicrobials.json"), "w"))
args[7] = os.path.join(fd, "o2")
r2 = subprocess.run([PY] + args, capture_output=True, text=True)
ops = json.load(open(os.path.join(fd, "o2", "ops.json")))
aops = [o for o in ops if o["range"].startswith("'Feed Antimicrobials'")]
wrote = [v for o in aops[1:] for v in o["values"]]
chg = [v for o in ops if o["range"].startswith("'Feed Changes'") for v in o["values"] if v[2] == "Feed Antimicrobials"]
ok("s5_schema6_tab_migrates", r2.returncode == 0 and aops[0] == {"range": "'Feed Antimicrobials'!A1:I1", "values": [X.TABS["Feed Antimicrobials"][0]]}
   and len(wrote) == len(ab) and all(len(v) == 9 and v[7] == "07/09/26" for v in wrote)
   and sorted(v[:7] + v[8:] for v in wrote) == sorted(ab) and not chg, (r2.stdout + r2.stderr)[-600:] + json.dumps(aops[:2])[:900] + json.dumps(chg)[:600])
# the tab as written: feedcheck matches (Updated is found by its header, not taken as the last column)
for t, (hdr, nkey, fname) in X.TABS.items():
    ui = X.stamp_at(hdr)
    json.dump({"values": [hdr] + [x[:ui] + ["'07/09/26"] + x[ui:] for x in desired[t]]}, open(os.path.join(now, fname + ".json"), "w"))
r3 = subprocess.run([PY, os.path.join(I, "idp11.py"), "feedcheck", os.path.join(fd, "o1", "feed_desired.json"), now, "--date", "2026-09-07"],
                    capture_output=True, text=True)
ok("s5_feedcheck_matches", r3.returncode == 0 and "FEED MATCH" in r3.stdout, r3.stdout + r3.stderr)
r4 = subprocess.run([PY] + args, capture_output=True, text=True)
ops = json.load(open(os.path.join(fd, "o2", "ops.json")))
ok("s5_rerun_writes_nothing_on_the_tab", r4.returncode == 0 and not [o for o in ops if o["range"].startswith("'Feed Antimicrobials'")]
   and "Feed Antimicrobials 0" in r4.stdout, r4.stdout + r4.stderr)
EXP = load("export_s", os.path.join(I, "export.py"))
ok("s5_export_columns", EXP.TABLES["abx_segments"][-4:] == ["route", "freq", "change", "restart"]
   and EXP.TABLES["abx_courses"][-4:] == ["phase_start", "phase_days", "phase_freq", "n_phases"])

# ======================================================================= D1 against the code before the change (pinned)
ref = pinned_tree.BEFORE_SEGMENTS
MAIN = pinned_tree.extract(_REPO, ref, os.path.join(W, "main_tree"), paths=("idp/idp", "tools"))
if MAIN:
    old_r = load("old_render", os.path.join(MAIN, "render.py"))
    old_w = load("old_render_wa", os.path.join(MAIN, "render_wa.py"))
    old_10 = load("old_idp10", os.path.join(MAIN, "idp10.py"))
    LINES = []
    for t in ["OD", "BID", "TID", "QID", "q6h", "q8h", "q12h", "q24h", "q48h", "x1", "weekly", "?", "TIW", "BIW"]:
        for seg in ["01/12-", "01/12-07/12", "~29/11-03/12, 05/12-", "x1 03/12", "?-", "01/12-03/12, 05/12-07/12", "20/12-",
                    "28/12-03/01", "03/09-", "15/11-20/11, x1 22/11"]:
            LINES += ["Mero IV %s %s" % (t, seg), "Bactrim PO %s %s (proph)" % (t, seg), "Fluco %s %s" % (t, seg)]
    LINES += ["Vanco IV x1 x1 03/09", "Pip IV q6h 18/09-25/09", "Mero 01/12-", "Tige IV 19/10", "Mero IV q8h", "Mero IV q8h 01/12- (a, b)"]
    for day in ("2026-12-07", "2026-01-02", "2026-09-07"):
        d = [(l, day) for l in LINES if old_r.abx_line(l, day) != render.abx_line(l, day)
             or old_w.rx_short([l], day) != render_wa.rx_short([l], day) or old_w.drug_text(l, day) != render_wa.drug_text(l, day)]
        ok("d1_old_lines_render_the_same_%s" % day, not d and len(LINES) > 400, d[:3])
    d = [l for l in LINES if old_10.abx_row(l) != X10.abx_row(l)]
    ok("d1_old_lines_same_abx_row", not d, d[:3])
    old_ar = load("old_ams_rows", os.path.join(MAIN, "ams_rows.py"))
    d = [l for l in LINES if old_ar.parse_abx(l) != AR.parse_abx(l)]
    ok("d1_old_lines_same_ams_rows_parse", not d, d[:3])

    def outputs(d):
        res = {}
        for root, dirs, fs in os.walk(d):
            dirs[:] = [x for x in dirs if x != "stage_logs"]
            for f in fs:
                res[os.path.relpath(os.path.join(root, f), d)] = open(os.path.join(root, f), "rb").read()
        return res

    def stage_run(tk, args, name, edit=None):
        d = os.path.join(W, name)
        shutil.copytree(STAGE, d)
        if edit:
            edit(d)
        r = subprocess.run([PY, os.path.join(tk, "run.py")] + args + ["--work", d], capture_output=True, text=True)
        return r.returncode, outputs(d), r.stdout + r.stderr

    for stage, args in (("prep", ["prep", "--date", "2026-09-07"]),
                        ("build", ["build", "--date", "2026-09-07", "--long-date", "07 September 2026"])):
        m1, m2, b = (stage_run(MAIN, args, stage + "_main1"), stage_run(MAIN, args, stage + "_main2"), stage_run(I, args, stage + "_branch"))
        noisy = {k for k in set(m1[1]) | set(m2[1]) if m1[1].get(k) != m2[1].get(k)}
        diffb = sorted(k for k in set(m1[1]) | set(b[1]) if k not in noisy and m1[1].get(k) != b[1].get(k))
        print("DIFF vs %s (%s): %d files compared, %d time-stamped files left out, %d differences"
              % (ref[:7], stage, len(set(m1[1]) - noisy), len(noisy), len(diffb)))
        ok("d1_%s_byte_identical" % stage, m1[0] == b[0] == 0 and not diffb, (m1[0], b[0], diffb, b[2][-600:]))
    # one changed line written into the stage (the new patient's course of the day): only that drug's lines move
    OLDL, NEWL = "'Augmentin PO BID 01/09-'", "'Augmentin PO TID 01/09-04/09, BID 04/09-'"

    def edit(d):
        p = os.path.join(d, "synth_delta.py")
        s = open(p, encoding="utf-8").read()
        assert OLDL in s, "fixture line not found"
        open(p, "w", encoding="utf-8").write(s.replace(OLDL, NEWL))
    bargs = ["build", "--date", "2026-09-07", "--long-date", "07 September 2026"]
    c = stage_run(I, bargs, "build_change", edit)
    u = stage_run(I, bargs, "build_plain")
    ok("d1_change_build_ok", c[0] == 0, c[2][-800:])
    for f in ("out/whatsapp.txt", "out/recap_email.txt"):
        a, b = u[1][f].decode().split("\n"), c[1][f].decode().split("\n")
        moved = [(x, y) for x, y in zip(a, b) if x != y]
        ok("d1_change_only_that_drug_%s" % os.path.basename(f), len(a) == len(b) and moved
           and all("Augmentin" in x and "Augmentin" in y for x, y in moved)
           and any("Augmentin PO TID 01/09-04/09, BID 04/09- D6 (BID D3)" in y for _, y in moved), moved or (len(a), len(b)))
    rj = json.loads(c[1]["out/render.json"])
    lines = [l for p in rj["patients"] for l in p["lines_docx"] if l.startswith("   Augmentin")]
    ok("d1_change_handout_line", lines == ["   Augmentin PO TID 01/09-04/09, BID 04/09- D6 (BID D3)"], lines)
    ru = json.loads(u[1]["out/render.json"])
    ok("d1_change_other_patients_same", [p for p in ru["patients"] if not any("Augmentin" in l for l in p["lines_docx"])]
       == [p for p in rj["patients"] if not any("Augmentin" in l for l in p["lines_docx"])])
else:
    print(pinned_tree.skip_note(ref, "d1"))

print("SEGMENTS TESTS OK")
