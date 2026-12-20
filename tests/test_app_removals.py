#!/usr/bin/env python3
"""App removals stick (Chris 10.12.2026), fictional data only.

Usage: test_app_removals.py <toolkit idp/idp dir> <workdir>
Prints "CHECK <name> OK" per check; exit 1 on the first failure (APP_ALL=1 lists every failure); "APP REMOVAL TESTS OK".

  1. matching: a service list removal names one record by pid, else MRN, else every name word in order; an entry that
     fits more than one record removes nobody; the window (from the start of the last run's day); undated entries;
     the app final note
  2. removals from every service list file since the last run, a re-add in a later file, the final note
  3. a removed patient stays off: a handoff Cs ID row, an update email or the roster line is ONE [membership]
     question per record per run (the strongest evidence not asked yet for this removal); the ways back are the re-add
     in the app and, since Chris 20.12.2026, new on the AS list by repeated orders (a new admission, no question:
     tests/test_removed_as_readd.py)
  4. order independence (every order of the evidence), same-day re-run identity, memos over 3 days
"""
import datetime as dt, itertools, json, os, shutil, subprocess, sys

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
import run as runmod  # noqa: E402

FAILED = []


def ok(name, cond, detail=""):
    if not cond:
        print("CHECK %s FAILED%s" % (name, (": " + str(detail)[-2000:]) if detail else ""))
        if not os.environ.get("APP_ALL"):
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


def ward(name, room, text, doc="floors", consult=True, mrn=None):
    return {"doc": doc, "section": "", "room": room, "name": name, "doa": None, "cells": {"SYNTHESIS": text},
            "text": "SYNTHESIS: " + text, "dated_lines": [], "id_consult": consult, "uc_id": False, "consults": [], "active": [], "mrn": mrn}


def svc(day, removed=(), patients=()):
    return {"last_edit_at": at(day, 16), "patients": list(patients), "removed": list(removed)}


AK = as_pt("Alpha Keeper", "900001", "701", ["Mero"], -5)
P0 = lambda: {"P0001": rec("Alpha Keeper", "900001", "701"), "P0004": rec("Mike Member", "800004"),
              "P0005": rec("Nora Kettle", "800005", "705")}
RO = "701 Alpha Keeper CH\n705 Nora Kettle CH\n"
RO_M = RO + "704 Mike Member CH\n"
FILL = [ward("Alpha Keeper", "701", "(%s) ok" % dm(0), consult=False), ward("Nora Kettle", "705", "(%s) ok" % dm(0), consult=False)]


def run_match(tag, state, day, roster=RO, wards=None, asl=None, yday=None, today_svc=None, svcs=(), edits=None, email=""):
    """match.py on one day: `state` is a dict or the tag of an earlier run (its state_matched.json)."""
    d = os.path.join(W, tag)
    os.makedirs(d)
    st = J(os.path.join(W, state, "o", "state_matched.json")) if isinstance(state, str) else \
        {"version": 2, "date": iso(day - 1), "next_pid": 40, "observations": [], "roster_last": None, "patients": state}
    J(os.path.join(d, "state.json"), st)
    J(os.path.join(d, "as.json"), {"list_date": iso(day), "patients": asl if asl is not None else [AK]})
    J(os.path.join(d, "as_yday.json"), yday or {"list_date": iso(day - 1), "patients": [AK]})
    J(os.path.join(d, "wards.json"), wards if wards is not None else [dict(w, text=w["text"].replace(dm(0), dm(day)),
                                                                            cells={"SYNTHESIS": w["cells"]["SYNTHESIS"].replace(dm(0), dm(day))}) for w in FILL])
    J(os.path.join(d, "ams.json"), [])
    open(os.path.join(d, "roster.txt"), "w").write(roster)
    open(os.path.join(d, "email.txt"), "w").write(email)
    J(os.path.join(d, "svc.json"), today_svc or svc(day - 1))
    ex = []
    if svcs:
        for i, o in enumerate(svcs):
            J(os.path.join(d, "sl%d.json" % i), o)
        ex += ["--service-lists"] + [os.path.join(d, "sl%d.json" % i) for i in range(len(svcs))]
    if edits is not None:
        J(os.path.join(d, "edits.json"), edits)
        ex += ["--edits", os.path.join(d, "edits.json")]
    r = subprocess.run([PY, os.path.join(I, "match.py"), os.path.join(d, "state.json"), os.path.join(d, "as.json"),
                        os.path.join(d, "wards.json"), os.path.join(d, "ams.json"), os.path.join(d, "o"), "--date", arg(day),
                        "--roster", os.path.join(d, "roster.txt"), "--as-yday", os.path.join(d, "as_yday.json"), "--allow-orphans",
                        "--update-text", os.path.join(d, "email.txt"), os.path.join(d, "svc.json"), *ex], capture_output=True, text=True)
    ok("runs_" + tag, r.returncode == 0, r.stdout + r.stderr)
    return out(tag)


def out(tag):
    o = os.path.join(W, tag, "o")
    qp = os.path.join(o, "membership_q.json")
    return {"census": sorted(p["pid"] for p in J(os.path.join(o, "census.json"))["patients"]),
            "q": J(qp) if os.path.exists(qp) else [],
            "flags": open(os.path.join(o, "flags.txt")).read().splitlines(),
            "state": J(os.path.join(o, "state_matched.json"))}


def rerun(tag, day):
    """A same-day re-run: the inputs of run `tag`, from its own state_matched.json."""
    d, d2 = os.path.join(W, tag), os.path.join(W, tag + "_rerun")
    shutil.copytree(d, d2)
    shutil.rmtree(os.path.join(d2, "o"))
    J(os.path.join(d2, "state.json"), J(os.path.join(d, "o", "state_matched.json")))
    ex = []
    sl = sorted(f for f in os.listdir(d2) if f.startswith("sl"))
    if sl:
        ex += ["--service-lists"] + [os.path.join(d2, f) for f in sl]
    if os.path.exists(os.path.join(d2, "edits.json")):
        ex += ["--edits", os.path.join(d2, "edits.json")]
    r = subprocess.run([PY, os.path.join(I, "match.py"), *(os.path.join(d2, f) for f in ("state.json", "as.json", "wards.json", "ams.json")),
                        os.path.join(d2, "o"), "--date", arg(day), "--roster", os.path.join(d2, "roster.txt"), "--as-yday",
                        os.path.join(d2, "as_yday.json"), "--allow-orphans", "--update-text", os.path.join(d2, "email.txt"),
                        os.path.join(d2, "svc.json"), *ex], capture_output=True, text=True)
    ok("runs_" + tag + "_rerun", r.returncode == 0, r.stdout + r.stderr)
    return out(tag + "_rerun")


MEMO_KEYS = lambda r: {k: v for k, v in r.items() if k.startswith("asked_")}


def key(o, pid="P0004"):
    """What must not change: the census, the record's questions, its flags and its membership fields and memos."""
    r = o["state"]["patients"].get(pid) or {}
    return json.dumps([o["census"], [q for q in o["q"] if q.get("pid") == pid],
                       sorted(f for f in o["flags"] if pid in f),
                       {k: r.get(k) for k in ("active", "archived", "archived_reason", "removed_at")}, MEMO_KEYS(r)], sort_keys=True)


def live_pid(o, pid="P0004"):
    """The record that stands for the patient now: a stay closed by a readmission after sign-off names its successor."""
    ps, seen = o["state"]["patients"], set()
    while (ps.get(pid) or {}).get("superseded_by") and pid not in seen:
        seen.add(pid); pid = ps[pid]["superseded_by"]
    return pid


def memo_inv(o, day):
    """A memo is set on a day exactly when a question of its kind for that removal is in that day's list."""
    want = {(q["pid"], "asked_" + q["evidence"], q["removed_on"]) for q in o["q"] if q.get("kind") == "readd"}
    got = {(pid, k[:-3], r.get(k[:-3])) for pid, r in o["state"]["patients"].items() for k in r
           if k.startswith("asked_") and k.endswith("_on") and r[k] == iso(day)}
    return want == got


# ======================================================================= 1. matching (in process)
R = {"P0004": dict(rec("Mike Member", "800004"), aliases=["\u0645\u0627\u064a\u0643 \u0645\u0645\u0628\u0631"]),
     "P0005": rec("Nora Kettle", "800005"), "P0006": rec("Nora Kettle", ""), "P0007": rec("Oscar Lantern", ""),
     "P0008": rec("\u0627\u0645\u064a\u0646 \u0643\u062a\u0644", "")}
for name, q, want in [
        ("pid", {"pid": "P0004"}, ("one", "P0004")), ("pid_loose", {"pid": "p4"}, ("one", "P0004")),
        ("pid_int", {"pid": 4}, ("one", "P0004")),
        ("pid_mrn_confirms", {"pid": "P0004", "mrn": "0800004"}, ("one", "P0004")),
        ("pid_other_mrn_alone_decides", {"pid": "P0004", "mrn": "800005"}, ("one", "P0004")),
        ("pid_spelling_decides", {"pid": "P0004", "name": "Mike Membr"}, ("one", "P0004")),
        ("pid_name_and_mrn_contradict_asks", {"pid": "P0004", "mrn": "800005", "name": "Nora Kettle"}, ("amb", ["P0004", "P0005", "P0006"])),
        ("mrn_no_record_falls_to_name_without_mrn", {"mrn": "800077", "name": "Oscar Lantern"}, ("one", "P0007")),
        ("mrn_no_record_never_a_record_with_another_mrn", {"mrn": "800077", "name": "Mike Member"}, ("none", "MRN 800077 is no record")),
        ("name_surname_only", {"name": "Lantern"}, ("none", "name 'Lantern' is no record")),
        ("name_first_only", {"name": "Oscar"}, ("none", "name 'Oscar' is no record")),
        ("name_baby", {"name": "Baby Oscar Lantern"}, ("none", "name 'Baby Oscar Lantern' is no record")),
        ("arabic_alef_and_harakat", {"name": "\u0623\u064e\u0645\u064a\u0646  \u0643\u062a\u0644"}, ("one", "P0008")),
        ("arabic_entry_against_alias", {"name": "\u0645\u0627\u064a\u0643 \u0645\u0645\u0628\u0631"}, ("one", "P0004")),
        ("arabic_vs_latin_none", {"name": "\u0646\u0648\u0631\u0627 \u0644\u0627\u0646\u062a\u0631\u0646"}, ("none", "name '\u0646\u0648\u0631\u0627 \u0644\u0627\u0646\u062a\u0631\u0646' is no record")),
        ("mrn", {"mrn": "800004", "name": "Someone Else"}, ("one", "P0004")),
        ("mrn_never_by_name", {"mrn": "800099", "name": "Mike Member"}, ("none", "MRN 800099 is no record")),
        ("name_exact", {"name": "Oscar Lantern"}, ("one", "P0007")),
        ("name_title_and_tag", {"name": "Mr Oscar Lantern (UC)"}, ("one", "P0007")),
        ("name_word_order", {"name": "Lantern Oscar"}, ("none", "name 'Lantern Oscar' is no record")),
        ("name_near", {"name": "Oscar Lanterns"}, ("none", "name 'Oscar Lanterns' is no record")),
        ("name_two_records", {"name": "Nora Kettle"}, ("amb", ["P0005", "P0006"]))]:
    got = match.svc_resolve(q, R)
    ok("m_" + name, (got[0], sorted(got[1]) if isinstance(got[1], list) else got[1]) == want, got)
lr = match.load_removals([], None, iso(-1), iso(0), svc(0, removed=[
    {"pid": "P0004", "removed_at": at(-1, 6)}, {"pid": "P0005", "removed_at": at(-3)}, {"pid": "P0007"},
    {"pid": "P0006", "removed_at": at(5)}]))
ok("m_window", [q["pid"] for q in lr["removed"]] == ["P0004"] and [q["pid"] for q in lr["undated_q"]] == ["P0007"]
   and any("future" in b for b in lr["bad"]), lr)
ed = os.path.join(W, "edits_unit.json")
J(ed, {"edits": [{"pid": "P0005", "kind": "plan", "at": at(0, 7), "fields": {"Plan": "Final note on leaving the ID list: done."}},
                 {"pid": "P0004", "kind": "plan", "at": at(0, 7), "fields": {"Plan": "Continue Mero."}}]})
lr = match.load_removals([], ed, iso(-1), iso(0), None)
ok("m_final_note", lr["notes"] == [{"pid": "P0005", "at": at(0, 7)}], lr)
# every shape of the app's final note (a plan edit; case, dash, colon, 'on'/'the' vary); 'finalise' marks an AMS block
# ready, never a departure; a plan saying discharged without the start is a question (plan_dc), never a removal
FN = [("plan", "Final note on leaving the ID list 10/09/26: cured", True), ("plan", "FINAL NOTE ON LEAVING THE ID LIST", True),
      ("plan", "final note - leaving ID list 10/09", True), ("plan", "Final note: leaving the ID list", True),
      ("finalise", "Final note on leaving the ID list", False), ("plan", "Continue Mero, final note pending", False),
      ("plan", "Discharged home today", "dc"), ("plan", "ID signed off", "so"), ("plan", "Not signed off yet", "dc")]
J(ed, {"edits": [{"pid": "P%04d" % (20 + i), "kind": k, "at": at(0, 7), "fields": {"Plan": t}} for i, (k, t, _) in enumerate(FN)]})
lr = match.load_removals([], ed, iso(-1), iso(0), None)
ok("m_final_note_shapes", sorted(n["pid"] for n in lr["notes"]) == ["P%04d" % (20 + i) for i, x in enumerate(FN) if x[2] is True]
   and sorted(n["pid"] for n in lr["plan_dc"]) == ["P%04d" % (20 + i) for i, x in enumerate(FN) if x[2] == "dc"]
   # Chris 16.12.2026: "signed off" in the plan is a sign-off, on the next run (a note of today waits)
   and sorted(n["pid"] for n in lr["signoff_wait"]) == ["P%04d" % (20 + i) for i, x in enumerate(FN) if x[2] == "so"] and not lr["signoff"], lr)

# ======================================================================= 2. removal sources
o = run_match("rm_today", P0(), 0, today_svc=svc(0, removed=[{"pid": "P0004", "name": "Mike Member", "mrn": "800004", "removed_at": at(0, 7)}]))
ok("rm_today_svc", "P0004" not in o["census"] and "removed: Mike Member (P0004): removed by a fellow in the service list (%s)" % iso(0) in o["flags"]
   and o["state"]["patients"]["P0004"]["removed_at"] == at(0, 7) and not o["q"], o["flags"])
o = run_match("rm_older_file", P0(), 0, svcs=[svc(-1, removed=[{"pid": "P0004", "removed_at": at(-1, 18)}])])
ok("rm_from_another_file_since_last_run", "P0004" not in o["census"] and any(f.startswith("removed: Mike Member (P0004)") for f in o["flags"]), o["flags"])
o = run_match("rm_then_readded", P0(), 0, svcs=[svc(-1, removed=[{"pid": "P0004", "removed_at": at(-1, 18)}]),
                                                svc(0, patients=[{"pid": "P0004", "name": "Mike Member", "updated_at": at(0, 6)}])])
ok("rm_readded_in_a_later_file_kept", "P0004" in o["census"] and not any("removed:" in f for f in o["flags"]), o["flags"])
o = run_match("rm_before_last_run", P0(), 0, svcs=[svc(-3, removed=[{"pid": "P0004", "removed_at": at(-3)}])])
ok("rm_read_by_an_earlier_run_not_again", "P0004" in o["census"], o["flags"])
o = run_match("rm_final_note", P0(), 0, edits={"edits": [{"pid": "P0004", "kind": "plan", "at": at(0, 7),
                                                         "fields": {"Plan": "Final note on leaving the ID list: cured."}}]})
ok("rm_app_final_note", "P0004" not in o["census"] and any("removed by a fellow in the app (final note %s)" % iso(0) in f for f in o["flags"]), o["flags"])
# the latest removal wins over a re-add in between (on the roster or not)
RM1 = lambda: dict(P0(), P0004=dict(rec("Mike Member", "800004", active=False), archived=iso(-1),
                                    archived_reason="removed by a fellow in the service list (%s)" % iso(-1), removed_at=at(-1, 5)))
for tag, ro in (("rm_readd_then_removed_off_roster", RO), ("rm_readd_then_removed_on_roster", RO_M)):
    o = run_match(tag, RM1(), 0, roster=ro, svcs=[svc(-1, removed=[{"pid": "P0004", "removed_at": at(-1, 5)}]),
                                                  svc(-1, patients=[{"pid": "P0004", "name": "Mike Member", "updated_at": at(-1, 10)}]),
                                                  svc(-1, removed=[{"pid": "P0004", "removed_at": at(-1, 15)}])])
    ok(tag, "P0004" not in o["census"] and not any(f.startswith("re-entered: P0004") for f in o["flags"]), o["flags"])
o = run_match("rm_removed_then_readded_later", RM1(), 0, svcs=[svc(-1, removed=[{"pid": "P0004", "removed_at": at(-1, 15)}]),
                                                              svc(0, patients=[{"pid": "P0004", "name": "Mike Member", "updated_at": at(0, 6)}])])
# Chris 16.12.2026: back after a sign-off is a new admission (a new record; the earlier stay closed)
ok("rm_readd_after_the_latest_removal_back", any(p != "P0004" and o["state"]["patients"][p].get("readmitted_from") == "P0004" for p in o["census"])
   and o["state"]["patients"]["P0004"].get("superseded_by") in o["census"], o["flags"])
# an entry that fits two records does not veto another entry that names a record by pid; an MRN entry falls back to
# the name for a record with no MRN
o = run_match("rm_amb_no_veto", dict(P0(), P0009=rec("Mike Member", "", "709")), 0, roster=RO_M + "709 Mike Member CH\n",
              today_svc=svc(0, removed=[{"pid": "P0004", "removed_at": at(0, 7)}, {"name": "Mike Member", "removed_at": at(0, 8)}]))
ok("rm_ambiguous_entry_no_veto_of_a_pid_entry", "P0004" not in o["census"] and "P0009" in o["census"] and [q["kind"] for q in o["q"]] == ["note"], (o["census"], o["q"]))
o = run_match("rm_mrn_falls_to_name", dict(P0(), P0004=rec("Mike Member", "")), 0, roster=RO_M,
              today_svc=svc(0, removed=[{"name": "Mike Member", "mrn": "800004", "removed_at": at(0, 7)}]))
ok("rm_mrn_entry_record_without_mrn", "P0004" not in o["census"], o["flags"])
# a plan note saying discharged without the final-note start: one question, the patient stays on; asked once per note
o = run_match("plan_dc", P0(), 0, edits={"edits": [{"pid": "P0004", "kind": "plan", "at": at(0, 7), "fields": {"Plan": "Discharged home today."}}]})
ok("plan_dc_one_question_stays_on", "P0004" in o["census"] and [q["kind"] for q in o["q"]] == ["plan_note"]
   and runmod.membership_item(o["q"][0]).endswith("discharged or signed off? remove from the list?"), o["q"])
ok("plan_dc_rerun_same", key(rerun("plan_dc", 0)) == key(o), key(o))
o2 = run_match("plan_dc_next", "plan_dc", 1, edits={"edits": [{"pid": "P0004", "kind": "plan", "at": at(0, 7), "fields": {"Plan": "Discharged home today."}}]})
ok("plan_dc_asked_once_per_note", not o2["q"] and "P0004" in o2["census"], o2["q"])
P2 = dict(P0(), P0006=rec("Nora Kettle", "", "706"))
o = run_match("rm_ambiguous", P2, 0, roster=RO + "706 Nora Kettle CH\n", today_svc=svc(0, removed=[{"name": "Nora Kettle", "removed_at": at(0, 7)}]))
ok("rm_ambiguous_entry_removes_nobody", {"P0005", "P0006"} <= set(o["census"]) and [q["kind"] for q in o["q"]] == ["note"]
   and "more than one record" in runmod.membership_item(o["q"][0]), (o["census"], o["q"]))
o = run_match("rm_by_name", P0(), 0, today_svc=svc(0, removed=[{"name": "Mike Member", "removed_at": at(0, 7)}]))
ok("rm_by_exact_name", "P0004" not in o["census"], o["flags"])
o = run_match("rm_by_swapped_name", P0(), 0, today_svc=svc(0, removed=[{"name": "Member Mike", "removed_at": at(0, 7)}]))
ok("rm_swapped_words_no_match", "P0004" in o["census"] and [q["kind"] for q in o["q"]] == ["note"], (o["census"], o["q"]))

# ======================================================================= 3. a removed patient stays off; one question
RM = lambda: dict(P0(), P0004=dict(rec("Mike Member", "800004", active=False), archived=iso(-2),
                                   archived_reason="removed by a fellow in the service list (%s)" % iso(-3), removed_at=at(-3, 18)))
EV = {   # evidence -> the inputs that carry it (each on day 0)
    "roster": {"roster": RO_M},
    "as": {"asl": [AK, as_pt("Mike Member", "800004", "712", ["Vanco"], -1)]},
    "email": {"email": "=== %sT07:00:00Z\nMike Member back with fever, ID consulted again\n" % iso(0)},
    # its own DOA (with its year) after the removal (a new admission): a same-stay Cs ID tag alone is settled, no question (Chris
    # 19.12.2026, tests/test_removed_csid.py)
    "handoff": {"wards": FILL + [dict(ward("Mike Member", "712", "Cs ID / (%s) febrile" % dm(0)), doa="%s/%d" % (dm(0), T0.year))]},
}
def inputs(kinds, perm=0):
    """The day-0 inputs carrying these kinds of evidence; `perm` reorders every list (roster lines, AS rows, rows)."""
    kw = {"roster": RO, "asl": [AK], "wards": list(FILL), "email": ""}
    for k in kinds:
        for f, v in EV[k].items():
            kw[f] = v
    rl = kw["roster"].splitlines(True)
    kw["roster"] = "".join(list(itertools.permutations(rl))[perm % len(list(itertools.permutations(rl)))])
    kw["asl"] = list(itertools.permutations(kw["asl"]))[perm % len(list(itertools.permutations(kw["asl"])))]
    kw["wards"] = list(itertools.permutations(kw["wards"]))[perm % len(list(itertools.permutations(kw["wards"])))]
    return kw
AS_BACK = lambda o: [p for p in o["census"] if o["state"]["patients"][p].get("readmitted_from") == "P0004"]   # Chris 20.12.2026
for k in EV:
    o = run_match("ev_" + k, RM(), 0, **inputs([k]))
    if k == "as":   # Chris 20.12.2026: new on the AS list by repeated orders: back as a new admission, no question
        ok("ev_as_back_new_admission", "P0004" not in o["census"] and len(AS_BACK(o)) == 1 and not o["q"] and memo_inv(o, 0)
           and o["state"]["patients"]["P0004"].get("superseded_by") == AS_BACK(o)[0], (o["census"], o["q"], o["flags"]))
        continue
    qs = [q for q in o["q"] if q.get("pid") == "P0004"]
    ok("ev_%s_one_question_kept_off" % k, "P0004" not in o["census"] and [q["evidence"] for q in qs] == [k]
       and not any(f.startswith("re-entered: P0004") for f in o["flags"]) and memo_inv(o, 0)
       and o["state"]["patients"]["P0004"].get("asked_" + k) == iso(-3), (o["census"], o["q"], o["flags"]))
ok("ev_question_wording", runmod.membership_item([q for q in out("ev_handoff")["q"] if q.get("pid") == "P0004"][0]).startswith(
    "[membership] 712 Mike Member (MRN 800004): removed in the app %s; floors handoff Cs ID row of %s: kept off the list; re-add?" % (dm(-3), match._dmon(iso(0)))),
   out("ev_handoff")["q"])
o = run_match("ev_none", RM(), 0)
ok("ev_none_no_question", "P0004" not in o["census"] and not o["q"], o["q"])
o = run_match("ev_all", RM(), 0, **inputs([k for k in EV if k != "as"]))
q0 = [q for q in o["q"] if q.get("pid") == "P0004"]
ok("ev_all_strongest_one_question", [q["evidence"] for q in q0] == ["handoff"] and len(q0[0]["also"]) == 2, q0)
o = run_match("ev_all_as", RM(), 0, **inputs(list(EV)))   # with the AS newcomer: back, no question (Chris 20.12.2026)
ok("ev_all_with_as_back_no_question", not o["q"] and len(AS_BACK(o)) == 1 and "P0004" not in o["census"]
   and not any("P0004) on today's roster" in f for f in o["flags"]), (o["q"], o["census"], o["flags"]))
# order independence: every subset of 2 to 4 kinds of evidence, every order of the sources' lists
n, bad = 0, []
for size in (2, 3, 4):
    for kinds in itertools.combinations(sorted(EV), size):
        keys = set()
        for perm in range(6):
            n += 1
            o = run_match("perm_%d" % n, RM(), 0, **inputs(kinds, perm))
            keys.add(key(o))
            want = [] if "as" in kinds else [min(kinds, key=match.EVIDENCE_ORDER.index)]   # AS newcomer: back (Chris 20.12.2026)
            if [q["evidence"] for q in o["q"] if q.get("pid") == "P0004"] != want or "P0004" in o["census"] or not memo_inv(o, 0) \
                    or len(AS_BACK(o)) != ("as" in kinds):
                bad.append((kinds, perm, o["q"]))
        if len(keys) != 1:
            bad.append((kinds, "order-dependent"))
ok("perm_order_independent_one_question", not bad and n == 66, (n, bad[:4]))
print("app removal permutations run: %d" % n)

# ======================================================================= 4. same-day re-run, 3 days, the way back
for tag in ("rm_today", "rm_older_file", "ev_roster", "ev_all", "ev_all_as", "ev_none"):
    a0 = out(tag)
    ok("rerun_same_day_%s" % tag, key(rerun(tag, 0)) == key(a0), (key(a0), key(out(tag + "_rerun"))))
# day 0 removed in the app; day 1 on the roster and in an update email: one question (email); day 2 the same:
# one question (roster, not asked yet); day 3 the same: none (both asked for this removal); day 4 re-added in the app:
# back (an AS newcomer is back without a question since Chris 20.12.2026: tests/test_removed_as_readd.py)
d0 = run_match("days_0", P0(), 0, today_svc=svc(0, removed=[{"pid": "P0004", "removed_at": at(0, 7)}]))
kw = inputs(["roster"])
EMD = lambda n: "=== %sT07:00:00Z\nMike Member back with fever, ID consulted again\n" % iso(n)   # the same line every day
d1 = run_match("days_1", "days_0", 1, roster=kw["roster"], asl=kw["asl"], email=EMD(1))
d2 = run_match("days_2", "days_1", 2, roster=kw["roster"], asl=kw["asl"], email=EMD(2))
d3 = run_match("days_3", "days_2", 3, roster=kw["roster"], asl=kw["asl"], email=EMD(3))
qk = lambda o: [q["evidence"] for q in o["q"] if q.get("pid") == "P0004"]
ok("days_questions_once_per_kind", qk(d1) == ["email"] and qk(d2) == ["roster"] and qk(d3) == [] and all("P0004" not in o["census"] for o in (d0, d1, d2, d3))
   and all(memo_inv(o, n) for n, o in enumerate((d0, d1, d2, d3))), [qk(o) for o in (d1, d2, d3)])
ok("days_rerun_day2_same", key(rerun("days_2", 2)) == key(d2), (key(d2), key(out("days_2_rerun"))))
d4 = run_match("days_4", "days_3", 4, roster=kw["roster"], asl=kw["asl"],
               svcs=[svc(4, patients=[{"pid": "P0004", "name": "Mike Member", "updated_at": at(4, 6)}])])
N4 = d4["state"]["patients"]["P0004"].get("superseded_by") or "?"   # Chris 16.12.2026: a new admission after sign-off
ok("days_readded_in_the_app_back", N4 in d4["census"] and "P0004" not in d4["census"]
   and any(f.startswith("re-entered: %s re-added in the app (service list %s): a new admission after sign-off (earlier stay P0004" % (N4, iso(4))) for f in d4["flags"])
   and not qk(d4), (d4["census"], d4["flags"]))
ok("days_rerun_readd_same", key(rerun("days_4", 4)) == key(d4), (key(d4), key(out("days_4_rerun"))))
# antimicrobials under 24 hours (10.12.2026): a re-added record was inactive, so its listing starts the day it comes back
c4 = {p["pid"]: p for p in J(os.path.join(W, "days_4", "o", "census.json"))["patients"]}
ok("days_readded_listing_starts_today", c4[N4].get("listed_since") == iso(4) and d4["state"]["patients"][N4]["first_seen"] == iso(4)
   and d4["state"]["patients"]["P0004"]["first_seen"] == iso(-30) and all(c4[p].get("listed_since") == iso(-30) for p in c4 if p != N4),
   {p: c4[p].get("listed_since") for p in c4})

# a new date asks again: the same tag every day is asked once; a readmission (the row's own DOA after the removal),
# a later AS order start or a later email is a new question; the reconciliation key changes with the date
RM2 = lambda: dict(P0(), P0004=dict(rec("Mike Member", "800004", active=False), archived=iso(-2),
                                    archived_reason="removed by a fellow in the service list (%s)" % iso(-3), removed_at=at(-3, 18)))
HW = lambda day, doa=None: [dict(w, text=w["text"].replace(dm(0), dm(day)), cells={"SYNTHESIS": w["cells"]["SYNTHESIS"].replace(dm(0), dm(day))}) for w in FILL] + \
    [dict(ward("Mike Member", "712", "Cs ID / (%s) febrile" % dm(day)), doa=doa and "%s/%d" % (doa, T0.year))]   # a DOA with its year
e0 = run_match("ev_date_0", RM2(), 0, wards=HW(0, doa=dm(0)))   # a same-stay tag (no DOA after the removal) asks nothing (19.12.2026)
e1 = run_match("ev_date_1", "ev_date_0", 1, wards=HW(1, doa=dm(0)))
e2 = run_match("ev_date_2", "ev_date_1", 2, wards=HW(2, doa=dm(2)))
e3 = run_match("ev_date_3", "ev_date_2", 3, wards=HW(3, doa=dm(2)))
ok("ev_new_date_asks_again", [len(o["q"]) for o in (e0, e1, e2, e3)] == [1, 0, 1, 0] and all(memo_inv(o, n) for n, o in enumerate((e0, e1, e2, e3))),
   [o["q"] for o in (e0, e1, e2, e3)])
import recon  # noqa: E402
k0, k2 = (recon.item_key("membership", "need", runmod.membership_item(o["q"][0])) for o in (e0, e2))
ok("ev_recon_key_changes_with_the_date", k0 != k2, (runmod.membership_item(e0["q"][0]), runmod.membership_item(e2["q"][0])))
# Chris 20.12.2026: new on the AS list by repeated orders is back as a new admission (no question), and stays on
MM = as_pt("Mike Member", "800004", "712", ["Vanco"], -1)
a0 = run_match("ev_as_0", RM2(), 0, asl=[AK, MM])
a1 = run_match("ev_as_1", "ev_as_0", 1, asl=[AK, MM], yday={"list_date": iso(0), "patients": [AK, MM]})
ok("ev_as_back_then_stays", [len(o["q"]) for o in (a0, a1)] == [0, 0] and AS_BACK(a0) and AS_BACK(a0) == AS_BACK(a1)
   and not any(f.startswith("re-entered:") for f in a1["flags"]), [(o["q"], o["census"]) for o in (a0, a1)])
# a record removed by a fellow before this version (no removed_at): it sticks too, a question instead of the old re-entry
OLD = lambda: dict(P0(), P0004=dict(rec("Mike Member", "800004", active=False), archived=iso(-20),
                                    archived_reason="removed by a fellow in the service list (%s)" % iso(-21)))
o = run_match("ev_main_era_record", OLD(), 0, wards=HW(0, doa=dm(0)))
ok("ev_main_era_removal_sticks_asks", "P0004" not in o["census"] and [q["evidence"] for q in o["q"]] == ["handoff"], (o["census"], o["q"]))

# fuzz: removals, re-adds (by pid or a misspelt name with the pid) and later removals across 4 days, with evidence;
# the record is on the census exactly when its latest app event is a re-add; one question at most; re-runs and other
# orders give the same result; the memo invariant holds
import random  # noqa: E402
rng, bad, nseq = random.Random(7), [], 10
for sq in range(nseq):
    prev, events, back = P0(), [], None   # events: (time, 'rm' | 'add'); back: the removal an AS newcomer came back after
    for day in range(4):
        kinds = sorted(rng.sample(list(EV), rng.randint(0, 4)), key=match.EVIDENCE_ORDER.index)
        kw = inputs(kinds, rng.randint(0, 5))
        if "wards" in kw:
            kw["wards"] = [dict(w, text=w["text"].replace(dm(0), dm(day)), cells={"SYNTHESIS": w["cells"]["SYNTHESIS"].replace(dm(0), dm(day))}) for w in kw["wards"]]
        if kw.get("email"):
            kw["email"] = kw["email"].replace(iso(0), iso(day))
        # the AS order starts today (after any earlier day's removal: Chris 20.12.2026, only orders after the removal count)
        kw["asl"] = [dict(q, orders=[dict(o, valid_from=iso(day)) for o in q["orders"]]) if q.get("mrn") == "800004" else q for q in kw["asl"]]
        rm, pts = [], []
        for _ in range(rng.randint(0, 2)):
            t = at(day, rng.choice([5, 8, 11, 14]))
            if rng.random() < 0.55:
                rm.append({"pid": "P0004", "removed_at": t}); events.append((t, "rm"))
            else:
                pts.append({"pid": "P0004", "name": rng.choice(["Mike Member", "Mike Membr"]), "updated_at": t}); events.append((t, "add"))
        rng.shuffle(rm)
        tag = "fz%d_%d" % (sq, day)
        o = run_match(tag, prev, day, today_svc=svc(day, removed=rm), svcs=[svc(day, patients=pts)] if pts else (), **kw)
        o2 = run_match(tag + "_o", prev, day, today_svc=svc(day, removed=list(reversed(rm))), svcs=[svc(day, patients=pts)] if pts else (),
                       **dict(kw, wards=list(reversed(kw["wards"])), asl=list(reversed(kw["asl"]))))
        rr = rerun(tag, day)
        last = max(events)[1] if events else "add"
        # Chris 20.12.2026: new on the AS list after a removal on an earlier day (none newer today): back, a new admission
        if "as" in kinds and events and last == "rm" and max(events)[0][:10] < iso(day):
            back = max(events)
        cur = live_pid(o)   # Chris 16.12.2026: a re-add after a sign-off opens a new record; the patient is the newest one
        qs = [q for q in o["q"] if q.get("pid") == cur]
        if (cur in o["census"]) != (last == "add" or back == max(events or [None])):
            bad.append((tag, "census", events[-3:], o["flags"][-4:]))
        if len(qs) > 1 or live_pid(o2) != cur or live_pid(rr) != cur or key(o, cur) != key(o2, cur) or key(o, cur) != key(rr, cur) \
                or not memo_inv(o, day):
            bad.append((tag, "one question / order / re-run / memo", qs))
        prev = tag
ok("fuzz_removals_readds_evidence", not bad, bad[:4])

def dz(fmt, *nums):
    """A dose string built at run time from its parts (no dose is written in the repository)."""
    return fmt % nums


# ---- follow-up: an MRN entry whose name is another record's; undated emails; undated removals; a roster with no line
R2 = {"P0004": rec("Mike Member", "800004"), "P0005": rec("Nora Kettle", "800005")}
ok("f_mrn_typo_name_of_another_record", match.svc_resolve({"mrn": "800005", "name": "Mike Member"}, R2)[0] == "amb"
   and match.svc_resolve({"mrn": "800005", "name": "Someone Else"}, R2) == ("one", "P0005"), match.svc_resolve({"mrn": "800005", "name": "Mike Member"}, R2))
o = run_match("f_mrn_typo_removal", P0(), 0, today_svc=svc(0, removed=[{"mrn": "800005", "name": "Mike Member", "removed_at": at(0, 7)}]))
ok("f_mrn_typo_removes_nobody", {"P0004", "P0005"} <= set(o["census"]) and [q["kind"] for q in o["q"]] == ["note"], (o["census"], o["q"]))
o = run_match("f_mrn_typo_readd", RM2(), 0, svcs=[svc(0, patients=[{"mrn": "800005", "name": "Mike Member", "updated_at": at(0, 6)}])])
ok("f_mrn_typo_readds_nobody", "P0004" not in o["census"] and [q["kind"] for q in o["q"]] == ["note"] and "nobody re-added" in o["q"][0]["text"], (o["census"], o["q"]))
# an update email with no time line: the same text read every day asks once; a new text asks again; a departure line
# ('removed from the ID list', 'discharged home') is no evidence for a re-add
UE = "Mike Member back with fever, ID consulted again\n"
u0 = run_match("f_undated_0", RM2(), 0, email=UE)
u1 = run_match("f_undated_1", "f_undated_0", 1, email=UE)
u2 = run_match("f_undated_2", "f_undated_1", 2, email=UE)
u3 = run_match("f_undated_3", "f_undated_2", 3, email="Mike Member readmitted, please see\n")
ok("f_undated_email_once_per_text", [len(o["q"]) for o in (u0, u1, u2, u3)] == [1, 0, 0, 1] and all(memo_inv(o, n) for n, o in enumerate((u0, u1, u2, u3))),
   [o["q"] for o in (u0, u1, u2, u3)])
ok("f_undated_email_rerun_same", key(rerun("f_undated_1", 1)) == key(u1), key(u1))
# every line naming them asks (a departure word may sit next to a readmission), each text once
LINES = ["Mike Member discharged home yesterday, readmitted today, ID reconsulted",
         "Alpha Keeper discharged home; Mike Member readmitted with febrile neutropenia",
         "Mike Member dc home -> readmitted", "MRN 800004 discharged home 2 days ago, readmitted, reconsult",
         "Mike Member: discharge postponed, new fever", "Mike Member blood culture expired? redraw",
         "Mike Member was removed from the ID list by mistake, please add back", "Mike Member removed from ID list"]
for n, line in enumerate(LINES):
    o = run_match("f_line_%d" % n, RM2(), 0, email="=== %sT07:00:00Z\n%s\n" % (iso(0), line))
    ok("f_line_asks_%d" % n, [q["evidence"] for q in o["q"]] == ["email"] and "P0004" not in o["census"], (line, o["q"]))
def email_days(tag, texts):
    prev, got = RM2(), []
    for n, t in enumerate(texts):
        o = run_match("%s_%d" % (tag, n), prev, n, email=t)
        got.append(len(o["q"])); prev = "%s_%d" % (tag, n)
        if not memo_inv(o, n):
            got.append("memo")
    return got
TA, TB = "Mike Member back with fever, ID consulted again\n", "Mike Member readmitted to the ER\n"
SW1 = "Mike Member back with fever\nMike Member ID consulted again\n"
SW2 = "Mike Member ID consulted again\nMike Member back with fever\n"
ok("f_swapped_lines_once", email_days("f_sw", [SW1, SW2, SW1, SW2]) == [1, 0, 0, 0], email_days("f_sw2", [SW1, SW2, SW1, SW2]))
ok("f_alternating_texts_once_each", email_days("f_alt", [TA, TB, TA, TB]) == [1, 1, 0, 0], email_days("f_alt2", [TA, TB, TA, TB]))
ok("f_dated_then_undated_same_text_once", email_days("f_du", ["=== %sT07:00:00Z\n%s" % (iso(0), TA), TA, TA]) == [1, 0, 0],
   email_days("f_du2", ["=== %sT07:00:00Z\n%s" % (iso(0), TA), TA, TA]))
# an undated removed[] entry: one note, the first day it is read (again on a same-day re-run), not every day
UD = svc(0, removed=[{"pid": "P0004"}])
n0 = run_match("f_undated_rm_0", P0(), 0, today_svc=UD)
n1 = run_match("f_undated_rm_1", "f_undated_rm_0", 1, today_svc=UD)
ok("f_undated_removal_note_once", [q["kind"] for q in n0["q"]] == ["note"] and not n1["q"] and "P0004" in n1["census"]
   and key(rerun("f_undated_rm_0", 0)) == key(n0) and [q["kind"] for q in out("f_undated_rm_0_rerun")["q"]] == ["note"], (n0["q"], n1["q"]))
# the question quotes every new line (up to a length); only the lines quoted are remembered, the rest are asked next run
two = "Mike Member blood culture expired? redraw\nMike Member readmitted, please add back\n"
ok("f_two_new_lines_both_quoted", email_days("f_two", [two, "Mike Member readmitted, please add back\n"]) == [1, 0]
   and "please add back" in out("f_two_0")["q"][0]["detail"] and "redraw" in out("f_two_0")["q"][0]["detail"], out("f_two_0")["q"])
# numbers are kept in the key (only real dates are dropped); a date-only change is the same text
ok("f_numbers_change_asks", email_days("f_num", ["Mike Member temp 38.5 in ER\n", "Mike Member temp 39.2 in ER\n"]) == [1, 1])
ok("f_date_change_asks_again", email_days("f_dt", ["Mike Member readmitted %s\n" % dm(0), "Mike Member readmitted %s\n" % dm(1)]) == [1, 1])
# the line key folds case, spacing and punctuation only: any other change (a date, a score, a count) is a new text
DIFF = [("1/2 BCx grew GPC", "2/2 BCx grew GPC"), ("2/12 old infant back in ER", "3/12 old infant back in ER"),
        ("power 4/5 readmitted", "power 2/5 readmitted"), ("pip-tazo day 2/7, readmitted", "pip-tazo day 7/7, readmitted"),
        ("pain 3/10", "pain 8/10"), ("GCS 9/12", "GCS 8/12"), ("3/4 doses", "4/4 doses"), ("BP 12/8", "BP 11/7"),
        ("CRP dec 3 days", "CRP dec 4 days"), ("febrile 38", "febrile 40"), ("Mike Member febrile 39 overnight", "Mike Member septic 39 overnight"),
        ("augmentin 7 days", "augmentin 14 days"), ("2 may be readmitted", "3 may be readmitted"), ("temp 38.5", "temp 39.2"),
        ("readmitted 12/9", "readmitted 14/9"), ("seen 9 dec", "seen 10 dec")]
DIFF += [("CRP \u2191 readmitted", "CRP \u2193 readmitted"), ("BE \u22125", "BE 5"), ("MIC \u22640.5", "MIC \u22650.5"),
         ("BE \u00b15", "BE 5"), ("~5 days", "5 days"), ("BCx \u2713", "BCx \u2717"), ("> 10 WBC", "10 WBC")]
DIFF += [("BC +ve", "BC -ve"), ("CRP <5", "CRP >5"), ("MRSA +", "MRSA -"), ("covid +", "covid"), ("38.5", "385"),
         ("2/12", "212"), ("no fever", "fever")]
DIFF += [("no, fever", "no fever"), ("readmitted (not)", "readmitted not"), ("*not* readmitted", "not readmitted"),
         ("Mike Member: back in ER", "Mike Member (back in ER)")]
SAME = [("Mike Member readmitted, please add back", "mike member  READMITTED, please add back."),
        ("  Mike Member back  ", "Mike Member back..."), ('Mike Member "back"', "Mike Member back"),
        ("> Mike Member back in ER", "Mike Member back in ER"), (">> Mike Member back in ER", "Mike Member back in ER"),
        ("> > Mike Member back in ER", "Mike Member back in ER"), ("* Mike Member back", "\u2022 Mike Member back"),
        ("- Mike Member back", "Mike Member back")]
ok("f_line_key_case_space_punct_only", all(match.line_hash(a) != match.line_hash(b) for a, b in DIFF) and all(match.line_hash(a) == match.line_hash(b) for a, b in SAME),
   ([p for p in DIFF if match.line_hash(p[0]) == match.line_hash(p[1])], [p for p in SAME if match.line_hash(p[0]) != match.line_hash(p[1])]))
mid = "Mike Member " + "word " * 25 + "readmitted, please add back\n"
ok("f_line_past_100_chars_quoted_whole", email_days("f_mid", [mid, mid]) == [1, 0] and "please add back" in out("f_mid_0")["q"][0]["detail"], out("f_mid_0")["q"])
# every new line is quoted in full (cut only past 2000 characters, marked [cut]); every quoted line is remembered
huge = "Mike Member " + "word " * 140 + "readmitted, please add back\n"
ok("f_long_line_quoted_whole_once", email_days("f_huge", [huge, huge]) == [1, 0] and "please add back" in out("f_huge_0")["q"][0]["detail"], out("f_huge_0")["q"])
three = "Mike Member aaa %s\nMike Member bbb %s\nMike Member zz readmitted\n" % ("x " * 350, "y " * 350)
t3 = run_match("f_three_lines", RM2(), 0, email=three)
ok("f_three_lines_all_quoted", len(t3["q"]) == 1 and all(w in t3["q"][0]["detail"] for w in ("aaa", "bbb", "zz readmitted")), t3["q"])
giant = "Mike Member " + "word " * 600 + "end\n"
g0 = run_match("f_giant", RM2(), 0, email=giant)
ok("f_line_cut_past_2000_marked", "[cut]" in g0["q"][0]["detail"] and len(g0["q"][0]["detail"]) < 2100, len(g0["q"][0]["detail"]))
# a state from the version with saved places (asked_email_part) loads; the field is dropped and never used
OLDP = lambda: dict(RM2(), P0004=dict(RM2()["P0004"], asked_email=iso(-3), asked_email_on=iso(0), asked_email_ev=iso(0),
                                      asked_email_seen={match.line_hash(huge): iso(-1)}, asked_email_part={"abc": [300, "sig", iso(0)]}))
op = run_match("f_old_part_state", OLDP(), 1, email=huge)
ok("f_old_asked_email_part_ignored", not op["q"] and "asked_email_part" not in op["state"]["patients"]["P0004"], (op["q"], op["state"]["patients"]["P0004"]))
# the 30-day window is applied when read: the same text asks again after 30 days, not before
w0 = run_match("f_win_0", RM2(), 0, email="Mike Member readmitted\n")
w20 = run_match("f_win_20", "f_win_0", 20, email="Mike Member readmitted\n")
w40 = run_match("f_win_40", "f_win_0", 40, email="Mike Member readmitted\n")
ok("f_window_30_days_on_read", [len(o["q"]) for o in (w0, w20, w40)] == [1, 0, 1], [o["q"] for o in (w0, w20, w40)])
# static evidence over 40 days: asked once per 30-day window (day 0 and day 30)
st40, prev = [], RM2()
for n in range(41):
    o = run_match("f_static_%d" % n, prev, n, email="Mike Member back in the ER, please add back\n")
    st40.append(len(o["q"])); prev = "f_static_%d" % n
ok("f_static_40_days_once_per_window", [n for n, c in enumerate(st40) if c] == [0, 30], st40)
# at most 4000 characters of lines in one question (the first line always); the rest are asked on the next runs
many = "".join("Mike Member note %d\n" % i for i in range(5 * 100))
m0 = run_match("f_many_0", RM2(), 0, email=many)
ok("f_many_lines_capped", len(m0["q"]) == 1 and len(m0["q"][0]["detail"]) < 4200 and "more line(s) not shown, asked next run" in m0["q"][0]["detail"], len(m0["q"][0]["detail"]))
prev, n_runs = "f_many_0", 1
while n_runs < 60:
    o = run_match("f_many_%d" % n_runs, prev, n_runs, email=many)
    prev = "f_many_%d" % n_runs; n_runs += 1
    if not o["q"]:
        break
seen500 = len(J(os.path.join(W, prev, "o", "state_matched.json"))["patients"]["P0004"].get("asked_email_seen") or {})
ok("f_many_lines_all_asked_then_quiet", n_runs < 60 and seen500 == 500, (n_runs, seen500))
# no dose and no long dash reaches recon.txt: a question quoting every dose form and a note naming a dose pass recon.py
# and checks_R text, the post stage's own check
DOSES = dz("Mike Member %s readmitted, vanco %d q12h started\nMike Member then %d daily \u2014 pen %d MU q4h (%d given), loading dose of %d\n",
           "word " * 25, 1000, 500, 2, 1000, 25).replace("%s", "")
dq = run_match("f_doses", RM2(), 0, email=DOSES, today_svc=svc(0, removed=[{"name": dz("Vanco %d q12h Mike", 1000)}]))
items = os.path.join(W, "f_doses_items.txt")
open(items, "w").write("\n".join(runmod.membership_item(q) for q in dq["q"]) + "\n")
rr_ = subprocess.run([PY, os.path.join(I, "recon.py"), "--date", iso(0), "--out", os.path.join(W, "f_doses_recon.txt"), "--items", items], capture_output=True, text=True)
cr_ = subprocess.run([PY, os.path.join(I, "checks_R.py"), "text", os.path.join(W, "f_doses_recon.txt")], capture_output=True, text=True)
rt_ = open(os.path.join(W, "f_doses_recon.txt")).read() if os.path.exists(os.path.join(W, "f_doses_recon.txt")) else ""
ok("f_doses_masked_recon_and_checks_R_pass", rr_.returncode == 0 and cr_.returncode == 0 and "CHECKS R OK" in cr_.stdout
   and "[dose removed]" in rt_ and "readmitted" in rt_ and [q["kind"] for q in dq["q"]] == ["readd", "note"], (rr_.stdout[-300:], cr_.stdout[-600:], dq["q"]))

# one dose pattern for checks_R and the masking (doses.CHECKS_DOSE); a corpus of dose forms leaves nothing to find
import common  # noqa: E402
import doses  # noqa: E402
CORPUS = [dz(f, *n) for f, n in [
    ("vanco %d q12h", [1000]), ("then %d daily", [500]), ("pen %d MU q4h", [2]), ("(%d given", [1000]), ("loading dose of %d", [25]),
    ("loading dose of %d q12h", [1000]), ("of %d then", [1000]), ("loading dose of%d q8h", [1000]), ("loading dose of %d mg/kg", [25]),
    ("then %d then %d", [1000, 500]), ("%d g", [1]), ("%dg", [2]), ("%d mg", [500]), ("%d.%d g", [1, 5]), ("%d,%d g", [2, 5]),
    ("%d mg/kg", [15]), ("%d.%d g q6h", [4, 5]), ("%d mcg", [750]), ("%d IU", [40]), ("%d units", [10]), ("%d BID", [1000]),
    ("%d TID", [500]), ("%d OD", [1200]), ("%d once", [800]), ("%d x1", [250]), ("%d proph", [1000]), ("%d from", [1000]),
    ("%d load", [500]), ("%d daily", [2000]), ("then %d", [250]), ("then %d", [75]), ("(%d", [500]), ("( %d mg", [750]),
    ("cefepime %d g q8h", [2]), ("mero %d g q8h, then %d g", [1, 2]), ("dapto %d mg/kg", [8]), ("genta %d mg/kg OD", [5]),
    ("colistin %d MU load", [9]), ("pip tazo %d.%d g", [4, 5]), ("%d.%d g", [0, 5]), ("%d,%03d mg", [1, 0]), ("%d mL/kg", [12]),
    ("%d \u00b5g", [2]), ("%d ug", [100]), ("%d MU then %d daily", [3, 1000]),
    ("CRP high, plan: continue loading dose of %d.%d g", [2, 5]), ("CRP high, plan: continue loading dose of %d,%d g", [1, 5])]]
CR_SRC = open(os.path.join(I, "checks_R.py"), encoding="utf-8").read()
CR_LINE = [l for l in CR_SRC.splitlines() if l.startswith("DOSE = re.compile(")]
DS_LINE = [l for l in open(os.path.join(I, "doses.py"), encoding="utf-8").read().splitlines() if l.startswith("CHECKS_DOSE = re.compile(")]
ok("f_dose_pattern_verbatim_copy_of_checks_R", len(CR_LINE) == 1 and len(DS_LINE) == 1 and CR_LINE[0][len("DOSE = "):] == DS_LINE[0][len("CHECKS_DOSE = "):]
   and "from doses" not in CR_SRC and "import doses" not in CR_SRC, (CR_LINE, DS_LINE))
REPRO = [dz("CRP high, plan: continue loading dose of %d.%d g", 2, 5), dz("CRP high, plan: continue loading dose of %d,%d g", 1, 5)]
for n, t in enumerate(REPRO):
    rf = os.path.join(W, "f_repro_%d.txt" % n)
    open(rf, "w").write(t + "\n"); raw_ = subprocess.run([PY, os.path.join(I, "checks_R.py"), "text", rf], capture_output=True, text=True)
    open(rf, "w").write(match.mask_doses(t) + "\n"); msk_ = subprocess.run([PY, os.path.join(I, "checks_R.py"), "text", rf], capture_output=True, text=True)
    ok("f_loading_dose_repro_%d" % n, raw_.returncode == 1 and msk_.returncode == 0, (raw_.stdout[-200:], msk_.stdout[-200:], match.mask_doses(t)))
res = [(c, match.mask_doses("Mike Member %s readmitted" % c)) for c in CORPUS]
ok("f_mask_corpus_no_residue", len(CORPUS) >= 40 and all(not doses.CHECKS_DOSE.search(m) and not common.DOSE_RE.search(m) for c, m in res)
   and all(match.mask_doses(m) == m for c, m in res), [r for r in res if doses.CHECKS_DOSE.search(r[1]) or common.DOSE_RE.search(r[1])])
cf = os.path.join(W, "f_corpus.txt")
open(cf, "w").write("\n".join(m for c, m in res) + "\n")
r1 = subprocess.run([PY, os.path.join(I, "checks_R.py"), "text", cf], capture_output=True, text=True)
open(cf + ".raw", "w").write("\n".join(CORPUS) + "\n")
r2 = subprocess.run([PY, os.path.join(I, "checks_R.py"), "text", cf + ".raw"], capture_output=True, text=True)
ok("f_checks_R_cli_on_masked_and_raw", r1.returncode == 0 and r2.returncode == 1, (r1.stdout[-400:], r2.stdout[-200:]))
# no dose in flags, questions, notes or run items of a run with doses in an email, a handoff row and the AS list
DW = FILL + [ward("Mike Member", "712", dz("Cs ID / (%s) febrile, vanco %d q12h, then %d daily", dm(0), 1000, 500))]
dr = run_match("f_dose_everywhere", RM2(), 0, wards=DW, email=dz("Mike Member back, then %d then %d, loading dose of %d q12h\n", 1000, 500, 1000),
               asl=[AK, as_pt("Mike Member", "800004", "712", ["Vanco"], -1)], today_svc=svc(0, removed=[{"name": dz("Vanco %d q12h", 1000)}]))
blob = "\n".join([f for f in dr["flags"] if f.startswith(("asked:", "not re-entered:"))] + [runmod.membership_item(q) for q in dr["q"]]
                 + [str(q.get(f) or "") for q in dr["q"] for f in ("detail", "text")] + [x for q in dr["q"] for x in q.get("also") or []])
ok("f_no_dose_in_flags_questions_items", not doses.CHECKS_DOSE.search(blob) and dr["q"], [m.group(0) for m in doses.CHECKS_DOSE.finditer(blob)][:5])
# a backlog of 40 long lines ends within 12 runs (never-asked lines first, in email order; 4 lines per question)
L40 = "".join("Mike Member line %02d %s\n" % (i, "word " * 400) for i in range(40))
prev, runs40 = RM2(), 0
for n in range(15):
    o = run_match("f_l40_%d" % n, prev, n, email=L40)
    prev = "f_l40_%d" % n
    if not o["q"]:
        break
    runs40 += 1
s40 = J(os.path.join(W, prev, "o", "state_matched.json"))["patients"]["P0004"].get("asked_email_seen") or {}
ok("f_backlog_40_long_lines_within_12_runs", runs40 <= 12 and len(s40) == 40, (runs40, len(s40)))
# the email lines that only go into 'also' (a handoff question took the run) stay unseen and are asked the next run
E5 = "".join("Mike Member email line %d\n" % i for i in range(5))
a0 = run_match("f_also_0", RM2(), 0, email=E5, wards=HW(0, doa=dm(0)))   # a new admission row (a same-stay tag: settled)
a1 = run_match("f_also_1", "f_also_0", 1, email=E5, wards=HW(1, doa=dm(0)))
ok("f_also_lines_stay_unseen", [q["evidence"] for q in a0["q"]] == ["handoff"] and [q["evidence"] for q in a1["q"]] == ["email"]
   and all("email line %d" % i in a1["q"][0]["detail"] for i in range(5)), (a0["q"], a1["q"]))

# a removal entry whose name carries a dose: the notes are shown masked, the state keeps only hashes (no text), the note
# comes once per entry across days and again on a same-day re-run; checks_R text passes on state_matched and state_new
DN = svc(0, removed=[{"name": dz("Vanco %d q12h Mike", 1000)}])
dn0 = run_match("f_dose_note_0", P0(), 0, today_svc=DN)
dn1 = run_match("f_dose_note_1", "f_dose_note_0", 1, today_svc=DN)
dnr = rerun("f_dose_note_0", 0)
ok("f_dose_note_once_masked", [q["kind"] for q in dn0["q"]] == ["note"] and "[dose removed]" in dn0["q"][0]["text"] and not dn1["q"]
   and [q["kind"] for q in dnr["q"]] == ["note"] and all(len(k) == 16 for k in dn0["state"].get("app_notes", {})), (dn0["q"], dn1["q"], dn0["state"].get("app_notes")))
import state_io  # noqa: E402
fin = os.path.join(W, "f_dose_note_synth.py")
open(fin, "w").write("E = {'pendings': [], 'issues': [], 'abx_other': []}\nSYNTH = {p: dict(E) for p in ('P0001', 'P0004', 'P0005')}\nSIGNED_OFF = {}\n")
state_io.finalize(os.path.join(W, "f_dose_note_0", "o", "state_matched.json"), fin, os.path.join(W, "f_dose_note_0", "o", "census.json"),
                  "MISSING", iso(0), os.path.join(W, "f_dose_note_state_new.json"))
crs = [subprocess.run([PY, os.path.join(I, "checks_R.py"), "text", f], capture_output=True, text=True)
       for f in (os.path.join(W, "f_dose_note_0", "o", "state_matched.json"), os.path.join(W, "f_dose_note_state_new.json"))]
ok("f_dose_note_state_passes_checks_R", all(r.returncode == 0 for r in crs), [r.stdout[-300:] for r in crs])
# two entries whose masked notes would read the same are still two notes (the key hashes the raw text)
DN2 = svc(0, removed=[{"name": dz("Vanco %d q12h Mike", 1000)}, {"name": dz("Vanco %d q12h Mike", 2000)}])
dn2 = run_match("f_dose_note_two", P0(), 0, today_svc=DN2)
ok("f_dose_note_two_entries_two_keys", len(dn2["state"].get("app_notes", {})) == 4, dn2["state"].get("app_notes"))

# after 60 days the pruned line memo stays in the new format: an email dated before the old evidence date with a new line
# still asks (the old-format reading applies only to a memo that never had line keys)
g0 = run_match("f_prune_0", P0(), 0, today_svc=svc(0, removed=[{"pid": "P0004", "removed_at": at(0, 7)}]))
EM1 = "=== %sT07:00:00Z\nMike Member back with fever\n" % iso(1)
g1 = run_match("f_prune_1", "f_prune_0", 1, email=EM1)
g62 = run_match("f_prune_62", "f_prune_1", 62)
g65 = run_match("f_prune_65", "f_prune_62", 65, email=EM1 + "Mike Member new MRSA in blood culture\n")
ok("f_pruned_memo_not_old_format", len(g1["q"]) == 1 and g62["state"]["patients"]["P0004"].get("asked_email_seen") == {}
   and len(g65["q"]) == 1 and "new MRSA" in g65["q"][0]["detail"], (g1["q"], g62["state"]["patients"]["P0004"], g65["q"]))
# entry text in a note: on one line, no route tag, at most 400 characters with [cut]
NL = svc(0, removed=[{"name": "Zed\nZork"}, {"name": "[gemini] Odd Entry"}, {"name": "Long " + "x" * 3000}])
nl = run_match("f_note_one_line", P0(), 0, today_svc=NL)
nt = [q["text"] for q in nl["q"] if q["kind"] == "note"]
items_nl = [runmod.membership_item(q) for q in nl["q"]]
ok("f_note_one_line_no_tag_bounded", nt and "\n" not in nt[0] and "Zed Zork" in nt[0] and "[gemini]" not in nt[0] and "[cut]" in nt[0]
   and all("\n" not in i for i in items_nl) and max(len(x) for x in nt[0].split("; ")) <= 450, nt[0][:300] if nt else nl["q"])
# an old or corrupt app_notes (a list) loads without a crash
cs = dict(J(os.path.join(W, "f_note_one_line", "o", "state_matched.json")), app_notes=["junk"])
os.makedirs(os.path.join(W, "f_corrupt_src", "o"))
J(os.path.join(W, "f_corrupt_src", "o", "state_matched.json"), cs)
cr = run_match("f_corrupt_app_notes", "f_corrupt_src", 1, today_svc=NL)
ok("f_corrupt_app_notes_loads", isinstance(cr["state"].get("app_notes"), dict), cr["state"].get("app_notes"))

# a memo from before the per-line keys: the lines of that date or earlier count as asked
LEG = lambda: dict(RM2(), P0004=dict(RM2()["P0004"], asked_email=iso(-3), asked_email_on=iso(0), asked_email_ev=iso(0)))
l1 = run_match("f_legacy_same", LEG(), 1, email="=== %sT07:00:00Z\nMike Member readmitted\n" % iso(0))
l2 = run_match("f_legacy_new", LEG(), 1, email="=== %sT07:00:00Z\nMike Member back in the ER\n" % iso(1))
ok("f_legacy_memo_no_reask", not l1["q"] and [q["evidence"] for q in l2["q"]] == ["email"], (l1["q"], l2["q"]))
# 12.12.2026 (PR 60 review): the first line memo after a memo from before the per-line keys marks every line of today's
# evidence dated on or before the old evidence date as asked, so a line asked under the old format is never asked again
LEG2 = "=== %sT07:00:00Z\nMike Member readmitted\n=== %sT07:00:00Z\nMike Member back in the ER\n" % (iso(0), iso(1))
lg1 = run_match("f_legacy_upgrade_1", LEG(), 1, email=LEG2)
lg2 = run_match("f_legacy_upgrade_2", "f_legacy_upgrade_1", 2, email=LEG2)
ok("f_legacy_upgrade_old_line_never_reasked", [q["evidence"] for q in lg1["q"]] == ["email"] and "back in the ER" in lg1["q"][0]["detail"]
   and "readmitted" not in lg1["q"][0]["detail"] and not lg2["q"]
   and match.line_hash("Mike Member readmitted") in lg1["state"]["patients"]["P0004"].get("asked_email_seen", {}),
   (lg1["q"], lg2["q"], lg1["state"]["patients"]["P0004"].get("asked_email_seen")))
# 12.12.2026 (PR 60 review): a line is masked before it is cut at EMAIL_LINE_MAX, so a dose the cut falls into leaves nothing
CUTD = dz("Zerbaxa %d q%dh", 1250, 12)
head = "Mike Member readmitted, "
# the cut falls inside the dose: the line's first EMAIL_LINE_MAX characters end with the number and 'q1'
cut_line = head + "w" * (match.EMAIL_LINE_MAX - len(dz("%d q%d", 1250, 1)) - len(" Zerbaxa ") - len(head)) + " " + CUTD + " given\n"
cd = run_match("f_cut_after_mask", RM2(), 0, email=cut_line)
ok("f_cut_after_mask_no_dose_fragment", len(cd["q"]) == 1 and "[cut]" in cd["q"][0]["detail"] and dz("%d", 1250) not in cd["q"][0]["detail"]
   and dz("%d", 125) not in cd["q"][0]["detail"], cd["q"][0]["detail"][-80:] if cd["q"] else cd["q"])

# notes keyed by every identifier: two undated MRN-only entries are two notes; a new one the next day is shown; every new
# note is shown (no cap)
NM = lambda mrns: svc(0, removed=[{"mrn": m} for m in mrns])
k0 = run_match("f_notes_0", P0(), 0, today_svc=NM(["800004"]))
k1 = run_match("f_notes_1", "f_notes_0", 1, today_svc=NM(["800004", "800005"]))
txt = lambda o: " ".join(q["text"] for q in o["q"] if q["kind"] == "note")
ok("f_notes_by_identifiers", "MRN 800004" in txt(k0) and "MRN 800005" in txt(k1) and "MRN 800004" not in txt(k1), (txt(k0), txt(k1)))
k2 = run_match("f_notes_many", P0(), 0, today_svc=NM([str(810000 + i) for i in range(9)]))
ok("f_notes_all_shown", all("MRN %d" % (810000 + i) in txt(k2) for i in range(9)) and "more" not in txt(k2), txt(k2))

# a roster file with no line that parses: a patient removed in the app and still on the AS list stays off
o = run_match("f_roster_unparsed", RM2(), 0, roster="Good morning,\nsee attached\n",
              asl=[AK, as_pt("Mike Member", "800004", "712", ["Vanco"], -20)], yday={"list_date": iso(-1), "patients": [AK, as_pt("Mike Member", "800004", "712", ["Vanco"], -20)]})
ok("f_unparsed_roster_removal_holds", "P0004" not in o["census"], o["flags"])
o = run_match("f_no_roster_file", RM2(), 0, roster="", asl=[AK, as_pt("Mike Member", "800004", "712", ["Vanco"], -20)],
              yday={"list_date": iso(-1), "patients": [AK, as_pt("Mike Member", "800004", "712", ["Vanco"], -20)]})
ok("f_empty_roster_removal_holds", "P0004" not in o["census"], o["flags"])

if FAILED:
    print("%d check(s) failed: %s" % (len(FAILED), ", ".join(FAILED)))
    sys.exit(1)
print("APP REMOVAL TESTS OK")
