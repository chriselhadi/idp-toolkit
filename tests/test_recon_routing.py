#!/usr/bin/env python3
"""Reconciliation routing (Chris, 29.11.2026), fictional data only:
  A. the four routes out of the ID Reconciliation email (cards clinical, culture alerts, Gemini, run notes), the run
     log, route tags on run items, keys unchanged by the routing; culture items (missing cultures, [culture] and "no
     record after 5 d" run items) go to the run log only, never NEEDS YOU or the cards (Chris 07.12.2026);
  B. Gemini items reach NEEDS YOU only once unsolved for 3 runs (hold counter in the state's "recon" block);
  C. the culture alerts: none on the Recap or WhatsApp Handout cards (the clinical "!!" lines stay), every one, no
     cap, in out/culture_alerts.txt, checked by checks_R and never invented.

Usage: test_recon_routing.py <toolkit idp/idp dir> <workdir> <stage dir of test_stages.py>
Prints "CHECK <name> OK" per check; exit 1 on the first failure; "RECON ROUTING TESTS OK" at the end.
"""
import json, os, re, shutil, subprocess, sys

I, W, STAGE = sys.argv[1], sys.argv[2], sys.argv[3]
TOOLS = os.path.join(I, "..", "..", "tools")
_W0 = sys.argv[2] if len(sys.argv) > 2 else ""
_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if not os.path.isabs(_W0) or os.path.abspath(_W0) in (_REPO, os.path.dirname(_REPO), "/") or os.path.abspath(_W0).startswith(_REPO + os.sep):
    sys.exit("refusing workdir %r: give an absolute path outside the repository (it is deleted first)" % _W0)
shutil.rmtree(W, ignore_errors=True)
os.makedirs(W)
PY = sys.executable
sys.path.insert(0, I)
import recon   # noqa: E402
import cards   # noqa: E402


def ok(name, cond, detail=""):
    if not cond:
        print("CHECK %s FAILED%s" % (name, (": " + str(detail)[-2000:]) if detail else ""))
        sys.exit(1)
    print("CHECK %s OK" % name)


def run(*args):
    r = subprocess.run([PY] + [str(x) for x in args], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def P(*n):
    return os.path.join(W, *n)


def write(name, text):
    open(P(name), "w", encoding="utf-8").write(text)
    return P(name)


def J(name, obj):
    json.dump(obj, open(P(name), "w"), ensure_ascii=False)
    return P(name)


def section(text, head, nxt):
    return text.split(head, 1)[1].split(nxt, 1)[0] if head in text else ""


# ---------------- A. four routes, the run log, tags, stable keys, nothing hidden that is on no card ----------------
J("census.json", {"patients": [{"pid": "P9001", "name": "Mike Example One", "room": "708B"},
                               {"pid": "P9002", "name": "November Example Two", "room": "ICU4B"}]})
J("state.json", {"date": "2026-11-28", "patients": {
    "P9001": {"synth": {"conflicts": ["right AKA (updates email) vs left AKA (Floors doc)"],
                        "not_applied": {"Vanco": "we asked to stop it 27/11, still on the AS list 28/11"}}},
    "P9002": {"synth": {}}}})
write("missing.txt", "708B Mike Example One: BCx collected 20/11, reported positive in the ICU Handoff; no row in any Daily Cultures file\n"
                     "999 Zulu Nobody: BCx collected 01/11, reported in the ER note\n")
write("coverage.txt", "Feed coverage\nregister: 40 admissions, 2 without a block\n")
write("items.txt", "\n".join([
    "possibly gone: P9003 Oscar Example Three, not on the AS list since 26/11",                       # membership
    "Papa Example Four 412: the update email says she passed away 27/11, still on the AS list",        # membership
    "[membership] merge P0001 into P0002",                                                            # tag
    "Quebec Example Five ICU6B: orphan, no ward doc; email says no updates",                           # orphan note
    "The container restarted this morning and delayed the run.",                                      # note
    "Mike Example One 708B: right AKA in the updates email vs left AKA in the Floors doc",               # clinical, on his card
    "Mike Example One 708B: Floors doc and ICU doc disagree on the amputation side",                   # clinical, not this one
    "Mike Example One 708B: Vanco not applied, still running",                                         # clinical, drug on card
    "Romeo Example Six 501: Daily Report row carries her name with a question mark; kept as to verify",  # clinical, no card
    "No record after 5 d, pending kept: Mike Example One 708B UCx (20/11)",                            # culture, card has BCx only
    "No record after 5 d, pending kept: Mike Example One 708B BCx (20/11)",                            # culture, on his card
    "Gemini review row 7, Mike Example One courses (partly): Gemini reads Mero as continuous",           # Gemini
    "[note] Sierra Example Seven 302: re-entered, the ID list printed her twice",                       # membership beats a tag
    "Something nobody wrote a rule for",                                                              # default: NEEDS YOU
    "[note] State chain: chain: patch 2026-11-27 sha mismatch, chain stops at 2026-11-26",             # chain: a decision
    "Mike Example One 708B: export header vs ward doc: right AKA against left AKA",                    # clinical and technical
    "Recap header vs ID list header differ for Quebec Example Five",                                   # clinical and technical, no card
]) + "\n")
J("review.json", {"values": [["Date", "pid", "name", "field", "type", "point", "evidence", "reply", "reason", "closed", "esc"],
                             ["27/11/26", "P9001", "Mike Example One", "issues", "disagree", "Improving is too strong", "x",
                              "rejected", "Ward note documents improvement", "", "Y"]]})
# build's out/cards_rendered.json of the day (render_wa writes it); recon routes to the cards only what it shows
CS = cards.card_set(json.load(open(P("census.json")))["patients"],
                    lambda pid: json.load(open(P("state.json")))["patients"][pid]["synth"], "2026-11-28", P("missing.txt"))
CS["date"] = "2026-11-28"
J("cards_rendered.json", CS)
args = ["--state", P("state.json"), "--census", P("census.json"), "--missing", P("missing.txt"), "--coverage", P("coverage.txt"),
        "--items", P("items.txt"), "--review", P("review.json")]
rc, o = run(os.path.join(I, "recon.py"), "--date", "2026-11-28", "--out", P("r.txt"), *args)
t, j = open(P("r.txt")).read(), json.load(open(P("r.json")))
need = section(t, "NEEDS YOU", "SETTLED BY THE RUN")
ok("routing_runs", rc == 0 and "RECON OK: 9 need Chris" in o
   and "routed out: 5 cards clinical, 4 culture alerts (run log), 3 held with Gemini, 2 run notes" in o, o)
ok("needs_you_decisions_and_items_on_no_card", [x["text"] for x in j["need"]] == [
    "Run: possibly gone: P9003 Oscar Example Three, not on the AS list since 26/11",
    "Run: Papa Example Four 412: the update email says she passed away 27/11, still on the AS list",
    "Run: merge P0001 into P0002",
    "Run: Mike Example One 708B: Floors doc and ICU doc disagree on the amputation side",
    "Run: Romeo Example Six 501: Daily Report row carries her name with a question mark; kept as to verify",
    "Run: Sierra Example Seven 302: re-entered, the ID list printed her twice",
    "Run: Something nobody wrote a rule for",
    "Run: State chain: chain: patch 2026-11-27 sha mismatch, chain stops at 2026-11-26",
    "Run: Recap header vs ID list header differ for Quebec Example Five"], j["need"])
ok("email_without_routed_items", not re.search(r"AKA|plan not applied|Vanco|BCx|UCx|culture|no record|Gemini|container|orphan", need, re.I), need)
R = {}
for x in j["routed"]:
    R.setdefault(x["route"], []).append(x["text"])
ok("route_cards_clinical", R.get("cards_clinical") == [
    "Mike Example One: conflict: right AKA (updates email) vs left AKA (Floors doc)",
    "Mike Example One: plan not applied: Vanco, we asked to stop it 27/11, still on the AS list 28/11",
    "Run: Mike Example One 708B: right AKA in the updates email vs left AKA in the Floors doc",
    "Run: Mike Example One 708B: Vanco not applied, still running",
    "Run: Mike Example One 708B: export header vs ward doc: right AKA against left AKA"], R)
ok("route_culture_run_log_only", R.get("culture") == [
    "Possible missing culture: 708B Mike Example One: BCx collected 20/11, reported positive in the ICU Handoff; no row in any Daily Cultures file",
    "Possible missing culture: 999 Zulu Nobody: BCx collected 01/11, reported in the ER note",
    "Run: No record after 5 d, pending kept: Mike Example One 708B UCx (20/11)",
    "Run: No record after 5 d, pending kept: Mike Example One 708B BCx (20/11)"] and "cards_culture" not in R, R)
ok("route_gemini", len(R.get("gemini", [])) == 3 and R["gemini"][0].startswith("Gemini: register: 40 admissions")
   and any(x.startswith("Gemini review row 2 (P9001") for x in R["gemini"])
   and "Run: Gemini review row 7, Mike Example One courses (partly): Gemini reads Mero as continuous" in R["gemini"], R)
ok("route_notes", R.get("note") == ["Run: Quebec Example Five ICU6B: orphan, no ward doc; email says no updates",
                                    "Run: The container restarted this morning and delayed the run."], R)
log = open(P("run_log.txt")).read()
ok("run_log_written", all(h in log for h in ("CLINICAL (\"!!\" lines of the Recap and WhatsApp Handout) (5)",
                                             "CULTURE ALERTS (Chris 07.12.2026: never in the email or on the cards; every alert is in "
                                             "out/culture_alerts.txt, filed to Drive for the Culture Digest session) (4)",
                                             "HELD WITH GEMINI (in the email only once unsolved for 3 runs) (3)",
                                             "RUN NOTES (technical, no decision needed) (2)"))
   and all("[%s]" % x["key"] in log for x in j["routed"]) and "(raised 1 of the last 3 runs)" in log, log)
k = {x["text"]: x["key"] for x in j["routed"] + j["need"]}
ok("keys_unchanged", k["Run: merge P0001 into P0002"] == recon.item_key("Run", "run_item", "Run: merge P0001 into P0002")
   and k["Mike Example One: conflict: right AKA (updates email) vs left AKA (Floors doc)"]
   == recon.item_key("Mike Example One", "conflict", "Mike Example One: conflict: right AKA (updates email) vs left AKA (Floors doc)")
   and k[R["culture"][0]] == recon.item_key("Cultures", "missing_culture", R["culture"][0]), k)
rc, o = run(os.path.join(I, "checks_R.py"), "text", P("r.txt"))
ok("routing_checks_R", rc == 0, o)
rc, o = run(os.path.join(I, "checks_R.py"), "recon", P("r.txt"))
ok("routing_checks_R_recon_no_culture", rc == 0 and "CHECKS R OK" in o, o)
ck = next(x["key"] for x in j["routed"] if x["route"] == "culture")
write("r_bad.txt", t.replace("NEEDS YOU (9)\n", "NEEDS YOU (10)\n10. Possible missing culture: 999 Zulu Nobody: BCx [%s]\n" % ck, 1))
shutil.copy(P("r.json"), P("r_bad.json"))
rc, o = run(os.path.join(I, "checks_R.py"), "recon", P("r_bad.txt"))
ok("checks_R_recon_culture_breach_is_a_warning", rc == 0 and "CHECKS R OK" in o
   and "WARN %s: item %s is routed to the culture alerts and also under NEEDS YOU" % (P("r_bad.txt"), ck) in o, o)
write("r_text.txt", t.replace("NEEDS YOU (9)\n", "NEEDS YOU (10)\n10. Run: BCx (01/09) not updated [k00000000]\n", 1))
shutil.copy(P("r.json"), P("r_text.json"))
rc, o = run(os.path.join(I, "checks_R.py"), "recon", P("r_text.txt"))
ok("checks_R_recon_no_text_heuristic", rc == 0 and "WARN" not in o, o)
shutil.copy(P("r.json"), P("r_member.json"))
write("r_member.txt", t.replace("NEEDS YOU (9)\n", "NEEDS YOU (11)\n10. Run: Culture not on file for November Example, remove from list? [k00000001]\n"
                                "11. Run: Culture not updated for Alpha Tester 101, plan disputed [k00000002]\n", 1))
rc, o = run(os.path.join(I, "checks_R.py"), "recon", P("r_member.txt"))
ok("checks_R_recon_passes_membership_and_clinical", rc == 0 and "CHECKS R OK" in o, o)
ok("one_predicate", recon.pure_culture_alert("Test not updated, no record after 5 d: Alpha Tester 101 PCR (01/09)")
   and recon.pure_culture_alert("Alpha Tester 101: BCx (01/09), no record after 5 d")
   and not recon.pure_culture_alert("Alpha Tester 101: BCx no record after 5 d, discharged")
   and not recon.pure_culture_alert("Culture not updated for Alpha Tester 101, plan disputed"))
FALSE_POS = ["register not updated", "AMS sheet not updated since 05/12", "service list not updated today",
             "state not updated after the restart", "Daily Cultures file not updated", "Chris's rules not updated in the state",
             "Culture digest not updated today", "NO RECORD AFTER 5D, Mike Example One", "Gemini register not updated"]
ok("predicate_needs_a_culture_word", not any(recon.pure_culture_alert(x) for x in FALSE_POS),
   [x for x in FALSE_POS if recon.pure_culture_alert(x)])
# without build's cards_rendered.json of the day (missing, or another day's) nothing goes to the cards
for tag, mk in (("missing", lambda: os.remove(P("cards_rendered.json"))),
                ("other_day", lambda: J("cards_rendered.json", dict(CS, date="2026-11-27")))):
    mk()
    rc, o = run(os.path.join(I, "recon.py"), "--date", "2026-11-28", "--out", P("r.txt"), *args)
    jx = json.load(open(P("r.json")))
    ok("no_cards_file_" + tag, "RECON OK: 14 need Chris" in o and "0 cards clinical, 4 culture alerts" in o
       and "WARN out/cards_rendered.json missing or not from today" in o
       and "cards_rendered.json missing or not from today" in open(P("run_log.txt")).read(), o)
ROUTES = [
    ("Recap headers still show (new) for 2 patients", "note"),
    ("Nephrology handoff: the text export is truncated", "note"),
    ("Victor Example 7 708B: re-entered by a Cs ID row only, same stay as the register block", "need"),
    ("Whisky Example 9 ICU1B: new by standing Mero on the AS list; no ID consult documented", "need"),
    ("Xray Example 3 422A: off the census but the email carries her consult note", "need"),
    ("Verification V12 (row 4): DOB differs", "gemini"),
    ("Register blocks missing 3 item(s)", "gemini"),
    ("Yankee Example 2 401: Floors doc says refused, our plan disputed", "cards_clinical"),
    # membership first: these mixed lines carry technical, Gemini or clinical words and still need Chris
    ("possibly gone: P0123 Alpha Example, no current census row", "need"),
    ("ROOM UNRESOLVED Bravo Example, ward doc row missing", "need"),
    ("Charlie Example 412: discharged per the AMS export, remove from list?", "need"),
    ("Same stay? Delta Example P0201 and P0202, the register headers differ", "need"),
    ("Verification P0123: died, still on list", "need"),
    ("P0123 vs P0124 conflicting MRN for Echo Example", "need"),
    ("Chris answer [k1234abcd] not applied: patient not found", "need"),
    ("chain: patch 2026-11-27 not applied (incomplete or no matching base)", "need"),
    ("[gemini] accept-chain used: base 2026-11-20 incomplete, skipped", "need"),
    ("[clinical] Foxtrot Example 301: duplicate record, two pids for one admission", "need"),
    ("Gemini review row 4, Golf Example lines (rejected): the removed PICC belongs in the updates", "gemini"),
    # clinical and technical words together: the card check decides, never a run note
    ("Recap header vs ID list header differ for Hotel Example", "cards_clinical"),
    ("India Example 412: the export shows a conflict on the allergy", "cards_clinical"),
    # culture items: the run log only, whatever else they say (Chris 07.12.2026)
    ("[culture] Juliet Example 301: Rectal screen (24/11), no record after 5 d", "culture"),
    ("No record after 5 d, pending kept: Kilo Example 302 UCx (20/11)", "culture"),
    ("Possible missing culture: Lima Example ICU4B BCx 20/11", "culture"),
    ("Test not updated, no record after 5 d: Alpha Tester 101 PCR (01/09)", "culture"),
    ("Alpha Tester 101: BCx (01/09), no record after 5 d", "culture"),
    # membership, chain and answer items first, whatever the tag (culture words or not)
    ("Cultures not updated for Mike Example, discharged per the AMS export", "need"),
    ("[culture] Culture not on file for November Example, remove from list?", "need"),
    ("[culture] Alpha Tester 101: BCx (01/09), no record after 5 d; died; remove from the list", "need"),
    ("[culture] Alpha Tester 101: UCx not updated, discharged, remove from list", "need"),
    ("Alpha Tester 101: dc'd home, BCx (01/09) no record after 5 d", "need"),
    ("Alpha Tester 101: transferred to another hospital, UCx not updated", "need"),
    # a clinical item with culture words keeps its own route (the card check), tagged or not
    ("[clinical] Culture not updated for Alpha Tester 101, plan disputed", "cards_clinical"),
    ("Culture not updated for Alpha Tester 101, plan disputed", "cards_clinical"),
    ("[culture] Culture not updated for Alpha Tester 101, plan disputed", "cards_clinical"),
    # a bare "not updated" is no culture alert: the old routes stand (07.12.2026 review)
    ("[gemini] Gemini register coverage not updated since 03/12", "gemini"),
    ("Gemini register not updated", "gemini"),
    ("Gemini: verification row not updated", "gemini"),
    ("[note] display: tests not updated", "note"),
    ("[decision] Daily Cultures file not updated, which source wins?", "need"),
    ("[decision] Blood culture not updated in the Daily Cultures file", "need"),
    ("Daily Cultures file not updated, which source wins?", "need"),
    ("Chris's rules not updated in the state", "need"),
    ("state not updated after the restart", "need"),
    ("AMS sheet not updated since 05/12", "need"),
    ("service list not updated today", "need"),
    ("Register not updated: 3 rows", "need"),
    ("NO RECORD AFTER 5D, Mike Example One", "need"),
    # tags in any case or spacing, and after a "(late dd/mm)" prefix
    ("[CULTURE] BCx not updated", "culture"),
    ("[ culture ] BCx not updated", "culture"),
    ("[Culture]BCx not updated", "culture"),
    ("(late 07/12) [decision] Juliet Example 301: off the list?", "need"),
    ("(late 07/12) [culture] Juliet Example 301: BCx (01/12) not updated", "culture"),
    ("(late 07/12) [culture] Juliet Example 301 dc'd, BCx (01/12) not updated", "need"),
    ("(late 07/12) [note] the export was truncated", "note"),
]
got = [recon.run_item_route(x)[0] for x, _ in ROUTES]
ok("routes_of_lines", got == [r for _, r in ROUTES], [(x, g) for (x, r), g in zip(ROUTES, got) if g != r])
print("RECON ROUTES OK")

# ---------------- B. Gemini items: in the email only once unsolved for 3 runs ----------------
J("st.json", {"date": "2026-11-26", "patients": {}})
RV = "[gemini] Gemini review row 9, Mike Example One courses (rejected): Gemini reads Mero as continuous\n"


def day(d, out, cov_n=None, item=RV, resolved=None, state="st.json"):
    """cov_n None: no coverage read that day; item None: no run items read that day ("" = read, nothing in it)."""
    a = ["--state", P(state), "--keep-state"]
    if cov_n is not None:
        write("cov_g.txt", "register: %d admissions, %d without a block\n" % (cov_n, 1 if cov_n else 0))
        a += ["--coverage", P("cov_g.txt")]
    if item is not None:
        write("it_g.txt", item)
        a += ["--items", P("it_g.txt")]
    if resolved:
        a += ["--resolved", J("res_g.json", [{"key": x, "until": ""} for x in resolved])]
    rc, o = run(os.path.join(I, "recon.py"), "--date", d, "--out", P(out), *a)
    ok("hold_runs_" + out, rc == 0 and "RECON OK" in o, o)
    return open(P(out)).read(), json.load(open(P(os.path.splitext(out)[0] + ".json"))), json.load(open(P(state)))["recon"]


t1, j1, s1 = day("2026-11-27", "g27.txt", 50)
t2, j2, s2 = day("2026-11-28", "g28.txt", 51)
ok("held_runs_1_and_2", not j1["need"] and not j2["need"] and "Gemini" not in section(t2, "NEEDS YOU", "SETTLED")
   and sorted(x.get("runs") for x in j2["routed"]) == [2, 2], (j2, s2))
t9, j9, s9 = day("2026-11-29", "g29.txt", None, None)
ok("source_not_read_leaves_count", not j9["need"] and s9["held"] == s2["held"], (s9, s2))
t3, j3, s3 = day("2026-11-30", "g30.txt", 52)
n3 = section(t3, "NEEDS YOU", "SETTLED")
rk = next(x for x in j3["need"] if "review row 9" in x["text"])
hid = recon.hold_id("Run", "run_item", RV.strip()[len("[gemini] "):])
ok("surfaces_on_run_3", len(j3["need"]) == 2 and "Unsolved with Gemini for 3 runs: Gemini: register: 52 admissions" in n3
   and "Unsolved with Gemini for 3 runs: Run: Gemini review row 9" in n3
   and rk["key"] == hid and "[%s]" % hid in n3, t3)
t3b, j3b, s3b = day("2026-11-30", "g30b.txt", 52)
ok("same_day_rerun_not_counted_twice", [x.get("held_runs") for x in j3b["need"]] == [3, 3] and s3b["runs"] == s3["runs"], j3b)
ok("state_keeps_log", any(x["route"] == "need" and x["text"].startswith("Unsolved with Gemini") for x in s3["log"]), s3)
RV2 = RV.replace("Gemini reads Mero as continuous", "Gemini now reads Mero as stopped")
t4, j4, s4 = day("2026-12-01", "g01.txt", 52, RV2, resolved=[hid])
ok("answer_by_hold_id_suppresses", not any("review row 9" in x["text"] for x in j4["need"] + j4["routed"])
   and "1 item(s) already answered" in t4 and any("Gemini: register" in x["text"] for x in j4["need"]), t4)
t5, j5, s5 = day("2026-12-02", "g02.txt", 0, "")
t6, j6, s6 = day("2026-12-03", "g03.txt", 53, "")
ok("solved_run_resets_count", not j5["need"] and [x.get("runs") for x in j6["routed"]] == [1], (j5, j6))
t7, j7, s7 = day("2026-11-28", "g28r.txt", 51)
ok("older_date_keeps_later_runs", "2026-12-03" in s7["runs"] and "2026-12-03" in s7["read"]["coverage"], s7)
J("st3.json", {"date": "2026-11-26", "patients": {}})
two = ("[gemini] Gemini review row 3, Kilo Example courses (partly): Gemini reads A\n"
       "[gemini] Gemini review row 3, Kilo Example courses (partly): Gemini reads B\n")
t8, j8, s8 = day("2026-11-27", "g27two.txt", None, two, state="st3.json")
ok("shared_hold_id_both_kept", len(s8["held"]) == 2 and sorted(v["text"][-1] for v in s8["held"].values()) == ["A", "B"], s8)
J("rv_a.json", {"values": [["Date", "pid", "name", "field", "type", "point", "evidence", "reply", "reason", "closed", "esc"],
                           ["27/11/26", "P9001", "Mike Example One", "issues", "disagree", "Point one", "x", "rejected", "r", "", "Y"],
                           ["27/11/26", "P9002", "November Example Two", "issues", "disagree", "Point two", "x", "rejected", "r", "", "Y"]]})
ok("gemini_count_hold_ignores_digits", recon.hold_id("Run", "run_item", "Gemini register has 57 open rows")
   == recon.hold_id("Run", "run_item", "Gemini register has 58 open rows"))
ok("review_hold_ids_specific", recon.hold_id("Gemini review", "review", "27/11/26|P9001|Point one")
   != recon.hold_id("Gemini review", "review", "27/11/26|P9002|Point two")
   != recon.hold_id("Verification", "verification", "V12"))
rc, o = run(os.path.join(I, "checks_R.py"), "text", P("g30.txt"))
ok("hold_checks_R", rc == 0, o)
print("RECON HOLD TESTS OK")

# ---------------- C. card lines: matching, cultures and tests, cap, both cards ----------------
PATS = [{"pid": "A", "room": "301", "name": "Juliet Example"}, {"pid": "B", "room": "302", "name": "Kilo Example"},
        {"pid": "C", "room": "ICU4B", "name": "Lima Tester"}, {"pid": "D", "room": "303", "name": "Mike Shared"},
        {"pid": "E", "room": "303", "name": "November Shared"}, {"pid": "F", "room": "", "name": "Oscar Roomless"},
        {"pid": "G", "room": "305", "name": "Juan Perez"}, {"pid": "H", "room": "ER", "name": "Papa Roomer"}]
write("mc_assign.txt", "\n".join([
    "Example: BCx collected 20/11, reported in the ER note",            # same surname in two rooms: unmatched
    "Juliet Example: BCx collected 20/11, reported in the ER note",     # A
    "ICU4 Lima Tester: UCx collected 21/11, reported in the ICU Handoff",  # ICU4 = ICU4B: C
    "303: BCx collected 22/11, reported in the Floors Handoff",          # room only, two patients: unmatched
    "ICU4B: Spx collected 22/11, reported in the ICU Handoff",           # room only, one patient: C
    "999 Kilo Example: UCx collected 23/11, reported in the update email",  # room change: B by name
    "301 Kilo Example: UCx collected 23/11, reported in the update email",  # room of another patient: unmatched
    "Oscar Roomless: BCx collected 24/11, reported in the ER note",      # patient without a room: F
    "JUAN Perez: BCx collected 24/11, reported in the ER note",          # a capitalised name is no room: G
    "ER Papa Roomer: UCx collected 24/11, reported in the ER note",      # a census room without a digit: H
    "ICU4B Lima: BCx collected 25/11, reported in the ICU Handoff",      # a room and one name word: unmatched
    "a line in neither form",                                           # unparsed
    "302 Kilo Example | BCx |  | the ER note",                           # empty field: unparsed
]) + "\n")
ents, bad = cards.load_missing(P("mc_assign.txt"))
by, un = cards.assign(PATS, ents)
ok("assign_cards", {k: len(v) for k, v in by.items()} == {"A": 1, "C": 2, "B": 1, "F": 1, "G": 1, "H": 1}, by)
ok("assign_unmatched", [l.split(":")[0] for l, _ in un] == ["Example", "303", "301 Kilo Example", "ICU4B Lima"]
   and all(w for _, w in un), un)
ok("assign_unparsed", bad == ["a line in neither form", "302 Kilo Example | BCx | | the ER note"], bad)
e = {"pendings": ["BCx x2 (20/11) -> narrow", "UCx (25/11)", "CT chest official report (10/11)", "Rectal screen (24/11)",
                  "Wound swab (02/09)", "AST final (10/11)", "Tox screen (10/11)", "Screens (10/11)", "Flu PCR (10/11)",
                  "HSV serology (10/11)"], "conflicts": [], "not_applied": {}}
mine = [{"text": "Blood cx collected 20/11, reported negative in the ICU Handoff"}]
cu, te = cards.stale(e, "2026-11-29", [m["text"] for m in mine])
ok("stale_cultures_and_tests", cu == [("Rectal screen", "24/11", 5), ("Wound swab", "02/09", 88)]
   and te == [("Flu PCR", "10/11", 19), ("HSV serology", "10/11", 19)], (cu, te))
ok("flags_clinical_only", cards.flags({"room": "ICU4B", "name": "Lima Tester"}, e) == [], cards.flags({"room": "ICU4B"}, e))
mine = [{"text": "Blood cx collected 20/11, reported negative in the ICU Handoff", "what": "Blood cx", "date": "20/11",
         "where": "reported in the ICU Handoff, reported negative"}]
al = cards.alerts({"room": "ICU4B", "name": "Lima Tester"}, e, "2026-11-29", mine)
ok("alert_lines", al == [
    "ICU4B | Lima Tester | Culture not on file | Blood cx | collected 20/11 | d9 | reported in the ICU Handoff, reported negative",
    "ICU4B | Lima Tester | Culture not updated, no record after 5 d | Rectal screen | collected 24/11 | d5 | synth pending",
    "ICU4B | Lima Tester | Culture not updated, no record after 5 d | Wound swab | collected 02/09 | d88 | synth pending",
    "ICU4B | Lima Tester | Test not updated, no record after 5 d | Flu PCR | collected 10/11 | d19 | synth pending",
    "ICU4B | Lima Tester | Test not updated, no record after 5 d | HSV serology | collected 10/11 | d19 | synth pending"], al)
many = {"pendings": ["BCx %d (0%d/11)" % (i, i) for i in range(1, 6)] + ["Flu PCR %d (0%d/11)" % (i, i) for i in range(1, 6)]}
al = cards.alerts({"room": "301", "name": "Juliet Example"}, many, "2026-11-29", [])
ok("alerts_no_cap", len(al) == 10 and sum("Culture not updated" in x for x in al) == 5 and not any("more (run log)" in x for x in al), al)
import datetime as _dt  # noqa: E402
ok("leap_day", cards._age("29/02", "2027-03-01") == (_dt.date(2027, 3, 1) - _dt.date(2024, 2, 29)).days
   and cards._age("29/02", "2028-03-01") == 1)
ok("clean_markup", cards.clean("a_b *c* ~d~ `e`.") == "ab c d e")
ok("not_applied_key_clean", cards.clinical_flags({"not_applied": {"*Vanco*": "x"}}) == ["!! ID rec not applied, Vanco: x"])
write("cfu.txt", "Micro: UCx (1000 CFU/mL) E. coli\n")
rc, o = run(os.path.join(I, "checks_R.py"), "text", P("cfu.txt"))
ok("checks_R_cfu_not_a_dose", rc == 0, o)

CW = os.path.join(W, "cards")
shutil.copytree(STAGE, CW)
O = os.path.join(CW, "out")
MC = os.path.join(O, "missing_cultures.txt")
open(MC, "w", encoding="utf-8").write(
    "ICU4B Bravo Tester Two | BCx 1 set | 05/09 | the ICU Handoff | reported positive\n"
    "- 425 Charlie Tester Three: UCx collected 04/09, reported negative in the Floors Handoff; no row in Daily Cultures or the Archive.\n"
    "999 Zulu Nobody: BCx collected 01/09, reported in the ER note\n"
    "Tester: BCx collected 01/09, reported in the ER note\n"
    "no colon and no pipe here\n")


def render_both():
    rc1, o1 = run(os.path.join(I, "render_wa.py"), os.path.join(CW, "synth.py"), os.path.join(O, "census.json"),
                  os.path.join(O, "state_matched.json"), "2026-09-07", O)
    rc2, o2 = run(os.path.join(TOOLS, "wa_handout.py"), os.path.join(O, "id_list_email.txt"), os.path.join(O, "census.json"),
                  os.path.join(CW, "synth.py"), os.path.join(O, "wa_handout.txt"), "07.09.2026")
    return rc1, o1, rc2, o2


rc1, o1, rc2, o2 = render_both()
ok("both_cards_render", rc1 == 0 and "WARN 3 line(s) of out/missing_cultures.txt match no patient" in o1
   and "culture alerts: 6 line(s) in out/culture_alerts.txt" in o1 and rc2 == 0 and "WA OK" in o2, o1 + o2)


def card(path, head):
    blocks = open(path, encoding="utf-8").read().split("\n\n")
    return next((b for b in blocks if any(ln.lstrip("*").startswith(head) for ln in b.splitlines()[:2])), "")


for f in ("whatsapp.txt", "wa_handout.txt"):
    p = os.path.join(O, f)
    b2, c3, a1 = card(p, "ICU4B Bravo Tester Two"), card(p, "425 Charlie Tester Three"), card(p, "708B Alpha Tester One")
    ok("card_no_culture_line_" + f, not re.search(r"!! (Culture|Test) not", open(p).read())
       and "BCx 1 set" not in b2 and "UCx collected 04/09" not in c3, open(p).read())
    ok("card_clinical_lines_" + f, "\n!! ID rec not applied, Piptazo: " in b2 and "\n!! Conflict: Mero start: ward doc 03/09, AMS sheet 02/09" in a1, b2 + a1)
    ok("card_uc_no_rec_not_applied_" + f, "!! ID rec not applied" not in a1, a1)   # Alpha is UC (30.11.2026)
ok("same_lines_both_cards", [l for l in open(os.path.join(O, "whatsapp.txt")).read().splitlines() if l.startswith("!!")]
   == [l for l in open(os.path.join(O, "wa_handout.txt")).read().splitlines() if l.startswith("!!")])
CA = open(os.path.join(O, "culture_alerts.txt"), encoding="utf-8").read().splitlines()
ok("culture_alerts_all_kinds", CA == [
    "311 | Mike Tester Eleven | Culture not updated, no record after 5 d | Wound swab | collected 02/09 | d5 | synth pending",
    "425 | Charlie Tester Three | Culture not on file | UCx collected 04/09, reported negative in the Floors Handoff | collected 04/09 | d3 | out/missing_cultures.txt",
    "ICU4B | Bravo Tester Two | Culture not on file | BCx 1 set | collected 05/09 | d2 | reported in the ICU Handoff, reported positive",
    "999 | Zulu Nobody | Culture not on file, on no card: no card for this name | BCx collected 01/09, reported in the ER note | collected 01/09 | d6 | out/missing_cultures.txt",
    "? | Tester | Culture not on file, on no card: the name matches 10 patients | BCx collected 01/09, reported in the ER note | collected 01/09 | d6 | out/missing_cultures.txt",
    "? | ? | Culture not on file, line not read (neither form) | no colon and no pipe here | collected ? | d? | out/missing_cultures.txt"], CA)
ok("not_on_cards_file_gone", not os.path.exists(os.path.join(O, "cards_unmatched.txt")))
rc, o = run(os.path.join(I, "checks_R.py"), "text", os.path.join(O, "whatsapp.txt"), os.path.join(O, "wa_handout.txt"))
ok("cards_checks_R", rc == 0 and "CHECKS R OK" in o, o)
rc, o = run(os.path.join(I, "checks_R.py"), "text", os.path.join(O, "culture_alerts.txt"))
ok("culture_alerts_checks_R", rc == 0 and "CHECKS R OK" in o, o)
rc, o = run(os.path.join(I, "recon.py"), "--date", "2026-09-07", "--out", os.path.join(O, "recon_t.txt"), "--missing", MC)
jt = json.load(open(os.path.join(O, "recon_t.json")))
ok("recon_culture_lines_run_log_only", not jt["need"] and len([x for x in jt["routed"] if x["route"] == "culture"]) == 5, jt)
lg = open(os.path.join(O, "run_log.txt")).read()
cl = lg.split("CULTURE ALERTS", 1)[1].split("HELD WITH GEMINI", 1)[0]
ok("run_log_culture_section", ") (5)" in cl and "999 Zulu Nobody" in cl and "no colon and no pipe here" in cl
   and "out/culture_alerts.txt: 6 culture alert(s)" in lg and "MATCHING NO CARD" not in lg and "PAST THE CAP" not in lg, lg)
open(MC, "a", encoding="utf-8").write("ICU4B Bravo Tester Two: UCx collected 06/09, reported in the ICU Handoff\n")
rc, o = run(os.path.join(I, "recon.py"), "--date", "2026-09-07", "--out", os.path.join(O, "recon_t.txt"), "--missing", MC)
jt = json.load(open(os.path.join(O, "recon_t.json")))
ok("late_write_loud", "WARN out/missing_cultures.txt changed after build: post rebuilds out/culture_alerts.txt" in o
   and not jt["need"] and any("UCx collected 06/09" in x["text"] and x["route"] == "culture" for x in jt["routed"])
   and "changed after build" in open(os.path.join(O, "run_log.txt")).read(), o)
# a dose written into out/missing_cultures.txt never reaches a card and is caught in out/culture_alerts.txt (a Drive file)
DOSE = "Vanco %d %s" % (1, "g")   # built at run time so no dose is written in the repository
open(MC, "a", encoding="utf-8").write("ICU4B Bravo Tester Two: BCx drawn on %s, reported in the ICU Handoff\n" % DOSE)
rc1, o1, rc2, o2 = render_both()
rc, o = run(os.path.join(I, "checks_R.py"), "text", os.path.join(O, "whatsapp.txt"), os.path.join(O, "wa_handout.txt"))
ok("card_dose_not_on_cards", rc == 0 and "WA OK" in o2, o + o2)
rc, o = run(os.path.join(I, "checks_R.py"), "text", os.path.join(O, "culture_alerts.txt"))
ok("culture_alerts_dose_caught", rc == 1 and "possible dose" in o, o)
# a day with no out/missing_cultures.txt: both cards render, no "not on file" line, nothing unmatched
os.remove(MC)
rc1, o1, rc2, o2 = render_both()
both = open(os.path.join(O, "whatsapp.txt")).read() + open(os.path.join(O, "wa_handout.txt")).read()
CA = open(os.path.join(O, "culture_alerts.txt")).read()
ok("no_missing_file_day", rc1 == 0 and "WA OK" in o2 and not re.search(r"!! (Culture|Test) not", both)
   and "Culture not on file" not in CA and "Culture not updated" in CA, o1 + o2)
print("RECON CARDS TESTS OK")
print("RECON ROUTING TESTS OK")
