#!/usr/bin/env python3
"""The frequency module (stage 1 of the dose and frequency design, Chris 07.12.2026). Synthetic text only.

Usage: test_freq.py <toolkit idp/idp dir> <workdir> <stage dir of test_stages.py>
Prints "CHECK <name> OK" per check; exit 1 on the first failure; "FREQ TESTS OK" at the end.

  F1  the design's 107 vectors: free text (layer 2) and reader tokens (layer 1b), canonical tokens (layer 1a)
  F2  must-not-match strings: dates, lab values, durations, words that start with q, nocte and qhs (Q5 undecided)
  F3  classes (q12h = BID ...), the validator: old tokens plus TIW and BIW accepted, non-canonical q<n>h a WARN
  D1  against the code before the change (commit pinned in tests/pinned_tree.py): datamodel's token regex accepts every
      token the old one accepted and only the new forms besides; parse_abx gives the same record for every old line;
      validate_synth's ABX_RE accepts the same old lines; freq_short is unchanged wherever the old map found a
      frequency; run.py prep and build on the stage give the same files
"""
import importlib.util, json, os, shutil, subprocess, sys

I, W, STAGE = os.path.abspath(sys.argv[1]), sys.argv[2], sys.argv[3]
_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if not os.path.isabs(W) or os.path.abspath(W) in (_REPO, os.path.dirname(_REPO), "/") or os.path.abspath(W).startswith(_REPO + os.sep):
    sys.exit("refusing workdir %r: give an absolute path outside the repository (it is deleted first)" % W)
W = os.path.abspath(W)
shutil.rmtree(W, ignore_errors=True)
os.makedirs(W)
PY = sys.executable
sys.path.insert(0, I)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import freq  # noqa: E402
import pinned_tree  # noqa: E402


def ok(name, cond, detail=""):
    if not cond:
        print("CHECK %s FAILED%s" % (name, (": " + str(detail)[-2500:]) if detail else ""))
        sys.exit(1)
    print("CHECK %s OK" % name)


# ======================================================================= F1 the design's vectors (107)
FREE = [("TIW", "TIW"), ("tiw", "TIW"), ("MWF", "TIW"), ("M/W/F", "TIW"), ("Mon/Wed/Fri", "TIW"), ("Mon, Wed and Fri", "TIW"),
        ("Monday/Wednesday/Friday", "TIW"), ("3x/week", "TIW"), ("3x/wk", "TIW"), ("3xweek", "TIW"), ("3 x per week", "TIW"),
        ("3 times a week", "TIW"), ("3 times per week", "TIW"), ("three times weekly", "TIW"), ("thrice weekly", "TIW"),
        ("thrice a week", "TIW"), ("BIW", "BIW"), ("twice weekly", "BIW"), ("2x/week", "BIW"), ("twice a week", "BIW"),
        ("qod", "q48h"), ("q.o.d.", "q48h"), ("every other day", "q48h"), ("q48h", "q48h"), ("Q48HRS", "q48h"), ("q72h", "q72h"),
        ("every 3 days", "q72h"), ("BID", "BID"), ("bid", "BID"), ("twice daily", "BID"), ("twice a day", "BID"), ("2x/day", "BID"),
        ("TID", "TID"), ("TDS", "TID"), ("3x/day", "TID"), ("three times a day", "TID"), ("3 times daily", "TID"), ("QID", "QID"),
        ("4 times a day", "QID"), ("q6h", "q6h"), ("Q6H", "q6h"), ("Q 8 H", "q8h"), ("q8 hrs", "q8h"), ("Q8hrs", "q8h"),
        ("every 12 hours", "q12h"), ("q24h", "OD"), ("Q24H(18)", "OD"), ("Q8H6-14-22", "q8h"), ("Q12H(10-22)", "q12h"),
        ("q18h", "q18h"), ("OD", "OD"), ("once daily", "OD"), ("daily", "OD"), ("once a day", "OD"), ("weekly", "weekly"),
        ("once weekly", "weekly"), ("q1wk", "weekly"), ("x1", "x1"), ("once", "x1"), ("stat", "x1"), ("loading dose", "x1"),
        ("post HD", "postHD"), ("after dialysis", "postHD"), ("biweekly", "?"), ("every 2 weeks", "?"), ("q3wk", "?"),
        ("x7d", None), ("x 7 days", None), ("for 7 days", None), ("D3", None), ("HD3", None), ("POD3", None), ("3/7", None),
        ("1/7", None), ("M/F", None), ("65M/F", None), ("03/12", None), ("3/12-", None), ("Mon-Fri", None), ("Mg 2", None),
        ("WBC 12", None), ("CrCl 30", None), ("HD", None), ("on HD", None), ("q", None), ("Hb 9.8", None), ("x1 week", None),
        ("adm 12/09 w/ 2d fever", None)]
TOK = [("TIW", True, "TIW"), ("MWF", True, "TIW"), ("Mon/Wed/Fri", True, "TIW"), ("3x/week", True, "TIW"), ("3x/wk", True, "TIW"),
       ("q8h", True, "q8h"), ("Q8H", True, "q8h"), ("q24h", True, "OD"), ("daily", True, "OD"), ("qod", True, "q48h"),
       ("x1", True, "x1"), ("x2", True, "x2"), ("?", True, "?"), ("29/08-", False, None), ("1g", False, None), ("IV", False, None),
       ("D3", False, None), ("3/7", False, None), ("OD.", False, None)]
bad = [(s, freq.freq_free(s), want) for s, want in FREE if freq.freq_free(s) != want]
ok("f1_free_text_vectors", not bad and len(FREE) == 88, bad)
bad = [(t, bool(freq.FREQ_RE.match(t)), freq.canon_token(t)) for t, m, c in TOK
       if bool(freq.FREQ_RE.match(t)) != m or freq.canon_token(t) != c]
ok("f1_reader_token_vectors", not bad and len(FREE) + len(TOK) == 107, bad)
ok("f1_canonical_tokens", all(freq.FREQ_CANON_RE.match(t) for t in freq.CANON)
   and not any(freq.FREQ_CANON_RE.match(t) for t in ("MWF", "daily", "q24h", "tid", "x2", "postHD", "Q8H", "q10h")))
ok("f1_reader_canonicalises_each_alias", [freq.canon_token(t) for t in ("QD", "Q24HRS", "M/W/F", "3xweek", "3x/wkly", "QW", "qwk",
                                                                          "ONCE", "postHD", "biw", "q36h")]
   == ["OD", "OD", "TIW", "TIW", "TIW", "weekly", "weekly", "x1", "postHD", "BIW", "q36h"])

# ======================================================================= F2 must not match
NONE = ["12/09", "3/12-20/12", "29/08", "01/12-", "D14", "d5", "HD3", "POD2", "Hb 9.8", "WBC 12.3", "CRP 145", "Na 135",
        "QTc 450", "Q fever", "quit smoking", "qualified", "quarter", "qSOFA 2", "q8", "q2", "x7d", "x 10 days", "for 14 days",
        "1/52", "2/7", "Mon-Fri", "M/F", "65M/F", "nocte", "qhs", "at night", "q.h.s."]
bad = [(s, freq.freq_free(s)) for s in NONE if freq.freq_free(s) is not None]
ok("f2_free_text_must_not_match", not bad, bad)
bad = [s for s in NONE + ["Q fever", "q8", "nocte", "qhs", "TIDE", "ODD", "BIDS", "12/09", "q8h."] if freq.FREQ_RE.match(s)]
ok("f2_reader_token_must_not_match", not bad, bad)
ok("f2_extra_weekly_forms", [freq.freq_free(x) for x in ("Q1W", "q1w", "Q2W", "q3w", "q 4 wks")] == ["weekly", "weekly", "?", "?", "?"])
ok("f2_nocte_qhs_not_recognised", freq.canon_token("nocte") is None and freq.canon_token("qhs") is None
   and freq.freq_free("Fluco nocte") is None and freq.freq_free("Fluco qhs") is None)

# ======================================================================= F3 classes and the validator
ok("f3_classes", [freq.freq_class(t) for t in ("BID", "q12h", "TID", "q8h", "Q8H", "QID", "q6h", "OD", "q24h", "daily", "TIW", "MWF",
                                               "BIW", "weekly", "q48h", "qod", "x1", "x2", "?", "IV")]
   == ["q12h", "q12h", "q8h", "q8h", "q8h", "q6h", "q6h", "OD", "OD", "OD", "TIW", "TIW", "BIW", "weekly", "q48h", "q48h",
       None, None, None, None])
import validate_synth  # noqa: E402
ok_lines = ["Bactrim PO TIW 01/10-", "Fluco PO BIW 01/10-15/10", "Mero IV q8h 01/12-", "Mero IV q24h 01/12-", "Vanco IV x1 x1 03/09",
            "Mero IV ? ?-", "Cipro PO q10h 01/12-"]
bad_lines = ["Bactrim PO MWF 01/10-", "Bactrim PO tiw 01/10-", "Fluco PO daily 01/10-", "Dapto IV postHD 01/10-", "Mero IV nocte 01/12-"]
ok("f3_validator_accepts_old_plus_tiw_biw", all(validate_synth.ABX_RE.match(x) for x in ok_lines)
   and not any(validate_synth.ABX_RE.match(x) for x in bad_lines), [x for x in ok_lines if not validate_synth.ABX_RE.match(x)])
ok("f3_validator_warns_non_canonical", freq.validator_warning("q24h") == "non-canonical frequency q24h: write OD"
   and freq.validator_warning("q10h") == "non-canonical frequency q10h"
   and all(freq.validator_warning(t) is None for t in ("OD", "q8h", "TIW", "BIW", "x1", "?", "weekly", "q48h")))

# ======================================================================= D1 against the code before the change (pinned)
ref = pinned_tree.BEFORE_FREQUENCY
MAIN = pinned_tree.extract(_REPO, ref, os.path.join(W, "main_tree"), paths=())
if MAIN:
    def load(name, path):
        sp = importlib.util.spec_from_file_location(name, path)
        m = importlib.util.module_from_spec(sp)
        sys.path.insert(0, os.path.dirname(path))
        sp.loader.exec_module(m)
        sys.path.pop(0)
        return m
    # old modules loaded from the pinned tree, each in its own namespace
    old_dm = load("old_datamodel", os.path.join(MAIN, "datamodel.py"))
    old_common = load("old_common", os.path.join(MAIN, "common.py"))
    import datamodel, common  # noqa: E402
    # corpus of tokens the old regex accepted, and of strings it refused
    TOKS = (["OD", "od", "Od", "BID", "bid", "TID", "QID", "weekly", "WEEKLY", "daily", "Daily", "?"]
            + ["q%dh" % n for n in range(0, 130)] + ["Q%dH" % n for n in (4, 6, 8, 12, 24, 48)] + ["x%d" % n for n in range(0, 25)]
            + ["X1", "x10", "q100h", "q007h"])
    NEWT = ["TIW", "tiw", "MWF", "M/W/F", "Mon/Wed/Fri", "3x/week", "3x/wk", "3xweek", "3x/weekly", "BIW", "QW", "qwk", "qod", "QD",
            "once", "q8hrs", "Q24HRS", "postHD"]
    REFUSED = ["", "IV", "PO", "1g", "D3", "3/7", "29/08-", "OD.", "q", "q8", "nocte", "qhs", "x", "xx1", "TIDS", "bd", "tds"]
    ok("d1_reader_accepts_every_old_token", all(freq.FREQ_RE.match(t) for t in TOKS if old_dm.FREQ_RE.match(t))
       and all(old_dm.FREQ_RE.match(t) for t in TOKS), [t for t in TOKS if old_dm.FREQ_RE.match(t) and not freq.FREQ_RE.match(t)])
    ok("d1_reader_new_forms_only", all(freq.FREQ_RE.match(t) and not old_dm.FREQ_RE.match(t) for t in NEWT)
       and not any(freq.FREQ_RE.match(t) or old_dm.FREQ_RE.match(t) for t in REFUSED),
       [t for t in NEWT + REFUSED if bool(freq.FREQ_RE.match(t)) != (t in NEWT)])
    # parse_abx on old lines (every old token in a line, segments, notes, AS-only dates)
    LINES = []
    for t in ["OD", "BID", "TID", "QID", "q4h", "q6h", "q8h", "q12h", "q24h", "q48h", "x1", "weekly", "daily", "?", "q36h", "x2"]:
        for seg in ["01/12-", "01/12-07/12", "~29/11-03/12, 05/12-", "x1 03/12", "?-", "01/12-03/12, 05/12-07/12"]:
            LINES += ["Mero IV %s %s" % (t, seg), "Bactrim PO %s %s (proph)" % (t, seg), "Fluco %s %s" % (t, seg)]
    LINES += ["Vanco IV x1 x1 03/09", "Pip IV q6h 18/09-25/09", "Mero 01/12-", "Tige IV 19/10", "Mero IV q8h"]
    import datetime as _dt  # noqa: E402
    REF = _dt.date(2026, 12, 7)
    diff = [(l, old_dm.parse_abx(l, REF), datamodel.parse_abx(l, REF)) for l in LINES
            if old_dm.parse_abx(l, REF) != datamodel.parse_abx(l, REF)]
    ok("d1_parse_abx_same_for_old_lines", not diff and len(LINES) > 250, diff[:3])
    newp = datamodel.parse_abx("Bactrim PO TIW 01/10-15/11", REF)
    oldp = old_dm.parse_abx("Bactrim PO TIW 01/10-15/11", REF)
    ok("d1_parse_abx_reads_tiw_now", newp["freq"] == "TIW" and newp["parse_ok"] and newp["days"] == 45
       and oldp["freq"] == "" and oldp["parse_ok"] is False, (oldp, newp))
    # validate_synth: the old ABX_RE fragment against the new one, on the same lines
    import re  # noqa: E402
    old_vs = open(os.path.join(MAIN, "validate_synth.py"), encoding="utf-8").read()
    old_frag = re.search(r'^FREQ = r"(.+)"$', old_vs, re.M).group(1)
    ROUTE, DATE = r"(IV|PO|IM|inh|IT|SC|PR|topical)", r"~?\d{2}/\d{2}"
    SEG = r"(%s-(%s)?|x1 %s|\?-)" % (DATE, DATE, DATE)
    old_abx = re.compile(r"^(?P<drug>[A-Z][A-Za-z0-9/]*)( (?P<route>%s))? (?P<freq>%s) (?P<segs>%s(, %s)*)( \((?P<note>[^()]*)\))?$"
                         % (ROUTE, old_frag, SEG, SEG))
    ok("d1_validator_pattern_rebuilt_as_before", old_abx.pattern == validate_synth.ABX_RE.pattern.replace(freq.VALIDATOR_FREQ, old_frag))
    diff = [l for l in LINES if old_abx.match(l) and not validate_synth.ABX_RE.match(l)]
    newly = sorted({l.split()[2] for l in LINES + ok_lines if validate_synth.ABX_RE.match(l) and not old_abx.match(l)})
    ok("d1_validator_accepts_every_old_line", not diff and newly == ["BIW", "TIW"], (diff[:3], newly))
    # freq_short: unchanged wherever the old map found a frequency; "?" may now read a new form
    DESCS = ["MERONEM 1 g INJ, I-VENOUS, 1000 MG (MEROPENEM), Q8H5-13-21", "VANCOLON 500MG INJ, I-VENOUS, 1250 MG (VANCOMYCIN), ONCE",
             "PIPERACILLIN 4 g /TAZOBACTAM 0.5g INJ, I-VENOUS, 4.5 G (PIPERACILLIN/TAZOBACTAM), Q6H", "INVANZ 1 g INJ (ERTAPENEM), Q24H(18)",
             "CIPROFLOXACIN 400MG INJ (CIPROFLOXACIN), Q12H", "CEFTRIAXONE 2 g INJ (CEFTRIAXONE), Q24H", "X (FLUCONAZOLE), DAILY",
             "X (FLUCONAZOLE), OD", "X (LINEZOLID), BID", "X (BACTRIM), TID", "X (CASPO), QID", "X (DAPTO), Q48H", "X (VANCO), Q72H",
             "X (DOXY), WEEKLY", "X (Y), Q1W", "X (Y), Q7D", "X (Y), Q36H", "X (Y), Q18H", "X (Y), Q4H", "X (Y), Q10H",
             "X (BACTRIM), THREE TIMES WEEKLY", "X (BACTRIM), MON/WED/FRI", "X (Y), EVERY OTHER DAY", "X (Y), TWICE WEEKLY",
             "X (Y), STAT", "X (Y), PRN", "X (Y)", "X (Y), TDS", "X (Y), BD", "X (Y), Q3WK"]
    diff = [(d, old_common.freq_short(d), common.freq_short(d)) for d in DESCS
            if old_common.freq_short(d) != "?" and old_common.freq_short(d) != common.freq_short(d)]
    newly = {d: common.freq_short(d) for d in DESCS if old_common.freq_short(d) == "?" and common.freq_short(d) != "?"}
    ok("d1_freq_short_same_where_old_found_one", not diff, diff)
    ok("d1_freq_short_reads_new_forms", newly == {"X (BACTRIM), MON/WED/FRI": "TIW", "X (Y), EVERY OTHER DAY": "q48h",
                                                  "X (Y), STAT": "x1", "X (Y), TDS": "TID", "X (Y), BD": "BID"}, newly)
    # the old map's own readings are kept in stage 1 (byte identical), even where the normaliser reads otherwise:
    # listed for the app and for a later, decided change
    KEPT = {"X, THREE TIMES WEEKLY": ("weekly", "TIW"), "X, TWICE WEEKLY": ("weekly", "BIW"), "X, ONCE DAILY": ("x1", "OD"),
            "X, ONCE WEEKLY": ("x1", "weekly"), "X, ONCE A WEEK": ("x1", "weekly"), "X, LOADING DOSE THEN Q12H": ("q12h", "x1")}
    got = {d: (common.freq_short(d), freq.freq_free(d)) for d in KEPT}
    ok("d1_freq_short_old_readings_kept", got == KEPT and all(old_common.freq_short(d) == KEPT[d][0] for d in KEPT), got)
    # the pipelines on the stage: prep and build give the same files (two runs of the pinned code for time stamps)
    def outputs(d):
        res = {}
        for root, dirs, fs in os.walk(d):
            dirs[:] = [x for x in dirs if x != "stage_logs"]
            for f in fs:
                res[os.path.relpath(os.path.join(root, f), d)] = open(os.path.join(root, f), "rb").read()
        return res
    for stage, args in (("prep", ["prep", "--date", "2026-09-07"]),
                        ("build", ["build", "--date", "2026-09-07", "--long-date", "07 September 2026"])):
        res = {}
        for who, tk in (("main1", MAIN), ("main2", MAIN), ("branch", I)):
            d = os.path.join(W, "%s_%s" % (stage, who))
            shutil.copytree(STAGE, d)
            r = subprocess.run([PY, os.path.join(tk, "run.py")] + args + ["--work", d], capture_output=True, text=True)
            res[who] = (r.returncode, outputs(d), r.stdout + r.stderr)
        m1, m2, b = res["main1"], res["main2"], res["branch"]
        noisy = {k for k in set(m1[1]) | set(m2[1]) if m1[1].get(k) != m2[1].get(k)}
        diffb = sorted(k for k in set(m1[1]) | set(b[1]) if k not in noisy and m1[1].get(k) != b[1].get(k))
        print("DIFF vs %s (%s): %d files compared, %d time-stamped files left out, %d differences"
              % (ref[:7], stage, len(set(m1[1]) - noisy), len(noisy), len(diffb)))
        ok("d1_%s_byte_identical" % stage, m1[0] == b[0] == 0 and not diffb, (m1[0], b[0], diffb, b[2][-600:]))
else:
    print(pinned_tree.skip_note(ref, "d1"))

print("FREQ TESTS OK")
