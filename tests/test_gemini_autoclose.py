#!/usr/bin/env python3
"""Auto-close of Gemini disputes (Chris 17.12.2026, go 18.12.2026), fictional data only.

Usage: test_gemini_autoclose.py <toolkit idp/idp dir> <workdir> <stage dir of test_stages.py>
Prints "CHECK <name> OK" per check; exit 1 on the first failure; "GEMINI AUTOCLOSE TESTS OK" at the end.

  G1  the rule classifier: each rule of recon.AUTOCLOSE_RULES on a dispute it settles, near misses stay open; the
      off list set (not in today's census, the Feed Patients rows name the reason; nothing without the feed or the census)
  G2  the N runs counter, over four runs of one Gemini Review tab and one run item: run 1 nothing closes; run 2 the
      disputes on off service or discharged patients close (review rows and a run item), a rule dispute does not yet;
      run 3 the rule disputes close, the other disputes surface as "Unsolved with Gemini for 3 runs"; a patient off
      service in the feed but on today's census never closes by the off service rule
  G3  each closure: an out/autoclose_rows.json Answered Items row (key, date, item, empty answer, "Applied as"
      auto-closed: ..., empty Until), one counted line under SETTLED BY THE RUN (no patient name), the run log section,
      "auto_closed" in recon.json, the RECON OK suffix, checks_R clean; closed items never under NEEDS YOU and never
      held; the next day a closed item is skipped as auto-closed (not as one of Chris's answers)
  G4  a new fact reopens: Gemini's statement changed is a new key, counted from 1; only the run's reason changed keeps
      a review row closed; a run item's changed text is a new key
  G5  old state loading: a "recon" block written by the code before this change (pinned_tree.BEFORE_GEMINI_AUTOCLOSE,
      or by hand in a shallow clone) with disputes held for several runs closes them on the first run, with their count
  G6  run.py post on the stage: a rule dispute held for two runs closes on the third, its row is appended to Answered
      Items after out/answered_rows.json in the one append op, a key the tab already holds is not appended again
  G8  every patient off the list, whatever the date (Chris 23.12.2026): old Watch rows, a row still Active in the feed
      written before the removal and a pid merged into an off list record close; the patient on the list under another
      pid (merged, newer record, same MRN) or active in the state stays open; signed off and still followed closes; a
      closed dispute stays closed when its pid is merged into a listed one; the code before that change left the Watch row open; mutants
  G7  differential: with no dispute to close, recon (the routing inputs over several days) and run.py build and post
      on the stage give the same files as the code before this change
  G9  as shipped (Chris 01.01.2027): a dispute stays open after its patient left and surfaces on run 3; a row with Resolved
      filled and Escalated empty is never raised, a rejected one included; with Escalated left it is still raised and listed; a dispute closed before stays closed, its patient back on the list too
"""
import json, os, re, shutil, subprocess, sys

I, W, STAGE = os.path.abspath(sys.argv[1]), sys.argv[2], os.path.abspath(sys.argv[3])
_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if not os.path.isabs(W) or os.path.abspath(W) in (_REPO, os.path.dirname(_REPO), "/") or os.path.abspath(W).startswith(_REPO + os.sep):
    sys.exit("refusing workdir %r: give an absolute path outside the repository (it is deleted first)" % W)
W = os.path.abspath(W)
shutil.rmtree(W, ignore_errors=True)
os.makedirs(W)
PY = sys.executable
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, I)
import pinned_tree  # noqa: E402
import recon  # noqa: E402

os.environ.setdefault("IDP_RECIPIENT", "user@example.invalid")


def ok(name, cond, detail=""):
    if not cond:
        print("CHECK %s FAILED%s" % (name, (": " + str(detail)[-2500:]) if detail else ""))
        sys.exit(1)
    print("CHECK %s OK" % name)


def P(*n):
    return os.path.join(W, *n)


def J(p, o):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump(o, open(p, "w"), ensure_ascii=False)
    return p


def jl(p):
    return json.load(open(p))


def section(text, head, nxt):
    return text.split(head, 1)[1].split(nxt, 1)[0] if head in text else ""


# ======================================================================= G1 classifier and off service set
RULE_CASES = [   # Gemini's statement alone
    ("The ICU transfer (a non-ID event) should be in updates", "updates_nonid"),
    ("The IM events belong in updates", "updates_nonid"),
    ("The antimicrobial line reads oddly; it follows the antimicrobial line grammar", "abx_line_grammar"),
    ("abx notation looks odd; it matches the notation", "abx_line_grammar"),
    ("The run used the AS list admission date 02/12; the ICU handoff says 01/12", "as_list_wins"),
    ("The run kept the AS list's restricted status; the Floors doc says it is unrestricted", "as_list_wins"),
    ("The run used the AS list for restricted Mero; the ICU handoff says it is unrestricted", "as_list_wins"),   # a drug name: not denied here
]
NEAR_MISSES = [
    # negation or contrast words (fourth review): Gemini may be right
    "The IM events belong in updates, not updates_nonid",
    "The antimicrobial line reads oddly though it follows the antimicrobial line grammar",
    "The antimicrobial line follows the grammar; however it reads oddly",
    "The run used the AS list admission date 02/12; the ICU handoff says 01/12, a typo",
    "The run used the AS list admission date 02/12; the ICU handoff date is outdated",
    "The ICU transfer (a non-ID event) should be in updates, fever since 10/12",
    "The ICU transfer (a non-ID event) should be in updates, it is ID",
    "The run used the AS list for restricted Mero, rather than the ICU handoff",
    # more clinical words and units, and the toolkit's drug list
    "The ICU transfer (a non-ID event) should be in updates, 500mg",
    "The ICU transfer (a non-ID event) should be in updates, 15mg/kg",
    "The ICU transfer (a non-ID event) should be in updates, q 8h",
    "The ICU transfer (a non-ID event) should be in updates, TDS",
    "The ICU transfer (a non-ID event) should be in updates, CKD",
    "The ICU transfer (a non-ID event) should be in updates, Cr 2.1",
    "The ICU transfer (a non-ID event) should be in updates, KPC",
    "The ICU transfer (a non-ID event) should be in updates, IV to PO",
    "The ICU transfer (a non-ID event) should be in updates, step down",
    "The insulin start (a non-ID event) should be in updates",
    "The antimicrobial line follows the grammar, CRAB",
    "updates_nonid misses the ICU transfer",
    "the IM consult is not documented",
    "Gemini reads Mero as continuous",
    "the AS list shows Mero since 01/12",
    "the ICU handoff says admitted 02/12",
    "format of the patient name",
    "Mero course formatted as ongoing",
    "restricted Mero started 01/12 per the ICU handoff, the AS list differs",
    "the Floors doc says Mero is restricted since 01/12, the AS list differs",          # was a positive case
    # holes the review found in the drug date guard
    "the ICU handoff says restricted Mero begun 10/12, the AS list differs",
    "the ICU handoff says restricted Mero discontinued 12/12, the AS list differs",
    "restricted Mero from 05/12 per the ICU handoff, the AS list differs",
    "restricted Mero restarted per the ICU handoff, day 3, the AS list differs",
    # clinical disputes never close by a format rule
    "Vanco line grammar ignores the renal dose adjustment",
    "wrong drug in the abx line, the grammar hides it",
    "the C diff course grammar, Vanco PO",
    "IM events in updates: the allergy belongs in updates, a non-ID event",
    # direction: Gemini says the run broke the rule (Gemini right): stays open
    "The IM event was placed in updates, it should be in updates_nonid",
    "The run used the ICU handoff admission date, the AS list wins for admission dates",
    "Mero line breaks the antimicrobial line grammar",
    "abx notation of Vanco is wrong",
    "The ICU transfer, a non-ID event, is missing from updates_nonid",
    # direction not plain (neither side): stays open
    "updates and updates_nonid both carry the non-ID ICU transfer, placed twice",
    "the AS list and the ICU handoff differ on restricted Mero",
    "a question on the Mero abx line grammar",
    # describing verbs are no ask (third review)
    "The non-ID event is placed in updates. Wrong.",
    "IM event placed in updates; we disagree",
    "The non-ID event was put in updates",
    "The non-ID event is placed in updates",
    # a grammar requirement the run missed
    "The antimicrobial line follows the grammar but the route is omitted",
    "The abx line follows the grammar, the day count is missing",
    "abx grammar requires day X of Y, the run printed day X",
    "per the abx line grammar the route comes first",
    "The abx line follows the grammar, no route shown",
    # the handoff's value as Gemini's own reading, or the run took the handoff's
    "The ward docs say admission date 12/12; the AS list says 10/12",
    "per the ICU handoff, admission date 03/12 vs AS list",
    "AS list shows the restricted drug but per the ward docs it is not given",
    "The run took the admission date from the ICU handoff, the AS list says 10/12",
    "The run used the AS list admission date, but it is wrong per the ICU handoff",
    "The run used the AS list admission date; per the ICU handoff it is 03/12",
    "The run used the AS list admission date; the ward docs give 03/12 from the ICU handoff",
    # a drug name keeps a format rule open
    "The ICU transfer and the Vanco start (a non-ID event) should be in updates",
    "The Mero line reads oddly though it follows the antimicrobial line grammar",
    "The antimicrobial line reads oddly though it follows the grammar, 2 g",
    "The non-ID event should be in updates, ESBL screen",
    # more clinical words
    "Mero dosage wrong in the abx line grammar",
    "Mero dosage shown, the abx line follows the grammar",
    "Vanco trough not shown, the course follows the grammar",
    "Vanco course grammar, should be PO for CDI, though it follows the grammar",
    "abx grammar hides the switch to Tazo, the line follows the grammar",
    "the IM update about AKI belongs in updates not updates_nonid",
    # a date in an AS list dispute that is not the admission's
    "restricted Mero per the ICU handoff dated 01/12, the AS list says 03/12",
    "restricted Mero per the ICU handoff dated 2026-12-01, the AS list says 2026-12-03",
    "restricted Mero per the ICU handoff 01.12, the AS list says 03.12",
    "The run used the AS list for restricted Mero; the ICU handoff dated 01/12 says not restricted",
    "The run used the AS list for restricted Mero; the ICU handoff dated 2026-12-01 says not restricted",
    "The run used the AS list for restricted Mero; the ICU handoff dated 01/12 says unrestricted",
    "The run used the AS list for restricted Mero; the ICU handoff dated 2026-12-01 says unrestricted",
]
got = [recon.autoclose_rule(t) for t, _ in RULE_CASES]
ok("g1_each_rule", got == [r for _, r in RULE_CASES], list(zip(got, [r for _, r in RULE_CASES])))
ok("g1_near_misses_stay_open", [recon.autoclose_rule(t) for t in NEAR_MISSES] == [None] * len(NEAR_MISSES),
   [(t, recon.autoclose_rule(t)) for t in NEAR_MISSES])
ok("g1_rules_one_table", sorted(recon.AUTOCLOSE_RULES) == ["abx_line_grammar", "as_list_wins", "updates_nonid"]
   and all(r["cite"] and r["groups"] for r in recon.AUTOCLOSE_RULES.values())
   and (recon.AUTOCLOSE_OFF_RUNS, recon.AUTOCLOSE_RULE_RUNS) == (2, 3))
# the rule reads Gemini's statement only: never the run's reply, never the item header
RI = ("Run: Gemini review row 4, P9001 Alpha Example updates (rejected): ICU transfer missing from updates ; "
      "Claude: a non-ID event, it belongs in updates_nonid")
W1 = "Run: Gemini review row 3, P9001 Alpha Example abx (partly): the abx line does not show the route, Claude: the line follows the grammar"
W2 = "Run: Gemini review row 3, P9001 Alpha Example abx (partly): the abx line has no route (our reply: per the grammar the route is optional)"
W3 = "Run: Gemini review row 3, P9001 Alpha Example abx (partly): the abx line reads oddly. Claude: it follows the abx line grammar"
W4 = "Run: Gemini review row 3, P9001 Alpha Example updates (partly): IM event belongs in updates; run had wrong dose ; Claude: no"
W5 = "Run: Gemini point P0003 trough level: IM event belongs in updates"
W6 = "Run: Gemini review row 3, P9001 Alpha Example abx (partly): the abx line reads oddly, Claude's reply: it follows the abx line grammar"
W7 = "Run: Gemini review row 3, P9001 Alpha Example abx (partly): the abx line reads oddly, our reason: it follows the abx line grammar"
W8 = "Run: Gemini review row 3, P9001 Alpha Example abx (partly): the abx line reads oddly. we checked: it follows the abx line grammar"
ok("g1_reply_cut_more_markers", [recon.dispute_statement("run_item", x) for x in (W6, W7, W8)] == ["the abx line reads oddly,"] * 2
   + ["the abx line reads oddly"], [recon.dispute_statement("run_item", x) for x in (W6, W7, W8)])
ok("g1_reply_cut_everywhere", [recon.dispute_statement("run_item", x) for x in (W1, W2, W3)]
   == ["the abx line does not show the route", "the abx line has no route", "the abx line reads oddly"]
   and all(recon.autoclose_rule(recon.dispute_statement("run_item", x), x) is None for x in (W1, W2, W3)),
   [recon.dispute_statement("run_item", x) for x in (W1, W2, W3)])
ok("g1_deny_reads_whole_item", recon.dispute_statement("run_item", W4) == "IM event belongs in updates"
   and recon.autoclose_rule(recon.dispute_statement("run_item", W4)) == "updates_nonid"
   and recon.autoclose_rule(recon.dispute_statement("run_item", W4), W4) is None
   and recon.autoclose_rule(recon.dispute_statement("run_item", W5)) == "updates_nonid"
   and recon.autoclose_rule(recon.dispute_statement("run_item", W5), W5) is None)
ok("g1_statement_only", recon.dispute_statement("run_item", RI) == "ICU transfer missing from updates"
   and recon.autoclose_rule(recon.dispute_statement("run_item", RI)) is None
   and recon.dispute_statement("review", "anything", "the statement") == "the statement"
   and recon.dispute_statement("run_item", "Run: Gemini review row 5, abx grammar (partly): Mero reads oddly") == "Mero reads oddly")
FP = [["P9001", "1001", "Alpha Example", "Active"], ["P9002", "1002", "Bravo Example", "Off service 10/12/26"],
      ["P9003", "1003", "Charlie Example", "Discharged 11/12/26"], ["P9004", "1004", "Delta Example", "Off service 09/12/26"],
      ["P9005", "1005", "Echo Example", "Active"], ["P9006", "1006", "Foxtrot Example", "Off service 08/12/26"],
      ["P9006", "1006", "Foxtrot Example", "Active"], ["P9007", "1007", "Golf Example", "Watch 10/12/26"],
      ["P9009", "1009", "India Example", "Off service 05/12/26"], ["P9009", "1009", "India Example", "Watch 10/12/26"]]
CEN = {"patients": [{"pid": "P9001", "name": "Alpha Example"}, {"pid": "P9004", "name": "Delta Example"},
                    {"pid": "P9005", "name": "Echo Example"}]}
GS = recon.gone_state(FP, CEN)
ok("g1_gone_state", [GS(x) for x in ("P9001", "P9002", "P9003", "P9004", "P9005", "P9006", "P9007", "P9008", "P9009", None, "")]
   == [None, "off service", "discharged", None, None, "removed", "discharged", "removed", "discharged", None, None],
   [GS(x) for x in ("P9001", "P9002", "P9003", "P9004", "P9005", "P9006", "P9007", "P9008")])
ok("g1_no_feed_or_census_nothing_gone", recon.gone_state([], CEN)("P9008") is None and recon.gone_state(FP, None)("P9002") is None
   and recon.gone_state(FP, {"patients": []})("P9002") is None)

# --resolved: post passes the Answered Items tab form ({"values": ...}); a list of {key, until} also works, an entry
# with "applied" (or "applied_as") starting "auto-closed: " is an auto-closure, one without it is one of Chris's answers
J(P("res_list.json"), [{"key": "k11111111", "until": "", "applied": "auto-closed: patient removed after 2 runs"},
                       {"key": "k22222222", "until": ""}, {"key": "k33333333", "until": "", "applied_as": "Auto-closed: rule x"}])
J(P("res_tab.json"), {"values": [["Key", "Date answered", "Item", "Chris answer", "Applied as", "Until"],
                                 ["k11111111", "18/12/26", "x", "", "auto-closed: patient removed after 2 runs", ""],
                                 ["k22222222", "18/12/26", "x", "yes", "applied", ""]]})
ok("g1_resolved_forms", recon.load_autoclosed(P("res_list.json")) == {"k11111111": "auto-closed: patient removed after 2 runs",
                                                                      "k33333333": "auto-closed: rule x"}
   and recon.load_autoclosed(P("res_tab.json")) == {"k11111111": "auto-closed: patient removed after 2 runs"}
   and recon.load_resolved(P("res_list.json"), "2026-12-18") == {"k11111111", "k22222222", "k33333333"})

# ======================================================================= G2..G4 four runs
FEED = P("feed")
J(os.path.join(FEED, "patients.json"), {"values": [["pid", "MRN", "Name", "Status"]] + FP})
J(P("census.json"), CEN)
HDR = ["Date", "pid", "Patient", "Field", "View", "Statement", "Evidence", "Claude reply", "Claude reason", "Resolved", "Escalated"]
ROWS = {
    "A": ["09/12/26", "P9002", "Bravo Example", "status", "disagree", "Still Active in the register", "register", "rejected", "Off service 10/12", "", "Y"],
    "B": ["09/12/26", "P9003", "Charlie Example", "issues", "disagree", "Pneumonia improving", "note", "rejected", "Not in the notes", "", "Y"],
    "C": ["09/12/26", "P9004", "Delta Example", "issues", "disagree", "Fever resolved", "note", "rejected", "Febrile 10/12", "", "Y"],
    "D": ["09/12/26", "P9001", "Alpha Example", "updates", "disagree", "The ICU transfer (a non-ID event) should be in updates", "note", "rejected",
          "A non-ID event, it belongs in updates_nonid", "", "Y"],
    "E": ["09/12/26", "P9005", "Echo Example", "courses", "disagree", "The antimicrobial line reads oddly; it follows the antimicrobial line grammar", "note", "rejected",
          "The antimicrobial line grammar of the spec", "", "Y"],
    "F": ["09/12/26", "P9005", "Echo Example", "admission", "disagree", "The run used the AS list admission date 02/12; the ICU handoff says 01/12", "note", "rejected",
          "The pharmacy AS list wins over a handoff for admission dates", "", "Y"],
    "G": ["09/12/26", "P9001", "Alpha Example", "updates", "missing", "updates_nonid misses the ICU transfer", "note", "rejected",
          "Not in the sources", "", "Y"],
    "H": ["09/12/26", "P9007", "Golf Example", "issues", "disagree", "Late culture not in the block", "note", "rejected",
          "Watch, the block is final", "", "Y"],                                                       # Watch: closes as discharged
    "I": ["09/12/26", "P9008", "Hotel Example", "issues", "disagree", "Still on the list", "note", "rejected",
          "Removed in the app", "", "Y"],                                                              # no feed row: removed
    "K": ["09/12/26", "P9001", "Alpha Example", "updates", "disagree", "ICU transfer missing from updates", "note", "rejected",
          "A non-ID event, it belongs in updates_nonid", "", "Y"],                                     # rule words only in the reply
    "L": ["09/12/26", "P9005", "Echo Example", "courses", "disagree", "Vanco line grammar ignores the renal dose adjustment",
          "note", "rejected", "The antimicrobial line grammar of the spec", "", "Y"],                  # clinical: never by rule
}
ORDER = "ABCDEFGHIKL"
ITEM_OFF = "[gemini] Gemini review row 12, P9002 Bravo Example lines (rejected): Gemini calls the patient Active"
ITEM_OTHER = "[gemini] Gemini register has 57 open rows"
ITEM_TWO = "[gemini] Gemini review row 13, P9002 Bravo Example and P9003 Charlie Example (partly): both called Active"
J(P("st.json"), {"date": "2026-12-09", "patients": {}})
ANS = P("answered.json")
J(ANS, {"values": [["Key", "Date answered", "Item", "Chris answer", "Applied as", "Until"]]})


def day(d, rows, items, tag, state="st.json", stale=False, feed=None, census=None, tk=None):
    """One run of recon; post's part done by hand: today's out/autoclose_rows.json appended to the Answered Items tab."""
    od = P("d_" + tag)
    os.makedirs(od, exist_ok=True)
    J(os.path.join(od, "review.json"), {"values": [HDR] + rows})
    open(os.path.join(od, "items.txt"), "w").write("\n".join(items) + "\n")
    J(os.path.join(od, "cards_rendered.json"), {"date": d, "cards": {}})
    if stale:   # an earlier recon run's file: never left for post to append
        J(os.path.join(od, "autoclose_rows.json"), [["kffffffff", "'01/12/26", "stale", "", "auto-closed: x", ""]])
    r = subprocess.run([PY, os.path.join(tk or I, "recon.py"), "--date", d, "--out", os.path.join(od, "recon.txt"), "--state", P(state),
                        "--keep-state", "--review", os.path.join(od, "review.json"), "--items", os.path.join(od, "items.txt"),
                        "--feed-dir", feed or FEED, "--census", census or P("census.json"), "--resolved", ANS], capture_output=True, text=True)
    ok("g_run_" + tag, r.returncode == 0 and "RECON OK" in r.stdout, r.stdout + r.stderr)
    acp = os.path.join(od, "autoclose_rows.json")
    ac = jl(acp) if os.path.exists(acp) else None
    if ac:
        v = jl(ANS)
        v["values"] += [[c.lstrip("'") if isinstance(c, str) else c for c in x] for x in ac]
        J(ANS, v)
    return (open(os.path.join(od, "recon.txt")).read(), jl(os.path.join(od, "recon.json")), jl(P(state))["recon"], ac,
            r.stdout, open(os.path.join(od, "run_log.txt")).read())


def held_text(j):
    return [x["text"] for x in j["routed"] if x["route"] == "gemini"]


def rk(c):   # hold id of review row c
    r = ROWS[c]
    return recon.hold_id("Gemini review", "review", "%s|%s|%s" % (r[0], r[1], r[5][:160]))


SHIPPED, I = I, P("tk_gone", "idp", "idp")   # patient gone closures ship switched off (Chris 01.01.2027): the scenarios below run with the switch on
shutil.copytree(SHIPPED, I)
os.symlink(os.path.join(SHIPPED, "..", "..", "tools"), P("tk_gone", "tools"))   # build reads <toolkit>/tools
_off = open(os.path.join(I, "recon.py"), encoding="utf-8").read()
assert _off.count("AUTOCLOSE_OFF_ON = False") == 1
open(os.path.join(I, "recon.py"), "w", encoding="utf-8").write(_off.replace("AUTOCLOSE_OFF_ON = False", "AUTOCLOSE_OFF_ON = True"))
rows = [ROWS[c] for c in ORDER]
its = [ITEM_OFF, ITEM_OTHER, ITEM_TWO]
# rule closures ship switched off (fourth review): the toolkit as shipped closes no dispute by a rule, the off service,
# discharged and removed closures have their own switch (G9); the rule scenarios below run on a copy with the switch on
ok("g0_rules_off_by_default", recon.AUTOCLOSE_RULES_ON is False)
J(P("st_off.json"), {"date": "2026-12-09", "patients": {}})
for i, dd in enumerate(("2026-12-10", "2026-12-11", "2026-12-12"), 1):
    to, jo, _, aco, _, lo = day(dd, rows, its, "off%d" % i, state="st_off.json")
ok("g0_off_no_rule_closure", not any("rule" in (x[4] if x else "") for x in (aco or []))
   and "rule " not in section(to, "SETTLED BY THE RUN", "CHECKED") and "rule " not in section(lo, "AUTO-CLOSED", "\n\n")
   and all(any(rk(c) == x["key"] for x in jo["need"]) for c in "DEF"), (aco, to))
ON = P("tk_on", "idp", "idp")
shutil.copytree(I, ON)
_src = open(os.path.join(ON, "recon.py")).read()
assert _src.count("AUTOCLOSE_RULES_ON = False") == 1
open(os.path.join(ON, "recon.py"), "w").write(_src.replace("AUTOCLOSE_RULES_ON = False", "AUTOCLOSE_RULES_ON = True"))
J(ANS, {"values": [["Key", "Date answered", "Item", "Chris answer", "Applied as", "Until"]]})
t1, j1, s1, ac1, o1, l1 = day("2026-12-10", rows, its, "1", stale=True, tk=ON)
ok("g2_run1_nothing_closed", ac1 is None and "auto_closed" not in j1 and "auto-closed" not in o1 and "SETTLED BY THE RUN (0)" in t1
   and not j1["need"] and len(held_text(j1)) == 14 and "AUTO-CLOSED" not in l1, (t1, o1))
t2, j2, s2, ac2, o2, l2 = day("2026-12-11", rows, its, "2", tk=ON)
def ick(it):   # closure key of a run item: its text without the reply, "row N" masked, pids and dates kept
    return recon.run_item_close_key("Run: " + it[len("[gemini] "):])


item_off_key = ick(ITEM_OFF)
ok("g2_run2_off_service_close", ac2 is not None and sorted(x[0] for x in ac2) == sorted([rk("A"), rk("B"), rk("H"), rk("I"), item_off_key])
   and {x[0]: x[4] for x in ac2} == {rk("A"): "auto-closed: patient off service after 2 runs",
                                     rk("B"): "auto-closed: patient discharged after 2 runs",
                                     rk("H"): "auto-closed: patient discharged after 2 runs",
                                     rk("I"): "auto-closed: patient removed after 2 runs",
                                     item_off_key: "auto-closed: patient off service after 2 runs"}, ac2)
ok("g2_watch_closes_census_stays_open", not any("Late culture" in x for x in held_text(j2)) and any("Fever resolved" in x for x in held_text(j2)))
ok("g3_row_shape", all(len(x) == 6 and x[1] == "'11/12/26" and x[3] == "" and x[5] == "" and x[2] for x in ac2)
   and any(x[2].startswith("Gemini review row 2 (P9002") for x in ac2), ac2)
ok("g2_run2_rule_not_yet_and_census_kept", not j2["need"] and sum("P9004" in x for x in held_text(j2)) == 1
   and any("should be in updates" in x for x in held_text(j2)) and len(held_text(j2)) == 9
   and any("both called Active" in x for x in held_text(j2)), held_text(j2))
settled = section(t2, "SETTLED BY THE RUN", "CHECKED, IN AGREEMENT")
ok("g3_settled_one_counted_line", "SETTLED BY THE RUN (1)" in t2 and settled.count("\n- ") == 1
   and "- Gemini disputes auto-closed today: 5 (patient discharged 2, patient off service (signed off patients "
   "still followed included) 2, patient removed 1); each written to Answered Items"
   in settled and not re.search(r"Bravo|Charlie|Hotel|P900", settled), settled)
ok("g6_first_run_note", "FIRST RUN: [note] auto-close: 5 held disputes closed on the first run" in l2
   and "AUTOCLOSE FIRST RUN: [note] auto-close: 5 held disputes closed on the first run" in o2 and s2.get("autoclose_since") == "2026-12-11"
   and "autoclose_since" not in s1, (l2, o2))
ok("g3_json_log_and_summary", [x["key"] for x in j2["auto_closed"]] == [x[0] for x in ac2] and all(x["runs"] == 2 for x in j2["auto_closed"])
   and "AUTO-CLOSED WITH GEMINI (Chris 18.12.2026: written to Answered Items) (5)" in l2 and "[%s]" % rk("A") in l2
   and o2.strip().splitlines()[-1].endswith("; 5 Gemini dispute(s) auto-closed") is False
   and "; 5 Gemini dispute(s) auto-closed" in o2, (l2, o2))
ok("g3_closed_not_needs_you_nor_held", not any("Still Active" in x["text"] or "Pneumonia" in x["text"] or "calls the patient" in x["text"]
                                               or "Still on the list" in x["text"]
                                               for x in j2["need"] + j2["routed"]), j2)
r = subprocess.run([PY, os.path.join(I, "checks_R.py"), "text", P("d_2", "recon.txt")], capture_output=True, text=True)
ok("g3_checks_R", r.returncode == 0, r.stdout)

t3, j3, s3, ac3, o3, l3 = day("2026-12-12", rows, its, "3", tk=ON)
ok("g2_run3_rule_close", sorted(x[0] for x in ac3) == sorted([rk("D"), rk("E"), rk("F")])
   and {x[0]: x[4] for x in ac3} == {
       rk("D"): "auto-closed: rule updates_nonid after 3 runs (spec 6.4: IM and non-ID events go in updates_nonid, not updates)",
       rk("E"): "auto-closed: rule abx_line_grammar after 3 runs (spec 6.2: the antimicrobial line grammar)",
       rk("F"): "auto-closed: rule as_list_wins after 3 runs (spec 2: the pharmacy AS list wins over a handoff for restricted "
                "and broad spectrum drugs and admission dates)"}, ac3)
need3 = section(t3, "NEEDS YOU", "SETTLED BY THE RUN")
ok("g2_run3_others_surface", sorted(x["key"] for x in j3["need"]) == sorted([rk("C"), rk("G"), rk("K"), rk("L"),
                                                             recon.hold_id("Run", "run_item", ITEM_OTHER[9:]),
                                                             recon.hold_id("Run", "run_item", ITEM_TWO[9:])])
   and all("Unsolved with Gemini for 3 runs" in x["text"] for x in j3["need"])
   and not re.search(r"Still Active|Pneumonia|should be in updates|reads oddly|AS list admission date 02/12|calls the patient", need3)
   and "ICU transfer missing" in need3 and "renal" in need3 and "Late culture" not in need3, need3)
ok("g3_closed_before_not_chris", "5 Gemini dispute(s) auto-closed on an earlier run, not repeated (no new fact since)" in t3
   and "already answered by Chris" not in t3 and "3 (rule abx_line_grammar 1, rule as_list_wins 1, "
   "rule updates_nonid 1)" in t3 and "FIRST RUN" not in l3 and "AUTOCLOSE FIRST RUN" not in o3, t3)
ok("g3_closed_items_leave_the_counter", not any(v["key"] in (item_off_key,) or "Still Active" in v["text"] for v in s3["held"].values()), s3["held"])

# G4 a new fact reopens; the run's reason alone does not
rows4 = [list(ROWS[c]) for c in ORDER]
rows4[0][5] = "Still Active in the register, seen on the ward 12/12"     # A: Gemini's statement changed
rows4[3][8] = "Non-ID event: updates_nonid (reworded reply)"            # D: only the run's reason changed
it4 = [ITEM_OFF + ", seen on the AS list 12/12", ITEM_OTHER, ITEM_TWO]             # the run item's text changed
t4, j4, s4, ac4, o4, l4 = day("2026-12-13", rows4, it4, "4", tk=ON)
ok("g4_new_fact_reopens_from_1", any(x["text"].endswith("seen on the ward 12/12 ; Claude rejected: Off service 10/12 [escalated]") and x["runs"] == 1
                                     for x in j4["routed"])
   and any("seen on the AS list 12/12" in x["text"] and x["runs"] == 1 for x in j4["routed"]) and ac4 is None, j4["routed"])
ok("g4_reason_only_stays_closed", not any("should be in updates" in x["text"] for x in j4["routed"] + j4["need"])
   and "6 Gemini dispute(s) auto-closed on an earlier run" in t4, t4)
t5, j5, s5, ac5, o5, l5 = day("2026-12-14", rows4, it4, "5", tk=ON)
ok("g4_reopened_closes_again_on_its_own_count", ac5 is not None and len(ac5) == 2 and all("after 2 runs" in x[4] for x in ac5), ac5)
# a run item closed on day 2 whose text changes on day 3 counts from 1 (its hold is still in the state); a count only
# change of the closed text writes no new Answered Items row
J(P("st_b.json"), {"date": "2026-12-09", "patients": {}})
J(ANS, {"values": [["Key", "Date answered", "Item", "Chris answer", "Applied as", "Until"]]})
day("2026-12-10", [], [ITEM_OFF], "b1", state="st_b.json")
_, _, sb2, acb2, _, _ = day("2026-12-11", [], [ITEM_OFF], "b2", state="st_b.json")
ok("g4_b_closed_day_2", acb2 is not None and [x[0] for x in acb2] == [item_off_key]
   and sb2["held"][recon.hold_id("Run", "run_item", ITEM_OFF[9:])].get("closed_key") == item_off_key, (acb2, sb2))
_, jb3, sb3, acb3, _, _ = day("2026-12-12", [], [ITEM_OFF + ", and seen on the ward"], "b3", state="st_b.json")
ok("g4_b_changed_text_counts_from_1", acb3 is None and [x.get("runs") for x in jb3["routed"]] == [1], jb3["routed"])
CNT = ITEM_OFF.replace("row 12", "row 14")
_, jb4, _, acb4, _, _ = day("2026-12-13", [], [CNT], "b4", state="st_b.json")
ok("g4_b_count_only_change_no_new_row", acb4 is None and not jb4["routed"] and not jb4["need"]
   and ick(CNT) == item_off_key, (acb4, jb4))
ok("g4_close_key_keeps_pids_and_dates", ick(ITEM_OFF) != ick(ITEM_OFF.replace("P9002", "P9003"))
   and recon.run_item_close_key("Run: Gemini review row 1, P9002 x (rejected): Active since 10/12")
   != recon.run_item_close_key("Run: Gemini review row 1, P9002 x (rejected): Active since 22/12")
   and recon.run_item_close_key("Run: a (rejected): b ; Claude: c") == recon.run_item_close_key("Run: a (rejected): b ; Claude: d"))
# a readmission: closed while off service ("Active since 10/12"); the patient is back on the census and Active, Gemini's
# new item ("Active since 22/12") is a new fact counted from 1, and the old closed item comes back while the patient is back
RA = "[gemini] Gemini review row 20, P9002 Bravo Example status (rejected): Active since 10/12"
RB = RA.replace("10/12", "22/12")
J(P("st_c.json"), {"date": "2026-12-09", "patients": {}})
J(ANS, {"values": [["Key", "Date answered", "Item", "Chris answer", "Applied as", "Until"]]})
day("2026-12-10", [], [RA], "c1", state="st_c.json")
_, _, _, acc2, _, _ = day("2026-12-11", [], [RA], "c2", state="st_c.json")
ok("g4_c_closed_off_service", acc2 is not None and [x[0] for x in acc2] == [ick(RA)] and "off service" in acc2[0][4], acc2)
FEED2 = P("feed2")
J(os.path.join(FEED2, "patients.json"), {"values": [["pid", "MRN", "Name", "Status"]] + [r if r[0] != "P9002" else r[:3] + ["Active"] for r in FP]})
J(P("census2.json"), {"patients": CEN["patients"] + [{"pid": "P9002", "name": "Bravo Example"}]})
_, jc3, _, acc3, _, _ = day("2026-12-12", [], [RB], "c3", state="st_c.json", feed=FEED2, census=P("census2.json"))
ok("g4_c_readmission_new_fact_from_1", acc3 is None and [(x["text"][-11:], x.get("runs")) for x in jc3["routed"]] == [("since 22/12", 1)], jc3["routed"])
_, jc4, _, acc4, _, _ = day("2026-12-13", [], [RA], "c4", state="st_c.json", feed=FEED2, census=P("census2.json"))
ok("g4_c_census_before_resolved", acc4 is None and [x["text"][-11:] for x in jc4["routed"]] == ["since 10/12"]
   and "auto-closed on an earlier run" not in open(P("d_c4", "recon.txt")).read(), jc4["routed"])
_, jc5, _, acc5, _, _ = day("2026-12-14", [], [RA], "c5", state="st_c.json")
ok("g4_c_gone_again_stays_closed", acc5 is None and not jc5["routed"] and not jc5["need"], jc5)
os.makedirs(P("feed_empty"), exist_ok=True)
_, jc6, _, acc6, _, _ = day("2026-12-15", [], [RA], "c6", state="st_c.json", feed=P("feed_empty"), census=P("census2.json"))
ok("g4_c_feed_not_read_stays_closed", acc6 is None and not jc6["routed"] and not jc6["need"], jc6)
# a returned patient's dispute closed again by a rule: no new row, no "auto-closed today", its first reason stands
RD = "[gemini] Gemini review row 40, P9002 Bravo Example updates (rejected): the ICU transfer (a non-ID event) should be in updates"
J(P("st_d.json"), {"date": "2026-12-09", "patients": {}})
J(ANS, {"values": [["Key", "Date answered", "Item", "Chris answer", "Applied as", "Until"]]})
day("2026-12-10", [], [RD], "d1", state="st_d.json", tk=ON)
_, _, _, acd2, _, _ = day("2026-12-11", [], [RD], "d2", state="st_d.json", tk=ON)
ok("g4_d_closed_off_service", acd2 is not None and "off service" in acd2[0][4], acd2)
for i, dd in enumerate(("2026-12-12", "2026-12-13", "2026-12-14"), 3):
    td, jd, sd, acd, od_, ld = day(dd, [], [RD], "d%d" % i, state="st_d.json", feed=FEED2, census=P("census2.json"), tk=ON)
ok("g4_d_reclosed_no_new_row", acd is None and "auto-closed today" not in td and "1 Gemini dispute(s) auto-closed on an earlier run" in td
   and not jd["need"] and not jd["routed"] and [r[4] for r in jl(ANS)["values"][1:]] == [acd2[0][4]], (td, jd))
# the deny list reads the whole item: a clinical word only in the run's reply keeps a rule dispute open (an escalated
# row, its "[escalated]" marker no clinical word: the same row without it closes)
J(P("st_f.json"), {"date": "2026-12-09", "patients": {}})
RF = [["08/12/26", "P9001", "Alpha Example", "updates", "disagree", "The ICU transfer (a non-ID event) should be in updates",
       "note", "rejected", "Belongs in updates_nonid; the Vanco dose changed the same day", "", "Y"],
      ["08/12/26", "P9005", "Echo Example", "updates", "disagree", "The ICU transfer (a non-ID event) should be in updates",
       "note", "rejected", "Belongs in updates_nonid", "", "Y"]]
for i, dd in enumerate(("2026-12-10", "2026-12-11", "2026-12-12"), 1):
    _, jf, _, acf, _, _ = day(dd, RF, [], "f%d" % i, state="st_f.json", tk=ON)
ok("g1_deny_whole_item_in_recon", acf is not None and [x[0] for x in acf] == [recon.hold_id("Gemini review", "review", "08/12/26|P9005|" + RF[1][5])]
   and any("Vanco" in x["text"] for x in jf["need"]), (acf, jf["need"]))
# no dose and no dash in the closed item text of the run log and recon.json (as in autoclose_rows.json)
RE_ = "[gemini] Gemini review row 50, P9003 Charlie Example (rejected): Gemini says Mero 1 g q8h still running \u2014 per the notes"
J(P("st_e.json"), {"date": "2026-12-09", "patients": {}})
day("2026-12-10", [], [RE_], "e1", state="st_e.json")
_, je2, _, ace2, _, le2 = day("2026-12-11", [], [RE_], "e2", state="st_e.json")
sec = le2.split("AUTO-CLOSED WITH GEMINI", 1)[1]
ok("g3_no_dose_no_dash_in_log_and_json", ace2 is not None and "1 g" not in sec and "\u2014" not in sec and "Mero" in sec
   and "1 g" not in je2["auto_closed"][0]["text"] and "\u2014" not in je2["auto_closed"][0]["text"]
   and "1 g" not in ace2[0][2] and "\u2014" not in ace2[0][2], (sec, je2["auto_closed"]))
# a dispute is read on Gemini's side only: "partly" in the run's reply makes no dispute (a discharged pid, never closed)
QI = "[gemini] Gemini queue order 123 for P9003 held ; Claude: Gemini partly right"
J(P("st_q.json"), {"date": "2026-12-09", "patients": {}})
J(ANS, {"values": [["Key", "Date answered", "Item", "Chris answer", "Applied as", "Until"]]})
day("2026-12-10", [], [QI], "q1", state="st_q.json")
_, jq2, _, acq2, _, _ = day("2026-12-11", [], [QI], "q2", state="st_q.json")
ok("g4_dispute_gemini_side_only", acq2 is None and [x.get("runs") for x in jq2["routed"]] == [2], (acq2, jq2["routed"]))

# ======================================================================= G8 off the list, whatever the date (23.12.2026)
FP8 = [["P9101", "2001", "Alpha Example", "Active"], ["P9102", "2002", "Bravo Example", "Watch 02/11/26"],
       ["P9103", "2003", "Charlie Example", "Active"], ["P9104", "2004", "Delta Example", "Discharged 01/11/26"],
       ["P9105", "MRN 002001", "Alpha Example", "Off service 03/11/26"], ["P9106", "", "Echo Example", "Discharged 01/10/26"],
       ["P9107", "2007", "Foxtrot Example", "Off service 09/12/26"], ["P9111", "2011", "Golf Example", "Active"],
       ["P9115", "2015", "India Example", "Off service 01/12/26"], ["P9117", "", "Juliet Example", "Off service 02/12/26"],
       ["P9123", "2012", "Hotel Example", "Watch 03/11/26"]]
CEN8 = {"patients": [{"pid": "P9101", "mrn": "2001", "name": "Alpha Example"}, {"pid": "P9112", "mrn": "", "name": "Hotel Example"},
                     {"pid": "P9115", "mrn": "", "name": "India Example"}],
        "cs_id_offlist": [{"pid": "P9107", "name": "Foxtrot Example", "doc": "signed off"},
                          {"pid": "P9114", "name": "Lima Example", "doc": "AS list"}]}
ST8 = {"patients": {"P9110": {"mrn": "2001"}, "P9111": {"mrn": "2011", "active": True}, "P9113": {"mrn": ""},
                    "P9112": {"mrn": "2012"}, "P9115": {"mrn": ""}, "P9114": {"mrn": "2014"}, "P9117": {"mrn": "", "superseded_by": "P9112"}},
       "merged": {"P9115": "P9104", "P9108": "P9118", "P9118": "P9101", "P9109": "P9104"}}
WANT8 = {"P9101": None, "P9102": "discharged",          # on the list; Watch, left weeks ago
         "P9103": "removed", "P9104": "discharged",     # still Active in the feed of before the removal; Discharged
         "P9105": None, "P9106": "discharged",          # the earlier stay of a patient on the list (MRN); no MRN matches nobody
         "P9107": "off service", "P9108": None,         # signed off, still followed: off the list; merged twice, into a listed record
         "P9109": "discharged", "P9110": None,          # merged into a record off the list; the MRN from the state only
         "P9111": None, "P9112": None,                  # active in the state; on the list, no MRN, no feed row yet
         "P9114": "removed", "P9115": None,             # AS list, off the ID list; on the list with a leftover merge, no MRN
         "P9117": None,                                 # replaced by a listed record, no MRN
         "P9123": None,                                 # the MRN of a listed patient held only in the state
         "P9113": "removed", "P9199": "removed"}   # an empty MRN; unknown everywhere


from state_merge import live_pid  # noqa: E402


def bad8(mod):
    g = mod.gone_state(FP8, CEN8, ST8)
    got = {k: g(live_pid(ST8, k)) for k in WANT8}   # recon.py judges the live pid
    return {k: v for k, v in got.items() if v != WANT8[k]}


ok("g8_gone_state", not bad8(recon), bad8(recon))
import importlib.util  # noqa: E402
RSRC = open(os.path.join(I, "recon.py"), encoding="utf-8").read()


def mutant(i, a, b):
    """The toolkit with one line of recon.py changed: (its folder, its recon module)."""
    assert RSRC.count(a) == 1, (i, RSRC.count(a), a)
    d = P("mut_%s" % i)
    shutil.copytree(I, d)
    open(os.path.join(d, "recon.py"), "w", encoding="utf-8").write(RSRC.replace(a, b))
    sp = importlib.util.spec_from_file_location("recon_mut_%s" % i, os.path.join(d, "recon.py"))
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return d, m


for i, (a, b, hit) in enumerate([
        ('"Discharged", "Watch")', '"Discharged")', {"P9102"}),
        ('{pid, pid in recs and newer_record(recs, pid)} & listed or ', '', {"P9115", "P9117"}),
        ('{pid, pid in recs', '{pid in recs', {"P9115"}),
        (', pid in recs and newer_record(recs, pid)}', '}', {"P9117"}),
        (' | {mrn_norm((recs.get(k) or {}).get("mrn")) for k in listed}', '', {"P9123"}),
        ('mrns & (', 'set() & (', {"P9105", "P9110"}),
        ('for m, _ in rows}', 'for m, _ in []}', {"P9105"}),
        ('(recs.get(pid) or {}).get("mrn"))}):', '"")}):', {"P9110"}),
        (' for k in listed}) - {""}', ' for k in listed})', {"P9106", "P9113"}),
        (' | {k for k, r in recs.items() if r.get("active")}', '', {"P9111"})]):
    got8 = set(bad8(mutant(i, a, b)[1]))
    ok("g8_mutant_%d_dies" % i, hit <= got8, (a, got8))

# recon over four runs: the old Watch dispute and the followed patient's close on their second run, the listed ones stay
# open; on the third the Watch pid is merged into a listed one: it stays closed; back on the census it returns, counted from 1
R8 = lambda pid, s: ["01/11/26", pid, "Some Example", "issues", "disagree", s, "note", "rejected", "Not in the sources", "", "Y"]
ROWS8 = [R8("P9102", "Old stay point"), R8("P9107", "Followed point"), R8("P9105", "Earlier stay point"), R8("P9108", "Merged point")]
k8 = lambda r: recon.hold_id("Gemini review", "review", "%s|%s|%s" % (r[0], r[1], r[5]))
FEED8 = P("feed8")
J(os.path.join(FEED8, "patients.json"), {"values": [["pid", "MRN", "Name", "Status"]] + FP8})
J(P("cen8.json"), CEN8)
J(P("cen8_back.json"), dict(CEN8, patients=CEN8["patients"] + [{"pid": "P9102", "mrn": "2002", "name": "Bravo Example"}]))


def three(tag, tk=None):
    J(P("st8_%s.json" % tag), dict(ST8, date="2026-12-09"))
    J(ANS, {"values": [["Key", "Date answered", "Item", "Chris answer", "Applied as", "Until"]]})
    a = dict(state="st8_%s.json" % tag, feed=FEED8, tk=tk)
    day("2026-12-10", ROWS8, [], tag + "1", census=P("cen8.json"), **a)
    r2 = day("2026-12-11", ROWS8, [], tag + "2", census=P("cen8.json"), **a)
    st = jl(P("st8_%s.json" % tag))
    st["merged"]["P9102"] = "P9101"
    J(P("st8_%s.json" % tag), st)
    r3 = day("2026-12-12", ROWS8, [], tag + "3", census=P("cen8.json"), **a)
    return r2, r3, day("2026-12-13", ROWS8, [], tag + "4", census=P("cen8_back.json"), **a)


r2, r3, r4 = three("h")
ok("g8_old_watch_and_followed_close", [(x[0], x[4]) for x in r2[3] or []] == [(k8(ROWS8[0]), "auto-closed: patient discharged after 2 runs"),
                                                              (k8(ROWS8[1]), "auto-closed: patient off service after 2 runs")]
   and "auto-closed today: 2 (patient discharged 1, patient off service (signed off patients still followed included) 1)" in r2[0], (r2[3], r2[0]))
ok("g8_listed_surface", sorted(x["key"] for x in r3[1]["need"]) == sorted(k8(r) for r in ROWS8[2:]), r3[1]["need"])
ok("g8_closed_stays_closed_when_merged", r3[3] is None and "2 Gemini dispute(s) auto-closed on an earlier run" in r3[0]
   and not any("Old stay point" in x["text"] for x in r3[1]["need"] + r3[1]["routed"]), r3[0])
ok("g8_back_on_the_list_returns", [x["runs"] for x in r4[1]["routed"] if "Old stay point" in x["text"]] == [1] and r4[3] is None, r4[1])
for i, b in (("gone", 'gone_state(fpr, cen, stt)(lpid) is None)'), ("merged", 'lpid in {p.get("pid") for p in cen["patients"]})')):
    mb = mutant("back_" + i, 'dpid in {p.get("pid") for p in cen["patients"]})', b)[0]
    ok("g8_mutant_back_%s_dies" % i, any("Old stay point" in x["text"] for x in three("mb_" + i, mb)[1][1]["need"]))
PRE = pinned_tree.extract(_REPO, pinned_tree.BEFORE_AUTOCLOSE_OFF_LIST, P("pre_tree"), paths=())
if PRE:
    ok("g8_before_the_change_watch_surfaced", any(x["key"] == k8(ROWS8[0]) for x in three("pre", PRE)[1][1]["need"]))
else:
    print(pinned_tree.skip_note(pinned_tree.BEFORE_AUTOCLOSE_OFF_LIST, "g8 (before the change)"))

# ======================================================================= G5 old state loading
J(P("st_old.json"), {"date": "2026-12-09", "patients": {}})
ref = pinned_tree.BEFORE_GEMINI_AUTOCLOSE
OLD = pinned_tree.extract(_REPO, ref, P("old_tree"), paths=())
ANS0 = P("answered0.json")
J(ANS0, {"values": [["Key", "Date answered", "Item", "Chris answer", "Applied as", "Until"]]})
if OLD:
    for i, d in enumerate(("2026-12-05", "2026-12-06", "2026-12-07", "2026-12-08", "2026-12-09")):
        od = P("old_%d" % i)
        os.makedirs(od)
        J(os.path.join(od, "review.json"), {"values": [HDR] + rows})
        open(os.path.join(od, "items.txt"), "w").write("\n".join(its) + "\n")
        r = subprocess.run([PY, os.path.join(OLD, "recon.py"), "--date", d, "--out", os.path.join(od, "recon.txt"), "--state", P("st_old.json"),
                            "--keep-state", "--review", os.path.join(od, "review.json"), "--items", os.path.join(od, "items.txt"),
                            "--feed-dir", FEED, "--census", P("census.json"), "--resolved", ANS0], capture_output=True, text=True)
        ok("g5_old_code_run_%d" % i, r.returncode == 0 and not os.path.exists(os.path.join(od, "autoclose_rows.json")), r.stdout + r.stderr)
    ok("g5_old_code_surfaced_all", len(jl(os.path.join(P("old_4"), "recon.json"))["need"]) == 14)
else:
    print(pinned_tree.skip_note(ref, "g5 (state by hand)"))
    st = jl(P("st_old.json"))
    ds = ["2026-12-05", "2026-12-06", "2026-12-07", "2026-12-08", "2026-12-09"]
    held = {rk(c): {"dates": ds, "key": "k00000000", "text": "x", "src": "review"} for c in ORDER}
    for it in its:
        held[recon.hold_id("Run", "run_item", it[9:])] = {"dates": ds, "key": "k00000000", "text": "x", "src": "items"}
    st["recon"] = {"date": ds[-1], "runs": ds, "read": {"review": ds, "items": ds}, "held": held, "log": []}
    J(P("st_old.json"), st)
J(ANS, {"values": [["Key", "Date answered", "Item", "Chris answer", "Applied as", "Until"]]})
t6, j6, s6, ac6, o6, l6 = day("2026-12-10", rows, its, "old", state="st_old.json")
ok("g5_old_state_closes_on_first_run", sorted(x[0] for x in ac6) == sorted([rk("A"), rk("B"), rk("H"), rk("I"), item_off_key])
   and all("after 6 runs" in x[4] for x in ac6) and "auto-close: 5 held disputes closed on the first run" in o6
   and sorted(x["key"] for x in j6["need"]) == sorted([rk("C"), rk("D"), rk("E"), rk("F"), rk("G"), rk("K"), rk("L"),
   recon.hold_id("Run", "run_item", ITEM_OTHER[9:]), recon.hold_id("Run", "run_item", ITEM_TWO[9:])]) and all("for 6 runs" in x["text"] for x in j6["need"]), (ac6, j6["need"]))

# ======================================================================= G6 run.py post on the stage


def outputs(d):
    res = {}
    for root, dirs, fs in os.walk(d):
        dirs[:] = [x for x in dirs if x not in ("stage_logs", "readback")]
        for fn in fs:
            res[os.path.relpath(os.path.join(root, fn), d)] = open(os.path.join(root, fn), "rb").read()
    return res


def run_stage(tk, dd, between=None):
    shutil.rmtree(dd, ignore_errors=True)
    shutil.copytree(STAGE, dd)
    res = {}
    for st, args in (("build", ["build", "--date", "2026-09-07", "--long-date", "07 September 2026"]), ("post", ["post", "--date", "2026-09-07"])):
        if st == "post" and between:
            between(dd)
        r = subprocess.run([PY, os.path.join(tk, "run.py")] + args + ["--work", dd], capture_output=True, text=True)
        res[st] = (r.returncode, outputs(dd), r.stdout + r.stderr)
        if r.returncode:
            break
    return res


SP_ROW = None


def plant(dd, answered_key=False):
    """A dispute on a removed pid (no Feed Patients row, not on the census), raised on the two runs before 07/09 (the
    state's recon block) and today: it closes with the toolkit as shipped (rule closures off)."""
    global SP_ROW
    SP_ROW = ["05/09/26", "P9999", "Golf Example", "issues", "disagree", "Still on the list",
              "note", "rejected", "Removed in the app", "", "Y"]
    J(os.path.join(dd, "in", "feed_now", "review.json"), {"values": [HDR, SP_ROW]})
    fb = os.path.join(dd, "in", "feed_before", "patients.json")   # the feed Gemini had: read, with a row (P9999 has none)
    v = jl(fb)
    if len(v["values"]) < 2:
        v["values"].append(["P9998", "", "Kilo Example", "Discharged 01/09/26"] + [""] * (len(v["values"][0]) - 4))
        J(fb, v)
    st = jl(os.path.join(dd, "out", "state_new.json"))
    hid = recon.hold_id("Gemini review", "review", "%s|%s|%s" % (SP_ROW[0], SP_ROW[1], SP_ROW[5]))
    blk = st.get("recon") or {}
    blk.setdefault("read", {})["review"] = ["2026-09-05", "2026-09-06"]
    blk.setdefault("held", {})[hid] = {"dates": ["2026-09-05", "2026-09-06"], "key": "k00000000", "text": "x", "src": "review"}
    st["recon"] = blk
    J(os.path.join(dd, "out", "state_new.json"), st)
    J(os.path.join(dd, "out", "answered_rows.json"), [["kaaaaaaaa", "'07/09/26", "an answer", "yes", "applied", ""]])
    if answered_key:   # out/answered_rows.json holds the key already (an answer, Until expired: recon closes, post
        # never appends a key held twice)
        J(os.path.join(dd, "out", "answered_rows.json"), [["kaaaaaaaa", "'07/09/26", "an answer", "yes", "applied", ""],
                                                          [hid, "'06/09/26", "x", "", "applied", "'06/09/26"]])
    return hid


HID = []
res = run_stage(I, P("stage_ac"), lambda dd: HID.append(plant(dd)))
ok("g6_post_ok", res.get("post", (1,))[0] == 0, res.get("post", res.get("build"))[2][-1500:])
out = res["post"][1]
acr = json.loads(out["out/autoclose_rows.json"])
idx = out["out/post_ops/INDEX.txt"].decode()
arf = [k for k in out if re.match(r"out/post_ops/\d\d_answered_rows\.json$", k)]
ops = json.loads(out[arf[0]]) if arf else []
vals = [r for o in ops for r in o["values"]]
ok("g6_closed_and_appended_after_answered_rows", [x[0] for x in acr] == HID and acr[0][4] == "auto-closed: patient removed after 3 runs"
   and [r[0] for r in vals] == ["kaaaaaaaa", HID[0]] and len(ops) == 1 and ops[0]["range"].startswith("'Answered Items'!A2:F3")
   and "1 Gemini dispute(s) auto-closed by recon, appended to Answered Items" in res["post"][2]
   and "Gemini disputes auto-closed today: 1 (patient removed 1)" in out["out/recon.txt"].decode(), (vals, ops, res["post"][2][-800:]))
HID.clear()
res2 = run_stage(I, P("stage_ac2"), lambda dd: HID.append(plant(dd, answered_key=True)))
out2 = res2["post"][1]
arf2 = [k for k in out2 if re.match(r"out/post_ops/\d\d_answered_rows\.json$", k)]
vals2 = [r for o in json.loads(out2[arf2[0]]) for r in o["values"]]
ok("g6_key_held_not_appended_twice", res2["post"][0] == 0 and "out/autoclose_rows.json" in out2 and [r[0] for r in vals2] == ["kaaaaaaaa", HID[0]]
   and sum(1 for r in vals2 if r[0] == HID[0]) == 1 and vals2[1][4] == "applied", vals2)

# ======================================================================= G7 differential: no closure, no change
if OLD:
    # recon alone, several days on inputs with no dispute to close (Active patients, no rule words), old vs new
    def rdays(tk, tag):
        d0 = P("diff_" + tag)
        shutil.rmtree(d0, ignore_errors=True)
        os.makedirs(d0)
        J(os.path.join(d0, "st.json"), {"date": "2026-12-09", "patients": {}})
        rows_d = [ROWS["C"][:1] + ["P9001"] + ROWS["C"][2:], ROWS["G"]]
        got = {}
        for i, d in enumerate(("2026-12-10", "2026-12-11", "2026-12-12", "2026-12-13")):
            J(os.path.join(d0, "review.json"), {"values": [HDR] + (rows_d if i != 3 else rows_d[:1])})
            open(os.path.join(d0, "items.txt"), "w").write("[gemini] Gemini review row 9, Alpha Example courses (rejected): reads Mero as continuous\n"
                                                           + ITEM_OTHER + "\n")
            J(os.path.join(d0, "res.json"), {"values": [["Key", "Date answered", "Item", "Chris answer", "Applied as", "Until"]]})
            r = subprocess.run([PY, os.path.join(tk, "recon.py"), "--date", d, "--out", os.path.join(d0, "recon.txt"),
                                "--state", os.path.join(d0, "st.json"), "--keep-state", "--review", os.path.join(d0, "review.json"),
                                "--items", os.path.join(d0, "items.txt"), "--feed-dir", FEED, "--census", P("census.json"),
                                "--resolved", os.path.join(d0, "res.json")], capture_output=True, text=True)
            for f in ("recon.txt", "recon.json", "run_log.txt", "st.json"):
                got["%d/%s" % (i, f)] = open(os.path.join(d0, f), "rb").read()
            got["%d/stdout" % i] = r.stdout.encode()
            got["%d/autoclose" % i] = os.path.exists(os.path.join(d0, "autoclose_rows.json"))
        return got
    a_, b_ = rdays(OLD, "old"), rdays(I, "new")
    diff = sorted(k for k in a_ if a_[k] != b_[k])
    ok("g7_recon_days_identical", not diff and b"Unsolved with Gemini for 3 runs" in b_["2/recon.txt"], [(k, a_[k][:400], b_[k][:400]) for k in diff[:2]])
    # build and post on the stage, no dispute; only Feed Patients CrCl and Weight and the Meta note changed since
    # (Chris 22.12.2026), so only those are taken out, on every side; and Earlier pid(s) (AE, Chris 24.12.2026), first
    FEED_FILE = re.compile(r"(^|/)(feed_desired|ops|\d\d_feed_ops|schema_feed_ops|\d\d_feed_schema)\.json$")
    note = lambda tk: json.loads(subprocess.run([PY, "-c", "import json, idp11; print(json.dumps(idp11.META_NOTE))"], cwd=tk,
                                                capture_output=True, text=True, check=True).stdout)
    NOTES = [note(OLD), note(I)]

    def mask(o):
        if isinstance(o, dict):
            fp = str(o.get("range", "")).startswith("'Feed Patients'!A")
            return {k: [pinned_tree._no_as_facts(r) if r and r[0] != "pid" else r for r in v]
                    if (fp and k == "values") or k == "Feed Patients" else mask(v) for k, v in o.items()}
        return [mask(x) for x in o] if isinstance(o, list) else ("(note)" if o in NOTES else o)

    def without_as_facts(outs):
        return {k: json.dumps(mask(json.loads(v))).encode() if FEED_FILE.search(k) else v for k, v in outs.items()}

    m1, m2, br = run_stage(OLD, P("d_main1")), run_stage(OLD, P("d_main2")), run_stage(I, P("d_branch"))
    for st in ("build", "post"):
        for x in (m1, m2, br):   # the full base reason of a run without in/chain.txt changed on 23.12.2026
            x[st][1].update({k: pinned_tree.FULL_WHY.sub("(full base reason)", v.decode()).encode()
                             for k, v in x[st][1].items() if k.endswith("post_ops/INDEX.txt")})
            now9 = pinned_tree.without_earlier_pids(x[st][1])
            x[st][1].clear(); x[st][1].update(now9)
        raw = sorted(k for k in set(m1[st][1]) | set(br[st][1]) if m1[st][1].get(k) == m2[st][1].get(k) != br[st][1].get(k))
        ok("g7_%s_only_feed_files_differ_unfiltered" % st, all(FEED_FILE.search(k) for k in raw), raw)
        mo, m2o, bo = (without_as_facts(x[st][1]) for x in (m1, m2, br))
        noisy = {k for k in set(mo) | set(m2o) if mo.get(k) != m2o.get(k)}
        dif = sorted(k for k in set(mo) | set(bo) if k not in noisy and mo.get(k) != bo.get(k))
        print("DIFF vs %s (%s): %d files compared, %d left out (%s), %d differences"
              % (ref[:7], st, len(set(mo) - noisy), len(noisy), ", ".join(sorted(noisy))[:300], len(dif)))
        ok("g7_%s_identical" % st, m1[st][0] == br[st][0] == 0 and not dif,
           (dif[:10], [(k, mo.get(k, b"")[:300], bo.get(k, b"")[:300]) for k in dif[:2]]))
else:
    print(pinned_tree.skip_note(ref, "g7"))

# ======================================================================= G9 as shipped: nothing closes because a patient left
J(ANS, {"values": [["Key", "Date answered", "Item", "Chris answer", "Applied as", "Until"],
                   [rk("B"), "09/12/26", "x", "", "auto-closed: patient removed after 2 runs", ""]]})
J(P("st_g9.json"), {"date": "2026-12-09", "patients": {}})
J(P("census_g9.json"), {"patients": [{"pid": ROWS["B"][1], "name": "Back Example"}]})
closed9 = [ROWS["A"][:5] + ["Point %s" % h, "note", h, "why", "'09/12/26", k] for h, k in (("partly", ""), ("rejected", ""))]
half9 = ROWS["A"][:5] + ["Half written close", "note", "rejected", "why", "'09/12/26", "Y"]   # Resolved filled, Escalated left: still raised
for i, dd in enumerate(("2026-12-10", "2026-12-11", "2026-12-12"), 1):
    t9, j9, _, ac9, _, _ = day(dd, [ROWS["A"], ROWS["B"]] + closed9 + [half9], [ITEM_OFF], "g9%d" % i, state="st_g9.json",
                               census=P("census_g9.json"), tk=SHIPPED)
    ok("g9_run%d_nothing_closes" % i, ac9 is None and "auto_closed" not in j9 and rk("B") not in json.dumps([j9["need"], j9["routed"]])
       and "Point " not in json.dumps([j9["need"], j9["routed"]]), (t9, ac9))
ok("g9_surfaces_after_the_patient_left", {x["key"] for x in j9["need"]} == {rk("A"), recon.hold_id("Gemini review", "review", "%s|%s|%s" % (half9[0], half9[1], half9[5])),
                                                                          recon.hold_id("Run", "run_item", ITEM_OFF[len("[gemini] "):])}, j9["need"])
r9 = subprocess.run([PY, os.path.join(SHIPPED, "idp11.py"), "review", P("d_g93", "review.json"), P("d_g93"), "--date", "2026-12-12"], capture_output=True, text=True)
txt9 = open(P("d_g93", "review_open.txt"), encoding="utf-8").read().partition("Answered but not resolved:")[2] if r9.returncode == 0 else ""
ok("g9_half_written_close_is_listed", "\nrow 6 |" in txt9 and "\nrow 4 |" not in txt9 and "\nrow 5 |" not in txt9, r9.stdout + r9.stderr + txt9)

print("GEMINI AUTOCLOSE TESTS OK")
