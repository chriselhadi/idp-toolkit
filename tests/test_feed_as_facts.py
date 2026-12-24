#!/usr/bin/env python3
"""Feed Patients CrCl and Weight come from the AS list of the day only, never from the AMS block (Chris 22.12.2026).
Invented patients only.

Usage: test_feed_as_facts.py <toolkit idp/idp dir> <workdir>
Prints "CHECK <name> OK" per check; exit 1 on the first failure; "FEED AS FACTS TESTS OK" at the end.

  A  idp11 feed: the AS row (by MRN) wins over the AMS block; an empty AS cell, no AS row, a name match under another
     MRN and an AS list missing today (even with a list file left in in/, or a list or delta of another date) leave the cells empty; a departed patient still
     on the AS list keeps them; the Meta note says so
  B  parse_as: grams and pounds read in kg, kg or no unit as given, 0 or another unit empty; over a patient's rows the CrCl with the
     newest date in its text and the weight of the newest order, an empty first row or a 0 weight passed over
  M  mutants: the AMS block's CrCl or weight put back, the as_missing test dropped
  D  against the code before (pinned_tree.BEFORE_FEED_AS_FACTS): the same rows but for these two columns
"""
import importlib.util, json, os, shutil, subprocess, sys

I, W = os.path.abspath(sys.argv[1]), sys.argv[2]
_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if not os.path.isabs(W) or os.path.abspath(W).startswith(_REPO + os.sep) or os.path.abspath(W) in (_REPO, "/"):
    sys.exit("refusing workdir %r: give an absolute path outside the repository (it is deleted first)" % W)
shutil.rmtree(W, ignore_errors=True)
os.makedirs(W)
sys.path.insert(0, os.path.join(_REPO, "tests"))
sys.path.insert(0, I)
import pinned_tree  # noqa: E402
import parse_as  # noqa: E402

D = "2026-12-22"


def ok(name, cond, detail=""):
    if not cond:
        print("CHECK %s FAILED%s" % (name, (": " + str(detail)[-2000:]) if detail else ""))
        sys.exit(1)
    print("CHECK %s OK" % name)


def J(name, o):
    p = os.path.join(W, name)
    json.dump(o, open(p, "w", encoding="utf-8"))
    return p


def rec(name, mrn, active=True):
    r = {"name": name, "mrn": mrn, "active": active, "first_seen": "2026-12-01", "last_seen": D if active else "2026-12-21",
         "synth": {"one_liner": "60M, test"}}
    return r if active else dict(r, archive_note_sent=D)


PATS = {"P1": rec("Alpha Invented", "0900001"), "P2": rec("Bravo Invented", "900002"), "P3": rec("Charlie Invented", "900003"),
        "P4": rec("Delta Invented", "900004"), "P5": rec("Echo Invented", "900005", active=False),
        "P6": rec("Foxtrot Invented", ""), "P7": rec("Golf Invented", "900007", active=False), "P8": rec("Hotel Invented", "")}
state = J("state.json", {"date": D, "patients": PATS})
census = J("census.json", {"patients": [dict({"pid": k, "name": r["name"], "mrn": r["mrn"], "tags": []},
                                             **({"as_age_mrn": "999999", "as_crcl": "11"} if k == "P4" else {}),
                                             **({"as_age_mrn": "900006"} if k == "P6" else {})) for k, r in PATS.items() if r["active"]]})
AMS_ROW = [""] * 34
AMS_ROW[8], AMS_ROW[10] = "99 kg", "33"       # as ams_blocks.json: weight, CrCl
ams = J("ams_blocks.json", {"patients": {k: {"rows": [AMS_ROW]} for k in PATS}})
row = lambda mrn, crcl, w: {"mrn": mrn, "name": "x", "crcl": crcl, "weight_kg": w, "orders": []}
CX1, CX2 = "108.03  mL/min ( 21.12.2026 08:15 )", "197.44  mL/min/1.73m2 ( 21.12.2026 08:15 )"   # as the list writes them
as_today = J("as_today.json", {"list_date": D, "patients": [
    row("900001", CX1, "70"), row("900002", "", ""), row("999999", "12", "13"), row("0900005", CX2, "1.45"),
    row("900006", "50", "60"), row("0", "1", "2")]})
present, missing = J("delta.json", {"computed": True}), J("delta_missing.json", {"as_missing": True})
now = os.path.join(W, "now")
os.makedirs(now)


def feed(tree, out, asl=as_today, delta=present):
    r = subprocess.run([sys.executable, os.path.join(tree, "idp11.py"), "feed", state, census, ams, "MISSING", now, os.path.join(W, out),
                        "--date", D, "--as-today", asl, "--delta", delta], capture_output=True, text=True)
    ok("runs_" + out, r.returncode == 0, r.stdout + r.stderr)
    return {x[0]: x for x in json.load(open(os.path.join(W, out, "feed_desired.json")))["Feed Patients"]}


sp = importlib.util.spec_from_file_location("idp11_af", os.path.join(I, "idp11.py"))
X = importlib.util.module_from_spec(sp)
sp.loader.exec_module(X)
CR, WT = (X.TABS["Feed Patients"][0].index(h) for h in ("CrCl", "Weight"))
facts = lambda rows: {k: (X.bare(r[CR]), X.bare(r[WT])) for k, r in rows.items()}
NONE = {k: ("", "") for k in PATS}
WANT = dict(NONE, P1=(CX1, "70"), P5=(CX2, "1.45"), P6=("50", "60"))

# ======================================================================= A the feed cells
new = feed(I, "new")
got = facts(new)
ok("a_as_row_wins_over_the_ams_block", got["P1"] == WANT["P1"], got)
ok("a_empty_as_cell_stays_empty", got["P2"] == ("", ""), got)
ok("a_no_as_row_empty", got["P3"] == got["P7"] == ("", ""), got)
ok("a_name_match_under_another_mrn_gives_nothing", got["P4"] == ("", ""), got)
ok("a_leading_zero_mrn_on_either_side", PATS["P1"]["mrn"] == "0900001" and got["P1"] == (CX1, "70") and got["P5"] == (CX2, "1.45"), got)
ok("a_departed_on_the_as_list", new["P5"][3].startswith("Off service") and got["P5"] == WANT["P5"], new["P5"])
ok("a_unknown_mrn", got["P6"] == WANT["P6"] and got["P8"] == ("", ""), got)
ok("a_no_as_list_all_empty", facts(feed(I, "none", "MISSING", "MISSING")) == NONE)
ok("a_as_missing_ignores_a_file_left_over", facts(feed(I, "missing", delta=missing)) == NONE)
ok("a_delta_of_another_list_date", facts(feed(I, "stale", delta=J("d_stale.json", {"computed": True, "today_date": "2026-12-21"}))) == NONE)
ok("a_delta_of_this_list_or_not_computed", all(facts(feed(I, "d%d" % i, delta=J("d%d.json" % i, d))) == WANT for i, d in enumerate((
    {"computed": True, "today_date": D}, {"computed": False, "reason": "no earlier AS list in state"}))))
OLD_LIST = J("as_old.json", dict(json.load(open(as_today)), list_date="2026-12-21"))   # yesterday's list, run today
OLD_DELTAS = {"computed_against_an_earlier_day": {"computed": True, "yday_date": "2026-12-20", "today_date": "2026-12-21"},
              "same_day_refused": {"computed": False, "reason": "same-day comparison refused: list 2026-12-21 vs baseline 2026-12-21"},
              "no_baseline": {"computed": False, "reason": "no earlier AS list in state"}}
for k, d in OLD_DELTAS.items():
    ok("a_old_list_" + k, facts(feed(I, "old_" + k, OLD_LIST, J("d_%s.json" % k, d))) == NONE)
ok("a_meta_note", "CrCl and Weight (kg) come from the AS list of the day only" in X.META_NOTE
   and "CrCl and weight come from the live AMS" not in X.META_NOTE)

# ======================================================================= B the weight's unit
HDR = ["MRN", "Patient Name", "Patient Weight", "Patient Weight Unit", "Description of Order", "Creatinine clearance"]
OLDER = "90.00  mL/min ( 19.12.2026 08:15 )"
AT = "%s  mL/min ( %s )"


def units(pa):
    tab = lambda w, u: pa.build_patients(pa.table_rows([HDR, ["900001", "Alpha Invented", w, u, "MEROPENEM IV", "80"]]))[0]["weight_kg"]
    return [tab(w, u) for w, u in (("70", "KG"), ("0.72", "KG"), ("70", ""), ("1450", "G"), ("3120.0", "Grams"), ("", "G"), ("1,450", "G"), ("1450,5", "G"),
                                   ("150", "LB"), ("155.5", "lbs"), ("0", "KG"), ("0.00", ""), ("-5", "KG"), ("0", "LB"), ("11", "ST"))]


def rows_cases(pa):
    """{case: right?} over a patient's several rows, each (CrCl, weight, Valid From)."""
    def r(*rs):
        t = [HDR + ["Valid From Date"]] + [["900001", "Alpha Invented", w, "KG", "MEROPENEM IV", c, v] for c, w, v in rs]
        p = pa.build_patients(pa.table_rows(t))[0]
        return p["crcl"], p["weight_kg"]
    nov, dec = (AT % ("50", "30.11.2026 09:00"), "70", "30/11/2026"), (AT % ("60", "01.12.2026 09:00"), "72", "01/12/2026")
    early, late = AT % ("50", "21.12.2026 9:05"), AT % ("60", "21.12.2026 10:05")
    two = AT % ("60", "21.12.2026 ), before ( 01.12.2026")
    return {"later_row_differs": r((OLDER, "70", "19/12/2026"), (CX1, "72", "21/12/2026")) == (CX1, "72")
                                 == r((CX1, "72", "21/12/2026"), (OLDER, "70", "19/12/2026")),
            "first_row_empty": r(("", "", "21/12/2026"), (CX2, "70", "19/12/2026")) == (CX2, "70"),
            "no_dates_first_non_empty": r(("80", "70", ""), ("81", "71", "")) == ("80", "70") and r(("", "", "")) == ("", ""),
            "empty_then_undated": r(("", "", ""), ("80", "70", "")) == ("80", "70"),
            "month_boundary": r(nov, dec) == r(dec, nov) == dec[:2],
            "same_day_by_time": r((early, "", ""), (late, "", ""))[0] == r((late, "", ""), (early, "", ""))[0] == late
                                and r((AT % ("50", "21.12.2026"), "", ""), (early, "", ""))[0] == early,
            "newest_of_two_dates_in_a_text": r((OLDER, "", ""), (two, "", ""))[0] == two,
            "zero_weight_never_wins": r(("", "70", "19/12/2026"), ("", "0", "21/12/2026"))[1] == "70"}


ok("b_units", units(parse_as) == ["70", "0.72", "70", "1.45", "3.12", "", "1.45", "", "68", "70.5", "", "", "", "", ""], units(parse_as))
for k, v in rows_cases(parse_as).items():
    ok("b_" + k, v)

# ======================================================================= M mutants
SRC = open(os.path.join(I, "idp11.py"), encoding="utf-8").read()
for name, a, b, kw in (("ams_crcl", 'asp.get("crcl") or ""', 'asp.get("crcl") or a(10)', {}),
                       ("ams_weight", 'asp.get("weight_kg") or ""', 'asp.get("weight_kg") or a(8)', {}),
                       ("list_date", ' or (asl or {}).get("list_date") != a.date:', ":", {"asl": OLD_LIST, "delta": J("d_nb.json", OLD_DELTAS["no_baseline"])}),
                       ("as_missing", 'dl.get("as_missing") or dl', 'dl', {"delta": missing})):
    ok("m_once_" + name, SRC.count(a) == 1, SRC.count(a))
    mt = os.path.join(W, "mut_" + name)
    shutil.copytree(I, mt, ignore=shutil.ignore_patterns("__pycache__"))
    open(os.path.join(mt, "idp11.py"), "w", encoding="utf-8").write(SRC.replace(a, b))
    ok("m_killed_" + name, facts(feed(mt, "out_" + name, **kw)) != (NONE if kw else WANT))
PSRC = open(os.path.join(I, "parse_as.py"), encoding="utf-8").read()
for name, a, b in (("crcl_raw_date", "key=newest_date", 'key=lambda t: "".join(re.findall(r"[0-9.]{10}", t)[:1])'),
                   ("valid_from_raw", 'ws = [(parse_date(r.get("valid_from", "")) or ""', 'ws = [(r.get("valid_from", "")'),
                   ("min_date", 'return max(("%s %s"', 'return min(("%s %s"'),
                   ("empty_crcl_kept", 'for r in rs if r.get("crcl"))', "for r in rs)"),
                   ("no_time", "(parse_date(d), t.zfill(len(t) + (t.find(\":\") == 1)))", '(parse_date(d), "")'),
                   ("zero_weight", 'if re.match(r"-|0+', 'if re.match(r"-|x0+')):
    ok("m_once_" + name, PSRC.count(a) == 1, PSRC.count(a))
    mp = os.path.join(W, "parse_as_%s.py" % name)
    open(mp, "w", encoding="utf-8").write(PSRC.replace(a, b))
    ms = importlib.util.spec_from_file_location("parse_as_" + name, mp)
    mm = importlib.util.module_from_spec(ms)
    ms.loader.exec_module(mm)
    ok("m_killed_" + name, not all(rows_cases(mm).values()), rows_cases(mm))

# ======================================================================= D only these two columns change
OLD = pinned_tree.extract(_REPO, pinned_tree.BEFORE_FEED_AS_FACTS, os.path.join(W, "before_tree"))
if OLD:
    old = feed(OLD, "old")
    ok("d_before_was_the_ams_block", set(facts(old).values()) == {("33", "99 kg")}, facts(old))
    cut = lambda rows: {k: [v for i, v in enumerate(r[:29]) if i not in (CR, WT)] for k, r in rows.items()}   # [:29]: before Earlier pid(s), 24.12.2026
    ok("d_other_columns_identical", cut(old) == cut(new))
    o, n = (json.load(open(os.path.join(W, d, "feed_desired.json"))) for d in ("old", "new"))
    ok("d_other_tabs_identical", all(o[t] == n[t] for t in o if t != "Feed Patients") and set(o) == set(n))
else:
    print(pinned_tree.skip_note(pinned_tree.BEFORE_FEED_AS_FACTS, "d"))

print("FEED AS FACTS TESTS OK")
