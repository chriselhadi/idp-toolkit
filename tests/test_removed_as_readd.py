#!/usr/bin/env python3
"""A patient removed in the app who comes back NEW on the AS list returns without a question (Chris 20.12.2026),
fictional data only.

A patient removed in the app on an earlier run who is new on today's AS list (no AS row yesterday, once-only rows
included), matched by MRN, by repeated orders on today's list (match.as_repeated: a standing order, or two once-only
orders of one drug on different days at most 2 days apart) that all start AFTER the removal day, is a
NEW admission: a new pid (readmitted_from), the earlier stay closed (superseded_by), (new) on the ID list when no handoff row names them,
one 're-entered: <pid> back on the AS list after removal in the app <dd/mm> (Chris 20.12.2026)' line, no [membership]
question. A same-day re-run where the rule no longer fires deletes the record its first run opened. Unchanged: a roster line alone, a Cs ID row alone (PR 73: settled or asked), a single dose, anyone on
yesterday's list (whatever new order starts), orders started on or before the removal day (lingering orders of the
earlier stay), a match by name only (a record without an MRN, or another MRN), a removal today, a newer removal read
this run.

Usage: test_removed_as_readd.py <toolkit idp/idp dir> <workdir> [<e2e day-1 dir> <e2e day-2 dir>]
Prints "CHECK <name> OK" per check; exit 1 on the first failure; "REMOVED AS READD TESTS OK".

  C   the cases on this toolkit, a same-day re-run and the next day
  M   mutants of match.py, one per new branch: each one fails at least one case
  D   differential against the code before this change (pinned_tree.BEFORE_AS_READD): on cases with no removed patient
      new on the AS list every output file of match.py is byte-identical (cases, 3 chained days, e2e day 2)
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


def order(drug, start, once=False, no=None):
    return {"drug": drug, "freq": "once" if once else "q8h", "valid_from": iso(start), "once": once, **({"order_no": no} if no else {})}


def as_pt(name, mrn, orders, room="712"):
    drugs = sorted({o["drug"] for o in orders})
    once = all(o["once"] for o in orders)
    return {"mrn": mrn, "name": name, "room": room, "group": "7th floor", "age": "60", "flags": [], "once_only": once,
            "drugs": drugs, "standing_drugs": [] if once else sorted({o["drug"] for o in orders if not o["once"]}),
            "orders": orders, "admission_date": iso(-1)}


def ward(name, room, text, doc="floors", consult=True, doa=None):
    return {"doc": doc, "section": "", "room": room, "name": name, "doa": doa, "cells": {"SYNTHESIS": text},
            "text": "SYNTHESIS: " + text, "dated_lines": [], "id_consult": consult, "uc_id": False, "consults": [], "active": [], "mrn": None}


AK = as_pt("Alpha Keeper", "900001", [order("Mero", -5)], room="701")
RO = "701 Alpha Keeper CH\n705 Nora Kettle CH\n"
MM = lambda *orders: as_pt("Mike Member", "800004", list(orders))
NEWCOMER = MM(order("Vanco", -1))   # a standing order, absent from yesterday's list
SAME = ward("Mike Member", "712", "Cs ID / (%s) febrile" % dm(0))   # a Cs ID row of the same stay (PR 73)
EM = "=== %sT07:00:00Z\nMike Member back with fever, ID consulted again\n" % iso(0)


def fill(day):
    return [ward("Alpha Keeper", "701", "(%s) ok" % dm(day), consult=False), ward("Nora Kettle", "705", "(%s) ok" % dm(day), consult=False)]


def P0():
    return {"P0001": rec("Alpha Keeper", "900001", "701"), "P0005": rec("Nora Kettle", "800005", "705")}


def RM():   # P0004 removed in the app on an earlier run (day -3), off the list since
    return dict(P0(), P0004=dict(rec("Mike Member", "800004", active=False), archived=iso(-2),
                                 archived_reason="removed by a fellow in the service list (%s)" % iso(-3), removed_at=at(-3, 18)))


def RM1():   # P0004 removed in the app yesterday (day -1)
    return dict(P0(), P0004=dict(rec("Mike Member", "800004", active=False), archived=iso(0),
                                 archived_reason="removed by a fellow in the service list (%s)" % iso(-1), removed_at=at(-1, 18)))


def PLAN1():   # P0004 signed off by plan text yesterday (an app removal), still on the AS list throughout
    return dict(P0(), P0004=dict(rec("Mike Member", "800004", active=False), archived=iso(0),
                                 archived_reason="removed by a fellow in the app (plan note signed off %s)" % iso(-1), removed_at=at(-1, 10)))


def NOMRN():   # P0004 removed in the app, a record with no MRN (opened from the roster)
    return dict(RM(), P0004=dict(RM()["P0004"], mrn=""))


def LISTED():   # P0004 still on the list (removed today in the cases that say so)
    return dict(P0(), P0004=rec("Mike Member", "800004"))


def run_match(tree, tag, state, day, roster=RO, wards=None, asl=None, yday=None, email="", removed=(), edits=None):
    """match.py on one day: `state` is a dict or the tag of an earlier run (its state_matched.json)."""
    d = os.path.join(W, tag)
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    st = J(os.path.join(W, state, "o", "state_matched.json")) if isinstance(state, str) else \
        {"version": 2, "date": iso(day - 1), "next_pid": 40, "observations": [], "roster_last": None, "patients": state}
    J(os.path.join(d, "state.json"), st)
    J(os.path.join(d, "as.json"), {"list_date": iso(day), "patients": asl if asl is not None else [AK]})
    J(os.path.join(d, "as_yday.json"), {"list_date": iso(day - 1), "patients": [AK] if yday is None else yday})
    J(os.path.join(d, "wards.json"), fill(day) + list(wards or []))
    J(os.path.join(d, "ams.json"), [])
    open(os.path.join(d, "roster.txt"), "w").write(roster)
    open(os.path.join(d, "email.txt"), "w").write(email)
    J(os.path.join(d, "svc.json"), {"last_edit_at": at(day - 1, 16), "patients": [], "removed": list(removed)})
    ex = []
    if edits is not None:
        J(os.path.join(d, "edits.json"), edits)
        ex = ["--edits", os.path.join(d, "edits.json")]
    return _run(tree, d, day, ex)


def _run(tree, d, day, ex):
    r = subprocess.run([PY, os.path.join(tree, "match.py"), *(os.path.join(d, f) for f in ("state.json", "as.json", "wards.json", "ams.json")),
                        os.path.join(d, "o"), "--date", arg(day), "--roster", os.path.join(d, "roster.txt"), "--as-yday",
                        os.path.join(d, "as_yday.json"), "--allow-orphans", "--update-text", os.path.join(d, "email.txt"),
                        os.path.join(d, "svc.json"), *ex], capture_output=True, text=True)
    if r.returncode:
        return {"rc": r.returncode, "err": r.stdout + r.stderr}
    o = os.path.join(d, "o")
    qp = os.path.join(o, "membership_q.json")
    cen = J(os.path.join(o, "census.json"))
    st = J(os.path.join(o, "state_matched.json"))["patients"]
    return {"rc": 0, "dir": o, "census": sorted(p["pid"] for p in cen["patients"]), "pats": {p["pid"]: p for p in cen["patients"]},
            "q": J(qp) if os.path.exists(qp) else [], "state": st, "packets": open(os.path.join(o, "packets.txt")).read(),
            "flags": open(os.path.join(o, "flags.txt")).read().splitlines(),
            "back": [p for p in sorted(st) if st[p].get("readmitted_from") == "P0004" and p in [x["pid"] for x in cen["patients"]]]}


def rerun(tree, tag, day, suffix="_rerun", asl=None, svc=None):
    """A same-day re-run: the inputs of run `tag` (or a corrected AS list / service list), from its own state_matched.json."""
    d, d2 = os.path.join(W, tag), os.path.join(W, tag + suffix)
    shutil.rmtree(d2, ignore_errors=True)
    shutil.copytree(d, d2)
    shutil.rmtree(os.path.join(d2, "o"))
    J(os.path.join(d2, "state.json"), J(os.path.join(d, "o", "state_matched.json")))
    if asl is not None:
        J(os.path.join(d2, "as.json"), {"list_date": iso(day), "patients": asl})
    if svc is not None:
        J(os.path.join(d2, "svc.json"), dict(J(os.path.join(d2, "svc.json")), **svc))
    return _run(tree, d2, day, ["--edits", os.path.join(d2, "edits.json")] if os.path.exists(os.path.join(d2, "edits.json")) else [])


BACK = "re-entered: %s back on the AS list after removal in the app " + dm(-3) + " (Chris 20.12.2026)"
CASES = {   # name -> (state, day, kwargs)
    # new on the list (absent from yesterday's) by a standing order: back, a new admission
    "back_standing": (RM, 0, {"asl": [AK, NEWCOMER]}),
    # two once-only orders of one drug on two days (yesterday's row and today's): repeated, back
    # two once-only orders of one drug on two days on today's list, no AS row yesterday: repeated, back
    "back_once_repeat": (RM, 0, {"asl": [AK, MM(order("Vanco", -1, once=True, no="B1"), order("Vanco", 0, once=True, no="B2"))]}),
    # a once-only order renewed daily (yesterday's row a once-only dose): an AS row yesterday, not new, the question as before
    "keep_daily_once": (RM, 0, {"asl": [AK, MM(order("Vanco", -1, once=True, no="B1"), order("Vanco", 0, once=True, no="B2"))],
                                "yday": [AK, MM(order("Vanco", -1, once=True, no="B1"))]}),
    # no AS list yesterday: nobody is new, as before
    "keep_no_yday_list": (RM, 0, {"asl": [AK, NEWCOMER], "yday": []}),
    # dropped for absence (no app removal) and new on the AS list: re-entered on its own record, as before
    "keep_absent_newcomer": (lambda: dict(P0(), P0004=dict(rec("Mike Member", "800004", active=False), archived=iso(-3),
                                                           archived_reason="absent 2 runs")), 0, {"asl": [AK, NEWCOMER]}),
    # a roster line and an update email read before the AS list: back, no question, no 'kept off' roster line
    "back_with_roster_email": (RM, 0, {"asl": [AK, NEWCOMER], "roster": RO + "704 Mike Member CH\n", "email": EM}),
    # a same-stay Cs ID row (PR 73 settles it alone): the AS newcomer wins, back
    "back_with_cs_id": (RM, 0, {"asl": [AK, NEWCOMER], "wards": [SAME]}),
    # with a handoff row the patient is no orphan: back, but not (new) (the census (new) rule, as for any AS newcomer)
    "back_with_row": (RM, 0, {"asl": [AK, NEWCOMER], "wards": [ward("Mike Member", "712", "(%s) febrile" % dm(0), consult=False)]}),
    # an app plan note saying discharged for the closed stay: no plan note question
    "back_plan_note": (RM, 0, {"asl": [AK, NEWCOMER], "edits": {"edits": [{"pid": "P0004", "kind": "plan", "at": at(0, 7),
                                                                         "fields": {"Plan": "Discharged home today."}}]}}),
    # ---- unchanged (the differential below compares each with the code before)
    "keep_none": (RM, 0, {}),
    "keep_roster": (RM, 0, {"roster": RO + "704 Mike Member CH\n"}),
    "keep_email": (RM, 0, {"email": EM}),
    "keep_cs_id": (RM, 0, {"wards": [SAME]}),
    "keep_single_dose": (RM, 0, {"asl": [AK, MM(order("Cefazolin", 0, once=True, no="S1"))]}),
    "keep_continuing": (RM, 0, {"asl": [AK, MM(order("Vanco", -9))], "yday": [AK, MM(order("Vanco", -9))]}),
    # on yesterday's list with an old standing order, today a new standing order started after the removal day: not new
    # (Chris: a patient who "comes back new on the AS list"), the old behaviour
    "keep_fresh_order_on_yday_list": (RM, 0, {"asl": [AK, MM(order("Vanco", -9), order("Mero", -1))], "yday": [AK, MM(order("Vanco", -9))]}),
    # on the AS list throughout, signed off by plan text yesterday, an oral step down ordered today: no re-add
    "keep_plan_signoff_stepdown": (PLAN1, 0, {"asl": [AK, MM(order("Vanco", -9), order("Amoxicillin", 0))], "yday": [AK, MM(order("Vanco", -9))]}),
    # lingering once-only orders of the earlier stay (days -2 and -1, removal day -1): on both lists (an AS row yesterday),
    # or on today's list only: the question as before
    "keep_lingering_once_both": (RM1, 0, {"asl": [AK, MM(order("Vanco", -2, once=True, no="L1"), order("Vanco", -1, once=True, no="L2"))],
                                          "yday": [AK, MM(order("Vanco", -2, once=True, no="L1"), order("Vanco", -1, once=True, no="L2"))]}),
    "keep_lingering_once": (RM1, 0, {"asl": [AK, MM(order("Vanco", -2, once=True, no="L1"), order("Vanco", -1, once=True, no="L2"))]}),
    # a standing order started before the removal (day -6), yesterday's row only a once-only dose, or no row: the question as before
    "keep_old_standing_once_yday": (RM1, 0, {"asl": [AK, MM(order("Vanco", -6))], "yday": [AK, MM(order("Vanco", -1, once=True, no="Y1"))]}),
    "keep_old_standing": (RM1, 0, {"asl": [AK, MM(order("Vanco", -6))]}),
    # new on the list, a standing order started ON the removal day: no order after the removal, the question as before
    "keep_new_order_on_removal_day": (RM, 0, {"asl": [AK, MM(order("Vanco", -3))]}),
    # a record with no MRN and an AS newcomer of the same name under an MRN: matched by name only, the question as before
    "keep_nomrn_name_match": (NOMRN, 0, {"asl": [AK, dict(NEWCOMER, mrn="800777")]}),
    # on yesterday's list: a standing order started ON the removal day is no order after the removal
    "keep_order_on_removal_day": (RM, 0, {"asl": [AK, MM(order("Vanco", -9), order("Mero", -3))], "yday": [AK, MM(order("Vanco", -9))]}),
    # on yesterday's list: a once-only dose today is no new standing order
    "keep_once_dose_on_yday_list": (RM, 0, {"asl": [AK, MM(order("Vanco", -9), order("Mero", 0, once=True, no="O1"))],
                                            "yday": [AK, MM(order("Vanco", -9))]}),
    # the same name under another MRN is another patient: the question as before
    "keep_other_mrn": (RM, 0, {"asl": [AK, dict(NEWCOMER, mrn="800777")]}),
    # removed today (in today's service list) and new on the AS list: kept off as before
    "keep_removed_today": (LISTED, 0, {"asl": [AK, NEWCOMER], "removed": [{"pid": "P0004", "removed_at": at(0, 7)}]}),
    # removed again in today's service list (a removal newer than the record's): kept off, the question as before
    "keep_removed_again": (RM, 0, {"asl": [AK, NEWCOMER], "removed": [{"pid": "P0004", "removed_at": at(0, 7)}]}),
    # a single dose with an AS admission date after the removal next to a same-stay Cs ID row: PR 73's question stays
    "keep_pr73_as_admission": (RM, 0, {"asl": [AK, MM(order("Cefazolin", 0, once=True, no="S1"))], "wards": [SAME]}),
    # nobody removed: a brand-new patient new on the AS list
    "keep_newcomer_unknown": (P0, 0, {"asl": [AK, as_pt("Oscar Lantern", "800099", [order("Vanco", -1)])]}),
}
DIFF = [k for k in CASES if k.startswith("keep_")]


def cases(tree, pre):
    R = {k: run_match(tree, pre + k, v[0](), v[1], **v[2]) for k, v in CASES.items()}
    if R["back_standing"]["rc"] == 0:
        R["_rerun"] = rerun(tree, pre + "back_standing", 0)
        # re-runs where the rule no longer fires: the AS row gone (a corrected list), a newer removal read, re-added in the app
        R["_rr_gone"] = rerun(tree, pre + "back_standing", 0, "_rr_gone", asl=[AK])
        R["_rr_removed"] = rerun(tree, pre + "back_standing", 0, "_rr_removed", svc={"removed": [{"pid": "P0004", "removed_at": at(0, 7)}]})
        R["_rr_readd"] = rerun(tree, pre + "back_standing", 0, "_rr_readd", svc={"patients": [{"pid": "P0004", "name": "Mike Member", "updated_at": at(0, 6)}]})
        # then day 2 back on the AS list (a standing order started day 2), day 3 a roster line too: one record
        tag = os.path.relpath(os.path.dirname(R["_rr_gone"]["dir"]), W) if R["_rr_gone"]["rc"] == 0 else None
        if tag:
            R["_d2"] = run_match(tree, pre + "orph_d2", tag, 2, asl=[AK, MM(order("Vanco", 2))])
            R["_d3"] = run_match(tree, pre + "orph_d3", pre + "orph_d2", 3, asl=[AK, MM(order("Vanco", 2))], yday=[AK, MM(order("Vanco", 2))],
                                 roster=RO + "704 Mike Member CH\n") if R["_d2"]["rc"] == 0 else R["_d2"]
        R["_next"] = run_match(tree, pre + "next", os.path.relpath(os.path.dirname(R["back_standing"]["dir"]), W), 1,
                               asl=[AK, NEWCOMER], yday=[AK, NEWCOMER])
    return R


def verdicts(R):
    """{check: bool}: what this change promises, case by case."""
    bad = {"rc": 1, "census": ["P0004"], "q": [{"evidence": "crash", "pid": "P0004"}], "flags": [], "back": [], "state": {}, "pats": {}, "packets": ""}
    g = lambda k: R[k] if R.get(k, {}).get("rc") == 0 else bad
    def back(k, new_flag=True):
        o = g(k)
        n = o["back"][0] if len(o["back"]) == 1 else None
        return bool(n) and "P0004" not in o["census"] and not [q for q in o["q"] if q.get("pid") in ("P0004", n)] \
            and o["state"]["P0004"].get("superseded_by") == n and BACK % n in o["flags"] \
            and (not new_flag or "new on today's AS list, added (%s)" % n in o["flags"])
    def kept(k):
        o = g(k)
        return "P0004" not in o["census"] and not o["back"] and not any(f.startswith("re-entered:") for f in o["flags"])
    s, rr, nx = g("back_standing"), g("_rerun"), g("_next")
    # the patient's live records on the census / any record opened from the earlier stay left in the state
    mike = lambda o: [p for p in o["census"] if p not in ("P0001", "P0005")] if o["rc"] == 0 else [1, 2]
    nobody = lambda k: g(k)["rc"] == 0 and "P0004" not in g(k)["census"] and not mike(g(k)) \
        and not any(x.get("readmitted_from") for x in g(k)["state"].values()) and not g(k)["state"]["P0004"].get("superseded_by")
    n = (s["back"] or ["?"])[0]
    return {
        "back_standing": back("back_standing") and s["pats"][n]["new"] is True and s["pats"][n].get("readmitted_from") == "P0004"
        and "NEW ADMISSION after sign-off: earlier stay P0004, signed off %s" % dm(-3) in s["packets"]
        and s["state"]["P0004"].get("signed_off") == iso(-3) and s["state"]["P0004"].get("so_gone") == iso(0),
        "keep_daily_once_asks": kept("keep_daily_once") and [q["evidence"] for q in g("keep_daily_once")["q"]] == ["as"],
        "keep_no_yday_list": kept("keep_no_yday_list"),
        "keep_absent_newcomer": "P0004" in g("keep_absent_newcomer")["census"] and not g("keep_absent_newcomer")["back"],
        "rerun_as_gone_no_orphan": nobody("_rr_gone") and [q["evidence"] for q in g("_rr_gone")["q"]] == [],
        "rerun_newer_removal_no_orphan": nobody("_rr_removed") and [q["evidence"] for q in g("_rr_removed")["q"]] == ["as"],
        "rerun_readd_one_record": len(mike(g("_rr_readd"))) == 1,
        "orphan_later_one_record": len(mike(g("_d2"))) == 1 and len(mike(g("_d3"))) == 1,
        "back_once_repeat": back("back_once_repeat"),
        "keep_fresh_order_on_yday_list": kept("keep_fresh_order_on_yday_list"),
        "keep_plan_signoff_stepdown": kept("keep_plan_signoff_stepdown"),
        "keep_lingering_once_asks": kept("keep_lingering_once") and [q["evidence"] for q in g("keep_lingering_once")["q"]] == ["as"],
        "keep_lingering_once_both_asks": kept("keep_lingering_once_both") and [q["evidence"] for q in g("keep_lingering_once_both")["q"]] == ["as"],
        "keep_old_standing_once_yday_asks": kept("keep_old_standing_once_yday") and [q["evidence"] for q in g("keep_old_standing_once_yday")["q"]] == ["as"],
        "keep_old_standing_asks": kept("keep_old_standing") and [q["evidence"] for q in g("keep_old_standing")["q"]] == ["as"],
        "keep_new_order_on_removal_day_asks": kept("keep_new_order_on_removal_day")
        and [q["evidence"] for q in g("keep_new_order_on_removal_day")["q"]] == ["as"],
        "keep_nomrn_name_match_asks": kept("keep_nomrn_name_match") and [q["evidence"] for q in g("keep_nomrn_name_match")["q"]] == ["as"],
        "back_with_roster_email": back("back_with_roster_email")
        and not any(f.startswith("not re-entered:") and "P0004" in f for f in g("back_with_roster_email")["flags"]),
        "back_with_cs_id": back("back_with_cs_id") and not any(f.startswith("not re-entered: P0004") for f in g("back_with_cs_id")["flags"]),
        "back_with_row_not_new": back("back_with_row") and g("back_with_row")["pats"][g("back_with_row")["back"][0]]["new"] is False,
        "back_plan_note_not_asked": back("back_plan_note"),
        "rerun_same": rr["rc"] == 0 and (rr["census"], rr["flags"], rr["q"], rr["back"]) == (s["census"], s["flags"], s["q"], s["back"]),
        "next_day_stays": nx["census"] == s["census"] and not nx["q"] and not any(f.startswith("re-entered:") for f in nx["flags"]),
        "keep_none": kept("keep_none") and not g("keep_none")["q"],
        "keep_roster_asks": kept("keep_roster") and [q["evidence"] for q in g("keep_roster")["q"]] == ["roster"],
        "keep_cs_id_settled": kept("keep_cs_id") and not g("keep_cs_id")["q"],
        "keep_single_dose": kept("keep_single_dose") and not g("keep_single_dose")["q"],
        "keep_continuing": kept("keep_continuing") and not g("keep_continuing")["q"],
        "keep_order_on_removal_day": kept("keep_order_on_removal_day"),
        "keep_once_dose_on_yday_list": kept("keep_once_dose_on_yday_list"),
        "keep_other_mrn_asks": kept("keep_other_mrn") and [q["evidence"] for q in g("keep_other_mrn")["q"]] == ["as"],
        "keep_removed_today": kept("keep_removed_today")
        and any(f.startswith("removed today (P0004) and new on today's AS list: kept off") for f in g("keep_removed_today")["flags"]),
        "keep_removed_again_asks": kept("keep_removed_again") and [q["evidence"] for q in g("keep_removed_again")["q"]] == ["as"],
        "keep_pr73_as_admission_asks": kept("keep_pr73_as_admission") and [q["evidence"] for q in g("keep_pr73_as_admission")["q"]] == ["handoff"],
    }


# ======================================================================= C cases on this toolkit
NEW = cases(I, "new_")
for k, v in NEW.items():
    ok("c_runs_" + k, v["rc"] == 0, v.get("err"))
VN = verdicts(NEW)
for k, v in VN.items():
    ok("c_" + k, v, {c: (NEW[c].get("q"), NEW[c].get("back"), NEW[c].get("flags", [])[-4:]) for c in NEW})

# ======================================================================= M mutants: each new branch is needed
GATE = '            if newly and rep and how == "mrn" and p["mrn"] not in Y_ALL and app_removed(reg.p[pid]) \\'
AFTER = 'and str(o.get("valid_from") or "")[:10] > removal_date(reg.p[pid])]}'
MUTANTS = [   # (name, snippet, replacement, a check it must fail)
    ("rule_off", GATE, GATE.replace("if newly and", "if False and"), "back_standing"),
    ("no_yday_list_new", GATE, GATE.replace("if newly and rep and", "if rep and"), "keep_no_yday_list"),
    ("yday_once_row_new", GATE, GATE.replace(' and p["mrn"] not in Y_ALL', ""), "keep_daily_once_asks"),
    ("app_removed_unchecked", GATE, GATE.replace(" and app_removed(reg.p[pid])", ""), "keep_absent_newcomer"),
    # (the later days hold one record with or without this deletion since Registry.newest passes over such a record)
    ("orphan_kept_rerun", "        del reg.p[k]", "        pass", "rerun_as_gone_no_orphan"),
    ("signed_off_unset", '                old["signed_off"] = old.get("signed_off") or rem0', '                pass', "back_standing"),
    ("so_gone_unset", 'old["so_gone"] = old.get("so_gone") or today\n                old["archived_reason"] = "readmitted as %s: back on the AS list',
     'old["so_gone"] = None\n                old["archived_reason"] = "readmitted as %s: back on the AS list', "back_standing"),
    ("name_match_back", GATE, GATE.replace(' and how == "mrn"', ""), "keep_nomrn_name_match_asks"),
    ("lingering_orders_count", AFTER, ']}', "keep_lingering_once_asks"),
    ("order_on_removal_day_counts", AFTER, AFTER.replace("] > removal", "] >= removal"), "keep_new_order_on_removal_day_asks"),
    ("newer_removal_ignored", '                    and not _after((latest_removal(pid, extra) or [""])[0]', '                    and not False and _after((latest_removal(pid, extra) or [""])[0]',
     "keep_removed_again_asks"),
    ("rerun_new_record", 'new = next((k for k, x in reg.p.items() if x.get("readmitted_from") == pid and x.get("first_seen") == today), None)\n                if not new:\n                    new = reg.add(old["name"], old.get("mrn") or p["mrn"], today)',
     'new = None\n                if not new:\n                    new = reg.add(old["name"], old.get("mrn") or p["mrn"], today)', "rerun_same"),
    ("rerun_starts_listed", '            r["run_prev"] = {"active": False, "archived": None, "archived_reason": "", "_date": today}', '            pass',
     "rerun_same"),
    ("evidence_kept", "                evidence.pop(pid, None)", "                pass", "back_with_roster_email"),
    ("roster_line_kept", "                flags[:] = [f for f in flags if not (f.startswith(\"not re-entered: \")", "                flags[:] = [f for f in flags if True or not (f.startswith(\"not re-entered: \")",
     "back_with_roster_email"),
    ("plan_note_asked", "or pid in as_back.values() or any(", "or any(", "back_plan_note_not_asked"),
    ("no_readmitted_from", "                rec[\"readmitted_from\"] = as_back[pid]", "                pass", "back_standing"),
    ("no_flag", '                flags.append("re-entered: %s back on the AS list after removal in the app %s (Chris 20.12.2026)" % (new, ddmm(rem0)))',
     "                pass", "back_standing"),
]
SRC = open(os.path.join(I, "match.py"), encoding="utf-8").read()
for name, a, b, must in MUTANTS:
    ok("m_snippet_once_%s" % name, SRC.count(a) == 1, SRC.count(a))
    mt = os.path.join(W, "mut_" + name)
    shutil.copytree(I, mt, ignore=shutil.ignore_patterns("__pycache__"))
    open(os.path.join(mt, "match.py"), "w", encoding="utf-8").write(SRC.replace(a, b))
    v = verdicts(cases(mt, "mut_%s_" % name))
    ok("m_killed_%s" % name, not v[must], v)

# ======================================================================= D differential: no removed patient new on the AS list
ref = pinned_tree.BEFORE_AS_READD
OLD = pinned_tree.extract(_REPO, ref, os.path.join(W, "before_tree"))


def tree_outputs(d):
    return {os.path.relpath(os.path.join(r, f), d): open(os.path.join(r, f), "rb").read() for r, _, fs in os.walk(d) for f in fs}


if OLD:
    for k in DIFF:
        stf, day, kw = CASES[k]
        a_, b_ = run_match(OLD, "d_old_" + k, stf(), day, **kw), NEW[k]
        ok("d_runs_" + k, a_["rc"] == b_["rc"] == 0, (a_.get("err"), b_.get("err")))
        o, n = tree_outputs(a_["dir"]), tree_outputs(b_["dir"])
        dif = sorted(x for x in set(o) | set(n) if o.get(x) != n.get(x))
        print("DIFF vs %s (%s): %d files compared, %d differences" % (ref[:7], k, len(set(o) | set(n)), len(dif)))
        ok("d_%s_byte_identical" % k, not dif, dif)
    # 3 chained days, each tree on its own state: a removal today, a roster line, then continuing AS orders
    for t, tree in (("old", OLD), ("new", I)):
        run_match(tree, "chain_%s_0" % t, LISTED(), 0, removed=[{"pid": "P0004", "removed_at": at(0, 7)}])
        run_match(tree, "chain_%s_1" % t, "chain_%s_0" % t, 1, roster=RO + "704 Mike Member CH\n")
        run_match(tree, "chain_%s_2" % t, "chain_%s_1" % t, 2, asl=[AK, MM(order("Vanco", -9))], yday=[AK, MM(order("Vanco", -9))])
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
    # and the change is visible where it should be: the old code asked (AS evidence) and kept the patient off
    a_ = run_match(OLD, "d_old_back_standing", RM(), 0, asl=[AK, NEWCOMER])
    ok("d_old_asked_as_newcomer", [q["evidence"] for q in a_["q"]] == ["as"] and not a_["back"], a_.get("q"))
else:
    print(pinned_tree.skip_note(ref, "d"))

print("REMOVED AS READD TESTS OK")
