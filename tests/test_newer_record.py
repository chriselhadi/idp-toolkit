#!/usr/bin/env python3
"""An update email never reopens an old removed record when the patient has a newer one (Chris 22.12.2026), fictional data
only. The newer record: the one that replaced it (superseded_by), else one first seen later with the same MRN and a like
name, step by step to the end of the chain or the first live record; on the list or not. One settled line, no question about the old record. Everything else is as before.

Usage: test_newer_record.py <toolkit idp/idp dir> <workdir> [<e2e day-1 dir> <e2e day-2 dir>]
Prints "CHECK <name> OK" per check; exit 1 on the first failure; "NEWER RECORD TESTS OK".

  C   the cases on this toolkit, and a same-day re-run
  M   mutants of match.py: each one fails its case
  D   against the code before this change (pinned_tree.BEFORE_NEWER_RECORD): byte-identical on every keep_ case and on
      e2e day 2; the old record reopened on every email_ case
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


def st(old, new=None):   # P0009 is the other record, live and first seen on day -5 unless the case says otherwise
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
OFF = dict(active=False, archived=iso(-3), archived_reason="signed off")
OFF_APP = dict(OFF, archived_reason="removed by a fellow in the service list (%s)" % iso(-3), removed_at=iso(-3) + "T09:00:00+00:00")
MIKE_AS = {"asl": [AK, as_pt("Mike Member", "800004", -1, "712")]}
MID = "Mike Member Zane Haddad"   # like "Mike Member" and like "Zane Haddad", which are not alike
def chain3(mid, last): return dict(st(gone(), new(name="Zane Haddad", **last)), P0005=dict(gone(first_seen=iso(-8), **mid), name=MID))


CASES = {   # name -> (records, inputs)
    # the newer record is on the list
    "email_superseded": (st(gone(**SUP), new(readmitted_from="P0004")), {"email": FEVER}),
    "email_superseded_no_mrn": (st(gone(mrn="", **SUP), new(mrn="", readmitted_from="P0004")), {"email": FEVER}),
    "email_same_mrn": (st(gone(), new()), {"email": FEVER}),
    "email_alias": (st(gone(), new(name="Zane Orchard", aliases=["Mike Member"])), {"email": FEVER}),
    "email_opened_before_removal": (st(gone(), new(first=-20)), {"email": FEVER}),
    # the newer record is off the list: it alone comes back (signed off), or is asked about (an app removal sticks)
    "email_newer_off": (st(gone(), new(**OFF)), {"email": FEVER}),
    "email_successor_off": (st(gone(**SUP), new(readmitted_from="P0004", **OFF)), {"email": FEVER}),
    "email_newer_app_removed": (st(gone(), new(**OFF_APP)), {"email": FEVER}),
    "email_successor_app_removed": (st(gone(**SUP), new(readmitted_from="P0004", **OFF_APP)), {"email": FEVER}),
    # ... also when the email uses the old record's name, which the newer record's name does not match
    "email_old_name_off": (st(gone(), new(name="Mike Member Haddad", **OFF)), {"email": FEVER}),
    "email_old_name_app_removed": (st(gone(), new(name="Mike Member Haddad", **OFF_APP)), {"email": FEVER}),
    # the email is newer than the old record's removal, not than the newer record's: nobody comes back
    "email_before_newer_removal": (st(gone(), new(name="Mike Member Haddad", **OFF)), {"email": EM % (iso(-4), "Mike Member back with fever")}),
    # names: the old record's alias, or the newer record's, shows one patient under one MRN
    "email_old_alias": (st(gone(aliases=["Zane Orchard"]), new(name="Zane Orchard")), {"email": FEVER}),
    # two emails: one line
    "email_twice": (st(gone(), new()), {"email": EM % (iso(-1), "Mike Member febrile") + FEVER}),
    # three records: the last of a chain of readmissions, and the newest of two later records
    "email_chain": (dict(st(gone(mrn="", **dict(SUP, superseded_by="P0005")), new(mrn="")), P0005=gone(mrn="", first_seen=iso(-8), **SUP)),
                    {"email": FEVER}),
    "email_two_later": (dict(st(gone(), new(**OFF)), P0005=gone(first_seen=iso(-8))), {"email": FEVER}),
    # three records off the list, the first and the last with names not alike: the email's old name counts for the last
    "email_chain3_off": (chain3({}, OFF), {"email": FEVER}),
    "email_chain3_app_removed": (chain3({}, OFF_APP), {"email": FEVER}),
    "email_chain3_linked_off": (chain3({"superseded_by": "P0009"}, OFF), {"email": FEVER}),
    # a live record is the end, whatever later record is off the list
    "email_live_not_later": (dict(st(gone(), new(first=-8)), P0005=dict(gone(first_seen=iso(-5)), name="Mike Member Haddad")), {"email": FEVER}),
    # the email carries only the old record's MRN, which the record that replaced it does not have
    "email_old_mrn_off": (st(gone(**SUP), new(mrn="", **OFF)), {"email": EM % (iso(0), "MRN 800004 back with fever")}),
    # a link to a record first seen earlier (each leads to the other), and two records that name each other: one comes back
    "email_loop_off": (st(gone(superseded_by="P0009"), new(first=-40, **OFF)), {"email": FEVER}),
    "email_loop_links_off": (st(gone(superseded_by="P0009"), new(superseded_by="P0004", **OFF)), {"email": FEVER}),
    # ---- unchanged (byte-identical to the code before)
    "keep_no_newer": (st(gone()), {"email": FEVER}),
    "keep_other_name_same_mrn": (st(gone(), new(name="Zane Orchard")), {"email": FEVER}),   # two patients: stays separate
    "keep_other_mrn": (st(gone(), new(mrn="800777")), {"email": FEVER}),
    "keep_namesake_old_no_mrn": (st(gone(mrn=""), new()), {"email": FEVER}),
    "keep_namesake_new_no_mrn": (st(gone(), new(mrn="")), {"email": FEVER}),
    "keep_namesake_no_mrns": (st(gone(mrn=""), new(mrn="")), {"email": FEVER}),
    "keep_one_word_alias": (st(gone(aliases=["Mike"]), new(name="Zane Orchard")), {"email": FEVER}),
    "keep_one_word_alias_newer": (st(gone(), new(name="Zane Orchard", aliases=["Mike"])), {"email": FEVER}),
    "keep_one_word_name": (st(gone(), new(name="Zane")), {"email": FEVER}),
    "keep_one_word_name_old": (st(dict(gone(), name="Mike"), new(name="Zane Orchard")), {"email": EM % (iso(0), "MRN 800004 febrile")}),
    # the record it was readmitted as is no longer in the state (purged, no other record): as before
    "keep_successor_purged": (st(gone(**SUP)), {"email": FEVER}),
    # an email from before the old record's removal says nothing of the newer one, off the list earlier
    "keep_email_before_old_removal": (st(dict(gone(), archived=iso(-2)), new(name="Mike Member Haddad", **OFF)),
                                      {"email": EM % (iso(-2), "Mike Member back with fever")}),
    "keep_older_record": (st(gone(), new(first=-40)), {"email": FEVER}),
    "keep_signoff_line": (st(gone(), new()), {"email": EM % (iso(0), "Mike Member signed off")}),
    "keep_old_email": (st(gone(), new()), {"email": EM % (iso(-9), "Mike Member back with fever")}),
    "keep_no_source": (st(gone(), new()), {}),
    "keep_app_removed": (st(gone(APP)), {"email": FEVER}),
    "keep_app_removed_newer": (st(gone(APP), new()), {"email": FEVER}),   # the re-add question, as before
    "keep_app_removed_newer_off": (st(gone(APP), new(name="Mike Member Haddad", **OFF)), {"email": FEVER}),
    # the other sources, as before (a known limit, not this rule)
    "keep_as_row": (st(gone(), new()), MIKE_AS),
    "keep_roster": (st(gone(), new()), {"roster": RO + "712 Mike Member CH\n"}),
    "keep_handoff": (st(gone(), new(name="Zane Orchard")), {"wards": [ward("Mike Member", "712", True)]}),
}


def run_match(tree, tag, recs, roster=RO, wards=(), asl=None, email="", timeout=None):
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
                        "--allow-orphans", "--update-text", f("email.txt")], capture_output=True, text=True, timeout=timeout)
    ok("runs_" + tag, r.returncode == 0, r.stdout + r.stderr)
    qp = f("o/membership_q.json")
    cen = {p["pid"]: p for p in J(f("o/census.json"))["patients"]}
    return {"dir": f("o"), "census": sorted(cen), "q": J(qp) if os.path.exists(qp) else [],
            "flags": open(f("o/flags.txt")).read().splitlines()}


LINE = "not re-entered: P0004 an update email names a patient who already has the newer record P0009, settled, no question"
REOPENED = ("keep_no_newer", "keep_other_name_same_mrn", "keep_other_mrn", "keep_namesake_old_no_mrn", "keep_namesake_new_no_mrn",
            "keep_namesake_no_mrns", "keep_older_record", "keep_one_word_alias", "keep_one_word_alias_newer",
            "keep_one_word_name", "keep_successor_purged")


def verdict(k, o):
    """What this change promises for one case."""
    lines = [f for f in o["flags"] if "newer record" in f]
    back = [f.split()[1] for f in o["flags"] if f.startswith("re-entered:")]
    asked = [(q["pid"], q["evidence"]) for q in o["q"]]
    if k.startswith("email_"):
        app = k.endswith("app_removed")
        if k == "email_before_newer_removal":
            return lines == [LINE] and o["census"] == ["P0001"] and not asked and not back
        want = [LINE] + ([LINE.replace("P0004", "P0005")] if k in ("email_chain", "email_two_later") else [])
        return sorted(lines) == want and "P0005" not in o["census"] and "P0004" not in o["census"] and ("P0009" in o["census"]) != app \
            and asked == ([("P0009", "email")] if app else []) and back == (["P0009"] if k.endswith(("_off", "two_later")) else [])
    if k.startswith("keep_app_removed"):
        return not lines and "P0004" not in o["census"] and asked == [("P0004", "email")] and not back
    if k == "keep_one_word_name_old":
        return not lines and "P0009" in o["census"] and back == ["P0004"]
    if k == "keep_email_before_old_removal":
        return o["census"] == ["P0001"] and not lines and not asked
    return not lines and (k not in REOPENED or ("P0004" in o["census"] and back == ["P0004"]))


# ======================================================================= C cases on this toolkit
NEW = {k: run_match(I, "new_" + k, v[0], **v[1]) for k, v in CASES.items()}
for k, o in NEW.items():
    ok("c_" + k, verdict(k, o), o)
for k in ("email_superseded", "email_same_mrn", "email_newer_app_removed"):
    rr = run_match(I, "rerun_" + k, "new_" + k, **CASES[k][1])
    ok("c_rerun_" + k, all(rr[f] == NEW[k][f] for f in ("census", "flags", "q")), rr)

# ======================================================================= M mutants: each branch is needed
MUTANTS = [   # (name, snippet, replacement, the case it must fail)
    ("rule_off", "newer = newer_record(reg.p, pid) if hit else None", "newer = None", "email_same_mrn"),
    ("line_without_hit", "newer = newer_record(reg.p, pid) if hit else None", "newer = newer_record(reg.p, pid)", "keep_signoff_line"),
    ("link_ignored", 'if rec.get("superseded_by") in recs:', "if False:", "email_superseded_no_mrn"),
    ("one_hop", "        path.append(k)\n    return", "        path.append(k); break\n    return", "email_chain"),
    ("one_hop_mrn", "        path.append(k)\n    return", "        path.append(k); break\n    return", "email_chain3_off"),
    ("past_a_live_record", 'while not recs[path[-1]].get("active"):', "while True:", "email_live_not_later"),
    ("live_not_first", "key=lambda k: (bool(recs[k].get(\"active\")), ", "key=lambda k: (", "email_live_not_later"),
    ("no_loop_guard", "if k in path:", "if False:", "email_loop_off"),
    ("loop_end_replaced", "(not recs[q].get(\"superseded_by\"), recs[q]", "(recs[q]", "email_loop_off"),
    ("loop_end_differs", "path.append(max(path[path.index(k):], key=lambda q: (not", "path.append(min(path[path.index(k):], key=lambda q: (not", "email_loop_links_off"),
    ("app_removed_passes_name", ' and not app_removed(rec) else None', " else None", "keep_app_removed_newer_off"),
    ("mrn_not_passed", 'called[newer].append((rec.get("name") or "", rec.get("mrn"), ', 'called[newer].append((rec.get("name") or "", None, ', "email_old_mrn_off"),
    ("older_counts", ' and (x.get("first_seen") or "") > (rec.get("first_seen") or "")', " and x is not rec", "keep_older_record"),
    ("name_ignored", "\n                and any(name_sim(a, b) >= NAME_MRN_SIM for a in names(rec) for b in names(x))]", "]", "keep_other_name_same_mrn"),
    ("old_alias_ignored", "for a in names(rec) for b", "for a in names(rec)[:1] for b", "email_old_alias"),
    ("newer_alias_ignored", "for b in names(x))]", "for b in names(x)[:1])]", "email_alias"),
    ("one_word_counts", " if len(name_tokens(n)) >= 2]", "]", "keep_one_word_alias_newer"),
    ("oldest_picked", "return max(hits, key=lambda k: (bool(", "return min(hits, key=lambda k: (bool(", "email_live_not_later"),
    ("settled_and_reopened", '"settled, no question" % (pid, newer))\n                continue', '"settled, no question" % (pid, newer))', "email_twice"),
    ("old_name_not_read", 'called[newer].append(', '[].append(', "email_old_name_off"),
    ("old_name_not_asked", 'any(names_line(l, n, m) for n, m in who)', 'names_line(l, *who[0])', "email_old_name_app_removed"),
    ("email_date_ignored", 'if em["ts"][:10] > off]', "]", "keep_email_before_old_removal"),
    ("no_mrn_counts", "if m and mrn_norm(", "if mrn_norm(", "keep_namesake_no_mrns"),
    ("only_live_counts", "if m and mrn_norm(", 'if x.get("active") and m and mrn_norm(', "email_newer_app_removed"),
]
SRC = open(os.path.join(I, "match.py"), encoding="utf-8").read()
for name, a, b, must in MUTANTS:
    ok("m_snippet_once_" + name, SRC.count(a) == 1, SRC.count(a))
    mt = os.path.join(W, "mut_" + name)
    shutil.copytree(I, mt, ignore=shutil.ignore_patterns("__pycache__"))
    open(os.path.join(mt, "match.py"), "w", encoding="utf-8").write(SRC.replace(a, b))
    try:
        alive = verdict(must, run_match(mt, "mutrun_" + name, CASES[must][0], **CASES[must][1], timeout=60))
    except subprocess.TimeoutExpired:   # it never ends
        alive = False
    ok("m_killed_" + name, not alive)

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
            ok("d_%s_old_reopened" % k, "P0004" in o["census"], o)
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
