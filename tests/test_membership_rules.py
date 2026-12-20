#!/usr/bin/env python3
"""Membership rules of 16.12.2026 (Chris: sign-off and the AS newcomer), fictional data only.

Usage: test_membership_rules.py <toolkit idp/idp dir> <workdir>
Prints "CHECK <name> OK" per check; exit 1 on the first failure (MEM_ALL=1 lists every failure); "MEMBERSHIP RULES TESTS OK".

  1. sign-off by app removal: off the census and the ID list at once, followed off the list (cs_id_offlist, signed off)
  2. sign-off by plan text: "signed off" in the app plan removes on the NEXT run (a note of today waits); a negated or
     conditional phrase never removes; an update email sign-off line still removes nobody (14.12.2026)
  3. signed off is not gone: updated (offlist, in_hospital_seen) while any patient source carries them, with no day
     limit (an old handoff row keeps them); gone only after 2 counting runs absent from every source (settled [note]);
     the archive note waits until gone
  4. the Register: not read by match.py (spec only: the run consults it by hand when an admission does not add up)
  5. AS newcomer: a single once-only dose is no newcomer; once-only orders repeated within 48h are (yesterday's and
     today's lists together, or two orders today); the same order on two lists is not; a standing order is
  6. reappearance after sign-off (re-added in the app): a new admission (new pid), the earlier stay closed; a same-day
     re-run mints no second pid; a later service list naming the old pid resolves to the new one
  7. the Feed is not a membership source: a signed-off patient seen only in the Feed goes as absent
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
        if not os.environ.get("MEM_ALL"):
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
            "synth": {"_room": room, "_group": "7th floor", "_fellow": "CH", "_tags": [], "one_liner": "60M",
                      "id_plan": ["Stop Cefe after 7 days"]}}


def order(drug, start, once=False, no=""):
    return {"drug": drug, "desc": drug.upper() + (" ONCE" if once else " Q8H"), "freq": "x1" if once else "q8h",
            "valid_from": iso(start), "once": once, "order_no": no}


def as_pt(name, mrn, room, orders):
    once_only = all(o["once"] for o in orders)
    return {"mrn": mrn, "name": name, "room": room, "group": "7th floor", "age": "60", "flags": [], "once_only": once_only,
            "drugs": sorted({o["drug"] for o in orders}), "standing_drugs": sorted({o["drug"] for o in orders if not o["once"]}),
            "orders": orders}


def ward(name, room, text, doc="floors", consult=False, mrn=None):
    return {"doc": doc, "section": "", "room": room, "name": name, "doa": None, "cells": {"SYNTHESIS": text},
            "text": "SYNTHESIS: " + text, "dated_lines": [], "id_consult": consult, "uc_id": False, "consults": [], "active": [], "mrn": mrn}


SVC_FILL = [{"name": "Filler %s Person" % c, "mrn": "96000%d" % i} for i, c in enumerate("ABC")]


def svc(day, removed=(), patients=(), fill=True):
    return {"last_edit_at": at(day, 16), "patients": list(patients) + (SVC_FILL if fill else []), "removed": list(removed)}


def wst(**rows):
    base = dict(floors=60, icu=20, cardio=15, neuro=10, peds=12)
    base.update(rows)
    return {k: ({"status": "read", "rows": v} if v is not None else {"status": "missing"}) for k, v in base.items()}


HIST = {"floors": [60] * 3, "icu": [20] * 3, "cardio": [15] * 3, "neuro": [10] * 3, "peds": [12] * 3}
AK = as_pt("Alpha Keeper", "900001", "701", [order("Mero", -5)])
SO_NAME = "Sierra Oscar"     # P0003: the patient signed off in the tests
P0 = lambda: {"P0001": rec("Alpha Keeper", "900001", "701"), "P0003": rec(SO_NAME, "900003", "703"),
              "P0005": rec("Nora Kettle", "800005", "705")}
RO = "701 Alpha Keeper CH\n705 Nora Kettle CH\n"
RO_SO = RO + "703 Sierra Oscar CH\n"


def fill(day):
    return [ward("Alpha Keeper", "701", "(%s) ok" % dm(day)), ward("Nora Kettle", "705", "(%s) ok" % dm(day))]


def run_match(tag, state, day, roster=RO_SO, wards=None, asl=None, yday=None, today_svc=None, svcs=(), email="", ws="default",
              extra_state=None, edits=None, extra_files=None, no_yday=False):
    d = os.path.join(W, tag)
    os.makedirs(d)
    if isinstance(state, str):
        st = J(os.path.join(W, state, "o", "state_matched.json"))
    elif "patients" in state:   # a whole state (finalize's state_new.json)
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
    for k, v in (extra_files or {}).items():
        J(os.path.join(d, k), v)
    ex = []
    if roster is not None:
        open(os.path.join(d, "roster.txt"), "w").write(roster)
        ex += ["--roster", os.path.join(d, "roster.txt")]
    open(os.path.join(d, "email.txt"), "w").write(email)
    J(os.path.join(d, "svc.json"), today_svc or svc(day - 1))
    if ws is not None:
        J(os.path.join(d, "wst.json"), wst() if ws == "default" else ws)
        ex += ["--ward-stats", os.path.join(d, "wst.json")]
    if svcs:
        for i, o in enumerate(svcs):
            J(os.path.join(d, "sl%d.json" % i), o)
        ex += ["--service-lists"] + [os.path.join(d, "sl%d.json" % i) for i in range(len(svcs))]
    if edits is not None:
        J(os.path.join(d, "edits.json"), edits)
        ex += ["--edits", os.path.join(d, "edits.json")]
    open(os.path.join(d, "args.json"), "w").write(json.dumps([arg(day)] + ex))
    return _match(tag, d, day, ex, no_yday)


def _match(tag, d, day, ex, no_yday=False):
    r = subprocess.run([PY, os.path.join(I, "match.py"), os.path.join(d, "state.json"), os.path.join(d, "as.json"),
                        os.path.join(d, "wards.json"), os.path.join(d, "ams.json"), os.path.join(d, "o"), "--date", arg(day),
                        *([] if no_yday else ["--as-yday", os.path.join(d, "as_yday.json")]), "--allow-orphans",
                        "--update-text", os.path.join(d, "email.txt"), os.path.join(d, "svc.json"), *ex], capture_output=True, text=True)
    ok("runs_" + tag, r.returncode == 0, r.stdout + r.stderr)
    return out(tag)


def out(tag):
    o = os.path.join(W, tag, "o")
    qp = os.path.join(o, "membership_q.json")
    c = J(os.path.join(o, "census.json"))
    return {"census": sorted(p["pid"] for p in c["patients"]), "pats": {p["pid"]: p for p in c["patients"]},
            "off": {x["pid"]: x for x in c.get("cs_id_offlist") or []}, "single": c.get("single_dose") or [],
            "q": J(qp) if os.path.exists(qp) else [], "flags": open(os.path.join(o, "flags.txt")).read().splitlines(),
            "state": J(os.path.join(o, "state_matched.json")), "packets": open(os.path.join(o, "packets.txt")).read()}


def rerun(tag, day):
    d, d2 = os.path.join(W, tag), os.path.join(W, tag + "_rerun")
    shutil.copytree(d, d2)
    shutil.rmtree(os.path.join(d2, "o"))
    J(os.path.join(d2, "state.json"), J(os.path.join(d, "o", "state_matched.json")))
    ex = [x.replace(d, d2) for x in json.load(open(os.path.join(d2, "args.json")))[1:]]
    return _match(tag + "_rerun", d2, day, ex)


def same_result(a, b):
    def st(o):
        s = json.loads(json.dumps(o["state"]))
        for r in s["patients"].values():
            r.pop("run_prev", None)
        return s
    return a["census"] == b["census"] and a["flags"] == b["flags"] and a["q"] == b["q"] and a["off"] == b["off"] and st(a) == st(b)


def has(o, start):
    return [f for f in o["flags"] if f.startswith(start)]


S_HIST = {"absent_slots": dict(HIST)}
REM0 = {"pid": "P0003", "name": SO_NAME, "mrn": "900003", "removed_at": at(0, 10)}
SO_AS = as_pt(SO_NAME, "900003", "703", [order("Cefe", -6)])

# ---------------------------------------------------------------- 1. sign-off by app removal
a1 = run_match("app_rm", P0(), 1, roster=RO, asl=[AK, SO_AS], yday={"list_date": iso(0), "patients": [AK, SO_AS]},
               today_svc=svc(0, removed=[REM0]), extra_state=S_HIST)
st3 = a1["state"]["patients"]["P0003"]
ok("app_rm_off_census", "P0003" not in a1["census"] and match.app_removed(st3) and st3.get("signed_off") == iso(0), (a1["census"], st3))
ok("app_rm_offlist_signed_off", a1["off"].get("P0003", {}).get("doc") == "signed off" and a1["off"]["P0003"]["sources"] == ["AS list"],
   a1["off"])
ok("app_rm_flag", has(a1, "signed off: P0003 removed in the app %s, still in AS list" % dm(0)), a1["flags"])
ok("app_rm_packet_final_plan", "=== OFFLIST P0003" in a1["packets"] and "the final ID plan only" in a1["packets"]
   and "--- final ID plan (last entry): Stop Cefe after 7 days" in a1["packets"], a1["packets"][-800:])
ok("app_rm_no_question", not [q for q in a1["q"] if q.get("pid") == "P0003"], a1["q"])
a2 = run_match("app_rm_d2", "app_rm", 2, roster=RO, asl=[AK, SO_AS], yday={"list_date": iso(1), "patients": [AK, SO_AS]})
ok("app_rm_d2_still_signed_off", "P0003" not in a2["census"] and a2["off"].get("P0003", {}).get("doc") == "signed off"
   and a2["state"]["patients"]["P0003"].get("in_hospital_seen") == iso(2), (a2["off"], a2["state"]["patients"]["P0003"]))
ok("app_rm_d2_rerun_same", same_result(a2, rerun("app_rm_d2", 2)))

# ---------------------------------------------------------------- 2. sign-off by plan text, next day
PLAN = lambda txt, day=1, hh=7: {"edits": [{"pid": "P0003", "kind": "plan", "at": at(day, hh), "fields": {"Plan": txt}}]}
p1 = run_match("plan_d1", P0(), 1, edits=PLAN("Signed off by ID. Complete 7 days Cefe."), extra_state=S_HIST)
ok("plan_same_day_waits", "P0003" in p1["census"] and not p1["state"]["patients"]["P0003"].get("archived")
   and has(p1, "signed off in the app plan %s: %s (P0003) leaves the ID list on the next run" % (dm(1), SO_NAME))
   and not [q for q in p1["q"] if q.get("kind") == "plan_note"], (p1["flags"], p1["q"]))
p2 = run_match("plan_d2", "plan_d1", 2, edits=PLAN("Signed off by ID. Complete 7 days Cefe."))
st = p2["state"]["patients"]["P0003"]
ok("plan_next_day_removes", "P0003" not in p2["census"] and match.app_removed(st)
   and st["archived_reason"] == "removed by a fellow in the app (plan note signed off %s)" % iso(1), st)
ok("plan_next_day_flag", has(p2, "removed: %s (P0003): removed by a fellow in the app (plan note signed off" % SO_NAME), p2["flags"])
ok("plan_next_day_offlist", p2["off"].get("P0003", {}).get("doc") == "signed off"
   and "app plan note (sign-off): Signed off by ID" in p2["packets"], p2["off"])
p3 = run_match("plan_d3", "plan_d2", 3, edits=PLAN("Signed off by ID. Complete 7 days Cefe."))
ok("plan_read_once", "P0003" not in p3["census"] and not has(p3, "removed: %s" % SO_NAME), p3["flags"])
# a note written the day before the run removes on that run (it is already the next day)
py = run_match("plan_yday", P0(), 2, edits=PLAN("Signed off, thanks", day=1, hh=14), extra_state=dict(S_HIST))
ok("plan_yesterday_removes_today", "P0003" not in py["census"] and match.app_removed(py["state"]["patients"]["P0003"]), py["flags"])
for k, txt in (("not", "Not signed off yet, continue Mero"), ("cond", "To be signed off if afebrile"),
               ("if", "if cultures negative, signed off"), ("never", "never signed off")):
    o = run_match("plan_neg_" + k, P0(), 2, edits=PLAN(txt), extra_state=dict(S_HIST))
    ok("plan_negated_%s_stays" % k, "P0003" in o["census"] and not match.app_removed(o["state"]["patients"]["P0003"]), o["flags"])
PHRASES = [("Signed off.", True), ("ID signed-off today", True), ("Abx stopped; signed off", True), ("16/12: signed off by ID", True),
           ("ID team has signed off", True), ("After review, signed off", True), ("Signed off, complete 7 days Cefe", True),
           ("Not for surgery. Signed off", True), ("We have now signed off", True), ("16/12 signed off", True),
           ("signed off, ID to re-engage if fever", True), ("ID signed off, will re-engage if fever", True),
           ("Signed off, call back if fever", True),
           ("Signed off 10/12, re-consulted 15/12 for new fever, following daily", False),
           ("Signed off 10/12. Re-consulted 15/12, following", False), ("ID signed off on 10/12 - now re-engaged", False),
           ("Was signed off but re-consulted", False), ("signed off: no", False), ("Signed off, back on Mero 15/12", False),
           ("Signed off, pending echo", False),
           ("signed out", False), ("Abx stopped; signed out", False), ("Signed off?", False), ("Signed off? check with team", False),
           ("signed off when afebrile", False), ("signed off after cultures", False), ("signed off pending echo", False),
           ("signed off once afebrile", False), ("signed off if stable", False), ("signed off until review", False),
           ("signed off awaiting MRI", False), ("Surgery signed off", False), ("Surgery has signed off", False),
           ("signed off by pharmacy", False), ("Signed off by surgery.", False), ("Nobody signed off", False),
           ("Not signed off yet", False), ("To be signed off", False), ("if cultures negative, signed off", False),
           ("sign off if afebrile", False), ("never signed off", False), ("Discharged home", False)]
REVIEW_PHRASES = [  # 101 probe phrases of the third review of PR 70 (16.12.2026): True = a sign-off
    ('following again', False),
    ('ID re-involved', False),
    ('Signed off yesterday, picked up again today', False),
    ('Signed off and discharged', True),
    ('ID signed off. Needs outpatient follow up', True),
    ('Signed off - recurrence of fever, ID back', False),
    ('Signed off 10/12. Re-opened 15/12', False),
    ('re-opened', False),
    ('Signed off previously', False),
    ('Signed off previously, now following for new bacteremia', False),
    ('Was signed off on 10/12; new consult 15/12 for line infection', False),
    ('Signed off 10/12. New consult today for UTI', False),
    ('Signed off 10/12. Consulted again 15/12', False),
    ('Signed off 10/12. Reconsulted 15/12', False),
    ('Signed off 10/12. Re consult 15/12', False),
    ('Signed off 10/12. Following again since 15/12', False),
    ('Signed off 10/12, team asked us to see again', False),
    ('Signed off 10/12; seen again today, resume follow-up', False),
    ('Signed off 10/12. Re-involved 15/12', False),
    ('Signed off 10/12. ID re-called 15/12', False),
    ('Signed off 10/12 -> re-referred 15/12', False),
    ('Signed off 10/12. Readmitted, ID consulted', False),
    ('Signed off 10/12. Back under ID', False),
    ('Signed off 10/12. Restarted following', False),
    ('Signed off earlier this week, still following cultures', False),
    ('ID had signed off last week but now re-consulted', False),
    ('Previously signed off. Now new consult', False),
    ('Signed off 10/12. Back to ID care', False),
    ('Signed off 10/12. Picked up again', False),
    ('Signed off 10/12. Taken back on', False),
    ('Signed off on 2/12 (previous admission)', False),
    ('Signed off from ID perspective', True),
    ('ID signed off', True),
    ('Signed off', True),
    ('signed-off', True),
    ('Signed off. Complete 7 days cefazolin then stop', True),
    ('Signed off, primary team to follow cultures', True),
    ('We signed off today', True),
    ('ID has signed off', True),
    ('12/12: signed off', True),
    ('Signed off ID', True),
    ('Signed off by ID', True),
    ('Signed off, will follow up in clinic', True),
    ('Signed off but will keep following cultures', False),
    ('Signed off but still following peripherally', False),
    ('Signed off; will continue to follow', False),
    ('Not yet signed off', False),
    ('Signed off? discuss with attending', False),
    ('Can be signed off tomorrow', False),
    ('Will sign off tomorrow', False),
    ('Likely signed off tomorrow', False),
    ('Probably signed off after MRI', False),
    ('Signed off tomorrow if afebrile', False),
    ('Signed off tomorrow', False),
    ('To be signed off tomorrow', False),
    ('Should be signed off soon', False),
    ('Signed off from surgery side, ID still following', False),
    ('Surgery signed off', False),
    ('Ortho signed off; ID continues', False),
    ('Primary team signed off', False),
    ('Cardiology signed off, ID following', False),
    ('Signed off by pharmacy', False),
    ('Nephrology has signed off', False),
    ('ID did not sign off', False),
    ("Haven't signed off yet", False),
    ("Hasn't been signed off", False),
    ('Plan to sign off', False),
    ('Considering signed off', False),
    ('Almost signed off', False),
    ('Signed off on hold', False),
    ('Signed off - reversed, still following', False),
    ('Signed off (wrong patient)', False),
    ('signed off in error', False),
    ('Ready to be signed off', False),
    ('Signed off from AMS, ID still following', False),
    ('Signed off from ID? No, continue', False),
    ('Was going to sign off but fever spiked; continue', False),
    ('Signed off 10/12, then fever and re-engaged 12/12', False),
    ('Recommend: signed off once cultures negative', False),
    ('Signed off, re-evaluate tomorrow', False),
    ('Signed off, follow up tomorrow', False),
    ('Signed off, will see again tomorrow', False),
    ('Signed off, f/u BCx', False),
    ('Signed off, but continue to monitor', False),
    ('Signed off, still ID following', False),
    ('Signed off 10/12, re-consulted 15/12, following', False),
    ('now re-engaged', False),
    ('Was signed off but re-consulted', False),
    ('signed off: no', False),
    ('signed off, ID to re-engage if fever', True),
    ('call back if fever. Signed off', True),
    ('16/12 signed off', True),
    ('Fellow signed off', True),
    ('Attending signed off', True),
    ('Dr X signed off', True),
    ('Signed off, d/c home', True),
    ('Signed off from ID standpoint', True),
    ('ID signed off after discussion with team', True),
    ('Signed off pending nothing', True),
    ('Signed off for now', True),
    ('ID consult signed off', True),
]
# follow-up and monitoring words cancel a sign-off in their sentence (coordinator 16.12.2026: "Signed off, f/u BCx" and
# "Signed off, but continue to monitor" are the plan note question, never a removal)
PHRASES += [("Signed off, continue monitoring", False), ("Signed off, continue to monitor CRP", False),
            ("Signed off, follow-up cultures", False), ("Signed off; f/u in ID clinic in 2 weeks", True),
            ("ID signed off. Needs outpatient follow up", True), ("Signed off. F/u BCx", True)]
# review phrases the detector reads against the probe's wish, all as a missed sign-off (the plan note question, the
# cheap direction): pinned here as read today, so a change shows up. The subject list is not widened (Fellow,
# Attending, Dr, after discussion, pending nothing), and an outpatient or clinic follow-up in the same sentence now
# cancels too ("Signed off, will follow up in clinic")
KNOWN_GAPS = {"Fellow signed off": False, "Attending signed off": False, "Dr X signed off": False,
              "ID signed off after discussion with team": False, "Signed off pending nothing": False,
              "Signed off, will follow up in clinic": False, "Signed off, will f/u as outpatient": False,
              "Signed off, outpatient follow-up with ID": False, "Signed off, followup PRN": False}
bad = [(t, w) for t, w in PHRASES + [x for x in REVIEW_PHRASES if x[0] not in KNOWN_GAPS] if match.plan_signed_off(t) is not w]
ok("plan_signed_off_phrases", not bad and len(REVIEW_PHRASES) == 101, bad)
gaps = [(t, w) for t, w in KNOWN_GAPS.items() if match.plan_signed_off(t) is not w]
ok("plan_signed_off_known_gaps_as_today", not gaps, gaps)
ok("plan_signed_off_from_id_perspective", match.plan_signed_off("Signed off from ID perspective")
   and not match.plan_signed_off("Signed off from surgery side"))
# a phrase that does not count is the plan note question, never a removal
for k, txt in (("surgery", "Surgery signed off"), ("pharmacy", "signed off by pharmacy"), ("question", "Signed off?"),
               ("out", "signed out")):
    o = run_match("plan_rejected_" + k, P0(), 2, edits=PLAN(txt), extra_state=dict(S_HIST))
    ok("plan_rejected_%s_is_question" % k, "P0003" in o["census"] and [q["kind"] for q in o["q"]] == ["plan_note"], (o["q"], o["flags"]))
# the record's LATEST plan edit decides: a later "Not signed off, continue" wins over an earlier "Signed off"
LATE = {"edits": [{"pid": "P0003", "kind": "plan", "at": at(1, 7), "fields": {"Plan": "Signed off."}},
                  {"pid": "P0003", "kind": "plan", "at": at(1, 12), "fields": {"Plan": "Not signed off, continue Mero"}}]}
o = run_match("plan_latest_wins", P0(), 2, edits=LATE, extra_state=dict(S_HIST))
ok("plan_latest_edit_wins", "P0003" in o["census"] and not match.app_removed(o["state"]["patients"]["P0003"]), o["flags"])
o = run_match("plan_latest_wins_rev", P0(), 2, edits={"edits": list(reversed(LATE["edits"]))}, extra_state=dict(S_HIST))
ok("plan_latest_edit_wins_any_order", "P0003" in o["census"], o["flags"])
o = run_match("plan_discharged_q", P0(), 2, edits=PLAN("Discharged home today."), extra_state=dict(S_HIST))
ok("plan_discharged_still_question", "P0003" in o["census"] and [q["kind"] for q in o["q"]] == ["plan_note"], o["q"])
o = run_match("email_signoff", P0(), 2, email="=== %sT07:00:00Z\nSierra Oscar signed off by ID\n" % iso(2), extra_state=dict(S_HIST))
ok("email_signoff_removes_nobody", "P0003" in o["census"] and not match.app_removed(o["state"]["patients"]["P0003"]), o["flags"])

# ---------------------------------------------------------------- 3. kept updated, no day limit, gone after 2 runs
OLD_ROW = ward(SO_NAME, "703", "(%s) admitted for cellulitis" % dm(-20), doc="icu")
prev, tag = "app_rm", None
for n in range(2, 9):   # 7 runs with only an old handoff row (20 days and more): still followed
    tag = "keep_d%d" % n
    o = run_match(tag, prev, n, roster=RO, wards=fill(n) + [OLD_ROW])
    prev = tag
ok("keep_no_day_limit", "P0003" not in o["census"] and o["off"].get("P0003", {}).get("sources") == ["icu handoff"]
   and not o["state"]["patients"]["P0003"].get("so_gone"), (o["off"], o["state"]["patients"]["P0003"]))
ok("keep_no_archive_note_while_signed_off", state_io.signed_off_open(o["state"]["patients"]["P0003"]))
g1 = run_match("gone_d9", prev, 9, roster=RO)
ok("gone_first_absent_run", g1["off"].get("P0003", {}).get("sources") == [] and (g1["state"].get("absent_runs") or {}).get("P0003") == [1, iso(9), iso(9)]
   and has(g1, "signed off, absent: P0003 absent from every patient source (1 of 2 counting runs)")
   and not has(g1, "possibly gone: P0003") and not [q for q in g1["q"] if q.get("pid") == "P0003"], (g1["off"], g1["flags"]))
g2 = run_match("gone_d10", "gone_d9", 10, roster=RO)
st = g2["state"]["patients"]["P0003"]
gq = [q for q in g2["q"] if q.get("kind") == "gone"]
ok("gone_second_run", "P0003" not in g2["off"] and st.get("so_gone") == iso(10) and not state_io.signed_off_open(st)
   and "P0003" not in (g2["state"].get("absent_runs") or {}), (g2["off"], st))
ok("gone_flag", has(g2, "gone: %s (P0003): signed off %s, absent 2 runs from every patient source (since %s)" % (SO_NAME, dm(0), dm(9))), g2["flags"])
item = runmod.membership_item(gq[0]) if gq else ""
ok("gone_item_text", item == "[note] Signed off, absent from every patient source (settled): 703 %s (MRN 900003): 2 runs since %s, "
                             "signed off %s" % (SO_NAME, dm(9), dm(0)), item)
ok("gone_item_settled_route", recon.run_item_route(item)[0] == "note" and not DOSE_RE.search(item), recon.run_item_route(item))
g3 = run_match("gone_d11", "gone_d10", 11, roster=RO, wards=fill(11) + [OLD_ROW])
ok("gone_frozen", "P0003" not in g3["off"] and "P0003" not in g3["census"] and not has(g3, "signed off"), (g3["off"], g3["flags"]))
# a paused source pauses the signed-off count too
gp = run_match("gone_paused", "gone_d9", 10, roster=RO, ws=wst(floors=10))
ok("gone_paused", "P0003" in gp["off"] and (gp["state"].get("absent_runs") or {}).get("P0003") == [1, iso(9), iso(9)]
   and has(gp, "absence count paused:"), (gp["state"].get("absent_runs"), gp["flags"]))
ok("gone_rerun_same", same_result(g2, rerun("gone_d10", 10)))

# ---------------------------------------------------------------- 4. the Register: spec only
ok("register_not_read_by_match", "reg_Register" not in open(os.path.join(I, "match.py")).read())

# ---------------------------------------------------------------- 5. AS newcomer: repeated within 48h
NEWP = lambda orders: as_pt("Quebec New", "910010", "710", orders)
Y0 = {"list_date": iso(1), "patients": [AK]}
def as_run(tag, today_orders, yday_extra=()):
    return run_match(tag, P0(), 2, roster=RO_SO, asl=[AK, NEWP(today_orders)],
                     yday={"list_date": iso(1), "patients": [AK] + list(yday_extra)}, extra_state=dict(S_HIST))
def added(o):
    return [p for p, x in o["pats"].items() if x["mrn"] == "910010"]
o = as_run("as_single", [order("Cefazolin", 2, once=True, no="A1")])
ok("as_single_dose_not_new", not added(o) and any("Quebec New" in x for x in o["single"]), (o["census"], o["single"]))
o = as_run("as_two_lists", [order("Ceftriaxone", 2, once=True, no="B2")], [NEWP([order("Ceftriaxone", 1, once=True, no="B1")])])
ok("as_repeated_two_lists_new", len(added(o)) == 1 and has(o, "new on today's AS list, added (%s)" % added(o)[0])
   and has(o, "AS once-only orders repeated within 48h: %s" % added(o)[0]) and o["pats"][added(o)[0]]["new"] is True, (o["flags"], o["census"]))
o = as_run("as_two_today", [order("Vanco", 2, once=True, no="C1"), order("Vanco", 2, once=True, no="C2")])
ok("as_same_day_two_orders_not_new", not added(o), o["census"])   # a pre-op dose and an intra-op redose: one dose event
o = as_run("as_two_today_two_dates", [order("Vanco", 1, once=True, no="C1"), order("Vanco", 2, once=True, no="C2")])
ok("as_two_orders_today_two_dates_new", len(added(o)) == 1, o["census"])
o = as_run("as_two_days_apart", [order("Ceftriaxone", 2, once=True, no="I2")], [NEWP([order("Ceftriaxone", 0, once=True, no="I1")])])
ok("as_two_days_apart_new", len(added(o)) == 1, o["census"])
# the window, exactly: 0 days (same date) no, 1 yes, 2 yes, 3 no
two = lambda gap: NEWP([order("X", 5, once=True, no="1"), order("X", 5 + gap, once=True, no="2")])
ok("as_repeat_window_boundaries", [match.as_repeated(two(g)) for g in (0, 1, 2, 3)] == [False, True, True, False],
   [match.as_repeated(two(g)) for g in (0, 1, 2, 3)])
ok("as_malformed_start_not_a_date", not match.as_repeated(NEWP([order("X", 5, once=True, no="1"), dict(order("X", 6, once=True, no="2"), valid_from=iso(6) + "junk")]))
   and not match.as_repeated(NEWP([order("X", 5, once=True, no="1"), dict(order("X", 6, once=True, no="2"), valid_from="2026-13-45")]))
   and not match.as_repeated(NEWP([order("X", 5, once=True, no="1"), dict(order("X", 6, once=True, no="2"), valid_from="12/09/2026")])))
# no in/as_yday.json: yesterday's orders come from the state's AS snapshot; an old snapshot without orders still loads
SNAP = lambda orders: {"as_snapshot": dict({"list_date": iso(1), "patients": [dict(AK), dict(NEWP(orders), **({} if orders else {"orders": None}))]}),
                       "absent_slots": dict(HIST)}
o = run_match("as_snapshot_orders", P0(), 2, roster=RO_SO, asl=[AK, NEWP([order("Ceftriaxone", 2, once=True, no="J2")])], no_yday=True,
              extra_state=SNAP([order("Ceftriaxone", 1, once=True, no="J1")]))
ok("as_repeat_from_state_snapshot", len(added(o)) == 1, (o["flags"], o["census"]))
old_snap = {"as_snapshot": {"list_date": iso(1), "patients": [{k: v for k, v in NEWP([order("Ceftriaxone", 1, once=True)]).items() if k != "orders"}]},
            "absent_slots": dict(HIST)}
o = run_match("as_snapshot_old", P0(), 2, roster=RO_SO, asl=[AK, NEWP([order("Ceftriaxone", 2, once=True, no="K2")])], no_yday=True, extra_state=old_snap)
ok("as_old_snapshot_without_orders_loads", not added(o) and any("Quebec New" in x for x in o["single"]), (o["census"], o["single"]))
o = as_run("as_same_order", [order("Ceftriaxone", 1, once=True, no="D1")], [NEWP([order("Ceftriaxone", 1, once=True, no="D1")])])
ok("as_same_order_twice_not_new", not added(o), o["census"])
o = as_run("as_far_apart", [order("Ceftriaxone", 2, once=True, no="E2")], [NEWP([order("Ceftriaxone", -1, once=True, no="E1")])])
ok("as_three_days_apart_not_new", not added(o), o["census"])
o = as_run("as_two_drugs", [order("Cefazolin", 2, once=True, no="F2")], [NEWP([order("Ceftriaxone", 1, once=True, no="F1")])])
ok("as_two_drugs_once_each_not_new", not added(o), o["census"])
o = as_run("as_standing", [order("Mero", 2)])
ok("as_standing_new", len(added(o)) == 1, o["census"])
ok("as_repeated_unit", match.as_repeated(NEWP([order("X", 2, once=True, no="1"), order("X", 3, once=True, no="2")]))
   and not match.as_repeated(NEWP([order("X", 2, once=True, no="1"), order("X", 2, once=True, no="2")]))
   and not match.as_repeated(NEWP([order("X", 2, once=True, no="1")]))
   and not match.as_repeated(NEWP([order("X", 2, once=True, no="1"), dict(order("X", 2, once=True, no="2"), valid_from="")])))
# once-only orders given day after day: added once, never "added" again on the next days (no daily (new))
prev_d = "as_two_lists"
for n in (3, 4):
    o = run_match("as_daily_d%d" % n, prev_d, n, roster=RO_SO, asl=[AK, NEWP([order("Ceftriaxone", n, once=True, no="B%d" % n)])],
                  yday={"list_date": iso(n - 1), "patients": [AK, NEWP([order("Ceftriaxone", n - 1, once=True, no="B%d" % (n - 1))])]})
    prev_d = "as_daily_d%d" % n
    np_ = added(o)
    ok("as_daily_once_only_not_added_again_d%d" % n, len(np_) == 1 and not has(o, "new on today's AS list, added")
       and not has(o, "AS once-only orders repeated") and o["pats"][np_[0]]["new"] is False, (o["flags"], o["census"]))
# a patient removed in the app with once-only orders repeated day after day: back as a new admission the first day, no
# question, and kept on the next days (Chris 20.12.2026; before: one re-add question per removal)
prev_r, asked, back = "app_rm", [], []
for n in (2, 3, 4):
    o = run_match("as_removed_daily_d%d" % n, prev_r, n, roster=RO,
                  asl=[AK, as_pt(SO_NAME, "900003", "703", [order("Vanco", n, once=True, no="H%d" % n)])],
                  yday={"list_date": iso(n - 1), "patients": [AK, as_pt(SO_NAME, "900003", "703", [order("Vanco", n - 1, once=True, no="H%d" % (n - 1))])]})
    prev_r = "as_removed_daily_d%d" % n
    asked.append([q for q in o["q"]])
    back.append([p for p in o["census"] if o["state"]["patients"][p].get("readmitted_from") == "P0003"])
ok("as_removed_daily_back_once_no_question", asked == [[], [], []] and "P0003" not in o["census"] and len(back[0]) == 1
   and back == [back[0]] * 3, (asked, back))
# a record removed and already archived (archive note sent) before this rule: frozen, never signed off again
ARC = dict(P0(), P0003=dict(rec(SO_NAME, "900003", "703", active=False), archived=iso(-10), removed_at=at(-10),
                            archived_reason="removed by a fellow in the service list (%s)" % iso(-10), archive_note_sent=iso(-9)))
o = run_match("archived_old", ARC, 1, roster=RO, wards=fill(1) + [OLD_ROW], extra_state=dict(S_HIST))
ok("archived_removal_not_signed_off", "P0003" not in o["off"] and not has(o, "signed off") and not o["state"]["patients"]["P0003"].get("signed_off"),
   (o["off"], o["flags"]))

# a patient removed in the app: repeated orders new on the list are a new admission, no question (Chris 20.12.2026)
o = run_match("as_removed_repeat", "app_rm", 2, roster=RO, asl=[AK, as_pt(SO_NAME, "900003", "703", [order("Vanco", 2, once=True, no="G2")])],
              yday={"list_date": iso(1), "patients": [AK, as_pt(SO_NAME, "900003", "703", [order("Vanco", 1, once=True, no="G1")])]})
ok("as_removed_repeat_back_new_admission", "P0003" not in o["census"] and not o["q"]
   and has(o, "re-entered: %s back on the AS list after removal in the app" % o["state"]["patients"]["P0003"].get("superseded_by")), (o["q"], o["flags"]))

# ---------------------------------------------------------------- 6. reappearance after sign-off: a new admission
READD = {"pid": "P0003", "name": SO_NAME, "mrn": "900003", "updated_at": at(1, 15)}
r1 = run_match("readd", "app_rm", 2, roster=RO, today_svc=svc(1, patients=[READD]))
new = [p for p in r1["census"] if p not in ("P0001", "P0005")]
old = r1["state"]["patients"]["P0003"]
ok("readd_new_pid", len(new) == 1 and new[0] != "P0003" and r1["state"]["patients"][new[0]].get("readmitted_from") == "P0003"
   and old.get("superseded_by") == new[0] and old.get("so_gone") and "P0003" not in r1["off"], (r1["census"], old))
ok("readd_flag", has(r1, "re-entered: %s re-added in the app (service list %s): a new admission after sign-off (earlier stay P0003, signed off %s)"
                     % (new[0] if new else "?", iso(1), dm(0))), r1["flags"])
ok("readd_packet_history_only", "--- NEW ADMISSION after sign-off: earlier stay P0003" in r1["packets"], r1["packets"][:600])
ok("readd_old_closed", not match.app_removed(old) and not state_io.signed_off_open(old), old)
ok("readd_rerun_same", same_result(r1, rerun("readd", 2)))
r2 = run_match("readd_d3", "readd", 3, roster=RO + "703 Sierra Oscar CH\n", today_svc=svc(2, patients=[READD]),
               asl=[AK, SO_AS], yday={"list_date": iso(2), "patients": [AK, SO_AS]})
ok("readd_next_day_one_record", new and new[0] in r2["census"] and "P0003" not in r2["census"]
   and not any("fits more than one record" in json.dumps(q) for q in r2["q"]) and r2["state"]["next_pid"] == r1["state"]["next_pid"],
   (r2["census"], r2["q"]))

# ---------------------------------------------------------------- 7. the Feed is not a membership source
feed = {"Feed Patients": [["pid", "Name", "Status"], ["P0003", SO_NAME, "Off service"]]}
f1 = run_match("feed_d9", prev, 9, roster=RO, extra_files={"feed_patients.json": feed})
f2 = run_match("feed_d10", "feed_d9", 10, roster=RO, extra_files={"feed_patients.json": feed})
ok("feed_not_a_source", f2["state"]["patients"]["P0003"].get("so_gone") == iso(10) and "P0003" not in f2["off"], f2["off"])
ok("feed_no_match_input", "--feed" not in open(os.path.join(I, "match.py")).read() and "feed_now" not in open(os.path.join(I, "match.py")).read())

# ---------------------------------------------------------------- 8. finalize, the Feed, review follow-ups
import idp11  # noqa: E402
def finalize(tag, day, synth_pids, mutate=None):
    """state_io finalize on the run `tag` (its state_matched, census and AS list), as the real run does; returns
    (state_new, archive notes text). `mutate(state)` edits the matched state first (a fixture shortcut)."""
    d = os.path.join(W, tag)
    st = J(os.path.join(d, "o", "state_matched.json"))
    if mutate:
        mutate(st)
    J(os.path.join(d, "o", "state_fin_in.json"), st)
    entries = {p: {"name": st["patients"][p]["name"], "one_liner": "60M", "issues": [], "abx_other": [], "pendings": [], "micro": [],
                   "updates": [], "id_plan": ["Continue Mero"]} for p in synth_pids}
    open(os.path.join(d, "synth_fin.py"), "w").write("SYNTH = %r\nSIGNED_OFF = {}\nOBSERVATIONS = []\n" % entries)
    r = subprocess.run([PY, os.path.join(I, "state_io.py"), "finalize", os.path.join(d, "o", "state_fin_in.json"), os.path.join(d, "synth_fin.py"),
                        os.path.join(d, "o", "census.json"), os.path.join(d, "as.json"), iso(day), os.path.join(d, "o", "state_new.json")],
                       capture_output=True, text=True)
    ok("finalize_runs_" + tag, r.returncode == 0, r.stdout + r.stderr)
    return J(os.path.join(d, "o", "state_new.json")), open(os.path.join(d, "o", "archive_notes.txt")).read()

ONCE_P = as_pt("Romeo Once", "910020", "720", [order("Cefazolin", 1, once=True, no="L1")])
f1 = run_match("fin_d1", P0(), 1, roster=RO, asl=[AK, SO_AS, ONCE_P], yday={"list_date": iso(0), "patients": [AK, SO_AS]},
               today_svc=svc(0, removed=[REM0]), extra_state=S_HIST)
def old_and_listed(st):
    st["patients"]["P0003"]["last_seen"] = iso(-40)     # older than the purge window
    st["patients"]["P0001"]["signed_off"] = iso(-5)     # on the census again: finalize clears it
sn, notes = finalize("fin_d1", 1, ["P0001", "P0005"], old_and_listed)
r3 = sn["patients"].get("P0003") or {}
ok("finalize_holds_archive_note_while_signed_off", "P0003" in sn["patients"] and "ARCHIVE" not in notes and not r3.get("archive_note_sent"), notes)
ok("finalize_never_purges_signed_off", "P0003" in sn["patients"], sorted(sn["patients"]))
ok("finalize_keeps_final_id_plan", r3.get("synth", {}).get("id_plan") == ["Stop Cefe after 7 days"], r3.get("synth"))
ok("finalize_clears_signed_off_on_census", "signed_off" not in sn["patients"]["P0001"], sn["patients"]["P0001"])
SN = {q["mrn"]: q for q in (sn.get("as_snapshot") or {}).get("patients") or []}
ok("finalize_snapshot_keeps_once_only_orders", SN.get("910020", {}).get("orders") == [{"drug": "Cefazolin", "once": True, "valid_from": iso(1), "order_no": "L1"}]
   and SN.get("900001", {}).get("orders") == [], SN)
f2 = run_match("fin_d2", dict(sn, date=iso(1)), 2, roster=RO, asl=[AK, SO_AS], yday={"list_date": iso(1), "patients": [AK, SO_AS]})
ok("finalize_chain_day2_final_plan", "P0003" in f2["off"] and "--- final ID plan (last entry): Stop Cefe after 7 days" in f2["packets"], f2["packets"][-600:])
# the real Feed build: a signed-off record keeps its Feed Patients row, Off service, never removed and re-added
cen = J(os.path.join(W, "fin_d2", "o", "census.json"))
rows = idp11.build(f2["state"], cen, None, None, iso(2))
fp = {r[0]: r for r in rows["Feed Patients"]}
hdr = idp11.TABS["Feed Patients"][0]
ok("feed_row_signed_off_off_service", "P0003" in fp and str(fp["P0003"][hdr.index("Status")]).startswith("Off service"),
   {k: v[hdr.index("Status")] for k, v in fp.items()})
gone_rows = {r[0]: r for r in idp11.build(J(os.path.join(W, "gone_d10", "o", "state_matched.json")), J(os.path.join(W, "gone_d10", "o", "census.json")),
                                          None, None, iso(10))["Feed Patients"]}
ok("feed_row_gone_not_kept_by_signed_off", "P0003" not in gone_rows or not str(gone_rows["P0003"][hdr.index("Status")]).startswith("Active"), list(gone_rows))

# the absence count of a census patient is not carried into the signed-off count on the removal day
c1 = run_match("reset_d1", P0(), 1, roster=RO, extra_state=dict(S_HIST))
ok("reset_d1_counted", (c1["state"].get("absent_runs") or {}).get("P0003", [0])[0] == 1, c1["state"].get("absent_runs"))
c2 = run_match("reset_d2", "reset_d1", 2, roster=RO, today_svc=svc(1, removed=[dict(REM0, removed_at=at(1, 10))]))
ok("reset_on_removal_day", "P0003" not in (c2["state"].get("absent_runs") or {}) and "P0003" in c2["off"], c2["state"].get("absent_runs"))
c3 = run_match("reset_d3", "reset_d2", 3, roster=RO)
ok("reset_counts_afresh", (c3["state"].get("absent_runs") or {}).get("P0003") == [1, iso(3), iso(3)] and "P0003" in c3["off"]
   and not [q for q in c3["q"] if q.get("kind") == "gone"], (c3["state"].get("absent_runs"), c3["q"]))

# a record removed in the app on an earlier run (not archived yet, never signed off) and carried by no source: frozen
QUIET = dict(P0(), P0003=dict(rec(SO_NAME, "900003", "703", active=False), archived=iso(-3), removed_at=at(-3),
                              archived_reason="removed by a fellow in the service list (%s)" % iso(-3)))
o = run_match("quiet_old_removal", QUIET, 1, roster=RO, extra_state=dict(S_HIST))
ok("old_removal_without_source_stays_frozen", "P0003" not in o["off"] and not o["state"]["patients"]["P0003"].get("signed_off")
   and "P0003" not in (o["state"].get("absent_runs") or {}), (o["off"], o["flags"]))

# two plan edits with the same time: the later one in the file decides
SAME = lambda first, second: {"edits": [{"pid": "P0003", "kind": "plan", "at": at(1, 9), "fields": {"Plan": first}},
                                        {"pid": "P0003", "kind": "plan", "at": at(1, 9), "fields": {"Plan": second}}]}
o = run_match("plan_same_time_a", P0(), 2, edits=SAME("Signed off.", "Not signed off, continue Mero"), extra_state=dict(S_HIST))
o2 = run_match("plan_same_time_b", P0(), 2, edits=SAME("Not signed off, continue Mero", "Signed off."), extra_state=dict(S_HIST))
ok("plan_same_time_later_in_file_decides", "P0003" in o["census"] and "P0003" not in o2["census"] and match.app_removed(o2["state"]["patients"]["P0003"]),
   (o["census"], o2["census"]))
# a plan edit dated in the future is read as no edit: it neither removes nor hides an earlier sign-off
o = run_match("plan_future_only", P0(), 2, edits={"edits": [{"pid": "P0003", "kind": "plan", "at": at(6, 9), "fields": {"Plan": "Signed off."}}]},
              extra_state=dict(S_HIST))
ok("plan_future_dated_no_removal", "P0003" in o["census"] and not match.app_removed(o["state"]["patients"]["P0003"]), o["flags"])
o = run_match("plan_future_after", P0(), 2, edits={"edits": [{"pid": "P0003", "kind": "plan", "at": at(1, 9), "fields": {"Plan": "Signed off."}},
                                                         {"pid": "P0003", "kind": "plan", "at": at(6, 9), "fields": {"Plan": "Not signed off"}}]},
              extra_state=dict(S_HIST))
ok("plan_future_dated_does_not_win", "P0003" not in o["census"] and match.app_removed(o["state"]["patients"]["P0003"]), o["flags"])
NEWPID = r1["state"]["patients"]["P0003"]["superseded_by"]
# an undated final note under the closed pid after a readmission is the new record's (a [note], nobody removed)
o = run_match("undated_old_pid", "readd", 3, roster=RO + "703 Sierra Oscar CH\n", today_svc=svc(2, patients=[READD]),
              edits={"edits": [{"pid": "P0003", "kind": "plan", "fields": {"Plan": "Final note on leaving the ID list: cured"}}]})
nt = " ".join(q.get("text") or "" for q in o["q"] if q.get("kind") == "note")
ok("undated_final_note_follows_chain", NEWPID in o["census"] and "an app final note with no usable time (%s)" % NEWPID in nt, (o["q"], o["census"]))
# the gone day: after finalize the record is gone (archive note sent today), not signed off any more, and its Feed row
# stays Off service through the archive note branch
gsn, gnotes = finalize("gone_d10", 10, [p for p in J(os.path.join(W, "gone_d10", "o", "census.json"))["patients"] and
                                        [x["pid"] for x in J(os.path.join(W, "gone_d10", "o", "census.json"))["patients"]]])
g3r = gsn["patients"]["P0003"]
grows = {r[0]: r for r in idp11.build(gsn, J(os.path.join(W, "gone_d10", "o", "census.json")), None, None, iso(10))["Feed Patients"]}
ok("feed_row_gone_day_off_service", g3r.get("so_gone") == iso(10) and not state_io.signed_off_open(g3r) and g3r.get("archive_note_sent") == iso(10)
   and "ARCHIVE" in gnotes and "P0003" in grows and str(grows["P0003"][hdr.index("Status")]).startswith("Off service"),
   (g3r.get("archive_note_sent"), {k: v[hdr.index("Status")] for k, v in grows.items()}))

# a record already in the Register is frozen, never signed off again
REG = dict(P0(), P0003=dict(rec(SO_NAME, "900003", "703", active=False), archived=iso(-10), removed_at=at(-10),
                            archived_reason="removed by a fellow in the service list (%s)" % iso(-10), registered=True))
o = run_match("registered_old", REG, 1, roster=RO, wards=fill(1) + [OLD_ROW], extra_state=dict(S_HIST))
ok("registered_removal_not_signed_off", "P0003" not in o["off"] and not o["state"]["patients"]["P0003"].get("signed_off"), (o["off"], o["flags"]))

# svc_resolve: a record closed by a readmission (same MRN and name as its successor) is no record of its own:
# by MRN, by name and by its old pid the entry names the new record
SUP = {"P0003": dict(rec(SO_NAME, "900003"), active=False, superseded_by="P0041"), "P0041": dict(rec(SO_NAME, "900003"), readmitted_from="P0003")}
ok("svc_resolve_skips_superseded", match.svc_resolve({"mrn": "900003"}, SUP) == ("one", "P0041")
   and match.svc_resolve({"name": SO_NAME}, SUP) == ("one", "P0041") and match.svc_resolve({"pid": "P0003"}, SUP) == ("one", "P0041"),
   [match.svc_resolve(q, SUP) for q in ({"mrn": "900003"}, {"name": SO_NAME}, {"pid": "P0003"})])

# a plan sign-off written under the closed pid after a readmission follows superseded_by to the new record
NEWPID = r1["state"]["patients"]["P0003"]["superseded_by"]
o = run_match("plan_old_pid", "readd", 3, roster=RO + "703 Sierra Oscar CH\n", today_svc=svc(2, patients=[READD]),
              edits={"edits": [{"pid": "P0003", "kind": "plan", "at": at(2, 15), "fields": {"Plan": "Signed off."}}]})
ok("plan_note_old_pid_follows_chain", NEWPID not in o["census"] and match.app_removed(o["state"]["patients"][NEWPID])
   and "plan note signed off" in o["state"]["patients"][NEWPID]["archived_reason"], (o["census"], o["flags"]))

if FAILED:
    print("MEMBERSHIP RULES TESTS FAILED: %s" % ", ".join(FAILED))
    sys.exit(1)
print("MEMBERSHIP RULES TESTS OK")
