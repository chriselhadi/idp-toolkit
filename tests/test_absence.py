#!/usr/bin/env python3
"""Absence drop (Chris 10.12.2026: "drop every patient dropped from the app. Otherwise, yes, 2 runs"), fictional data only.

Usage: test_absence.py <toolkit idp/idp dir> <workdir>
Prints "CHECK <name> OK" per check; exit 1 on the first failure (ABS_ALL=1 lists every failure); "ABSENCE TESTS OK".

  1. counting: a census patient absent from every patient source (AS list, roster or service list patients[], every
     handoff, the update emails) on 2 complete runs in a row is dropped on the second ('absent 2 runs'); 3 runs when
     seeding (no handoff row history yet); presence in any one source resets the count
  2. pause: a truncated, empty or missing source (a handoff doc under 0.6 of its rows, the AS list under 0.6 of the
     last list, no AS list, no roster, no handoff stats) neither counts nor resets
  3. a same-day re-run from state_matched gives the same result and never counts twice
  4. interplay with app removals: an app-removed patient is never counted; a patient dropped for absence asks no
     re-add question and re-enters by the existing rules
  5. five days with finalize and the state parts (pack / unpack) between the days
"""
import datetime as dt, json, os, shutil, subprocess, sys

I, W = sys.argv[1:3]
I = os.path.abspath(I)
_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if not os.path.isabs(W) or os.path.abspath(W).startswith(_REPO + os.sep) or os.path.abspath(W) in (_REPO, "/"):
    sys.exit("refusing workdir %r: give an absolute path outside the repository (it is deleted first)" % W)
shutil.rmtree(W, ignore_errors=True)
os.makedirs(W)
PY = sys.executable
sys.path.insert(0, I)
import match  # noqa: E402
import recon  # noqa: E402
import run as runmod  # noqa: E402
import state_io  # noqa: E402
from common import DOSE_RE  # noqa: E402

FAILED = []


def ok(name, cond, detail=""):
    if not cond:
        print("CHECK %s FAILED%s" % (name, (": " + str(detail)[-2000:]) if detail else ""))
        if not os.environ.get("ABS_ALL"):
            sys.exit(1)
        FAILED.append(name)
        return
    print("CHECK %s OK" % name)


def J(p, o=None):
    if o is None:
        return json.load(open(p, encoding="utf-8"))
    json.dump(o, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


T0 = dt.date(2026, 9, 10)
def iso(n): return (T0 + dt.timedelta(days=n)).isoformat()
def dm(n): d = T0 + dt.timedelta(days=n); return "%02d/%02d" % (d.day, d.month)
def arg(n): d = T0 + dt.timedelta(days=n); return d.strftime("%d.%m.%Y")
def at(n, hh=9): return "%sT%02d:00:00+00:00" % (iso(n), hh)


def rec(name, mrn, room="704", active=True):
    return {"name": name, "aliases": [], "mrn": mrn, "first_seen": iso(-30), "last_seen": iso(-1), "active": active,
            "archived": None, "archived_reason": "", "abx_history": [], "pendings_state": [],
            "synth": {"_room": room, "_group": "7th floor", "_fellow": "CH", "_tags": [], "one_liner": "60M"}}


def as_pt(name, mrn, room, drugs, start):
    orders = [{"drug": d, "freq": "q8h", "valid_from": iso(start), "once": False} for d in drugs]
    return {"mrn": mrn, "name": name, "room": room, "group": "7th floor", "age": "60", "flags": [], "once_only": False,
            "drugs": sorted(drugs), "standing_drugs": sorted(drugs), "orders": orders}


def ward(name, room, text, doc="floors", consult=False, mrn=None):
    return {"doc": doc, "section": "", "room": room, "name": name, "doa": None, "cells": {"SYNTHESIS": text},
            "text": "SYNTHESIS: " + text, "dated_lines": [], "id_consult": consult, "uc_id": False, "consults": [], "active": [], "mrn": mrn}


SVC_FILL = [{"name": "Filler %s Person" % c, "mrn": "96000%d" % i} for i, c in enumerate("ABC")]   # the app's other patients


def svc(day, removed=(), patients=(), fill=True):
    return {"last_edit_at": at(day, 16), "patients": list(patients) + (SVC_FILL if fill else []), "removed": list(removed)}


def wst(**rows):
    base = dict(floors=60, icu=20, cardio=15, neuro=10, peds=12)
    base.update(rows)
    return {k: ({"status": "read", "rows": v} if v is not None else {"status": "missing"}) for k, v in base.items()}


HIST = {"floors": [60] * 3, "icu": [20] * 3, "cardio": [15] * 3, "neuro": [10] * 3, "peds": [12] * 3}   # SLOT_SEED good reads: not seeding
AK = as_pt("Alpha Keeper", "900001", "701", ["Mero"], -5)
GW = "Golf Will"   # P0002: on no source; carried forward (not on today's roster, no removal source names them)
P0 = lambda: {"P0001": rec("Alpha Keeper", "900001", "701"), "P0002": rec(GW, "900002", "702"),
              "P0005": rec("Nora Kettle", "800005", "705")}
RO = "701 Alpha Keeper CH\n705 Nora Kettle CH\n"


def fill(day):
    return [ward("Alpha Keeper", "701", "(%s) ok" % dm(day)), ward("Nora Kettle", "705", "(%s) ok" % dm(day))]


def run_match(tag, state, day, roster=RO, wards=None, asl=None, yday=None, today_svc=None, svcs=(), email="", ws="default",
              as_missing=False, extra_state=None, edits=None):
    """match.py on one day: `state` is a dict of records, a whole state dict ({"patients": ...}) or the tag of an earlier
    run (its state_matched.json). `ws`: the ward stats (None: no --ward-stats)."""
    d = os.path.join(W, tag)
    os.makedirs(d)
    if isinstance(state, str):
        st = J(os.path.join(W, state, "o", "state_matched.json"))
    elif "patients" in state:
        st = json.loads(json.dumps(state))
    else:
        st = {"version": 2, "date": iso(day - 1), "next_pid": 40, "observations": [], "roster_last": None, "patients": state,
              "run_stats": {"ward_rows": 105}}
    st.update(extra_state or {})
    J(os.path.join(d, "state.json"), st)
    J(os.path.join(d, "as.json"), {"list_date": iso(day), "patients": asl if asl is not None else [AK]})
    J(os.path.join(d, "as_yday.json"), yday or {"list_date": iso(day - 1), "patients": [AK]})
    J(os.path.join(d, "wards.json"), wards if wards is not None else fill(day))
    J(os.path.join(d, "ams.json"), [])
    ex = []
    if roster is not None:
        open(os.path.join(d, "roster.txt"), "w").write(roster)
        ex += ["--roster", os.path.join(d, "roster.txt")]
    open(os.path.join(d, "email.txt"), "w").write(email)
    if today_svc != "none":   # "none": no service list file today
        J(os.path.join(d, "svc.json"), today_svc or svc(day - 1))
    if ws is not None:
        J(os.path.join(d, "wst.json"), wst() if ws == "default" else ws)
        ex += ["--ward-stats", os.path.join(d, "wst.json")]
    if svcs:
        for i, o in enumerate(svcs):
            J(os.path.join(d, "sl%d.json" % i), o)
        ex += ["--service-lists"] + [os.path.join(d, "sl%d.json" % i) for i in range(len(svcs))]
    if as_missing:
        ex += ["--as-missing"]
    if edits is not None:
        J(os.path.join(d, "edits.json"), edits)
        ex += ["--edits", os.path.join(d, "edits.json")]
    open(os.path.join(d, "args.json"), "w").write(json.dumps([arg(day)] + ex))
    return _match(tag, d, day, ex)


def _match(tag, d, day, ex):
    r = subprocess.run([PY, os.path.join(I, "match.py"), os.path.join(d, "state.json"), os.path.join(d, "as.json"),
                        os.path.join(d, "wards.json"), os.path.join(d, "ams.json"), os.path.join(d, "o"), "--date", arg(day),
                        "--as-yday", os.path.join(d, "as_yday.json"), "--allow-orphans",
                        "--update-text", os.path.join(d, "email.txt"), os.path.join(d, "svc.json"), *ex], capture_output=True, text=True)
    ok("runs_" + tag, r.returncode == 0, r.stdout + r.stderr)
    return out(tag)


def out(tag):
    o = os.path.join(W, tag, "o")
    qp = os.path.join(o, "membership_q.json")
    c = J(os.path.join(o, "census.json"))
    return {"census": sorted(p["pid"] for p in c["patients"]), "archived_today": c.get("archived_today") or [],
            "q": J(qp) if os.path.exists(qp) else [],
            "flags": open(os.path.join(o, "flags.txt")).read().splitlines(),
            "state": J(os.path.join(o, "state_matched.json"))}


def rerun(tag, day):
    """A same-day re-run: the inputs of run `tag`, from its own state_matched.json."""
    d, d2 = os.path.join(W, tag), os.path.join(W, tag + "_rerun")
    shutil.copytree(d, d2)
    shutil.rmtree(os.path.join(d2, "o"))
    J(os.path.join(d2, "state.json"), J(os.path.join(d, "o", "state_matched.json")))
    ex = [x.replace(d, d2) for x in json.load(open(os.path.join(d2, "args.json")))[1:]]
    return _match(tag + "_rerun", d2, day, ex)


def ab(o, pid="P0002"):
    return (o["state"].get("absent_runs") or {}).get(pid)


def dropped(o, pid="P0002"):
    return [q for q in o["q"] if q.get("kind") == "dropped" and q.get("pid") == pid]


def same_result(a, b):
    """Two runs give the same result: census, archived_today, flags, run items and the state (run_prev aside)."""
    def st(o):
        s = json.loads(json.dumps(o["state"]))
        for r in s["patients"].values():
            r.pop("run_prev", None)
        return s
    return a["census"] == b["census"] and a["archived_today"] == b["archived_today"] and a["flags"] == b["flags"] \
        and a["q"] == b["q"] and st(a) == st(b)


S_HIST = {"absent_slots": dict(HIST)}

# ---------------------------------------------------------------- 1. counting
c1 = run_match("c_day1", P0(), 1, extra_state=S_HIST)
ok("count_first_run", "P0002" in c1["census"] and ab(c1) == [1, iso(1), iso(1)] and not dropped(c1)
   and "possibly gone: P0002 absent from AS list, handoffs and emails" in c1["flags"], (c1["flags"], c1["state"].get("absent_runs")))
ok("count_others_present", set(c1["state"]["absent_runs"]) == {"P0002"}, c1["state"].get("absent_runs"))
c2 = run_match("c_day2", "c_day1", 2)
st2 = c2["state"]["patients"]["P0002"]
ok("drop_second_run", "P0002" not in c2["census"] and st2["active"] is False and st2["archived"] == iso(2)
   and st2["archived_reason"] == "absent 2 runs" and "Golf Will (P0002)" in c2["archived_today"], (c2["census"], st2))
rm = [f for f in c2["flags"] if f.startswith("removed: Golf Will (P0002)")]
ok("drop_removed_flag", len(rm) == 1 and "absent 2 runs" in rm[0] and "since %s" % dm(1) in rm[0]
   and not any(f.startswith("possibly gone: P0002") for f in c2["flags"]), c2["flags"])
ok("drop_one_item", len(dropped(c2)) == 1 and [q["kind"] for q in c2["q"]] == ["dropped"], c2["q"])
item = runmod.membership_item(dropped(c2)[0])
ok("drop_item_text", item == "[note] Dropped from the ID list (settled): 702 Golf Will (MRN 900002): absent 2 runs from every "
                             "patient source since %s" % dm(1), item)
ok("drop_item_settled_route", recon.run_item_route(item)[0] == "note" and recon.run_item_route(rm[0])[0] != "cards_clinical", recon.run_item_route(item))
ok("drop_item_no_dose", not DOSE_RE.search(item) and not DOSE_RE.search(rm[0]), item)
ok("drop_not_app_removed", not match.app_removed(st2) and not any(k.startswith("asked_") for k in st2), st2)
c3 = run_match("c_day3", "c_day2", 3)
ok("dropped_stays_off", "P0002" not in c3["census"] and not c3["state"].get("absent_runs") and not c3["q"]
   and not any("P0002" in f for f in c3["flags"]), (c3["flags"], c3["q"], c3["state"].get("absent_runs")))
ok("slots_kept_when_nobody_absent", c3["state"]["absent_slots"]["floors"] == [60] * 5 and c3["state"]["absent_slots"]["_on"] == iso(3),
   c3["state"].get("absent_slots"))

# presence in any one source resets the count (and is never counted)
PRESENT = {
    "as_mrn": dict(asl=[AK, as_pt("G W", "900002", "702", ["Cefe"], -3)]),
    "roster": dict(roster=RO + "702 Golf Will CH\n"),
    "svc_patients": dict(today_svc=svc(1, patients=[{"pid": "P0002", "name": GW, "mrn": "900002", "updated_at": at(0, 8)}])),
    "other_svc_patients": dict(svcs=[svc(1, patients=[{"name": GW, "mrn": "900002", "updated_at": at(1, 7)}])]),
    "handoff": dict(wards=fill(2) + [ward(GW, "702", "(%s) afebrile" % dm(2), doc="icu")]),
    "email": dict(email="=== %sT07:00:00Z\nGolf Will stable, plan per primary\n" % iso(2)),
}
for k, kw in PRESENT.items():
    o = run_match("reset_" + k, "c_day1", 2, **kw)
    ok("reset_" + k, "P0002" in o["census"] and ab(o) is None and not dropped(o)
       and not any(f.startswith("possibly gone: P0002") for f in o["flags"]), (o["flags"], o["state"].get("absent_runs")))
o = run_match("never_counted_on_roster", P0(), 1, roster=RO + "702 Golf Will CH\n", extra_state=S_HIST)
ok("never_counted_on_roster", ab(o) is None and "absent_runs" not in o["state"], o["state"].get("absent_runs"))

# seeding: no doc history yet: the first absent run records the docs' rows and the patient at 0; the drop on the third
s0 = run_match("seed_day0", P0(), 0)
ok("seed_day0_zero", "P0002" in s0["census"] and ab(s0) == [0, iso(0), iso(0)]
   and s0["state"]["absent_slots"]["floors"] == [60] and s0["state"]["absent_slots"]["_on"] == iso(0), s0["state"].get("absent_slots"))
# seeding needs SLOT_SEED (3) good reads of every doc: the patient stays at 0 until then, counts on the 4th run
for n in (1, 2):
    s1 = run_match("seed_day%d" % n, "seed_day%d" % (n - 1), n)
    ok("seed_day%d_zero" % n, "P0002" in s1["census"] and ab(s1) == [0, iso(n), iso(0)] and not dropped(s1), s1["state"].get("absent_runs"))
s1 = run_match("seed_day3", "seed_day2", 3)
ok("seed_day3_one", "P0002" in s1["census"] and ab(s1) == [1, iso(3), iso(0)] and not dropped(s1), s1["state"].get("absent_runs"))
s2 = run_match("seed_day4", "seed_day3", 4)
ok("seed_day4_dropped", "P0002" not in s2["census"] and len(dropped(s2)) == 1 and dropped(s2)[0]["since"] == iso(0), s2["q"])
# the repro: a short doc on the first run after the change (no history, run_stats 105) never becomes its own baseline
prev = None
for n in range(6):
    o = run_match("seed_short_%d" % n, prev or P0(), n, ws=wst(floors=20 if n == 0 else 13))
    prev = "seed_short_%d" % n
    ok("seed_short_doc_never_counts_%d" % n, "P0002" in o["census"] and (ab(o) or [0])[0] == 0 and not dropped(o), (ab(o), o["flags"]))
ok("seed_census_floor", match.ward_complete(wst(floors=13), dict(HIST, floors=[13, 13, 13]), None, {"floors": 30})["floors"] is False
   and match.ward_complete(wst(floors=20), dict(HIST, floors=[13, 13, 13]), None, {"floors": 30})["floors"] is True)

# ---------------------------------------------------------------- 2. pause
PAUSE = {
    "floors_truncated": dict(ws=wst(floors=20)),
    "icu_empty": dict(ws=wst(icu=0)),
    "neuro_missing": dict(ws=wst(neuro=None)),
    "no_ward_stats": dict(ws=None),
    "as_truncated": dict(asl=[AK], yday={"list_date": iso(1), "patients": [AK, as_pt("Kilo One", "910001", "711", ["Vanco"], -2),
                                                                          as_pt("Kilo Two", "910002", "712", ["Vanco"], -2)]}),
    "as_missing": dict(as_missing=True),
    "as_empty": dict(asl=[]),
    "as_stale": dict(yday={"list_date": iso(2), "patients": [AK]}),   # today's list dated as the last one: no new list
    "as_older": dict(yday={"list_date": iso(3), "patients": [AK]}),
    "floors_failed": dict(ws=dict(wst(), floors={"status": "failed", "rows": 60})),   # a failed read is a missing doc
    "no_roster": dict(roster=None),
    "empty_roster": dict(roster=""),
}
for k, kw in PAUSE.items():
    o = run_match("pause_" + k, "c_day1", 2, **kw)
    ok("pause_" + k, "P0002" in o["census"] and ab(o) == [1, iso(1), iso(1)] and not dropped(o)
       and any(f.startswith("absence count paused: ") for f in o["flags"])
       and any(q.get("kind") == "note" and q["text"].startswith("Absence count paused today: ") for q in o["q"]),
       (o["flags"], o["q"], o["state"].get("absent_runs")))
p = run_match("pause_floors_truncated_then_complete", "pause_floors_truncated", 3)
ok("pause_then_drop", "P0002" not in p["census"] and dropped(p) and dropped(p)[0]["since"] == iso(1), (p["flags"], p["q"]))
# the docs a patient needs: the adult docs, the docs of the patient's last rows, the Pediatrics Handoff when not known
o = run_match("pause_peds_doc_docs_unknown", "c_day1", 2, ws=wst(peds=None))
ok("pause_peds_doc_docs_unknown", "P0002" in o["census"] and ab(o) == [1, iso(1), iso(1)] and "the peds doc" in " ".join(o["flags"]), o["flags"])
DOCS = lambda d: {"absent_slots": dict(HIST, _docs={"P0002": d})}
o1 = run_match("docs_floors_d1", P0(), 1, extra_state=DOCS(["floors"]))
o = run_match("docs_floors_peds_missing", "docs_floors_d1", 2, ws=wst(peds=None))
ok("docs_known_adult_peds_missing_counts", "P0002" not in o["census"] and dropped(o), o["flags"])
PED = lambda: dict(P0(), P0006=rec("Papa Small", "900006", "312"))
o1 = run_match("ped312_d0", PED(), 0, extra_state={"absent_slots": dict(HIST)},
               wards=fill(0) + [ward("Papa Small", "312", "(%s) ok" % dm(0), doc="Pediatrics")])
ok("ped312_docs_remembered", o1["state"]["absent_slots"]["_docs"].get("P0006") == ["peds"], o1["state"]["absent_slots"].get("_docs"))
o = run_match("ped312_d1", "ped312_d0", 1, ws=wst(peds=None))
o = run_match("ped312_d2", "ped312_d1", 2, ws=wst(peds=None))
ok("ped312_peds_missing_pauses", "P0006" in o["census"] and ab(o, "P0006") is None and not dropped(o, "P0006"), (o["flags"], o["state"].get("absent_runs")))
o = run_match("ped312_d3", "ped312_d2", 3)
o = run_match("ped312_d4", "ped312_d3", 4)
ok("ped312_counts_when_read", "P0006" not in o["census"] and dropped(o, "P0006"), o["flags"])
o = run_match("pause_note_only_when_counting", P0(), 1, ws=wst(floors=20), extra_state=S_HIST)
ok("pause_note_only_when_counting", ab(o) is None and not o["q"] and not any(f.startswith("absence count paused") for f in o["flags"]), (o["flags"], o["q"]))
# a truncated first absent run with no doc history: the adult rows against the last run's (run_stats) do not pass
o = run_match("seed_truncated_not_seeded", P0(), 0, ws=wst(floors=10, icu=5, cardio=5, neuro=5))
ok("seed_truncated_not_seeded", ab(o) is None, o["state"].get("absent_runs"))
o = run_match("bad_state_entry", P0(), 1, extra_state={"absent_runs": {"P0002": ["x", "", ""]}, "absent_slots": dict(HIST)})
ok("bad_state_entry_read_as_zero", ab(o) == [1, iso(1), iso(1)] and any(q.get("kind") == "note" and "malformed" in q["text"] for q in o["q"]), o["q"])
o = run_match("bad_state_types", P0(), 1, extra_state={"absent_runs": [1, 2], "absent_slots": "x"})
ok("bad_state_types_load", ab(o) == [0, iso(1), iso(1)] and any("malformed" in q.get("text", "") for q in o["q"]), o["q"])

# ---------------------------------------------------------------- 3. same-day re-run
for tag, day in (("c_day1", 1), ("c_day2", 2), ("seed_day0", 0), ("pause_floors_truncated", 2)):
    r1 = rerun(tag, day)
    ok("rerun_same_" + tag, same_result(out(tag), r1), (out(tag)["flags"], r1["flags"], out(tag)["q"], r1["q"],
                                                        out(tag)["state"].get("absent_runs"), r1["state"].get("absent_runs")))
    r2 = rerun(tag + "_rerun", day)
    ok("rerun_twice_same_" + tag, same_result(out(tag), r2), (r2["flags"], r2["state"].get("absent_runs")))
ok("rerun_not_double_counted", ab(out("c_day1_rerun")) == [1, iso(1), iso(1)] and ab(out("c_day1_rerun_rerun")) == [1, iso(1), iso(1)])
ok("rerun_drop_has_run_prev", out("c_day2")["state"]["patients"]["P0002"].get("run_prev", {}).get("_date") == iso(2),
   out("c_day2")["state"]["patients"]["P0002"])
ok("rerun_drop_next_day_same", same_result(run_match("c_day3_after_rerun", "c_day2_rerun", 3), c3))
# a re-run on a day whose history was truncated before the first run: the pre-run history (_was) is read, not today's
o = run_match("rerun_hist_a", P0(), 1, ws=wst(floors=50), extra_state={"absent_slots": dict(HIST, floors=[100, 10])})
ok("rerun_hist_paused", ab(o) is None and "P0002" in o["census"], o["state"].get("absent_runs"))
ok("rerun_hist_same", same_result(o, rerun("rerun_hist_a", 1)))

# a re-run with other inputs recomputes from the morning snapshot: the same as a fresh run on those inputs
CHANGED = [("asmissing_after_complete", "c_day1", 1, dict(extra_state=S_HIST), dict(as_missing=True)),
           ("present_after_absent", "c_day1", 1, dict(extra_state=S_HIST), dict(roster=RO + "702 Golf Will CH\n")),
           ("absent_after_present", "reset_roster", 2, dict(roster=RO + "702 Golf Will CH\n"), {}),
           ("truncated_after_drop", "c_day2", 2, {}, dict(ws=wst(floors=10))),
           ("complete_after_paused", "pause_floors_truncated", 2, dict(ws=wst(floors=20)), {})]
for name, tag, day, kw1, kw2 in CHANGED:
    morning = J(os.path.join(W, tag, "state.json"))
    x2 = run_match("chg_" + name, tag, day, **kw2)                                  # from the first run's state_matched
    f2 = run_match("chg_" + name + "_fresh", morning, day, **kw2)                   # from the morning state
    ok("rerun_changed_" + name, x2["census"] == f2["census"] and x2["archived_today"] == f2["archived_today"]
       and x2["state"].get("absent_runs") == f2["state"].get("absent_runs") and x2["q"] == f2["q"] and x2["flags"] == f2["flags"],
       (x2["state"].get("absent_runs"), f2["state"].get("absent_runs"), x2["flags"], f2["flags"]))
# the repro: a complete first run, then a re-run with no AS list; the next complete day is the first counted run
r1 = run_match("chg_next_day", "chg_asmissing_after_complete", 2)
ok("rerun_changed_no_early_drop", "P0002" in r1["census"] and not dropped(r1) and ab(r1) == [1, iso(2), iso(2)], (r1["flags"], ab(r1)))

# the doc history is kept whoever is absent: a patient absent after a day with nobody absent drops on the 2nd run
prev = P0()
for n in range(3):
    h0 = run_match("hist_nobody_absent_%d" % n, prev, n, roster=RO + "702 Golf Will CH\n")
    prev = "hist_nobody_absent_%d" % n
h1 = run_match("hist_absent_1", prev, 3)
h2 = run_match("hist_absent_2", "hist_absent_1", 4)
ok("hist_kept_whoever_absent", h0["state"]["absent_slots"]["floors"] == [60] * 3 and ab(h1) == [1, iso(3), iso(3)]
   and "P0002" not in h2["census"] and dropped(h2), (h0["state"].get("absent_slots"), ab(h1), h2["flags"]))
# a doc that stays short never becomes its own baseline (the baseline: the largest of the last good reads)
prev = run_match("short_0", P0(), 0, extra_state=S_HIST)
for d in range(1, 6):
    o = run_match("short_%d" % d, "short_%d" % (d - 1), d, ws=wst(floors=12))
    ok("short_doc_keeps_pausing_%d" % d, "P0002" in o["census"] and ab(o) == [1, iso(0), iso(0)] and not dropped(o)
       and o["state"]["absent_slots"]["floors"] == [60] * 4, (ab(o), o["state"]["absent_slots"].get("floors")))
o = run_match("short_back", "short_5", 6)
ok("short_doc_back_counts", "P0002" not in o["census"] and dropped(o), o["flags"])
ok("baseline_is_max", match.slot_ok({"status": "read", "rows": 40}, [70, 30, 30]) is False
   and match.slot_ok({"status": "read", "rows": 42}, [70, 30, 30]) is True and match.slot_ok({"status": "failed", "rows": 70}, [70]) is False)

# the roster and the service list patients[] against their last good counts (the repro: a roster cut to 1 of 3 lines)
RO3 = RO + "703 Hotel Rest CH\n"
P3 = lambda: dict(P0(), P0003=rec("Hotel Rest", "900003", "703"))
r0 = run_match("ro_full", P3(), 0, roster=RO3, extra_state=S_HIST)
for n in (1, 2, 3):
    o = run_match("ro_cut_%d" % n, "ro_full" if n == 1 else "ro_cut_%d" % (n - 1), n, roster="701 Alpha Keeper CH\n")
    ok("roster_cut_pauses_%d" % n, {"P0002", "P0003", "P0005"} <= set(o["census"]) and not o["state"].get("absent_runs", {}).get("P0003")
       and (ab(o) or [0])[0] == 1 and any("the roster (1 lines; the last one 3)" in f for f in o["flags"]), (o["flags"], o["state"].get("absent_runs")))
ok("roster_cut_no_note_before_5_runs", any(q.get("kind") == "note" and q["text"].startswith("Absence count paused: the roster at 1 vs baseline 3")
                               for q in run_match("ro_cut_4", "ro_cut_3", 4, roster="701 Alpha Keeper CH\n")["q"]) is False)
SVP = lambda n: [{"name": "Filler %s Person" % chr(65 + i), "mrn": "95000%d" % i} for i in range(n)]
v0 = run_match("svc_full", P0(), 0, today_svc=svc(-1, patients=SVP(5), fill=False), extra_state=S_HIST)
v1 = run_match("svc_cut", "svc_full", 1, today_svc=svc(0, patients=SVP(1), fill=False))
ok("svc_cut_pauses", (ab(v1) or [0])[0] == 1 and any("the service list (1 patients; the last one 5)" in f for f in v1["flags"]), (v1["flags"], ab(v1)))
v2 = run_match("svc_back", "svc_cut", 2, today_svc=svc(1, patients=SVP(5), fill=False))
ok("svc_back_counts", "P0002" not in v2["census"] and dropped(v2), v2["flags"])

# update email evidence: an unquoted line of an email of the last 4 days that is not a sign-off or discharge line
EMAILS = {"old_email": ("=== %sT07:00:00Z\nGolf Will stable\n" % iso(-5), False),
          "quoted_line": ("=== %sT07:00:00Z\nsee below\n> Golf Will stable\n" % iso(2), False),
          "quoted_html": ("=== %sT07:00:00Z\nsee below\n&gt; Golf Will stable\n" % iso(2), False),
          "discharge_line": ("=== %sT07:00:00Z\nGolf Will discharged home\n" % iso(2), True),   # only a sign-off line settles
          "wound_discharge": ("=== %sT07:00:00Z\nGolf Will 702: wound discharge less, continue the same plan\n" % iso(2), True),

          "recent_plain": ("=== %sT07:00:00Z\nGolf Will stable on day 5\n" % iso(-2), True),
          "undated_plain": ("Golf Will stable\n", True)}
# a sign-off line removes nobody (Chris 14.12.2026) and is not presence either: the absence count decides, as with no email
o = run_match("email_signoff_line", "c_day1", 2, email="=== %sT07:00:00Z\nGolf Will: ID signed off\n" % iso(2))
ok("email_signoff_line_no_removal_rule", "P0002" not in o["census"] and dropped(o)
   and not any(f.startswith("removed: Golf Will (P0002): update email") for f in o["flags"])
   and any(f.startswith("removed: Golf Will (P0002): absent 2 runs") for f in o["flags"]), o["flags"])
for k, (em, present) in EMAILS.items():
    o = run_match("email_" + k, "c_day1", 2, email=em)
    ok("email_" + k, ("P0002" in o["census"] and ab(o) is None) if present else ("P0002" not in o["census"] and dropped(o)),
       (o["flags"], ab(o)))

# a doc short on 5 runs in a row: one [note] a day naming the reset command (no patient name); the reset seeds again
prev = run_match("long_0", P0(), 0, extra_state=S_HIST)
notes_by_day = {}
for n in range(1, 7):
    o = run_match("long_%d" % n, "long_%d" % (n - 1), n, ws=wst(floors=12))
    notes_by_day[n] = [q["text"] for q in o["q"] if q.get("kind") == "note" and q["text"].startswith("Absence count paused: the floors doc")]
ok("long_pause_note_from_5th_run", [len(notes_by_day[n]) for n in range(1, 7)] == [0, 0, 0, 0, 1, 1]
   and "the floors doc at 12 vs baseline 60 for 5 runs (since %s)" % dm(1) in notes_by_day[5][0]
   and "run.py absence-reset --doc floors" in notes_by_day[5][0] and GW not in notes_by_day[5][0], notes_by_day)
item = runmod.membership_item({"kind": "note", "text": notes_by_day[6][0]})
ok("long_pause_note_route", recon.run_item_route(item)[0] == "note", recon.run_item_route(item))
stp = os.path.join(W, "long_6", "o", "state_matched.json")
rr = subprocess.run([PY, os.path.join(I, "run.py"), "absence-reset", "--doc", "floors", "--state", stp], capture_output=True, text=True)
sr = J(stp)["absent_slots"]
ok("absence_reset_cmd", rr.returncode == 0 and "ABSENCE RESET OK" in rr.stdout and "floor 12" in rr.stdout and "floors" not in sr
   and "floors" not in sr["_was"]["sl"] and sr["_reset"] == {"floors": 12} and sr["_was"]["sl"]["_reset"] == {"floors": 12}
   and "_ref" not in sr and "floors" not in sr.get("_short", {}) and sr["icu"] == [20] * 5 and "_retired" not in sr, (rr.stdout, rr.stderr, sr))
for bad, txt in (("ward9", None), ("floors", "[]"), ("floors", "{\"absent_slots\": [1]}"), ("floors", "not json")):
    bp = stp if txt is None else os.path.join(W, "bad_state.json")
    if txt is not None:
        open(bp, "w").write(txt)
    rr = subprocess.run([PY, os.path.join(I, "run.py"), "absence-reset", "--doc", bad, "--state", bp], capture_output=True, text=True)
    ok("absence_reset_bad_%s_%s" % (bad, (txt or "doc")[:6].strip("[{\" ")), rr.returncode != 0 and "Traceback" not in rr.stderr
       and ("ABSENCE RESET FAIL" in rr.stdout or txt is None), rr.stdout + rr.stderr)
# after the reset the doc seeds again: the patients who need it wait for 3 good reads at its new size, then count
shutil.copytree(os.path.join(W, "long_6"), os.path.join(W, "long_6b"))   # the reset state, for the misuse branch below
prev = "long_6"
for n in (7, 8, 9):
    o = run_match("reset_%d" % n, prev, n, ws=wst(floors=12))
    prev = "reset_%d" % n
    ok("reset_seeds_%d" % n, "P0002" in o["census"] and ab(o)[0] == 1 and not dropped(o), (ab(o), o["flags"]))
ok("reset_new_baseline", o["state"]["absent_slots"]["floors"] == [12] * 3 and "_reset" not in o["state"]["absent_slots"], o["state"]["absent_slots"])
o = run_match("reset_10", prev, 10, ws=wst(floors=12))
ok("reset_then_counts", "P0002" not in o["census"] and dropped(o), (o["flags"], ab(o)))
# a 3-row read right after the reset never becomes the baseline (the recent size, 12, is its floor)
o = run_match("reset_short_7", "long_6b", 7, ws=wst(floors=3))
ok("reset_short_read_not_baseline", "P0002" in o["census"] and "floors" not in o["state"]["absent_slots"]
   and o["state"]["absent_slots"]["_reset"] == {"floors": 12}, o["state"]["absent_slots"])
# misuse: a reset of a doc that is fine only delays the count (3 good reads), never drops early
r1 = run_match("misuse_1", P0(), 1, extra_state=S_HIST)
subprocess.run([PY, os.path.join(I, "run.py"), "absence-reset", "--doc", "icu", "--state", os.path.join(W, "misuse_1", "o", "state_matched.json")], capture_output=True)
prev = "misuse_1"
for n in (2, 3, 4):
    o = run_match("misuse_%d" % n, prev, n)
    prev = "misuse_%d" % n
    ok("misuse_reset_delays_%d" % n, "P0002" in o["census"] and ab(o)[0] == 1, (ab(o), o["flags"]))
o = run_match("misuse_5", prev, 5)
ok("misuse_reset_then_drops", "P0002" not in o["census"] and dropped(o), o["flags"])

# a doc missing (or failed) on every run: no drop, ever; after 5 runs one [note] a day (fix the source or edit the roster);
# a reset does not help a doc that is not read
prev = run_match("gone_0", P0(), 0, extra_state=S_HIST)
for n in range(1, 7):
    o = run_match("gone_%d" % n, "gone_%d" % (n - 1), n, ws=wst(cardio=None) if n % 2 else dict(wst(), cardio={"status": "failed", "rows": 3}))
    nt = [q["text"] for q in o["q"] if q.get("kind") == "note" and q["text"].startswith("Absence count paused: the cardio doc")]
    ok("doc_gone_%d" % n, "P0002" in o["census"] and not dropped(o) and len(nt) == (1 if n >= 5 else 0)
       and (n < 5 or ("fix the source or edit the roster" in nt[0] and "for %d runs" % n in nt[0] and GW not in nt[0])), (nt, o["flags"]))
rr = subprocess.run([PY, os.path.join(I, "run.py"), "absence-reset", "--doc", "cardio", "--state", os.path.join(W, "gone_6", "o", "state_matched.json")],
                    capture_output=True, text=True)
prev = "gone_6"
for n in range(7, 11):
    o = run_match("gone_%d" % n, prev, n, ws=wst(cardio=None))
    prev = "gone_%d" % n
ok("doc_gone_reset_no_drop", rr.returncode == 0 and "P0002" in o["census"] and not dropped(o), (rr.stdout, o["flags"]))

# the service list missing, unreadable or empty pauses the count (the repro: present only in patients[] on day 1)
SL1 = svc(0, patients=[{"pid": "P0002", "name": GW, "mrn": "900002", "updated_at": at(0, 8)}])
o = run_match("svc_only_1", P0(), 1, today_svc=SL1, extra_state=S_HIST)
for k, sv in (("missing", "none"), ("no_patients", {"last_edit_at": at(1, 16), "removed": []}), ("empty", svc(1, fill=False))):
    o2 = run_match("svc_%s_2" % k, "svc_only_1", 2, today_svc=sv)
    o3 = run_match("svc_%s_3" % k, "svc_%s_2" % k, 3, today_svc=sv)
    ok("svc_%s_no_drop" % k, "P0002" in o3["census"] and not dropped(o3) and ab(o3) is None, (o3["flags"], ab(o3)))
    o3 = run_match("svc_%s_counting" % k, "c_day1", 2, today_svc=sv)
    ok("svc_%s_pauses" % k, "P0002" in o3["census"] and not dropped(o3) and ab(o3) == [1, iso(1), iso(1)]
       and any(f.startswith("absence count paused") and "service list" in f for f in o3["flags"]), (o3["flags"], ab(o3)))

# a doc's floor leaves out the patients already counted absent: 2 of 5 patients of a small doc leave, the count goes on
NE = {"P%04d" % (10 + i): rec(nm, "97000%d" % i, "8%02d" % i) for i, nm in enumerate(("Quinn Alder", "Rhea Birchwood", "Saul Cedarlane",
                                                                                     "Tamsin Dunmore", "Ulric Elmhurst"))}
NEW = lambda d, keep: fill(d) + [ward(NE[p]["name"], NE[p]["synth"]["_room"], "(%s) ok" % dm(d), doc="neuro") for p in keep]
SN = {"absent_slots": dict(HIST, neuro=[5, 5, 5], _docs={p: ["neuro"] for p in NE})}
RN = RK = RO   # the neuro patients are known by their neuro rows only (carried on the list)
o = run_match("neuro_0", dict(P0(), **NE), 0, roster=RN, wards=NEW(0, NE), ws=wst(neuro=5), extra_state=SN)
keep = sorted(NE)[:3]
o1 = run_match("neuro_1", "neuro_0", 1, roster=RK, wards=NEW(1, keep), ws=wst(neuro=3))
o2 = run_match("neuro_2", "neuro_1", 2, roster=RK, wards=NEW(2, keep), ws=wst(neuro=3))
gone = sorted(NE)[3:]
ok("small_doc_40pct_leave_counts", all(p not in o2["census"] and dropped(o2, p) for p in gone), (o1["flags"], o2["flags"]))
# 3 of 5 leave: the doc pauses (under 0.6 of its baseline); the reset of that doc lets the count go on
keep = sorted(NE)[:2]
prev = "neuro_0"
for n in range(1, 4):
    o = run_match("neuro3_%d" % n, prev, n, roster=RK, wards=NEW(n, keep), ws=wst(neuro=2))
    prev = "neuro3_%d" % n
ok("small_doc_60pct_leave_pauses", all(p in o["census"] for p in sorted(NE)[2:]), o["flags"])
subprocess.run([PY, os.path.join(I, "run.py"), "absence-reset", "--doc", "neuro", "--state", os.path.join(W, prev, "o", "state_matched.json")], capture_output=True)
sr = J(os.path.join(W, prev, "o", "state_matched.json"))["absent_slots"]
ok("small_doc_reset_clears_floor", all("neuro" not in v for v in sr["_docs"].values()) and sr["_reset"] == {"neuro": 2}, sr)
for n in range(4, 9):
    o = run_match("neuro3_%d" % n, prev, n, roster=RK, wards=NEW(n, keep), ws=wst(neuro=2))
    prev = "neuro3_%d" % n
    if n == 6:
        ok("small_doc_reset_seeds", all(p in o["census"] for p in sorted(NE)[2:]), o["flags"])
ok("small_doc_reset_then_drop", all(p not in o["census"] for p in sorted(NE)[2:]), o["flags"])

# any mention is presence: an undated row, a row of a doc not updated for 6 days, a row dated 31/12 read on 2 January
ROWS = {"undated_cardio": [ward(GW, "702", "septic shock, on pressors", doc="cardio")],
        "undated_peds": [ward(GW, "702", "afebrile", doc="Pediatrics")],
        "six_days_old": [ward(GW, "702", "(%s) afebrile" % dm(-5), doc="icu")]}
for k, extra_rows in ROWS.items():
    o = run_match("anyrow_" + k, "c_day1", 2, wards=fill(2) + extra_rows)
    ok("any_row_present_" + k, "P0002" in o["census"] and ab(o) is None and not any(f.startswith("possibly gone: P0002") for f in o["flags"]),
       (o["flags"], ab(o)))
NY = dt.date(2027, 1, 2)
ny = lambda n: (NY + dt.timedelta(days=n)).strftime("%d.%m.%Y")
st_ny = {"version": 2, "date": "2027-01-01", "next_pid": 40, "observations": [], "roster_last": None, "run_stats": {"ward_rows": 105},
         "patients": P0(), "absent_slots": dict(HIST)}
d = os.path.join(W, "newyear"); os.makedirs(d)
J(os.path.join(d, "state.json"), st_ny)
J(os.path.join(d, "as.json"), {"list_date": "2027-01-02", "patients": [AK]}); J(os.path.join(d, "as_yday.json"), {"list_date": "2027-01-01", "patients": [AK]})
J(os.path.join(d, "wards.json"), [ward("Alpha Keeper", "701", "(02/01) ok"), ward("Nora Kettle", "705", "(02/01) ok"),
                                  ward(GW, "702", "(31/12) afebrile, plan per primary", doc="icu")])
J(os.path.join(d, "ams.json"), []); J(os.path.join(d, "wst.json"), wst()); J(os.path.join(d, "svc.json"), svc(-1))
open(os.path.join(d, "roster.txt"), "w").write(RO); open(os.path.join(d, "email.txt"), "w").write("")
r = subprocess.run([PY, os.path.join(I, "match.py"), *(os.path.join(d, f) for f in ("state.json", "as.json", "wards.json", "ams.json")),
                    os.path.join(d, "o"), "--date", "02.01.2027", "--as-yday", os.path.join(d, "as_yday.json"), "--allow-orphans",
                    "--roster", os.path.join(d, "roster.txt"), "--ward-stats", os.path.join(d, "wst.json"),
                    "--update-text", os.path.join(d, "email.txt"), os.path.join(d, "svc.json")], capture_output=True, text=True)
o = out("newyear")
ok("any_row_present_new_year", r.returncode == 0 and "P0002" in o["census"] and "absent_runs" not in o["state"], (r.stderr[-300:], o["flags"]))

# back after an absence drop: a roster line or a service list patients[] entry brings the patient back, with one settled line
for k, kw in (("roster", dict(roster=RO + "702 Golf Will CH\n")),
              ("svc_pid", dict(today_svc=svc(2, patients=[{"pid": "P0002", "updated_at": at(3, 6)}]))),
              ("svc_name", dict(today_svc=svc(2, patients=[{"name": GW, "mrn": "900002", "updated_at": at(3, 6)}]))),
              ("handoff_cs_id", dict(wards=fill(3) + [ward(GW, "702", "Cs ID (%s) febrile" % dm(3), consult=True)]))):
    o = run_match("return_" + k, "c_day2", 3, **kw)
    rf = [f for f in o["flags"] if f.startswith("re-entered: P0002")]
    ok("return_after_drop_" + k, "P0002" in o["census"] and len(rf) == 1 and rf[0].endswith("(back after absence drop)")
       and not DOSE_RE.search(rf[0]) and not any(q.get("kind") == "readd" for q in o["q"])
       and o["state"]["patients"]["P0002"]["archived"] is None and o["state"]["patients"]["P0002"]["archived_reason"] == "", (rf, o["flags"]))
o = run_match("return_rerun_check", "return_roster", 4, roster=RO + "702 Golf Will CH\n")
ok("return_flag_once", not any(f.startswith("re-entered: P0002") for f in o["flags"]), o["flags"])

# one line per dropped patient: no 'kept:' (rule B) line beside its 'removed:' line on the drop run
ok("drop_run_one_line", not any(f.startswith("kept: Golf Will (P0002)") for f in c2["flags"]) and len(rm) == 1, c2["flags"])
# removed in the app after an absence drop: an app removal like any other (it sticks; evidence is a question)
o = run_match("app_after_drop", "c_day2", 3, today_svc=svc(2, removed=[{"pid": "P0002", "name": GW, "mrn": "900002", "removed_at": at(3, 7)}]))
r2 = o["state"]["patients"]["P0002"]
ok("app_removal_after_drop_recorded", "P0002" not in o["census"] and match.app_removed(r2) and r2.get("removed_at") == at(3, 7)
   and any(f.startswith("removed: Golf Will (P0002): removed by a fellow in the service list") and f.endswith("(after the absence drop)")
           for f in o["flags"]), (o["flags"], r2))
for k, kw in (("roster", dict(roster=RO + "702 Golf Will CH\n")),
              ("cs_id", dict(wards=fill(4) + [ward(GW, "702", "Cs ID (%s) febrile" % dm(4), consult=True)]))):
    o = run_match("app_after_drop_" + k, "app_after_drop", 4, **kw)
    # a roster line is a question; a same-stay Cs ID tag alone is settled, no question (Chris 19.12.2026)
    ok("app_removal_after_drop_sticks_" + k, "P0002" not in o["census"] and not any(f.startswith("re-entered: P0002") for f in o["flags"])
       and [q["kind"] for q in o["q"] if q.get("pid") == "P0002"] == (["readd"] if k == "roster" else [])
       and (k == "roster" or any(f.startswith("not re-entered: P0002 removed in the app") and f.endswith("settled, no question, not on the ID list (Chris 19.12.2026)")
                                 for f in o["flags"])), (o["flags"], o["q"]))

# the removal read on the same run as a source naming the patient: one 'removed:' line, the archive date stays the drop day,
# not 'off the list today'; the same as for an active patient (a roster line: nothing more; new on the AS list: kept off,
# no question); an app final note likewise; a same-day re-run gives the same
RMV = svc(2, removed=[{"pid": "P0002", "name": GW, "mrn": "900002", "removed_at": at(3, 7)}])
FN = {"edits": [{"kind": "plan", "pid": "P0002", "at": at(3, 7), "fields": {"Plan": "Final note on leaving the ID list 13/09/26"}}]}
for k, kw in (("A_roster", dict(roster=RO + "702 Golf Will CH\n", today_svc=RMV)),
              ("A3_as_new", dict(asl=[AK, as_pt(GW, "900002", "702", ["Vanco"], 3)], today_svc=RMV)),
              ("F_final_note_roster", dict(roster=RO + "702 Golf Will CH\n", edits=FN))):
    o = run_match("same_run_" + k, "c_day2", 3, **kw)
    r2 = o["state"]["patients"]["P0002"]
    rml = [f for f in o["flags"] if f.startswith("removed: Golf Will (P0002)")]
    ok("app_after_drop_same_run_" + k, len(rml) == 1 and rml[0].endswith("(after the absence drop)") and r2["archived"] == iso(2)
       and match.app_removed(r2) and r2.get("removed_at") == at(3, 7) and not o["archived_today"] and "P0002" not in o["census"]
       and not o["q"] and not any(f.startswith(("not re-entered:", "asked:", "re-entered:")) for f in o["flags"])
       and (k != "A3_as_new" or any(f.startswith("removed today (P0002) and new on today's AS list: kept off") for f in o["flags"])),
       (o["flags"], o["q"], o["archived_today"], r2.get("archived")))
    ok("app_after_drop_same_run_rerun_" + k, same_result(o, rerun("same_run_" + k, 3)))

# ---------------------------------------------------------------- 4. interplay with app removals
APPRM = svc(1, removed=[{"pid": "P0002", "name": GW, "mrn": "900002", "removed_at": at(1, 7)}])
a1 = run_match("app_removed_today", "c_day1", 2, today_svc=APPRM)
ok("app_removal_wins", "P0002" not in a1["census"] and match.app_removed(a1["state"]["patients"]["P0002"])
   and ab(a1) is None and not dropped(a1) and "absent_runs" not in a1["state"], (a1["flags"], a1["q"]))
a2 = run_match("app_removed_later", "app_removed_today", 3)
# Chris 16.12.2026 (signed off is not gone): an app-removed patient is never counted as a census patient (no possibly
# gone:, no dropped item); it is followed off the list as signed off, its own count starting the run after the removal
ok("app_removed_never_counted", ab(a2) == [1, iso(3), iso(3)] and not a2["q"] and not any(f.startswith("possibly gone: P0002") for f in a2["flags"])
   and any(f.startswith("signed off, absent: P0002") for f in a2["flags"]), (a2["q"], a2["state"].get("absent_runs")))
OFF = dict(P0(), P0002=dict(rec(GW, "900002", "702", active=False), archived=iso(-2),
                            archived_reason="removed by a fellow in the service list (%s)" % iso(-3), removed_at=at(-3)))
a3 = run_match("app_removed_old", OFF, 1, extra_state=S_HIST)
ok("app_removed_old_not_counted", "absent_runs" not in a3["state"] and not a3["q"], (a3["q"], a3["state"].get("absent_runs")))
# a patient dropped for absence comes back by the existing rules, with no re-add question
BACK = {
    "roster": (dict(roster=RO + "702 Golf Will CH\n"), None),
    "handoff_cs_id": (dict(wards=fill(3) + [ward(GW, "702", "Cs ID (%s) febrile" % dm(3), consult=True)]), "re-entered: P0002 handoff"),
    "as_new_order": (dict(asl=[AK, as_pt(GW, "900002", "702", ["Vanco"], 3)]), "re-entered: P0002 AS list"),
    "email": (dict(email="=== %sT07:00:00Z\nGolf Will re-consulted for ID, new fever\n" % iso(3)), "re-entered: P0002 update email"),
}
for k, (kw, fl) in BACK.items():
    o = run_match("back_" + k, "c_day2", 3, **kw)
    ok("back_" + k, "P0002" in o["census"] and not any(q.get("kind") == "readd" for q in o["q"])
       and not any(f.startswith(("asked:", "not re-entered:")) for f in o["flags"]) and (fl is None or any(f.startswith(fl) for f in o["flags"])),
       (o["census"], o["flags"], o["q"]))
# an app plan note saying discharged on the drop run: the settled drop only, no 'remove?' question
DC = {"edits": [{"kind": "plan", "pid": "P0002", "at": at(2, 7), "fields": {"Plan": "Discharged home today"}}]}
o = run_match("plan_on_drop", "c_day1", 2, edits=DC)
ok("plan_note_on_drop_run", [(q["kind"], q.get("pid")) for q in o["q"]] == [("dropped", "P0002")]
   and not any(f.startswith("asked:") for f in o["flags"]) and "asked_plan" not in o["state"]["patients"]["P0002"], (o["q"], o["flags"]))
o = run_match("plan_on_paused", "c_day1", 2, edits=DC, ws=wst(floors=10))
ok("plan_note_asked_when_not_dropped", "P0002" in o["census"] and [q["kind"] for q in o["q"] if q.get("pid") == "P0002"] == ["plan_note"]
   and o["state"]["patients"]["P0002"].get("asked_plan") == at(2, 7), (o["q"], o["flags"]))
o = run_match("back_svc_patients_no_question", "c_day2", 3, today_svc=svc(2, patients=[{"pid": "P0002", "name": GW, "updated_at": at(3, 6)}]))
ok("back_svc_patients_no_question", not any(q.get("kind") == "readd" for q in o["q"]), o["q"])

# ---------------------------------------------------------------- 5. five days, finalize and state parts between days


def carry(tag, n):
    """finalize the run's state_matched (a minimal synthesis), pack it into parts and unpack them: tomorrow's state."""
    o = os.path.join(W, tag, "o")
    pids = [p["pid"] for p in J(os.path.join(o, "census.json"))["patients"]]
    syn = os.path.join(W, tag, "synth_min.py")   # one file per run: a module loaded once is not read again
    open(syn, "w").write("E = {'pendings': [], 'issues': [], 'abx_other': []}\nSYNTH = {p: dict(E) for p in %r}\nSIGNED_OFF = {}\n" % pids)
    new = os.path.join(W, tag, "state_new.json")
    state_io.finalize(os.path.join(o, "state_matched.json"), syn, os.path.join(o, "census.json"), "MISSING", iso(n), new)
    pdir = os.path.join(W, tag, "parts")
    state_io.pack(new, pdir)
    mails = os.path.join(W, tag, "mails")
    os.makedirs(mails)
    for f in sorted(os.listdir(pdir)):
        if f.startswith("part"):
            J(os.path.join(mails, f + ".json"), {"plaintext_body": open(os.path.join(pdir, f), encoding="utf-8").read()})
    back = os.path.join(W, tag, "state_unpacked.json")
    state_io.unpack([mails], back)
    return J(back)


FIVE = {"P0001": rec("Alpha Keeper", "900001", "701"), "P0002": rec(GW, "900002", "702"), "P0003": rec("Hotel Rest", "900003", "703"),
        "P0004": rec("Mike Member", "800004", "704"), "P0005": rec("Nora Kettle", "800005", "705")}
st = {"version": 2, "date": iso(-1), "next_pid": 40, "observations": [], "roster_last": None, "patients": FIVE, "run_stats": {"ward_rows": 105},
      "absent_slots": {k: v[:2] for k, v in HIST.items()}}   # 2 good reads: the first day is still seeding
R5 = RO + "703 Hotel Rest CH\n704 Mike Member CH\n"
plan = [   # day: roster, ward stats, wards extra, service list, what to check
    (0, R5, wst(), [ward("Hotel Rest", "703", "(%s) ok" % dm(0))], None),
    (1, R5, wst(floors=15), [], svc(0, removed=[{"pid": "P0004", "name": "Mike Member", "removed_at": at(1, 6)}])),
    (2, R5.replace("703 Hotel Rest CH\n", ""), wst(), [], None),
    (3, R5.replace("703 Hotel Rest CH\n", ""), wst(), [], None),
    (4, R5.replace("703 Hotel Rest CH\n", ""), wst(), [ward(GW, "702", "Cs ID (%s) new fever" % dm(4), consult=True)], None)]
res = {}
for n, ros, ws, extra, sv in plan:
    tag = "five_day%d" % n
    res[n] = run_match(tag, st, n, roster=ros, ws=ws, wards=fill(n) + extra, today_svc=sv)
    st = carry(tag, n)
    ok("five_day%d_state_carries_count" % n, st.get("absent_runs") == res[n]["state"].get("absent_runs")
       and st.get("absent_slots") == res[n]["state"].get("absent_slots"), (st.get("absent_runs"), res[n]["state"].get("absent_runs")))
ok("five_d0_seed", ab(res[0]) == [0, iso(0), iso(0)] and "P0003" not in (res[0]["state"].get("absent_runs") or {}))
ok("five_d1_paused_app_removal", ab(res[1]) == [0, iso(0), iso(0)] and "P0004" not in res[1]["census"]
   and match.app_removed(res[1]["state"]["patients"]["P0004"]), (res[1]["flags"], res[1]["state"].get("absent_runs")))
ok("five_d2_counts", ab(res[2]) == [1, iso(2), iso(0)] and ab(res[2], "P0003") == [1, iso(2), iso(2)]
   and "P0004" not in (res[2]["state"].get("absent_runs") or {}), res[2]["state"].get("absent_runs"))
ok("five_d3_drops_both", not {"P0002", "P0003"} & set(res[3]["census"]) and sorted(q["pid"] for q in dropped(res[3], "P0002") + dropped(res[3], "P0003")) == ["P0002", "P0003"]
   and "P0004" not in res[3]["census"], (res[3]["census"], res[3]["q"]))
ok("five_d4_reenters_no_question", "P0002" in res[4]["census"] and "P0003" not in res[4]["census"] and "P0004" not in res[4]["census"]
   and not any(q.get("kind") == "readd" for q in res[4]["q"]) and any(f.startswith("re-entered: P0002 handoff") for f in res[4]["flags"]),
   (res[4]["flags"], res[4]["q"]))
ok("five_d4_finalize_clears_archive", st["patients"]["P0002"]["archived"] is None and st["patients"]["P0002"]["active"] is True
   and st["patients"]["P0003"]["archived_reason"] == "absent 2 runs", (st["patients"]["P0002"], st["patients"]["P0003"]))

# ---------------------------------------------------------------- 6. fuzz: random sources, pauses and re-runs
# Each day draws the ward stats, the AS list, the roster, the service list and each candidate's one source at random
# (a paediatric patient in a numbered room seen only in the Pediatrics Handoff among them; quoted, old or discharge
# email lines that are no evidence); some days are re-run from state_matched with the same inputs (same result) or with
# other inputs (the same as a fresh run on those inputs from the morning state). The oracle: never dropped while present
# or on a run with any source short or missing, never before 2 complete absent runs, always by the 4th (when the docs'
# history is established at the start); the state parts carry the keys unchanged.
import random  # noqa: E402
CANDS = {"P0002": (GW, "900002", "702"), "P0003": ("Hotel Rest", "900003", "703"), "P0006": ("Papa Small", "900006", "312")}
NORMAL = dict(floors=60, icu=20, cardio=15, neuro=10, peds=12)
FILL_SVC = [{"name": "Filler %s Person" % c, "mrn": "95000%d" % i} for i, c in enumerate("ABC")]


def fz_gen(rnd, day, dead=None):
    ws_mode = rnd.choice(["normal"] * 6 + ["trunc", "zero", "missing", "failed", "nows"])
    ws = {k: {"status": "read", "rows": v} for k, v in NORMAL.items()}
    sl = {"normal": None, "nows": "all"}.get(ws_mode)
    if ws_mode in ("trunc", "zero", "missing", "failed"):
        sl = rnd.choice(["floors", "icu", "cardio", "neuro", "peds"])
        ws[sl] = {"trunc": {"status": "read", "rows": int(NORMAL[sl] * 0.3)}, "zero": {"status": "read", "rows": 0},
                  "missing": {"status": "missing"}, "failed": {"status": "failed", "rows": NORMAL[sl]}}[ws_mode]
    as_mode = rnd.choice(["ok"] * 6 + ["trunc", "empty", "missing", "stale"])
    ro_mode = rnd.choice(["ok"] * 7 + ["none", "empty", "trunc"])
    sv_mode = rnd.choice(["ok"] * 8 + ["trunc", "missing", "empty"])
    pres = {}
    for pid in CANDS:
        srcs = ["as", "roster", "handoff", "old_row", "email", "svc", "email_quoted", "email_old", "email_dc"] + (["peds_row"] if pid == "P0006" else [])
        pres[pid] = rnd.choice([None] * 6 + srcs)
    asl, roster, email, wards = [AK], RO, "", fill(day)
    pts = list(FILL_SVC) if sv_mode == "ok" else []
    yday = {"list_date": iso(day - 1), "patients": [AK]}
    if as_mode == "trunc":
        yday["patients"] = [AK] + [as_pt("Kilo %d" % i, "91000%d" % i, "71%d" % i, ["Vanco"], -2) for i in range(4)]
    for pid, src in pres.items():
        nm, mrn, room = CANDS[pid]
        if src == "as":
            asl.append(as_pt(nm, mrn, room, ["Cefe"], day - 3))
        elif src == "roster":
            roster += "%s %s CH\n" % (room, nm)
        elif src == "handoff":
            wards.append(ward(nm, room, "(%s) afebrile" % dm(day), doc="icu"))
        elif src == "old_row":   # any mention is presence: a row of a doc not updated for 6 days
            wards.append(ward(nm, room, "(%s) afebrile" % dm(day - 6), doc="icu"))
        elif src == "peds_row":
            wards.append(ward(nm, room, "(%s) afebrile" % dm(day), doc="Pediatrics"))
        elif src == "email":
            email += "=== %sT07:00:00Z\n%s stable, plan per primary\n" % (iso(day), nm)
        elif src == "email_quoted":
            email += "=== %sT07:00:00Z\nnoted\n> %s stable, plan per primary\n" % (iso(day), nm)
        elif src == "email_old":
            email += "=== %sT07:00:00Z\n%s stable, plan per primary\n" % (iso(day - 6), nm)
        elif src == "email_dc":
            email += "=== %sT07:00:00Z\n%s discharged home\n" % (iso(day), nm)
        elif src == "svc":
            pts.append({"pid": pid, "name": nm, "mrn": mrn, "updated_at": at(day - 1, 8)})
    if as_mode == "empty":
        asl = []
    if as_mode == "stale":
        yday = {"list_date": iso(day), "patients": [AK]}
    if ro_mode == "trunc":
        roster = "701 Alpha Keeper CH\n"
    for pid, src in list(pres.items()):   # a source not delivered, or no evidence, shows nobody
        if (src in ("roster",) and ro_mode != "ok") or (src == "as" and as_mode in ("empty", "missing")) \
                or src in ("email_quoted", "email_old") or (src == "svc" and sv_mode != "ok"):
            pres[pid] = None
    if dead and ws_mode != "nows":   # a doc retired from the hospital's handoffs: missing every day
        ws[dead] = {"status": "missing"}
    sv = {"missing": "none", "empty": dict(svc(day - 1), patients=[])}.get(sv_mode, dict(svc(day - 1), patients=pts))
    kw = dict(roster={"ok": roster, "none": None, "empty": "", "trunc": roster}[ro_mode], wards=wards, asl=asl, yday=yday,
              today_svc=sv, email=email, ws=None if ws_mode == "nows" else ws, as_missing=(as_mode == "missing"))
    rows_src = {pid: {"handoff": "icu", "old_row": "icu", "peds_row": "peds"}.get(src) for pid, src in pres.items()}
    return kw, {"lists_ok": as_mode == "ok" and ro_mode == "ok" and sv_mode == "ok", "bad": sl, "dead": dead, "pres": pres, "rows": rows_src}


def fz_complete(info, last_doc):
    """The oracle's complete run for one patient: the lists whole, and no damaged doc among the ones the patient needs
    (the adult docs, the doc of the patient's last row, the Pediatrics Handoff when that is not known)."""
    need = {"floors", "icu", "cardio", "neuro"} | ({last_doc} if last_doc else {"peds"})
    return info["lists_ok"] and info["bad"] != "all" and info["bad"] not in need and info["dead"] not in need


for seed in ([int(x) for x in os.environ["ABS_FUZZ_SEEDS"].split(",")] if os.environ.get("ABS_FUZZ_SEEDS") else (2, 4, 5, 6, 7, 11, 12, 13)):
    rnd = random.Random(seed)
    st = {"version": 2, "date": iso(-1), "next_pid": 40, "observations": [], "roster_last": None, "run_stats": {"ward_rows": 105},
          "patients": dict(sorted(dict(P0(), P0003=rec("Hotel Rest", "900003", "703"), P0006=rec("Papa Small", "900006", "312")).items()))}
    established = rnd.random() < 0.6
    # the roster and service list baselines as a run before would leave them (2 roster lines, 3 service list patients)
    st["absent_slots"] = dict(HIST if established else {}, _lists={"roster": 2, "svc": 3})
    seen, alive, problems, last_doc = {pid: 0 for pid in CANDS}, set(CANDS), [], {}
    dead = rnd.choice(["cardio", "neuro"]) if rnd.random() < 0.25 else None   # a doc missing on every run
    dead_runs = 0
    for day in range(9):
        kw, info = fz_gen(rnd, day, dead)
        tag = "fz%d_d%d" % (seed, day)
        o = run_match(tag, st, day, **kw)
        if rnd.random() < 0.35 and not same_result(o, rerun(tag, day)):
            problems.append("day %d: a same-input re-run differs" % day)
        if rnd.random() < 0.35:
            kw2, info2 = fz_gen(rnd, day, dead)
            o2 = run_match(tag + "_new", tag, day, **kw2)
            f2 = run_match(tag + "_fresh", st, day, **kw2)
            if (o2["census"], o2["archived_today"], o2["q"], o2["state"].get("absent_runs")) != \
                    (f2["census"], f2["archived_today"], f2["q"], f2["state"].get("absent_runs")):
                problems.append("day %d: a re-run with other inputs differs from a fresh run: %s vs %s"
                                % (day, o2["state"].get("absent_runs"), f2["state"].get("absent_runs")))
            o, info, tag = o2, info2, tag + "_new"
        gone_now = set()
        for pid in sorted(alive):
            gone = bool(dropped(o, pid))
            if gone:
                gone_now.add(pid)
            complete = fz_complete(info, last_doc.get(pid))
            if info["rows"][pid]:
                last_doc[pid] = info["rows"][pid]
            if info["pres"][pid] is not None:
                seen[pid] = 0
                if gone:
                    problems.append("day %d: %s dropped while present" % (day, pid))
                continue
            seen[pid] += 1 if complete else 0
            if gone:
                if not complete or seen[pid] < 2:
                    problems.append("day %d: %s dropped after %d complete absent run(s), today complete=%s" % (day, pid, seen[pid], complete))
                alive.discard(pid)
            elif seen[pid] >= 4 and established:
                problems.append("day %d: %s still on after %d complete absent runs" % (day, pid, seen[pid]))
        dead_runs += 1 if dead and info["bad"] != "all" else 0
        if dead and dead_runs >= 5 and info["bad"] != "all" and any(info["pres"][p] is None for p in alive | gone_now) and not any(q.get("kind") == "note" and q["text"].startswith(
                "Absence count paused: the %s doc missing" % dead) for q in o["q"]):
            problems.append("day %d: no daily note for the %s doc missing on every run" % (day, dead))
        st = carry(tag, day)
        if st.get("absent_runs") != o["state"].get("absent_runs") or st.get("absent_slots") != o["state"].get("absent_slots"):
            problems.append("day %d: the state parts changed the absence keys" % day)
    ok("fuzz_seed_%d" % seed, not problems, problems)

sys.path.insert(0, os.path.join(_REPO, "tests"))
import pinned_tree  # noqa: E402
# pinned_tree.without_absence_keys (every differential, through without_listed_since): the two keys out of the state files
# and of the packed state parts (their sha256 values masked), the manifest's sizes and sha out; every other file as it is
pk = os.path.join(W, "five_day2", "parts")
pt = open(os.path.join(pk, "part1.txt"), "rb").read()
man = open(os.path.join(pk, "manifest.json"), "rb").read()
sm = json.dumps(dict(res[2]["state"]), sort_keys=True).encode()
x = pinned_tree.without_absence_keys({"out/state_matched.json": sm, "out/state_parts/part1.txt": pt, "out/state_parts/manifest.json": man,
                                      "out/flags.txt": b"a\n"})
plain = json.loads(json.dumps(res[2]["state"])); plain.pop("absent_runs", None); plain.pop("absent_slots", None)
for _r in (plain.get("patients") or {}).values():   # and the membership rule fields of 16.12.2026 (without_membership_rules)
    for _f in pinned_tree.MEMBERSHIP_RULE_KEYS:
        _r.pop(_f, None)
    for _f in pinned_tree.MEMBERSHIP_RULE_KEYS:
        (_r.get("run_prev") or {}).pop(_f, None)
pinned_tree._strip_state(plain)   # and the IDP Feed schema 8 state keys (synth _wa, off_list; 17.12.2026, without_feed_tabs)
ok("without_absence_keys_state", json.loads(x["out/state_matched.json"]) == plain and b'"absent_' not in x["out/state_matched.json"])
ok("without_absence_keys_parts", b'"absent_' in pt and b'"absent_' not in x["out/state_parts/part1.txt"] and b"sha256=-" in x["out/state_parts/part1.txt"]
   and "sha256" not in x["out/state_parts/manifest.json"].decode() and x["out/flags.txt"] == b"a\n")
ok("without_listed_since_takes_absence_keys", b'"absent_' not in pinned_tree.without_listed_since({"o/state_new.json": sm})["o/state_new.json"])
# the differential filter takes the two state keys out (membership itself stays byte-identical)
nk = pinned_tree.without_app_removal_keys({"o/state_matched.json": json.dumps(res[2]["state"]).encode(), "o/flags.txt": b"x"})
ok("differential_filter_drops_keys", not {"absent_runs", "absent_slots"} & set(json.loads(nk["o/state_matched.json"]))
   and nk["o/flags.txt"] == b"x")

if FAILED:
    print("ABSENCE TESTS FAILED: %d check(s): %s" % (len(FAILED), ", ".join(FAILED)))
    sys.exit(1)
print("ABSENCE TESTS OK")
