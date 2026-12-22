#!/usr/bin/env python3
"""An update email never reopens an old removed record when the patient has a newer one (Chris 22.12.2026), fictional data
only. The newer record: the one that replaced it (superseded_by), else one first seen later with the same MRN and a like
name, step by step to the end of the chain or the first live record; on the list or not. One settled line, no question about the old record.
A roster line, AS row or handoff row that matches the old record goes to the newer one (Registry.newest). Everything else
is as before.

Usage: test_newer_record.py <toolkit idp/idp dir> <workdir> [<e2e day-1 dir> <e2e day-2 dir>]
Prints "CHECK <name> OK" per check; exit 1 on the first failure; "NEWER RECORD TESTS OK".

  C   the cases on this toolkit, and a same-day re-run
  M   mutants of match.py: each one fails its case
  D   against the code before this change (pinned_tree.BEFORE_NEWER_RECORD): byte-identical on every keep_ case and on
      e2e day 2; the old record reopened on every email_ case. Against the code before Registry.newest
      (pinned_tree.BEFORE_FIND_NEWER): byte-identical on every email_ and keep_ case, another result on every find_ case
"""
import datetime as dt, json, os, re, shutil, subprocess, sys

I, W = os.path.abspath(sys.argv[1]), sys.argv[2]
D1, D2 = (sys.argv[3:5] + [None, None])[:2]
_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if not os.path.isabs(W) or os.path.abspath(W).startswith(_REPO + os.sep) or os.path.abspath(W) in (_REPO, "/"):
    sys.exit("refusing workdir %r: give an absolute path outside the repository (it is deleted first)" % W)
shutil.rmtree(W, ignore_errors=True)
os.makedirs(W)
sys.path.insert(0, os.path.join(_REPO, "tests"))
import pinned_tree  # noqa: E402
sys.path.insert(0, I)
import checks_R  # noqa: E402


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


def ward(name, room, consult, age=""):
    t = "%s(%s) %sfebrile" % ("Cs ID / " if consult else "", dm(0), age)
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

LONG = "Mike Member Haddad Orchard Zane"   # like "Mike Member", under the 0.5 of a close match
ROSTER = {"roster": RO + "712 Mike Member CH\n"}
HANDOFF = {"wards": [ward("Mike Member", "712", True)]}
def aged(r, ol): return dict(r, synth=dict(r["synth"], one_liner=ol))   # the old record is 60, the newer one 75
def typo(age): return {"wards": [ward("Mike Membr", "712", True, age + " yo ")]}
ON, BACK = (["P0009"], [], []), (["P0009"], ["P0009"], [])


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
    # the other sources: two patients under one MRN, a namesake with another MRN, a one-word name, a closed stay
    "keep_handoff": (st(gone(), new(name="Zane Orchard")), HANDOFF),
    "keep_as_other_name_same_mrn": (st(gone(), new(name="Zane Orchard")), MIKE_AS),
    "keep_as_namesake_other_mrn": (st(gone(), new()), {"asl": [AK, as_pt("Mike Member", "800777", -1, "712")]}),
    "keep_roster_one_word_name": (st(dict(gone(), name="Mike"), new(name="Mike Member")), {"roster": RO + "712 Mike CH\n"}),
    "keep_roster_ends_closed": (st(gone(), new(superseded_by="P0099", **OFF)), ROSTER),   # P0099 is purged
}
# name -> (records, inputs, (on the list beside P0001, re-entered, asked)); find_: another result than before
CASES.update({
    # the newer record is on the list: every row goes to it (keep_as_row and keep_roster before this change: two pids)
    "find_as_row": (st(gone(), new()), MIKE_AS, ON),
    "find_roster": (st(gone(), new()), ROSTER, ON),
    "find_roster_close": (st(gone(), new()), {"roster": RO + "712 Mike Membr CH\n"}, ON),   # a tie: the first record won
    "find_handoff": (st(gone(), new(name=LONG)), HANDOFF, ON),
    "find_chain3": (chain3({}, {}), ROSTER, ON),
    # both off the list, not linked, spelled differently: the newer one comes back, alone
    "find_off_as": (st(gone(), new(name=LONG, **OFF)), MIKE_AS, BACK),
    "find_off_roster": (st(gone(), new(name=LONG, **OFF)), ROSTER, ON),
    "find_off_handoff": (st(gone(), new(name=LONG, **OFF)), HANDOFF, BACK),
    # ... also when an update email brought it back the same day
    "find_off_email_as": (st(gone(), new(name=LONG, **OFF)), dict(MIKE_AS, email=FEVER), BACK),
    "find_off_email_handoff": (st(gone(), new(name=LONG, **OFF)), dict(HANDOFF, email=FEVER), BACK),
    # the old record was removed in the app: the live newer one, no question and no third pid
    "find_app_as": (st(gone(APP), new()), MIKE_AS, ON),
    "find_app_roster": (st(gone(APP), new()), ROSTER, ON),
    "find_app_handoff": (st(gone(APP), new(name=LONG)), HANDOFF, ON),
    # both removed in the app: the later removal counts (an order from between the two asks, a later one is a new stay)
    "find_app_both_between": (st(gone(APP), new(**OFF_APP)), {"asl": [AK, as_pt("Mike Member", "800004", -4, "712")]}, ([], [], [("P0009", "as")])),
    "find_app_both_back": (st(gone(APP), new(**OFF_APP)), MIKE_AS, (["P0040"], ["P0040"], [])),
    "find_newer_app_back": (st(gone(), new(**OFF_APP)), MIKE_AS, (["P0040"], ["P0040"], [])),
    "find_newer_app_roster": (st(gone(), new(**OFF_APP)), ROSTER, ([], [], [("P0009", "roster")])),
    # the newer record leaves today (the app): nobody comes back
    "find_removed_today": (st(gone(), new()), dict(MIKE_AS, svc=[{"pid": "P0009", "removed_at": iso(0) + "T06:00:00Z"}]), ([], [], [])),
    # the old record leaves today (the app), its patient stays on the list under the newer one
    "find_old_removed_today": (st(rec("Mike Member", "800004", "704"), new()),
                               dict(MIKE_AS, svc=[{"pid": "P0004", "removed_at": iso(0) + "T06:00:00Z"}]), ON),
    # both removed in the app on one day: the newer one
    "find_app_both_same_day": (st(dict(gone(APP), archived=iso(-3)), new(**OFF_APP)), MIKE_AS, (["P0040"], ["P0040"], [])),
    # two relatives on one stored MRN, both on the roster, names alike (0.5): one record, and a flag
    "find_relatives": (st(dict(gone(), name="Mike Adel Member"), new(name="Zane Adel Member")),
                       {"roster": RO + "709 Zane Adel Member CH\n712 Mike Adel Member CH\n"}, ON),
    # a dose or a long dash in the row's name never reaches the flag
    "find_name_with_dose": (st(gone(), new()), {"asl": [AK, as_pt("Mike Member \u2013 vancomycin 500 mg", "800004", -1, "712")]}, ON),
    # removed in the app, still tagged Cs ID under the old spelling: the settled line alone
    "find_settled_tag": (st(gone(), new(name=LONG, **OFF_APP)), HANDOFF, ([], [], [])),
    # the newer record, removed in the app too, is itself closed for a new pid today: the flag names the live one
    "find_newer_app_back_named": (st(gone(), new(name=LONG, **OFF_APP)), MIKE_AS, (["P0040"], ["P0040"], [])),
    # a handoff row under the same name: its text is in the newer record's packet, no flag
    "find_off_handoff_same": (st(gone(), new(**OFF)), HANDOFF, BACK),
    # a close name with an age: the newer record's, the old one's (the row stays with it, as before), nobody's
    "find_handoff_age_newer": (st(gone(), aged(new(**OFF), "75M")), typo("75"), BACK),
    "keep_handoff_age_old": (st(gone(), aged(new(**OFF), "75M")), typo("60"), (["P0004"], ["P0004"], [])),
    "keep_handoff_age_old_app": (st(gone(APP), aged(new(**OFF_APP), "75M")), typo("60"), ([], [], [("P0004", "handoff")])),
    "keep_handoff_age_none": (st(gone(), aged(new(**OFF), "75M")), typo("40"), ([], [], [])),
    # the newer record carries the old name as an alias, its packet still does not show the row
    "find_handoff_alias": (st(gone(), new(name=LONG, aliases=["Mike Member"])), HANDOFF, ON),
    # two old records removed in the app: both stays are over
    "find_app_two_old": (dict(st(gone(APP), new()), P0005=gone(APP, first_seen=iso(-20))), MIKE_AS, ON),
    # an app removal sticks: the old one's, when the newer record left the list for another reason or was removed earlier
    "keep_app_off_as": (st(gone(APP), new(**OFF)), MIKE_AS, (["P0040"], ["P0040"], [])),
    "keep_app_off_roster": (st(gone(APP), new(**OFF)), ROSTER, ([], [], [("P0004", "roster")])),
    "keep_app_removed_last_as": (st(dict(gone(APP), archived=iso(-2)), new(**dict(OFF_APP, removed_at=iso(-6) + "T09:00:00Z", archived=iso(-6)))),
                                 {"asl": [AK, as_pt("Mike Member", "800004", -4, "712")]}, ([], [], [("P0004", "as")])),
    # one app-removed record, back weeks later: a new stay, the old one closed (Chris 20.12.2026)
    "keep_readmission": (st(dict(gone(APP), archived=iso(-25))), MIKE_AS, (["P0040"], ["P0040"], [])),
})


def run_match(tree, tag, recs, roster=RO, wards=(), asl=None, email="", timeout=None, day=0, svc=None, as_missing=False):
    """match.py on one day: `recs` is the records, or the tag of an earlier run (a same-day re-run, or a later day, on its state)."""
    d = os.path.join(W, tag)
    os.makedirs(d)
    J(os.path.join(d, "state.json"), J(os.path.join(W, recs, "o", "state_matched.json")) if isinstance(recs, str) else
      {"version": 2, "date": iso(day - 1), "next_pid": 40, "observations": [], "roster_last": None, "patients": recs})
    J(os.path.join(d, "as.json"), {"list_date": iso(day), "patients": asl or [AK]})
    J(os.path.join(d, "yday.json"), {"list_date": iso(day - 1), "patients": (asl if as_missing else None) or [AK]})
    J(os.path.join(d, "wards.json"), [ward("Alpha Keeper", "701", False)] + list(wards))
    J(os.path.join(d, "ams.json"), [])
    open(os.path.join(d, "roster.txt"), "w").write(roster)
    open(os.path.join(d, "email.txt"), "w").write(email)
    f = lambda n: os.path.join(d, n)
    ex = ["--as-missing"] if as_missing else []
    if svc:
        J(f("svc.json"), {"last_edit_at": iso(day) + "T06:00:00Z", "patients": [], "removed": svc})
        ex = [f("svc.json")] + ex   # after --update-text
    r = subprocess.run([sys.executable, os.path.join(tree, "match.py"), f("state.json"), f("as.json"), f("wards.json"), f("ams.json"), f("o"),
                        "--date", (T0 + dt.timedelta(days=day)).strftime("%d.%m.%Y"), "--roster", f("roster.txt"), "--as-yday", f("yday.json"),
                        "--allow-orphans", "--update-text", f("email.txt"), *ex], capture_output=True, text=True, timeout=timeout)
    ok("runs_" + tag, r.returncode == 0, r.stdout + r.stderr)
    qp = f("o/membership_q.json")
    cen = {p["pid"]: p for p in J(f("o/census.json"))["patients"]}
    return {"dir": f("o"), "census": sorted(cen), "rooms": {k: p["room"] for k, p in cen.items()}, "q": J(qp) if os.path.exists(qp) else [],
            "closed": [k for k, x in J(f("o/state_matched.json"))["patients"].items() if x.get("superseded_by") == "P0040"],
            "gone": [k for k, x in J(f("o/state_matched.json"))["patients"].items() if x.get("so_gone") and not x.get("superseded_by")],
            "read_as": [k for k, x in J(f("o/state_matched.json"))["patients"].items() if x.get("read_as")],   # aliases a re-run takes out
            "flags": open(f("o/flags.txt")).read().splitlines()}


LINE = "not re-entered: P0004 an update email names a patient who already has the newer record P0009, settled, no question"
REOPENED = ("keep_no_newer", "keep_other_name_same_mrn", "keep_other_mrn", "keep_namesake_old_no_mrn", "keep_namesake_new_no_mrn",
            "keep_namesake_no_mrns", "keep_older_record", "keep_one_word_alias", "keep_one_word_alias_newer",
            "keep_one_word_name", "keep_successor_purged", "keep_handoff",
            "keep_as_other_name_same_mrn", "keep_as_namesake_other_mrn")


# the row's name is not one the newer record carries, or its handoff text reaches no packet: one flag, never silent
SAME, SAME_H = [("P0009", "P0004", "")], [("P0009", "P0004", "floors")]
READ_AS = {"find_newer_app_back_named": [("P0040", "P0004", "")], "find_handoff_age_newer": SAME, "find_roster_close": SAME, "find_chain3": SAME, "find_off_as": SAME, "find_off_roster": SAME, "find_off_email_as": SAME,
           "find_relatives": SAME, "find_name_with_dose": SAME, "find_handoff": SAME_H, "find_off_handoff": SAME_H, "find_off_email_handoff": SAME_H,
           "find_app_handoff": SAME_H, "find_handoff_alias": SAME_H}
# old records no longer followed as signed off: only when their patient is on the list, from the day after their own removal
SO_GONE = {"find_app_two_old": ["P0004", "P0005"], "find_app_as": ["P0004"], "find_app_roster": ["P0004"], "find_app_handoff": ["P0004"], "find_app_both_between": [],
           "find_old_removed_today": [], "find_newer_app_roster": []}


def verdict(k, o):
    """What this change promises for one case."""
    lines = [f for f in o["flags"] if "newer record" in f]
    back = [f.split()[1] for f in o["flags"] if f.startswith("re-entered:")]
    asked = [(q["pid"], q["evidence"]) for q in o["q"]]
    read = [f for f in o["flags"] if f.startswith("read as ")]
    if [re.match(r"read as (P\d+) .* old record (P\d+)(?:; its (\w+) handoff)?", f).groups("") for f in read] != READ_AS.get(k, []) \
            or any(checks_R.text_fails(f, k) for f in read) or (k == "find_handoff_alias" and o["read_as"]) or o["gone"] != SO_GONE.get(k, o["gone"]):
        return False
    if k == "find_old_removed_today" and "new on today's AS list, added (P0009)" not in o["flags"]:   # before: the row was dropped
        return False
    if len(CASES[k]) == 3:
        on, came, asks = CASES[k][2]
        return o["census"] == ["P0001"] + on and sorted(set(back)) == came and asked == asks \
            and not (on and any(f.startswith("signed off: ") for f in o["flags"]) and k.startswith("find_") and k != "find_old_removed_today") \
            and o["closed"] == ([] if on != ["P0040"] else ["P0009"] if k.startswith("find_") else ["P0004"])   # the stay a new pid closes
    if k in ("keep_roster_one_word_name", "keep_roster_ends_closed"):
        return "P0004" in o["census"]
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
for k in ("email_superseded", "email_same_mrn", "email_newer_app_removed", "find_as_row", "find_app_both_back", "find_newer_app_back",
          "keep_app_off_as", "keep_readmission", "find_relatives", "find_roster_close", "find_chain3", "find_handoff"):
    rr = run_match(I, "rerun_" + k, "new_" + k, **CASES[k][1])
    ok("c_rerun_" + k, all(rr[f] == NEW[k][f] for f in ("census", "flags", "q")), rr)

# a removed patient back new on the AS list under another spelling, which the re-run's roster uses too (review of PR 77)
AS2 = {"asl": [AK, as_pt("Mike Haddad Member", "800004", -1, "712")]}
TWO = {"plain": AS2, "roster": dict(AS2, roster=RO + "712 Mike Haddad Member CH\n")}
TWO["email"] = dict(TWO["roster"], email=FEVER)


def two_spellings(tree, tag):
    out = {"first": run_match(tree, tag + "first", st(gone(APP)), **AS2)}
    for k, kw in TWO.items():
        out[k] = run_match(tree, tag + k, tag + "first", **kw)
        out[k + "_next"] = run_match(tree, tag + k + "_next", tag + k, day=1, roster=RO)
    return out


def two_ok(o):
    return all(x["census"] == ["P0001", "P0040"] and x["closed"] == ["P0004"] and not x["q"]
               and (k.endswith("_next") or any(f.startswith("re-entered: P0040 ") for f in x["flags"])) for k, x in o.items())


TWO_NEW = two_spellings(I, "two_")
ok("c_two_spellings_rerun", two_ok(TWO_NEW), TWO_NEW)
# three days on one row: one flag per row name and day at most, never a question about it
OFF2 = dict(OFF_APP, name=LONG)
DAYS = {   # name -> (records, inputs by room, flags per day, questions per day)
    "roster_on": (st(gone(), new(name=LONG)), lambda r: {"roster": RO + r + " Mike Member CH\n"}, [1, 0, 0], [0, 0, 0]),   # then an alias
    "roster_off": (st(gone(), new(**OFF2)), lambda r: {"roster": RO + r + " Mike Member CH\n"}, [1, 1, 1], [1, 0, 0]),   # the re-add question, once
    "settled_tag": (st(gone(), new(**OFF2)), lambda r: {"wards": [ward("Mike Member", r, True)]}, [0, 0, 0], [0, 0, 0]),
    "handoff_on": (st(gone(), new(name=LONG)), lambda r: {"wards": [ward("Mike Member", r, True)]}, [1, 1, 1], [0, 0, 0]),
}
for k, (recs, kw, nf, nq) in DAYS.items():
    ds = []
    for n, room in enumerate(("712", "714", "716")):   # another room every day
        ds.append(run_match(I, "days_%s_%d" % (k, n), "days_%s_%d" % (k, n - 1) if n else recs, day=n, **kw(room)))
    ok("c_days_%s_flags" % k, [sum(f.startswith("read as ") for f in o["flags"]) for o in ds] == nf, [o["flags"] for o in ds])
    ok("c_days_%s_questions" % k, [len(o["q"]) for o in ds] == nq and {q["kind"] for o in ds for q in o["q"]} <= {"readd"}, [o["q"] for o in ds])
    if k == "settled_tag":
        ok("c_days_settled_line", all(any("P0009" in f and "settled, no question" in f for f in o["flags"]) for o in ds), [o["flags"] for o in ds])

# the day after an update email brought the newer record back: a roster line, a new AS row or a Cs ID row of the old spelling
run_match(I, "day0", st(gone(), new(name=LONG, **OFF)), email=FEVER)
for k, kw in (("roster", ROSTER), ("as", MIKE_AS), ("handoff", HANDOFF)):
    o = run_match(I, "day1_" + k, "day0", day=1, **kw)
    ok("c_next_day_" + k, o["census"] == ["P0001", "P0009"] and not o["q"], o)
o = run_match(I, "as_missing", st(gone(), new()), as_missing=True, **MIKE_AS)   # rooms only: yesterday's room reaches the live record
ok("c_as_missing_room", o["census"] == ["P0001", "P0009"] and o["rooms"]["P0009"] == "712", o)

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
    ("find_mrn", 'return self.newest(pid, mrn, name), "mrn"', 'return pid, "mrn"', "find_as_row"),
    ("find_name", 'return self.newest(pid, mrn, name), "name"', 'return pid, "name"', "find_roster"),
    ("find_close", "best = self.newest(best, mrn, name)", "pass", "find_roster_close"),
    ("find_closed_stay", 'rec.get("superseded_by") or mrn_differs(mrn', 'mrn_differs(mrn', "keep_roster_ends_closed"),
    ("find_other_mrn", ' or mrn_differs(mrn, rec.get("mrn")):\n            return pid', ':\n            return pid', "keep_as_namesake_other_mrn"),
    ("find_old_followed", "set(reg.p) - removed_today:", "():", "find_app_as"),
    ("find_old_matched_only", "for pid in set(reg.p) - removed_today:", "for pid in {m['old'] for m in reg.moved.values()} - removed_today:", "find_app_two_old"),
    ("find_old_followed_today", "set(reg.p) - removed_today:", "set(reg.p):", "find_old_removed_today"),
    ("find_old_closed_off_list", "for k, _ in reg.moved} & set(census)", "for k, _ in reg.moved}", "find_app_both_between"),
    ("find_app_same_day", "removal_date(rec) >= removal_date(old)", "removal_date(rec) > removal_date(old)", "find_app_both_same_day"),
    ("read_as_silent", 'if not (mv["new_name"] or mv["doc"]):', "if True:", "find_relatives"),
    ("read_as_beside_settled", 'if not any(f.startswith("not re-entered: %s removed', 'if True or not any(f.startswith("not re-entered: %s removed', "find_settled_tag"),
    ("read_as_own_alias", 'if mv["name"] in rec["aliases"] and mv["new_name"]:', 'if mv["name"] in rec["aliases"]:', "find_handoff_alias"),
    ("read_as_doc_always", 'if mv and name_sim(nm, reg.p[pid]["name"]) < 0.5:', "if mv:", "find_off_handoff_same"),
    ("read_as_closed_stay", "newer_record(reg.p, pid) or pid   # live", "pid   # live", "find_newer_app_back_named"),
    ("find_age_lost", "pid = old if old and age_fits(old) else None", "pid = None", "keep_handoff_age_old"),
    ("find_age_false_flag", "del reg.moved[key]", "pass", "keep_handoff_age_old"),
    ("find_age_old_unread", "pid = old if old and age_fits(old) else None", "pid = old", "keep_handoff_age_none"),
    ("read_as_unmasked", 'one_line(mask_doses("read as', 'one_line(("read as', "find_name_with_dose"),
    ("read_as_doc_silent", 'mv["doc"] = row.get("doc") or "ward"', "pass", "find_handoff_alias"),
    ("read_as_always", '"new_name": nn not in', '"new_name": True or nn not in', "find_as_row"),
    ("find_app_unstuck", "if app_removed(old) and not rec", "if False and not rec", "keep_app_off_roster"),
    ("find_app_live", 'app_removed(old) and not rec.get("active") and', "app_removed(old) and", "find_app_roster"),
    ("find_app_never", " and not (app_removed(rec) and removal_date(rec) >= removal_date(old)):", ":", "find_app_both_between"),
    ("find_app_date", " and removal_date(rec) >= removal_date(old)):", "):", "keep_app_removed_last_as"),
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
# a record the day's first run opened is off the list for the re-run: counted as newer, the re-run changes
a = '\n                and (recs.get(x.get("readmitted_from")) or {"superseded_by": k}).get("superseded_by") == k'
ok("m_snippet_once_rerun_record", SRC.count(a) == 1)
mt = os.path.join(W, "mut_rerun_record")
shutil.copytree(I, mt, ignore=shutil.ignore_patterns("__pycache__"))
open(os.path.join(mt, "match.py"), "w", encoding="utf-8").write(SRC.replace(a, ""))
ok("m_killed_rerun_record_two", not two_ok(two_spellings(mt, "mut_two_")))
ok("m_killed_rerun_record", run_match(mt, "mutrun_rerun_record", "new_find_newer_app_back", **MIKE_AS)["flags"] != NEW["find_newer_app_back"]["flags"])

# ======================================================================= D against the code before this change
ref = pinned_tree.BEFORE_NEWER_RECORD
OLD = pinned_tree.extract(_REPO, ref, os.path.join(W, "before_tree"))


def tree_outputs(d):
    return {os.path.relpath(os.path.join(r, f), d): open(os.path.join(r, f), "rb").read() for r, _, fs in os.walk(d) for f in fs}


if OLD:
    for k, v in CASES.items():
        if k.startswith("find_"):
            continue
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
ref = pinned_tree.BEFORE_FIND_NEWER
OLD = pinned_tree.extract(_REPO, ref, os.path.join(W, "before_find_tree"))
if OLD:
    for k, v in CASES.items():
        o = run_match(OLD, "oldfind_" + k, v[0], **v[1])
        if k.startswith("find_"):
            ok("d_%s_changed" % k, not verdict(k, o), o)
        else:
            ok("d_%s_find_byte_identical" % k, tree_outputs(o["dir"]) == tree_outputs(NEW[k]["dir"]))
    for k, o in two_spellings(OLD, "oldtwo_").items():
        ok("d_two_%s_byte_identical" % k, tree_outputs(o["dir"]) == tree_outputs(TWO_NEW[k]["dir"]))
else:
    print(pinned_tree.skip_note(ref, "d_find"))

print("NEWER RECORD TESTS OK")
