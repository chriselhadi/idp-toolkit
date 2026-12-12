#!/usr/bin/env python3
"""Culture alerts off the cards and out of the email (Chris 07.12.2026), fictional data only.

Usage: test_culture_alerts.py <toolkit idp/idp dir> <workdir> <stage dir of test_stages.py>
Prints "CHECK <name> OK" per check; exit 1 on the first failure; "CULTURE ALERTS TESTS OK" at the end.

  A1  render_wa and wa_handout on the stage fixture with a missing_cultures file of 5 lines and stale pendings: no
      culture or test "!!" line on the Recap (text and html) or the WhatsApp Handout, the clinical "!!" lines stay;
      out/culture_alerts.txt holds every alert, more than 3 of a kind, no "+N more"
  A2  recon: missing cultures and culture run items go to the run log under CULTURE ALERTS only, never NEEDS YOU,
      even with a membership word or without build's cards file; checks_R recon passes
  D1  against the code before this change (commit pinned in tests/pinned_tree.py): every render output is
      byte-identical except the culture lines left out (whatsapp.txt, recap html, wa_handout.txt), cards_rendered.json
      and the new culture_alerts.txt; recon's NEEDS YOU is the pinned one minus its culture items, with the same keys,
      every other section and route the same, and the culture items of both are the same set; the whole build stage
      gives the same files once the culture lines and files are taken out (pinned_tree.without_culture_alerts)
"""
import json, os, re, shutil, subprocess, sys

I, W, STAGE = os.path.abspath(sys.argv[1]), sys.argv[2], sys.argv[3]
_W0 = W
_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if not os.path.isabs(_W0) or os.path.abspath(_W0) in (_REPO, os.path.dirname(_REPO), "/") or os.path.abspath(_W0).startswith(_REPO + os.sep):
    sys.exit("refusing workdir %r: give an absolute path outside the repository (it is deleted first)" % _W0)
W = os.path.abspath(W)
shutil.rmtree(W, ignore_errors=True)
os.makedirs(W)
PY = sys.executable
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pinned_tree  # noqa: E402


def ok(name, cond, detail=""):
    if not cond:
        print("CHECK %s FAILED%s" % (name, (": " + str(detail)[-2500:]) if detail else ""))
        sys.exit(1)
    print("CHECK %s OK" % name)


def run(*args, cwd=None):
    r = subprocess.run([PY] + [str(x) for x in args], capture_output=True, text=True, cwd=cwd)
    return r.returncode, r.stdout + r.stderr


MISSING = ("ICU4B Bravo Tester Two | BCx 1 set | 05/09 | the ICU Handoff | reported positive\n"
           "ICU4B Bravo Tester Two | UCx | 04/09 | the ICU Handoff\n"
           "ICU4B Bravo Tester Two | Sputum cx | 03/09 | the update email\n"
           "ICU4B Bravo Tester Two | Wound swab | 01/09 | the Floors Handoff\n"
           "999 Zulu Nobody: BCx collected 01/09, reported in the ER note\n"
           "425 Charlie Tester Three | Blood cx | 04/09\n")   # pipes but too few fields: "line not read", pipe-free
ITEMS = "\n".join([
    "possibly gone: P0010 Juliet Example, not on the AS list since 06/09",
    "[clinical] Alpha Tester One 708B: Mero start disputed, ward doc 03/09 vs AMS sheet 02/09",
    "[culture] Bravo Tester Two ICU4B: BCx 1 set (05/09), no record after 5 d",
    "No record after 5 d, pending kept: Mike Tester Eleven 311 Wound swab (02/09)",
    "[culture] Culture not on file for Charlie Tester Three 425, discharged per the AMS export?",
    "[culture] Charlie Tester Three 425: Pleural fluid cx (03/09), no record after 5 d",
    "The container restarted this morning and delayed the run.",
    "Something nobody wrote a rule for",
]) + "\n"
CULT = re.compile(r"^!! (Culture|Test) not")


def toolkit_run(tk_idp, name):
    """A copy of the stage with the missing_cultures file; render_wa, wa_handout, recap_html, recon with tk."""
    d = os.path.join(W, name)
    shutil.copytree(STAGE, d)
    o = os.path.join(d, "out")
    for f in ("whatsapp.txt", "wa_handout.txt", "recap_email.html", "cards_rendered.json", "culture_alerts.txt",
              "cards_unmatched.txt", "wa_diff.txt", "wa_dropped.txt"):
        if os.path.exists(os.path.join(o, f)):
            os.remove(os.path.join(o, f))
    open(os.path.join(o, "missing_cultures.txt"), "w", encoding="utf-8").write(MISSING)
    open(os.path.join(o, "run_items.txt"), "w", encoding="utf-8").write(ITEMS)   # before build, as the spec says
    tools = os.path.join(os.path.dirname(os.path.dirname(tk_idp)), "tools")
    r1 = run(os.path.join(tk_idp, "render_wa.py"), os.path.join(d, "synth.py"), os.path.join(o, "census.json"),
             os.path.join(o, "state_matched.json"), "2026-09-07", o)
    r2 = run(os.path.join(tools, "wa_handout.py"), os.path.join(o, "id_list_email.txt"), os.path.join(o, "census.json"),
             os.path.join(d, "synth.py"), os.path.join(o, "wa_handout.txt"), "07.09.2026")
    r3 = run(os.path.join(tools, "recap_html.py"), os.path.join(o, "whatsapp.txt"), os.path.join(o, "recap_email.html"))
    open(os.path.join(o, "items.txt"), "w", encoding="utf-8").write(ITEMS)
    r4 = run(os.path.join(tk_idp, "recon.py"), "--date", "2026-09-07", "--out", os.path.join(o, "recon_t.txt"),
             "--missing", os.path.join(o, "missing_cultures.txt"), "--items", os.path.join(o, "items.txt"),
             "--state", os.path.join(o, "state_matched.json"), "--census", os.path.join(o, "census.json"),
             "--run-log", os.path.join(o, "run_log_t.txt"))
    return d, (r1, r2, r3, r4)


def read(d, f):
    p = os.path.join(d, "out", f)
    return open(p, encoding="utf-8").read() if os.path.exists(p) else None


# ======================================================================= A1 the cards and the alerts file
B, rs = toolkit_run(I, "branch")
ok("a1_renders", all(r[0] == 0 for r in rs[:3]) and "WA OK" in rs[1][1] and "RECAP HTML OK" in rs[2][1], rs)
cards = {f: read(B, f) for f in ("whatsapp.txt", "wa_handout.txt", "recap_email.html")}
ok("a1_no_culture_line_on_any_card", not any(re.search(r"!! (Culture|Test) not", t) for t in cards.values()), cards)
ok("a1_clinical_lines_stay", all("!! Conflict: Mero start" in t and "!! ID rec not applied, Piptazo" in t for t in cards.values()))
CA = read(B, "culture_alerts.txt").splitlines()
nof = [x for x in CA if x.split(" | ")[2] == "Culture not on file"]
ok("a1_alerts_all_no_cap", len(nof) == 4 and all(x.startswith("ICU4B | Bravo Tester Two | Culture not on file | ") for x in nof)
   and any("Culture not updated, no record after 5 d | Wound swab | collected 02/09 | d5" in x for x in CA)
   and any(x.startswith("999 | Zulu Nobody | Culture not on file, on no card") for x in CA)
   and not any("more (run log)" in x for x in CA) and all(len(x.split(" | ")) == 7 for x in CA), CA)
ok("a1_pipe_line_not_read_pipe_free", "? | ? | Culture not on file, line not read (neither form) | 425 Charlie Tester Three / Blood cx / 04/09 | "
   "collected ? | d? | out/missing_cultures.txt" in CA, CA)
ok("a1_run_items_verbatim_no_dedupe", [x for x in CA if " | Culture alert, run item | " in x] == [
    "? | ? | Culture alert, run item | Bravo Tester Two ICU4B: BCx 1 set (05/09), no record after 5 d | collected ? | d? | run item",
    "? | ? | Culture alert, run item | No record after 5 d, pending kept: Mike Tester Eleven 311 Wound swab (02/09) | collected ? | d? | run item",
    "? | ? | Culture alert, run item | Charlie Tester Three 425: Pleural fluid cx (03/09), no record after 5 d | collected ? | d? | run item"], CA)
# a run item file that cannot be read (a directory) never stops build: no run item lines, a WARN
G = os.path.join(W, "guard")
shutil.copytree(B, G)
_rb = os.path.join(G, "out", "run_items_build.txt")
if os.path.isfile(_rb):
    os.remove(_rb)
os.makedirs(_rb, exist_ok=True)
rg = run(os.path.join(I, "render_wa.py"), os.path.join(G, "synth.py"), os.path.join(G, "out", "census.json"),
         os.path.join(G, "out", "state_matched.json"), "2026-09-07", os.path.join(G, "out"))
ok("a1_bad_run_item_file_never_stops_build", rg[0] == 0 and "WARN culture run items not read (IsADirectoryError" in rg[1]
   and " | Culture alert, run item | " not in read(G, "culture_alerts.txt"), rg)
# recon: an out/culture_alerts.txt that is a directory is a WARN, recon goes on
os.remove(os.path.join(G, "out", "culture_alerts.txt"))
os.makedirs(os.path.join(G, "out", "culture_alerts.txt"))
rg = run(os.path.join(I, "recon.py"), "--date", "2026-09-07", "--out", os.path.join(G, "out", "recon_g.txt"),
         "--missing", os.path.join(G, "out", "missing_cultures.txt"), "--run-log", os.path.join(G, "out", "run_log_g.txt"))
ok("a2_alerts_dir_is_a_warning_for_recon", rg[0] == 0 and "RECON OK" in rg[1] and "WARN out/culture_alerts.txt is not a file" in rg[1], rg)

# ======================================================================= A2 recon
rc, o = rs[3]
J = json.load(open(os.path.join(B, "out", "recon_t.json")))
lg = read(B, "run_log_t.txt")
cl = lg.split("CULTURE ALERTS", 1)[1].split("HELD WITH GEMINI", 1)[0]
ok("a2_recon_culture_run_log_only", rc == 0 and not any(re.search(r"Possible missing culture|no record after", x["text"]) for x in J["need"])
   and len([x for x in J["routed"] if x["route"] == "cards_culture"]) == 9 and ") (9)" in cl
   and "999 Zulu Nobody" in cl and "Pleural fluid cx" in cl, (o, J, lg))
ok("a2_culture_item_with_membership_word_needs_you_as_on_main", any("discharged per the AMS export" in x["text"] for x in J["need"])
   and "discharged per the AMS export" not in cl, J["need"])
ok("a2_membership_still_needs_you", any("possibly gone: P0010" in x["text"] for x in J["need"])
   and any("Something nobody wrote a rule for" in x["text"] for x in J["need"]), J["need"])
rc, o = run(os.path.join(I, "checks_R.py"), "recon", os.path.join(B, "out", "recon_t.txt"))
ok("a2_checks_R_recon", rc == 0, o)
os.remove(os.path.join(B, "out", "cards_rendered.json"))
rc, o = run(os.path.join(I, "recon.py"), "--date", "2026-09-07", "--out", os.path.join(B, "out", "recon_n.txt"),
            "--missing", os.path.join(B, "out", "missing_cultures.txt"), "--items", os.path.join(B, "out", "items.txt"),
            "--run-log", os.path.join(B, "out", "run_log_n.txt"))
Jn = json.load(open(os.path.join(B, "out", "recon_n.json")))
ok("a2_no_cards_file_still_run_log", not any(re.search(r"Possible missing culture|no record after", x["text"]) for x in Jn["need"])
   and len([x for x in Jn["routed"] if x["route"] == "cards_culture"]) == 9, Jn)

# ======================================================================= D1 against the code before the change (pinned)
ref = pinned_tree.BEFORE_CULTURE_ALERTS
MAIN = pinned_tree.extract(_REPO, ref, os.path.join(W, "main_tree"), paths=("idp/idp", "tools"))
if MAIN:
    M, rm = toolkit_run(MAIN, "main")
    import importlib.util  # noqa: E402
    _sp = importlib.util.spec_from_file_location("recon_main", os.path.join(MAIN, "recon.py"))
    recon_main = importlib.util.module_from_spec(_sp)
    _sp.loader.exec_module(recon_main)
    ok("d1_main_renders", all(r[0] == 0 for r in rm[:4]), rm)
    files = sorted(set(os.listdir(os.path.join(M, "out"))) | set(os.listdir(os.path.join(B, "out"))))
    skip = {"recon_t.txt", "recon_t.json", "run_log_t.txt", "recon_n.txt", "recon_n.json", "run_log_n.txt", "cards_rendered.json"}
    diffs = []
    for f in files:
        if f in skip or os.path.isdir(os.path.join(B, "out", f)):
            continue
        m, b = read(M, f), read(B, f)
        if f == "wa_handout.txt" and m != b:   # the later card format (08.12.2026) taken out (main: before it)
            m, b = pinned_tree.wa_without_card_format(m, False), pinned_tree.wa_without_card_format(b)
        if f in ("whatsapp.txt", "wa_handout.txt"):
            m = "\n".join(l for l in m.split("\n") if not CULT.match(l))
        elif f == "recap_email.html":
            m = "\n".join(l for l in m.split("\n") if not re.match(r'<div style="color:#c00000">!! (Culture|Test) not', l))
        elif f == "culture_alerts.txt" and m is None:
            continue                       # new
        elif f == "cards_unmatched.txt" and b is None:
            continue                       # gone: those lines are culture alerts now
        if m != b:
            diffs.append(f)
    print("DIFF vs %s (before the culture alerts change): %d render outputs compared, %d differ beyond the culture lines"
          % (ref[:7], len(files) - len(skip), len(diffs)))
    ok("d1_render_outputs_identical_but_culture_lines", not diffs, diffs)
    removed = sum(1 for l in read(M, "whatsapp.txt").split("\n") if CULT.match(l))
    ok("d1_main_had_culture_lines", removed >= 2, removed)
    Jm = json.load(open(os.path.join(M, "out", "recon_t.json")))
    # the only routing difference: main's culture items that fell back to NEEDS YOU (card lacking the line) are in
    # the culture route now; the culture route's set is main's culture route plus those
    bkeys = {x["key"] for x in J["routed"] if x["route"] == "cards_culture"}
    ok("d1_needs_you_minus_former_culture_fallback", [(x["key"], x["text"]) for x in Jm["need"] if x["key"] not in bkeys]
       == [(x["key"], x["text"]) for x in J["need"]], (Jm["need"], J["need"]))
    # the router is main's, unchanged: every reviewer input keeps its main route
    sys.path.insert(0, I)
    import recon as recon_branch  # noqa: E402
    REVIEW = ["Register not updated since 05/12; rerun the test", "Service list not updated; rerun the tests",
              "BCx not on file, should we stop the antibiotics?", "[decision] BCx not on file, should we stop the antibiotics?",
              "[gemini] Gemini: MRSA screen not updated in the register", "Gemini register: screen not updated",
              "(late 07/12) Juliet Example 301 discharged; BCx not updated", "(late 07/12) [culture] Juliet Example 301 died",
              "[culture] the export was truncated", "[culture] Gemini queue has 3 rows", "[note] display: tests not updated",
              "[decision] Daily Cultures file not updated, which source wins?", "[gemini] Gemini register coverage not updated since 03/12",
              "Chris's rules not updated in the state", "state not updated after the restart", "AMS sheet not updated since 05/12",
              "No record after 5 d, pending kept: Mike Example One 708B BCx (20/11)", "NO RECORD AFTER 5D, Mike Example One",
              "possible missing culture   for Oscar Example", "Oscar Example: transferred; culture not updated",
              "[CULTURE] BCx not updated", "[ culture ] BCx not updated", "[Culture]BCx not updated", "culture not updated vs the ER note",
              "[culture] Oscar Example dc'd 02/12, BCx not updated", "[membership] UCx 02/12 not updated",
              "[clinical] Mike Example One 708B BCx 01/12 not updated", "Culture not updated for Alpha Tester 101, plan disputed"]
    diffr = [(x, recon_main.run_item_route(x), recon_branch.run_item_route(x)) for x in REVIEW
             if recon_main.run_item_route(x) != recon_branch.run_item_route(x)]
    ok("d1_router_unchanged_on_review_inputs", not diffr, diffr)
    ok("d1_culture_tag_on_other_text_is_a_culture_alert", recon_branch.run_item_route("[culture] the export was truncated")[0] == "cards_culture")
    main_route = {recon_main.run_item_route(l)[1]: recon_main.run_item_route(l)[0] for l in ITEMS.splitlines() if l.strip()}
    ok("d1_fallback_items_were_culture", all(main_route.get(x["text"][len("Run: "):]) == "cards_culture"
                                             if x["text"].startswith("Run: ") else x["text"].startswith("Possible missing culture")
                                             for x in Jm["need"] if x["key"] in bkeys), Jm["need"])
    ok("d1_other_routes_same", [x for x in Jm["routed"] if x["route"] != "cards_culture"]
       == [x for x in J["routed"] if x["route"] != "cards_culture"], (Jm["routed"], J["routed"]))
    ok("d1_culture_route_superset", {x["key"] for x in Jm["routed"] if x["route"] == "cards_culture"} <= bkeys, (Jm, J))
    tm, tb = read(M, "recon_t.txt"), read(B, "recon_t.txt")
    ok("d1_recon_rest_identical", tm.split("SETTLED BY THE RUN", 1)[1] == tb.split("SETTLED BY THE RUN", 1)[1], (tm, tb))
    # the whole build stage (every out/ file and the work dir), twice with the pinned code for time-stamped files
    def outputs(d):
        res = {}
        for root, dirs, fs in os.walk(d):
            dirs[:] = [x for x in dirs if x != "stage_logs"]
            for f in fs:
                res[os.path.relpath(os.path.join(root, f), d)] = open(os.path.join(root, f), "rb").read()
        return res
    resb = {}
    for who, tk in (("main1", MAIN), ("main2", MAIN), ("branch", I)):
        d = os.path.join(W, "build_%s" % who)
        shutil.copytree(STAGE, d)
        open(os.path.join(d, "out", "missing_cultures.txt"), "w", encoding="utf-8").write(MISSING)
        r = subprocess.run([PY, os.path.join(tk, "run.py"), "build", "--date", "2026-09-07", "--long-date", "07 September 2026",
                            "--work", d], capture_output=True, text=True)
        resb[who] = (r.returncode, pinned_tree.without_listed_since(pinned_tree.without_culture_alerts(outputs(d))), r.stdout + r.stderr)
    m1, m2, b = resb["main1"], resb["main2"], resb["branch"]
    noisy = {k for k in set(m1[1]) | set(m2[1]) if m1[1].get(k) != m2[1].get(k)}
    diffb = sorted(k for k in set(m1[1]) | set(b[1]) if k not in noisy and m1[1].get(k) != b[1].get(k))
    print("DIFF vs %s (build): %d files compared, %d time-stamped files left out, %d differences beyond the culture lines"
          % (ref[:7], len(set(m1[1]) - noisy), len(noisy), len(diffb)))
    ok("d1_build_identical_but_culture_lines", m1[0] == b[0] == 0 and not diffb, (m1[0], b[0], diffb, b[2][-800:]))
else:
    print(pinned_tree.skip_note(ref, "d1"))

print("CULTURE ALERTS TESTS OK")
