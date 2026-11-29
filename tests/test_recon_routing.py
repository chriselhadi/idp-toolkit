#!/usr/bin/env python3
"""Reconciliation routing (Chris, 29.11.2026), fictional data only:
  A. the four routes out of the ID Reconciliation email (cards clinical, cards culture, Gemini, run notes), the run log,
     route tags on run items, keys unchanged by the routing;
  B. Gemini items reach NEEDS YOU only once unsolved for 3 runs (hold counter in the state's "recon" block);
  C. the card "!!" lines for cultures not on file or not updated, in the Recap and the WhatsApp Handout, checked by
     checks_R and never invented.

Usage: test_recon_routing.py <toolkit idp/idp dir> <workdir> <stage dir of test_stages.py>
Prints "CHECK <name> OK" per check; exit 1 on the first failure; "RECON ROUTING TESTS OK" at the end.
"""
import json, os, re, shutil, subprocess, sys

I, W, STAGE = sys.argv[1], sys.argv[2], sys.argv[3]
TOOLS = os.path.join(I, "..", "..", "tools")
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


# ---------------- A. four routes, the run log, tags, stable keys ----------------
J("census.json", {"patients": [{"pid": "P9001", "name": "Mike Example One", "room": "708B"},
                               {"pid": "P9002", "name": "November Example Two", "room": "ICU4B"}]})
J("state.json", {"date": "2026-11-28", "patients": {
    "P9001": {"synth": {"conflicts": ["right AKA (updates email) vs left AKA (Floors doc)"],
                        "not_applied": {"Vanco": "we asked to stop it 27/11, still on the AS list 28/11"}}},
    "P9002": {"synth": {}}}})
write("missing.txt", "708B Mike Example One: BCx collected 20/11, reported positive in the ICU Handoff; no row in any Daily Cultures file\n")
write("coverage.txt", "Feed coverage\nregister: 40 admissions, 2 without a block\n")
write("items.txt", "\n".join([
    "possibly gone: P9003 Oscar Example Three, not on the AS list since 26/11",                       # membership
    "Papa Example Four 412: the update email says she passed away 27/11, still on the AS list",        # membership
    "[membership] merge P0001 into P0002",                                                            # tag
    "Quebec Example Five ICU6B: orphan, no ward doc; email says no updates",                           # orphan note
    "The container restarted this morning and delayed the run.",                                      # note
    "Romeo Example Six 501: Daily Report row carries her name with a question mark; kept as to verify",  # clinical
    "No record after 5 d, pending kept: Mike Example One 708B UCx (20/11)",                            # culture
    "Gemini review row 7, Mike Example One courses (partly): Gemini reads Mero as continuous",           # Gemini
    "[note] Sierra Example Seven 302: re-entered, the ID list printed her twice",                       # tag beats words
    "Something nobody wrote a rule for",                                                              # default: NEEDS YOU
]) + "\n")
J("review.json", {"values": [["Date", "pid", "name", "field", "type", "point", "evidence", "reply", "reason", "closed", "esc"],
                             ["27/11/26", "P9001", "Mike Example One", "issues", "disagree", "Improving is too strong", "x",
                              "rejected", "Ward note documents improvement", "", "Y"]]})
args = ["--state", P("state.json"), "--census", P("census.json"), "--missing", P("missing.txt"), "--coverage", P("coverage.txt"),
        "--items", P("items.txt"), "--review", P("review.json")]
rc, o = run(os.path.join(I, "recon.py"), "--date", "2026-11-28", "--out", P("r.txt"), *args)
t, j = open(P("r.txt")).read(), json.load(open(P("r.json")))
need = section(t, "NEEDS YOU", "SETTLED BY THE RUN")
ok("routing_runs", rc == 0 and "RECON OK: 4 need Chris" in o
   and "routed out: 3 cards clinical, 2 cards culture, 3 held with Gemini, 3 run notes" in o, o)
ok("needs_you_membership_only", [x["text"] for x in j["need"]] == [
    "Run: possibly gone: P9003 Oscar Example Three, not on the AS list since 26/11",
    "Run: Papa Example Four 412: the update email says she passed away 27/11, still on the AS list",
    "Run: merge P0001 into P0002", "Run: Something nobody wrote a rule for"], j["need"])
ok("email_without_routed_items", not re.search(r"conflict|not applied|missing culture|No record after|Gemini|container|orphan|"
                                               r"to verify|re-entered", need, re.I), need)
R = {}
for x in j["routed"]:
    R.setdefault(x["route"], []).append(x["text"])
ok("route_cards_clinical", R.get("cards_clinical") == [
    "Mike Example One: conflict: right AKA (updates email) vs left AKA (Floors doc)",
    "Mike Example One: plan not applied: Vanco, we asked to stop it 27/11, still on the AS list 28/11",
    "Run: Romeo Example Six 501: Daily Report row carries her name with a question mark; kept as to verify"], R)
ok("route_cards_culture", R.get("cards_culture") == [
    "Possible missing culture: 708B Mike Example One: BCx collected 20/11, reported positive in the ICU Handoff; no row in any Daily Cultures file",
    "Run: No record after 5 d, pending kept: Mike Example One 708B UCx (20/11)"], R)
ok("route_gemini", len(R.get("gemini", [])) == 3 and R["gemini"][0].startswith("Gemini: register: 40 admissions")
   and any(x.startswith("Gemini review row 2 (P9001") for x in R["gemini"])
   and "Run: Gemini review row 7, Mike Example One courses (partly): Gemini reads Mero as continuous" in R["gemini"], R)
ok("route_notes", R.get("note") == ["Run: Quebec Example Five ICU6B: orphan, no ward doc; email says no updates",
                                    "Run: The container restarted this morning and delayed the run.",
                                    "Run: Sierra Example Seven 302: re-entered, the ID list printed her twice"], R)
log = open(P("run_log.txt")).read()
ok("run_log_written", all(h in log for h in ("CLINICAL (\"!!\" lines of the Recap and WhatsApp Handout) (3)", "CULTURES NOT ON FILE OR NOT UPDATED (\"!!\" lines) (2)",
                                             "HELD WITH GEMINI (in the email only once unsolved for 3 runs) (3)",
                                             "RUN NOTES (technical, no decision needed) (3)"))
   and all("[%s]" % x["key"] in log for x in j["routed"]) and "(raised 1 of the last 3 runs)" in log, log)
# keys: the same as before routing (yesterday's keyed items still match answers); a tag is not part of the key
k = {x["text"]: x["key"] for x in j["routed"] + j["need"]}
ok("keys_unchanged", k["Run: merge P0001 into P0002"] == recon.item_key("Run", "run_item", "Run: merge P0001 into P0002")
   and k["Mike Example One: conflict: right AKA (updates email) vs left AKA (Floors doc)"]
   == recon.item_key("Mike Example One", "conflict", "Mike Example One: conflict: right AKA (updates email) vs left AKA (Floors doc)")
   and k[R["cards_culture"][0]] == recon.item_key("Cultures", "missing_culture", R["cards_culture"][0]), k)
rc, o = run(os.path.join(I, "checks_R.py"), "text", P("r.txt"))
ok("routing_checks_R", rc == 0, o)
ok("routes_of_untagged_lines", [recon.run_item_route(x)[0] for x in (
    "Recap headers still show (new) for 2 patients", "Nephrology handoff: the text export is truncated",
    "Victor Example 7 708B: re-entered by a Cs ID row only, same stay as the register block",
    "Whisky Example 9 ICU1B: new by standing Mero on the AS list; no ID consult documented",
    "Xray Example 3 422A: off the census but the email carries her consult note",
    "Verification V12 (row 4): DOB differs", "Register blocks missing 3 item(s)",
    "Yankee Example 2 401: Floors doc says refused, our plan disputed")] ==
   ["note", "note", "need", "need", "need", "gemini", "gemini", "cards_clinical"])
print("RECON ROUTES OK")

# ---------------- B. Gemini items: in the email only once unsolved for 3 runs ----------------
J("st.json", {"date": "2026-11-26", "patients": {}})
write("it_g.txt", "[gemini] Gemini review row 9, Mike Example One courses (rejected): Gemini reads Mero as continuous\n")


def day(d, out, cov_n, with_item=True):
    write("cov_g.txt", "register: %d admissions, 1 without a block\n" % cov_n)
    a = ["--state", P("st.json"), "--keep-state", "--coverage", P("cov_g.txt"), "--items", P("it_g.txt" if with_item else "none.txt")]
    rc, o = run(os.path.join(I, "recon.py"), "--date", d, "--out", P(out), *a)
    ok("hold_runs_" + out, rc == 0 and "RECON OK" in o, o)
    return open(P(out)).read(), json.load(open(P(os.path.splitext(out)[0] + ".json"))), json.load(open(P("st.json")))["recon"]


write("none.txt", "\n")
t1, j1, s1 = day("2026-11-27", "g27.txt", 50)
t2, j2, s2 = day("2026-11-28", "g28.txt", 51)
ok("held_runs_1_and_2", not j1["need"] and not j2["need"] and "Gemini" not in section(t2, "NEEDS YOU", "SETTLED")
   and sorted(x.get("runs") for x in j2["routed"]) == [2, 2] and s2["runs"] == ["2026-11-27", "2026-11-28"], (j2, s2))
t3, j3, s3 = day("2026-11-29", "g29.txt", 52)
n3 = section(t3, "NEEDS YOU", "SETTLED")
k27 = {x["text"]: x["key"] for x in j1["routed"]}
rk = next(x for x in j3["need"] if "review row 9" in x["text"])
ok("surfaces_on_run_3", len(j3["need"]) == 2 and "Unsolved with Gemini for 3 runs: Gemini: register: 52 admissions" in n3
   and "Unsolved with Gemini for 3 runs: Run: Gemini review row 9" in n3
   and rk["key"] == k27["Run: Gemini review row 9, Mike Example One courses (rejected): Gemini reads Mero as continuous"]
   and "[%s]" % rk["key"] in n3, t3 + json.dumps(j1))
t3b, j3b, s3b = day("2026-11-29", "g29b.txt", 52)
ok("same_day_rerun_not_counted_twice", [x.get("held_runs") for x in j3b["need"]] == [3, 3] and s3b["runs"] == s3["runs"], j3b)
ok("state_keeps_log", any(x["route"] == "need" and x["text"].startswith("Unsolved with Gemini") for x in s3["log"])
   and all(len(v["dates"]) == 3 for v in s3["held"].values()), s3)
t4, j4, s4 = day("2026-11-30", "g30.txt", 52, with_item=False)
t5, j5, s5 = day("2026-12-01", "g01.txt", 52, with_item=True)
ok("solved_run_resets_count", any("Gemini: register" in x["text"] for x in j5["need"])
   and not any("review row 9" in x["text"] for x in j5["need"])
   and [x.get("runs") for x in j5["routed"] if "review row 9" in x["text"]] == [1], j5)
rc, o = run(os.path.join(I, "checks_R.py"), "text", P("g29.txt"))
ok("hold_checks_R", rc == 0, o)
print("RECON HOLD TESTS OK")

# ---------------- C. card lines: cultures not on file or not updated, both cards ----------------
c = {"pid": "P1", "room": "ICU4B", "name": "Bravo Tester Two"}
e = {"pendings": ["BCx x2 (20/11) -> narrow", "UCx (25/11)", "CT chest official report (10/11)", "Rectal screen (24/11)",
                  "Wound swab (02/09)"], "conflicts": [], "not_applied": {}}
M = cards.load_missing(write("mc_unit.txt", "ICU4B Bravo Tester Two: BCx x2 collected 20/11, reported negative in the ICU Handoff; no row in Daily Cultures or the Archive.\n"))
ok("cards_stale_only_old_cultures", cards.stale_cultures(e, "2026-11-29", [m["text"] for m in M]) ==
   [("Rectal screen", "24/11", 5), ("Wound swab", "02/09", 88)], cards.stale_cultures(e, "2026-11-29", [m["text"] for m in M]))
ok("cards_free_form", [m["text"] for m in M] == ["BCx x2 collected 20/11, reported negative in the ICU Handoff"], M)
ok("cards_year_wrap", cards.stale_cultures({"pendings": ["BCx (28/12)"]}, "2027-01-03") == [("BCx", "28/12", 6)])
ok("cards_no_line_without_source", cards.flags({"room": "1", "name": "A B"}, {"pendings": ["UCx (27/11)"]}, "2026-11-29", []) == [])

CW = os.path.join(W, "cards")
shutil.copytree(STAGE, CW)
O = os.path.join(CW, "out")
open(os.path.join(O, "missing_cultures.txt"), "w", encoding="utf-8").write(
    "ICU4B Bravo Tester Two | BCx 1 set | 05/09 | the ICU Handoff | reported positive\n"
    "- 425 Charlie Tester Three: UCx collected 04/09, reported negative in the Floors Handoff; no row in Daily Cultures or the Archive.\n"
    "999 Zulu Nobody: BCx collected 01/09, reported in the ER note\n")
rc, o = run(os.path.join(I, "render_wa.py"), os.path.join(CW, "synth.py"), os.path.join(O, "census.json"),
            os.path.join(O, "state_matched.json"), "2026-09-07", O)
ok("recap_renders", rc == 0 and "WARN 1 line(s) of out/missing_cultures.txt match no card" in o, o)
rc, o = run(os.path.join(TOOLS, "wa_handout.py"), os.path.join(O, "id_list_email.txt"), os.path.join(O, "census.json"),
            os.path.join(CW, "synth.py"), os.path.join(O, "wa_handout.txt"), "07.09.2026")
ok("wa_handout_renders", rc == 0 and "WA OK" in o, o)


def card(path, head):
    blocks = open(path, encoding="utf-8").read().split("\n\n")
    return next((b for b in blocks if any(ln.lstrip("*").startswith(head) for ln in b.splitlines()[:2])), "")


for f in ("whatsapp.txt", "wa_handout.txt"):
    p = os.path.join(O, f)
    b2, c3, a1 = card(p, "ICU4B Bravo Tester Two"), card(p, "425 Charlie Tester Three"), card(p, "708B Alpha Tester One")
    ok("card_structured_line_" + f, "\n!! Culture not on file: BCx 1 set 05/09 (reported in the ICU Handoff, reported positive)" in b2, b2)
    ok("card_free_form_line_" + f, "\n!! Culture not on file: UCx collected 04/09, reported negative in the Floors Handoff" in c3
       and "no row in" not in c3, c3)
    ok("card_clinical_lines_" + f, "\n!! ID rec not applied, Vanco: " in a1 and "\n!! Conflict: Mero start: ward doc 03/09, AMS sheet 02/09" in a1, a1)
    ok("card_not_updated_line_" + f, "!! Culture not updated, no record after 5 d: Wound swab (02/09, d5)" in open(p).read())
    ok("card_nothing_invented_" + f, "Zulu" not in open(p).read())
ok("unmatched_line_kept", "999 Zulu Nobody" in open(os.path.join(O, "cards_unmatched.txt")).read())
rc, o = run(os.path.join(I, "checks_R.py"), "text", os.path.join(O, "whatsapp.txt"), os.path.join(O, "wa_handout.txt"))
ok("cards_checks_R", rc == 0 and "CHECKS R OK" in o, o)
rc, o = run(os.path.join(I, "recon.py"), "--date", "2026-09-07", "--out", os.path.join(O, "recon_t.txt"),
            "--missing", os.path.join(O, "missing_cultures.txt"))
lg = open(os.path.join(O, "run_log.txt")).read()
ok("run_log_lists_unmatched", "CULTURE LINES MATCHING NO CARD (1" in lg and "999 Zulu Nobody" in lg, lg)
# a dose written into out/missing_cultures.txt is caught on both cards
DOSE = "Vanco %d %s" % (1, "g")   # built at run time so no dose is written in the repository
open(os.path.join(O, "missing_cultures.txt"), "a", encoding="utf-8").write("ICU4B Bravo Tester Two: BCx drawn on %s, reported in the ICU Handoff\n" % DOSE)
run(os.path.join(I, "render_wa.py"), os.path.join(CW, "synth.py"), os.path.join(O, "census.json"),
    os.path.join(O, "state_matched.json"), "2026-09-07", O)
rc, o = run(os.path.join(I, "checks_R.py"), "text", os.path.join(O, "whatsapp.txt"))
ok("card_dose_caught_recap", rc == 1 and "possible dose" in o, o)
rc, o = run(os.path.join(TOOLS, "wa_handout.py"), os.path.join(O, "id_list_email.txt"), os.path.join(O, "census.json"),
            os.path.join(CW, "synth.py"), os.path.join(O, "wa_handout.txt"), "07.09.2026")
ok("card_dose_caught_wa", "WA ERROR" in o and "dose" in o, o)
print("RECON CARDS TESTS OK")
print("RECON ROUTING TESTS OK")
