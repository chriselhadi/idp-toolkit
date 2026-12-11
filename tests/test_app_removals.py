#!/usr/bin/env python3
"""App removals stick (Chris 10.12.2026), fictional data only.

Usage: test_app_removals.py <toolkit idp/idp dir> <workdir>
Prints "CHECK <name> OK" per check; exit 1 on the first failure (APP_ALL=1 lists every failure); "APP REMOVAL TESTS OK".

  1. matching: a service list removal names one record by pid, else MRN, else every name word in order; an entry that
     fits more than one record removes nobody; the window (from the start of the last run's day); undated entries;
     the app final note
  2. removals from every service list file since the last run, a re-add in a later file, the final note
  3. a removed patient stays off: a handoff Cs ID row, a new AS order, an update email or the roster line is ONE
     [membership] question per record per run (the strongest evidence not asked yet for this removal); the re-add in
     the app is the only way back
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


def memo_inv(o, day):
    """A memo is set on a day exactly when a question of its kind for that removal is in that day's list."""
    want = {(q["pid"], "asked_" + q["evidence"], q["removed_on"]) for q in o["q"] if q.get("kind") == "readd"}
    got = {(pid, k[:-3], r.get(k[:-3])) for pid, r in o["state"]["patients"].items() for k in r
           if k.startswith("asked_") and k.endswith("_on") and r[k] == iso(day)}
    return want == got


# ======================================================================= 1. matching (in process)
R = {"P0004": rec("Mike Member", "800004"), "P0005": rec("Nora Kettle", "800005"), "P0006": rec("Nora Kettle", ""),
     "P0007": rec("Oscar Lantern", "")}
for name, q, want in [
        ("pid", {"pid": "P0004"}, ("one", "P0004")), ("pid_loose", {"pid": "p4"}, ("one", "P0004")),
        ("pid_int", {"pid": 4}, ("one", "P0004")),
        ("pid_mrn_confirms", {"pid": "P0004", "mrn": "0800004"}, ("one", "P0004")),
        ("pid_other_mrn_asks", {"pid": "P0004", "mrn": "800005"}, ("amb", ["P0004", "P0005"])),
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
    "handoff": {"wards": FILL + [ward("Mike Member", "712", "Cs ID / (%s) febrile" % dm(0))]},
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
for k in EV:
    o = run_match("ev_" + k, RM(), 0, **inputs([k]))
    qs = [q for q in o["q"] if q.get("pid") == "P0004"]
    ok("ev_%s_one_question_kept_off" % k, "P0004" not in o["census"] and [q["evidence"] for q in qs] == [k]
       and not any(f.startswith("re-entered: P0004") for f in o["flags"]) and memo_inv(o, 0)
       and o["state"]["patients"]["P0004"].get("asked_" + k) == iso(-3), (o["census"], o["q"], o["flags"]))
ok("ev_question_wording", runmod.membership_item([q for q in out("ev_handoff")["q"] if q.get("pid") == "P0004"][0]).startswith(
    "[membership] 712 Mike Member (MRN 800004): removed in the app %s; floors handoff Cs ID row (%s): kept off the list; re-add?" % (dm(-3), dm(0))),
   out("ev_handoff")["q"])
o = run_match("ev_none", RM(), 0)
ok("ev_none_no_question", "P0004" not in o["census"] and not o["q"], o["q"])
o = run_match("ev_all", RM(), 0, **inputs(list(EV)))
q0 = [q for q in o["q"] if q.get("pid") == "P0004"]
ok("ev_all_strongest_one_question", [q["evidence"] for q in q0] == ["handoff"] and len(q0[0]["also"]) == 3, q0)
# order independence: every subset of 2 to 4 kinds of evidence, every order of the sources' lists
n, bad = 0, []
for size in (2, 3, 4):
    for kinds in itertools.combinations(sorted(EV), size):
        keys = set()
        for perm in range(6):
            n += 1
            o = run_match("perm_%d" % n, RM(), 0, **inputs(kinds, perm))
            keys.add(key(o))
            want = min(kinds, key=match.EVIDENCE_ORDER.index)
            if [q["evidence"] for q in o["q"] if q.get("pid") == "P0004"] != [want] or "P0004" in o["census"] or not memo_inv(o, 0):
                bad.append((kinds, perm, o["q"]))
        if len(keys) != 1:
            bad.append((kinds, "order-dependent"))
ok("perm_order_independent_one_question", not bad and n == 66, (n, bad[:4]))
print("app removal permutations run: %d" % n)

# ======================================================================= 4. same-day re-run, 3 days, the way back
for tag in ("rm_today", "rm_older_file", "ev_roster", "ev_all", "ev_none"):
    a0 = out(tag)
    ok("rerun_same_day_%s" % tag, key(rerun(tag, 0)) == key(a0), (key(a0), key(out(tag + "_rerun"))))
# day 0 removed in the app; day 1 on the roster and new on the AS list: one question (AS); day 2 the same: one question
# (roster, not asked yet); day 3 the same: none (both asked for this removal); day 4 re-added in the app: back
d0 = run_match("days_0", P0(), 0, today_svc=svc(0, removed=[{"pid": "P0004", "removed_at": at(0, 7)}]))
kw = inputs(["roster", "as"])
d1 = run_match("days_1", "days_0", 1, roster=kw["roster"], asl=kw["asl"])
d2 = run_match("days_2", "days_1", 2, roster=kw["roster"], asl=kw["asl"])
d3 = run_match("days_3", "days_2", 3, roster=kw["roster"], asl=kw["asl"])
qk = lambda o: [q["evidence"] for q in o["q"] if q.get("pid") == "P0004"]
ok("days_questions_once_per_kind", qk(d1) == ["as"] and qk(d2) == ["roster"] and qk(d3) == [] and all("P0004" not in o["census"] for o in (d0, d1, d2, d3))
   and all(memo_inv(o, n) for n, o in enumerate((d0, d1, d2, d3))), [qk(o) for o in (d1, d2, d3)])
ok("days_rerun_day2_same", key(rerun("days_2", 2)) == key(d2), (key(d2), key(out("days_2_rerun"))))
d4 = run_match("days_4", "days_3", 4, roster=kw["roster"], asl=kw["asl"],
               svcs=[svc(4, patients=[{"pid": "P0004", "name": "Mike Member", "updated_at": at(4, 6)}])])
ok("days_readded_in_the_app_back", "P0004" in d4["census"] and any(f.startswith("re-entered: P0004 re-added in the app (service list %s)" % iso(4)) for f in d4["flags"])
   and not qk(d4), (d4["census"], d4["flags"]))
ok("days_rerun_readd_same", key(rerun("days_4", 4)) == key(d4), (key(d4), key(out("days_4_rerun"))))

if FAILED:
    print("%d check(s) failed: %s" % (len(FAILED), ", ".join(FAILED)))
    sys.exit(1)
print("APP REMOVAL TESTS OK")
