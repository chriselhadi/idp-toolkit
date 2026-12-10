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


def ok(name, cond, detail=""):
    if not cond:
        print("CHECK %s FAILED%s" % (name, (": " + str(detail)[-2500:]) if detail else ""))
        sys.exit(1)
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


def ward(name, room, text, doa=None, consult=True, uc=False):
    return {"doc": "floors", "section": "", "room": room, "name": name, "doa": doa, "cells": {"SYNTHESIS": text},
            "text": "SYNTHESIS: " + text, "dated_lines": [], "id_consult": consult, "uc_id": uc, "consults": [], "active": []}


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
    "P0003": rec("Lima Member", "800003", removed=-9),                    # DOA after the removal: new admission
    "P0004": rec("Mike Member", "800004", removed=-9),                    # UC ID, no DOA, nothing dated after
    "P0005": rec("November Member", "800005", removed=-9),                # dated ID consult line after the removal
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
ok("a_email_after_removal_reenters", "P0020" in cen and "re-entered: P0020 update email %s" % iso(0) in fl, fl)
ok("a_email_before_removal_no", "P0021" not in cen, fl)
ok("a_discharged_line_removes", "P0022" not in cen and "removed: Whiskey Member (P0022): update email %s: discharged" % iso(0) in fl, fl)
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
ok("a_removal_date_kept", matchmod.removal_date(st["patients"]["P0030"]) == iso(-1) and matchmod.removal_date(st["patients"]["P0022"]) == iso(0)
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
ok("d_uc_glued", parse_wards.uc_is_id("", parse_wards.unglue_tags("Name UC Dr MokhbatCs Nephro")))
ok("d_csf_not_split", parse_wards.unglue_tags("CSF leak, ICS use") == "CSF leak, ICS use")
st0 = J(os.path.join(M, "state.json"))
st0["patients"]["P0039"] = rec("Kilo Gluemember", "800039", removed=-9)
J(os.path.join(M, "state_glue.json"), st0)
J(os.path.join(M, "wards_glue.json"), J(os.path.join(M, "wards.json")) + rows)
cg, c4, fl4, mq4 = match("a4", state_p="state_glue.json", wards="wards_glue.json")
ok("d_glued_same_stay_no_reentry", "P0039" not in cg and "P0039" in {o["pid"] for o in c4["cs_id_offlist"]}, fl4)

# id_list keeps (new) on a patient re-entered today (spec 8.1)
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
ok("adv_two_patients_one_line", "P0020" not in vc and "P0001" in vc, vf)
for k, line in zip(sorted(k for k in VP if int(k[1:]) <= 10), DC_KEEP):
    ok("adv_discharge_kept_%s" % k, k in vc and not any(l.startswith("removed:") and "(%s)" % k in l for l in vf.splitlines()), line + "\n" + vf)
ok("adv_consult_date_next_to_phrase_only", "P0021" not in vc and "\nre-entered: P0021" not in "\n" + vf, vf)
ok("adv_as_renewal_with_yday_gap", "P0022" not in vc, vf)
ok("adv_email_same_day_after_removal", "P0023" in vc and "P0024" not in vc, vf)
import match as matchmod  # noqa: E402
nr = parse_wards.parse_rows("| Kilo Sepmember # 706 # DNI/DNR # DOA: %s # Uc dr X # Cs Endo # Cs ID # Cs Plastic Surgery Dr. Example | "
                            "60M, DM, admitted with cellulitis | improving | Anti-microbials: Flagyl ( -%s) | Day Updates %s | "
                            "NF (%s) updates: No stools / (%s) calm |" % (dmy(-18), dm(-2), dm(-2), dm(-1), dm(0)), "floors")
ok("adv_hash_separated_row", nr and nr[0]["id_consult"] and matchmod.row_doa(nr[0], iso(0)) == T0 - dt.timedelta(days=18)
   and matchmod.consult_line_date(nr[0], iso(-9), iso(0)) is None, nr)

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
    ("Brown Kilo discharged home", "Kilo Brown", "R"), ("Kilo Brown s/p discharge from ICU, now on floor", "Kilo Brown", "A"),
    ("Kilo Brown discharged from the ICU yesterday", "Kilo Brown", "A"), ("Kilo Brown discharged to rehab", "Kilo Brown", "A"),
    ("Kilo Brown discharged to home hospice", "Kilo Brown", "A"), ("Kilo Brown discharged, wife Lima Brown asked about results", "Lima Brown", "K"),
    ("Kilo Brown, discharged home", "Kilo Brown", "R"), ("Kilo Brown - discharged home", "Kilo Brown", "R"),
    ("Kilo Brown 701: discharged home", "Kilo Brown", "R"), ("Kilo Brown went home", "Kilo Brown", "R"),
    ("Kilo Brown going home today", "Kilo Brown", "A"), ("Kilo Brown home today", "Kilo Brown", "N"),
    ("Discharged: Kilo Brown, Lima Grey", "Lima Grey", "R"), ("Discharged: Kilo Brown, Lima Grey", "Kilo Brown", "R"),
    ("Discharged: Kilo Brown, Unknown Person", "Kilo Brown", "A"), ("Kilo Brown wasn't discharged", "Kilo Brown", "A"),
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
    v = matchmod.email_dc_verdict(ln, nm, None, KN)
    got = "N" if v is None else "A" if v == "ask" else "R"
    ok("r3_dc_%02d" % i, got == exp or (exp == "K" and got != "R"), "%s | %s -> %s, expected %s" % (ln, nm, v, exp))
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
ok("r3_and_split_keeps_alpha", "P0001" in ec and "P0003" not in ec, ef)
ok("r3_later_email_undoes_discharge", "P0002" in ec, ef)
ok("r3_surname_will_removed", "P0004" not in ec and "removed: Golf Will (P0004): update email %s: discharged" % iso(0) in ef, ef)
ok("r3_non_strict_asks_once", "P0005" in ec and [q["pid"] for q in eq if q["kind"] == "discharge"] == ["P0005"]
   and runmod.membership_item([q for q in eq if q["kind"] == "discharge"][0]).endswith("discharged? remove from the list?"), eq)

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


c1, s1, f1, q1 = bmatch("b1", "state.json", 0)
ok("b_day1_possibly_gone_counted", "P0002" in c1 and "possibly gone: P0002" in f1
   and s1["absent_runs"] == {"P0002": [1, iso(0), iso(0)]} and s1["absent_slots"]["cardio"] == 25 and not q1, s1)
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
   % dm(0) in f2 and s2["patients"]["P0002"]["active"] is False and matchmod.removal_date(s2["patients"]["P0002"]) == iso(1)
   and "absent_runs" not in s2, f2)
ok("b_drop_item", [q["kind"] for q in q2] == ["dropped"] and runmod.membership_item(q2[0]).startswith(
    "[membership] 702 Delta Member: dropped from the ID list") and "reply keep to restore" in runmod.membership_item(q2[0]), q2)
# a short read of one doc (under 0.6 of its rows on the last complete run) is not complete; the Pediatrics Handoff
# missing does not stop the count for an adult patient but does for a paediatric one; a day with no update email counts
short = json.loads(json.dumps(STATS_OK)); short["floors"]["rows"] = 11
J(os.path.join(B, "stats_short.json"), short)
cs_, ss_, fs_, _ = bmatch("b2s", "s1.json", 1, stats="stats_short.json")
ok("b_short_read_no_count", "P0002" in cs_ and ss_["absent_runs"]["P0002"][0] == 1, ss_.get("absent_runs"))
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
ok("b_peds_missing_paediatric_no_count", "P0003" in ck2 and sk2["absent_runs"]["P0003"][0] == 1 and "P0002" not in ck2, sk2.get("absent_runs"))
write(os.path.join(B, "roster.txt"), "701 Alpha Member CH\n702 Delta Member CH\n")
# no baseline yet: a doc marked failed with a row per 6 table lines counts (cardiology), a truncated 10 of 90 does not
trunc = json.loads(json.dumps(STATS_OK)); trunc["floors"] = {"status": "failed", "rows": 10, "table_lines": 90}
J(os.path.join(B, "stats_trunc.json"), trunc)
_, st_t, ft_t, _ = bmatch("b1t", "state.json", 0, stats="stats_trunc.json")
ok("b_first_run_truncated_doc_no_count", "absent_runs" not in st_t and "possibly gone: P0002" in ft_t, st_t.get("absent_runs"))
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
c3, s3, f3, _ = bmatch("b3", "state.json", 0, stats="stats_bad.json")
ok("b_incomplete_first_run_no_state_key", "absent_runs" not in s3 and "possibly gone: P0002" in f3, s3.get("absent_runs"))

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
    def same(r):   # raw bytes; else the same once PR 57's census keys (listed_since, as_unread) are taken out
        return r["main"] == r["branch"] or pinned_tree.without_listed_since(r["main"]) == pinned_tree.without_listed_since(r["branch"])
    ok("diff_d1_byte_identical", same(r), [k for k in r["main"] if r["main"].get(k) != r["branch"].get(k)])
    r = both("d2", [os.path.join(D1, "out", "state_new.json"), os.path.join(D2, "in", "as_today.json"), os.path.join(D2, "in", "wards.json"),
                    os.path.join(D2, "in", "ams.json"), "@OUT", "--date", "07.09.2026", "--roster", os.path.join(D2, "in", "roster.txt"),
                    "--update-text", os.path.join(D2, "in", "id_email.txt")])
    diffs = [k for k in r["main"] if r["main"].get(k) != r["branch"].get(k)]
    ok("diff_d2_removal_byte_identical", same(r) and set(r["main"]) == set(r["branch"]), diffs)   # day 2 has a plain removal

print("MEMBERSHIP TESTS OK")
