#!/usr/bin/env python3
"""Stage commands and the 28.11.2026 decisions (A to E), fictional data only.

Usage: test_stages.py <toolkit idp/idp dir> <workdir> <day-1 run dir> <day-2 run dir>   (dirs of the e2e run)
Prints "CHECK <name> OK" per check; exit 1 on the first failure; "STAGES TESTS OK" at the end.

  A. run.py prep / build / post on the e2e day-2 fixture: STAGE OK lines, post_ops INDEX, chkw, a failed gate
  B. membership (match.py): removal only by a fellow removal (10.12.2026: a sign-off email or a roster block that omits a
     patient only asks); absence alone = "possibly gone"; re-entry by AS list or handoff Cs ID row (an email only asks)
  C. AS list missing by 08:00: rooms from yesterday's list, one-line Delta Report, missed day carried to the next delta
  D. learned rules: plain-answer rules "proposed", RULE: lines "active", promote after one email, undo, active_rules
  E. coverage gate: misses, waivers, tolerant matching
"""
import json, os, re, runpy, shutil, subprocess, sys

I, W, D1, D2 = sys.argv[1:5]
I = os.path.abspath(I)
_W0 = sys.argv[2] if len(sys.argv) > 2 else ""
_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if not os.path.isabs(_W0) or os.path.abspath(_W0) in (_REPO, os.path.dirname(_REPO), "/") or os.path.abspath(_W0).startswith(_REPO + os.sep):
    sys.exit("refusing workdir %r: give an absolute path outside the repository (it is deleted first)" % _W0)
shutil.rmtree(W, ignore_errors=True)
os.makedirs(W)
PY = sys.executable
TESTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, I)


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


RUN = os.path.join(I, "run.py")

# ======================================================================= A. stages on the e2e day-2 fixture
S = os.path.join(W, "stage")
os.makedirs(os.path.join(S, "in", "feed_now"))
for f in ("wards.json", "ams.json", "as_today.json"):
    shutil.copy(os.path.join(D2, "in", f), os.path.join(S, "in", f))
shutil.copy(os.path.join(D2, "in", "roster.txt"), os.path.join(S, "in", "roster.txt"))
shutil.copy(os.path.join(D2, "in", "id_email.txt"), os.path.join(S, "in", "email_today.txt"))
shutil.copy(os.path.join(D2, "in", "service_list.json"), os.path.join(S, "in", "service_list.json"))   # Raniya's removal (10.12.2026)
shutil.copy(os.path.join(D1, "out", "state_new.json"), os.path.join(S, "in", "state.json"))
J(os.path.join(S, "in", "bfq.json"), {})
write(os.path.join(S, "in", "cultures.txt"),
      "### Cultures 2026-09-07 (f1, modified 2026-09-07T09:00:00Z)\n*Micro Digest 07/09/2026*\n"
      "*Alpha Tester One* (DOB _01/01/1956_ | MRN _100001_ | _R708B_)\n"
      "- [POS] *Blood I* (SID _900101_, coll. _05/09_, DR 5001): GNB. Final 07/09.\n"
      "  - *_Klebsiella pneumoniae_*: *S:* _Mero_, *R:* _Ceftri_\n")
# yesterday's reconciliation as sent (one item without a key), Chris's reply, the Learned Rules tab as read
write(os.path.join(S, "in", "recon_prev.txt"),
      "ID Reconciliation 06.09.2026\n\nNEEDS YOU (2)\n1. Possible missing culture: Alpha Tester One BCx coll. 05/09 [k1234abcd]\n"
      "2. AMS app: 1 patient(s) of yesterday's ID list missing from the app's list with\nno removal record: Kilo\n\n"
      "SETTLED BY THE RUN (0)\nnone\n\nRULES LEARNED FROM YOUR ANSWERS (1)\nL2. Rule two (from item k1234abcd; proposed, binds tomorrow unless you reply undo)\n\n"
      "HOW TO ANSWER: reply to this email.\n")
write(os.path.join(S, "in", "recon_reply.txt"), "1: known, the lab phoned it\nRULE: A phoned result counts as reported\nL2 undo\n")
J(os.path.join(S, "in", "feed_now", "rules.json"), {"values": [
    ["No", "Date", "Rule", "From", "Status", "Notes"],
    ["1", "'05/09/26", "Rule one, proposed two days ago", "k00000001", "proposed", ""],
    ["2", "'06/09/26", "Rule two", "k1234abcd", "proposed", ""],
    ["3", "'01/09/26", "Rule three", "RULE", "active", ""],
    ["4", "'07/09/26", "Rule four, proposed today", "k00000004", "proposed", ""]]})
J(os.path.join(S, "in", "feed_now", "answered.json"), {"values": [["Key", "Date answered", "Item", "Chris answer", "Applied as", "Until"]]})
# round 2 T1: every feed tab read must be present with a header row (here: header-only tabs, a new feed)
import idp11  # noqa: E402
for hdr, _, f in idp11.TABS.values():
    J(os.path.join(S, "in", "feed_now", f + ".json"), {"values": [hdr]})
for f, hdr in (("changes", idp11.CHANGES), ("evolution", idp11.EVOLUTION), ("review", idp11.REVIEW)):
    J(os.path.join(S, "in", "feed_now", f + ".json"), {"values": [hdr]})

rc, o = run(RUN, "prep", "--date", "2026-09-07", "--work", S)
ok("prep_stage_ok", rc == 0 and "STAGE OK: prep 2026-09-07" in o and "STAGE FAIL" not in o, o)
ok("prep_one_line_per_step", all(l.startswith(("STAGE ", "  ")) for l in o.strip().splitlines()), o)
ok("prep_feed_snapshot", os.path.exists(os.path.join(S, "in", "feed_before", "rules.json")), o)
ok("prep_membership_removed", "1 removed line(s)" in o, o)
pj = J(os.path.join(S, "in", "recon_prev.json"))
import hashlib  # noqa: E402
k2 = "k" + hashlib.sha1(pj["need"][1]["text"].encode()).hexdigest()[:8]
ok("recon_prev_parsed", [x["key"] for x in pj["need"]] == ["k1234abcd", k2] and pj["need"][1]["text"].endswith("no removal record: Kilo")
   and pj["learned"][0]["n"] == "L2" and pj["date"] == "2026-09-06", pj)
ca = J(os.path.join(S, "out", "chris_answers.json"))
ok("recon_reply_in_prep", [x["key"] for x in ca["answers"]] == ["k1234abcd"] and ca["undo"] == ["L2"], ca)
ok("rule_line_active", [r[4] for r in J(os.path.join(S, "out", "rule_rows.json"))] == ["active"])
ar = open(os.path.join(S, "in", "active_rules.txt")).read()
ok("active_rules_bind", ar.startswith("L1 | Rule one") and "L3 | Rule three" in ar and "Rule two" not in ar and "Rule four" not in ar, ar)
ok("promote_ops", J(os.path.join(S, "out", "promote_ops.json")) == [{"range": "'Learned Rules'!E2", "values": [["active"]]}])
ok("undo_ops", J(os.path.join(S, "out", "undo_ops.json")) == [{"range": "'Learned Rules'!E3", "values": [["undone"]]}])
from recon_reply import active_rules  # noqa: E402
ok("active_rules_helper", [r["n"] for r in active_rules(os.path.join(S, "in", "feed_now", "rules.json"))] == ["L3"])
ok("day_updates_written", "=== P0001" in open(os.path.join(S, "out", "day_updates.txt")).read())

# the agent's part: synth_delta.py from the fixture, the ID list lines, an answer's "Applied as", a plain-answer rule
shutil.copy(os.path.join(TESTS, "synth_fixture.py"), os.path.join(S, "fixture_synth.py"))
F = runpy.run_path(os.path.join(S, "fixture_synth.py"))
BASE = runpy.run_path(os.path.join(S, "synth_base.py"))["BASE"]
SY = F["SYNTH"]
delta = {}
for pid in BASE:
    e = SY[pid]
    d = {"updates": e["updates"], "id_plan": e["id_plan"]}
    if not BASE[pid].get("issues") and e.get("issues"):
        d.update(issue_add=e["issues"], vitals=e["vitals"])
    delta[pid] = d
alpha = F["PID"]["Alpha Tester One"]
write(os.path.join(S, "synth_delta.py"), "\n".join([
    "DELTA = %r" % delta,
    "NEW = %r" % {pid: e for pid, e in SY.items() if pid not in BASE},
    "SIGNED_OFF = %r" % F["SIGNED_OFF"], "FLAGS_EXTRA = []", "OBSERVATIONS = %r" % F["OBSERVATIONS"],
    "WA = %r" % {pid: ["Test patient, line one", "Plan: as per the test"] for pid in SY},
    "CHANGES = {}",
    "WAIVED = %r" % {alpha: [{"item": "Blood I 900101: Klebsiella pneumoniae", "reason": "fixture: blood isolate left out on purpose"}]},
    ""]))
write(os.path.join(S, "out", "roster_out.txt"),   # the agent resolves the room and initials of the consult-note patient
      "".join(l for l in open(os.path.join(D2, "in", "roster.txt")).read().replace("*?* Lima Tester Ten (new) ?", "*206* Lima Tester Ten (new) CH")
              .splitlines(True) if "RANIYA" not in l))   # Raniya was removed in the app (service list): not on the ID list
rc, o = run(RUN, "build", "--date", "2026-09-07", "--long-date", "07 September 2026", "--work", S)
ok("build_stage_ok", rc == 0 and "STAGE OK: build 2026-09-07" in o, o)
ok("build_gates_seen", all(x in o for x in ("APPLY OK", "0 errors", " 0 unexplained", "COVERAGE OK: ", "1 waived", "BUILD OK",
                                            "RECAP HTML OK", "WA OK", "CHECKS R OK")), o)
ok("no_html_handout", not os.path.exists(os.path.join(S, "out", "handout.html")), o)

# a failed gate: an unexplained change stops the build with one STAGE FAIL line
sd = open(os.path.join(S, "synth_delta.py")).read()
write(os.path.join(S, "synth_delta.py"), sd.replace("DELTA = {", "DELTA = {%r: {'one_liner': 'rewritten for style', 'updates': ['x'], 'id_plan': ['y']}, " % alpha, 1)
      .replace("%r: {'updates'" % alpha, "'unused': {'updates'", 1))
rc, o2 = run(RUN, "build", "--date", "2026-09-07", "--long-date", "07 September 2026", "--work", S)
ok("build_stops_at_first_failed_gate", rc == 1 and "STAGE FAIL: " in o2 and "STAGE OK" not in o2 and "BUILD OK" not in o2, o2)
write(os.path.join(S, "synth_delta.py"), sd)
# 07.12.2026: a culture not on file (step 20 judgment file) is a culture alert in out/culture_alerts.txt, never a card
# line (Recap text and html, WhatsApp Handout) and never the email; the clinical "!!" lines stay on the cards
write(os.path.join(S, "out", "missing_cultures.txt"), "ICU4B Bravo Tester Two | BCx 1 set | 05/09 | the ICU Handoff | reported positive\n")
rc, o = run(RUN, "build", "--date", "2026-09-07", "--long-date", "07 September 2026", "--work", S)
ok("build_again_ok", rc == 0, o)
CARDS = {f: open(os.path.join(S, "out", f), encoding="utf-8").read() for f in ("recap_email.txt", "wa_handout.txt", "recap_email.html")}
ok("no_culture_line_on_the_cards", not any(re.search(r"!! (Culture|Test) not", t) or "BCx 1 set" in t for t in CARDS.values())
   and all("!! Conflict: " in t or "!! ID rec not applied" in t for t in CARDS.values()), o)
CA = open(os.path.join(S, "out", "culture_alerts.txt"), encoding="utf-8").read()
ok("culture_alerts_file_written", "ICU4B | Bravo Tester Two | Culture not on file | BCx 1 set | collected 05/09 | d2 | "
   "reported in the ICU Handoff, reported positive\n" in CA, CA + o)

ar = J(os.path.join(S, "out", "answered_rows.json"))
ar[0][4] = "noted, no change"
J(os.path.join(S, "out", "answered_rows.json"), ar)
rc, o = run(os.path.join(I, "recon_reply.py"), "addrule", os.path.join(S, "out"), "--date", "2026-09-07", "--from", "k1234abcd",
            "--rules-tab", os.path.join(S, "in", "feed_now", "rules.json"), "A culture phoned by the lab counts as reported")
ok("addrule_proposed", rc == 0 and "L6 proposed" in o and J(os.path.join(S, "out", "rule_rows.json"))[-1][4] == "proposed", o)
write(os.path.join(S, "out", "run_items.txt"), "possibly gone: P0010 Juliet Example, not on the AS list since 06/09\n\nmerge P0013 into P0002\n"
      "Neurology handoff: read from a markdown export\n[clinical] Alpha Tester One 708B: Mero start disputed, ward doc 03/09 vs AMS sheet 02/09\n"
      "[clinical] Bravo Tester Two ICU4B: Floors doc and ICU doc disagree on the line date\n")
rc, o = run(RUN, "post", "--date", "2026-09-07", "--work", S)
ok("post_stage_ok", rc == 0 and "STAGE OK: post 2026-09-07" in o, o)
recon = open(os.path.join(S, "out", "recon.txt")).read()
rlog = open(os.path.join(S, "out", "run_log.txt")).read()
st_new = J(os.path.join(S, "out", "state_new.json"))
ok("post_routes_out_of_email", "markdown export" not in recon and "Mero start disputed" not in recon and "BCx 1 set" not in recon
   and "Run: Neurology handoff: read from a markdown export" in rlog.split("RUN NOTES", 1)[1]
   and "Run: Alpha Tester One 708B: Mero start disputed" in rlog.split("CLINICAL", 1)[1].split("CULTURE ALERTS", 1)[0]
   and re.search(r"\d+\. Run: Bravo Tester Two ICU4B: Floors doc and ICU doc disagree on the line date \[k", rneed0 := recon.split("SETTLED")[0])
   and "Possible missing culture: ICU4B Bravo Tester Two | BCx 1 set" in rlog.split("CULTURE ALERTS", 1)[1].split("HELD WITH GEMINI", 1)[0]
   and st_new.get("recon", {}).get("date") == "2026-09-07" and len(st_new["recon"]["log"]) >= 6, recon + rlog)
ok("post_state_carries_recon", any('"recon"' in open(f, encoding="utf-8").read()
                                   for d in ("patch_parts", "state_parts") if os.path.isdir(os.path.join(S, "out", d))
                                   for f in [os.path.join(S, "out", d, x) for x in os.listdir(os.path.join(S, "out", d))]), o)
ok("recon_learned_proposed", "L6. A culture phoned by the lab counts as reported (from item k1234abcd; proposed, binds tomorrow unless you reply undo)" in recon
   and "L5. A phoned result counts as reported (general rule)" in recon and "Rule two" not in recon, recon)
rneed = recon.split("NEEDS YOU", 1)[1].split("SETTLED", 1)[0]
ok("recon_run_items", re.search(r"\d+\. Run: possibly gone: P0010 Juliet Example, not on the AS list since 06/09 \[k[0-9a-f]{8}\]", rneed)
   and re.search(r"\d+\. Run: merge P0013 into P0002 \[k[0-9a-f]{8}\]", rneed), rneed)
ok("recon_answered_not_repeated", "k1234abcd]" not in recon.split("SETTLED")[0], recon)
idx = open(os.path.join(S, "out", "post_ops", "INDEX.txt")).read()
names = sorted(os.listdir(os.path.join(S, "out", "post_ops")))
ok("post_ops_files", names[0].startswith("01_feed_ops") and "INDEX.txt" in names
   and [n.split("_", 1)[1] for n in names if n != "INDEX.txt"][-6:] == ["answered_rows.json", "rule_rows.json", "undo_ops.json",
                                                                       "rule_promote.json", "state_parts.json", "culture_alerts.json"], names)
CAO = J(os.path.join(S, "out", "post_ops", [n for n in names if n.endswith("_culture_alerts.json")][0]))
ok("post_culture_alerts_file", CAO == [{"title": "IDP Culture Alerts 2026-09-07", "path": "out/culture_alerts.txt",
                                        "bytes": os.path.getsize(os.path.join(S, "out", "culture_alerts.txt"))}]
   and re.search(r"\d\d \| \d\d_culture_alerts\.json \| IDP_State folder <id: spec section 2> \| 1 file\(s\) \| create_file .*"
                 r"disableConversionToGoogleType true.*save the raw tool result as in/readback/culture_alerts_<n>\.json.*"
                 r"drive_state\.py verify in/readback/culture_alerts_<n>\.json <path>: drive part MATCH", idx), (CAO, idx))
# the verify step on a synthetic raw download_file_content result (base64 content), like a state part
import base64  # noqa: E402
_raw = os.path.join(W, "ca_raw.json")
J(_raw, {"id": "synthetic", "title": "IDP Culture Alerts 2026-09-07", "mimeType": "text/plain",
         "content": base64.b64encode(open(os.path.join(S, "out", "culture_alerts.txt"), "rb").read()).decode()})
rc, o = run(os.path.join(I, "drive_state.py"), "verify", _raw, os.path.join(S, "out", "culture_alerts.txt"))
ok("post_culture_alerts_verify_raw_match", rc == 0 and "drive part MATCH" in o, o)
J(_raw, {"content": base64.b64encode(b"ICU4B | someone else\n").decode()})
rc, o = run(os.path.join(I, "drive_state.py"), "verify", _raw, os.path.join(S, "out", "culture_alerts.txt"))
ok("post_culture_alerts_verify_raw_mismatch", rc == 1 and "drive part MISMATCH" in o, o)
ok("post_ops_index", idx.startswith("POST OPS 2026-09-07") and "NN | file | target | calls | verify" in idx and "feedcheck" in idx
   and "drive part MATCH" in idx and "IDP Feed <id: spec section 2>" in idx, idx)
ok("post_ops_keep_per_op_files", os.path.exists(os.path.join(S, "out", "feed", "ops.json")))
rr = J(os.path.join(S, "out", "post_ops", [n for n in names if "rule_rows" in n][0]))
ok("rule_rows_append_range", rr[0]["range"] == "'Learned Rules'!A6:F7" and [r[4] for r in rr[0]["values"]] == ["active", "proposed"], rr)
# chkw: a read-back with Sheets' apostrophes and trailing blanks dropped matches; a changed cell does not
f1 = os.path.join(S, "out", "post_ops", [n for n in names if "rule_rows" in n][0])
J(os.path.join(W, "rb.json"), {"range": "x", "values": [[str(v).lstrip("'") for v in r[:5]] for r in rr[0]["values"]]})
rc, o = run(RUN, "chkw", f1, 1, os.path.join(W, "rb.json"))
ok("chkw_match", rc == 0 and o.startswith("CHKW MATCH"), o)
bad = J(os.path.join(W, "rb.json")); bad["values"][1][2] = "changed"; J(os.path.join(W, "rb_bad.json"), bad)
rc, o = run(RUN, "chkw", f1, 1, os.path.join(W, "rb_bad.json"))
ok("chkw_mismatch", rc == 1 and "CHKW MISMATCH" in o and "row 2 col 3" in o, o)

# freshness (07.12.2026): post rebuilds out/culture_alerts.txt with build's function and files that; it never stops
_mc = os.path.join(S, "out", "missing_cultures.txt")
_mc_keep = open(_mc, encoding="utf-8").read()
_ca = os.path.join(S, "out", "culture_alerts.txt")
_ca_keep = open(_ca, encoding="utf-8").read()
ok("build_keeps_a_copy_of_its_alerts", open(os.path.join(S, "out", "culture_alerts_build.txt"), encoding="utf-8").read() == _ca_keep)
open(_mc, "a", encoding="utf-8").write("ICU4B Bravo Tester Two | UCx | 06/09 | the ICU Handoff\n")
for n_ in (1, 2):   # a second post compares with build's saved copy again
    rc, o = run(RUN, "post", "--date", "2026-09-07", "--work", S)
    ca = open(_ca, encoding="utf-8").read()
    ok("post_rebuilds_alerts_missing_changed_%d" % n_, rc == 0 and "ICU4B | Bravo Tester Two | Culture not on file | UCx | collected 06/09 | d1 | "
       "reported in the ICU Handoff" in ca
       and "[note] out/culture_alerts.txt rebuilt by post differs from build's" in open(os.path.join(S, "out", "run_items_post.txt")).read()
       and "rebuilt by post differs" in open(os.path.join(S, "out", "run_log.txt")).read().split("RUN NOTES", 1)[1]
       and not os.path.exists(os.path.join(S, "out", "culture_alerts_post.txt")), o[-800:])
CAO_r = J(os.path.join(S, "out", "post_ops", [n for n in sorted(os.listdir(os.path.join(S, "out", "post_ops"))) if n.endswith("_culture_alerts.json")][0]))
ok("post_files_the_rebuilt_alerts", CAO_r[0]["bytes"] == os.path.getsize(_ca), CAO_r)
open(_mc, "w", encoding="utf-8").write(_mc_keep)
_ri = os.path.join(S, "out", "run_items.txt")
_ri_keep = open(_ri, encoding="utf-8").read()
DOSE = "Vanco %d %s" % (1, "g")   # built at run time so no dose is written in the repository
open(_ri, "a", encoding="utf-8").write("[culture] Bravo Tester Two ICU4B: Pleural fluid cx (06/09), no record after 5 d\n"
                                       "[culture] Bravo Tester Two ICU4B: BCx drawn (0800 after %s, no record after 5 d\n" % DOSE +
                                       "[culture] Bravo Tester Two ICU4B: Day 11 gram negative rods, UCx (1000 CFU/ml) not updated\n")
rc, o = run(RUN, "post", "--date", "2026-09-07", "--work", S)
ca = open(_ca, encoding="utf-8").read()
ok("post_after_culture_run_items", rc == 0 and "? | ? | Culture alert, run item | Bravo Tester Two ICU4B: Pleural fluid cx (06/09), "
   "no record after 5 d | collected ? | d? | run item" in ca, o[-800:] + ca)
# no dose masking (Chris lifted the no dose rule, 07.12.2026): the text stays as written, checks_R is a warning line
ok("post_keeps_alert_text_warns_only", "BCx drawn (0800 after %s, no record after 5 d" % DOSE in ca
   and "Day 11 gram negative rods, UCx (1000 CFU/ml) not updated" in ca and "?ram" not in ca
   and "WARN checks_R text flags" in o and "left as written" in o, o[-800:] + ca)
open(_ri, "w", encoding="utf-8").write(_ri_keep)
open(_ca, "a", encoding="utf-8").write("edited by hand\n")
_cr = os.path.join(S, "out", "cards_rendered.json")
_cr_keep = open(_cr, encoding="utf-8").read()
open(_cr, "w", encoding="utf-8").write("[1, 2, 3]")    # corrupt: not a dict
rc, o = run(RUN, "post", "--date", "2026-09-07", "--work", S)
ok("post_corrupt_cards_file", rc == 0 and "STAGE OK: post" in o and open(_ca, encoding="utf-8").read() == _ca_keep
   and "WARN no usable out/cards_rendered.json of today's build" in o, o[-800:])
open(_cr, "w", encoding="utf-8").write("{not json")
rc, o = run(RUN, "post", "--date", "2026-09-07", "--work", S)
ok("post_unparsable_cards_file", rc == 0 and "STAGE OK: post" in o, o[-800:])
open(_cr, "w", encoding="utf-8").write(_cr_keep)
os.rename(os.path.join(S, "synth.py"), os.path.join(S, "synth.py.off"))     # the rebuild cannot run: build's file stays
open(_ca, "wb").write(b"ICU4B | Bravo Tester Two | Culture not on file | BCx \xff\xfe | collected 05/09 | d2 | x\n")
rc, o = run(RUN, "post", "--date", "2026-09-07", "--work", S)
os.rename(os.path.join(S, "synth.py.off"), os.path.join(S, "synth.py"))
ok("post_non_utf8_alerts_file", rc == 0 and "STAGE OK: post" in o and "was not valid UTF-8" in o
   and open(_ca, "rb").read().decode("utf-8").count("\ufffd") == 2, o[-800:])
rc, o = run(RUN, "post", "--date", "2026-09-07", "--work", S)
ok("post_again_ok", rc == 0 and "culture alerts: rebuilt, same as build's" in o
   and not os.path.exists(os.path.join(S, "out", "run_items_post.txt")), o[-500:])
# build keeps the text too, warns, and never stops on the alerts file
open(_ri, "a", encoding="utf-8").write("[culture] Bravo Tester Two ICU4B: BCx drawn (0800 after %s, no record after 5 d\n" % DOSE)
rc, o = run(RUN, "build", "--date", "2026-09-07", "--long-date", "07 September 2026", "--work", S)
ca = open(_ca, encoding="utf-8").read()
ok("build_keeps_alert_text_never_stops", rc == 0 and "STAGE OK: build" in o and "BCx drawn (0800 after %s" % DOSE in ca
   and "WARN checks_R text flags" in o
   and open(os.path.join(S, "out", "culture_alerts_build.txt"), encoding="utf-8").read() == ca, o[-800:] + ca)
open(_ri, "w", encoding="utf-8").write(_ri_keep)
rc, o = run(RUN, "build", "--date", "2026-09-07", "--long-date", "07 September 2026", "--work", S)
ok("build_restored", rc == 0 and open(_ca, encoding="utf-8").read() == _ca_keep, o[-500:])
rc, o = run(RUN, "post", "--date", "2026-09-07", "--work", S)
ok("post_restored_after_build", rc == 0, o[-500:])

# the Drive file of write_post_ops alone: no alert (the single line "no culture alerts"), over 25000 bytes ("(part n
# of N)" files cut at line boundaries, put together they are the file), a single line over the limit cut "(cut)"
sys.path.insert(0, I)
import run as RUNMOD  # noqa: E402


class _PA:
    date, full_reasons, op_gap = "2026-09-07", [], 0


class _PS:
    def __init__(self, root):
        self.work = root

    def p(self, *x):
        return os.path.join(self.work, *x)

    def has(self, *x):
        q = self.p(*x)
        return os.path.exists(q) and (os.path.isdir(q) or os.path.getsize(q) > 0)

    def fail(self, step, why):
        raise SystemExit("fail %s %s" % (step, why))


def post_ops_alerts(data):
    pw = os.path.join(W, "pw_alerts")
    shutil.rmtree(pw, ignore_errors=True)
    os.makedirs(os.path.join(pw, "in", "feed_now"))
    os.makedirs(os.path.join(pw, "out"))
    for t in ("answered", "rules"):
        J(os.path.join(pw, "in", "feed_now", t + ".json"), {"range": "x", "values": [["Key"]]})
    open(os.path.join(pw, "out", "culture_alerts.txt"), "wb").write(data if isinstance(data, bytes) else data.encode("utf-8"))
    RUNMOD.write_post_ops(_PA(), _PS(pw))
    f = [n for n in os.listdir(os.path.join(pw, "out", "post_ops")) if n.endswith("_culture_alerts.json")]
    idx_ = open(os.path.join(pw, "out", "post_ops", "INDEX.txt")).read()
    return pw, (J(os.path.join(pw, "out", "post_ops", f[0])) if f else None), idx_


pw, CAO2, _ = post_ops_alerts("")
ok("post_culture_alerts_none", CAO2 == [{"title": "IDP Culture Alerts 2026-09-07", "path": "out/post_ops/culture_alerts_none.txt", "bytes": 18}]
   and open(os.path.join(pw, "out", "post_ops", "culture_alerts_none.txt")).read() == "no culture alerts\n", CAO2)
big = "".join("ICU4B | Bravo Tester Two | Culture not updated, no record after 5 d | BCx set %04d | collected 01/09 | d6 | synth pending\n" % i
              for i in range(700))
pw, CAO3, idx3 = post_ops_alerts(big)
got = [open(os.path.join(pw, e["path"]), "rb").read() for e in CAO3]
n3 = len(CAO3)
ok("post_culture_alerts_split", len(big) > 80000 and n3 == 4 and RUNMOD.ALERTS_MAX_BYTES == 25000
   and [e["title"] for e in CAO3] == ["IDP Culture Alerts 2026-09-07 (part %d of %d)" % (i, n3) for i in range(1, n3 + 1)]
   and b"".join(got) == big.encode() and all(len(g) <= 25000 and g.endswith(b"\n") for g in got)
   and all(e["bytes"] == os.path.getsize(os.path.join(pw, e["path"])) for e in CAO3) and "| %d file(s) |" % n3 in idx3, CAO3)
pw, CAO4, _ = post_ops_alerts(big[:20000])
ok("post_culture_alerts_single_plain_title", [e["title"] for e in CAO4] == ["IDP Culture Alerts 2026-09-07"], CAO4)
wide = "ICU4B | Bravo Tester Two | Culture alert, run item | " + "\u00e9" * 30000 + " | collected ? | d? | run item\n"
pw, CAO5, _ = post_ops_alerts(wide + "second line\n")
g5 = [open(os.path.join(pw, e["path"]), "rb").read() for e in CAO5]
ok("post_culture_alerts_bytes_and_cut", len(CAO5) == 2 and all(len(g) <= 25000 for g in g5) and g5[0].endswith(b" (cut)\n")
   and g5[1] == b"second line\n" and g5[0].decode("utf-8"), [len(g) for g in g5])
pw, CAO6, idx6 = post_ops_alerts(b"ICU4B | x \xff | y\n")
ok("post_culture_alerts_non_utf8", CAO6 and open(os.path.join(pw, "out", "culture_alerts.txt"), "rb").read().decode("utf-8")
   == "ICU4B | x \ufffd | y\n" and "INDEX" not in idx6[:0], CAO6)
_ap = RUNMOD.alert_parts
RUNMOD.alert_parts = lambda *x, **k: (_ for _ in ()).throw(OSError("synthetic write failure"))
import io, contextlib  # noqa: E402
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    pw, CAO7, idx7 = post_ops_alerts("ICU4B | x | y\n")
RUNMOD.alert_parts = _ap
ok("post_culture_step_failure_is_a_warning", CAO7 is None and "WARN culture alerts not filed (OSError: synthetic write failure)" in buf.getvalue()
   and idx7.startswith("POST OPS 2026-09-07"), buf.getvalue())

# the culture machinery never stops post: items with "not updated" keep main's routes, and a fuzz over run item,
# fixed and missing_cultures lines
_fx = os.path.join(S, "out", "fixed.txt")
_fx_keep = open(_fx, encoding="utf-8").read() if os.path.exists(_fx) else ""
open(_ri, "w", encoding="utf-8").write(_ri_keep + "[gemini] Gemini register coverage not updated since 03/09\n"
                                       "[decision] Daily Cultures file not updated, which source wins?\n"
                                       "(late 07/09) [decision] Juliet Example 301: off the list?\n"
                                       "[culture] the export was truncated\n")
open(_fx, "w", encoding="utf-8").write(_fx_keep + "Culture for Bravo Tester Two not updated in state: added by the run\n"
                                       "AMS sheet not updated: rewritten by the run\n")
rc, o = run(RUN, "post", "--date", "2026-09-07", "--work", S)
rt = open(os.path.join(S, "out", "recon.txt"), encoding="utf-8").read()
rneed2, rlog2 = rt.split("NEEDS YOU", 1)[1].split("SETTLED", 1)[0], open(os.path.join(S, "out", "run_log.txt"), encoding="utf-8").read()
ok("post_not_updated_items_keep_main_routes", rc == 0 and "STAGE OK: post" in o
   and "Daily Cultures file not updated, which source wins?" in rneed2 and "(late 07/09) [decision] Juliet Example 301: off the list?" in rneed2
   and "Gemini register coverage not updated" in rlog2.split("HELD WITH GEMINI", 1)[1]
   and "Run: the export was truncated" in rlog2.split("CULTURE ALERTS", 1)[1].split("HELD WITH GEMINI", 1)[0]
   and "? | ? | Culture alert, run item | the export was truncated | collected ? | d? | run item" in open(_ca, encoding="utf-8").read()
   and "Culture for Bravo Tester Two not updated in state: added by the run" in rt.split("SETTLED BY THE RUN", 1)[1], o[-800:] + rt)
import random  # noqa: E402
rnd = random.Random(7)
FRAG = ["[culture]", "[CULTURE]", "[ culture ]", "[decision]", "[membership]", "[clinical]", "[gemini]", "[note]", "(late 07/09)",
        "(late 07/09) [culture]", "", "", ""]
BODY = ["Bravo Tester Two ICU4B: BCx (05/09) not updated", "register not updated", "Daily Cultures file not updated",
        "UCx no record after 5 d", "possible missing culture for Charlie Tester Three", "Juliet Example dc'd, swab not updated",
        "Culture not updated vs the ER note", "state chain: patch not applied", "Chris's rules not updated [k1234abcd]",
        "Test not updated, no record after 5 d: Alpha Tester One PCR (01/09)", "BCx | 05/09 | not on file", "| | |",
        "transferred; culture not updated", "Gemini: verification row not updated", "AMS sheet not updated",
        "screen not updated, comma"]
# a dose in an item that reaches the email blocks recon's own checks_R (as on main, not the culture machinery); in a
# culture item it goes to the alerts file only, as written (a warning line)
DOSED = ["[culture] Bravo Tester Two ICU4B: BCx drawn (0800 after %s" % DOSE, "[culture] UCx not updated \u2014 dash"]
fails = []
for k in range(12):
    lines = ["%s %s" % (rnd.choice(FRAG), rnd.choice(BODY)) for _ in range(rnd.randint(1, 6))] + rnd.sample(DOSED, rnd.randint(0, 2))
    open(_ri, "w", encoding="utf-8").write(_ri_keep + "\n".join(lines) + "\n")
    open(_fx, "w", encoding="utf-8").write(_fx_keep + "\n".join(rnd.choice(BODY) for _ in range(rnd.randint(0, 3))) + "\n")
    if k % 4 == 3:
        open(_mc, "a", encoding="utf-8").write(rnd.choice(BODY) + "\n")
    rc, o = run(RUN, "post", "--date", "2026-09-07", "--work", S)
    if rc != 0 or "STAGE OK: post" not in o or "\u2014" in open(_ca, encoding="utf-8").read():
        fails.append((lines, o[-400:]))
ok("post_never_stopped_by_culture_machinery", not fails, fails[:2])
open(_ri, "w", encoding="utf-8").write(_ri_keep)
open(_fx, "w", encoding="utf-8").write(_fx_keep)
open(_mc, "w", encoding="utf-8").write(_mc_keep)
rc, o = run(RUN, "post", "--date", "2026-09-07", "--work", S)
ok("post_restored_ok", rc == 0, o[-400:])

# ======================================================================= B. membership
M = os.path.join(W, "member")
os.makedirs(M)


def rec(name, mrn, active=True, archived=None, room="701"):
    return {"name": name, "aliases": [], "mrn": mrn, "first_seen": "2026-11-20", "last_seen": "2026-11-27", "active": active,
            "archived": archived, "archived_reason": "x" if archived else "", "abx_history": [], "pendings_state": [],
            "synth": {"_room": room, "_group": "7th floor", "_fellow": "CH", "_tags": [], "one_liner": "60M"}}


def as_pt(name, mrn, room):
    return {"mrn": mrn, "name": name, "room": room, "group": "7th floor", "age": "60", "flags": [], "once_only": False,
            "drugs": ["Mero"], "standing_drugs": ["Mero"], "orders": [{"drug": "Mero", "freq": "q8h", "valid_from": "2026-11-27", "once": False}]}


state = {"version": 2, "date": "2026-11-27", "next_pid": 20, "observations": [], "roster_last": None,
         "as_snapshot": {"list_date": "2026-11-27", "patients": [as_pt("Alpha Example", "900001", "701")]},
         "patients": {"P0001": rec("Alpha Example", "900001"), "P0002": rec("Bravo Example", "900002", room="702"),
                      "P0003": rec("Charlie Example", "900003"), "P0004": rec("Delta Example", "900004"),
                      "P0005": rec("Echo Example", "900005", False, "2026-11-20"),
                      "P0006": rec("Foxtrot Example", "900006", False, "2026-11-20"),
                      "P0007": rec("Golf Example", "900007", False, "2026-11-20", room="707"),
                      "P0008": rec("Hotel Example", "900008"),
                      "P0009": rec("India Example", "900009", False, "2026-11-27")}}
J(os.path.join(M, "state.json"), state)
J(os.path.join(M, "as_yday.json"), {"list_date": "2026-11-27", "patients": [as_pt("Alpha Example", "900001", "701")]})
J(os.path.join(M, "as_today.json"), {"list_date": "2026-11-28", "patients": [as_pt("Alpha Example", "900001", "701"),
                                                                              as_pt("Echo Example", "900005", "705")]})


def ward(name, room, text, consult=True):
    return {"doc": "floors", "section": "", "room": room, "name": name, "cells": {"SYNTHESIS": text}, "text": text,
            "dated_lines": [], "id_consult": consult, "uc_id": False, "active": []}


J(os.path.join(M, "wards.json"), [ward("Foxtrot Example", "706", "27/11: ID consulted again for new fever"),
                                  ward("India Example", "709", "26/11: ID consulted earlier"),
                                  ward("Hotel Example", "708", "27/11: afebrile", consult=False)])
J(os.path.join(M, "ams.json"), [])
write(os.path.join(M, "roster.txt"), "701 Alpha Example CH\n708 Hotel Example CH\n")
write(os.path.join(M, "email.txt"), "Good morning,\nDelta Example: ID signed off today.\nGolf Example readmitted overnight, we follow her again.\n")
J(os.path.join(M, "svc.json"), {"last_edit_at": "2026-11-27T16:00:00+00:00",
                                "patients": [{"pid": "P0001", "name": "Alpha Example", "updated_at": "2026-11-27T15:00:00+00:00"},
                                             {"pid": "P0008", "name": "Hotel Example", "updated_at": "2026-11-27T15:00:00+00:00"}],
                                "removed": [{"pid": "P0003", "name": "Charlie Example", "removed_at": "2026-11-27T10:00:00+00:00"}]})


def match(out, *extra, email="email.txt", state_p="state.json", as_t="as_today.json"):
    rc, o = run(os.path.join(I, "match.py"), os.path.join(M, state_p), os.path.join(M, as_t) if as_t != "MISSING" else "MISSING",
                os.path.join(M, "wards.json"), os.path.join(M, "ams.json"), os.path.join(M, out), "--date", "28.11.2026",
                "--roster", os.path.join(M, "roster.txt"), "--as-yday", os.path.join(M, "as_yday.json"), "--allow-orphans",
                "--update-text", os.path.join(M, email), os.path.join(M, "svc.json"), *extra)
    ok("match_runs_" + out, rc == 0, o)
    c = J(os.path.join(M, out, "census.json"))
    fl = open(os.path.join(M, out, "flags.txt")).read()
    return {p["pid"]: p for p in c["patients"]}, c, fl


cen, c, fl = match("m1")
ok("member_fellow_removal", "P0003" not in cen and "removed: Charlie Example (P0003): removed by a fellow in the service list" in fl, fl)
# ask-only free text (Chris 10.12.2026): a sign-off line in an update email asks, never removes
mq1 = J(os.path.join(M, "m1", "membership_q.json"))
ok("member_signed_off_email_asks", "P0004" in cen and "removed: Delta Example" not in fl and any(q.get("pid") == "P0004" for q in mq1), fl)
ok("member_absence_never_removes", "P0002" in cen and "possibly gone: P0002 absent from AS list, handoffs and emails" in fl
   and cen["P0002"]["room"] == "702", fl)
ok("member_kept_flag", "kept: Bravo Example (P0002)" in fl, fl)
ok("member_not_possibly_gone_when_seen", "possibly gone: P0001" not in fl and "possibly gone: P0008" not in fl, fl)
ok("member_reentry_as_list", "P0005" in cen and "re-entered: P0005 AS list standing therapy new since removal" in fl
   and cen["P0005"]["reentered"].startswith("AS list"), fl)
ok("member_reentry_handoff", "P0006" in cen and "re-entered: P0006 handoff floors Cs ID row 27/11" in fl and cen["P0006"]["room"] == "706", fl)
ok("member_reentry_email_asks", "P0007" not in cen and "not re-entered: P0007 update email 2026-11-28 names them for ID: asked" in fl
   and any(q.get("pid") == "P0007" and q.get("kind") == "email" for q in mq1), fl)
ok("member_old_row_stays_off", "P0009" not in cen and any(o["pid"] == "P0009" for o in c["cs_id_offlist"]), c["cs_id_offlist"])
st = J(os.path.join(M, "m1", "state_matched.json"))
ok("member_removed_state", st["patients"]["P0003"]["active"] is False and st["patients"]["P0003"]["archived"] == "2026-11-28"
   and "removed by a fellow" in st["patients"]["P0003"]["archived_reason"])
# a full roster block in a newer update email decides; an email older than the service list's last edit does not
write(os.path.join(M, "email_block.txt"), "701 Alpha Example CH\n702 Bravo Example MA\n703 Charlie Example CH\n704 Delta Example CH\n"
      "705 Echo Example CH\n")   # 10.12.2026: a full block names at least half of the list
cen, c, fl = match("m2", email="email_block.txt")
ok("member_roster_block_omits_asks", "P0008" in cen and "removed: Hotel Example" not in fl and "P0002" in cen
   and any(q.get("pid") == "P0008" for q in J(os.path.join(M, "m2", "membership_q.json"))), fl)
write(os.path.join(M, "email_old.txt"), "=== 2026-11-27T08:00:00\n701 Alpha Example CH\n702 Bravo Example MA\n705 Echo Example CH\n")
cen, c, fl = match("m3", email="email_old.txt")
ok("member_old_block_ignored", "P0008" in cen and "omitted from" not in fl, fl)
# the service list put a removed patient back later: not removed
sv = J(os.path.join(M, "svc.json"))
sv["patients"].append({"pid": "P0003", "name": "Charlie Example", "updated_at": "2026-11-27T12:00:00+00:00"})
J(os.path.join(M, "svc.json"), sv)
cen, c, fl = match("m4")
ok("member_readded_by_fellow", "P0003" in cen, fl)

# ======================================================================= C. AS list missing by 08:00
cen, c, fl = match("c1", "--as-missing", as_t="MISSING")
d = J(os.path.join(M, "c1", "delta.json"))
ok("as_missing_delta", d.get("as_missing") and not d["computed"]
   and d["reason"] == "AS list 28.11.2026 not received by 08:00; delta follows when it arrives", d)
ok("as_missing_rooms_from_yday", cen["P0001"]["room"] == "701" and cen["P0001"]["room_source"] == "as" and "P0005" not in cen, cen.get("P0001"))
ok("as_missing_state_marked", J(os.path.join(M, "c1", "state_matched.json")).get("as_missing_days") == ["2026-11-28"])
rc, o = run(os.path.join(I, "render_delta.py"), os.path.join(M, "c1", "delta.json"), "MISSING", os.path.join(M, "c1", "new_mrns.json"),
            os.path.join(M, "c1", "delta2.html"), os.path.join(M, "c1", "delta2.txt"))
txt = open(os.path.join(M, "c1", "delta2.txt")).read()
ok("as_missing_delta_report_one_line", rc == 0 and txt == "AS LIST DELTA REPORT\nAS list 28.11.2026 not received by 08:00; delta follows when it arrives\n"
   and "not received by 08:00" in open(os.path.join(M, "c1", "delta2.html")).read(), txt)
# next morning: the list arrives; the delta is taken against the last list consumed (27.11) and names the missed day
st = J(os.path.join(M, "c1", "state_matched.json"))
J(os.path.join(M, "state_c2.json"), st)
J(os.path.join(M, "as_d3.json"), {"list_date": "2026-11-29", "patients": [as_pt("Alpha Example", "900001", "701"),
                                                                           as_pt("Echo Example", "900005", "705")]})
rc, o = run(os.path.join(I, "match.py"), os.path.join(M, "state_c2.json"), os.path.join(M, "as_d3.json"), os.path.join(M, "wards.json"),
            os.path.join(M, "ams.json"), os.path.join(M, "c2"), "--date", "29.11.2026", "--roster", os.path.join(M, "roster.txt"),
            "--allow-orphans", "--last-delta-sent", "28.11.2026")
d2 = J(os.path.join(M, "c2", "delta.json"))
ok("as_missing_next_delta", rc == 0 and d2["computed"] and d2["yday_date"] == "2026-11-27" and d2["missed_dates"] == ["2026-11-28"]
   and d2.get("late_days") == ["2026-11-28"] and [p["mrn"] for p in d2["new"]] == ["900005"], (o, d2))
ok("as_missing_cleared", "as_missing_days" not in J(os.path.join(M, "c2", "state_matched.json")))

# ======================================================================= D. learned rules in recon
rt = os.path.join(W, "rules_tab.json")
J(rt, {"values": [["No", "Date", "Rule", "From", "Status", "Notes"], ["1", "'27/11/26", "Plain rule", "kabcdef01", "proposed", ""],
                  ["2", "'28/11/26", "Typed rule", "RULE", "active", ""], ["3", "'28/11/26", "Undone rule", "RULE", "undone", ""]]})
rc, o = run(os.path.join(I, "recon.py"), "--date", "2026-11-28", "--out", os.path.join(W, "r.txt"), "--learned", rt)
t = open(os.path.join(W, "r.txt")).read()
ok("recon_rules_learned", "L1. Plain rule (from item kabcdef01; proposed, binds tomorrow unless you reply undo)" in t
   and "L2. Typed rule (general rule)" in t and "Undone rule" not in t, t)
rc, o = run(os.path.join(I, "recon_reply.py"), "promote", os.path.join(W, "pr"), "--date", "2026-11-28", "--rules-tab", rt)
ok("promote_after_one_email", rc == 0 and J(os.path.join(W, "pr", "promote_ops.json")) == [{"range": "'Learned Rules'!E2", "values": [["active"]]}], o)
rc, o = run(os.path.join(I, "recon_reply.py"), "promote", os.path.join(W, "pr2"), "--date", "2026-11-27", "--rules-tab", rt)
ok("no_promote_same_day", J(os.path.join(W, "pr2", "promote_ops.json")) == [] and "1 still proposed" in o, o)

# ======================================================================= E. coverage gate
CV = os.path.join(W, "cov")
os.makedirs(CV)
J(os.path.join(CV, "census.json"), {"patients": [{"pid": "Q1", "name": "Kilo Example", "mrn": "800001", "as_admission": "2026-11-20"}]})
write(os.path.join(CV, "day_updates.txt"), "=== Q1 | 701 | Kilo Example | x\n[SYNTHESIS] 27/11: CT abdomen collection, drain placed. "
      "28/11 febrile 38.9 o/n, BCx sent. 28/11: no need for MRI brain\n[PENDINGS] Monitor fever 28/11\n")
J(os.path.join(CV, "cultures.json"), {"specimens": [
    {"mrn": "800001", "patient": "Kilo Example", "final": True, "collected": "2026-11-25", "final_date": "2026-11-27", "specimen": "Urine",
     "specimen_short": "urine", "organisms": ["Pseudomonas aeruginosa"], "sid": "1", "result": "", "source": "Cultures 2026-11-27"},
    {"mrn": "800001", "patient": "Kilo Example", "final": True, "collected": "2026-11-24", "final_date": "2026-11-26", "specimen": "Wound",
     "specimen_short": "wound", "organisms": ["Staphylococcus aureus"], "sid": "2", "result": "", "source": "Cultures 2026-11-26"},
    {"mrn": "800001", "patient": "Kilo Example", "final": True, "collected": "2026-10-01", "final_date": "2026-10-03", "specimen": "Blood",
     "specimen_short": "blood", "organisms": ["Candida albicans"], "sid": "3", "result": "", "source": "earlier admission"}]})
syn = ('SYNTH = {"Q1": {"name": "Kilo Example", "one_liner": "50M", "updates": ["28/11: fever 38.9 overnight 27/11, BCx x2"],'
       ' "issues": [{"dx": "Liver abscess (27/11) | CT 27/11 collection, drain", "abx": []}], "micro": [%s], "pendings": []}}\n'
       'WA = {}\nWAIVED = %s\n')
write(os.path.join(CV, "s1.py"), syn % ('"25/11 UCx P. aeruginosa S Cipro"', "{}"))
rc, o = run(os.path.join(I, "idp10.py"), "coverage", os.path.join(CV, "s1.py"), os.path.join(CV, "census.json"), os.path.join(CV, "o1"),
            "--date", "2026-11-28", "--day-updates", os.path.join(CV, "day_updates.txt"), "--cultures", os.path.join(CV, "cultures.json"))
g = open(os.path.join(CV, "o1", "coverage_gate.txt")).read()
ok("coverage_miss_blocks", rc == 1 and "COVERAGE FAIL: 1 missed (final culture 1)" in o and "Staphylococcus aureus" in g, g)
ok("coverage_tolerant", "UCx" not in g and "febrile" not in g and "MRI" not in g and "Monitor" not in g and "Candida" not in g, g)
write(os.path.join(CV, "s2.py"), syn % ('"25/11 UCx P. aeruginosa S Cipro", "24/11 Wound MSSA (final 26/11)"', "{}"))
rc, o = run(os.path.join(I, "coverage_gate.py"), os.path.join(CV, "s2.py"), os.path.join(CV, "census.json"), os.path.join(CV, "o2"),
            "--date", "2026-11-28", "--day-updates", os.path.join(CV, "day_updates.txt"), "--cultures", os.path.join(CV, "cultures.json"))
ok("coverage_abbreviation_mssa", rc == 0 and o.startswith("COVERAGE OK: ") and "0 waived, 0 missed" in o, o)
write(os.path.join(CV, "s3.py"), syn % ('"25/11 UCx P. aeruginosa S Cipro"', '{"Q1": [{"item": "Wound 2: Staphylococcus aureus", "reason": "test"}]}'))
rc, o = run(os.path.join(I, "coverage_gate.py"), os.path.join(CV, "s3.py"), os.path.join(CV, "census.json"), os.path.join(CV, "o3"),
            "--date", "2026-11-28", "--day-updates", os.path.join(CV, "day_updates.txt"), "--cultures", os.path.join(CV, "cultures.json"))
ok("coverage_waiver", rc == 0 and "1 waived" in o and "WAIVED Q1" in open(os.path.join(CV, "o3", "coverage_gate.txt")).read(), o)
rc, o = run(os.path.join(I, "coverage_gate.py"), os.path.join(CV, "s1.py"), os.path.join(CV, "census.json"), os.path.join(CV, "o4"),
            "--date", "2026-11-28", "--day-updates", os.path.join(CV, "day_updates.txt"), "--cultures", os.path.join(CV, "cultures.json"), "--warn-only")
ok("coverage_warn_only", rc == 0 and o.startswith("COVERAGE WARN: 1 missed"), o)
print("STAGES TESTS OK")
