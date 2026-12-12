#!/usr/bin/env python3
"""Course segments across the new year (08.12.2026). Synthetic text only.

Usage: test_year_boundary.py <toolkit idp/idp dir> <workdir> <stage dir of test_stages.py>
Prints "CHECK <name> OK" per check; exit 1 on the first failure; "YEAR BOUNDARY TESTS OK" at the end.

A segment's start is read against today (the year that puts it at most 31 days ahead and less than 330 days back,
datamodel.parse_day's rule); its end against its OWN start (the same year, else the next). Every place that resolves
the dd/mm dates of a course segment uses that rule: validate_synth (segment order), datamodel.parse_abx (export and the
data model), render.seg_days (day counts), render_wa.days and render_wa.seg_bounds (Recap day counts and start order).
  Y1  today 05/01/2027: 20/12-03/01, 28/12-02/01, an open segment started 20/12, 01/12-15/12, a start-order list
  Y2  today 31/12/2026: 28/12-02/01 and 20/12-03/01 (ends after today), an open segment started 20/12
  Y3  validate_synth: a segment crossing the new year is no error (main stopped the build: 'segment ends before it
      starts'); a reversed segment that cannot cross the new year (10/12-05/12) still is; an end over 31 days ahead
      reads as ahead (04/09-15/10 on 07/09)
  Y4  (review 10.12.2026) a start after today adds 0 days (no negative count); a start 11 months ago is in the past
      (window: at most 7 days ahead, less than 358 days back), never a date ahead
  Y5  29/02 in a year without it: no end found in a later leap year, the course is not read as running (parse_ok
      False, 0 days), validate_synth errors; in a leap year it reads
  Y6  a wrapped end at most 183 days after its start (28/12-02/01 reads, 01/06-02/01 does not and is an error)
  D1  against the code before the change (commit pinned in tests/pinned_tree.py): run.py prep and build on the stage
      (2026 dates) give the same files
"""
import datetime as dt, os, shutil, subprocess, sys, types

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
import datamodel  # noqa: E402
import render  # noqa: E402
import render_wa  # noqa: E402
import validate_synth  # noqa: E402
import pinned_tree  # noqa: E402


def ok(name, cond, detail=""):
    if not cond:
        print("CHECK %s FAILED%s" % (name, (": " + str(detail)[-2500:]) if detail else ""))
        sys.exit(1)
    print("CHECK %s OK" % name)


def segs(line):
    return validate_synth.ABX_RE.match(line).group("segs")


def table(today):
    """One row per (line, expected days, expected first start ISO, expected last stop ISO or None)."""
    if today == "2027-01-05":
        return [("Mero IV q8h 20/12-03/01", 14, "2026-12-20", "2027-01-03"),
                ("Ceftriax IV OD 28/12-02/01", 5, "2026-12-28", "2027-01-02"),
                ("Piptazo IV q6h 20/12-", 16, "2026-12-20", None),
                ("Vanco IV q12h 01/12-15/12", 14, "2026-12-01", "2026-12-15"),
                ("Fluco PO OD 20/12-24/12, 02/01-", 7, "2026-12-20", None)]
    return [("Ceftriax IV OD 28/12-02/01", 5, "2026-12-28", "2027-01-02"),
            ("Mero IV q8h 20/12-03/01", 14, "2026-12-20", "2027-01-03"),
            ("Piptazo IV q6h 20/12-", 11, "2026-12-20", None)]


for tag, today in (("y1", "2027-01-05"), ("y2", "2026-12-31")):
    ref = dt.date.fromisoformat(today)
    rows = table(today)
    got = [(ln, render.seg_days(segs(ln), today), render_wa.days(segs(ln), today)) for ln, *_ in rows]
    ok("%s_day_counts_render_and_recap" % tag, all(r == w == d for (_l, r, w), (_l2, d, _a, _b) in zip(got, rows)), got)
    got = [(ln, render_wa.seg_bounds(segs(ln), today)) for ln, *_ in rows]
    ok("%s_recap_bounds" % tag, all(b == (a, z) for (_l, b), (_l2, _d, a, z) in zip(got, rows)), got)
    recs = [(ln, datamodel.parse_abx(ln, ref)) for ln, *_ in rows]
    ok("%s_datamodel_and_export" % tag, all(r["days"] == d and r["start"] == a and r["stop"] == z and r["running"] == (z is None)
                                            for (_l, r), (_l2, d, a, z) in zip(recs, rows)),
       [(ln, r["days"], r["start"], r["stop"]) for ln, r in recs])
ok("y1_start_order_across_the_new_year", render_wa.rx_short(["Mero IV q8h 02/01-", "Piptazo IV q6h 20/12-"], "2027-01-05")
   == "Piptazo 20/12-; Mero 02/01-")


# ======================================================================= Y3 validate_synth
def seg_errors(lines, today):
    pid = "P0001"
    e = {"name": "Alpha Year Tester", "one_liner": "70M, HTN; adm 15/12 via ER, 7th fl; IM: none active.",
         "updates": ["new to service today"], "issues": [{"dx": "Pneumonia (15/12) | x | improving", "abx": list(lines)}],
         "abx_other": [], "micro": [], "vitals": ["afebrile | no pressors | RA"], "pendings": [], "log_im": "", "log_id": "",
         "id_plan": []}
    mod = types.SimpleNamespace(SYNTH={pid: e}, WA={pid: ["70M", "1. Pneumonia", "Plan: watch"]})
    census = {"date": today, "patients": [{"pid": pid, "name": "Alpha Year Tester", "room": "701", "group": "7th floor"}]}
    try:
        errors, _w = validate_synth.validate(mod, census, today)
    except Exception as ex:   # an unrelated shape check of this minimal entry: report it
        return ["validate raised %r" % ex]
    return [x for x in errors if "segment ends before it starts" in x or "validate raised" in x or "is not a date" in x]


ok("y3_crossing_segments_are_no_error", seg_errors(["Mero IV q8h 20/12-03/01", "Ceftriax IV OD 28/12-02/01"], "2027-01-05") == []
   and seg_errors(["Ceftriax IV OD 28/12-02/01"], "2026-12-31") == [])
ok("y3_reversed_segment_still_an_error", len(seg_errors(["Mero IV q8h 10/12-05/12"], "2027-01-05")) == 1
   and len(seg_errors(["Mero IV q8h 20/03-05/02"], "2026-09-07")) == 1)
ok("y3_end_far_ahead_reads_ahead", seg_errors(["Ceftriax IV OD 04/09-15/10"], "2026-09-07") == []
   and datamodel.parse_abx("Ceftriax IV OD 04/09-15/10", dt.date(2026, 9, 7))["stop"] == "2026-10-15")

# ======================================================================= Y4 to Y6 (review 10.12.2026)
import segdates  # noqa: E402
D = dt.date
ok("y4_start_after_today_adds_no_days", render.seg_days("12/12-", "2026-12-10") == 0 and render_wa.days("12/12-", "2026-12-10") == 0
   and render.seg_days("01/12-04/12, 12/12-", "2026-12-10") == 3
   and datamodel.parse_abx("Mero IV q8h 12/12-", D(2026, 12, 10))["days"] == 0)
ok("y4_start_eleven_months_ago_is_past", segdates.seg_start("01/01", D(2026, 12, 10)) == D(2026, 1, 1)
   and segdates.seg_start("15/12", D(2026, 12, 10)) == D(2026, 12, 15)
   and segdates.seg_start("20/12", D(2026, 12, 10)) == D(2025, 12, 20)
   and render_wa.seg_bounds("01/01-", "2026-12-10")[0] == "2026-01-01"
   and datamodel.parse_abx("Mero IV q8h 01/01-", D(2026, 12, 10))["start"] == "2026-01-01")
r = datamodel.parse_abx("Mero IV q8h 20/02-29/02", D(2027, 3, 10))
ok("y5_29_02_without_a_leap_year_not_running", segdates.seg_end("29/02", D(2027, 2, 20)) is None
   and segdates.seg_start("29/02", D(2027, 3, 10)) is None
   and r["running"] is False and r["parse_ok"] is False and r["days"] == 0, r)
ok("y5_29_02_in_a_leap_year_reads", segdates.seg_end("29/02", D(2028, 2, 20)) == D(2028, 2, 29)
   and datamodel.parse_abx("Mero IV q8h 20/02-29/02", D(2028, 3, 10))["stop"] == "2028-02-29")
ok("y5_validate_29_02", len(seg_errors(["Mero IV q8h 20/02-29/02"], "2027-03-10")) == 1
   and len(seg_errors(["Mero IV q8h 29/02-"], "2027-03-10")) == 1 and seg_errors(["Mero IV q8h 20/02-29/02"], "2028-03-10") == [],
   (seg_errors(["Mero IV q8h 20/02-29/02"], "2027-03-10"), seg_errors(["Mero IV q8h 29/02-"], "2027-03-10")))
ok("y6_wrap_at_most_183_days", segdates.seg_end("02/01", D(2026, 12, 28)) == D(2027, 1, 2) and segdates.seg_end("02/01", D(2026, 6, 1)) is None
   and segdates.seg_reversed("01/08", "01/02") and not segdates.seg_reversed("20/12", "03/01")
   and len(seg_errors(["Mero IV q8h 01/06-02/01"], "2027-01-05")) == 1)

# ======================================================================= D1 against the code before the change (pinned)
ref = pinned_tree.BEFORE_YEAR_BOUNDARY
MAIN = pinned_tree.extract(_REPO, ref, os.path.join(W, "main_tree"), paths=())
if MAIN:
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
            res[who] = (r.returncode, pinned_tree.without_listed_since(outputs(d)), r.stdout + r.stderr)   # listed_since (10.12.2026) out
        res = pinned_tree.without_wa_format_res(res)   # minus the WA card format (PR 53)
        m1, m2, b = res["main1"], res["main2"], res["branch"]
        noisy = {k for k in set(m1[1]) | set(m2[1]) if m1[1].get(k) != m2[1].get(k)}
        diffb = sorted(k for k in set(m1[1]) | set(b[1]) if k not in noisy and m1[1].get(k) != b[1].get(k))
        print("DIFF vs %s (%s): %d files compared, %d time-stamped files left out, %d differences"
              % (ref[:7], stage, len(set(m1[1]) - noisy), len(noisy), len(diffb)))
        ok("d1_%s_byte_identical" % stage, m1[0] == b[0] == 0 and not diffb, (m1[0], b[0], diffb, b[2][-600:]))
else:
    print(pinned_tree.skip_note(ref, "d1"))

print("YEAR BOUNDARY TESTS OK")
