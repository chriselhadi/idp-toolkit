#!/usr/bin/env python3
"""Removed patients with a Cs ID tag: no question, no ID list (Chris 19.12.2026), fictional data only.

A patient removed in the app (now or on an earlier run) who still carries a Cs ID / UC ID row in a handoff was given a
plan by ID: no [membership] re-add question, no Pediatrics "followed by us?" item, not on the ID list; one settled
'not re-entered: ... settled' flag line instead. A roster line or a row whose own DOA is after the removal (a new
admission) keeps today's question. Signed-off tracking (cs_id_offlist) is unchanged.

Usage: test_removed_csid.py <toolkit idp/idp dir> <workdir> [<e2e day-1 dir> <e2e day-2 dir>]
Prints "CHECK <name> OK" per check; exit 1 on the first failure; "REMOVED CSID TESTS OK".

  C   the cases on this toolkit (adult same stay alone, with an AS order, with an email; with a roster line; a new
      admission row; a same-stay row and a new admission row in two docs; a UC ID row; Pediatrics by MRN, same stay,
      new admission (also through the real parser) and with a roster line; an unknown Pediatrics MRN; a plan note
      saying discharged; a DOA on the removal day; no known DOA on an old and a recent removal; a DOA without its year;
      blanks in the DOA; an AS admission date after and before the removal (by MRN, by name for a record with no MRN,
      and for a Pediatrics row; another MRN under the same name; two rows for one record); a settled record whose
      Pediatrics row is asked; an absence drop, a superseded record and a conflicting name with a Pediatrics row; a DOA
      over SAME_STAY_MAX_GAP_DAYS before the removal; a DOA with its year after a blank and a yearless DOA, after the
      removal (adult and Pediatrics) and before a recent removal; 'DOA: dd/mm' through the real parsers (adult and
      Pediatrics, its own doa_noyear field); a time after the date ('dd/mm 2130'); 29/02 with no day last year;
      re-run and the next day)
  M   mutants of match.py, one per new branch: each one fails at least one case
  D   differential against the code before this change (pinned_tree.BEFORE_REMOVED_CSID): on days with no removed
      patient carrying a Cs ID row every output file of match.py is byte-identical (cases, 3 chained days, e2e day 2)
"""
import datetime as dt, json, os, shutil, subprocess, sys

I, W = os.path.abspath(sys.argv[1]), sys.argv[2]
D1, D2 = (sys.argv[3:5] + [None, None])[:2]
_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if not os.path.isabs(W) or os.path.abspath(W).startswith(_REPO + os.sep) or os.path.abspath(W) in (_REPO, "/"):
    sys.exit("refusing workdir %r: give an absolute path outside the repository (it is deleted first)" % W)
shutil.rmtree(W, ignore_errors=True)
os.makedirs(W)
PY = sys.executable
sys.path.insert(0, os.path.join(_REPO, "tests"))
import pinned_tree  # noqa: E402


def ok(name, cond, detail=""):
    if not cond:
        print("CHECK %s FAILED%s" % (name, (": " + str(detail)[-2000:]) if detail else ""))
        sys.exit(1)
    print("CHECK %s OK" % name)


def J(p, o=None):
    if o is None:
        return json.load(open(p, encoding="utf-8"))
    json.dump(o, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


T0 = dt.date(2026, 9, 10)
def iso(n): return (T0 + dt.timedelta(days=n)).isoformat()
def dm(n): d = T0 + dt.timedelta(days=n); return "%02d/%02d" % (d.day, d.month)
def arg(n): return (T0 + dt.timedelta(days=n)).strftime("%d.%m.%Y")
def at(n, hh=9): return "%sT%02d:00:00+00:00" % (iso(n), hh)


def rec(name, mrn, room="704", active=True):
    return {"name": name, "aliases": [], "mrn": mrn, "first_seen": iso(-30), "last_seen": iso(-1), "active": active,
            "archived": None, "archived_reason": "", "abx_history": [], "pendings_state": [],
            "synth": {"_room": room, "_group": "7th floor", "_fellow": "CH", "_tags": [], "one_liner": "60M"}}


def as_pt(name, mrn, room, drugs, start):
    return {"mrn": mrn, "name": name, "room": room, "group": "7th floor", "age": "60", "flags": [], "once_only": False,
            "drugs": sorted(drugs), "standing_drugs": sorted(drugs),
            "orders": [{"drug": d, "freq": "q8h", "valid_from": iso(start), "once": False} for d in drugs]}


def ward(name, room, text, doc="floors", consult=True, uc=False, mrn=None, doa=None):
    return {"doc": doc, "section": "", "room": room, "name": name, "doa": doa, "cells": {"SYNTHESIS": text},
            "text": "SYNTHESIS: " + text, "dated_lines": [], "id_consult": consult, "uc_id": uc, "consults": [], "active": [], "mrn": mrn}


AK = as_pt("Alpha Keeper", "900001", "701", ["Mero"], -5)
RO = "701 Alpha Keeper CH\n705 Nora Kettle CH\n"


def fill(day):
    return [ward("Alpha Keeper", "701", "(%s) ok" % dm(day), consult=False), ward("Nora Kettle", "705", "(%s) ok" % dm(day), consult=False)]


def P0():
    return {"P0001": rec("Alpha Keeper", "900001", "701"), "P0005": rec("Nora Kettle", "800005", "705")}


def RM(n=-3):   # P0004 removed in the app on an earlier run (the state, day n), off the list since
    return dict(P0(), P0004=dict(rec("Mike Member", "800004", active=False), archived=iso(n + 1),
                                 archived_reason="removed by a fellow in the service list (%s)" % iso(n), removed_at=at(n, 18)))


OLDRM = lambda: RM(-20)
NOMRN = lambda: dict(RM(), P0004=dict(RM()["P0004"], mrn=""))   # opened from the roster: no MRN yet   # removed 20 days ago: past SAME_STAY_UNKNOWN_DAYS


def SUP():   # P0004 still marked removed in the app but closed by a readmission (superseded_by) to an inactive record
    return dict(RM(), P0041=dict(rec("Mike Member", "", active=False), archived=iso(-1), archived_reason="absent 2 runs",
                                 first_seen=iso(-2)), P0004=dict(RM()["P0004"], superseded_by="P0041"))


def ABS():   # P0004 dropped for absence (not removed in the app)
    return dict(P0(), P0004=dict(rec("Mike Member", "800004", active=False), archived=iso(-3), archived_reason="absent 2 runs"))


AS_ADM = lambda adm: dict(as_pt("Mike Member", "800004", "712", ["Vanco"], -9), admission_date=adm)   # on yesterday's list too
# one once-only dose today (fails the repeated orders test): new on the list but no AS newcomer, so PR 73's AS admission
# date rule decides (since Chris 20.12.2026 an AS newcomer by repeated orders is back: tests/test_removed_as_readd.py)
AS_ADM1 = lambda adm: dict(AS_ADM(adm), once_only=True, orders=[{"drug": "Vanco", "freq": "once", "valid_from": iso(0), "once": True, "order_no": "S1"}])


def run_match(tree, tag, state, day, roster=RO, wards=None, asl=None, email="", edits=None, yday=None):
    d = os.path.join(W, tag)
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    st = J(os.path.join(W, state, "o", "state_matched.json")) if isinstance(state, str) else \
        {"version": 2, "date": iso(day - 1), "next_pid": 40, "observations": [], "roster_last": None, "patients": state}
    J(os.path.join(d, "state.json"), st)
    J(os.path.join(d, "as.json"), {"list_date": iso(day), "patients": asl if asl is not None else [AK]})
    J(os.path.join(d, "as_yday.json"), {"list_date": iso(day - 1), "patients": yday or [AK]})
    J(os.path.join(d, "wards.json"), fill(day) + list(wards or []))
    J(os.path.join(d, "ams.json"), [])
    open(os.path.join(d, "roster.txt"), "w").write(roster)
    open(os.path.join(d, "email.txt"), "w").write(email)
    J(os.path.join(d, "svc.json"), {"last_edit_at": at(day - 1, 16), "patients": [], "removed": []})
    ex = []
    if edits is not None:
        J(os.path.join(d, "edits.json"), edits)
        ex = ["--edits", os.path.join(d, "edits.json")]
    r = subprocess.run([PY, os.path.join(tree, "match.py"), *(os.path.join(d, f) for f in ("state.json", "as.json", "wards.json", "ams.json")),
                        os.path.join(d, "o"), "--date", arg(day), "--roster", os.path.join(d, "roster.txt"), "--as-yday",
                        os.path.join(d, "as_yday.json"), "--allow-orphans", "--update-text", os.path.join(d, "email.txt"),
                        os.path.join(d, "svc.json"), *ex], capture_output=True, text=True)
    if r.returncode:
        return {"rc": r.returncode, "err": r.stdout + r.stderr}
    o = os.path.join(d, "o")
    qp, pp = os.path.join(o, "membership_q.json"), os.path.join(o, "peds_cs_id.json")
    cen = J(os.path.join(o, "census.json"))
    return {"rc": 0, "dir": o, "census": sorted(p["pid"] for p in cen["patients"]), "off": cen.get("cs_id_offlist") or [],
            "q": [q for q in (J(qp) if os.path.exists(qp) else []) if q.get("pid") == "P0004"],
            "allq": J(qp) if os.path.exists(qp) else [],
            "peds": J(pp) if os.path.exists(pp) else None,
            "flags": open(os.path.join(o, "flags.txt")).read().splitlines()}


SAME = lambda day=0, **k: ward("Mike Member", "712", "Cs ID / (%s) febrile" % dm(day), **k)   # no DOA after the removal
Y = lambda n: "%s/%d" % (dm(n), T0.year)   # a DOA with its year
SPY = lambda n: "%s %d" % (dm(n), T0.year)   # its year after a blank
NEWADM = lambda day=0: ward("Mike Member", "712", "Cs ID / (%s) febrile" % dm(day), doa=Y(day))   # own DOA after the removal
PEDS = lambda day=0, mrn="800004", **k: ward("Mike Member", "NICU7", "Cs ID / stable (%s)" % dm(day), doc="Pediatrics", mrn=mrn, **k)
sys.path.insert(0, I)
import parse_wards  # noqa: E402
PARSED = parse_wards.parse_peds_rows("| NICU 7Mike MemberDr Foo BarCs ID DOB: 03/09/2020DOA: %s/2026MRN: 800004 | hx | stable (%s) | x | y |"
                                     % (dm(0), dm(0)))[0]
# rows THROUGH the real parsers: a DOA as the handoff writes it (a yearless one goes to its own field, doa_noyear)
PW = [parse_wards]   # the parser the parsed cases go through (a mutant swaps it)
APARSE = lambda doa, day=0: PW[0].parse_rows(
    "| \\# \\*\\*Mike Member\\*\\* Room 712 \\*\\*Cs ID\\*\\* \\# \\*\\*DOA: %s\\*\\* MRN: 800004 | hx | 1) Fever (%s) | "
    "Anti-microb: Vanco | pend | febrile (%s) |" % (doa, dm(day), dm(day)), "floors")[0]
PPARSE = lambda doa, day=0: PW[0].parse_peds_rows(
    "| NICU 7Mike MemberDr Foo BarCs ID DOB: 03/09/2020DOA: %sMRN: 800004 | hx | stable (%s) | x | y |" % (doa, dm(day)))[0]
FLAG = "not re-entered: P0004 removed in the app %s, still tagged %s: settled, no question, not on the ID list (Chris 19.12.2026)"
EM = "=== %sT07:00:00Z\nMike Member back with fever, ID consulted again\n" % iso(0)
CASES = {   # name -> (state, day, kwargs)
    "same_stay": (RM, 0, {"wards": [SAME()]}),
    "same_stay_as": (RM, 0, {"wards": [SAME()], "asl": [AK, as_pt("Mike Member", "800004", "712", ["Vanco"], -1)]}),
    "same_stay_email": (RM, 0, {"wards": [SAME()], "email": EM}),
    "same_stay_roster": (RM, 0, {"wards": [SAME()], "roster": RO + "704 Mike Member CH\n"}),
    "new_admission": (RM, 0, {"wards": [NEWADM()]}),
    "uc_id": (RM, 0, {"wards": [SAME(consult=False, uc=True)]}),
    "peds_same_stay": (RM, 0, {"wards": [PEDS()]}),
    "peds_new_admission": (RM, 0, {"wards": [PEDS(doa=Y(0))]}),
    "peds_unknown_mrn": (RM, 0, {"wards": [PEDS(mrn="800099")]}),
    # a same-stay row in one doc and a new admission row in another: the new admission asks
    "two_rows": (RM, 0, {"wards": [SAME(), dict(NEWADM(), doc="icu", room="ICU3")]}),
    # settled by a Pediatrics tag but asked for a roster line: the question, no settled line beside it
    "peds_with_roster": (RM, 0, {"wards": [PEDS()], "roster": RO + "704 Mike Member CH\n"}),
    # a plan note saying discharged in the window: no plan note question for a settled patient
    "same_stay_plan_note": (RM, 0, {"wards": [SAME()], "edits": {"edits": [{"pid": "P0004", "kind": "plan", "at": at(0, 7),
                                                                            "fields": {"Plan": "Discharged home today."}}]}}),
    # DOA on the removal day: a new admission (>=), adult and Pediatrics
    "doa_removal_day": (RM, 0, {"wards": [ward("Mike Member", "712", "Cs ID / (%s) febrile" % dm(0), doa=Y(-3))]}),
    "peds_doa_removal_day": (RM, 0, {"wards": [PEDS(doa=Y(-3))]}),
    # no known DOA: the same stay only within SAME_STAY_UNKNOWN_DAYS of the removal (SAME() above: 3 days); 20 days: asks
    "unknown_doa_old": (OLDRM, 0, {"wards": [SAME()]}),
    "peds_unknown_doa_old": (OLDRM, 0, {"wards": [PEDS()]}),
    # a DOA without its year is unknown; blanks around the separators are read
    "no_year_old": (OLDRM, 0, {"wards": [ward("Mike Member", "712", "Cs ID / (%s) febrile" % dm(0), doa=dm(-25))]}),
    "blanks_old": (OLDRM, 0, {"wards": [ward("Mike Member", "712", "Cs ID / (%s) febrile" % dm(0), doa=Y(-25).replace("/", "/ ", 1))]}),
    # an AS row whose admission date is after the removal: a new admission, the question stays
    "as_admission_new": (RM, 0, {"wards": [SAME()], "asl": [AK, AS_ADM(iso(-1))], "yday": [AK, AS_ADM(iso(-1))]}),
    "as_admission_old": (RM, 0, {"wards": [SAME()], "asl": [AK, AS_ADM(iso(-9))], "yday": [AK, AS_ADM(iso(-9))]}),
    # a record with no MRN: its AS row (new on today's list, so the record takes no MRN from it) matched by name, as the
    # AS loop matches it
    "nomrn_as_admission_new": (NOMRN, 0, {"wards": [SAME()], "asl": [AK, AS_ADM1(iso(-1))]}),   # new on today's list: its MRN not yet on the record
    "nomrn_as_admission_old": (NOMRN, 0, {"wards": [SAME()], "asl": [AK, AS_ADM1(iso(-9))]}),   # new on today's list: its MRN not yet on the record
    # Pediatrics: an AS row with the row's MRN admitted after the removal is a new admission (asks); before: settled
    "peds_as_admission_new": (RM, 0, {"wards": [PEDS()], "asl": [AK, AS_ADM(iso(-1))], "yday": [AK, AS_ADM(iso(-1))]}),
    "peds_as_admission_old": (RM, 0, {"wards": [PEDS()], "asl": [AK, AS_ADM(iso(-9))], "yday": [AK, AS_ADM(iso(-9))]}),
    # settled by an adult same-stay tag while its Pediatrics row (a new admission) is asked: no settled line beside it
    "adult_settled_peds_asked": (RM, 0, {"wards": [SAME(), PEDS(doa=Y(0))]}),
    # the year after a blank ('dd/mm yyyy') and a yearless DOA: on or after the removal (year inferred) a new admission
    "space_year_new": (RM, 0, {"wards": [ward("Mike Member", "712", "Cs ID / (%s) febrile" % dm(0), doa=SPY(0))]}),
    "space_year_old": (OLDRM, 0, {"wards": [ward("Mike Member", "712", "Cs ID / (%s) febrile" % dm(0), doa=SPY(-25))]}),
    "yearless_new": (RM, 0, {"wards": [ward("Mike Member", "712", "Cs ID / (%s) febrile" % dm(0), doa=dm(0))]}),
    "yearless_before_recent": (RM, 0, {"wards": [ward("Mike Member", "712", "Cs ID / (%s) febrile" % dm(0), doa=dm(-10))]}),
    "peds_space_year_new": (RM, 0, {"wards": [PEDS(doa=SPY(0))]}),
    "peds_yearless_new": (RM, 0, {"wards": [PEDS(doa=dm(0))]}),
    # a yearless DOA ('DOA: 10/09') through the real parsers: after the removal asks; before a recent removal settled;
    # before an old removal unknown (asks)
    "parsed_yearless_new": (RM, 0, {"wards": lambda: [APARSE(dm(0))]}),
    "parsed_yearless_before_recent": (RM, 0, {"wards": lambda: [APARSE(dm(-10))]}),
    "parsed_yearless_before_old": (OLDRM, 0, {"wards": lambda: [APARSE(dm(-25))]}),
    "peds_parsed_yearless_new": (RM, 0, {"wards": lambda: [PPARSE(dm(0))]}),
    "peds_parsed_yearless_before_old": (OLDRM, 0, {"wards": lambda: [PPARSE(dm(-25))]}),
    # a time after the date ('10/09 2130') is no year: yearless 10/09, after the removal: asks
    "time_not_year": (RM, 0, {"wards": [ward("Mike Member", "712", "Cs ID / (%s) febrile" % dm(0), doa=dm(0) + " 2130")]}),
    # a DOA over SAME_STAY_MAX_GAP_DAYS before the removal (a new-year slip) is unknown: on an old removal it asks
    "year_slip_old": (OLDRM, 0, {"wards": [ward("Mike Member", "712", "Cs ID / (%s) febrile" % dm(0), doa=Y(-220))]}),
    # a Pediatrics row with the record's MRN but clearly another name: not settled, asked
    "peds_name_conflict": (RM, 0, {"wards": [dict(PEDS(), name="Zed Quillon")]}),
    # a superseded record (closed by a readmission) is never settled through its MRN
    "peds_superseded": (SUP, 0, {"wards": [PEDS()]}),
    # an AS row with the record's name but another MRN is another patient: no new admission from it (settled)
    "as_other_mrn": (RM, 0, {"wards": [SAME()], "asl": [AK, dict(AS_ADM(iso(-1)), mrn="800777")]}),
    # two AS rows matched to one record with no MRN: the newer admission date counts, whatever the order
    "nomrn_two_as_rows": (NOMRN, 0, {"wards": [SAME()], "asl": [AK, AS_ADM1(iso(-1)), dict(AS_ADM1(iso(-9)), mrn="")]}),
    # dropped for absence (not an app removal) with a Pediatrics Cs ID row: not settled, asked
    "absent_peds": (ABS, 0, {"wards": [PEDS()]}),
    # the real Pediatrics parser (its DOA field), a DOA after the removal: asks
    "peds_parsed_new_admission": (RM, 0, {"wards": [dict(PARSED, cells=dict(PARSED.get("cells") or {}))]}),
}


def cases(tree, pre):
    """{case: result} of every case on this toolkit (and its row_doa_iso unit result)."""
    lazy = lambda kw: {f: (x() if callable(x) else x) for f, x in kw.items()}   # parsed rows: through PW[0] now
    return dict({k: run_match(tree, pre + k, v[0](), v[1], **lazy(v[2])) for k, v in CASES.items()}, _unit=unit(tree))


def unit(tree):
    """row_doa_iso on this tree: a time after the date is no year; 29/02 with no day last year is unknown, never a crash."""
    code = ("import sys; sys.path.insert(0, sys.argv[1]); import match as M\n"
            "try:\n    a = M.row_doa_iso({'doa': '29/02'}, '2028-02-26')\nexcept Exception:\n    a = 'crash'\n"
            "print(repr((a, M.row_doa_iso({'doa': '18/12 2130'}, '2026-12-19'), M.row_doa_iso({'doa': '18/12 2130'}, '2026-12-19', need_year=True),"
            " M.row_doa_iso({'doa': '18/12 2026'}, '2026-12-19', need_year=True))))")
    r = subprocess.run([PY, "-c", code, tree], capture_output=True, text=True)
    return r.stdout.strip()


UNIT_OK = repr(("", "2026-12-18", "", "2026-12-18"))


def verdicts(R):
    """{check: bool}: what this change promises, case by case."""
    g = lambda k: R[k] if R[k]["rc"] == 0 else {"census": ["P0004"], "q": [{"evidence": "crash"}], "allq": [{"pid": "P0004"}], "flags": [], "off": [], "peds": None}
    s = g("same_stay")
    so = [o for o in s["off"] if o.get("pid") == "P0004"]
    return {
        "unit_doa": R["_unit"] == UNIT_OK,
        "same_stay_silent": not s["q"] and "P0004" not in s["census"],
        "same_stay_flag": FLAG % (dm(-3), "Cs ID (floors handoff)") in s["flags"],
        "same_stay_signed_off_tracking_kept": len(so) == 1 and so[0].get("doc") == "signed off"
        and any(f.startswith("signed off: P0004 removed in the app") for f in s["flags"]),
        # Chris 20.12.2026: new on the AS list by repeated orders wins: back as a new admission, no question, no settled line
        "same_stay_as_back": not g("same_stay_as")["q"] and "P0004" not in g("same_stay_as")["census"]
        and any(f.startswith("re-entered: ") and "back on the AS list after removal in the app %s" % dm(-3) in f for f in g("same_stay_as")["flags"])
        and not any(f.startswith("not re-entered: P0004") for f in g("same_stay_as")["flags"]),
        "same_stay_email_silent": not g("same_stay_email")["q"],
        "roster_keeps_question": [q["evidence"] for q in g("same_stay_roster")["q"]] == ["handoff"]
        and not any(f.startswith("not re-entered: P0004 removed") for f in g("same_stay_roster")["flags"]),
        "new_admission_keeps_question": [q["evidence"] for q in g("new_admission")["q"]] == ["handoff"]
        and "P0004" not in g("new_admission")["census"],
        "uc_id_flag": not g("uc_id")["q"] and FLAG % (dm(-3), "UC ID (floors handoff)") in g("uc_id")["flags"],
        "peds_same_stay_silent": g("peds_same_stay")["peds"] == [] and FLAG % (dm(-3), "Cs ID (Pediatrics handoff)") in g("peds_same_stay")["flags"],
        "peds_new_admission_asks": [x.get("mrn") for x in g("peds_new_admission")["peds"] or []] == ["800004"],
        "two_rows_asks": [q["evidence"] for q in g("two_rows")["q"]] == ["handoff"],
        "peds_with_roster_no_settled_line": [q["evidence"] for q in g("peds_with_roster")["q"]] == ["roster"]
        and not any(f.startswith("not re-entered: P0004 removed") for f in g("peds_with_roster")["flags"]),
        "plan_note_not_asked": not [q for q in g("same_stay_plan_note")["allq"] if q.get("pid") == "P0004"]
        and FLAG % (dm(-3), "Cs ID (floors handoff)") in g("same_stay_plan_note")["flags"],
        "peds_parsed_new_admission_asks": PARSED.get("doa") and [x.get("mrn") for x in g("peds_parsed_new_admission")["peds"] or []] == ["800004"],
        "doa_removal_day_asks": [q["evidence"] for q in g("doa_removal_day")["q"]] == ["handoff"],
        "peds_doa_removal_day_asks": [x.get("mrn") for x in g("peds_doa_removal_day")["peds"] or []] == ["800004"],
        "unknown_doa_old_asks": [q["evidence"] for q in g("unknown_doa_old")["q"]] == ["handoff"]
        and not any(f.startswith("not re-entered: P0004 removed") for f in g("unknown_doa_old")["flags"]),
        "peds_unknown_doa_old_asks": [x.get("mrn") for x in g("peds_unknown_doa_old")["peds"] or []] == ["800004"],
        "no_year_is_unknown": [q["evidence"] for q in g("no_year_old")["q"]] == ["handoff"],
        "blanks_read": not g("blanks_old")["q"] and FLAG % (dm(-20), "Cs ID (floors handoff)") in g("blanks_old")["flags"],
        "as_admission_new_asks": [q["evidence"] for q in g("as_admission_new")["q"]] == ["handoff"],
        "as_admission_old_silent": not g("as_admission_old")["q"] and FLAG % (dm(-3), "Cs ID (floors handoff)") in g("as_admission_old")["flags"],
        "nomrn_as_admission_new_asks": [q["evidence"] for q in g("nomrn_as_admission_new")["q"]] == ["handoff"],
        "nomrn_as_admission_old_silent": not g("nomrn_as_admission_old")["q"]
        and FLAG % (dm(-3), "Cs ID (floors handoff)") in g("nomrn_as_admission_old")["flags"],
        "peds_as_admission_new_asks": [x.get("mrn") for x in g("peds_as_admission_new")["peds"] or []] == ["800004"],
        "peds_as_admission_old_silent": g("peds_as_admission_old")["peds"] == []
        and FLAG % (dm(-3), "Cs ID (Pediatrics handoff)") in g("peds_as_admission_old")["flags"],
        "no_settled_line_beside_peds_item": [x.get("mrn") for x in g("adult_settled_peds_asked")["peds"] or []] == ["800004"]
        and not g("adult_settled_peds_asked")["q"]
        and not any(f.startswith("not re-entered: P0004 removed") for f in g("adult_settled_peds_asked")["flags"]),
        "space_year_new_asks": [q["evidence"] for q in g("space_year_new")["q"]] == ["handoff"],
        "space_year_old_settled": not g("space_year_old")["q"] and FLAG % (dm(-20), "Cs ID (floors handoff)") in g("space_year_old")["flags"],
        "yearless_new_asks": [q["evidence"] for q in g("yearless_new")["q"]] == ["handoff"],
        "yearless_before_recent_settled": not g("yearless_before_recent")["q"]
        and FLAG % (dm(-3), "Cs ID (floors handoff)") in g("yearless_before_recent")["flags"],
        "peds_space_year_new_asks": [x.get("mrn") for x in g("peds_space_year_new")["peds"] or []] == ["800004"],
        "peds_yearless_new_asks": [x.get("mrn") for x in g("peds_yearless_new")["peds"] or []] == ["800004"],
        "parsed_yearless_captured": APARSE(dm(0)).get("doa") is None and APARSE(dm(0)).get("doa_noyear") == dm(0)
        and PPARSE(dm(0)).get("doa") is None and PPARSE(dm(0)).get("doa_noyear") == dm(0),
        "parsed_yearless_new_asks": [q["evidence"] for q in g("parsed_yearless_new")["q"]] == ["handoff"],
        "parsed_yearless_before_recent_settled": not g("parsed_yearless_before_recent")["q"]
        and FLAG % (dm(-3), "Cs ID (floors handoff)") in g("parsed_yearless_before_recent")["flags"],
        "parsed_yearless_before_old_asks": [q["evidence"] for q in g("parsed_yearless_before_old")["q"]] == ["handoff"],
        "peds_parsed_yearless_new_asks": [x.get("mrn") for x in g("peds_parsed_yearless_new")["peds"] or []] == ["800004"],
        "peds_parsed_yearless_before_old_asks": [x.get("mrn") for x in g("peds_parsed_yearless_before_old")["peds"] or []] == ["800004"],
        "time_not_year_asks": [q["evidence"] for q in g("time_not_year")["q"]] == ["handoff"],
        "year_slip_asks": [q["evidence"] for q in g("year_slip_old")["q"]] == ["handoff"],
        "peds_name_conflict_asks": [x.get("mrn") for x in g("peds_name_conflict")["peds"] or []] == ["800004"]
        and not any(f.startswith("not re-entered:") for f in g("peds_name_conflict")["flags"]),
        "peds_superseded_asks": [x.get("mrn") for x in g("peds_superseded")["peds"] or []] == ["800004"],
        "as_other_mrn_silent": not g("as_other_mrn")["q"] and FLAG % (dm(-3), "Cs ID (floors handoff)") in g("as_other_mrn")["flags"],
        "two_as_rows_newer_counts": [q["evidence"] for q in g("nomrn_two_as_rows")["q"]] == ["handoff"],
        "absent_peds_asks": [x.get("mrn") for x in g("absent_peds")["peds"] or []] == ["800004"]
        and not any(f.startswith("not re-entered:") for f in g("absent_peds")["flags"]),
        "peds_unknown_mrn_asks": [x.get("mrn") for x in g("peds_unknown_mrn")["peds"] or []] == ["800099"]
        and not any(f.startswith("not re-entered:") for f in g("peds_unknown_mrn")["flags"]),
    }


# ======================================================================= C cases on this toolkit
NEW = cases(I, "new_")
for k, v in NEW.items():
    if k != "_unit":
        ok("c_runs_" + k, v["rc"] == 0, v.get("err"))
for k, v in verdicts(NEW).items():
    ok("c_" + k, v, {c: (NEW[c]["q"], NEW[c]["peds"], NEW[c]["flags"][-4:]) if c != "_unit" else NEW[c] for c in NEW})
# a same-day re-run from the run's own state gives the same flags, questions and census
r0 = NEW["same_stay"]
st = J(os.path.join(r0["dir"], "state_matched.json"))
J(os.path.join(W, "rr_state.json"), st)
os.makedirs(os.path.join(W, "rr_src", "o"))
J(os.path.join(W, "rr_src", "o", "state_matched.json"), st)
rr = run_match(I, "rr", "rr_src", 0, wards=[SAME()])
ok("c_rerun_same", rr["rc"] == 0 and (rr["flags"], rr["q"], rr["census"]) == (r0["flags"], r0["q"], r0["census"]), (rr.get("flags"), r0["flags"]))
# the next day the same tag: settled again, never a question
d1 = run_match(I, "next_day", os.path.relpath(os.path.dirname(r0["dir"]), W), 1, wards=[SAME(1)])
ok("c_next_day_still_silent", d1["rc"] == 0 and not d1["q"] and FLAG % (dm(-3), "Cs ID (floors handoff)") in d1["flags"], d1.get("flags"))

# ======================================================================= M mutants: each new branch is needed
SRC = open(os.path.join(I, "match.py"), encoding="utf-8").read()
MUTANTS = [   # (name, snippet, replacement, a check it must fail[, the file: match.py when not given])
    ("same_stay_never", '"same_stay": same_stay(row, removal_date(reg.p[pid]), today),', '"same_stay": False,', "same_stay_silent"),
    ("doa_ignored", '"same_stay": same_stay(row, removal_date(reg.p[pid]), today),', '"same_stay": True,', "new_admission_keeps_question"),
    ("roster_exception_dropped", 'not any(e["kind"] == "roster" or (e["kind"] == "handoff"', 'not any(False or (e["kind"] == "handoff"', "roster_keeps_question"),
    ("as_email_still_asked", 'if any(e.get("same_stay") for e in evs) and', 'if all(e.get("same_stay") for e in evs) and', "same_stay_email_silent"),
    ("peds_state_removals_off", "        if rm in app_rm and same_stay(", "        if False and same_stay(", "peds_same_stay_silent"),
    ("peds_doa_ignored", "if rm in app_rm and same_stay(row, app_rm[rm][1], today) \\",
     "if rm in app_rm and True \\", "peds_new_admission_asks"),
    ("new_admission_row_ignored", ' or (e["kind"] == "handoff" and not e.get("same_stay"))', "", "two_rows_asks"),
    ("settled_line_beside_question", "            continue   # asked today", "            pass   # asked today", "peds_with_roster_no_settled_line"),
    ("plan_note_asked", "removed_today or pid in settled or", "removed_today or", "plan_note_not_asked"),
    ("doa_boundary_gt", '"doa_noyear")}, today)) >= str(rem)[:10] > "":', '"doa_noyear")}, today)) > str(rem)[:10] > "":', "doa_removal_day_asks"),
    ("inferred_doa_ignored", 'if (row_doa_iso(row, today) or row_doa_iso({"doa": row.get("doa_noyear")}, today)) >= str(rem)[:10] > "":', "if False:", "yearless_new_asks"),
    ("space_year_not_read", r"(?:\s*[./-]\s*(\d{2,4})|\s+(\d{4}))?", r"(?:\s*[./-]\s*(\d{2,4})|\s+(\d{4})(?!))?", "space_year_old_settled"),
    ("unknown_always_same_stay", "days <= SAME_STAY_UNKNOWN_DAYS", "days <= 99999", "unknown_doa_old_asks"),
    ("unknown_never_same_stay", "days <= SAME_STAY_UNKNOWN_DAYS", "days < -99999", "same_stay_silent"),
    ("year_not_needed", "    if not m or (need_year and not yr):", "    if not m:", "no_year_is_unknown"),
    ("blanks_not_read", r'm = re.match(r"\s*(\d{1,2})\s*[./-]\s*(\d{1,2})(?:\s*[./-]\s*(\d{2,4})|',
     r'm = re.match(r"\s*(\d{1,2})[./-](\d{1,2})(?:[./-](\d{2,4})|', "blanks_read"),
    ("as_admission_ignored", "        if any(e.get(\"same_stay\") for e in evs) and not as_new \\", "        if any(e.get(\"same_stay\") for e in evs) and True \\", "as_admission_new_asks"),
    ("app_rm_any_inactive", "for k, r in sorted(reg.p.items()) if app_removed(r) and not", "for k, r in sorted(reg.p.items()) if not r.get(\"active\") and not", "absent_peds_asks"),
    ("as_admission_by_mrn_only", 'as_new = max(as_adm.get(mrn_norm(rec.get("mrn")) or "-", ""), as_adm_pid.get(pid, ""))',
     'as_new = max(as_adm.get(mrn_norm(rec.get("mrn")) or "-", ""), "")', "nomrn_as_admission_new_asks"),
    ("peds_as_admission_ignored", 'and not as_adm.get(rm, "") >= app_rm[rm][1] > "" \\', 'and True \\', "peds_as_admission_new_asks"),
    ("settled_line_beside_peds_item", ' or (mrn_norm(reg.p[pid].get("mrn")) or "-") in {mrn_norm(x.get("mrn")) for x in peds_cs}:', ':',
     "no_settled_line_beside_peds_item"),
    ("max_gap_off", "days <= SAME_STAY_MAX_GAP_DAYS:", "days <= 99999:", "year_slip_asks"),
    ("peds_name_unchecked", "                and not name_conflict(row_name", "                and not False and name_conflict(row_name", "peds_name_conflict_asks"),
    ("superseded_kept", 'if app_removed(r) and not r.get("superseded_by") and mrn_norm', 'if app_removed(r) and mrn_norm', "peds_superseded_asks"),
    ("as_mrn_differs_unchecked", 'if pid and not mrn_differs(reg.p[pid].get("mrn"), p.get("mrn")):', "if pid:", "as_other_mrn_silent"),
    ("as_last_row_wins", 'as_adm_pid[pid] = max(as_adm_pid.get(pid, ""), str(p.get("admission_date") or ""))',
     'as_adm_pid[pid] = str(p.get("admission_date") or "")', "two_as_rows_newer_counts"),
    ("noyear_field_ignored", 'or row_doa_iso({"doa": row.get("doa_noyear")}, today)', "or ''", "parsed_yearless_new_asks"),
    ("adult_noyear_not_captured", '        mn = None if md else re.search(', '        mn = None if True else re.search(', "parsed_yearless_new_asks", "parse_wards.py"),
    ("peds_noyear_not_captured", '            if mn:\n                f["doa_noyear"]', '            if False:\n                f["doa_noyear"]', "peds_parsed_yearless_new_asks", "parse_wards.py"),
    ("any_blank_year", 'm.group(4) if m.group(4) and m.group(4).startswith("20") and abs(int(m.group(4)) - t0.year) <= 1 else None',
     "m.group(4)", "time_not_year_asks"),
    ("replace_outside_try", """        if not yr and x > t0 + dt.timedelta(days=2):
            x = x.replace(year=x.year - 1)   # 29/02 has no day last year: unknown
    except ValueError:
        return \"\"
""", """    except ValueError:
        return \"\"
    if not yr and x > t0 + dt.timedelta(days=2):
        x = x.replace(year=x.year - 1)
""", "unit_doa"),
    ("flag_missing", "    for pid in sorted(settled):", "    for pid in sorted(settled)[:0]:", "same_stay_flag"),
]
import importlib.util  # noqa: E402
for name, a, b, must, *fl in MUTANTS:
    fn = (fl or ["match.py"])[0]
    src = open(os.path.join(I, fn), encoding="utf-8").read()
    ok("m_snippet_once_%s" % name, src.count(a) == 1, src.count(a))
    mt = os.path.join(W, "mut_" + name)
    shutil.copytree(I, mt, ignore=shutil.ignore_patterns("__pycache__"))
    open(os.path.join(mt, fn), "w", encoding="utf-8").write(src.replace(a, b))
    if fn == "parse_wards.py":   # the parsed cases go through the mutant parser
        spec = importlib.util.spec_from_file_location("pw_" + name, os.path.join(mt, fn))
        PW[0] = importlib.util.module_from_spec(spec); spec.loader.exec_module(PW[0])
    v = verdicts(cases(mt, "mut_%s_" % name))
    PW[0] = parse_wards
    ok("m_killed_%s" % name, not v[must], v)

# ======================================================================= D differential: nobody removed with a Cs ID row
ref = pinned_tree.BEFORE_REMOVED_CSID
OLD = pinned_tree.extract(_REPO, ref, os.path.join(W, "before_tree"))


def tree_outputs(d):
    return {os.path.relpath(os.path.join(r, f), d): open(os.path.join(r, f), "rb").read() for r, _, fs in os.walk(d) for f in fs}


if OLD:
    DIFF_CASES = {   # no removed patient carries a Cs ID row (or the row is a new admission, which keeps the question)
        "roster": (RM, 0, {"roster": RO + "704 Mike Member CH\n"}),
        # "as" (new on the AS list by repeated orders) left out: back without a question since Chris 20.12.2026
        # (tests/test_removed_as_readd.py compares it with the code before that change)
        "email": (RM, 0, {"email": EM}),
        "none": (RM, 0, {}),
        "new_admission": (RM, 0, {"wards": [NEWADM()]}),
        "census_cs_id": (RM, 0, {"wards": [ward("Nora Kettle", "705", "Cs ID / (%s) ok" % dm(0))]}),
        "new_consult_off_list": (RM, 0, {"wards": [ward("Oscar Lantern", "709", "Cs ID / (%s) new" % dm(0))]}),
        "peds_unknown_mrn": (RM, 0, {"wards": [PEDS(mrn="800099")]}),
        "peds_new_admission": (RM, 0, {"wards": [PEDS(doa=Y(0))]}),
        "doa_removal_day": (RM, 0, {"wards": [ward("Mike Member", "712", "Cs ID / (%s) febrile" % dm(0), doa=Y(-3))]}),
        "unknown_doa_old": (OLDRM, 0, {"wards": [SAME()]}),
        "peds_unknown_doa_old": (OLDRM, 0, {"wards": [PEDS()]}),
        "as_admission_new": (RM, 0, {"wards": [SAME()], "asl": [AK, AS_ADM(iso(-1))], "yday": [AK, AS_ADM(iso(-1))]}),
        "absent_peds": (ABS, 0, {"wards": [PEDS()]}),
        "nomrn_as_admission_new": (NOMRN, 0, {"wards": [SAME()], "asl": [AK, AS_ADM1(iso(-1))]}),   # new on today's list: its MRN not yet on the record
        "peds_as_admission_new": (RM, 0, {"wards": [PEDS()], "asl": [AK, AS_ADM(iso(-1))], "yday": [AK, AS_ADM(iso(-1))]}),
        "year_slip_old": (OLDRM, 0, {"wards": [ward("Mike Member", "712", "Cs ID / (%s) febrile" % dm(0), doa=Y(-220))]}),
        "space_year_new": (RM, 0, {"wards": [ward("Mike Member", "712", "Cs ID / (%s) febrile" % dm(0), doa=SPY(0))]}),
        "yearless_new": (RM, 0, {"wards": [ward("Mike Member", "712", "Cs ID / (%s) febrile" % dm(0), doa=dm(0))]}),
        "peds_yearless_new": (RM, 0, {"wards": [PEDS(doa=dm(0))]}),
        "parsed_yearless_new": (RM, 0, {"wards": [APARSE(dm(0))]}),
        "parsed_yearless_before_old": (OLDRM, 0, {"wards": [APARSE(dm(-25))]}),
        "peds_parsed_yearless_new": (RM, 0, {"wards": [PPARSE(dm(0))]}),
        "time_not_year": (RM, 0, {"wards": [ward("Mike Member", "712", "Cs ID / (%s) febrile" % dm(0), doa=dm(0) + " 2130")]}),
        "peds_name_conflict": (RM, 0, {"wards": [dict(PEDS(), name="Zed Quillon")]}),
        "peds_superseded": (SUP, 0, {"wards": [PEDS()]}),
        "nomrn_two_as_rows": (NOMRN, 0, {"wards": [SAME()], "asl": [AK, AS_ADM1(iso(-1)), dict(AS_ADM1(iso(-9)), mrn="")]}),
        "stale_row": (RM, 0, {"wards": [ward("Mike Member", "712", "Cs ID / (%s) febrile" % dm(-9))]}),
        "nobody_removed_peds": (P0, 0, {"wards": [PEDS(mrn="800004")]}),
    }
    for k, (stf, day, kw) in DIFF_CASES.items():
        a_, b_ = run_match(OLD, "d_old_" + k, stf(), day, **kw), run_match(I, "d_new_" + k, stf(), day, **kw)
        ok("d_runs_" + k, a_["rc"] == b_["rc"] == 0, (a_.get("err"), b_.get("err")))
        o, n = tree_outputs(a_["dir"]), tree_outputs(b_["dir"])
        dif = sorted(x for x in set(o) | set(n) if o.get(x) != n.get(x))
        print("DIFF vs %s (%s): %d files compared, %d differences" % (ref[:7], k, len(set(o) | set(n)), len(dif)))
        ok("d_%s_byte_identical" % k, not dif, dif)
    # 3 chained days, each tree on its own state: a removal, then the roster and an update email naming them (no Cs ID
    # row; an AS newcomer is back without a question since Chris 20.12.2026)
    for t, tree in (("old", OLD), ("new", I)):
        run_match(tree, "chain_%s_0" % t, RM(), 0)
        run_match(tree, "chain_%s_1" % t, "chain_%s_0" % t, 1, roster=RO + "704 Mike Member CH\n")
        run_match(tree, "chain_%s_2" % t, "chain_%s_1" % t, 2, email=EM.replace(iso(0), iso(2)))
    for n_ in range(3):
        o, n = tree_outputs(os.path.join(W, "chain_old_%d" % n_, "o")), tree_outputs(os.path.join(W, "chain_new_%d" % n_, "o"))
        ok("d_chain_day%d_byte_identical" % n_, o and o == n, sorted(x for x in set(o) | set(n) if o.get(x) != n.get(x)))
    if D1 and D2 and os.path.isdir(D2):
        outs = {}
        for t, tree in (("old", OLD), ("new", I)):
            r = subprocess.run([PY, os.path.join(tree, "match.py"), os.path.join(D1, "out", "state_new.json"), "in/as_today.json",
                                "in/wards.json", "in/ams.json", os.path.join(W, "e2e_d2_" + t), "--date", "07.09.2026",
                                "--roster", "in/roster.txt", "--update-text", "in/id_email.txt"], cwd=D2, capture_output=True, text=True)
            ok("d_e2e_d2_runs_" + t, r.returncode == 0, r.stdout + r.stderr)
            outs[t] = tree_outputs(os.path.join(W, "e2e_d2_" + t))
        print("DIFF vs %s (e2e day 2): %d files compared" % (ref[:7], len(set(outs["old"]) | set(outs["new"]))))
        ok("d_e2e_d2_byte_identical", outs["old"] == outs["new"],
           sorted(x for x in set(outs["old"]) | set(outs["new"]) if outs["old"].get(x) != outs["new"].get(x)))
    # and the change is visible where it should be: the old code asked about the same-stay case
    a_ = run_match(OLD, "d_old_same_stay", RM(), 0, wards=[SAME()])
    ok("d_old_asked_same_stay", [q["evidence"] for q in a_["q"]] == ["handoff"], a_.get("q"))
    a_ = run_match(OLD, "d_old_peds_same_stay", RM(), 0, wards=[PEDS()])
    ok("d_old_asked_peds_same_stay", [x.get("mrn") for x in a_["peds"] or []] == ["800004"], a_.get("peds"))
else:
    print(pinned_tree.skip_note(ref, "d"))

print("REMOVED CSID TESTS OK")
