#!/usr/bin/env python3
"""Leaving the ID list for good (Chris 10.12.2026), fictional data only; dates are relative to the run date.

Usage: test_membership.py <toolkit idp/idp dir> <workdir> <day-1 run dir> <day-2 run dir> [<stage dir of test_stages.py>]
Prints "CHECK <name> OK" per check; exit 1 on the first failure; "MEMBERSHIP TESTS OK" at the end.

  a. a removed patient returns only on an event dated after the removal: a handoff row's own DOA, a dated ID consult
     line, an update email, a standing AS order for a new drug started after the removal; a same-stay or undated
     Cs ID / UC ID tag, a recent night note in the row or a renewed running drug never brings them back (off-list line,
     one [membership] question per removal); removals read from every service list file since the last run and from
     app 'Final note on leaving the ID list' edits; a discharged line in an update email removes
  b. absent from every source on 2 complete runs in a row = dropped (state counter, no double count on a re-run,
     incomplete runs neither count nor reset, any source resets)
  d. id_list keeps (new) on a re-entered patient; parse_wards reads glued tags ('Cs IDCs Plastic') and the glued tag
     with a same-stay DOA does not re-enter; run.py turns out/membership_q.json into [membership] run items
  p. run.py prep on the e2e stage: in/service_lists/*.json removals, the [membership] run item in out/run_items_prep.txt
  differential: match.py on the e2e days against the code before this change (tests/pinned_tree.py): byte identical
     when no removal or re-entry event happens, and when a plain removal does
"""
import datetime as dt, json, os, shutil, subprocess, sys

I, W, D1, D2 = sys.argv[1:5]
I = os.path.abspath(I)
_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if not os.path.isabs(W) or os.path.abspath(W) in (_REPO, os.path.dirname(_REPO), "/") or os.path.abspath(W).startswith(_REPO + os.sep):
    sys.exit("refusing workdir %r: give an absolute path outside the repository (it is deleted first)" % W)
shutil.rmtree(W, ignore_errors=True)
os.makedirs(W)
PY = sys.executable
sys.path.insert(0, I)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


FAILED = []


def ok(name, cond, detail=""):
    if not cond:
        print("CHECK %s FAILED%s" % (name, (": " + str(detail)[-2500:]) if detail else ""))
        if not os.environ.get("MEMBERSHIP_ALL"):   # MEMBERSHIP_ALL=1: list every failure, then exit 1 at the end
            sys.exit(1)
        FAILED.append(name)
        return
    print("CHECK %s OK" % name)


def run(*args, cwd=None):
    r = subprocess.run([PY] + [str(x) for x in args], capture_output=True, text=True, cwd=cwd)
    return r.returncode, r.stdout + r.stderr


def J(p, o=None):
    if o is None:
        return json.load(open(p, encoding="utf-8"))
    json.dump(o, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def write(p, text):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "w", encoding="utf-8").write(text)


T0 = dt.date.today()
def iso(n): return (T0 + dt.timedelta(days=n)).isoformat()
def dm(n): d = T0 + dt.timedelta(days=n); return "%02d/%02d" % (d.day, d.month)
def dmy(n): d = T0 + dt.timedelta(days=n); return "%02d/%02d/%04d" % (d.day, d.month, d.year)
def arg(n): d = T0 + dt.timedelta(days=n); return d.strftime("%d.%m.%Y")


def rec(name, mrn, active=True, removed=None, reason=None, room="701", first=-30):
    r = {"name": name, "aliases": [], "mrn": mrn, "first_seen": iso(first), "last_seen": iso(-1), "active": active,
         "archived": None, "archived_reason": "", "abx_history": [], "pendings_state": [],
         "synth": {"_room": room, "_group": "7th floor", "_fellow": "CH", "_tags": [], "one_liner": "60M"}}
    if removed is not None:
        r.update(active=False, archived=iso(removed + 1),
                 archived_reason=reason or "removed by a fellow in the service list (%s)" % iso(removed))
    return r


def order(drug, start, once=False):
    return {"drug": drug, "freq": "once" if once else "q8h", "valid_from": iso(start), "once": once}


def as_pt(name, mrn, room, orders):
    st = sorted({o["drug"] for o in orders if not o["once"]})
    return {"mrn": mrn, "name": name, "room": room, "group": "7th floor", "age": "60", "flags": [],
            "once_only": not st, "drugs": sorted({o["drug"] for o in orders}), "standing_drugs": st, "orders": orders}


def ward(name, room, text, doa=None, consult=True, uc=False, mrn=None):
    return {"doc": "floors", "section": "", "room": room, "name": name, "doa": doa, "cells": {"SYNTHESIS": text},
            "text": "SYNTHESIS: " + text, "dated_lines": [], "id_consult": consult, "uc_id": uc, "consults": [], "active": [], "mrn": mrn}


STATS_OK = {s: {"status": "read", "rows": 20, "table_lines": 30} for s in ("floors", "icu", "neuro", "peds")}
STATS_OK["cardio"] = {"status": "failed", "rows": 25, "table_lines": 131}   # 'looks failed' every day: still read

# ======================================================================= a. leaving for good, returning on a new event
M = os.path.join(W, "a")
os.makedirs(M)
NOW = " / (%s) afebrile" % dm(0)      # keeps every row fresh (a date today)
P = {
    "P0001": rec("Alpha Member", "800001"),
    # handoff rows of removed patients
    "P0002": rec("Kilo Member", "800002", removed=-9),                    # same-stay Cs ID tag, night note after removal
    "P0003": rec("Lima Member", "", removed=-9),                          # DOA after the removal: new admission (no MRN: see round 11)
    "P0004": rec("Mike Member", "800004", removed=-9),                    # UC ID, no DOA, nothing dated after
    "P0005": rec("November Member", "800005", removed=-9),                # dated ID consult line after the removal (with an MRN: round 12)
    "P0006": rec("Oscar Member", "800006", removed=-9),                   # 'ID approved', 'ID signed off' lines: no
    "P0007": rec("Bravo Second", "800007", active=False),                 # archived later than the reason's removal date
    # AS list
    "P0010": rec("Papa Member", "800010", removed=-6),                    # new drug from after the removal
    "P0011": rec("Quebec Member", "800011", removed=-6),                  # order running through the removal
    "P0012": rec("Romeo Member", "800012", removed=-6),                   # renewal of a running drug
    "P0013": rec("Sierra Member", "800013", removed=-6),                  # new drug while on yesterday's list
    "P0014": rec("Tango Member", "800014", removed=-6),                   # once-only after the removal
    # emails
    "P0020": rec("Uniform Member", "800020", removed=-3),                 # email today naming him: back
    "P0021": rec("Victor Member", "800021", removed=-3),                  # email before the removal: no
    "P0022": rec("Whiskey Member", "800022"),                             # 'discharged home' line: removed
    "P0023": rec("Xray Member", "800023"),                                # 'for discharge tomorrow': stays
    # removals beyond today's service list
    "P0030": rec("Yankee Member", "800030"),                              # removed[] of another file, after the last run
    "P0031": rec("Zulu Member", "800031"),                                # removed[] of another file, before the last run
    "P0032": rec("Alfa Second", "800032"),                                # app final note after the last run
    "P0033": rec("Charlie Second", "800033"),                             # removed in another file, listed again later
    "P0034": rec("Delta Second", "800034"),                               # removed on the last run's day, before it ran
    "P0024": rec("Echo Second", "800024"),                                # 'discharged ..., readmitted': stays
}
P["P0007"].update(archived=iso(-8), archived_reason="removed by a fellow in the service list (%s)" % iso(-9))
state = {"version": 2, "date": iso(-1), "next_pid": 40, "observations": [], "roster_last": None,
         "last_run_utc": iso(-1) + "T05:30:00Z", "patients": P}
J(os.path.join(M, "state.json"), state)
yday = [as_pt("Alpha Member", "800001", "701", [order("Mero", -5)]),
        as_pt("Romeo Member", "800012", "712", [order("Mero", -3)]),
        as_pt("Sierra Member", "800013", "713", [order("Mero", -3)])]
J(os.path.join(M, "as_yday.json"), {"list_date": iso(-1), "patients": yday})
J(os.path.join(M, "as_today.json"), {"list_date": iso(0), "patients": [
    as_pt("Alpha Member", "800001", "701", [order("Mero", -5)]),
    as_pt("Papa Member", "800010", "710", [order("Zerbaxa", -1)]),
    as_pt("Quebec Member", "800011", "711", [order("Mero", -9)]),
    as_pt("Romeo Member", "800012", "712", [order("Mero", -1)]),
    as_pt("Sierra Member", "800013", "713", [order("Mero", -1), order("Vanco", -1)]),
    as_pt("Tango Member", "800014", "714", [order("Cefazolin", -1, once=True)])]})
J(os.path.join(M, "wards.json"), [
    ward("Alpha Member", "701", "(%s) stable" % dm(0)),
    ward("Kilo Member", "702", "Flagyl (-%s) / Day Updates %s / NF (%s) updates: no stools" % (dm(-2), dm(-2), dm(-1)) + NOW,
         doa=dmy(-18)),
    ward("Lima Member", "703", "(%s) adm with fever" % dm(-3) + NOW, doa=dmy(-4)),
    ward("Mike Member", "704", "afebrile" + NOW, consult=False, uc=True),
    ward("November Member", "705", "%s: ID consulted again for new fever" % dm(-1) + NOW),
    ward("Oscar Member", "706", "%s: ID approved Mero / %s: ID signed off" % (dm(-1), dm(-1)) + NOW),
    ward("Bravo Second", "707", "NF (%s) updates: calm" % dm(-1) + NOW, doa=dmy(-20))])
J(os.path.join(M, "ams.json"), [])
write(os.path.join(M, "roster.txt"), "".join("%s %s CH\n" % (P[k]["synth"]["_room"], P[k]["name"]) for k in
                                             ("P0001", "P0022", "P0023", "P0024", "P0030", "P0031", "P0032", "P0033", "P0034")))
write(os.path.join(M, "email.txt"),
      "=== %sT09:00:00\nVictor Member: fever workup\n=== %sT07:00:00\nGood morning,\nUniform Member back with a new fever, "
      "ID re-consulted.\nWhiskey Member discharged home today.\nXray Member for discharge tomorrow.\n"
      "Echo Second discharged %s, readmitted overnight with fever.\n" % (iso(-4), iso(0), dm(-5)))
J(os.path.join(M, "svc.json"), {"last_edit_at": iso(-1) + "T16:00:00+00:00", "removed": [],
                                "patients": [{"pid": k, "name": P[k]["name"], "updated_at": iso(-1) + "T15:00:00+00:00"}
                                             for k in ("P0001", "P0022", "P0023", "P0024", "P0031")]
                                + [{"pid": "P0033", "name": "Charlie Second", "updated_at": iso(-1) + "T12:00:00+00:00"}]})
J(os.path.join(M, "svc_older.json"), {"last_edit_at": iso(-1) + "T11:00:00+00:00", "patients": [], "removed": [
    {"pid": "P0030", "name": "Yankee Member", "removed_at": iso(-1) + "T10:00:00+00:00"},
    {"pid": "P0031", "name": "Zulu Member", "removed_at": iso(-3) + "T10:00:00+00:00"},
    {"pid": "P0033", "name": "Charlie Second", "removed_at": iso(-1) + "T10:00:00+00:00"},
    {"pid": "P0034", "name": "Delta Second", "removed_at": iso(-1) + "T03:00:00+00:00"}]})
J(os.path.join(M, "edits.json"), {"edits": [
    {"id": "e1", "pid": "P0032", "at": iso(-1) + "T12:00:00.000Z", "kind": "plan", "by": "XX",
     "fields": {"Plan": "Final note on leaving the ID list %s: done" % dm(-1), "Plan Date": dm(-1)}},
    {"id": "e2", "pid": "P0001", "at": iso(-1) + "T12:00:00.000Z", "kind": "plan", "by": "XX",
     "fields": {"Plan": "Continue Mero", "Plan Date": dm(-1)}}]})


def match(out, state_p="state.json", date=0, extra=(), wards="wards.json"):
    rc, o = run(os.path.join(I, "match.py"), os.path.join(M, state_p), os.path.join(M, "as_today.json"), os.path.join(M, wards),
                os.path.join(M, "ams.json"), os.path.join(M, out), "--date", arg(date), "--roster", os.path.join(M, "roster.txt"),
                "--as-yday", os.path.join(M, "as_yday.json"), "--allow-orphans",
                "--update-text", os.path.join(M, "email.txt"), os.path.join(M, "svc.json"),
                "--service-lists", os.path.join(M, "svc_older.json"), "--edits", os.path.join(M, "edits.json"), *extra)
    ok("match_runs_" + out, rc == 0, o)
    c = J(os.path.join(M, out, "census.json"))
    fl = open(os.path.join(M, out, "flags.txt")).read()
    mq = J(os.path.join(M, out, "membership_q.json")) if os.path.exists(os.path.join(M, out, "membership_q.json")) else []
    return {p["pid"]: p for p in c["patients"]}, c, fl, mq


cen, c, fl, mq = match("a1")
off = {o["pid"] for o in c["cs_id_offlist"]}
qs = {q["pid"]: q for q in mq if q["kind"] == "reentry"}
ok("a_stale_tag_stays_off", "P0002" not in cen and "P0002" in off and "\nre-entered: P0002" not in "\n" + fl
   and "not re-entered: P0002 floors Cs ID row" in fl, fl)
ok("a_stale_tag_one_question", qs.get("P0002", {}).get("removed_on") == iso(-9) and qs["P0002"]["tag"] == "Cs ID", mq)
ok("a_new_admission_doa_reenters", "P0003" in cen and "re-entered: P0003 handoff floors Cs ID row DOA %s" % dm(-4) in fl, fl)
ok("a_undated_uc_tag_stays_off", "P0004" not in cen and "P0004" in off and qs.get("P0004", {}).get("tag") == "UC ID", mq)
ok("a_dated_consult_line_reenters", "P0005" in cen and "re-entered: P0005 handoff floors Cs ID row %s" % dm(-1) in fl, fl)
ok("a_approved_or_signoff_line_no", "P0006" not in cen and "P0006" in qs, fl)
ok("a_legacy_reason_date", "P0007" not in cen and qs.get("P0007", {}).get("removed_on") == iso(-9), mq)
ok("a_as_new_drug_after_removal", "P0010" in cen and "re-entered: P0010 AS list standing therapy new since removal: Zerbaxa from %s"
   % dm(-1) in fl and cen["P0010"]["reentered"].startswith("AS list"), fl)
ok("a_as_order_through_removal_off", "P0011" not in cen and "P0011" in off and "P0011" not in qs, fl)
ok("a_as_renewal_off", "P0012" not in cen and "P0012" in off, fl)
ok("a_as_new_drug_on_yday_list", "P0013" in cen and "Vanco from %s" % dm(-1) in fl, fl)
ok("a_as_once_only_no", "P0014" not in cen, fl)
ok("a_email_after_removal_asks", "P0020" not in cen and "not re-entered: P0020 update email %s names them for ID: asked" % iso(0) in fl
   and any(q["pid"] == "P0020" and q["kind"] == "email" for q in mq), fl)
ok("a_email_before_removal_no", "P0021" not in cen, fl)
ok("a_discharged_line_asks", "P0022" in cen and "removed: Whiskey Member" not in fl and any(q["pid"] == "P0022" for q in mq), fl)
ok("a_discharge_plan_stays", "P0023" in cen, fl)
ok("a_other_service_list_removal", "P0030" not in cen and "removed: Yankee Member (P0030): removed by a fellow in the service list (%s)"
   % iso(-1) in fl, fl)
ok("a_removal_before_last_run_ignored", "P0031" in cen, fl)
ok("a_app_final_note_removes", "P0032" not in cen and "removed by a fellow in the app (final note %s)" % iso(-1) in fl, fl)
ok("a_listed_again_across_files", "P0033" in cen, fl)
ok("a_removal_on_last_run_day_before_it_ran", "P0034" not in cen and "removed: Delta Second (P0034)" in fl, fl)
ok("a_discharged_then_readmitted_stays", "P0024" in cen and not any(l.startswith("removed:") and "(P0024)" in l for l in fl.splitlines())
   and "P0024" in {q["pid"] for q in mq if q["kind"] == "discharge"}, fl)
st = J(os.path.join(M, "a1", "state_matched.json"))
import match as matchmod  # noqa: E402
ok("a_removal_date_kept", matchmod.removal_date(st["patients"]["P0030"]) == iso(-1) and st["patients"]["P0022"]["active"]
   and matchmod.removal_date(st["patients"]["P0032"]) == iso(-1) and st["patients"]["P0002"]["asked_reentry"] == iso(-9), st["patients"]["P0030"])
# the question is asked once per removal: the next day, from today's state, no question; a new removal asks again
J(os.path.join(M, "state_d2.json"), st)
cs1, _, _, mqs = match("a1s", state_p="state_d2.json", date=0)
ok("a_same_day_rerun_asks_again", "P0002" in {q["pid"] for q in mqs}, mqs)
cen2, c2, fl2, mq2 = match("a2", state_p="state_d2.json", date=1)
ok("a_question_once_per_removal", "P0002" not in cen2 and "P0002" not in {q["pid"] for q in mq2}
   and "P0002" in {o["pid"] for o in c2["cs_id_offlist"]}, mq2)
st2 = J(os.path.join(M, "state_d2.json"))
st2["patients"]["P0002"].update(archived=iso(0), archived_reason="removed by a fellow in the service list (%s)" % iso(0))
J(os.path.join(M, "state_d3.json"), st2)
cen3, c3, fl3, mq3 = match("a3", state_p="state_d3.json", date=1)
ok("a_second_removal_asks_again_no_loop", "P0002" not in cen3 and {q["pid"]: q for q in mq3}.get("P0002", {}).get("removed_on") == iso(0), mq3)

# parse_wards: tags glued by the export are read, and with a same-stay DOA they do not re-enter (both changes together)
import parse_wards  # noqa: E402
h = "Kilo Gluemember 702 DOA: %s Uc dr X Cs Endo Cs IDCs Plastic Surgery Dr. Example" % dmy(-18)
line = "| %s | 60M, DM, admitted with cellulitis of the leg | cellulitis improving | Anti-microbials: Mero | f/u cx | NF (%s) updates: no stools / (%s) calm |" % (h, dm(-1), dm(0))
rows = parse_wards.parse_rows(line, "floors")
ok("d_glued_tag_read", len(rows) == 1 and rows[0]["id_consult"] and "ID" in rows[0]["consults"]
   and rows[0]["consults"][-1].startswith("Plastic"), rows)
ok("d_glued_separated_same", parse_wards.id_consulted(*(lambda t: (t, []))(parse_wards.unglue_tags("Cs Endo Cs ID Cs Plastic"))))
ok("d_name_not_a_tag", not parse_wards.id_consulted(parse_wards.unglue_tags("Name Cs Idris"), ["Idris"]))
_att = parse_wards.ATTENDINGS.strip("()").split("|")[1].capitalize()   # an attending from the code's own list
ok("d_uc_glued", parse_wards.uc_is_id("", parse_wards.unglue_tags("Name UC Dr %sCs Nephro" % _att)))
ok("d_csf_not_split", parse_wards.unglue_tags("CSF leak, ICS use") == "CSF leak, ICS use")
st0 = J(os.path.join(M, "state.json"))
st0["patients"]["P0039"] = rec("Kilo Gluemember", "800039", removed=-9)
J(os.path.join(M, "state_glue.json"), st0)
J(os.path.join(M, "wards_glue.json"), J(os.path.join(M, "wards.json")) + rows)
cg, c4, fl4, mq4 = match("a4", state_p="state_glue.json", wards="wards_glue.json")
ok("d_glued_same_stay_no_reentry", "P0039" not in cg and "P0039" in {o["pid"] for o in c4["cs_id_offlist"]}, fl4)

# id_list keeps (new) on a patient re-entered today
write(os.path.join(M, "roster_out.txt"), "*703* Lima Member (new) CH\n*701* Alpha Member (new) CH\n")
rc, o = run(os.path.join(I, "id_list.py"), os.path.join(M, "roster_out.txt"), "--state", os.path.join(M, "state.json"),
            "--date", iso(0), "--census", os.path.join(M, "a1", "census.json"))
ok("d_id_list_new_on_reentry", rc == 0 and "*703* Lima Member (new) CH" in o and "701 Alpha Member CH" in o, o)
rc, o = run(os.path.join(I, "id_list.py"), os.path.join(M, "roster_out.txt"), "--state", os.path.join(M, "state.json"), "--date", iso(0))
ok("d_id_list_without_census_as_before", rc == 0 and "703 Lima Member CH" in o, o)

# run.py: the questions become [membership] run items
import run as runmod  # noqa: E402
items = [runmod.membership_item(x) for x in mq]
ok("d_run_items", any(i.startswith("[membership] 702 Kilo Member: floors handoff Cs ID row, same stay as the removal %s" % dm(-9))
                      and i.endswith("re-consulted?") for i in items), items)

# ======================================================================= round 2 review: adversarial inputs
V = os.path.join(W, "adv")
os.makedirs(V)
DC_KEEP = ["Alpha Keeper continue Mero day 5", "Bravo Plan: ok to d/c home from ID standpoint on PO cefuroxime",
           "Golf Will will dc home tomorrow if afebrile", "Hotel Can can d/c home on PO", "India Hope hopefully discharged tomorrow",
           "Juliet Plan plan: dc home on cefdinir", "Charlie Floor discharged to 4th floor", "Kilo Room discharged to room 512",
           "Lima Back discharged %s, presented today with fever" % dm(-9), "Mike House discharged on oral linezolid, still in house awaiting bed"]
names_keep = [" ".join(x.split()[:2]).rstrip(":") for x in DC_KEEP]
VP = {"P%04d" % (i + 1): rec(n, "90%04d" % i, room="7%02d" % i) for i, n in enumerate(names_keep)}
VP["P0020"] = rec("Foxtrot Gone", "900020", room="720")
VP["P0021"] = rec("Delta Comma", "900021", removed=-9)
VP["P0022"] = rec("Echo Renew", "900022", removed=-6)
VP["P0023"] = rec("November Later", "900023"); VP["P0023"].update(active=False, archived=iso(-1),
    archived_reason="removed by a fellow in the service list (%s)" % iso(-1))
VP["P0024"] = rec("Oscar Earlier", "900024"); VP["P0024"].update(active=False, archived=iso(-1),
    archived_reason="removed by a fellow in the service list (%s)" % iso(-1))
J(os.path.join(V, "state.json"), {"version": 2, "date": iso(-1), "next_pid": 40, "observations": [], "roster_last": None, "patients": VP,
    "as_history": [{"list_date": iso(-3), "patients": [as_pt("Echo Renew", "900022", "705", [order("Mero", -4)])]}]})
J(os.path.join(V, "as_yday.json"), {"list_date": iso(-1), "patients": [as_pt("Alpha Keeper", "900000", "700", [order("Mero", -5)])]})
J(os.path.join(V, "as_today.json"), {"list_date": iso(0), "patients": [as_pt("Alpha Keeper", "900000", "700", [order("Mero", -5)]),
                                                                      as_pt("Echo Renew", "900022", "705", [order("Mero", -1)])]})
J(os.path.join(V, "wards.json"), [ward(VP[k]["name"], VP[k]["synth"]["_room"], "(%s) stable" % dm(0), consult=False) for k in VP if int(k[1:]) <= 10]
  + [ward("Delta Comma", "721", "Cs ID %s started Mero, Mero %s-%s, NF %s afebrile" % (dm(-20), dm(-20), dm(-3), dm(-1)) + NOW, doa=dmy(-21))])
J(os.path.join(V, "ams.json"), [])
write(os.path.join(V, "roster.txt"), "".join("%s %s CH\n" % (VP[k]["synth"]["_room"], VP[k]["name"]) for k in VP if int(k[1:]) <= 20))
write(os.path.join(V, "email.txt"), "=== %sT12:00:00Z\nNovember Later and Oscar Earlier: ID re-consulted\n=== %sT07:00:00\n"
      % (iso(-1), iso(0)) + "Foxtrot Gone discharged home; " + DC_KEEP[0] + ".\n" + "\n".join(DC_KEEP[1:]) + "\n")
J(os.path.join(V, "svc.json"), {"last_edit_at": iso(-1) + "T16:00:00+00:00", "patients": [], "removed": [   # times read again
    {"pid": "P0023", "name": "November Later", "removed_at": iso(-1) + "T10:00:00+00:00"},
    {"pid": "P0024", "name": "Oscar Earlier", "removed_at": iso(-1) + "T14:00:00+00:00"}]})
rc, o = run(os.path.join(I, "match.py"), os.path.join(V, "state.json"), os.path.join(V, "as_today.json"), os.path.join(V, "wards.json"),
            os.path.join(V, "ams.json"), os.path.join(V, "o"), "--date", arg(0), "--roster", os.path.join(V, "roster.txt"),
            "--as-yday", os.path.join(V, "as_yday.json"), "--allow-orphans", "--update-text", os.path.join(V, "email.txt"), os.path.join(V, "svc.json"))
ok("adv_match_runs", rc == 0, o)
vc = {p["pid"]: p for p in J(os.path.join(V, "o", "census.json"))["patients"]}
vf = open(os.path.join(V, "o", "flags.txt")).read()
vq = J(os.path.join(V, "o", "membership_q.json"))
ok("adv_two_patients_one_line", "P0020" in vc and "P0001" in vc and {q["pid"] for q in vq} >= {"P0020"} and "P0001" not in {q["pid"] for q in vq}, vf)
for k, line in zip(sorted(k for k in VP if int(k[1:]) <= 10), DC_KEEP):
    ok("adv_discharge_kept_%s" % k, k in vc and not any(l.startswith("removed:") and "(%s)" % k in l for l in vf.splitlines()), line + "\n" + vf)
ok("adv_consult_date_next_to_phrase_only", "P0021" not in vc and "\nre-entered: P0021" not in "\n" + vf, vf)
ok("adv_as_renewal_with_yday_gap", "P0022" not in vc, vf)
ok("adv_email_after_removal_asks", "P0023" not in vc and "P0024" not in vc and "P0023" in {q["pid"] for q in vq}, vf)
import match as matchmod  # noqa: E402
nr = parse_wards.parse_rows("| Kilo Sepmember # 706 # DNI/DNR # DOA: %s # Uc dr X # Cs Endo # Cs ID # Cs Plastic Surgery Dr. Example | "
                            "60M, DM, admitted with cellulitis | improving | Anti-microbials: Flagyl ( -%s) | Day Updates %s | "
                            "NF (%s) updates: No stools / (%s) calm |" % (dmy(-18), dm(-2), dm(-2), dm(-1), dm(0)), "floors")
ok("adv_hash_separated_row", nr and nr[0]["id_consult"] and matchmod.row_doa(nr[0], iso(0)) == T0 - dt.timedelta(days=18)
   and matchmod.consult_line_date(nr[0], iso(-9), iso(0)) is None, nr)

def asks_only(name, ln, nm, exp, known):
    """Ask-only free text (Chris 10.12.2026): a line the strict path removed on (R) or asked about (A) now asks; N asks
    about nobody; K (another patient's line) may ask or not. Nothing ever removes."""
    got = matchmod.dc_mention(ln, nm, None, known)
    ok(name, (exp in ("R", "A") and got) or (exp == "N" and not got) or exp == "K", "%s | %s -> %s, expected %s" % (ln, nm, got, exp))


# ======================================================================= round 3 review: strict or ask
# every discharge line of the review: R = removed (strict statement), A = asked, N = nothing, K = kept (asked or nothing)
KN = ["Kilo Brown", "Lima Brown", "Lima Grey", "Golf Will", "Rose Will"]
DC_CASES = [
    ("Kilo Brown discharged home", "Kilo Brown", "R"), ("Kilo Brown and Lima Brown discharged home", "Lima Brown", "R"),
    ("Kilo Brown and Lima Grey discharged home", "Kilo Brown", "K"), ("Kilo Brown stable on Mero and Lima Grey discharged home", "Kilo Brown", "K"),
    ("Lima Grey discharged home and Kilo Brown continues Mero", "Kilo Brown", "K"), ("Kilo Brown: discharge planning underway", "Kilo Brown", "A"),
    ("Kilo Brown not discharged, fever overnight", "Kilo Brown", "A"), ("Kilo Brown discharged 02/12 readmitted 09/12", "Kilo Brown", "A"),
    ("Kilo Brown d/c'd home", "Kilo Brown", "R"), ("Kilo Brown was discharged yesterday", "Kilo Brown", "R"),
    ("Kilo Brown, Mero day 5. Lima Grey discharged home", "Kilo Brown", "K"), ("Kilo Brown Mero day 5 Lima Grey discharged home", "Kilo Brown", "K"),
    ("Rose Will discharged home", "Rose Will", "R"), ("Kilo Brown discharged home, Golf Will to stay", "Golf Will", "K"),
    ("Kilo Brown: home on PO, discharged home", "Kilo Brown", "A"), ("Kilo Brown discharged home on cefuroxime, follow up in clinic", "Kilo Brown", "A"),
    ("Kilo Brown discharged home, follow up in clinic next week", "Kilo Brown", "R"),
    ("Kilo Brown discharged home on PO; follow-up when cultures back", "Kilo Brown", "A"), ("Kilo Brown discharged from ID service", "Kilo Brown", "A"),
    ("Kilo Brown discharged against medical advice", "Kilo Brown", "R"), ("Kilo Brown discharged home with Lima Grey's family", "Lima Grey", "K"),
    ("Kilo Brown (MRN 900001) discharged home", "Lima Grey", "N"), ("Kilo Brown discharged home. Lima Grey too.", "Lima Grey", "K"),
    ("Brown Kilo discharged home", "Kilo Brown", "A"), ("Kilo Brown s/p discharge from ICU, now on floor", "Kilo Brown", "A"),
    ("Kilo Brown discharged from the ICU yesterday", "Kilo Brown", "A"), ("Kilo Brown discharged to rehab", "Kilo Brown", "A"),
    ("Kilo Brown discharged to home hospice", "Kilo Brown", "A"), ("Kilo Brown discharged, wife Lima Brown asked about results", "Lima Brown", "K"),
    ("Kilo Brown, discharged home", "Kilo Brown", "R"), ("Kilo Brown - discharged home", "Kilo Brown", "R"),
    ("Kilo Brown 701: discharged home", "Kilo Brown", "R"), ("Kilo Brown went home", "Kilo Brown", "R"),
    ("Kilo Brown going home today", "Kilo Brown", "A"), ("Kilo Brown home today", "Kilo Brown", "A"),
    ("Discharged: Kilo Brown, Lima Grey", "Lima Grey", "R"), ("Discharged: Kilo Brown, Lima Grey", "Kilo Brown", "R"),
    ("Discharged: Kilo Brown, Unknown Person", "Kilo Brown", "R"), ("Kilo Brown wasn't discharged", "Kilo Brown", "A"),
    ("Kilo Brown never discharged", "Kilo Brown", "A"), ("Kilo Brown discharged? no", "Kilo Brown", "A"),
    ("Kilo Brown discharged home but came back to ER overnight", "Kilo Brown", "A"),
    ("Kilo Brown discharged home yesterday, now in ER with fever", "Kilo Brown", "A"),
    ("Kilo Brown discharged home; ER visit today with fever", "Kilo Brown", "A"),
    ("Kilo Brown discharged home 3 days ago, cultures grew E coli, called him in", "Kilo Brown", "A"),
    ("Kilo Brown discharged home vs SNF", "Kilo Brown", "A"), ("Kilo Brown discharged home, Lima Grey re-admitted", "Kilo Brown", "A"),
    ("Delta Example: ID signed off today.", "Delta Example", "R"), ("ID signed off Kilo Brown", "Kilo Brown", "R"),
    ("Kilo Brown: will sign off once cultures back", "Kilo Brown", "A"), ("Kilo Brown d/c Vanco, continue Mero", "Kilo Brown", "N"),
]
for i, (ln, nm, exp) in enumerate(DC_CASES):
    asks_only("r3_dc_%02d" % i, ln, nm, exp, KN)
# named_for_id: a line with a discharge or sign-off word never re-enters; an ID event word is needed
for i, ln in enumerate(["Kilo Brown, discharged home", "Discharged: Lima Grey, Kilo Brown", "Kilo Brown discharge planning",
                        "Kilo Brown back with fever"]):
    ok("r3_named_for_id_no_%d" % i, matchmod.named_for_id(ln, "Kilo Brown") is None, ln)
ok("r3_named_for_id_surname_will", matchmod.named_for_id("Rose Will discharged home", "Rose Will") is None)
ok("r3_named_for_id_event", matchmod.named_for_id("Kilo Brown re-presented, ID re-consulted", "Kilo Brown"))
# consult lines of the review
CL = [("Cs ID %s started Mero, NF %s afebrile" % (dm(-20), dm(-1)), False), ("%s: ID consulted again for new fever" % dm(-1), True),
      ("Cs ID %s for new fever" % dm(-1), True), ("%s ID approved Mero" % dm(-1), False), ("%s ID team aware" % dm(-1), False),
      ("%s: ID aware, Cs ID unchanged" % dm(-1), False), ("Cs ID (%s) / %s CT abdomen" % (dm(-20), dm(-1)), False),
      ("Cs ID, CT abd %s" % dm(-1), False), ("Cs ID CT done %s" % dm(-1), False), ("Cs ID Dr X, plastic %s debridement" % dm(-1), False),
      ("Cs ID Cs Plastic %s" % dm(-1), False), ("Cs ID %s Cs Nephro %s" % (dm(-20), dm(-1)), False), ("Mero stopped %s as per ID" % dm(-1), False),
      ("seen by ID %s" % dm(-1), True), ("%s seen by ID team, signed off" % dm(-1), False), ("NF %s: fever 39, consulted ID" % dm(-1), True),
      ("ID consult requested %s" % dm(-1), True), ("%s ID re-consulted" % dm(-1), True), ("re-consult ID if fever recurs. NF %s ok" % dm(-1), False),
      ("%s Cs ID? pending" % dm(-1), False), ("Cs ID %s %s afebrile" % (dm(-20), dm(-1)), False)]
for i, (t, exp) in enumerate(CL):
    ok("r3_consult_%02d" % i, bool(matchmod.consult_line_date({"text": "SYNTHESIS: " + t}, iso(-9), iso(0))) == exp, t)
# a later email undoes a discharge; two patients joined by 'and'; a surname that is a plan word
E = os.path.join(W, "r3")
os.makedirs(E)
EP = {"P0001": rec("Alpha Keeper", "900001"), "P0002": rec("Charlie Floor", "900003", room="703"),
      "P0003": rec("Foxtrot Gone", "900006", room="706"), "P0004": rec("Golf Will", "900007", room="707"),
      "P0005": rec("Hotel Plan", "900008", room="708")}
J(os.path.join(E, "state.json"), {"version": 2, "date": iso(-1), "next_pid": 40, "observations": [], "roster_last": None, "patients": EP})
J(os.path.join(E, "as.json"), {"list_date": iso(0), "patients": [as_pt("Alpha Keeper", "900001", "701", [order("Mero", -5)])]})
J(os.path.join(E, "wards.json"), [ward(EP[k]["name"], EP[k]["synth"]["_room"], "(%s) stable" % dm(0), consult=False) for k in EP])
J(os.path.join(E, "ams.json"), [])
write(os.path.join(E, "roster.txt"), "".join("%s %s CH\n" % (EP[k]["synth"]["_room"], EP[k]["name"]) for k in EP))
write(os.path.join(E, "email.txt"), "=== %sT07:00:00Z\nAlpha Keeper stable on Mero and Foxtrot Gone discharged home\nCharlie Floor discharged home\n"
      "Hotel Plan: discharge planning\n=== %sT15:00:00Z\nGolf Will discharged home\n=== %sT18:00:00Z\n"
      "Charlie Floor re-presented, ID re-consulted for fever\n" % (iso(0), iso(0), iso(0)))
rc, o = run(os.path.join(I, "match.py"), os.path.join(E, "state.json"), os.path.join(E, "as.json"), os.path.join(E, "wards.json"),
            os.path.join(E, "ams.json"), os.path.join(E, "o"), "--date", arg(0), "--roster", os.path.join(E, "roster.txt"),
            "--allow-orphans", "--update-text", os.path.join(E, "email.txt"))
ok("r3_match_runs", rc == 0, o)
ec = {p["pid"]: p for p in J(os.path.join(E, "o", "census.json"))["patients"]}
ef = open(os.path.join(E, "o", "flags.txt")).read()
eq = J(os.path.join(E, "o", "membership_q.json"))
ok("r3_and_split_asks_foxtrot_only", "P0001" in ec and "P0003" in ec and "P0003" in {q["pid"] for q in eq}
   and "P0001" not in {q["pid"] for q in eq}, ef)
ok("r3_later_email_undoes_discharge", "P0002" in ec, ef)
ok("r3_surname_will_asks", "P0004" in ec and "removed:" not in ef and "P0004" in {q["pid"] for q in eq}, ef)
qp = [q["pid"] for q in eq if q["kind"] == "discharge"]
ok("r3_one_question_per_patient", "P0005" in ec and len(qp) == len(set(qp)) and "P0005" in qp
   and runmod.membership_item([q for q in eq if q["pid"] == "P0005"][0]).endswith("remove from the list?"), eq)

# ======================================================================= round 4 review: quoted text, near names, ID events
K4 = ["Kilo Brown", "Lima Grey", "Alec Hollow", "Alec Hollows", "Mero Qelvarin", "Rose Will", "Sora Bellow", "Baby Lino Kettle", "Norn Ward"]
V4 = [("Kilo Brown DC'd", "Kilo Brown", "R"), ("Kilo Brown dc'd home", "Kilo Brown", "R"), ("Kilo Brown: discharge summary done", "Kilo Brown", "A"),
      ("Kilo Brown discharged from ID", "Kilo Brown", "A"), ("Kilo Brown discharged from ID service", "Kilo Brown", "A"),
      ("ID signing off Kilo Brown", "Kilo Brown", "R"), ("Kilo Brown: ID signing off", "Kilo Brown", "R"),
      ("Kilo Brown: ID has signed off, restart Mero", "Kilo Brown", "R"), ("ID has signed off Kilo Brown, restart Mero if fever", "Kilo Brown", "A"),
      ("Kilo Brown sign off pending", "Kilo Brown", "A"), ("Kilo Brown: sign-off pending cultures", "Kilo Brown", "A"),
      ("Kilo Brown discharged vs transferred", "Kilo Brown", "A"), ("Kilo Brown transferred, not discharged", "Kilo Brown", "A"),
      ("Alec Hollows discharged home", "Alec Hollow", "N"), ("Alec Hollows discharged home", "Alec Hollows", "R"),
      ("Alec Hollow discharged home", "Alec Hollows", "N"), ("Alec Hollow discharged home", "Alec Hollow", "R"),
      ("Kilo Brown discharged home on Mero Qelvarin's regimen", "Mero Qelvarin", "K"),
      ("Lima Grey discharged home, Mero 1g q8h for Kilo Brown", "Kilo Brown", "K"), ("Sora Bellow discharged home", "Sora Bellow", "R"),
      ("Kilo Brown discharged to Beirut", "Kilo Brown", "A"), ("kilo brown discharged home", "Kilo Brown", "R"),
      ("kilo brown signed off", "Kilo Brown", "R"), ("Mr Kilo Brown discharged home", "Kilo Brown", "R"), ("Mrs Lima Grey discharged", "Lima Grey", "R"),
      ("Baby Lino Kettle discharged home", "Baby Lino Kettle", "R"), ("> Kilo Brown discharged home", "Kilo Brown", "A"),
      ("Kilo Brown discharged", "Kilo Brown", "R"), ("Kilo Brown signed off", "Kilo Brown", "R"), ("We signed off Kilo Brown", "Kilo Brown", "R"),
      ("Signed off Kilo Brown", "Kilo Brown", "R"), ("Kilo Brown: signed off by ID", "Kilo Brown", "R"), ("Kilo Brown, signed off", "Kilo Brown", "R"),
      ("Kilo Brown, discharged home today", "Kilo Brown", "R"), ("Kilo Brown 701 discharged", "Kilo Brown", "R"),
      ("701 Kilo Brown discharged", "Kilo Brown", "R"), ("Kilo Brown discharged home yesterday on oral cipro", "Kilo Brown", "A"),
      ("Kilo Brown discharged home on PO", "Kilo Brown", "A"), ("Kilo Brown is going home today", "Kilo Brown", "A"),
      ("Kilo Brown left the hospital", "Kilo Brown", "A"), ("Kilo Brown discharged, follow up in clinic", "Kilo Brown", "R"),
      ("Kilo Brown off our list", "Kilo Brown", "A"), ("Kilo Brown: we signed off, can be discharged", "Kilo Brown", "A"),
      ("Kilo Brown signed off; Lima Grey continue Mero", "Kilo Brown", "R"), ("Kilo Brown signed off; Lima Grey continue Mero", "Lima Grey", "N"),
      ("Discharged: Kilo Brown, Lima Grey", "Lima Grey", "R"), ("Signed off: Kilo Brown", "Kilo Brown", "R"),
      ("Discharged Kilo Brown", "Kilo Brown", "R"), ("Kilo Brown discharged home. ID signed off.", "Kilo Brown", "R"),
      ("Kilo Brown passed away", "Kilo Brown", "A"), ("Kilo Brown expired overnight", "Kilo Brown", "A"),
      ("Kilo Brown discharged from ICU to floor", "Kilo Brown", "A"), ("Kilo Brown discharged to Norn Ward", "Norn Ward", "K"),
      ("Norn Ward discharged", "Norn Ward", "R"), ("Rose Will discharged home", "Rose Will", "R"), ("Rose Will be discharged tomorrow", "Rose Will", "A")]
for i, (ln, nm, exp) in enumerate(V4):
    asks_only("r4_dc_%02d" % i, ln, nm, exp, K4)
ok("r4_twins_ask", matchmod.dc_mention("Baby Kettle discharged home", "Baby Lino Kettle", None, K4 + ["Baby Mirth Kettle"]))
for i, ln in enumerate(["Kilo Brown: no ID issues", "Kilo Brown: consultant aware", "Kilo Brown: consult note signed",
                        "Kilo Brown: ID clinic follow-up 20/12", "Kilo Brown seen", "Kilo Brown: ID aware"]):
    ok("r4_not_id_event_%d" % i, matchmod.named_for_id(ln, "Kilo Brown") is None and matchmod.id_event_line(ln, "Kilo Brown") is None, ln)
for i, ln in enumerate(["Kilo Brown: ID consulted for fever", "Kilo Brown re-consulted", "Kilo Brown seen by ID today",
                        "Kilo Brown: ID following", "Kilo Brown: ID re-involved", "Kilo Brown: ID re-consult requested"]):
    ok("r4_id_event_%d" % i, matchmod.id_event_line(ln, "Kilo Brown"), ln)
ok("r4_near_name_no_reentry", matchmod.named_for_id("Alec Hollows re-consulted", "Alec Hollow", None, K4) is None)
write(os.path.join(W, "q.txt"), "=== %sT10:00:00Z\nThanks\n> Kilo Brown discharged home\nOn Mon, Fellow wrote:\n701 Kilo Brown CH\n" % iso(0))
sv, ems = matchmod.load_updates([os.path.join(W, "q.txt")], iso(0))
ok("r4_quoted_cut", ems and ems[0]["text"].strip() == "Thanks" and "Kilo Brown discharged home" in ems[0]["quoted"]
   and "701 Kilo Brown CH" in ems[0]["quoted"], ems)

F = os.path.join(W, "r4")
def frun_svc(tag, email, P, roster, svc):
    return frun(tag, email, P, roster, svc)


def frun(tag, email, P, roster, svc=None):
    d = os.path.join(F, tag); os.makedirs(d)
    J(os.path.join(d, "state.json"), {"version": 2, "date": iso(-1), "next_pid": 40, "observations": [], "roster_last": None, "patients": P})
    J(os.path.join(d, "as.json"), {"list_date": iso(0), "patients": [as_pt("Alpha Keeper", "900001", "701", [order("Mero", -5)])]})
    J(os.path.join(d, "wards.json"), [ward(r["name"], r["synth"]["_room"], "(%s) stable" % dm(0), consult=False) for r in P.values() if r["active"]])
    J(os.path.join(d, "ams.json"), [])
    write(os.path.join(d, "roster.txt"), roster); write(os.path.join(d, "email.txt"), email)
    J(os.path.join(d, "svc.json"), svc or {"last_edit_at": iso(-1) + "T16:00:00+00:00", "removed": [], "patients": []})
    rc, o = run(os.path.join(I, "match.py"), os.path.join(d, "state.json"), os.path.join(d, "as.json"), os.path.join(d, "wards.json"),
                os.path.join(d, "ams.json"), os.path.join(d, "o"), "--date", arg(0), "--roster", os.path.join(d, "roster.txt"),
                "--allow-orphans", "--update-text", os.path.join(d, "email.txt"), os.path.join(d, "svc.json"))
    ok("r4_runs_" + tag, rc == 0, o)
    q = os.path.join(d, "o", "membership_q.json")
    return ({p["pid"] for p in J(os.path.join(d, "o", "census.json"))["patients"]}, open(os.path.join(d, "o", "flags.txt")).read(),
            {x["pid"] for x in (J(q) if os.path.exists(q) else []) if x.get("kind") not in ("dropped", "paused", "note")})
P1 = lambda: {"P0001": rec("Alpha Keeper", "900001"), "P0002": rec("Golf Will", "900002", room="702"), "P0003": rec("Hotel Rest", "900003", room="703"),
              "P0004": rec("Delta Comma", "900004", removed=-9, room="704")}
R1 = "701 Alpha Keeper CH\n702 Golf Will CH\n703 Hotel Rest CH\n"
T = iso(0)
FC = [("quoted_gt", "=== %sT10:00:00Z\nThanks, noted.\n\nOn Mon, 7 Dec 2026 at 09:00, Fellow wrote:\n> Golf Will discharged home\n" % T,
       lambda c, f, q: "P0002" in c and "P0002" in q),
      ("quoted_plain", "=== %sT10:00:00Z\nThanks, noted.\n\nOn Mon, 7 Dec 2026 at 09:00, Fellow wrote:\nGolf Will discharged home\n" % T,
       lambda c, f, q: "P0002" in c and "P0002" in q),
      ("forwarded", "=== %sT10:00:00Z\nFYI\n---------- Forwarded message ---------\nFrom: Fellow\nDate: Mon, 7 Dec 2026\nGolf Will signed off\n" % T,
       lambda c, f, q: "P0002" in c and "P0002" in q),
      ("quoted_roster_reentry", "=== %sT10:00:00Z\nsee below\nOn Mon, 30 Nov 2026, Fellow wrote:\n> 701 Alpha Keeper CH\n> 702 Golf Will CH\n"
       "> 703 Hotel Rest CH\n> 704 Delta Comma CH\n" % T, lambda c, f, q: "P0004" not in c and "removed:" not in f),
      ("quoted_reconsult_cancels", "=== %sT08:00:00Z\nGolf Will discharged home\n=== %sT10:00:00Z\nok\nOn Fri, Fellow wrote:\n"
       "> Golf Will: ID consulted for fever\n" % (T, T), lambda c, f, q: "P0002" in c and "P0002" in q),
      ("block_omit_signedoff", "=== %sT10:00:00Z\n701 Alpha Keeper CH\n702 Golf Will CH\n705 New Person CH\nHotel Rest: sign off pending cultures\n" % T,
       lambda c, f, q: "P0003" in c and "P0003" in q),
      ("same_email_roster_and_dc", "=== %sT10:00:00Z\n701 Alpha Keeper CH\n702 Golf Will CH\n703 Hotel Rest CH\nGolf Will discharged home\n" % T,
       lambda c, f, q: "P0002" in c and "P0002" in q),
      ("reply_reconsult_then_dc", "=== %sT08:00:00Z\nGolf Will discharged home\n=== %sT10:00:00Z\nGolf Will: ID consult note from 01/12 attached\n" % (T, T),
       lambda c, f, q: "P0002" in c and "P0002" in q),
      ("real_reconsult_cancels", "=== %sT08:00:00Z\nGolf Will discharged home\n=== %sT18:00:00Z\nGolf Will re-presented, ID re-consulted\n" % (T, T),
       lambda c, f, q: "P0002" in c),
      ("quoted_roster_plain", "=== %sT10:00:00Z\nsee below\nOn Mon, 30 Nov 2026, Fellow wrote:\n701 Alpha Keeper CH\n702 Golf Will CH\n704 Delta Comma CH\n" % T,
       lambda c, f, q: "P0004" not in c and "P0003" in c and "removed:" not in f),
      ("idclinic_reentry", "=== %sT10:00:00Z\nDelta Comma: ID clinic follow-up 20/12\n" % T, lambda c, f, q: "P0004" not in c)]
for tag, em, chk in FC:
    c4, f4, q4 = frun(tag, em, P1(), R1)
    ok("r4_" + tag, chk(c4, f4, q4), (sorted(c4), f4, q4))
P2 = {"P0001": rec("Alpha Keeper", "900001"), "P0002": rec("Alec Hollow", "900002", room="702"), "P0003": rec("Alec Hollows", "900003", room="703")}
c4, f4, q4 = frun("prefix", "=== %sT10:00:00Z\nAlec Hollows discharged home\n" % T, P2, "701 Alpha Keeper CH\n702 Alec Hollow CH\n703 Alec Hollows CH\n")
ok("r4_prefix_name", "P0002" in c4 and "P0003" in c4 and "P0003" in q4 and "P0002" not in q4, f4)

# ======================================================================= round 5 review: headers, name order, events, roster loop
for i, (ln, nm, exp) in enumerate([
        ("Hollow Alec discharged home", "Alec Hollow", "A"), ("Hollow Alec discharged home", "Hollow Alec", "R"),
        ("Ovid Tamber discharged home", "Tamber Ovid", "A"), ("Discharged today: Kilo Brown, Lima Grey", "Lima Grey", "R"),
        ("Discharged today: Kilo Brown, Lima Grey", "Kilo Brown", "R"), ("Discharged today: Kilo Brown, Lima Grei", "Lima Grey", "A"),
        ("Kilo Brown left AMA", "Kilo Brown", "A"), ("Kilo Brown home today", "Kilo Brown", "A"),
        ("Kilo Brown discharged 09/12", "Kilo Brown", "R"), ("Kilo Brown discharged on 9/12", "Kilo Brown", "R"),
        ("Remo Abu Zephyr discharged home", "Remo Abou Zephyr", "A"), ("Nora Al Kettle discharged home", "Nora El Kettle", "A"),
        ("Sora Home discharged", "Sora Home", "R"), ("Will Back discharged home", "Will Back", "R"), ("Hope May be discharged home", "Hope May", "A")]):
    asks_only("r5_dc_%02d" % i, ln, nm, exp, ["Alec Hollow", "Hollow Alec", "Tamber Ovid", "Kilo Brown", "Lima Grey"])
for i, ln in enumerate(["Kilo Brown: consulted ortho", "Kilo Brown: surgery re-consulted", "Kilo Brown: nephrology consulted",
                        "Kilo Brown: Psych consulted, ID not involved", "Kilo Brown: consulted ID 2 weeks ago, now off abx",
                        "Kilo Brown: we will follow up the cultures"]):
    ok("r5_not_id_event_%d" % i, matchmod.id_event_line(ln, "Kilo Brown") is None and matchmod.named_for_id(ln, "Kilo Brown") is None, ln)
for i, ln in enumerate(["Kilo Brown: nephrology and ID consulted", "Kilo Brown: ortho asked, consulted ID for the wound",
                        "Kilo Brown: ID team re-consulted"]):
    ok("r5_id_event_%d" % i, matchmod.id_event_line(ln, "Kilo Brown"), ln)
ok("r5_event_name_order", matchmod.id_event_line("Hollow Alec re-consulted", "Alec Hollow") is None)
for i, (txt, new_) in enumerate([
        ("ok\n\nFrom: Fellow Name\nSent: Monday, December 7, 2026 9:00 AM\nTo: ID Team\n\nGolf Will discharged home", "ok"),
        ("Merci\n\nLe lun. 7 déc. 2026 à 09:00, Fellow <f@example.invalid> a écrit :\nGolf Will discharged home", "Merci"),
        ("Gracias\n\nEl lun, 7 dic 2026 a las 09:00, Fellow (<f@example.invalid>) escribió:\nGolf Will discharged home", "Gracias"),
        ("Thanks\n\nOn Mon, 7 Dec 2026 at 09:00, Fellow Name <\nfellow@example.invalid> wrote:\n\nGolf Will discharged home", "Thanks"),
        ("Thanks\n&gt; Golf Will discharged home", "Thanks"), ("a\n________________\nGolf Will discharged home", "a"),
        ("a\nBegin forwarded message:\nGolf Will discharged home", "a")]):
    nw, qt = matchmod.split_quoted(txt.split("\n"))
    ok("r5_quote_cut_%d" % i, nw.strip() == new_ and "Golf Will discharged home" in qt, (nw, qt))
for tag, em, svc5, chk in [
        ("outlook_dc", "=== %sT10:00:00Z\nThanks, noted.\n\nFrom: Fellow Name\nSent: Monday, December 7, 2026 9:00 AM\nTo: ID Team\n"
         "Subject: RE: list\n\nGolf Will discharged home\n" % T, None, lambda c, f, q: "P0002" in c and "P0002" in q),
        ("outlook_roster_reentry", "=== %sT10:00:00Z\nok\n\nFrom: Fellow Name\nSent: Monday, November 30, 2026 9:00 AM\nSubject: list\n\n"
         "701 Alpha Keeper CH\n702 Golf Will CH\n703 Hotel Rest CH\n704 Delta Comma CH\n" % T, None, lambda c, f, q: "P0004" not in c),
        ("outlook_consult_reentry", "=== %sT10:00:00Z\nok\n\nFrom: Fellow Name\nSent: Monday, November 30, 2026 9:00 AM\nSubject: list\n\n"
         "Delta Comma: ID consulted for fever\n" % T, None, lambda c, f, q: "P0004" not in c),
        ("outlook_block", "=== %sT10:00:00Z\nok thanks\n\nFrom: Fellow Name\nSent: Monday, November 30, 2026 9:00 AM\nSubject: list\n\n"
         "701 Alpha Keeper CH\n702 Golf Will CH\n705 Old Person CH\n" % T, None, lambda c, f, q: "P0003" in c and "removed:" not in f),
        ("html_gt_roster", "=== %sT10:00:00Z\nThanks\n&gt; 704 Delta Comma CH\n" % T, None, lambda c, f, q: "P0004" not in c),
        ("sig", "=== %sT10:00:00Z\nGolf Will stable on Mero.\n--\nDr Fellow, ID fellow\nDischarge planning office ext 1234\n"
         "Confidential: if received in error discharge it\n" % T, None, lambda c, f, q: "P0002" in c and "removed:" not in f),
        ("rm_then_consult_yday", "=== %sT18:00:00Z\nGolf Will: ID re-consulted for new fever\n" % iso(-1),
         {"last_edit_at": iso(-1) + "T16:00:00+00:00", "patients": [],
          "removed": [{"name": "Golf Will", "mrn": "900002", "removed_at": iso(-1) + "T15:00:00+00:00"}]},
         lambda c, f, q: "P0002" not in c and "removed: Golf Will (P0002)" in f and "P0002" in q),
        ("rm_then_consult_today", "=== %sT07:00:00Z\nGolf Will: ID re-consulted for new fever\n" % T,
         {"last_edit_at": T + "T06:30:00+00:00", "patients": [], "removed": [{"name": "Golf Will", "mrn": "900002", "removed_at": T + "T06:00:00+00:00"}]},
         lambda c, f, q: "P0002" not in c and "removed: Golf Will (P0002)" in f and "P0002" in q),
        ("consult_then_rm_today", "=== %sT05:00:00Z\nGolf Will: ID re-consulted for new fever\n" % T,
         {"last_edit_at": T + "T06:30:00+00:00", "patients": [], "removed": [{"name": "Golf Will", "mrn": "900002", "removed_at": T + "T06:00:00+00:00"}]},
         lambda c, f, q: "P0002" not in c and "removed: Golf Will (P0002)" in f and "P0002" not in q),
        ("rm_then_consult_untimed", "=== %sT07:00:00\nGolf Will: ID re-consulted for new fever\n" % T,
         {"last_edit_at": T + "T06:30:00+00:00", "patients": [], "removed": [{"name": "Golf Will", "mrn": "900002", "removed_at": T + "T06:00:00+00:00"}]},
         lambda c, f, q: "P0002" not in c and "P0002" in q)]:
    c5, f5, q5 = frun(tag, em, P1(), R1) if svc5 is None else frun_svc(tag, em, P1(), R1, svc5)
    ok("r5_" + tag, chk(c5, f5, q5), (sorted(c5), f5, q5))

# ======================================================================= round 6: ask-only free text (Chris 10.12.2026)
X6 = os.path.join(W, "r6")
def xrun(tag, email, P, roster, svc=None, wards=None, asl=None, svcs=None, edits=None, wst=None, state_extra=None, yday=None):
    d = os.path.join(X6, tag); os.makedirs(d)
    st = {"version": 2, "date": iso(-1), "next_pid": 40, "observations": [], "roster_last": None, "patients": P}
    st.update(state_extra or {})
    J(os.path.join(d, "state.json"), st)
    J(os.path.join(d, "as_yday.json"), yday or {"list_date": iso(-1), "patients": []})
    J(os.path.join(d, "as.json"), {"list_date": iso(0), "patients": asl or [as_pt("Alpha Keeper", "900001", "701", [order("Mero", -5)])]})
    J(os.path.join(d, "wards.json"), wards if wards is not None else
      [ward(r["name"], r["synth"]["_room"], "(%s) stable" % dm(0), consult=False) for r in P.values() if r["active"]])
    J(os.path.join(d, "ams.json"), [])
    write(os.path.join(d, "roster.txt"), roster); write(os.path.join(d, "email.txt"), email)
    J(os.path.join(d, "svc.json"), svc or {"last_edit_at": iso(-1) + "T16:00:00+00:00", "removed": [], "patients": []})
    ex = []
    for i, o in enumerate(svcs or []):
        write(os.path.join(d, "sl%d.json" % i), o if isinstance(o, str) else json.dumps(o))
    if svcs:
        ex += ["--service-lists"] + [os.path.join(d, "sl%d.json" % i) for i in range(len(svcs))]
    if edits is not None:
        write(os.path.join(d, "edits.json"), edits if isinstance(edits, str) else json.dumps(edits)); ex += ["--edits", os.path.join(d, "edits.json")]
    if wst is not None:
        write(os.path.join(d, "wst.json"), wst if isinstance(wst, str) else json.dumps(wst)); ex += ["--ward-stats", os.path.join(d, "wst.json")]
    rc, o = run(os.path.join(I, "match.py"), os.path.join(d, "state.json"), os.path.join(d, "as.json"), os.path.join(d, "wards.json"),
                os.path.join(d, "ams.json"), os.path.join(d, "o"), "--date", arg(0), "--roster", os.path.join(d, "roster.txt"),
                "--as-yday", os.path.join(d, "as_yday.json"), "--allow-orphans", "--update-text", os.path.join(d, "email.txt"),
                os.path.join(d, "svc.json"), *ex)
    ok("r6_runs_" + tag, rc == 0, o)
    q = os.path.join(d, "o", "membership_q.json")
    return ({p["pid"] for p in J(os.path.join(d, "o", "census.json"))["patients"]}, open(os.path.join(d, "o", "flags.txt")).read(),
            J(q) if os.path.exists(q) else [])
def qpids(qs):
    return [x["pid"] for x in qs if x.get("kind") not in ("dropped", "paused", "note")]
def notes(qs):
    return [x for x in qs if x.get("kind") == "note"]
SVR = {"last_edit_at": T + "T06:30:00+00:00", "patients": [], "removed": [{"name": "Golf Will", "mrn": "900002", "removed_at": T + "T06:00:00+00:00"}]}
E0 = "=== %sT10:00:00Z\nAlpha Keeper stable\n" % T
# A: a consult verb in a question, a condition or a past stay is no ID event: no question
for tag, l in [("A1_if", "Delta Comma: ID to be re-consulted if fever recurs"), ("A2_q", "Was ID consulted for Delta Comma?"),
               ("A3_past", "Delta Comma: consulted by us last admission"), ("A4_neg", "Delta Comma: does not need to be re-consulted"),
               ("A5_wefollow_if", "Delta Comma - we will follow if readmitted"), ("A6_pending", "Delta Comma: ID re-consult pending primary team decision"),
               ("A7_q2", "Delta Comma re-consulted?"), ("A8_should", "Should Delta Comma be re-consulted? I think not")]:
    c6, f6, q6 = xrun(tag, "=== %sT10:00:00Z\n%s\n" % (T, l), P1(), R1)
    ok("r6_" + tag, "P0004" not in c6 and not qpids(q6), (f6, q6))
c6, f6, q6 = xrun("A9_if_after_rm", "=== %sT10:00:00Z\nGolf Will: ID to be re-consulted if fever recurs\n" % T, P1(), R1, svc=SVR)
ok("r6_A9_if_after_rm", "P0002" not in c6 and "removed: Golf Will (P0002)" in f6 and not qpids(q6), (f6, q6))
# a real consult after the app removal: the removal stands, one question (UTC compare across zones; equal time: none)
for tag, em, sv, want_q in [("E1_tz_midnight", "=== %sT23:30:00Z\nGolf Will: ID re-consulted for new fever\n" % iso(-1),
                             {"last_edit_at": T + "T00:30:00+02:00", "patients": [], "removed": [{"name": "Golf Will", "mrn": "900002", "removed_at": T + "T01:00:00+02:00"}]}, True),
                            ("E2_tz_before", "=== %sT22:30:00Z\nGolf Will: ID re-consulted for new fever\n" % iso(-1),
                             {"last_edit_at": T + "T00:30:00+02:00", "patients": [], "removed": [{"name": "Golf Will", "mrn": "900002", "removed_at": T + "T01:00:00+02:00"}]}, False),
                            ("F1_equal", "=== %sT06:00:00Z\nGolf Will: ID re-consulted for new fever\n" % T, SVR, False),
                            ("F2_naive", "=== %sT07:00:00\nGolf Will: ID re-consulted for new fever\n" % T, SVR, True),
                            ("F3_noheader", "Golf Will: ID re-consulted for new fever\n", SVR, True)]:
    c6, f6, q6 = xrun(tag, em, P1(), R1, svc=sv)
    ok("r6_" + tag, "P0002" not in c6 and "removed: Golf Will (P0002)" in f6 and (qpids(q6) == ["P0002"]) == want_q, (f6, q6))
ok("r6_fellow_later_item", runmod.membership_item([x for x in xrun("E1b", "=== %sT23:30:00Z\nGolf Will: ID re-consulted\n" % iso(-1), P1(), R1,
   svc={"last_edit_at": T + "T00:30:00+02:00", "patients": [], "removed": [{"name": "Golf Will", "mrn": "900002",
   "removed_at": T + "T01:00:00+02:00"}]})[2] if x["kind"] == "discharge"][0]).endswith("later email mentions ID: re-add?"))
# B: '?' in a handoff consult clause never re-enters
for tag, t in [("B1_hq", "NF %s: ID consulted? to discuss with team" % dm(0)), ("B2_hq", "%s: ID re-consulted?" % dm(0)),
               ("B3_hq", "Cs ID %s?" % dm(0)), ("B4_was", "NF %s: was ID consulted? family asking" % dm(0))]:
    ok("r6_consult_" + tag, matchmod.consult_line_date({"text": "SYNTHESIS: " + t}, iso(-9), iso(0)) is None, t)
# C: brackets, future dates: a question, never a removal
for tag, l in [("C1_br", "Golf Will discharged home (tomorrow if afebrile)"), ("C2_br", "Golf Will d/c home (not yet)"),
               ("C3_br", "Golf Will discharged (?)"), ("C4_fut", "Golf Will d/c home %s" % dm(2)), ("C5_fut", "Golf Will discharged home on %s" % dm(1)),
               ("C6_br", "Golf Will discharged home (planned, pending PICC)")]:
    c6, f6, q6 = xrun(tag, "=== %sT10:00:00Z\n%s\n" % (T, l), P1(), R1)
    ok("r6_" + tag, "P0002" in c6 and qpids(q6) == ["P0002"] and "removed:" not in f6, (f6, q6))
# D: roster blocks: a partial one ('New today:') asks nothing; a full one that omits a patient asks, removes nobody
c6, f6, q6 = xrun("D1_partial_block", "=== %sT10:00:00Z\nNew today:\n705 Echo Newman CH\n706 Foxtrot Newer CH\n707 Gamma Newest CH\n" % T, P1(), R1)
ok("r6_D1_partial_block", {"P0001", "P0002", "P0003"} <= c6 and not qpids(q6) and "not a full roster block" in f6, (f6, q6))
c6, f6, q6 = xrun("D2_block_omits", "=== %sT10:00:00Z\n701 Alpha Keeper CH\n701 Alpha Keeper CH\n703 Hotel Rest CH\n" % T, P1(), R1)
ok("r6_D2_block_omits_asks", "P0002" in c6 and qpids(q6) == ["P0002"] and "removed:" not in f6, (f6, q6))
c6, f6, q6 = xrun("D3_block_uc", "=== %sT10:00:00Z\n701 Alpha Keeper CH\n702 Golf Will (UC) CH\n703 Hotel Rest CH\n" % T, P1(), R1)
ok("r6_D3_block_uc", not qpids(q6) and "removed:" not in f6, (f6, q6))
# G / S / W / ST: malformed inputs never crash; they read as absent with a [note]
for tag, ed, chk in [("G1_null", {"edits": [None]}, "note"), ("G2_str", {"edits": ["x"]}, "note"),
                     ("G3_fields_list", {"edits": [{"kind": "plan", "pid": "P0002", "fields": [], "at": T + "T08:00:00Z"}]}, "note"),
                     ("G4_list", [1, 2], "note"), ("G5_empty", "", "note"),
                     ("G6_nodate", {"edits": [{"kind": "plan", "pid": "P0002", "fields": {"Plan": "Final note on leaving the ID list: done"}}]}, "ask"),
                     ("G7_dated", {"edits": [{"kind": "plan", "pid": "P0002", "fields": {"Plan": "Final note on leaving the ID list: done"}, "at": T + "T08:00:00Z"}]}, "removed"),
                     ("G8_at_int", {"edits": [{"kind": "plan", "pid": "P0002", "fields": {"Plan": "Final note on leaving the ID list"}, "at": 5}]}, "ask"),
                     ("G9_pid_int", {"edits": [{"kind": "plan", "pid": 2, "fields": {"Plan": "Final note on leaving the ID list"}, "at": T + "T08:00:00Z"}]}, "removed")]:   # round 7: pid 2 = P0002
    c6, f6, q6 = xrun(tag, E0, P1(), R1, edits=ed)
    ok("r6_" + tag, {"note": notes(q6) and "P0002" in c6, "ask": qpids(q6) == ["P0002"] and "P0002" in c6,
                     "removed": "P0002" not in c6, "kept": "P0002" in c6}[chk], (f6, q6))
for tag, sl, chk in [("S1_null", ["null"], "note"), ("S2_list", ["[1]"], "note"), ("S3_rmstr", [{"removed": "abc", "patients": None}], "note"),
                     ("S4_at_int", [{"removed": [{"name": "Golf Will", "mrn": "900002", "removed_at": 5}], "patients": []}], "ask"),   # round 7: no usable time asks
                     ("S5_upd_int", [{"removed": [{"name": "Golf Will", "mrn": "900002", "removed_at": T + "T08:00:00Z"}],
                                      "patients": [{"name": "Golf Will", "mrn": "900002", "updated_at": 7}]}], "removed"),
                     ("S6_empty", [""], "note"), ("S7_noat", [{"removed": [{"name": "Golf Will", "mrn": "900002"}], "patients": []}], "ask"),
                     ("S8_conflict", [{"removed": [{"name": "Golf Will", "mrn": "900002", "removed_at": T + "T08:00:00Z"}], "patients": []},
                                      {"removed": [], "patients": [{"name": "Golf Will", "mrn": "900002", "updated_at": T + "T09:00:00Z"}]},
                                      {"removed": [{"name": "Golf Will", "mrn": "900002", "removed_at": T + "T10:00:00Z"}], "patients": []}], "removed"),
                     ("S9_mixed_tz", [{"removed": [{"name": "Golf Will", "mrn": "900002", "removed_at": T + "T08:00:00Z"}],
                                       "patients": [{"name": "Golf Will", "mrn": "900002", "updated_at": T + "T09:00:00+02:00"}]}], "removed"),
                     ("S10_listed_after", [{"removed": [{"name": "Golf Will", "mrn": "900002", "removed_at": T + "T08:00:00Z"}],
                                            "patients": [{"name": "Golf Will", "mrn": "900002", "updated_at": T + "T09:00:00Z"}]}], "kept")]:
    c6, f6, q6 = xrun(tag, E0, P1(), R1, svcs=sl)
    ok("r6_" + tag, {"note": notes(q6) and "P0002" in c6, "removed": "P0002" not in c6, "kept": "P0002" in c6,
                     "ask": "P0002" in c6 and qpids(q6) == ["P0002"]}[chk], (f6, q6))
for tag, w in [("W1_null", "null"), ("W2_list", "[]"), ("W3_str", '"x"'), ("W4_rows_str", {"floors": {"status": "read", "rows": "60"}})]:
    xrun(tag, E0, P1(), R1, wst=w)
c6, f6, q6 = xrun("ST1_absent_bad", E0, P1(), R1, state_extra={"absent_runs": {"P0002": ["x", "", ""]}},
                  wst={k: {"status": "read", "rows": 10} for k in ("floors", "icu", "cardio", "neuro", "peds")},
                  wards=[ward("Alpha Keeper", "701", "(%s) ok" % dm(0), consult=False)])
ok("r6_ST1_absent_bad", notes(q6) and "P0002" in c6, q6)
c6, f6, q6 = xrun("ST2_absent_list", E0, P1(), R1, state_extra={"absent_runs": [1, 2], "absent_slots": "x"})
ok("r6_ST2_absent_list", notes(q6), q6)
ok("r6_note_item", runmod.membership_item(notes(q6)[0]).startswith("[note] State absent_runs"), q6)
# N: names
PN = lambda: {"P0001": rec("Alpha Keeper", "900001"), "P0002": rec("Ro'ed Qelvan", "900002", room="702"),
              "P0003": rec("Baby of Mirth Kettle", "900003", room="NICU3"), "P0005": rec("Mirth Kettle", "900005", room="705"),
              "P0006": rec("Kettle", "900006", room="706"), "P0008": rec("Sumo O'Nettle", "900008", removed=-9, room="708")}
RN = "701 Alpha Keeper CH\n702 Ro'ed Qelvan CH\nNICU3 Baby of Mirth Kettle CH\n705 Mirth Kettle CH\n706 Kettle CH\n"
for tag, l, want in [("N1_apos", "Roed Qelvan discharged home", ["P0002"]), ("N2_baby", "Baby of Mirth Kettle discharged home", ["P0003"]),
                     ("N3_mother", "Mirth Kettle discharged home", ["P0005"]), ("N9_baby_short", "Baby Kettle discharged home", ["P0003"]),
                     ("N7_oneil", "Sumo ONettle: ID re-consulted", ["P0008"]), ("N8_oneil2", "Sumo O'Nettle: ID re-consulted", ["P0008"])]:
    c6, f6, q6 = xrun(tag, "=== %sT10:00:00Z\n%s\n" % (T, l), PN(), RN)
    ok("r6_" + tag, sorted(qpids(q6)) == want and "removed:" not in f6 and "P0008" not in c6, (f6, q6))
# AS: re-entry only on a new drug started after the removal; no start date: a question
def asrun(tag, dorders):
    A0 = as_pt("Alpha Keeper", "900001", "701", [order("Mero", -5)])
    L = lambda n: {"list_date": iso(n), "patients": [A0]}
    D = as_pt("Delta Comma", "900004", "704", dorders) if isinstance(dorders, list) else dorders
    return xrun(tag, E0, {"P0001": rec("Alpha Keeper", "900001"), "P0004": rec("Delta Comma", "900004", removed=-9, room="704")},
                "701 Alpha Keeper CH\n", asl=[A0, D], yday=L(-1), state_extra={"as_history": [L(-3), L(-2), L(-1)], "as_snapshot": L(-1)})
for tag, od, want in [("AS1_restart", [order("Vanco", 0)], "in"), ("AS3_once_only", [order("Genta", 0, once=True)], "out"),
                      ("AS4_mixed", [order("Genta", 0, once=True), order("Vanco", -12)], "out"), ("AS6_removal_day", [order("Vanco", -9)], "out"),
                      ("AS5_no_validfrom", {"mrn": "900004", "name": "Delta Comma", "room": "704", "group": "7th floor", "age": "60", "flags": [],
                                            "once_only": False, "drugs": ["Vanco"], "standing_drugs": ["Vanco"],
                                            "orders": [{"drug": "Vanco", "once": False, "valid_from": None}]}, "ask")]:
    c6, f6, q6 = asrun(tag, od)
    ok("r6_" + tag, {"in": "P0004" in c6, "out": "P0004" not in c6 and not qpids(q6), "ask": "P0004" not in c6 and qpids(q6) == ["P0004"]}[want], (f6, q6))
# a handoff DOA after the removal on a row that tells of a transfer: a question, not a re-entry
c6, f6, q6 = xrun("DOA_transfer", E0, P1(), R1, wards=[ward(r["name"], r["synth"]["_room"], "(%s) stable" % dm(0), consult=False)
                  for r in P1().values() if r["active"]] + [ward("Delta Comma", "ICU2", "transferred from floor %s, (%s) intubated" % (dm(-2), dm(0)), doa=dmy(-2))])
ok("r6_DOA_transfer_asks", "P0004" not in c6 and qpids(q6) == ["P0004"] and "tells of a transfer" in f6, (f6, q6))
c6, f6, q6 = xrun("DOA_new_adm", E0, P1(), R1, wards=[ward(r["name"], r["synth"]["_room"], "(%s) stable" % dm(0), consult=False)
                  for r in P1().values() if r["active"]] + [ward("Delta Comma", "705", "adm %s with fever, (%s) stable" % (dm(-2), dm(0)), doa=dmy(-2))])
ok("r6_DOA_new_admission_by_name_asks", "P0004" not in c6 and [x["kind"] for x in q6 if x.get("pid") == "P0004"] == ["reentry_name"], f6)   # round 11
# one question per patient per run, even with several sources (discharge line, quoted text, block omission)
c6, f6, q6 = xrun("dedupe", "=== %sT10:00:00Z\n701 Alpha Keeper CH\n703 Hotel Rest CH\n705 Other Person CH\nGolf Will discharged home\n"
                  "On Mon, Fellow wrote:\n> Golf Will signed off\n" % T, P1(), R1)
ok("r6_one_question_per_patient", qpids(q6) == ["P0002"] and "P0002" in c6, q6)
ok("r6_quote_no_dose_no_dash", matchmod._quote("Golf Will - Mero 1 g q8h, d/c home – today") == "Golf Will Mero , d/c home today", matchmod._quote("Golf Will - Mero 1 g q8h, d/c home – today"))

# ======================================================================= round 7: structured removals, strictly
P7 = lambda: {"P0001": rec("Alpha Keeper", "900001"), "P0002": rec("Alec Hollow", "900002", room="702"), "P0003": rec("Hollow Alec", "900003", room="703"),
              "P0005": rec("Tamber Ovid", "900005", room="705"), "P0006": rec("Golf Will", "900006", room="706")}
R7 = "701 Alpha Keeper CH\n702 Alec Hollow CH\n705 Tamber Ovid CH\n706 Golf Will CH\n"
sv7 = lambda rm=(), pt=(): {"last_edit_at": T + "T06:30:00+00:00", "removed": list(rm), "patients": list(pt)}
rm6 = {"pid": "P0006", "name": "Golf Will", "mrn": "900006", "removed_at": T + "T06:00:00Z"}
for tag, kw, chk in [
        ("S1_swap_pid", {"svc": sv7([{"pid": "P0003", "name": "Hollow Alec", "mrn": "900003", "removed_at": T + "T06:00:00+00:00"}])}, lambda c, f, q: "P0002" in c and "P0003" not in c),
        ("S2_superset_manual", {"svc": sv7([{"pid": None, "name": "Tamber Ovid Hollow", "mrn": "", "removed_at": T + "T06:00:00+00:00"}])},
         lambda c, f, q: {"P0002", "P0005"} <= c and "removed:" not in f),
        ("S3_swap_other_file", {"svcs": [sv7([{"pid": "P0003", "name": "Hollow Alec", "mrn": "900003", "removed_at": T + "T06:00:00+00:00"}])]},
         lambda c, f, q: "P0002" in c and "P0003" not in c),
        ("S4_name_only_exact", {"svc": sv7([{"name": "Golf Will", "removed_at": T + "T06:00:00+00:00"}])}, lambda c, f, q: "P0006" not in c),
        ("S5_mrn_differs", {"svc": sv7([{"name": "Golf Will", "mrn": "999999", "removed_at": T + "T06:00:00+00:00"}])}, lambda c, f, q: "P0006" in c),
        ("T1_readd_earlier_tz", {"svcs": [sv7([rm6]), sv7([], [{"pid": "P0006", "name": "Golf Will", "updated_at": T + "T07:00:00+02:00"}])]}, lambda c, f, q: "P0006" not in c),
        ("T2_readd_naive_later", {"svcs": [sv7([rm6]), sv7([], [{"pid": "P0006", "name": "Golf Will", "updated_at": T + "T07:00:00"}])]}, lambda c, f, q: "P0006" in c),
        ("T3_rm_readd_rm", {"svcs": [sv7([rm6]), sv7([], [{"pid": "P0006", "updated_at": T + "T07:00:00Z"}]), sv7([dict(rm6, removed_at=T + "T08:00:00Z")])]},
         lambda c, f, q: "P0006" not in c),
        ("T4_readd_int", {"svcs": [sv7([rm6]), sv7([], [{"pid": "P0006", "updated_at": 1765000000}])]}, lambda c, f, q: "P0006" not in c),
        ("T5_rm_dateonly", {"svcs": [sv7([dict(rm6, removed_at=T)])]}, lambda c, f, q: "P0006" not in c),
        ("T6_rm_before_cutoff_other", {"svcs": [sv7([dict(rm6, removed_at=iso(-3) + "T10:00:00Z")])]}, lambda c, f, q: "P0006" in c),
        ("T7_rm_before_cutoff_today_svc", {"svc": sv7([dict(rm6, removed_at=iso(-3) + "T10:00:00Z")])}, lambda c, f, q: "P0006" in c and "removed:" not in f),
        ("T8_today_svc_at_none", {"svc": sv7([dict(rm6, removed_at=None)])}, lambda c, f, q: "P0006" in c and qpids(q) == ["P0006"]),
        ("T9_today_svc_at_int", {"svc": sv7([dict(rm6, removed_at=5)])}, lambda c, f, q: "P0006" in c and qpids(q) == ["P0006"]),
        ("T10_svc_is_list", {"svc": [1, 2]}, lambda c, f, q: "P0006" in c),
        ("T11_rm_future", {"svcs": [sv7([dict(rm6, removed_at=iso(5) + "T10:00:00Z")])]},
         lambda c, f, q: "P0006" in c and any("P0006 removed in the future" in n["text"] for n in notes(q))),
        ("T12_rm_garbage_tz", {"svcs": [sv7([dict(rm6, removed_at=T + "T06:00:00+25:00")])]}, lambda c, f, q: "P0006" in c and qpids(q) == ["P0006"])]:
    c7, f7, q7 = xrun(tag, E0, P7(), R7, **kw)
    ok("r7_" + tag, chk(c7, f7, q7), (sorted(c7), f7, q7))
ed7 = lambda at, pid="P0006", plan="Final note on leaving the ID list: done": {"edits": [{"pid": pid, "kind": "plan", "at": at, "fields": {"Plan": plan}}]}
for tag, ed, chk in [("E1_naive", ed7(T + "T06:00:00"), "removed"), ("E2_dateonly", ed7(T), "removed"), ("E3_old", ed7(iso(-4) + "T06:00:00Z"), "kept"),
                     ("E4_case_ws", ed7(T + "T06:00:00Z", plan="  FINAL NOTE on leaving the id list"), "removed"),
                     ("E5_pid_int", ed7(T + "T06:00:00Z", pid=6), "removed"), ("E7_empty_file", "", "note"),
                     ("E8_fields_none", {"edits": [{"pid": "P0006", "kind": "plan", "at": T + "T06:00:00Z", "fields": None}]}, "note"),
                     ("E9_at_list", ed7([T]), "ask")]:
    c7, f7, q7 = xrun("r7" + tag, E0, P7(), R7, edits=ed)
    ok("r7_" + tag, {"removed": "P0006" not in c7, "kept": "P0006" in c7 and "removed:" not in f7, "note": "P0006" in c7 and notes(q7),
                     "ask": "P0006" in c7 and qpids(q7) == ["P0006"]}[chk], (f7, q7))
c7, f7, q7 = xrun("r7E6_readd_after", E0, P7(), R7, edits=ed7(T + "T06:00:00Z"), svcs=[sv7([], [{"pid": "P0006", "updated_at": T + "T07:00:00Z"}])])
ok("r7_E6_readd_after", "P0006" in c7, f7)
ok("r7_note_names_file_and_pid", any("edits.json (P0006: malformed edit)" in n["text"] for n in
   notes(xrun("r7E8b", E0, P7(), R7, edits={"edits": [{"pid": "P0006", "kind": "plan", "fields": None}]})[2])))
ok("r7_pid_coerced", matchmod._pid(6) == "P0006" and matchmod._pid("P0006") == "P0006" and matchmod._pid(True) == "")
# omitted from the roster AND removed in the service list: removed by the service list, no block question
c7, f7, q7 = xrun("omitted_and_removed", "=== %sT07:00:00Z\n701 Alpha Keeper CH\n702 Alec Hollow CH\n705 Tamber Ovid CH\n" % T, P7(),
                  "701 Alpha Keeper CH\n702 Alec Hollow CH\n705 Tamber Ovid CH\n", svc=sv7([rm6]))
ok("r7_omitted_and_removed", "P0006" not in c7 and "removed: Golf Will (P0006): removed by a fellow in the service list" in f7
   and "P0006" not in qpids(q7), (f7, q7))
# handoff rows of a removed patient (removed 5 days ago)
P7h = lambda: {"P0001": rec("Alpha Keeper", "900001"), "P0006": rec("Golf Will", "900006", room="706"), "P0004": rec("Delta Comma", "900004", removed=-5, room="704")}
R7h = "701 Alpha Keeper CH\n706 Golf Will CH\n"
W7 = lambda t, doa, doc="floors", room="704": [ward("Alpha Keeper", "701", "(%s) ok" % dm(0), consult=False), ward("Golf Will", "706", "(%s) ok" % dm(0), consult=False),
                                               dict(ward("Delta Comma", room, t + " / (%s) afebrile" % dm(0), doa=doa), doc=doc)]
for tag, t, doa, doc, room, want in [("H1_icu_from_7th", "Admitted to ICU from 7th floor for septic shock. Cs ID (old tag).", dm(-2), "icu", "ICU3B", "ask"),
                                     ("H2_upgraded", "Upgraded to ICU on %s, intubated" % dm(-2), dm(-2), "icu", "ICU3B", "ask"),
                                     ("H3_transferred", "transferred from 4D for hypotension", dm(-2), "icu", "ICU3B", "ask"),
                                     ("H4_doa_same_day", "stable", dm(-5), "floors", "704", "off"), ("H5_doa_lastyear", "stable", dm(-2) + "/2025", "floors", "704", "off"),
                                     ("H6_doa_garbage", "stable", "yesterday", "floors", "704", "off"), ("H7_doa_none", "stable", None, "floors", "704", "off"),
                                     ("H8_doa_new", "new admission for pneumonia", dm(0), "floors", "704", "byname"),
                                     ("H9_shifted", "shifted to CCU after STEMI", dm(-1), "cardio", "CCU2", "ask")]:
    c7, f7, q7 = xrun("r7" + tag, E0, P7h(), R7h, wards=W7(t, doa, doc, room))
    ok("r7_" + tag, {"byname": "P0004" not in c7 and [x["kind"] for x in q7 if x.get("pid") == "P0004"] == ["reentry_name"],
                     "ask": "P0004" not in c7 and [x["kind"] for x in q7 if x.get("pid") == "P0004"] == ["doa_transfer"],
                     "off": "P0004" not in c7 and [x["kind"] for x in q7 if x.get("pid") == "P0004"] == ["reentry"], "in": "P0004" in c7}[want], (f7, q7))
# the transfer question once per removal: the next day's run from today's state asks nothing
d7 = os.path.join(X6, "r7H3_transferred", "o", "state_matched.json")
st7 = J(d7)
ok("r7_transfer_memo", st7["patients"]["P0004"].get("asked_transfer") == iso(-5), st7["patients"]["P0004"])
# AS orders
for tag, od, want in [("A1_new_drug", [order("Vanco", -1)], "in"), ("A2_removal_day", [order("Vanco", -9)], "out"),
                      ("A5_vf_int", [{"drug": "Vanco", "freq": "q8h", "valid_from": 5, "once": False}], "ask"),
                      ("A6_vf_none_mix", [{"drug": "Vanco", "freq": "q8h", "valid_from": None, "once": False}, order("Mero", -1)], "in")]:
    c7, f7, q7 = asrun("r7" + tag, od)
    ok("r7_" + tag, {"in": "P0004" in c7, "out": "P0004" not in c7 and not qpids(q7), "ask": "P0004" not in c7 and qpids(q7) == ["P0004"]}[want], (f7, q7))
# id_list: (new) kept only for the same record (pid or MRN), not a similar name
write(os.path.join(W, "ro7.txt"), "*703* Lima Member (new) CH\n")
J(os.path.join(W, "cen7.json"), {"patients": [{"pid": "P0099", "name": "Lima Member", "mrn": "999", "reentered": "x"}]})
rc, o = run(os.path.join(I, "id_list.py"), os.path.join(W, "ro7.txt"), "--state", os.path.join(M, "state.json"), "--date", iso(0),
            "--census", os.path.join(W, "cen7.json"))
ok("r7_id_list_same_record_only", rc == 0 and "703 Lima Member CH" in o and "(new)" not in o, o)

# ======================================================================= round 8: one entry, one record
P8 = lambda: {"P0001": rec("Alpha Keeper", "900001"), "P0006": rec("Golf Will", "900006", room="706"),
              "P0002": rec("Alec Hollow", "900002", removed=-5, room="702")}
R8 = "701 Alpha Keeper CH\n706 Golf Will CH\n"
AK = as_pt("Alpha Keeper", "900001", "701", [order("Mero", -5)])
YD8 = {"list_date": iso(-1), "patients": [AK]}
at8 = T + "T06:00:00+00:00"
sv8 = lambda rm=(), pt=(): {"last_edit_at": T + "T06:30:00+00:00", "removed": list(rm), "patients": list(pt)}
def cen_names(tag):
    return {(p["pid"], p["name"]) for p in J(os.path.join(X6, tag, "o", "census.json"))["patients"]}
# the registry's word-order match never re-enters or keeps off the wrong record
c8, f8, q8 = xrun("R1_as_swap_newmrn", E0, P8(), R8, asl=[AK, as_pt("Hollow Alec", "900099", "709", [order("Vanco", -1)])], yday=YD8)
ok("r8_R1_as_swap_newmrn", "P0002" not in c8 and any(n == "Hollow Alec" and p not in P8() for p, n in cen_names("R1_as_swap_newmrn")), f8)
c8, f8, q8 = xrun("R2_as_homonym_newmrn", E0, P8(), R8, asl=[AK, as_pt("Alec Hollow", "900099", "709", [order("Vanco", -1)])], yday=YD8)
ok("r8_R2_as_homonym_newmrn", "P0002" not in c8 and any(n == "Alec Hollow" and p not in P8() for p, n in cen_names("R2_as_homonym_newmrn")), f8)
c8, f8, q8 = xrun("R3_roster_swap_new", E0, P8(), R8 + "709 Hollow Alec CH\n")
ok("r8_R3_roster_swap_new", "P0002" not in c8 and [x["kind"] for x in q8 if x.get("kind") == "name_check"] == ["name_check"]
   and any(n == "Hollow Alec" for p, n in cen_names("R3_roster_swap_new"))
   and runmod.membership_item([x for x in q8 if x["kind"] == "name_check"][0]).endswith("added as a new patient; same patient?"), (f8, q8))
c8, f8, q8 = xrun("R4_handoff_swap_doa", E0, P8(), R8, wards=[ward("Alpha Keeper", "701", "(%s) ok" % dm(0), consult=False),
                  ward("Golf Will", "706", "(%s) ok" % dm(0), consult=False), ward("Hollow Alec", "709", "new adm / (%s) afebrile" % dm(0), doa=dm(-1))])
ok("r8_R4_handoff_swap_doa", "P0002" not in c8 and [x["kind"] for x in q8 if x.get("pid") == "P0002"] == ["name_check"], (f8, q8))
# structured identity
for tag, rm, chk in [("I1_stale_pid", [{"pid": "P0099", "name": "Golf Will", "mrn": "900006", "removed_at": at8}], "note"),
                     ("I2_pid_lower", [{"pid": "p0006", "name": "Golf Will", "mrn": "900006", "removed_at": at8}], "removed"),
                     ("I3_mrn_fmt", [{"name": "G Will", "mrn": " 00900-006 ", "removed_at": at8}], "removed"),
                     ("I4_name_prefix", [{"name": "Golf", "removed_at": at8}], "note"),
                     ("I6_two_entries", [{"pid": "P0099", "name": "Golf Will", "removed_at": at8}, {"pid": "P0006", "name": "Golf Will", "removed_at": at8}], "removed"),
                     ("X3_pid_spaces", [{"pid": " P0006 ", "removed_at": at8}], "removed"), ("X4_pid_str_num", [{"pid": "6", "removed_at": at8}], "removed"),
                     ("X5_pid_p6", [{"pid": "p6", "removed_at": at8}], "removed")]:
    c8, f8, q8 = xrun("r8" + tag, E0, P8(), R8, svc=sv8(rm))
    ok("r8_" + tag, {"note": "P0006" in c8 and notes(q8), "removed": "P0006" not in c8}[chk], (f8, q8))
# BLOCKER: an entry with an MRN never matches a record by its name: one entry removes one record
P5 = lambda: dict(P8(), P0007=rec("Golf Will", "", room="707"))
c8, f8, q8 = xrun("r8I5_mrn_vs_nomrn_homonym", E0, P5(), R8 + "707 Golf Will CH\n", svc=sv8([{"name": "Golf Will", "mrn": "900006", "removed_at": at8}]))
ok("r8_I5_one_entry_one_record", "P0006" not in c8 and "P0007" in c8 and f8.count("removed: ") == 1, f8)
P5b = lambda: dict(P8(), P0007=rec("Golf Will", "", room="707"))
c8, f8, q8 = xrun("r8I7_name_only_two_records", E0, P5b(), R8 + "707 Golf Will CH\n", svc=sv8([{"name": "Golf Will", "removed_at": at8}]))
ok("r8_I7_name_fits_two_asks", "P0006" in c8 and "P0007" in c8 and "removed:" not in f8 and set(qpids(q8)) == {"P0006", "P0007"}, (f8, q8))
# a pid contradicted by both the entry's name and MRN: ask, remove nobody
c8, f8, q8 = xrun("r8X1_pid_contradicted", E0, dict(P8(), P0008=rec("Hotel Rest", "900008", room="708")), R8 + "708 Hotel Rest CH\n",
                  svc=sv8([{"pid": "P0006", "name": "Hotel Rest", "mrn": "900008", "removed_at": at8}]))
ok("r8_X1_pid_contradicted_asks", "P0006" in c8 and "P0008" in c8 and "removed:" not in f8 and set(qpids(q8)) == {"P0006", "P0008"}, (f8, q8))
c8, f8, q8 = xrun("r8X2_old_pid_same_mrn", E0, dict(P8(), P0003=dict(rec("Golf Will", "900006", room="706"), active=False, archived=iso(-20),
                  archived_reason="removed by a fellow in the service list (%s)" % iso(-21))), R8,
                  svc=sv8([{"pid": "P0003", "name": "Golf Will", "mrn": "900006", "removed_at": at8}]))
ok("r8_X2_old_pid_leaves_current_alone", "P0006" in c8 and "removed:" not in f8, f8)
# Beirut dates
c8, f8, q8 = xrun("r8D1_beirut_midnight_yday", E0, P8(), R8, svc=sv8([{"pid": "P0006", "removed_at": iso(-1) + "T00:30:00+02:00"}]))
ok("r8_D1_beirut_midnight_yday", "removed: Golf Will (P0006): removed by a fellow in the service list (%s)" % iso(-1) in f8, f8)
c8, f8, q8 = xrun("r8D2_beirut_day_after_tomorrow", E0, P8(), R8, svc=sv8([{"pid": "P0006", "removed_at": iso(2) + "T01:00:00+02:00"}]))
ok("r8_D2_beirut_day_after_tomorrow", "P0006" in c8 and any("removed in the future" in n["text"] for n in notes(q8)), (f8, q8))
c8, f8, q8 = xrun("r8D3_removed_twice", E0, P8(), R8, svcs=[sv8([{"pid": "P0006", "removed_at": iso(-1) + "T09:00:00Z"}])],
                  svc=sv8([{"pid": "P0006", "removed_at": at8}], [{"pid": "P0006", "updated_at": iso(-1) + "T12:00:00Z"}]))
ok("r8_D3_removed_twice", "P0006" not in c8, f8)
c8, f8, q8 = xrun("r8D4_readd_later_file", E0, P8(), R8, svcs=[sv8([{"pid": "P0006", "removed_at": iso(-1) + "T09:00:00Z"}]),
                  sv8([], [{"pid": "P0006", "name": "Golf Will", "updated_at": iso(-1) + "T12:00:00Z"}])])
ok("r8_D4_readd_later_file", "P0006" in c8, f8)
ok("r8_pid_forms", [matchmod._pid(x) for x in ("p6", "6", " P0006 ", "p0006", 6)] == ["P0006"] * 5)
# pinned_tree: the one-argument call PR 57 makes gives the same bytes as PR 57's own helper would
import pinned_tree as _pt  # noqa: E402
ok("r8_without_listed_since_one_arg", _pt.without_listed_since({"c.json": b'{"b":1,"listed_since":"x"}', "t.txt": b"a"})
   == {"c.json": b'{"b":1}', "t.txt": b"a"})

# ======================================================================= round 9: several days, homonyms, accents, initials
S9 = os.path.join(W, "r9")
WST9 = {k: {"status": "read", "rows": v} for k, v in dict(floors=60, icu=20, cardio=15, neuro=10, peds=12).items()}
def sim_day(tag, n, state, roster, asl, prev, wards, email="", svc=None):
    d = os.path.join(S9, "%s%d" % (tag, n)); os.makedirs(d)
    st = json.loads(json.dumps(state)); st["date"] = iso(n - 1)
    J(os.path.join(d, "state.json"), st)
    J(os.path.join(d, "as_yday.json"), {"list_date": iso(n - 1), "patients": prev})
    J(os.path.join(d, "as.json"), {"list_date": iso(n), "patients": asl})
    J(os.path.join(d, "wards.json"), wards); J(os.path.join(d, "ams.json"), []); J(os.path.join(d, "wst.json"), WST9)
    write(os.path.join(d, "roster.txt"), roster)
    write(os.path.join(d, "email.txt"), email or "=== %sT07:00:00Z\nAlpha Keeper stable\n" % iso(n))
    J(os.path.join(d, "svc.json"), svc or {"last_edit_at": iso(n - 1) + "T16:00:00+00:00", "removed": [], "patients": []})
    rc, o = run(os.path.join(I, "match.py"), os.path.join(d, "state.json"), os.path.join(d, "as.json"), os.path.join(d, "wards.json"),
                os.path.join(d, "ams.json"), os.path.join(d, "o"), "--date", arg(n), "--roster", os.path.join(d, "roster.txt"),
                "--as-yday", os.path.join(d, "as_yday.json"), "--allow-orphans", "--update-text", os.path.join(d, "email.txt"),
                os.path.join(d, "svc.json"), "--ward-stats", os.path.join(d, "wst.json"))
    ok("r9_runs_%s%d" % (tag, n), rc == 0, o)
    q = os.path.join(d, "o", "membership_q.json")
    return J(os.path.join(d, "o", "state_matched.json")), open(os.path.join(d, "o", "flags.txt")).read(), (J(q) if os.path.exists(q) else []), \
        {p["pid"] for p in J(os.path.join(d, "o", "census.json"))["patients"]}
P9 = {"P0001": rec("Alpha Keeper", "900001"), "P0002": rec("Golf Will", "900002", room="702"), "P0003": rec("Hotel Rest", "900003", room="703"),
      "P0004": rec("Alec Hollow", "900004", removed=-3, room="704"), "P0005": rec("India Ink", "900005", room="705")}
S90 = {"version": 2, "next_pid": 40, "observations": [], "roster_last": None, "patients": P9, "run_stats": {"ward_rows": 117}}
AK9, II9 = as_pt("Alpha Keeper", "900001", "701", [order("Mero", -5)]), as_pt("India Ink", "900005", "705", [order("Cefe", -5)])
Wd9 = lambda n, extra=(): [ward("Alpha Keeper", "701", "(%s) ok" % dm(n), consult=False), ward("India Ink", "705", "(%s) ok" % dm(n), consult=False)] + list(extra)
R90 = "701 Alpha Keeper CH\n702 Golf Will CH\n703 Hotel Rest CH\n705 India Ink CH\n"
def named(st, nm):
    return [k for k, v in st["patients"].items() if v["name"] == nm]
# five days: an app removal, a roster line that only resembles a removed record, an absence drop, re-entries by AS and handoff
st, f9, q9, c9 = sim_day("b", 0, S90, R90, [AK9, II9], [AK9, II9], Wd9(0, [ward("Hotel Rest", "703", "(%s) ok" % dm(0), consult=False)]))
ok("r9_b_day0", {"P0001", "P0002", "P0003", "P0005"} <= c9 and st["absent_runs"]["P0002"][0] == 0, f9)
st, f9, q9, c9 = sim_day("b", 1, st, R90, [AK9, II9], [AK9, II9], Wd9(1), svc={"last_edit_at": iso(1) + "T06:30:00+00:00", "patients": [],
                         "removed": [{"pid": "P0003", "name": "Hotel Rest", "mrn": "900003", "removed_at": iso(1) + "T06:00:00+02:00"}]})
ok("r9_b_day1_app_removal_beirut_date", "P0003" not in c9 and "removed: Hotel Rest (P0003): removed by a fellow in the service list (%s)" % iso(1) in f9, f9)
R91 = R90 + "709 Hollow Alec CH\n"
st, f9, q9, c9 = sim_day("b", 2, st, R91, [AK9, II9], [AK9, II9], Wd9(2))
new9 = named(st, "Hollow Alec")
ok("r9_b_day2_one_new_record", len(new9) == 1 and new9[0] in c9 and [x["pid"] for x in q9 if x["kind"] == "name_check"] == new9
   and "P0003" not in c9 and "P0002" not in c9 and "removed: Golf Will (P0002): absent from every source" in f9, (f9, q9))
for n in (3, 4, 5):
    asl = [AK9, II9] + ([as_pt("Hotel Rest", "900003", "703", [order("Vanco", 4)])] if n >= 4 else [])
    prev = [AK9, II9] + ([as_pt("Hotel Rest", "900003", "703", [order("Vanco", 4)])] if n >= 5 else [])
    extra = [ward("Golf Will", "702", "Cs ID / (%s) febrile" % dm(n), doa=dm(4))] if n == 4 else \
            ([ward("Golf Will", "702", "(%s) ok" % dm(n), doa=dm(4), consult=False), ward("Hotel Rest", "703", "(%s) ok" % dm(n), consult=False)] if n == 5 else [])
    em = "=== %sT07:00:00Z\nHotel Rest: ID re-consulted for new fever\n" % iso(3) if n == 3 else ""
    st, f9, q9, c9 = sim_day("b", n, st, R91, asl, prev, Wd9(n, extra), email=em)
    ok("r9_b_day%d_no_duplicate" % n, named(st, "Hollow Alec") == new9 and not [x for x in q9 if x["kind"] == "name_check"], (f9, q9))
    if n == 3:
        ok("r9_b_day3_email_asks_only", "P0003" not in c9 and any(x["pid"] == "P0003" and x["kind"] == "email" for x in q9)
           and any(x["pid"] == "P0002" and x["kind"] == "roster" for x in q9), q9)
    if n == 4:
        ok("r9_b_day4_reentries", "P0003" in c9 and "re-entered: P0003 AS list" in f9 and "P0002" not in c9
           and [x["kind"] for x in q9 if x["pid"] == "P0002"] == ["reentry_name"] and "not re-entered: P0002 floors Cs ID row DOA" in f9, (f9, q9))
        # round 12: the roster question was asked on day 3 (once per removal); the DOA by name only is withheld and asked
# five days with the resembling patient in a handoff row every day: one record, one question, on the first day only
st = S90
for n in range(5):
    ex = [ward("Hotel Rest", "703", "(%s) ok" % dm(n), consult=False), ward("Golf Will", "702", "(%s) ok" % dm(n), consult=False)]
    if n:
        ex.append(ward("Hollow Alec", "709", "(%s) febrile on Vanco" % dm(n), doa=dm(1), consult=False))
    st, f9, q9, c9 = sim_day("c", n, st, R90 + ("709 Hollow Alec CH\n" if n else ""), [AK9, II9], [AK9, II9], Wd9(n, ex))
    nq = [x for x in q9 if x["kind"] == "name_check"]
    ok("r9_c_day%d" % n, len(named(st, "Hollow Alec")) == (1 if n else 0) and len(nq) == (1 if n == 1 else 0) and "P0004" not in c9, (f9, q9))
# homonyms: a removed record never shadows today's patient of the same name (either order in the state)
off9 = lambda r, d=-1: dict(r, active=False, archived=iso(d + 1), archived_reason="removed by a fellow in the service list (%s)" % iso(d))
for first in (True, False):
    pr = [("P0006", off9(rec("Golf Will", "900006", room="706"))), ("P0007", rec("Golf Will", "", room="707"))]
    c9, f9, q9 = xrun("r9H1_homonym_%s" % first, E0, dict([("P0001", rec("Alpha Keeper", "900001"))] + (pr if first else pr[::-1])),
                      "701 Alpha Keeper CH\n707 Golf Will CH\n")
    ok("r9_H1_homonym_%s" % first, "P0007" in c9 and "P0006" not in c9 and not qpids(q9) and "kept:" not in f9, (f9, q9))
c9, f9, q9 = xrun("r9H3_new_homonym", E0, {"P0001": rec("Alpha Keeper", "900001"), "P0006": off9(rec("Golf Will", "900006", room="706"), -20)},
                  "701 Alpha Keeper CH\n712 Golf Will CH\n")
h3 = [x for x in q9 if x["kind"] == "roster"]
ok("r9_H3_new_homonym_question", len(h3) == 1 and h3[0]["old_room"] == "706" and h3[0]["mrn"] == "900006"
   and "room 706, MRN 900006" in runmod.membership_item(h3[0]) and "a new patient with the same name?" in runmod.membership_item(h3[0]), q9)
# structured identity, round 9
P9s = lambda: {"P0001": rec("Alpha Keeper", "900001"), "P0006": rec("Golf Will", "900006", room="706"), "P0002": rec("Alec Hollow", "900002", removed=-5, room="702")}
R9s = "701 Alpha Keeper CH\n706 Golf Will CH\n"
for tag, recs9, roster9, svc9, chk in [
        ("H4_name_only_homonyms", dict(P9s(), P0007=rec("Golf Will", "", room="707")), R9s + "707 Golf Will CH\n", sv8([{"name": "Golf Will", "removed_at": at8}]),
         lambda c, f, q: {"P0006", "P0007"} <= c and "removed:" not in f and set(qpids(q)) == {"P0006", "P0007"}),
        ("A1_alias_vs_name", dict(P9s(), P0006=dict(rec("Golf Will", "900006", room="706"), aliases=["Golf Wills"]), P0008=rec("Golf Wills", "", room="708")),
         R9s + "708 Golf Wills CH\n", sv8([{"name": "Golf Wills", "removed_at": at8}]), lambda c, f, q: "removed:" not in f and set(qpids(q)) == {"P0006", "P0008"}),
        ("A2_alias_swapped", dict(P9s(), P0006=dict(rec("Golf Will", "900006", room="706"), aliases=["Will Golf"])), R9s,
         sv8([{"name": "Will Golf", "removed_at": at8}]), lambda c, f, q: "P0006" not in c),
        ("M1_shared_mrn", dict(P9s(), P0006=rec("Golf Will", "900010", room="706"), P0008=rec("Hotel Rest", "900010", room="708")), R9s + "708 Hotel Rest CH\n",
         sv8([{"mrn": "900010", "removed_at": at8}]), lambda c, f, q: "removed:" not in f and set(qpids(q)) == {"P0006", "P0008"}),
        ("M3_pid_and_mrn", dict(P9s(), P0006=rec("Golf Will", "900010", room="706"), P0008=rec("Hotel Rest", "900010", room="708")), R9s + "708 Hotel Rest CH\n",
         sv8([{"pid": "P0008", "name": "Hotel Rest", "mrn": "900010", "removed_at": at8}]), lambda c, f, q: "P0008" not in c and "P0006" in c),
        ("C1_stale_pid_no_mrn", {"P0001": rec("Alpha Keeper", "900001"), "P0006": rec("Hotel Rest", "", room="706"), "P0009": rec("Golf Will", "", room="709")},
         "701 Alpha Keeper CH\n706 Hotel Rest CH\n709 Golf Will CH\n", sv8([{"pid": "P0006", "name": "Golf Will", "removed_at": at8}]),
         lambda c, f, q: {"P0006", "P0009"} <= c and "removed:" not in f and set(qpids(q)) == {"P0006", "P0009"}),
        ("S1_same_file_back", P9s(), R9s, sv8([{"pid": "P0006", "name": "Golf Will", "removed_at": at8}], [{"pid": "P0006", "name": "Golf Will", "updated_at": T + "T07:00:00+00:00"}]),
         lambda c, f, q: "P0006" in c),
        ("S3_back_by_name_only", P9s(), R9s, sv8([{"pid": "P0006", "name": "Golf Will", "removed_at": at8}], [{"name": "golf  WILL", "updated_at": T + "T07:00:00+00:00"}]),
         lambda c, f, q: "P0006" in c),
        ("S4_back_other_mrn", P9s(), R9s, sv8([{"pid": "P0006", "name": "Golf Will", "removed_at": at8}], [{"name": "Golf Will", "mrn": "900099", "updated_at": T + "T07:00:00+00:00"}]),
         lambda c, f, q: "P0006" not in c),
        ("N1_ws_case", P9s(), R9s, sv8([{"name": "  gOLF\tWILL  ", "removed_at": at8}]), lambda c, f, q: "P0006" not in c),
        ("N5_middle_initial", P9s(), R9s, sv8([{"name": "Golf J. Will", "removed_at": at8}]), lambda c, f, q: "P0006" in c and notes(q))]:
    c9, f9, q9 = xrun("r9" + tag, E0, recs9, roster9, svc=svc9)
    ok("r9_" + tag, chk(c9, f9, q9), (sorted(c9), f9, q9))
PN9 = lambda: {"P0001": rec("Alpha Keeper", "900001"), "P0006": rec("Zénéa Kettle", "", room="706"),
               "P0010": rec("مايك ممبر", "", room="710"), "P0011": rec("ممبر مايك", "", room="711")}
RN9 = "701 Alpha Keeper CH\n706 Zénéa Kettle CH\n710 مايك ممبر CH\n711 ممبر مايك CH\n"
import unicodedata  # noqa: E402
for tag, entry, chk in [("N2_accent", {"name": "Zenéa KETTLE", "removed_at": at8}, lambda c, f, q, st: "P0006" not in c),
                        ("N2b_nfd", {"name": unicodedata.normalize("NFD", "ZÉNÉA  kettle"), "removed_at": at8}, lambda c, f, q, st: "P0006" not in c),
                        ("N2c_initial", {"name": "R. Kettle", "removed_at": at8}, lambda c, f, q, st: "P0006" in c and notes(q)),
                        ("N3_arabic", {"name": "مايك ممبر", "removed_at": at8}, lambda c, f, q, st: "P0010" not in c and "P0011" in c),
                        ("N4_arabic_pid", {"pid": "P0010", "name": "مايك ممبر", "removed_at": at8}, lambda c, f, q, st: "P0010" not in c),
                        ("N6_arabic_unknown", {"name": "كتل", "removed_at": at8},
                         lambda c, f, q, st: notes(q) and "no pid, MRN or name" not in notes(q)[0]["text"])]:
    c9, f9, q9 = xrun("r9" + tag, E0, PN9(), RN9, svc=sv8([entry]))
    st9 = J(os.path.join(X6, "r9" + tag, "o", "state_matched.json"))
    ok("r9_" + tag, chk(c9, f9, q9, st9) and len(st9["patients"]) == 4, (sorted(c9), f9, q9, sorted(st9["patients"])))
ok("r9_pinned_keys", _pt.LISTED_SINCE_KEYS == ("listed_since", "as_unread", "as_rows")
   and _pt.without_listed_since({"c.json": b'{"as_rows":[1],"b":1}'}) == {"c.json": b'{"b":1}'})

# ======================================================================= round 10: Arabic names at the gates, MRNs, titles, speed
AR = "مايك ممبر"
c10, f10, q10 = xrun("r10_arabic_removed_on_roster", E0, {"P0001": rec("Alpha Keeper", "900001"), "P0010": rec(AR, "", removed=-3, room="710")},
                     "701 Alpha Keeper CH\n710 %s CH\n" % AR)
st10 = J(os.path.join(X6, "r10_arabic_removed_on_roster", "o", "state_matched.json"))
ok("r10_arabic_roster_gate", "P0010" not in c10 and len(st10["patients"]) == 2 and [x["kind"] for x in q10] == ["roster"], (f10, q10))
c10, f10, q10 = xrun("r10_arabic_handoff_doa", E0, {"P0001": rec("Alpha Keeper", "900001"), "P0010": rec(AR, "", removed=-3, room="710")},
                     "701 Alpha Keeper CH\n", wards=[ward("Alpha Keeper", "701", "(%s) ok" % dm(0), consult=False),
                                                    ward(AR, "710", "new adm (%s) afebrile" % dm(0), doa=dm(-1))])
ok("r10_arabic_handoff_reenters", "P0010" in c10 and "re-entered: P0010 handoff floors Cs ID row DOA" in f10 and not qpids(q10), (f10, q10))
ok("r10_names_equal", matchmod.names_equal(AR, "مايك  ممبر") and not matchmod.names_equal(AR, "ممبر مايك")
   and matchmod.names_equal("Mr Golf Will", "Golf Will") and matchmod.names_equal("Golf Will (UC)", "golf  WILL")
   and not matchmod.names_equal("Golf J. Will", "Golf Will") and not matchmod.names_equal("Baby of Rina Oval", "Rina Oval"))
P10 = lambda: {"P0001": rec("Alpha Keeper", "900001"), "P0006": rec("Golf Will", "900006", room="706"), "P0007": rec("Hotel Rest", "900007", room="707")}
R10 = "701 Alpha Keeper CH\n706 Golf Will CH\n707 Hotel Rest CH\n"
for tag, rm, pts, chk in [
        ("name_int", [{"pid": "P0006", "name": 123, "removed_at": at8}], [], lambda c, f, q: "P0006" not in c and any("name is not text" in n["text"] for n in notes(q))),
        ("name_int_nopid", [{"name": 123, "removed_at": at8}], [], lambda c, f, q: "P0006" in c and notes(q)),
        ("name_list", [{"pid": "P0006", "name": ["Golf", "Will"], "removed_at": at8}], [], lambda c, f, q: "P0006" not in c and notes(q)),
        ("pts_name_int", [{"pid": "P0006", "name": "Golf Will", "removed_at": at8}], [{"pid": "P0006", "name": 7, "updated_at": T + "T07:00:00+00:00"}],
         lambda c, f, q: "P0006" in c and notes(q)),
        ("mrn_other_patient", [{"pid": "P0006", "name": "Golf Will", "mrn": "900007", "removed_at": at8}], [],
         lambda c, f, q: {"P0006", "P0007"} <= c and "removed:" not in f and set(qpids(q)) == {"P0006", "P0007"}),
        ("pid_title", [{"pid": "P0006", "name": "Mr Golf Will", "removed_at": at8}], [], lambda c, f, q: "P0006" not in c),
        ("pid_tag", [{"pid": "P0006", "name": "Golf Will (UC)", "removed_at": at8}], [], lambda c, f, q: "P0006" not in c),
        ("name_title_no_pid", [{"name": "Dr. Golf Will", "removed_at": at8}], [], lambda c, f, q: "P0006" not in c)]:
    c10, f10, q10 = xrun("r10_" + tag, E0, P10(), R10, svc=sv8(rm, pts))
    ok("r10_" + tag, chk(c10, f10, q10), (sorted(c10), f10, q10))
# two roster lines whose words only sort alike are two patients (first run)
c10, f10, q10 = xrun("r10_roster_two_orders", E0, {"P0001": rec("Alpha Keeper", "900001")}, "701 Alpha Keeper CH\n702 Alec Hollow CH\n703 Hollow Alec CH\n")
st10 = J(os.path.join(X6, "r10_roster_two_orders", "o", "state_matched.json"))
ok("r10_roster_two_orders", sorted(v["name"] for v in st10["patients"].values()) == sorted(["Alpha Keeper", "Alec Hollow", "Hollow Alec"])
   and [x["kind"] for x in q10] == ["name_check"] and "also on today's roster" in runmod.membership_item(q10[0]), (f10, q10))
# an exact name under another stored MRN is another patient (never merged into the record)
reg10 = matchmod.Registry({"patients": {"P0006": rec("Golf Will", "900006")}, "next_pid": 10})
ok("r10_exact_name_other_mrn", reg10.find("Golf Will", "900777")[0] == "P0006" and reg10.find("Golf Will", "900006")[0] == "P0006"
   and matchmod.Registry({"patients": {"P0006": dict(rec("Golf Will", "900006"), active=False)}, "next_pid": 10}).find("Golf Will", "900777")[0] is None)
   # round 11: the MRN skip is for off-list records only
# ten days: a removed Golf Will, a different Golf Will (later on the AS list under MRN 900777), a removal by that MRN
st = {"version": 2, "next_pid": 40, "observations": [], "roster_last": None, "run_stats": {"ward_rows": 117},
      "patients": {"P0001": rec("Alpha Keeper", "900001"), "P0006": rec("Golf Will", "900006", room="706"), "P0005": rec("India Ink", "900005", room="705")}}
R100 = "701 Alpha Keeper CH\n705 India Ink CH\n"
GB = as_pt("Golf Will", "900777", "712", [order("Vanco", 5)])
GA = as_pt("Golf Will", "900006", "706", [order("Mero", 7)])
prev = [AK9, II9]
plan = [(0, R100 + "706 Golf Will CH\n", [AK9, II9], Wd9(0, [ward("Golf Will", "706", "(%s) ok" % dm(0), consult=False)]), None),
        (1, R100 + "706 Golf Will CH\n", [AK9, II9], Wd9(1), {"last_edit_at": iso(1) + "T06:30:00+00:00", "patients": [],
                                                          "removed": [{"pid": "P0006", "name": "Golf Will", "mrn": "900006", "removed_at": iso(1) + "T06:00:00+02:00"}]}),
        (2, R100, [AK9, II9], Wd9(2), None)] + \
       [(n, R100 + "712 Golf Will CH\n", [AK9, II9], Wd9(n, [ward("Golf Will", "712", "(%s) febrile" % dm(n), doa=dm(3))]), None) for n in (3, 4)] + \
       [(n, R100 + "712 Golf Will CH\n", [AK9, II9, GB], Wd9(n, [ward("Golf Will", "712", "(%s) ok" % dm(n), doa=dm(3), consult=False)]), None) for n in (5, 6)] + \
       [(n, R100 + "712 Golf Will CH\n706 Golf Will CH\n", [AK9, II9, GB, GA], Wd9(n, [ward("Golf Will", "712", "(%s) ok" % dm(n), doa=dm(3), consult=False)]), None) for n in (7, 8)]
for n, ros, asl, wd, svc10 in plan:
    st, f10, q10, c10 = sim_day("t", n, st, ros, asl, prev, wd, svc=svc10)
    prev = asl
mrns = sorted({v.get("mrn") for v in st["patients"].values() if v["name"] == "Golf Will"})
pidB = [k for k, v in st["patients"].items() if v.get("mrn") == "900777"]
ok("r10_ten_days_two_records", mrns == ["900006", "900777"] and len(pidB) == 1, sorted((k, v["name"], v.get("mrn")) for k, v in st["patients"].items()))
st, f10, q10, c10 = sim_day("t", 9, st, R100 + "712 Golf Will CH\n706 Golf Will CH\n", [AK9, II9, GB, GA], prev, Wd9(9),
                            svc={"last_edit_at": iso(9) + "T06:30:00+00:00", "patients": [],
                                 "removed": [{"name": "Golf Will", "mrn": "900777", "removed_at": iso(9) + "T06:00:00+02:00"}]})
ok("r10_removal_by_second_mrn", pidB[0] not in c10 and "P0006" in c10 and "removed: Golf Will (%s)" % pidB[0] in f10, f10)
# speed: the exact-name index keeps find fast on a large registry
import random, time  # noqa: E402
random.seed(3)
FN = ["Kilo", "Lima", "Mike", "Oscar", "Papa", "Romeo", "Sierra", "Tango"]
LN = ["Qelvan", "Zelnar", "Ovid", "Brakk", "Tormel", "Vasko"]
big = {"P%04d" % i: {"name": "%s %s %s" % (random.choice(FN), chr(65 + i % 26) * (1 + i % 3), random.choice(LN)), "aliases": [], "mrn": "%06d" % i,
                     "active": i % 3 == 0} for i in range(2000)}
regb = matchmod.Registry({"patients": big, "next_pid": 2001})
qsb = [big["P%04d" % random.randint(0, 1999)]["name"] for _ in range(50)]
t0 = time.time()
hits = sum(1 for q in qsb if regb.find(q)[0])
ok("r10_find_indexed", hits == 50 and time.time() - t0 < 2.0, time.time() - t0)

# ======================================================================= round 11: babies, active MRNs, name-only re-entry
A11 = lambda: rec("Alpha Keeper", "900001")
asA11 = as_pt("Alpha Keeper", "900001", "701", [order("Mero", -5)])
SK11 = lambda removed=None: rec("Sora Kettle", "900010", room="710", removed=removed)
for tag, P11, ros, rm, chk in [
        ("baby_entry_name_only", {"P0001": A11(), "P0010": SK11()}, "701 Alpha Keeper CH\n710 Sora Kettle CH\n", [{"name": "Baby Sora Kettle", "removed_at": at8}],
         lambda c, f, q, st: "P0010" in c and notes(q) and "removed:" not in f),
        ("baby_of_entry", {"P0001": A11(), "P0010": SK11()}, "701 Alpha Keeper CH\n710 Sora Kettle CH\n", [{"name": "Baby of Sora Kettle", "removed_at": at8}],
         lambda c, f, q, st: "P0010" in c and notes(q)),
        ("tag_only_entry", {"P0001": A11(), "P0010": SK11()}, "701 Alpha Keeper CH\n710 Sora Kettle CH\n", [{"name": "(UC)", "removed_at": at8}],
         lambda c, f, q, st: "P0010" in c and notes(q)),
        ("title_only_entry", {"P0001": A11(), "P0010": SK11()}, "701 Alpha Keeper CH\n710 Sora Kettle CH\n", [{"name": "Dr", "removed_at": at8}],
         lambda c, f, q, st: "P0010" in c and notes(q)),
        ("mr_title_entry", {"P0001": A11(), "P0006": rec("Golf Will", "900006", room="706")}, "701 Alpha Keeper CH\n706 Golf Will CH\n",
         [{"name": "Mr. Golf Will", "removed_at": at8}], lambda c, f, q, st: "P0006" not in c),
        ("mrn_leading_zero_entry", {"P0001": A11(), "P0006": rec("Golf Will", "0900006", room="706")}, "701 Alpha Keeper CH\n706 Golf Will CH\n",
         [{"mrn": "900006", "removed_at": at8}], lambda c, f, q, st: "P0006" not in c),
        ("baby_next_to_removed_mother", {"P0001": A11(), "P0010": SK11(removed=-3)}, "701 Alpha Keeper CH\nNICU Baby Sora Kettle CH\n", [],
         lambda c, f, q, st: "P0010" not in c and any(v["name"] == "Baby Sora Kettle" and k in c for k, v in st["patients"].items())),
        ("baby_next_to_mother", {"P0001": A11(), "P0010": SK11()}, "701 Alpha Keeper CH\n710 Sora Kettle CH\nNICU Baby Sora Kettle CH\n", [],
         lambda c, f, q, st: "P0010" in c and any(v["name"] == "Baby Sora Kettle" and k in c for k, v in st["patients"].items())),
        ("roster_swap_first", {"P0001": A11(), "P0004": rec("Alec Hollow", "900004", room="704")}, "701 Alpha Keeper CH\n709 Hollow Alec CH\n704 Alec Hollow CH\n", [],
         lambda c, f, q, st: "P0004" in c and any(v["name"] == "Hollow Alec" and k in c for k, v in st["patients"].items()) and [x["kind"] for x in q] == ["name_check"]),
        ("dr_title_record", {"P0001": A11(), "P0011": rec("Dr Remo Haddle", "900011", removed=-3, room="711")}, "701 Alpha Keeper CH\n711 Remo Haddle CH\n", [],
         lambda c, f, q, st: "P0011" not in c and len(st["patients"]) == 2 and [x["kind"] for x in q] == ["roster"])]:
    c11, f11, q11 = xrun("r11_" + tag, E0, P11, ros, svc=sv8(rm))
    st11 = J(os.path.join(X6, "r11_" + tag, "o", "state_matched.json"))
    ok("r11_" + tag, chk(c11, f11, q11, st11), (sorted(c11), f11, q11))
ok("r11_baby_not_title", not matchmod.names_equal("Baby Sora Kettle", "Sora Kettle") and matchmod.names_equal("Dr. Golf Will", "Golf Will")
   and matchmod.name_key("مايك (UC)") == matchmod.name_key("مايك") != matchmod.name_key("ممبر (UC)"))
# an active record keeps main's rule for another MRN: matched, membership kept, no facts, flagged (no second record)
for tag, stored, yd in [("active_mrn_changed", "900006", "900006"), ("active_mrn_typo", "900060", "900006")]:
    c11, f11, q11 = xrun("r11_" + tag, E0, {"P0001": A11(), "P0006": rec("Golf Will", stored, room="706")}, "701 Alpha Keeper CH\n706 Golf Will CH\n",
                         asl=[asA11, as_pt("Golf Will", "900777" if tag == "active_mrn_changed" else "900006", "706", [order("Vanco", -3)])],
                         yday={"list_date": iso(-1), "patients": [asA11, as_pt("Golf Will", yd, "706", [order("Vanco", -3)])]})
    st11 = J(os.path.join(X6, "r11_" + tag, "o", "state_matched.json"))
    ok("r11_" + tag, c11 == {"P0001", "P0006"} and len(st11["patients"]) == 2 and "carries another MRN" in f11, (c11, f11))
# a malformed record (no name, None aliases) never crashes the run
P11n = {"P0001": A11(), "P0006": dict(rec("Golf Will", "900006", room="706"), name=None, aliases=[None, 3])}
c11, f11, q11 = xrun("r11_none_name_record", E0, P11n, "701 Alpha Keeper CH\n706 Golf Will CH\n")
ok("r11_none_name_record", "state record P0006 has no name" in f11, f11)
reg11 = matchmod.Registry({"patients": {"P0010": rec("مايك ممبر", "")}, "next_pid": 11})
reg11.alias("P0010", "مايك  ممبرّ")
ok("r11_alias_arabic_variant_kept", len(reg11.p["P0010"]["aliases"]) == 1, reg11.p["P0010"])
# three days: a removed record with an MRN, a Cs ID row by the same name with a new DOA (by name only: asked, withheld), then the
# AS list gives the new patient's own MRN: a new record; the removed one stays off and carries its history alone
P11 = {"P0001": rec("Alpha Keeper", "900001"), "P0006": rec("Golf Will", "900006", room="706", removed=-4), "P0005": rec("India Ink", "900005", room="705")}
st = {"version": 2, "next_pid": 40, "observations": [], "roster_last": None, "patients": P11, "run_stats": {"ward_rows": 117}}
cs11 = lambda n: ward("Golf Will", "712", "new consult, febrile (%s)" % dm(n), doa=dmy(-2))   # a DOA alone (no dated consult line)
GW11 = as_pt("Golf Will", "900777", "712", [order("Vanco", -1)])
st, f11, q11, c11 = sim_day("l", -1, st, R100, [AK9, II9], [AK9, II9], Wd9(-1, [cs11(-1)]))
ok("r11_l_day1_byname_asks", "P0006" not in c11 and [x["kind"] for x in q11 if x.get("pid") == "P0006"] == ["reentry_name"]
   and "same patient (re-add) or a new patient" in runmod.membership_item([x for x in q11 if x.get("pid") == "P0006"][0]), (f11, q11))
st, f11, q11, c11 = sim_day("l", 0, st, R100, [AK9, II9, GW11], [AK9, II9], Wd9(0, [cs11(-1)]))
new11 = [k for k, v in st["patients"].items() if v.get("mrn") == "900777"]
ok("r11_l_day2_new_record", len(new11) == 1 and new11[0] in c11 and "P0006" not in c11 and not [x for x in q11 if x.get("pid") == "P0006"], (f11, q11))
st, f11, q11, c11 = sim_day("l", 1, st, R100, [AK9, II9, GW11], [AK9, II9, GW11], Wd9(1, [cs11(-1)]))
ok("r11_l_day3_stable", "P0006" not in c11 and new11[0] in c11 and len([v for v in st["patients"].values() if v["name"] == "Golf Will"]) == 2, f11)

# ======================================================================= round 12: the withhold is for a DOA alone
MM12 = lambda **kw: dict(rec("Mike Member", "800004", removed=-9, room="704"), **kw)
R12 = "701 Alpha Keeper CH\n"
W12 = lambda mrn=None, doa=None, text=None: [ward("Alpha Keeper", "701", "(%s) ok" % dm(0), consult=False),
                                             ward("Mike Member", "712", text or "new admission (%s) febrile" % dm(0), doa=doa if doa is not None else dm(-1), mrn=mrn)]
def r12(tag, recs, wards, asl=None):
    c, f, q = xrun("r12_" + tag, E0, recs, R12, wards=wards, asl=asl)
    return c, f, q, J(os.path.join(X6, "r12_" + tag, "o", "census.json"))
for tag, recs, wards, chk in [
        ("doa_same_mrn", {"P0001": A11(), "P0004": MM12()}, W12("800004"), lambda c, f, q, cen: "P0004" in c and "re-entered: P0004 handoff floors Cs ID row DOA" in f),
        ("doa_zero_mrn", {"P0001": A11(), "P0004": MM12()}, W12("0800004"), lambda c, f, q, cen: "P0004" in c),
        ("doa_other_mrn", {"P0001": A11(), "P0004": MM12()}, W12("800999"),
         lambda c, f, q, cen: "P0004" not in c and [x["kind"] for x in q] == ["reentry_mrn"] and "carries a different MRN (800999" in runmod.membership_item(q[0])
         and "different MRN 800999" in f),
        ("doa_by_name_offlist", {"P0001": A11(), "P0004": MM12()}, W12(),
         lambda c, f, q, cen: "P0004" not in c and [x["kind"] for x in q] == ["reentry_name"] and "by name only" in runmod.membership_item(q[0])
         and any(o["pid"] == "P0004" for o in cen["cs_id_offlist"])),
        ("doa_record_without_mrn", {"P0001": A11(), "P0004": MM12(mrn="")}, W12(), lambda c, f, q, cen: "P0004" in c),
        ("consult_line_with_mrn", {"P0001": A11(), "P0004": MM12()}, W12(doa="", text="%s: ID consulted again for new fever" % dm(-1)),
         lambda c, f, q, cen: "P0004" in c and "re-entered: P0004 handoff floors Cs ID row %s" % dm(-1) in f),
        ("cs_id_line_with_mrn", {"P0001": A11(), "P0004": MM12()}, W12(doa="", text="Cs ID %s new bacteremia" % dm(-1)), lambda c, f, q, cen: "P0004" in c),
        ("reason_none_asks", {"P0001": A11(), "P0004": MM12(archived_reason=None)}, W12(), lambda c, f, q, cen: "P0004" not in c and [x["kind"] for x in q] == ["reentry_name"]),
        ("mrn_list_no_crash", {"P0001": A11(), "P0004": MM12(mrn=["a"])}, W12(), lambda c, f, q, cen: "MRN that is not text" in f),
        ("archived_int_no_crash", {"P0001": A11(), "P0004": MM12(archived=5)}, W12(), lambda c, f, q, cen: "archive date that is not text" in f),
        ("asked_malformed_no_crash", {"P0001": A11(), "P0004": MM12(asked_byname=["x"], asked_on=5)}, W12(), lambda c, f, q, cen: [x["kind"] for x in q] == ["reentry_name"])]:
    c12, f12, q12, cen12 = r12(tag, recs, wards)
    ok("r12_" + tag, chk(c12, f12, q12, cen12), (sorted(c12), f12, q12))
asM12 = as_pt("Mike Member", "800004", "712", [order("Vanco", -1)])
c12, f12, q12 = xrun("r12_as_standing_same_mrn", E0, {"P0001": A11(), "P0004": MM12()}, R12, asl=[asA11, asM12],
                     yday={"list_date": iso(-1), "patients": [asA11]})
ok("r12_as_standing_reenters_with_mrn", "P0004" in c12 and "re-entered: P0004 AS list" in f12, f12)

# ======================================================================= round 13: a later row's re-entry wins; a different MRN asks
def W13(t1, t2, doa1=None, doa2=None):
    w1 = ward("Mike Member", "712", t1, doa=doa1 if doa1 is not None else dm(-1))
    w2 = dict(ward("Mike Member", "ICU3", t2, doa=doa2 if doa2 is not None else ""), doc="icu")
    return [ward("Alpha Keeper", "701", "(%s) ok" % dm(0), consult=False), w1, w2]
def clean13(c, f, q, cen, tag):
    pk = open(os.path.join(X6, "r12_" + tag, "o", "packets.txt")).read()
    return ("P0004" in c and not any(o["pid"] == "P0004" for o in cen["cs_id_offlist"]) and not [x for x in q if x.get("pid") == "P0004"]
            and "not re-entered: P0004" not in f and "re-entered: P0004 handoff icu" in f and "=== OFFLIST P0004" not in pk)
for tag, recs, wards, chk in [
        ("h2_withheld_then_cl", {"P0001": A11(), "P0004": MM12()}, W13("new admission (%s) febrile" % dm(0), "Cs ID %s new fever" % dm(-1)),
         lambda c, f, q, cen: clean13(c, f, q, cen, "h2_withheld_then_cl")),
        ("h5_noevent_then_cl", {"P0001": A11(), "P0004": MM12()}, W13("(%s) ok" % dm(0), "Cs ID %s new fever" % dm(-1), doa1=dm(-20)),
         lambda c, f, q, cen: clean13(c, f, q, cen, "h5_noevent_then_cl")),
        ("c_other_mrn_with_cl", {"P0001": A11(), "P0004": MM12()}, W12("800999", text="Cs ID %s new fever" % dm(-1)),
         lambda c, f, q, cen: "P0004" not in c and [x["kind"] for x in q] == ["reentry_mrn"] and "different MRN 800999" in f),
        ("c2_other_mrn_cl_no_doa", {"P0001": A11(), "P0004": MM12()}, W12("800999", doa="", text="Cs ID %s new fever" % dm(-1)),
         lambda c, f, q, cen: "P0004" not in c and [x["kind"] for x in q] == ["reentry_mrn"]),
        ("reason_empty_asks", {"P0001": A11(), "P0004": MM12(archived_reason="")}, W12(),
         lambda c, f, q, cen: "P0004" not in c and [x["kind"] for x in q] == ["reentry_name"]),
        ("reason_legacy_asks", {"P0001": A11(), "P0004": MM12(archived_reason="not on today's ID Active Patients list")}, W12(),
         lambda c, f, q, cen: "P0004" not in c and [x["kind"] for x in q] == ["reentry_name"])]:
    c13, f13, q13, cen13 = r12(tag, recs, wards)
    ok("r13_" + tag, chk(c13, f13, q13, cen13), (sorted(c13), f13, q13))

# ======================================================================= round 14: a different MRN always asks; validate_synth gate
SO14 = os.path.join(W, "synth14.py")
write(SO14, "SYNTH = {}\nSIGNED_OFF = {}\n")
def vs14(tag):
    r = subprocess.run([sys.executable, os.path.join(I, "validate_synth.py"), SO14, os.path.join(X6, "r12_" + tag, "o", "census.json"), iso(0)],
                       capture_output=True, text=True)
    return r.stdout + r.stderr
for tag in ("h2_withheld_then_cl", "h5_noevent_then_cl"):
    out14 = vs14(tag)
    ok("r14_%s_validate_synth_no_signed_off" % tag, "missing entry for P0004" in out14 and "SIGNED_OFF needs a one-liner" not in out14, out14)
def W14(first, second):
    return [ward("Alpha Keeper", "701", "(%s) ok" % dm(0), consult=False), first, second]
fl14 = ward("Mike Member", "712", "new admission (%s) febrile" % dm(0), doa=dm(-1), mrn="800999")
icu14 = dict(ward("Mike Member", "ICU3", "Cs ID %s new fever" % dm(-1), doa=""), doc="icu")
# ======================================================================= round 15: one decision per removed record, any row order
# Every order of 2 to 4 handoff rows naming the same removed record (MRN 800004), each row in its own doc, gives the
# same census, off-list, questions and flags, and the outcome the decision table gives (match.handoff_decide).
import itertools  # noqa: E402
def _h15(doc, room, text, doa="", mrn=None, name="Mike Member"):
    return dict(ward(name, room, text, doa=doa, mrn=mrn), doc=doc)
OPT15 = {   # option -> (row maker by doc, its evidence for the oracle)
    "same":    (lambda d: _h15(d, "712", "new admission (%s) febrile" % dm(0), doa=dm(-1), mrn="800004"), "doa_same"),
    "diff":    (lambda d: _h15(d, "713", "new admission (%s) febrile" % dm(0), doa=dm(-1), mrn="800999"), "diff"),
    "diff_cl": (lambda d: _h15(d, "714", "Cs ID %s new fever" % dm(-1), mrn="800998"), "diff"),
    "doa":     (lambda d: _h15(d, "715", "new admission (%s) febrile" % dm(0), doa=dm(-1)), "doa"),
    "cl":      (lambda d: _h15(d, "716", "Cs ID %s new fever" % dm(-1)), "cl"),
    "tr":      (lambda d: _h15(d, "717", "transferred from ICU (%s)" % dm(0), doa=dm(-1)), "tr"),
    "stay":    (lambda d: _h15(d, "718", "(%s) afebrile" % dm(0)), "stay"),
    # round 16: the record's name words swapped (a name check, never a re-entry by itself)
    "swap":    (lambda d: _h15(d, "719", "new admission (%s) febrile" % dm(0), doa=dm(-1), name="Member Mike"), "swap"),
}
DOCS15 = ["floors", "icu", "cardio", "neuro"]
EM15 = E0 + "=== %sT07:00:00Z\nMike Member: ID re-consulted for new fever\n" % iso(0)
RO15 = R12 + "704 Mike Member CH\n"
LEG = lambda m: {m: iso(-9), "asked_on": iso(-1)}           # an older state: one shared asked_on (migrated)
NEW = lambda m: {m: iso(-9), m + "_on": iso(-1)}            # round 18: one asked-on date per memo
CTX15 = {None: (R12, E0, {}),   # round 16: the same rows with the record on today's roster, or named for ID in an update email
         "roster": (RO15, E0, {}),
         "email": (R12, EM15, {}),
         # rounds 17, 18: a question already asked on an earlier day for this removal (its memo is set)
         "memo": (R12, E0, LEG("asked_mrn")),
         "memo_email": (R12, EM15, LEG("asked_mrn")),
         "roster_rmemo": (RO15, E0, NEW("asked_roster")),
         "roster_mmemo": (RO15, E0, NEW("asked_mrn")),
         "roster_rmemo_leg": (RO15, E0, LEG("asked_roster")),
         "tmemo": (R12, E0, NEW("asked_transfer")),
         "bmemo": (R12, E0, LEG("asked_byname")),
         "smemo": (R12, E0, NEW("asked_reentry"))}
MEMO_OF = {"reentry_mrn": "asked_mrn", "reentry_name": "asked_byname", "doa_transfer": "asked_transfer", "reentry": "asked_reentry", "roster": "asked_roster"}
def oracle15(opts, ctx=None):
    """(outcome, question kind or None, off-list?) by the decision table (match.handoff_decide), rounds 16 to 18: a name
    check always stays (asked first, or after a re-entry drops a roster or email question); the different-MRN question
    replaces a roster or email question; a question whose memo holds this removal from an earlier day is not asked."""
    ev = {OPT15[o][1] for o in opts} - {"swap"}
    swap = "swap" in opts
    ro, em, memos = CTX15[ctx][0] == RO15, CTX15[ctx][1] == EM15, CTX15[ctx][2]
    blocked = lambda k: MEMO_OF.get(k) in memos
    pre = ("roster" if not blocked("roster") else None) if ro else ("email" if em else None)   # asked before the handoff step
    nc = "name_check" if swap and not (ro and not blocked("roster")) and not em else None    # pass 1, unless a question came first
    if not ev:
        return "kept", pre or nc, False
    if "diff" in ev:
        kind = "reentry_mrn"
    elif "cl" in ev:
        kind = "reenter"
    elif ev & {"doa", "doa_same"}:
        kind = "reenter" if "doa_same" in ev else "reentry_name"
    else:
        kind = "doa_transfer" if "tr" in ev else "reentry"
    if kind == "reenter":
        return "reenter", "name_check" if swap else None, False
    if blocked(kind):
        return "kept", pre or nc, True
    if kind == "reentry_mrn" and pre:
        return "kept", "reentry_mrn", True
    return "kept", pre or nc or kind, True
MEMO_KIND = {"roster": "asked_roster", "doa_transfer": "asked_transfer", "reentry": "asked_reentry", "reentry_name": "asked_byname",
             "reentry_mrn": "asked_mrn"}
def memo_inv(d, day):
    """Round 19: for every record, a memo is set on this day exactly when a question of its kind is in the final list,
    with the removal date that question names."""
    o = os.path.join(d, "o"); qp = os.path.join(o, "membership_q.json")
    q = J(qp) if os.path.exists(qp) else []
    want = {(x["pid"], MEMO_KIND[x["kind"]], x.get("removed_on")) for x in q if x.get("kind") in MEMO_KIND}
    got = {(pid, m, r.get(m)) for pid, r in J(os.path.join(o, "state_matched.json"))["patients"].items() for m in MEMO_KIND.values()
           if r.get(m + "_on") == iso(day)}
    return want == got
def key15(d):
    o = os.path.join(d, "o")
    cen = J(os.path.join(o, "census.json")); qp = os.path.join(o, "membership_q.json")
    q = J(qp) if os.path.exists(qp) else []
    pt = [{k: v for k, v in x.items() if k in ("pid", "room", "room_source", "fellow", "reentered")} for x in cen["patients"] if x["pid"] == "P0004"]
    sm = J(os.path.join(o, "state_matched.json"))["patients"].get("P0004") or {}
    memos = {k: v for k, v in sm.items() if k.startswith(("asked_", "memo_prev", "name_q", "reentered"))}
    return json.dumps([pt, memos, [{k: v for k, v in x.items() if k != "row"} for x in cen["cs_id_offlist"]],
                       [{k: v for k, v in x.items() if k != "ts"} for x in q if x.get("pid") == "P0004"],
                       sorted(l for l in open(os.path.join(o, "flags.txt")).read().splitlines() if "P0004" in l)], sort_keys=True)
def rerun15(tag, src=None, suffix="_rerun", day=0):
    """Run match.py again on the inputs of run `tag`, from the state_matched.json of run `src` (default: `tag` itself, a
    same-day re-run), on day `day` (1: the next day)."""
    d = os.path.join(X6, tag); d2 = os.path.join(X6, (src or tag) + suffix)
    shutil.copytree(d, d2); shutil.rmtree(os.path.join(d2, "o"))
    J(os.path.join(d2, "state.json"), J(os.path.join(X6, src or tag, "o", "state_matched.json")))
    rc, o = run(os.path.join(I, "match.py"), *(os.path.join(d2, f) for f in ("state.json", "as.json", "wards.json", "ams.json")),
                os.path.join(d2, "o"), "--date", arg(day), "--roster", os.path.join(d2, "roster.txt"), "--as-yday", os.path.join(d2, "as_yday.json"),
                "--allow-orphans", "--update-text", os.path.join(d2, "email.txt"), os.path.join(d2, "svc.json"))
    return rc, o, d2
CASES15 = ([(c, None) for size in (1, 2, 3) for c in itertools.combinations(sorted(OPT15), size)]
           + [(c, None) for c in itertools.combinations(sorted(set(OPT15) - {"swap"}), 4)]
           + [(c, ctx) for ctx in sorted(k for k in CTX15 if k) for size in (1, 2) for c in itertools.combinations(sorted(OPT15), size)])
n15, bad15, seen15 = 0, [], {}
for opts, ctx in CASES15:
    size, keys, want = len(opts), set(), oracle15(opts, ctx)
    for perm in itertools.permutations(range(size)):
        n15 += 1
        tag = "p15_%d" % n15
        rows = [ward("Alpha Keeper", "701", "(%s) ok" % dm(0), consult=False)] + [OPT15[opts[k]][0](DOCS15[k]) for k in perm]
        c15, f15, q15 = xrun("r12_" + tag, CTX15[ctx][1], {"P0001": A11(), "P0004": MM12(**CTX15[ctx][2])}, CTX15[ctx][0], wards=rows)
        cen15 = J(os.path.join(X6, "r12_" + tag, "o", "census.json"))
        keys.add(key15(os.path.join(X6, "r12_" + tag)))
        qk = [x["kind"] for x in q15 if x.get("pid") == "P0004"]
        got = ("reenter" if "P0004" in c15 else "kept", qk[0] if len(qk) == 1 else (None if not qk else qk),
               [x["pid"] for x in cen15["cs_id_offlist"]] == ["P0004"])
        if not memo_inv(os.path.join(X6, "r12_" + tag), 0):
            bad15.append((opts, ctx, [opts[k] for k in perm], "memo invariant"))
        kept_fl = [l for l in f15.splitlines() if l.startswith("not re-entered") and "P0004" in l and "name words" not in l]
        asked_fl = [l for l in f15.splitlines() if "P0004" in l and l.endswith(": asked")]
        if got != want or ("P0004" in c15 and kept_fl) or len(asked_fl) != (1 if want[1] in ("reentry_mrn", "reentry_name", "doa_transfer", "name_check", "email") else 0):
            bad15.append((opts, ctx, [opts[k] for k in perm], got, want))
        seen15.setdefault("%s_%s|%s" % (want[0], want[1] or "none", ctx or "plain"), "r12_" + tag)
    if len(keys) != 1:
        bad15.append((opts, ctx, "order-dependent", len(keys)))
ok("r15_permutations_order_independent_and_table", not bad15 and n15 > 1800, (n15, bad15[:6]))
print("r15 permutations run: %d" % n15)
ok("r15_every_outcome_seen", {"reenter_none", "kept_reentry_mrn", "kept_reentry_name", "kept_doa_transfer", "kept_reentry", "kept_name_check",
                              "kept_roster", "kept_email"} <= {k.split("|")[0] for k in seen15},
   sorted(seen15))
for want, tag in sorted(seen15.items()):
    # rounds 16 to 18: a same-day re-run from the run's own state gives the same census, off-list, questions, flags and
    # memos; the next day gives the same result after the re-run as after the first run (nobody silently left off)
    rc, o, d2 = rerun15(tag)
    want = want.replace("|", "_")
    ok("r15_rerun_same_day_%s" % want, rc == 0 and key15(d2) == key15(os.path.join(X6, tag)), (o[-800:] if rc else (key15(os.path.join(X6, tag)), key15(d2))))
    rc1, o1, n1 = rerun15(tag, suffix="_next", day=1)
    rc2, o2, n2 = rerun15(tag, src=tag + "_rerun", suffix="_next", day=1)
    ok("r15_next_day_after_rerun_%s" % want, rc1 == 0 and rc2 == 0 and key15(n1) == key15(n2), (o1[-400:], o2[-400:]) if rc1 or rc2 else (key15(n1), key15(n2)))
    rc3, o3, n3 = rerun15(tag, src=tag + "_next", suffix="_d2", day=2)   # round 19: the memo invariant over 3 days
    ok("r19_memo_invariant_3_days_%s" % want, rc3 == 0 and memo_inv(os.path.join(X6, tag), 0) and memo_inv(n1, 1) and memo_inv(n3, 2),
       o3[-400:] if rc3 else [memo_inv(os.path.join(X6, tag), 0), memo_inv(n1, 1), memo_inv(n3, 2)])
q15 = J(os.path.join(X6, seen15["kept_reentry_mrn|plain"], "o", "membership_q.json"))
ok("r15_reentry_mrn_wording", "carries a different MRN (8009" in runmod.membership_item(q15[0])
   and "back on the list today by that row" in runmod.membership_item(q15[0]), q15)
c14, f14, q14, cen14 = r12("r14_name_check_then_cl", {"P0001": A11(), "P0004": MM12()},
                           W14(ward("Member Mike", "712", "(%s) ok" % dm(0), doa=dm(-1)), ward("Mike Member", "714", "new admission (%s)" % dm(0), doa=dm(-1)))
                           + [icu14])   # name_check, then a withheld DOA row (off-list), then a re-entering row
ok("r14_name_check_flag_and_question_stay", "P0004" in c14 and [x["kind"] for x in q14] == ["name_check"]   # round 17: restored
   and "does not carry the record's name words: asked" in f14 and "re-entered: P0004 handoff icu" in f14, (sorted(c14), f14, q14))
for rs in ("", None, "not on today's ID Active Patients list"):
    asM14 = as_pt("Mike Member", "800004", "712", [order("Vanco", -12)])
    tg = "r14_as_keeps_reason_%s" % ("none" if rs is None else ("empty" if rs == "" else "legacy"))
    c14, f14, q14 = xrun(tg, E0, {"P0001": A11(), "P0004": MM12(archived_reason=rs)}, R12, asl=[asA11, asM14],
                         wards=[ward("Alpha Keeper", "701", "(%s) ok" % dm(0), consult=False)],
                         yday={"list_date": iso(-1), "patients": [asA11, asM14]})
    st14 = J(os.path.join(X6, tg, "o", "state_matched.json"))["patients"]["P0004"]
    ok(tg, "P0004" not in c14 and st14.get("archived_reason") == rs and st14.get("archived") == MM12()["archived"], (f14, st14))
# round 16: a re-entry by a later step takes back the earlier steps' kept-off question and flag
R16 = R12 + "704 Mike Member CH\n"
E16 = E0 + "=== %sT07:00:00Z\nMike Member: ID re-consulted for new fever\n" % iso(0)
H16 = [ward("Alpha Keeper", "701", "(%s) ok" % dm(0), consult=False), ward("Mike Member", "712", "Cs ID %s new fever" % dm(-1))]
H16d = [ward("Alpha Keeper", "701", "(%s) ok" % dm(0), consult=False), ward("Mike Member", "712", "new admission (%s)" % dm(0), doa=dm(-1), mrn="800999")]
asM16 = as_pt("Mike Member", "800004", "712", [order("Vanco", -1)])
for tag, em, ro, wd, asl, want in [("roster_handoff", E0, R16, H16, None, "reenter"), ("email_handoff", E16, R12, H16, None, "reenter"),
                                   ("roster_as", E0, R16, None, [asA11, asM16], "reenter"), ("email_as", E16, R12, None, [asA11, asM16], "reenter"),
                                   ("roster_diff_mrn", E0, R16, H16d, None, "reentry_mrn"), ("email_diff_mrn", E16, R12, H16d, None, "reentry_mrn")]:
    c16, f16, q16 = xrun("r16_" + tag, em, {"P0001": A11(), "P0004": MM12()}, ro, asl=asl,
                         wards=wd or [ward("Alpha Keeper", "701", "(%s) ok" % dm(0), consult=False)], yday={"list_date": iso(-1), "patients": [asA11]})
    qk = [x["kind"] for x in q16 if x.get("pid") == "P0004"]
    if want == "reenter":
        ok("r16_" + tag, "P0004" in c16 and not qk and "not re-entered" not in f16 and "re-entered: P0004" in f16, (sorted(c16), f16, q16))
    else:
        ok("r16_" + tag, "P0004" not in c16 and qk == ["reentry_mrn"] and "carries a different MRN 800999" in f16, (sorted(c16), f16, q16))
# round 17 D1: the different-MRN question already asked on an earlier day (memo set): the record keeps today's other question
MEMO17 = {"asked_mrn": iso(-9), "asked_on": iso(-1)}
diff17 = ward("Mike Member", "712", "new admission (%s)" % dm(0), doa=dm(-1), mrn="800999")
nod17 = as_pt("Mike Member", "800004", "712", [{"drug": "Vanco", "freq": "q12h", "once": False}])   # an order with no valid_from
for tag, em, rows, asl, want, fl in [
        ("memo_email", E16, [diff17], None, "email", "update email"),
        ("memo_as_nodate", E0, [diff17], [asA11, nod17], "as_nodate", "orders that carry no start date"),
        ("memo_swap", E0, [diff17, dict(ward("Member Mike", "714", "(%s) ok" % dm(0), doa=dm(-1)), doc="icu")], None, "name_check", "name words")]:
    c17, f17, q17 = xrun("r17_" + tag, em, {"P0001": A11(), "P0004": MM12(**MEMO17)}, R12, asl=asl,
                         wards=[ward("Alpha Keeper", "701", "(%s) ok" % dm(0), consult=False)] + rows, yday={"list_date": iso(-1), "patients": [asA11]})
    ok("r17_d1_" + tag, "P0004" not in c17 and [x["kind"] for x in q17 if x.get("pid") == "P0004"] == [want]
       and fl in f17 and "different MRN" not in f17, (sorted(c17), f17, q17))
# round 17 D2: a swapped-name row next to a row that re-enters the record: the name check stays
c17, f17, q17 = xrun("r17_d2", E0, {"P0001": A11(), "P0004": MM12()}, R12, wards=[ward("Alpha Keeper", "701", "(%s) ok" % dm(0), consult=False),
                     dict(ward("Member Mike", "ICU2", "new admission (%s)" % dm(0), doa=dm(-1)), doc="icu"), ward("Mike Member", "712", "Cs ID %s new fever" % dm(-1))])
ok("r17_d2_name_check_kept_on_reentry", "P0004" in c17 and [x["kind"] for x in q17] == ["name_check"] and "name words: asked" in f17, (f17, q17))
# round 17 D3: on today's roster (room 704, fellow CH) and back by a dated consult row in room 712, with an AS row (no new
# order): the roster's room and fellow; a same-day re-run from the run's own state gives the same census, questions and flags
asM17 = as_pt("Mike Member", "800004", "", [order("Vanco", -20)])
c17, f17, q17 = xrun("r17_d3", E0, {"P0001": A11(), "P0004": MM12()}, R16, asl=[asA11, asM17], wards=H16,
                     yday={"list_date": iso(-1), "patients": [asA11, asM17]})
p17 = [x for x in J(os.path.join(X6, "r17_d3", "o", "census.json"))["patients"] if x["pid"] == "P0004"]
ok("r17_d3_roster_room_and_fellow", p17 and p17[0]["room"] == "704" and p17[0]["fellow"] == "CH" and not q17, (p17, f17, q17))
rc, o, d17 = rerun15("r17_d3")
def full17(d):
    o = os.path.join(d, "o"); cen = J(os.path.join(o, "census.json")); qp = os.path.join(o, "membership_q.json")
    return (cen["patients"], [{k: v for k, v in x.items() if k != "row"} for x in cen["cs_id_offlist"]],
            J(qp) if os.path.exists(qp) else [], open(os.path.join(o, "flags.txt")).read())
ok("r17_d3_rerun_identical", rc == 0 and full17(d17) == full17(os.path.join(X6, "r17_d3")), (o[-600:], full17(d17)[3], full17(os.path.join(X6, "r17_d3"))[3]))
# id_list keeps (new) from the re-run census
write(os.path.join(d17, "ro.txt"), "*701* Alpha Keeper CH\n*704* Mike Member (new) CH\n")
rc, o = run(os.path.join(I, "id_list.py"), os.path.join(d17, "ro.txt"), "--state", os.path.join(d17, "state.json"), "--date", iso(0),
            "--census", os.path.join(d17, "o", "census.json"))
ok("r17_id_list_new_from_rerun_census", rc == 0 and "Mike Member (new)" in o, o)
# state_new.json (state_io finalize) carries the re-entry marker; the absence counter holds nothing for the re-entered record
sys.path.insert(0, I)
import state_io  # noqa: E402
write(os.path.join(W, "fin17.py"), "E = {'pendings': [], 'issues': [], 'abx_other': []}\nSYNTH = {'P0001': dict(E), 'P0004': dict(E)}\nSIGNED_OFF = {}\n")
state_io.finalize(os.path.join(X6, "r17_d3", "o", "state_matched.json"), os.path.join(W, "fin17.py"), os.path.join(X6, "r17_d3", "o", "census.json"),
                  "MISSING", iso(0), os.path.join(W, "state_new17.json"))
sn17 = J(os.path.join(W, "state_new17.json"))
ok("r17_state_new_carries_marker", sn17["patients"]["P0004"].get("reentered_on") == iso(0) and sn17["patients"]["P0004"].get("reentered_by")
   and "P0004" not in (sn17.get("absent_runs") or {}), (sn17["patients"]["P0004"], sn17.get("absent_runs")))
# an app removal today and a dated consult row today for the same record: the removal holds
svc17 = {"last_edit_at": iso(0) + "T08:00:00+00:00", "patients": [],
         "removed": [{"pid": "P0004", "name": "Mike Member", "mrn": "800004", "removed_at": iso(0) + "T07:00:00+00:00"}]}
c17, f17, q17 = xrun("r17_app_removal_and_cl", E0, {"P0001": A11(), "P0004": rec("Mike Member", "800004", room="704")}, R16, svc=svc17,
                     wards=[ward("Alpha Keeper", "701", "(%s) ok" % dm(0), consult=False), ward("Mike Member", "712", "Cs ID %s new fever" % dm(0))])
ok("r17_app_removal_same_day_holds", "P0004" not in c17 and "removed: Mike Member (P0004)" in f17 and "re-entered: P0004" not in f17, (f17, q17))

# round 18 D1: on today's roster with the roster question asked on an earlier day, plus one handoff row: the handoff
# question; the same-day re-run asks it again (the memos as they stood before the run), and the next day is the same after
# the re-run as after the first run
RM18 = NEW("asked_roster")
for tag, row, want in [("transfer", ward("Mike Member", "712", "transferred from ICU (%s)" % dm(0), doa=dm(-1)), "doa_transfer"),
                       ("same_stay", ward("Mike Member", "712", "(%s) afebrile" % dm(0)), "reentry"),
                       ("doa_no_mrn", ward("Mike Member", "712", "new admission (%s)" % dm(0), doa=dm(-1)), "reentry_name")]:
    t18 = "r18_d1_" + tag
    c18, f18, q18 = xrun(t18, E0, {"P0001": A11(), "P0004": MM12(**RM18)}, RO15, wards=[ward("Alpha Keeper", "701", "(%s) ok" % dm(0), consult=False), row])
    rc, o, d18 = rerun15(t18)
    rc1, o1, n1 = rerun15(t18, suffix="_next", day=1)
    rc2, o2, n2 = rerun15(t18, src=t18 + "_rerun", suffix="_next", day=1)
    ok(t18, [x["kind"] for x in q18] == [want] and rc == rc1 == rc2 == 0 and key15(d18) == key15(os.path.join(X6, t18)) and key15(n1) == key15(n2),
       (q18, key15(d18), key15(os.path.join(X6, t18))))
# round 18 D2: the different-MRN question asked on an earlier day, on today's roster, a row with another MRN: the roster
# question only (the different-MRN question is not asked a second time for this removal), and the same on a re-run
t18 = "r18_d2"
c18, f18, q18 = xrun(t18, E0, {"P0001": A11(), "P0004": MM12(**NEW("asked_mrn"))}, RO15, wards=[ward("Alpha Keeper", "701", "(%s) ok" % dm(0), consult=False), diff17])
rc, o, d18 = rerun15(t18)
ok("r18_d2_mrn_question_once_per_removal", [x["kind"] for x in q18] == ["roster"] and "different MRN" not in f18 and rc == 0
   and key15(d18) == key15(os.path.join(X6, t18)), (q18, f18))
# round 18 D3: a roster line with the removed record's words swapped: a new record and a name check; the same-day re-run
# asks it again
t18 = "r18_d3"
c18, f18, q18 = xrun(t18, E0, {"P0001": A11(), "P0004": MM12()}, R12 + "709 Member Mike CH\n")
rc, o, d18 = rerun15(t18)
def nq18(d):
    qp = os.path.join(d, "o", "membership_q.json")
    return ([{k: v for k, v in x.items()} for x in (J(qp) if os.path.exists(qp) else [])],
            [l for l in open(os.path.join(d, "o", "flags.txt")).read().splitlines() if "Member Mike" in l])
ok("r18_d3_roster_name_check_on_rerun", [x["kind"] for x in q18] == ["name_check"] and rc == 0 and nq18(d18) == nq18(os.path.join(X6, t18)),
   (nq18(os.path.join(X6, t18)), nq18(d18)))

# round 19 D1: on the roster and a handoff row under another MRN: only the different-MRN question goes out (it names the
# roster line); the roster memo stays unset, so the next day (roster only) asks the roster question
def xday(tag, src, day, roster, wards, email=E0, asl=None, yday=None, svc=None):
    """A later day: match.py on these inputs from the state_matched.json of run `src`, on day `day`."""
    d = os.path.join(X6, tag); os.makedirs(d)
    J(os.path.join(d, "state.json"), J(os.path.join(X6, src, "o", "state_matched.json")))
    J(os.path.join(d, "as_yday.json"), yday or {"list_date": iso(day - 1), "patients": [asA11]})
    J(os.path.join(d, "as.json"), {"list_date": iso(day), "patients": asl or [asA11]})
    J(os.path.join(d, "wards.json"), wards); J(os.path.join(d, "ams.json"), [])
    write(os.path.join(d, "roster.txt"), roster); write(os.path.join(d, "email.txt"), email)
    J(os.path.join(d, "svc.json"), svc or {"last_edit_at": iso(day - 1) + "T16:00:00+00:00", "removed": [], "patients": []})
    rc, o = run(os.path.join(I, "match.py"), *(os.path.join(d, f) for f in ("state.json", "as.json", "wards.json", "ams.json")),
                os.path.join(d, "o"), "--date", arg(day), "--roster", os.path.join(d, "roster.txt"), "--as-yday", os.path.join(d, "as_yday.json"),
                "--allow-orphans", "--update-text", os.path.join(d, "email.txt"), os.path.join(d, "svc.json"))
    ok("r6_runs_" + tag, rc == 0, o)
    qp = os.path.join(d, "o", "membership_q.json")
    return ({p["pid"] for p in J(os.path.join(d, "o", "census.json"))["patients"]}, open(os.path.join(d, "o", "flags.txt")).read(),
            J(qp) if os.path.exists(qp) else [], J(os.path.join(d, "o", "state_matched.json")))
AK19 = [ward("Alpha Keeper", "701", "(%s) ok" % dm(0), consult=False)]
c19, f19, q19 = xrun("r19_d1", E0, {"P0001": A11(), "P0004": MM12()}, RO15, wards=AK19 + [diff17])
s19 = J(os.path.join(X6, "r19_d1", "o", "state_matched.json"))["patients"]["P0004"]
ok("r19_d1_day0_mrn_question_names_roster", [x["kind"] for x in q19] == ["reentry_mrn"] and "Today's ID list also names them (room 704)" in runmod.membership_item(q19[0])
   and s19.get("asked_mrn_on") == iso(0) and "asked_roster" not in s19 and memo_inv(os.path.join(X6, "r19_d1"), 0), (q19, s19))
c19, f19, q19, st19 = xday("r19_d1_day1", "r19_d1", 1, RO15, AK19)
ok("r19_d1_day1_roster_question_asked", "P0004" not in c19 and [x["kind"] for x in q19 if x.get("pid") == "P0004"] == ["roster"]
   and st19["patients"]["P0004"].get("asked_roster_on") == iso(1), (f19, q19))
# round 19 item 2: a swapped-name roster line adds a new record; a handoff row with the removed record's own name words and
# another MRN does not attach to that new record: the removed record gets its different-MRN question
c19, f19, q19 = xrun("r19_swap_roster_diff_row", E0, {"P0001": A11(), "P0004": MM12()}, R12 + "709 Member Mike CH\n", wards=AK19 + [diff17])
nk19 = {x["kind"]: x["pid"] for x in q19}
ok("r19_swap_roster_line_does_not_take_row", nk19.get("reentry_mrn") == "P0004" and nk19.get("name_check") not in (None, "P0004"), (f19, q19))
# app removals across days: removed[] names the record on day 0 and again on day 1 (same entry): off, no second removal
svc19 = {"last_edit_at": iso(0) + "T08:00:00+00:00", "patients": [],
         "removed": [{"pid": "P0004", "name": "Mike Member", "mrn": "800004", "removed_at": iso(0) + "T07:00:00+00:00"}]}
c19, f19, q19 = xrun("r19_app_rm_d0", E0, {"P0001": A11(), "P0004": rec("Mike Member", "800004", room="704")}, RO15, svc=svc19, wards=AK19)
ok("r19_app_removal_day0", "P0004" not in c19 and "removed: Mike Member (P0004)" in f19, f19)
c19, f19, q19, st19 = xday("r19_app_rm_d1", "r19_app_rm_d0", 1, R12, AK19, svc=dict(svc19, last_edit_at=iso(1) + "T08:00:00+00:00"))
ok("r19_app_removal_day1_stays_off", "P0004" not in c19 and "removed: Mike Member" not in f19 and not [x for x in q19 if x.get("pid") == "P0004"], (f19, q19))
# re-entry markers over 12 days: today's marker only, dropped the next day; the record does not grow
CL19 = AK19 + [ward("Mike Member", "712", "Cs ID %s new fever" % dm(-1))]
c19, f19, q19 = xrun("r19_grow_d0", E0, {"P0001": A11(), "P0004": MM12()}, R12, wards=CL19)
sizes, marks, prev = [], [], "r19_grow_d0"
for n in range(1, 13):
    c19, f19, q19, st19 = xday("r19_grow_d%d" % n, prev, n, R12, CL19 if n < 3 else AK19)
    r19 = st19["patients"].get("P0004") or {}
    sizes.append(len(json.dumps(r19))); marks.append(sorted(k for k in r19 if k.startswith(("reentered", "memo_prev", "name_q"))))
    prev = "r19_grow_d%d" % n
s0_19 = J(os.path.join(X6, "r19_grow_d0", "o", "state_matched.json"))["patients"]["P0004"]
ok("r19_reentry_markers_12_days", s0_19.get("reentered_on") == iso(0) and all(not m for m in marks) and max(sizes) - min(sizes) < 400, (sizes, marks))
# id_list: (new) on the day of the re-entry, not the next day
write(os.path.join(W, "ro19.txt"), "*701* Alpha Keeper CH\n*712* Mike Member (new) CH\n")
for n, want in ((0, True), (1, False)):
    d19 = os.path.join(X6, "r19_grow_d%d" % n)
    rc, o = run(os.path.join(I, "id_list.py"), os.path.join(W, "ro19.txt"), "--state", os.path.join(d19, "state.json"), "--date", iso(n),
                "--census", os.path.join(d19, "o", "census.json"))
    ok("r19_id_list_new_day%d" % n, rc == 0 and ("Mike Member (new)" in o) == want, o)

# round 16: two name-check rows with the record's words swapped, in two docs: the question names the same row in either order
nc16 = [dict(ward("Member Mike", "712", "(%s) ok" % dm(0), doa=dm(-1)), doc="icu"), dict(ward("Member Mike", "714", "(%s) ok" % dm(0), doa=dm(-1)), doc="floors")]
r16k = set()
for n, rows in enumerate((nc16, nc16[::-1])):
    c16, f16, q16 = xrun("r16_nc_%d" % n, E0, {"P0001": A11(), "P0004": MM12()}, R12, wards=[ward("Alpha Keeper", "701", "(%s) ok" % dm(0), consult=False)] + rows)
    r16k.add(key15(os.path.join(X6, "r16_nc_%d" % n)))
ok("r16_name_check_order_independent", len(r16k) == 1, r16k)


# ======================================================================= b. absent on 2 complete runs = dropped
B = os.path.join(W, "b")
os.makedirs(B)
J(os.path.join(B, "state.json"), {"version": 2, "date": iso(-1), "next_pid": 10, "observations": [], "roster_last": None,
                                  "patients": {"P0001": rec("Alpha Member", "800001"), "P0002": rec("Delta Member", "800002", room="702")}})
J(os.path.join(B, "as.json"), {"list_date": iso(0), "patients": [as_pt("Alpha Member", "800001", "701", [order("Mero", -5)])]})
J(os.path.join(B, "as_back.json"), {"list_date": iso(1), "patients": [as_pt("Alpha Member", "800001", "701", [order("Mero", -5)]),
                                                                     as_pt("Delta Member", "800002", "702", [order("Mero", -5)])]})
J(os.path.join(B, "wards.json"), [ward("Alpha Member", "701", "(%s) stable" % dm(0), consult=False)])
J(os.path.join(B, "ams.json"), [])
J(os.path.join(B, "stats.json"), STATS_OK)
bad = dict(STATS_OK); bad["cardio"] = {"status": "missing", "rows": 0, "table_lines": 0}
J(os.path.join(B, "stats_bad.json"), bad)
write(os.path.join(B, "roster.txt"), "701 Alpha Member CH\n702 Delta Member CH\n")


def bmatch(out, state_p, date, as_p="as.json", stats="stats.json", extra=()):
    rc, o = run(os.path.join(I, "match.py"), os.path.join(B, state_p), os.path.join(B, as_p) if as_p != "MISSING" else "MISSING",
                os.path.join(B, "wards.json"), os.path.join(B, "ams.json"), os.path.join(B, out), "--date", arg(date),
                "--roster", os.path.join(B, "roster.txt"), "--allow-orphans", "--ward-stats", os.path.join(B, stats), *extra)
    ok("match_runs_b_" + out, rc == 0, o)
    st = J(os.path.join(B, out, "state_matched.json"))
    c = {p["pid"]: p for p in J(os.path.join(B, out, "census.json"))["patients"]}
    mq = J(os.path.join(B, out, "membership_q.json")) if os.path.exists(os.path.join(B, out, "membership_q.json")) else []
    return c, st, open(os.path.join(B, out, "flags.txt")).read(), mq


# the first absent run with no doc history only records the docs' rows (absent_slots) and the patient at 0
c0, s0, f0, q0 = bmatch("b0", "state.json", -1)
ok("b_seed_run_counts_zero", "P0002" in c0 and s0["absent_runs"] == {"P0002": [0, iso(-1), iso(-1)]} and s0["absent_slots"]["icu"] == [20], s0)
J(os.path.join(B, "s0.json"), s0)
c1, s1, f1, q1 = bmatch("b1", "s0.json", 0)
ok("b_day1_possibly_gone_counted", "P0002" in c1 and "possibly gone: P0002" in f1
   and s1["absent_runs"] == {"P0002": [1, iso(0), iso(-1)]} and s1["absent_slots"]["cardio"] == [25, 25] and not q1, s1)
J(os.path.join(B, "s1.json"), s1)
c1b, s1b, f1b, _ = bmatch("b1b", "s1.json", 0)
ok("b_same_day_rerun_no_double_count", "P0002" in c1b and s1b["absent_runs"]["P0002"][0] == 1, s1b.get("absent_runs"))
cm, sm, fm, _ = bmatch("b2m", "s1.json", 1, as_p="MISSING", extra=("--as-missing",))
ok("b_as_missing_neither_counts_nor_resets", "P0002" in cm and sm["absent_runs"]["P0002"][0] == 1 and "removed:" not in fm, fm)
ci, si, fi, _ = bmatch("b2i", "s1.json", 1, stats="stats_bad.json")
ok("b_handoff_not_read_no_count", "P0002" in ci and si["absent_runs"]["P0002"][0] == 1, si.get("absent_runs"))
cr, sr, fr, _ = bmatch("b2r", "s1.json", 1, as_p="as_back.json")
ok("b_seen_resets", "P0002" in cr and "absent_runs" not in sr, sr.get("absent_runs"))
c2, s2, f2, q2 = bmatch("b2", "s1.json", 1)
ok("b_day2_dropped", "P0002" not in c2 and "removed: Delta Member (P0002): absent from every source for 2 complete runs (since %s)"
   % dm(-1) in f2 and s2["patients"]["P0002"]["active"] is False and matchmod.removal_date(s2["patients"]["P0002"]) == iso(1)
   and "absent_runs" not in s2, f2)
ok("b_drop_item", [q["kind"] for q in q2] == ["dropped"] and runmod.membership_item(q2[0]).startswith(
    "[membership] 702 Delta Member: dropped from the ID list") and "reply keep to restore" in runmod.membership_item(q2[0]), q2)
# a short read of one doc (under 0.6 of its rows on the last complete run) is not complete; the Pediatrics Handoff
# missing does not stop the count for an adult patient but does for a paediatric one; a day with no update email counts
short = json.loads(json.dumps(STATS_OK)); short["floors"]["rows"] = 11
J(os.path.join(B, "stats_short.json"), short)
cs_, ss_, fs_, _ = bmatch("b2s", "s1.json", 1, stats="stats_short.json")
ok("b_short_read_no_count", "P0002" in cs_ and ss_["absent_runs"]["P0002"][0] == 1 and "absence count paused: the floors doc" in fs_,
   ss_.get("absent_runs"))
# a doc that shrinks for good: the last 3 runs follow it, the count resumes after two paused runs
J(os.path.join(B, "ss_.json"), ss_)
_, ss2, fs2, _ = bmatch("b2s2", "ss_.json", 2, stats="stats_short.json")
J(os.path.join(B, "ss2.json"), ss2)
cs3, ss3, fs3, qs3 = bmatch("b2s3", "ss2.json", 3, stats="stats_short.json")
ok("b_shrunk_doc_unlocks", "absence count paused" in fs2 and ss2["absent_slots"]["floors"] == [20, 11, 11]
   and "P0002" not in cs3 and "removed: Delta Member (P0002)" in fs3, (ss2.get("absent_slots"), fs3))
ok("b_paused_note_item", any(runmod.membership_item(q).startswith("[note] Absence count paused today: the floors doc")
                             for q in J(os.path.join(B, "b2s2", "membership_q.json"))), fs2)
# cardiology 'looks failed' at 20 of 131 rows still passes against its last runs (25, 25, 25)
lf = J(os.path.join(B, "s1.json")); lf["absent_slots"]["cardio"] = [25, 25, 25]
J(os.path.join(B, "s1_lf.json"), lf)
cl20 = json.loads(json.dumps(STATS_OK)); cl20["cardio"] = {"status": "failed", "rows": 20, "table_lines": 131}
J(os.path.join(B, "stats_c20.json"), cl20)
c20, s20, f20, _ = bmatch("b2c", "s1_lf.json", 1, stats="stats_c20.json")
ok("b_looks_failed_cardio_passes", "P0002" not in c20 and "absence count paused" not in f20, f20)
nop = json.loads(json.dumps(STATS_OK)); nop["peds"] = {"status": "missing", "rows": 0, "table_lines": 0}
J(os.path.join(B, "stats_nopeds.json"), nop)
cp_, sp_, fp_, _ = bmatch("b2p", "s1.json", 1, stats="stats_nopeds.json")
ok("b_peds_missing_adult_still_counts_no_email", "P0002" not in cp_ and "removed: Delta Member (P0002)" in fp_, fp_)
sk = J(os.path.join(B, "state.json")); sk["patients"]["P0003"] = rec("Lima Neonate", "800003", room="NICU2")
sk["patients"]["P0003"]["synth"]["_group"] = "NICU"
J(os.path.join(B, "state_nicu.json"), sk)
write(os.path.join(B, "roster.txt"), "701 Alpha Member CH\n702 Delta Member CH\nNICU2 Lima Neonate CH\n")
ck1, sk1, _, _ = bmatch("bk1", "state_nicu.json", 0)
J(os.path.join(B, "sk1.json"), sk1)
ck2, sk2, fk2, _ = bmatch("bk2", "sk1.json", 1, stats="stats_nopeds.json")
ok("b_peds_missing_paediatric_no_count", "P0003" in ck2 and sk2["absent_runs"]["P0003"][0] == 0 and sk2["absent_runs"]["P0002"][0] == 1,
   sk2.get("absent_runs"))
write(os.path.join(B, "roster.txt"), "701 Alpha Member CH\n702 Delta Member CH\n")
# no baseline yet: a doc marked failed with a row per 6 table lines counts (cardiology), a truncated 10 of 90 does not
trunc = json.loads(json.dumps(STATS_OK)); trunc["floors"] = {"status": "failed", "rows": 10, "table_lines": 90}
J(os.path.join(B, "stats_trunc.json"), trunc)
stt = J(os.path.join(B, "state.json")); stt["run_stats"] = {"ward_rows": 140, "orphans": 0, "census": 2}   # the last run's adult rows
J(os.path.join(B, "state_trunc.json"), stt)
_, st_t, ft_t, _ = bmatch("b1t", "state_trunc.json", 0, stats="stats_trunc.json")
ok("b_first_run_truncated_doc_no_count", "absent_runs" not in st_t and "possibly gone: P0002" in ft_t
   and "absence count paused: the floors doc" in ft_t, st_t.get("absent_runs"))
# a same-day re-run from the finalized state (the patient is archived already) gives the item again
J(os.path.join(B, "s2.json"), s2)
cq, sq, fq, qq = bmatch("b2q", "s2.json", 1)
ok("b_same_day_rerun_item_again", [q["kind"] for q in qq] == ["dropped"] and "P0002" not in cq, qq)
# 60 absent patients: absent_runs stays far below the 25000 byte part limit
many = J(os.path.join(B, "state.json"))
for i in range(60):
    many["patients"]["P%04d" % (100 + i)] = rec("Absent Number%s" % chr(65 + i % 26) + chr(65 + i // 26), "81%04d" % i, room="7%02d" % i)
J(os.path.join(B, "state_many.json"), many)
_, sm60, _, _ = bmatch("b60", "state_many.json", 0)
ok("b_absent_runs_compact", len(sm60["absent_runs"]) == 61
   and len(json.dumps(sm60["absent_runs"], separators=(",", ":"))) < 25000 // 4, len(json.dumps(sm60["absent_runs"])))
# an AS list that parsed to no patient (or under 0.6 of the last one) is not complete: no count
J(os.path.join(B, "as_empty.json"), {"list_date": iso(1), "patients": []})
ce_, se_, fe_, qe_ = bmatch("b2e", "s1.json", 1, as_p="as_empty.json")
ok("b_empty_as_list_no_count", "P0002" in ce_ and se_["absent_runs"]["P0002"][0] == 1
   and any("the AS list has 0 patient" in q.get("text", "") for q in qe_), (se_.get("absent_runs"), qe_))
# ICU 20 rows, then 5, then 5: the count never runs on a truncated doc (must not drop)
icu = lambda n: dict(json.loads(json.dumps(STATS_OK)), icu={"status": "read", "rows": n, "table_lines": 30})
for k, n in enumerate((20, 5, 5)):
    J(os.path.join(B, "stats_icu%d.json" % k), icu(n))
st_i = "state.json"
for k in range(3):
    ci_, si_, fi_, _ = bmatch("bi%d" % k, st_i, 2 + k, stats="stats_icu%d.json" % k)
    J(os.path.join(B, "si%d.json" % k), si_); st_i = "si%d.json" % k
ok("b_icu_20_5_5_no_drop", "P0002" in ci_ and si_["absent_runs"]["P0002"][0] == 0 and si_["absent_slots"]["icu"] == [20, 5, 5]
   and "absence count paused: the icu doc" in fi_, (si_.get("absent_runs"), si_.get("absent_slots"), fi_))
# dropped, still listed on the roster for 5 days, no event: stays off, one question
st_r, qn = "s2.json", 0
for k in range(5):
    cr_, sr_, fr_, qr_ = bmatch("br%d" % k, st_r, 2 + k)
    J(os.path.join(B, "sr%d.json" % k), sr_); st_r = "sr%d.json" % k
    qn += sum(1 for q in qr_ if q["kind"] == "roster")
    ok("b_roster_loop_day%d" % k, "P0002" not in cr_ and "kept off" in fr_, fr_)
ok("b_roster_loop_one_question", qn == 1 and runmod.membership_item({"kind": "roster", "name": "Delta Member", "room": "702",
   "removed_on": iso(1)}).endswith("back on the list, or a new patient with the same name?"), qn)
c3, s3, f3, _ = bmatch("b3", "state.json", 0, stats="stats_bad.json")
ok("b_incomplete_first_run_no_state_key", "absent_runs" not in s3 and "possibly gone: P0002" in f3, s3.get("absent_runs"))

# round 19: across days with --ward-stats: counted on day 0, a truncated doc on day 1 pauses the count (no drop), a complete
# run on day 2 drops
c19a, s19a, f19a, _ = bmatch("b19_d1", "s1.json", 1, stats="stats_trunc.json")
J(os.path.join(B, "s19a.json"), s19a)
c19b, s19b, f19b, q19b = bmatch("b19_d2", "s19a.json", 2)
ok("b19_ward_stats_pause_then_drop", "P0002" in c19a and s19a["absent_runs"]["P0002"][0] == 1 and "absence count paused" in f19a
   and "P0002" not in c19b and [q["kind"] for q in q19b] == ["dropped"], (f19a, f19b, s19a.get("absent_runs")))
# ======================================================================= run.py prep wiring on the e2e stage
STAGE = sys.argv[5] if len(sys.argv) > 5 else ""
if STAGE and os.path.isdir(STAGE):
    S = os.path.join(W, "stage")
    shutil.copytree(STAGE, S)
    sst = J(os.path.join(S, "in", "state.json"))
    a1 = next(k for k, r in sst["patients"].items() if r["name"] == "Alpha Tester One")
    sst["patients"]["P0090"] = rec("Quinn Stalemember", "800090", removed=-9)
    sst["patients"]["P0090"].update(archived="2026-08-29", archived_reason="removed by a fellow in the service list (2026-08-28)")
    sst["next_pid"] = max(sst.get("next_pid", 1), 91)
    J(os.path.join(S, "in", "state.json"), sst)
    wr = J(os.path.join(S, "in", "wards.json"))
    wr.append(ward("Quinn Stalemember", "799", "NF (07/09) updates: no stools", doa="20/08/2026"))
    J(os.path.join(S, "in", "wards.json"), wr)
    os.makedirs(os.path.join(S, "in", "service_lists"))
    J(os.path.join(S, "in", "service_lists", "older.json"), {"last_edit_at": "2026-09-06T18:00:00+00:00", "patients": [], "removed": [
        {"pid": a1, "name": "Alpha Tester One", "removed_at": "2026-09-06T17:00:00+00:00"}]})
    rc, o = run(os.path.join(I, "run.py"), "prep", "--date", "2026-09-07", "--work", S)
    ok("p_prep_ok", rc == 0 and "STAGE OK: prep 2026-09-07" in o, o)
    pfl = open(os.path.join(S, "out", "flags.txt")).read()
    items = open(os.path.join(S, "out", "run_items_prep.txt")).read()
    ok("p_service_lists_removal", "removed: Alpha Tester One (%s): removed by a fellow in the service list (2026-09-06)" % a1 in pfl, pfl)
    ok("p_membership_run_item", "[membership] 799 Quinn Stalemember: floors handoff Cs ID row, same stay as the removal 28/08" in items
       and "membership_q.json" in o, items + o)
else:
    print("SKIP run.py prep wiring: no stage dir given")

# ======================================================================= differential: no event = byte identical
import pinned_tree  # noqa: E402
ref = pinned_tree.BEFORE_MEMBERSHIP
MAIN = pinned_tree.extract(_REPO, ref, os.path.join(W, "main_tree"))
if MAIN is None:
    print(pinned_tree.skip_note(ref, "membership differential"))
else:
    def both(label, argv_tail):
        res = {}
        for who, tk in (("main", MAIN), ("branch", I)):
            out = os.path.join(W, "diff", label, who)
            rc, o = run(os.path.join(tk, "match.py"), *[x.replace("@OUT", out) for x in argv_tail])
            ok("diff_runs_%s_%s" % (label, who), rc == 0, o)
            res[who] = {f: open(os.path.join(out, f), "rb").read() for f in sorted(os.listdir(out))}
        return res
    r = both("d1", [os.path.join(D1, "x_missing_state"), os.path.join(D1, "in", "as_today.json"), os.path.join(D1, "in", "wards.json"),
                    os.path.join(D1, "in", "ams.json"), "@OUT", "--date", "06.09.2026", "--roster", os.path.join(D1, "in", "roster.txt")])
    def same(r):   # byte for byte, except the JSON files carrying PR 57's census keys (listed_since, as_unread)
        return pinned_tree.same_but_listed_since(r["main"], r["branch"])
    ok("diff_d1_byte_identical", same(r), [k for k in r["main"] if r["main"].get(k) != r["branch"].get(k)])
    r = both("d2", [os.path.join(D1, "out", "state_new.json"), os.path.join(D2, "in", "as_today.json"), os.path.join(D2, "in", "wards.json"),
                    os.path.join(D2, "in", "ams.json"), "@OUT", "--date", "07.09.2026", "--roster", os.path.join(D2, "in", "roster.txt"),
                    "--update-text", os.path.join(D2, "in", "id_email.txt")]
              + ([os.path.join(D2, "in", "service_list.json")] if os.path.exists(os.path.join(D2, "in", "service_list.json")) else []))
    diffs = [k for k in r["main"] if r["main"].get(k) != r["branch"].get(k)]
    ok("diff_d2_removal_byte_identical", same(r) and set(r["main"]) == set(r["branch"]), diffs)   # day 2 has a plain removal

if FAILED:
    sys.exit("%d check(s) failed: %s" % (len(FAILED), ", ".join(FAILED)))
print("MEMBERSHIP TESTS OK")
