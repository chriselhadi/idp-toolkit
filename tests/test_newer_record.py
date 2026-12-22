#!/usr/bin/env python3
"""A removed record is never reopened when the patient already has a newer live record (Chris 22.12.2026), fictional
data only. The newer record: another pid, active, opened on or after the day the old one left the list, with the same MRN
(or the same name when either has no MRN). An update email naming them writes one settled line, no question; a roster
line, an AS list row or a handoff Cs ID row goes to the newer record.

Usage: test_newer_record.py <toolkit idp/idp dir> <workdir> [<e2e day-1 dir> <e2e day-2 dir>]
Prints "CHECK <name> OK" per check; exit 1 on the first failure; "NEWER RECORD TESTS OK".

  C   the cases on this toolkit, and a same-day re-run
  M   mutants of match.py: each one fails its case
  D   against the code before this change (pinned_tree.BEFORE_NEWER_RECORD): byte-identical where no newer live record
      exists (cases, e2e day 2); two live records of one patient, or a question, where one does
"""
import datetime as dt, json, os, shutil, subprocess, sys

I, W = os.path.abspath(sys.argv[1]), sys.argv[2]
D1, D2 = (sys.argv[3:5] + [None, None])[:2]
_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if not os.path.isabs(W) or os.path.abspath(W).startswith(_REPO + os.sep) or os.path.abspath(W) in (_REPO, "/"):
    sys.exit("refusing workdir %r: give an absolute path outside the repository (it is deleted first)" % W)
shutil.rmtree(W, ignore_errors=True)
os.makedirs(W)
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


def rec(name, mrn, room, first=-30, **kw):
    return dict({"name": name, "aliases": [], "mrn": mrn, "first_seen": iso(first), "last_seen": iso(-1), "active": True,
                 "archived": None, "archived_reason": "", "abx_history": [], "pendings_state": [],
                 "synth": {"_room": room, "_group": "7th floor", "_fellow": "CH", "_tags": [], "one_liner": "60M"}}, **kw)


def gone(reason="signed off", **kw):   # P0004, off the list since day -9
    return rec("Mike Member", kw.pop("mrn", "800004"), "704", active=False, archived=iso(-9), archived_reason=reason, **kw)


def st(old, new=None):   # P0009 is the newer record, live since day -5 unless the case says otherwise
    p = {"P0001": rec("Alpha Keeper", "900001", "701"), "P0004": old}
    return dict(p, P0009=new) if new else p


def new(name="Mike Member", mrn="800004", first=-5, **kw):
    return rec(name, mrn, "709", first, **kw)


def as_pt(name, mrn, start, room):
    return {"mrn": mrn, "name": name, "room": room, "group": "7th floor", "age": "60", "flags": [], "once_only": False,
            "drugs": ["Vanco"], "standing_drugs": ["Vanco"], "admission_date": iso(-1),
            "orders": [{"drug": "Vanco", "freq": "q8h", "valid_from": iso(start), "once": False}]}


def ward(name, room, consult):
    t = "%s(%s) febrile" % ("Cs ID / " if consult else "", dm(0))
    return {"doc": "floors", "section": "", "room": room, "name": name, "doa": None, "cells": {"SYNTHESIS": t},
            "text": "SYNTHESIS: " + t, "dated_lines": [], "id_consult": consult, "uc_id": False, "consults": [], "active": [], "mrn": None}


APP = "removed by a fellow in the service list (%s)" % iso(-9)
SUP = dict(reason="readmitted as P0009: re-added in the app after sign-off", superseded_by="P0009", signed_off=iso(-9), so_gone=iso(-5))
AK = as_pt("Alpha Keeper", "900001", -5, "701")
RO = "701 Alpha Keeper CH\n"
EM = "=== %sT07:00:00Z\n%s\n"
FEVER = EM % (iso(0), "Mike Member back with fever, ID consulted again")
CASES = {   # name -> (records, inputs)
    # an update email names a patient whose newer record is live
    "email_superseded": (st(gone(**SUP), new(readmitted_from="P0004")), {"email": FEVER}),
    "email_same_mrn": (st(gone(), new()), {"email": FEVER}),
    "email_same_day": (st(gone(), new(first=-9)), {"email": FEVER}),
    "email_no_mrn": (st(gone(mrn=""), new()), {"email": FEVER}),
    "email_app_removed": (st(gone(APP), new()), {"email": FEVER}),
    "email_twice": (st(gone(), new()), {"email": FEVER + EM % (iso(0), "Mike Member still febrile")}),
    # the other sources go to the newer record
    "as_newcomer": (st(gone(), new()), {"asl": [AK, as_pt("Mike Member", "800004", -1, "712")]}),
    "as_app_removed": (st(gone(APP), new()), {"asl": [AK, as_pt("Mike Member", "800004", -1, "712")]}),
    "roster": (st(gone(), new()), {"roster": RO + "712 Mike Member CH\n"}),
    "handoff": (st(gone(), new(name="Zane Orchard")), {"wards": [ward("Mike Member", "712", True)]}),
    # a stay closed by a readmission never reopens, its successor off the list or not: only the successor comes back
    "email_successor_off": (st(gone(**SUP), new(readmitted_from="P0004", active=False, archived=iso(-3), archived_reason="signed off")),
                            {"email": FEVER}),
    # ---- unchanged (byte-identical to the code before)
    "keep_no_newer": (st(gone()), {"email": FEVER}),
    "keep_other_mrn": (st(gone(), new(mrn="800777")), {"email": FEVER}),
    "keep_older_live": (st(gone(), new(first=-20)), {"email": FEVER}),
    "keep_signoff_line": (st(gone(), new()), {"email": EM % (iso(0), "Mike Member signed off")}),
    "keep_old_email": (st(gone(), new()), {"email": EM % (iso(-9), "Mike Member back with fever")}),
    "keep_no_source": (st(gone(), new()), {}),
    "keep_app_removed": (st(gone(APP)), {"email": FEVER}),
}


def run_match(tree, tag, recs, roster=RO, wards=(), asl=None, email=""):
    """match.py on day 0: `recs` is the records, or the tag of an earlier run (a same-day re-run on its state)."""
    d = os.path.join(W, tag)
    os.makedirs(d)
    J(os.path.join(d, "state.json"), J(os.path.join(W, recs, "o", "state_matched.json")) if isinstance(recs, str) else
      {"version": 2, "date": iso(-1), "next_pid": 40, "observations": [], "roster_last": None, "patients": recs})
    J(os.path.join(d, "as.json"), {"list_date": iso(0), "patients": asl or [AK]})
    J(os.path.join(d, "yday.json"), {"list_date": iso(-1), "patients": [AK]})
    J(os.path.join(d, "wards.json"), [ward("Alpha Keeper", "701", False)] + list(wards))
    J(os.path.join(d, "ams.json"), [])
    open(os.path.join(d, "roster.txt"), "w").write(roster)
    open(os.path.join(d, "email.txt"), "w").write(email)
    f = lambda n: os.path.join(d, n)
    r = subprocess.run([sys.executable, os.path.join(tree, "match.py"), f("state.json"), f("as.json"), f("wards.json"), f("ams.json"), f("o"),
                        "--date", T0.strftime("%d.%m.%Y"), "--roster", f("roster.txt"), "--as-yday", f("yday.json"),
                        "--allow-orphans", "--update-text", f("email.txt")], capture_output=True, text=True)
    ok("runs_" + tag, r.returncode == 0, r.stdout + r.stderr)
    qp = f("o/membership_q.json")
    cen = {p["pid"]: p for p in J(f("o/census.json"))["patients"]}
    return {"dir": f("o"), "census": sorted(cen), "room": (cen.get("P0009") or {}).get("room"), "q": J(qp) if os.path.exists(qp) else [],
            "flags": open(f("o/flags.txt")).read().splitlines()}


LINE = "not re-entered: P0004 an update email names a patient who already has the newer record P0009, settled, no question"
NEWER = ["P0001", "P0009"]


def verdict(k, o):
    """What this change promises for one case."""
    lines = [f for f in o["flags"] if "newer record" in f]
    back = [f for f in o["flags"] if f.startswith("re-entered:")]
    if k == "email_successor_off":
        return o["census"] == NEWER and not lines and not o["q"] and len(back) == 1 and back[0].startswith("re-entered: P0009 ")
    if k.startswith("email_"):
        return o["census"] == NEWER and lines == [LINE] and not o["q"] and not back
    if k.startswith("keep_"):
        both = {"keep_no_newer": ["P0001", "P0004"], "keep_app_removed": ["P0001"],
                "keep_other_mrn": ["P0001", "P0004", "P0009"], "keep_older_live": ["P0001", "P0004", "P0009"]}
        return o["census"] == both.get(k, NEWER) and not lines
    return o["census"] == NEWER and not o["q"] and not back and (k == "handoff" or o["room"] == "712")


# ======================================================================= C cases on this toolkit
NEW = {k: run_match(I, "new_" + k, v[0], **v[1]) for k, v in CASES.items()}
for k, o in NEW.items():
    ok("c_" + k, verdict(k, o), o)
for k in ("email_superseded", "email_same_mrn"):
    rr = run_match(I, "rerun_" + k, "new_" + k, **CASES[k][1])
    ok("c_rerun_" + k, all(rr[f] == NEW[k][f] for f in ("census", "flags", "q")), rr)

# ======================================================================= M mutants: each branch is needed
REDIRECT = "pid = newer_live(reg.p, pid, today) or pid   # "
MUTANTS = [   # (name, snippet, replacement, the case it must fail)
    ("email_unchecked", 'if newer or rec.get("superseded_by"):', "if False:", "email_same_mrn"),
    ("superseded_reopens", 'if newer or rec.get("superseded_by"):', "if newer:", "email_successor_off"),
    ("signoff_line_counts", 'if newer and named_for_id(em["text"], rec.get("name") or "", rec.get("mrn")):', "if newer:", "keep_signoff_line"),
    ("older_counts", ' and (x.get("first_seen") or "") >= rec["archived"]', "", "keep_older_live"),
    ("same_day_not_newer", '(x.get("first_seen") or "") >= rec["archived"]', '(x.get("first_seen") or "") > rec["archived"]', "email_same_day"),
    ("not_live_counts", 'if k != pid and x.get("active") and', "if k != pid and", "email_successor_off"),
    ("mrn_ignored", "return a == b if a and b else", "return", "keep_other_mrn"),
    ("no_name_match", "bool(names(rec) & names(x))", "False", "email_no_mrn"),
    ("as_unchecked", REDIRECT + "AS row", "pass   # ", "as_newcomer"),
    ("roster_unchecked", REDIRECT + "roster line", "pass   # ", "roster"),
    ("handoff_unchecked", REDIRECT + "handoff row", "pass   # ", "handoff"),
]
SRC = open(os.path.join(I, "match.py"), encoding="utf-8").read()
for name, a, b, must in MUTANTS:
    ok("m_snippet_once_" + name, SRC.count(a) == 1, SRC.count(a))
    mt = os.path.join(W, "mut_" + name)
    shutil.copytree(I, mt, ignore=shutil.ignore_patterns("__pycache__"))
    open(os.path.join(mt, "match.py"), "w", encoding="utf-8").write(SRC.replace(a, b))
    ok("m_killed_" + name, not verdict(must, run_match(mt, "mutrun_" + name, CASES[must][0], **CASES[must][1])))

# ======================================================================= D against the code before this change
ref = pinned_tree.BEFORE_NEWER_RECORD
OLD = pinned_tree.extract(_REPO, ref, os.path.join(W, "before_tree"))


def tree_outputs(d):
    return {os.path.relpath(os.path.join(r, f), d): open(os.path.join(r, f), "rb").read() for r, _, fs in os.walk(d) for f in fs}


if OLD:
    for k, v in CASES.items():
        o = run_match(OLD, "old_" + k, v[0], **v[1])
        if k.startswith("keep_"):
            ok("d_%s_byte_identical" % k, tree_outputs(o["dir"]) == tree_outputs(NEW[k]["dir"]))
        else:
            ok("d_%s_old_reopened_or_asked" % k, len(o["census"]) == 3 or o["q"], o)
    if D1 and D2 and os.path.isdir(D2):
        outs = []
        for t, tree in (("old", OLD), ("new", I)):
            out = os.path.join(W, "e2e_d2_" + t)
            r = subprocess.run([sys.executable, os.path.join(tree, "match.py"), os.path.join(D1, "out", "state_new.json"), "in/as_today.json",
                                "in/wards.json", "in/ams.json", out, "--date", "07.09.2026", "--roster", "in/roster.txt",
                                "--update-text", "in/id_email.txt"], cwd=D2, capture_output=True, text=True)
            ok("d_e2e_d2_runs_" + t, r.returncode == 0, r.stdout + r.stderr)
            outs.append(tree_outputs(out))
        ok("d_e2e_d2_byte_identical", outs[0] == outs[1])
else:
    print(pinned_tree.skip_note(ref, "d"))

print("NEWER RECORD TESTS OK")
