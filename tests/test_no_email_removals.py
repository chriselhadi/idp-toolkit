#!/usr/bin/env python3
"""An update email never removes a patient (Chris 14.12.2026), fictional data only.

"The active patient list is the AMS app's latest edit (service list plus edit files) taken as is; do not drop patients
based on the ID Active Patients email." match.removal_cause keeps rule (1), the app removals; rules (2) (a signed off /
signed out line in an update email) and (3) (a full roster block in an update email that omits a patient) are gone. The
absence drop (rule 4) is unchanged, and the email stays a source for additions, (new) tags and re-entry.

Usage: test_no_email_removals.py <toolkit idp/idp dir> <workdir> <e2e day-1 dir> <e2e day-2 dir>
Prints "CHECK <name> OK" per check; exit 1 on the first failure (NER_ALL=1 lists every failure); "NO EMAIL REMOVALS TESTS OK".

  a. a full roster block in a newer update email that omits patients removes nobody
  b. a signed off / signed out line in an update email removes nobody
  c. an app removal (service list removed[], app final note) still removes, with or without an email naming the patient
  d. the absence drop is unchanged: 2 complete runs absent from every source drop the patient
  D1 differential against the code before this change (tests/pinned_tree.py BEFORE_NO_EMAIL_REMOVALS, with its email
     removals kept): on a-d and on the e2e day-2 match the only differences are those removals; with the two old email
     rules switched off (pinned_tree.without_email_removals, what every older differential uses) the outputs are
     byte-identical
"""
import datetime as dt, json, os, shutil, subprocess, sys

I, W, D1, D2 = sys.argv[1:5]
I = os.path.abspath(I)
_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if not os.path.isabs(W) or os.path.abspath(W).startswith(_REPO + os.sep) or os.path.abspath(W) in (_REPO, "/"):
    sys.exit("refusing workdir %r: give an absolute path outside the repository (it is deleted first)" % W)
shutil.rmtree(W, ignore_errors=True)
os.makedirs(W)
PY = sys.executable
sys.path.insert(0, os.path.join(_REPO, "tests"))
import pinned_tree  # noqa: E402

FAILED = []


def ok(name, cond, detail=""):
    if not cond:
        print("CHECK %s FAILED%s" % (name, (": " + str(detail)[-2000:]) if detail else ""))
        if not os.environ.get("NER_ALL"):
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
def arg(n): return (T0 + dt.timedelta(days=n)).strftime("%d.%m.%Y")
def at(n, hh=9): return "%sT%02d:00:00+00:00" % (iso(n), hh)


def rec(name, mrn, room):
    return {"name": name, "aliases": [], "mrn": mrn, "first_seen": iso(-30), "last_seen": iso(-1), "active": True,
            "archived": None, "archived_reason": "", "abx_history": [], "pendings_state": [],
            "synth": {"_room": room, "_group": "7th floor", "_fellow": "CH", "_tags": [], "one_liner": "60M"}}


def as_pt(name, mrn, room):
    return {"mrn": mrn, "name": name, "room": room, "group": "7th floor", "age": "60", "flags": [], "once_only": False,
            "drugs": ["Mero"], "standing_drugs": ["Mero"], "orders": [{"drug": "Mero", "freq": "q8h", "valid_from": iso(-5), "once": False}]}


def ward(name, room, day):
    return {"doc": "floors", "section": "", "room": room, "name": name, "doa": None, "cells": {"SYNTHESIS": "(%s) ok" % dm(day)},
            "text": "SYNTHESIS: (%s) ok" % dm(day), "dated_lines": [], "id_consult": False, "uc_id": False, "consults": [],
            "active": [], "mrn": None}


def wst():
    return {k: {"status": "read", "rows": v} for k, v in dict(floors=60, icu=20, cardio=15, neuro=10, peds=12).items()}


FILL = [{"name": "Filler %s Person" % c, "mrn": "96000%d" % i} for i, c in enumerate("ABC")]   # the app's other patients
HIST = {"absent_slots": {"floors": [60] * 3, "icu": [20] * 3, "cardio": [15] * 3, "neuro": [10] * 3, "peds": [12] * 3}}
AK, BS, CO, DQ = ("Alpha Keeper", "900001", "701"), ("Bravo Stay", "900002", "702"), ("Charlie Omit", "900003", "703"), ("Delta Quiet", "900004", "704")
PTS = lambda: {"P0001": rec(*AK), "P0002": rec(*BS), "P0003": rec(*CO), "P0004": rec(*DQ)}
RO = "701 Alpha Keeper CH\n702 Bravo Stay CH\n703 Charlie Omit CH\n"   # Delta Quiet: on no source (carried forward)


def svc(day, removed=()):
    pts = [{"name": n, "mrn": m, "updated_at": at(day - 1, 15)} for n, m, _ in (AK, BS, CO)]
    return {"last_edit_at": at(day - 1, 16), "patients": pts + FILL, "removed": list(removed)}


def run_match(tree, tag, state, day, email="", today_svc=None, edits=None, extra_state=None):
    """match.py of `tree` on one day; `state`: a dict of records or the tag of an earlier run of the same tree."""
    d = os.path.join(W, tag)
    os.makedirs(d)
    if isinstance(state, str):
        st = J(os.path.join(W, state, "o", "state_matched.json"))
    else:
        st = {"version": 2, "date": iso(day - 1), "next_pid": 40, "observations": [], "roster_last": None, "patients": state,
              "run_stats": {"ward_rows": 105}}
    st.update(extra_state or {})
    J(os.path.join(d, "state.json"), st)
    J(os.path.join(d, "as.json"), {"list_date": iso(day), "patients": [as_pt(*AK)]})
    J(os.path.join(d, "as_yday.json"), {"list_date": iso(day - 1), "patients": [as_pt(*AK)]})
    J(os.path.join(d, "wards.json"), [ward(AK[0], AK[2], day), ward(BS[0], BS[2], day), ward(CO[0], CO[2], day)])
    J(os.path.join(d, "ams.json"), [])
    J(os.path.join(d, "wst.json"), wst())
    open(os.path.join(d, "roster.txt"), "w").write(RO)
    open(os.path.join(d, "email.txt"), "w").write(email)
    J(os.path.join(d, "svc.json"), today_svc or svc(day))
    ex = []
    if edits is not None:
        J(os.path.join(d, "edits.json"), edits)
        ex += ["--edits", os.path.join(d, "edits.json")]
    r = subprocess.run([PY, os.path.join(tree, "match.py"), os.path.join(d, "state.json"), os.path.join(d, "as.json"),
                        os.path.join(d, "wards.json"), os.path.join(d, "ams.json"), os.path.join(d, "o"), "--date", arg(day),
                        "--roster", os.path.join(d, "roster.txt"), "--as-yday", os.path.join(d, "as_yday.json"), "--allow-orphans",
                        "--ward-stats", os.path.join(d, "wst.json"),
                        "--update-text", os.path.join(d, "email.txt"), os.path.join(d, "svc.json"), *ex], capture_output=True, text=True)
    ok("runs_" + tag, r.returncode == 0, r.stdout + r.stderr)
    o = os.path.join(d, "o")
    return {"dir": o, "census": sorted(p["pid"] for p in J(os.path.join(o, "census.json"))["patients"]),
            "flags": open(os.path.join(o, "flags.txt"), encoding="utf-8").read().splitlines(),
            "state": J(os.path.join(o, "state_matched.json"))}


def removed(o, pid):
    return [f for f in o["flags"] if f.startswith("removed:") and "(%s)" % pid in f]


# the cases: (tag, state, day, email, service list, edits, extra state)
BLOCK = "=== %sT07:00:00Z\n701 Alpha Keeper CH\n702 Bravo Stay CH\n704 Delta Quiet MA\n" % iso(1)   # leaves out Charlie Omit
SIGNOFF = "=== %sT07:00:00Z\nGood morning,\nBravo Stay: ID signed off today.\nCharlie Omit 703 - signed out to the primary team\n" % iso(1)
REMOVAL = [{"pid": "P0003", "name": CO[0], "mrn": CO[1], "removed_at": at(1, 8)}]
FINAL = {"edits": [{"pid": "P0002", "kind": "plan", "at": at(1, 8), "fields": {"Plan": "Final note on leaving the ID list: done."}}]}
CASES = {
    "a_block": (PTS(), 1, BLOCK, None, None, HIST),
    "b_signoff": (PTS(), 1, SIGNOFF, None, None, HIST),
    "c_app_removal": (PTS(), 1, "", svc(1, REMOVAL), None, HIST),
    "c_app_removal_and_email": (PTS(), 1, BLOCK + "Charlie Omit 703 stable, continue\n", svc(1, REMOVAL), None, HIST),
}
NEW = {k: run_match(I, "new_" + k, *v[:2], email=v[2], today_svc=v[3], edits=v[4], extra_state=v[5]) for k, v in CASES.items()}

# ---------------------------------------------------------------- a. a roster block that omits patients removes nobody
a = NEW["a_block"]
ok("a_block_keeps_omitted", "P0003" in a["census"] and not removed(a, "P0003") and not any("omitted from" in f for f in a["flags"]), a["flags"])
ok("a_block_removes_nobody", a["census"] == ["P0001", "P0002", "P0003", "P0004"] and not [f for f in a["flags"] if f.startswith("removed:")]
   and all(r["active"] for r in a["state"]["patients"].values()), a["flags"])
# ---------------------------------------------------------------- b. a sign off / sign out line removes nobody
b = NEW["b_signoff"]
ok("b_signoff_keeps", "P0002" in b["census"] and not removed(b, "P0002") and b["state"]["patients"]["P0002"]["active"]
   and not b["state"]["patients"]["P0002"].get("archived"), b["flags"])
ok("b_signout_keeps", "P0003" in b["census"] and not removed(b, "P0003"), b["flags"])
ok("b_signoff_removes_nobody", not [f for f in b["flags"] if f.startswith("removed:")], b["flags"])
# ---------------------------------------------------------------- c. an app removal still removes
c = NEW["c_app_removal"]
ok("c_app_removal_removes", "P0003" not in c["census"] and removed(c, "P0003")
   and "removed by a fellow in the service list (%s)" % iso(1) in removed(c, "P0003")[0]
   and c["state"]["patients"]["P0003"]["archived"] == iso(1) and not c["state"]["patients"]["P0003"]["active"], c["flags"])
ok("c_app_removal_only_that_one", c["census"] == ["P0001", "P0002", "P0004"], c["flags"])
ce = NEW["c_app_removal_and_email"]
ok("c_app_removal_with_email_still_removes", "P0003" not in ce["census"] and removed(ce, "P0003")
   and "removed by a fellow in the service list" in removed(ce, "P0003")[0], ce["flags"])
fn = run_match(I, "new_c_final_note", PTS(), 1, email=SIGNOFF, edits=FINAL, extra_state=HIST)
ok("c_final_note_removes", "P0002" not in fn["census"] and "removed by a fellow in the app (final note" in (removed(fn, "P0002") or [""])[0], fn["flags"])

# ---------------------------------------------------------------- d. the absence drop is unchanged
d1 = run_match(I, "new_d_day1", PTS(), 1, extra_state=HIST)
d2 = run_match(I, "new_d_day2", "new_d_day1", 2, email="=== %sT07:00:00Z\nDelta Quiet: ID signed off\n" % iso(2))
ok("d_absence_first_run_kept", "P0004" in d1["census"] and "possibly gone: P0004 absent from AS list, handoffs and emails" in d1["flags"],
   d1["flags"])
ok("d_absence_drop_second_run", "P0004" not in d2["census"] and d2["state"]["patients"]["P0004"]["archived_reason"] == "absent 2 runs"
   and any(f.startswith("removed: Delta Quiet (P0004): absent 2 runs") for f in d2["flags"])
   and not any("signed off" in f or "update email 20" in f for f in removed(d2, "P0004")), d2["flags"])

# ======================================================================= D1 against the code before this change (pinned)


def tree_outputs(d):
    return {os.path.relpath(os.path.join(r, f), d): open(os.path.join(r, f), "rb").read()
            for r, _, fs in os.walk(d) for f in fs}


def only_pid(old, new, pids, names):
    """The files that differ, and those whose differences are not about `pids` alone: JSON files must be equal once
    every entry of those pids is taken out (a key, a list item with that pid, a string naming it); text files once the
    lines naming a pid or one of `names`, and the packet blocks ('=== ...' headers) of those pids, are taken out.
    The one count allowed to differ is run_stats.census, by exactly the number of those patients kept on the census."""
    def mine(v):
        return (isinstance(v, str) and (v in pids or any(p in v for p in pids) or any(n in v for n in names))) \
            or (isinstance(v, dict) and v.get("pid") in pids)
    def strip(x):
        if isinstance(x, dict):
            return {k: strip(v) for k, v in x.items() if k not in pids}
        if isinstance(x, list):
            return [strip(v) for v in x if not mine(v)]
        return x
    def blocks(t):   # blank lines left out too: they only separate the packet blocks
        out, keep = [], True
        for l in t.splitlines():
            if l.startswith("=== "):
                keep = not any(p in l for p in pids)
            if keep and l.strip() and not mine(l):
                out.append(l)
        return out
    def counted(o, n):
        if isinstance(o, dict) and isinstance(n, dict) and isinstance((n.get("run_stats") or {}).get("census"), int):
            n = dict(n, run_stats=dict(n["run_stats"], census=n["run_stats"]["census"] - len(pids)))
        return o, n
    diff, bad = [], []
    for k in sorted(set(old) | set(new)):
        if old.get(k) == new.get(k):
            continue
        diff.append(k)
        if k not in old or k not in new:
            bad.append(k)
        elif k.endswith(".json"):
            o_, n_ = counted(json.loads(old[k]), json.loads(new[k]))
            if strip(o_) != strip(n_):
                bad.append(k)
        elif blocks(old[k].decode("utf-8")) != blocks(new[k].decode("utf-8")):
            bad.append(k)
    return diff, bad


ref = pinned_tree.BEFORE_NO_EMAIL_REMOVALS
OLD = pinned_tree.extract(_REPO, ref, os.path.join(W, "before_tree"), email_removals=True)
OFF = pinned_tree.extract(_REPO, ref, os.path.join(W, "before_tree_off"))   # the two old email rules switched off
if OLD and OFF:
    om = open(os.path.join(OLD, "match.py"), encoding="utf-8").read()
    ok("d1_pinned_tree_has_the_old_rules", pinned_tree.EMAIL_RULE_2 in om and pinned_tree.EMAIL_RULE_3 in om)
    ok("d1_pinned_tree_off_has_neither", "pinned_tree: no email removals" in open(os.path.join(OFF, "match.py"), encoding="utf-8").read()
       and pinned_tree.EMAIL_RULE_2 not in open(os.path.join(OFF, "match.py"), encoding="utf-8").read())
    try:   # an old removal_cause without the two lines: loud, never a silent no-op
        pinned_tree.without_email_removals(pinned_tree.OLD_REMOVAL_CAUSE + ", extra=None):\n    return None, None\n")
        ok("d1_patch_fails_loudly", False, "without_email_removals accepted an old removal_cause without the lines")
    except RuntimeError:
        ok("d1_patch_fails_loudly", True)
    cur = open(os.path.join(I, "match.py"), encoding="utf-8").read()   # this change and later pins: nothing to switch off
    ok("d1_patch_leaves_new_code_unchanged", pinned_tree.without_email_removals(cur) == cur)
    old = {k: run_match(OLD, "old_" + k, *v[:2], email=v[2], today_svc=v[3], edits=v[4], extra_state=v[5]) for k, v in CASES.items()}
    off = {k: run_match(OFF, "off_" + k, *v[:2], email=v[2], today_svc=v[3], edits=v[4], extra_state=v[5]) for k, v in CASES.items()}
    # what the old code did: the very removals this change takes out
    ok("d1_old_block_removed", removed(old["a_block"], "P0003") and "omitted from the full roster block" in removed(old["a_block"], "P0003")[0],
       old["a_block"]["flags"])
    ok("d1_old_signoff_removed", "signed off" in (removed(old["b_signoff"], "P0002") or [""])[0]
       and "signed out" in (removed(old["b_signoff"], "P0003") or [""])[0], old["b_signoff"]["flags"])
    for k in CASES:
        # what the membership rules of 16.12.2026 add (a signed-off entry for an app removal) is not this change's
        o, n = (pinned_tree.without_membership_rules(tree_outputs(old[k]["dir"])),
                pinned_tree.without_membership_rules(tree_outputs(NEW[k]["dir"])))
        exp = {"a_block": ["P0003"], "b_signoff": ["P0002", "P0003"]}.get(k, [])   # whom the old email rules removed
        diff, bad = only_pid(o, n, exp, [r["name"] for p, r in PTS().items() if p in exp])
        print("DIFF vs %s (%s): %d files compared, %d differ (%s), %d not about %s"
              % (ref[:7], k, len(set(o) | set(n)), len(diff), ", ".join(diff), len(bad), ", ".join(exp) or "anyone"))
        ok("d1_%s_only_the_email_removals" % k, not bad if exp else not diff, (diff, bad))
        f = pinned_tree.without_membership_rules(tree_outputs(off[k]["dir"]))
        ok("d1_%s_off_byte_identical" % k, f == n, sorted(x for x in set(f) | set(n) if f.get(x) != n.get(x)))
    # the e2e day-2 match: the day-2 email's roster block leaves RANIYA (P0010) out
    outs = {}
    for t, tree in (("old", OLD), ("off", OFF), ("new", I)):
        r = subprocess.run([PY, os.path.join(tree, "match.py"), os.path.join(D1, "out", "state_new.json"), "in/as_today.json",
                            "in/wards.json", "in/ams.json", os.path.join(W, "e2e_d2_" + t), "--date", "07.09.2026",
                            "--roster", "in/roster.txt", "--update-text", "in/id_email.txt"], cwd=D2, capture_output=True, text=True)
        ok("d1_e2e_d2_runs_" + t, r.returncode == 0, r.stdout + r.stderr)
        outs[t] = tree_outputs(os.path.join(W, "e2e_d2_" + t))
    fl = {t: outs[t]["flags.txt"].decode("utf-8") for t in outs}
    ok("d1_e2e_d2_old_removed_raniya", "removed: RANIYA Kilo JULIET (P0010): omitted from the full roster block" in fl["old"], fl["old"])
    ok("d1_e2e_d2_new_keeps_raniya", "kept: RANIYA Kilo JULIET (P0010)" in fl["new"] and "removed:" not in fl["new"]
       and any(p["pid"] == "P0010" for p in json.loads(outs["new"]["census.json"])["patients"]), fl["new"])
    diff, bad = only_pid(outs["old"], outs["new"], ["P0010"], ["RANIYA Kilo JULIET", "Rania Juliet"])
    print("DIFF vs %s (e2e day 2): %d files compared, %d differ (%s), %d not about P0010"
          % (ref[:7], len(set(outs["old"]) | set(outs["new"])), len(diff), ", ".join(diff), len(bad)))
    ok("d1_e2e_d2_only_raniya", diff and not bad, (diff, bad))
    ok("d1_e2e_d2_off_byte_identical", outs["off"] == outs["new"],
       sorted(x for x in set(outs["off"]) | set(outs["new"]) if outs["off"].get(x) != outs["new"].get(x)))
else:
    print(pinned_tree.skip_note(ref, "d1"))

if FAILED:
    print("NO EMAIL REMOVALS TESTS FAILED: %d check(s): %s" % (len(FAILED), ", ".join(FAILED)))
    sys.exit(1)
print("NO EMAIL REMOVALS TESTS OK")
