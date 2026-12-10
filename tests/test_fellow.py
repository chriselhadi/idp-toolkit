#!/usr/bin/env python3
"""Fellow-edited service list text as a source (06.12.2026). Fictional data only.

Usage: test_fellow.py <toolkit idp/idp dir> <workdir> [<stage dir left by test_stages.py>]
Prints "CHECK <name> OK" per check; exit 1 on the first failure; "FELLOW TESTS OK" at the end.

  F1  extract: fellow_edited (true, 1, "true") linked by pid, else by MRN; false and removed[] entries give nothing;
      a missing or empty handoff gives nothing; Plan first; text as written, ASCII, no en/em dash
  F2  CLI: out/fellow_edits.txt and .json with the label and updated_at, a counts-only PROBE line; no fellow-edited
      text: no files (stale ones removed)
  F3  check: declared = a CHANGES entry with the label as source, or a WAIVED entry whose reason contains 'fellow
      edit' (its item is not read); the synth_delta DELTA and NEW dicts, an unlabelled CHANGES entry, a waiver whose
      item matches the text but whose reason does not name the fellow edit do not count; exit 0
  F4  run.py prep on the stage: the fellow edits step, its PROBE line, the files; a patient the fellow removed in the
      service list is off the census and has no block
  F5  run.py build: a census pid whose DELTA is a plain update and CHANGES is empty is undeclared: a [note] run item;
      a pid with an empty-item 'fellow edit: ...' waiver is declared and the coverage gate still counts 1 waived
  F6  the text is kept as written: only CRLF, dash and ASCII fold (unicode minus, fractions as 1/2), whitespace trim;
      numbers, dates (dotted, ISO), labs, counters and numbered items stay
  F7  the Plan block moves as a unit (heading plus bullet or indented lines up to the next heading or blank line);
      CRLF read as one line break; only a top-level Plan heading moves
  F8  header fields (room, name, updated_at) ASCII with no en/em dash in the txt and the json
  F9  run.py prep with no service list removes yesterday's out/fellow_edits.*
  F10 linking: pid first for every census patient; MRN only for entries whose pid matches no census patient and only
      when one unlinked census patient has it; each entry used once
  D1  run.py prep and build against the code before PR 45 (commit pinned in tests/pinned_tree.py): byte-identical outputs when no service list entry is fellow edited,
      and when there is no service list; match.py unchanged
"""
import json, os, re, shutil, subprocess, sys

I, W = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
_W0 = sys.argv[2] if len(sys.argv) > 2 else ""
_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if not os.path.isabs(_W0) or os.path.abspath(_W0) in (_REPO, os.path.dirname(_REPO), "/") or os.path.abspath(_W0).startswith(_REPO + os.sep):
    sys.exit("refusing workdir %r: give an absolute path outside the repository (it is deleted first)" % _W0)
STAGE = os.path.abspath(sys.argv[3]) if len(sys.argv) > 3 else None
shutil.rmtree(W, ignore_errors=True)
os.makedirs(W)
sys.path.insert(0, I)
PY = sys.executable

import fellow_edits as FE  # noqa: E402


def ok(name, cond, detail=""):
    if not cond:
        print("CHECK %s FAILED%s" % (name, (": " + str(detail)[-2500:]) if detail else ""))
        sys.exit(1)
    print("CHECK %s OK" % name)


def run(*args, cwd=None):
    r = subprocess.run([PY] + [str(x) for x in args], capture_output=True, text=True, cwd=cwd)
    return r.returncode, r.stdout + r.stderr


def entry(pid, mrn, name, fellow, handoff=None, room="401", updated="2026-09-07T07:10:00Z"):
    e = {"room": room, "name": name, "resident": "XX", "new": False, "uc": False, "floor": "4th floor", "mrn": mrn, "pid": pid,
         "source": "run", "updated_at": updated, "fellow_edited": fellow}
    if handoff is not None:
        e["handoff"] = handoff
    return e


TEXT_A = ("Alpha line one: fever settled, cultures 05/09 pending\n"
          "Meropenem 1 g IV q8h D4 – Vanco 15mg/kg q12h stopped\n"
          "Plan: narrow to ceftriaxone 2 g OD if the culture allows, stop day 7")
TEXT_C = "Self-limiting rash\nPlan: no antibiotics\nCovid negative\nPlan: review 08/09"


def service_list(census_pids):
    """A service list for the stage census (pids and MRNs as the census has them)."""
    P = census_pids
    return {"v": 1, "list_date": "2026-09-07", "exported_at": "2026-09-07T07:30:00Z", "exported_by": "fixture",
            "last_edit_at": "2026-09-07T07:20:00Z", "list_text": "fixture list", "handoff_text": "fixture handoff",
            "patients": [entry(P["P0001"][0], P["P0001"][1], "Alpha Tester One", True, TEXT_A),
                         entry(P["P0002"][0], P["P0002"][1], "Bravo Tester Two", False, "Auto text, not edited.\nPlan: as per the run"),
                         entry("P9999", P["P0003"][1], "Charlie Tester Three", True, "Plan: follow the MRN link\nSecond line"),
                         entry(P["P0009"][0], P["P0009"][1], "Oscar Tester Fourteen", True),
                         entry(P["P0013"][0], P["P0013"][1], "Lima Tester Ten", True, TEXT_C),
                         entry("P0777", "900777", "Zulu Notoncensus", True, "Plan: nothing to read")],
            "removed": [dict(entry(P["P0004"][0], P["P0004"][1], "Golf Tester Seven", True, "Plan: removed, never read"),
                             removed_at="2026-09-07T07:15:00Z")]}


# ======================================================================= F1 extract
CEN = [{"pid": "P1", "mrn": "900101", "room": "401", "name": "Ann Example"}, {"pid": "P2", "mrn": "900102", "room": "402", "name": "Ben Example"},
       {"pid": "P3", "mrn": "900103", "room": "403", "name": "Cid Example"}, {"pid": "P4", "mrn": "", "room": "404", "name": "Dee Example"},
       {"pid": "P5", "mrn": "900105", "room": "405", "name": "Eve Example"}, {"pid": "P6", "mrn": "900106", "room": "406", "name": "Fay Example"},
       {"pid": "P7", "mrn": "900107", "room": "407", "name": "Gus Example"}, {"pid": "P8", "mrn": "900108", "room": "408", "name": "Hal Example"}]
SVC = {"patients": [entry("P1", "900101", "Ann Example", True, TEXT_A), entry("P2", "900102", "Ben Example", False, "Plan: auto"),
                    entry("PX", "0900103", "Cid Example", "true", "Plan: by MRN"), entry("P4", "", "Dee Example", True),
                    entry("P5", "900105", "Eve Example", True, "   \n  "), entry("P9", "900109", "Not Oncensus", True, "Plan: x"),
                    entry("P7", "900107", "Gus Example", 1, "Plan: one as a number"),
                    entry("P8", "900108", "Hal Example", "false", "Plan: false as text")],
       "removed": [entry("P6", "900106", "Fay Example", True, "Plan: removed")]}
blocks, n = FE.extract(SVC, CEN)
B = {b["pid"]: b for b in blocks}
ok("f1_linked", set(B) == {"P1", "P3", "P7"} and n["by_pid"] == 2 and n["by_mrn"] == 1 and n["linked"] == 3, (sorted(B), n))
ok("f1_not_edited_removed_empty", "P2" not in B and "P6" not in B and "P4" not in B and "P5" not in B and "P8" not in B
   and n["empty"] == 2 and n["removed"] == 1 and n["not_on_census"] == 1 and n["fellow"] == 6 and n["fellow_loose"] == 2, n)
ok("f1_truthiness", [FE.is_fellow(v) for v in (True, 1, "true", "True", "1", " TRUE ", False, 0, "false", "0", None, "", 2, "yes")]
   == [True] * 6 + [False] * 8)
ok("f1_plan_first", B["P1"]["lines"][0].startswith("Plan: narrow to ceftriaxone") and len(B["P1"]["lines"]) == 3
   and FE.ordered_lines(TEXT_C) == ["Plan: no antibiotics", "Covid negative", "Plan: review 08/09", "Self-limiting rash"],
   B["P1"]["lines"])
allt = " ".join(l for b in blocks for l in b["lines"])
ok("f1_text_as_written_no_dash", "\u2013" not in allt and "\u2014" not in allt and all(ord(ch) < 128 for ch in allt)
   and "Meropenem 1 g IV q8h D4 - Vanco 15mg/kg q12h stopped" in B["P1"]["lines"]
   and B["P1"]["lines"][0] == "Plan: narrow to ceftriaxone 2 g OD if the culture allows, stop day 7", B["P1"]["lines"])
ok("f1_fields", B["P1"]["updated_at"] == "2026-09-07T07:10:00Z" and B["P3"]["pid"] == "P3" and B["P3"]["mrn"] == "900103"
   and B["P1"]["room"] == "401")
ok("f1_dates_kept", "cultures 05/09 pending" in allt)
ok("f1_no_service_list", FE.extract({}, CEN)[0] == [] and FE.extract({"patients": "x"}, CEN)[0] == [])

# ======================================================================= F2 CLI
sp, cp, od = os.path.join(W, "svc.json"), os.path.join(W, "census.json"), os.path.join(W, "out")
os.makedirs(od)
json.dump(SVC, open(sp, "w")); json.dump({"patients": CEN}, open(cp, "w"))
rc, o = run(os.path.join(I, "fellow_edits.py"), sp, cp, od)
txt = open(os.path.join(od, "fellow_edits.txt"), encoding="utf-8").read()
ok("f2_files_and_label", rc == 0 and "=== P1 | 401 | Ann Example | source: Service list, fellow edited 2026-09-07T07:10:00Z" in txt
   and "=== P3 |" in txt and len(json.load(open(os.path.join(od, "fellow_edits.json")))) == 3, o + txt)
pl = [l for l in o.splitlines() if l.startswith("PROBE fellow_edits:")]
ok("f2_probe_counts_only", pl and pl[0] == ("PROBE fellow_edits: 8 service list entries, 6 fellow edited (2 marked as text or number), "
                                            "3 linked to census (2 by pid, 1 by MRN), 1 fellow edited not on census, 2 with empty text, "
                                            "1 removed entries not read; 5 lines, 3 Plan lines") and o.strip().splitlines()[-1] == pl[0]
   and not any(x in o for x in ("Example", "900101", "ceftriaxone")), o)
json.dump({"patients": [dict(q, fellow_edited=False) for q in SVC["patients"]]}, open(sp, "w"))
rc, o = run(os.path.join(I, "fellow_edits.py"), sp, cp, od)
ok("f2_none_no_files", rc == 0 and not os.path.exists(os.path.join(od, "fellow_edits.txt"))
   and not os.path.exists(os.path.join(od, "fellow_edits.json")) and "no fellow-edited text" in o, o)
rc, o = run(os.path.join(I, "fellow_edits.py"), os.path.join(W, "absent.json"), cp, od)
ok("f2_missing_service_list", rc == 0 and "0 service list entries" in o, o)

# ======================================================================= F3 check
dp = os.path.join(W, "synth_delta.py")
open(dp, "w").write("DELTA = {'P1': {'updates': ['no change']}}\nNEW = {'P6': {}}\n"
                     "CHANGES = {'P2': [{'field': 'id_plan', 'kind': 'AMENDED', 'old': 'a', 'new': 'b', "
                     "'source': 'Service list, fellow edited 2026-09-07T07:10:00Z'}], "
                     "'P4': [{'field': 'id_plan', 'kind': 'AMENDED', 'old': 'a', 'new': 'b', 'source': 'ward doc'}]}\n"
                     "WAIVED = {'P5': [{'item': 'PLAN:  keep  as is', 'reason': 'changes nothing'}], "
                     "'P7': [{'item': 'Blood culture 05/09', 'reason': 'not relevant'}], "
                     "'P8': [{'item': 'other text', 'reason': 'the Fellow edit adds nothing new'}], "
                     "'P9': [{'item': 'keep', 'reason': 'too short an item'}], "
                     "'Pa': [{'item': 'other text', 'reason': 'the fellow said so'}], "
                     "'Pb': [{'item': 'eep as is Second', 'reason': 'part of a word'}], "
                     "'Pc': [{'item': '', 'reason': 'fellow edit: nothing to change'}]}\n")
jp = os.path.join(W, "fe.json")
json.dump([{"pid": p_, "room": "40" + p_[1], "updated_at": "t", "lines": ["Plan: keep as is", "Second line"]}
           for p_ in ("P1", "P2", "P3", "P4", "P5", "P6", "P7", "P8", "P9", "Pa", "Pb", "Pc")], open(jp, "w"))
rc, o = run(os.path.join(I, "fellow_edits.py"), "check", dp, jp)
ok("f3_changes_or_fellow_edit_reason", rc == 0 and [l.split()[2] for l in o.splitlines() if l.startswith("FELLOW UNDECLARED")]
   == ["P1", "P3", "P4", "P5", "P6", "P7", "P9", "Pa", "Pb"] and "FELLOW CHECK: 9 of 12 not declared" in o, o)

# ======================================================================= F6 fold, text kept as written
F6 = {"Meropenem 1 g IV q8h D4 \u2013 Vanco 15mg/kg q12h stopped": "Meropenem 1 g IV q8h D4 - Vanco 15mg/kg q12h stopped",
      "CRP 40 \u2212 12 mg/L": "CRP 40 - 12 mg/L", "Bactrim 1\u00bd tabs, \u00bd tab nocte": "Bactrim 1 1/2 tabs, 1/2 tab nocte",
      "BCx 03.12.2026 neg, ISO 2026-12-03": "BCx 03.12.2026 neg, ISO 2026-12-03", "1. stop vanco": "1. stop vanco",
      "  2)\u00a0narrow   to cefazolin  ": "  2) narrow   to cefazolin", "Vit D 50000 IU weekly": "Vit D 50000 IU weekly",
      "day 3 of 7, D7 of 14, at 06:00": "day 3 of 7, D7 of 14, at 06:00", "\u201cquoted\u201d \u2014 ok": '"quoted" - ok',
      "\u2022 x\u00bd": "- x 1/2", "Jos\u00e9 \u00b5g": "Jose ug", "\u25aa \u00c9lodie \u25cf \u25e6 \u2023 ok": "- Elodie - - - ok",
      "drug \u4e2d end": "drug  end", "  indented   inner   spacing  ": "  indented   inner   spacing"}
g6 = {k: FE.clean_line(k) for k in F6}
ok("f6_as_written_ascii_fold", g6 == F6 and all(ord(c) < 128 for v in g6.values() for c in v), {k: v for k, v in g6.items() if v != F6[k]})
ok("f6_never_question_mark", "?" not in "".join(g6.values()) and FE.fold_ascii("\u2603\u00e9\u2022") == "e-")
ok("f6_numbered_items_kept_in_plan", FE.ordered_lines("Hx: x\nPlan:\n1. stop vanco\n2) narrow\nMicro: y") == ["Plan:", "1. stop vanco", "2) narrow", "Hx: x", "Micro: y"]
   and FE.ordered_lines("Plan:\nB: y is plain text\nLabs:\nx") == ["Plan:", "B: y is plain text", "Labs:", "x"])

# ======================================================================= F7 Plan block
T7 = "Hx: fever\nPlan:\n - stop vanco\n - narrow to ceftriaxone\nMicro: BCx 05/09 neg\n  indented note\n\nPlan: second block\n- with a bullet\nCovid: neg"
ok("f7_plan_block_unit", FE.ordered_lines(T7) == ["Plan:", " - stop vanco", " - narrow to ceftriaxone", "Plan: second block", "- with a bullet",
                                                 "Hx: fever", "Micro: BCx 05/09 neg", "  indented note", "", "Covid: neg"], FE.ordered_lines(T7))
REV = "Hx: x\nPlan:\nstop vanco today\n12.5 mg/kg ... per level\n  - re-culture\nre-image Friday\nNote:\n  - sub one\n    - sub two   \n\n\nCovid: neg\nPlan: second\nplain under second\n\nTail line"
ok("f7_plain_lines_under_plan_and_sub_bullets_kept", FE.ordered_lines(REV) == [
    "Plan:", "stop vanco today", "12.5 mg/kg ... per level", "  - re-culture", "re-image Friday", "Plan: second", "plain under second",
    "Hx: x", "Note:", "  - sub one", "    - sub two", "", "Covid: neg", "", "Tail line"], FE.ordered_lines(REV))
ok("f7_crlf_and_top_level_only", FE.ordered_lines("A\r\nPlan:\r\n - x\r\n - y\r\nMicro: z") == ["Plan:", " - x", " - y", "A", "Micro: z"]
   and FE.ordered_lines("Hx:\n- Plan: old plan inside a list\n  Plan: indented\nPlan: real\n- a")
   == ["Plan: real", "- a", "Hx:", "- Plan: old plan inside a list", "  Plan: indented"])
ok("f7_block_ends_at_blank_and_heading", FE.ordered_lines("A\nPlan: x\n  y\n\n  z\nB: w") == ["Plan: x", "  y", "A", "", "  z", "B: w"]
   and FE.ordered_lines("Plan: x\nNext line plain\n- bullet") == ["Plan: x", "Next line plain", "- bullet"])

# ======================================================================= F8 header fields
SV8 = {"patients": [entry("P1", "900101", "Ann \u2013 \u00c9xample", True, "Plan: x", room="4\u20131", updated="2026\u201309\u201307")]}
b8, _ = FE.extract(SV8, [{"pid": "P1", "mrn": "900101", "room": "", "name": ""}])
o8 = os.path.join(W, "out8"); os.makedirs(o8)
json.dump(SV8, open(os.path.join(W, "sv8.json"), "w")); json.dump({"patients": [{"pid": "P1", "mrn": "900101"}]}, open(os.path.join(W, "c8.json"), "w"))
rc, o = run(os.path.join(I, "fellow_edits.py"), os.path.join(W, "sv8.json"), os.path.join(W, "c8.json"), o8)
raw8 = open(os.path.join(o8, "fellow_edits.txt"), "rb").read() + open(os.path.join(o8, "fellow_edits.json"), "rb").read()
ok("f8_headers_ascii", b8[0]["name"] == "Ann - Example" and b8[0]["room"] == "4-1" and b8[0]["updated_at"] == "2026-09-07"
   and all(c < 128 for c in raw8), (b8, raw8[:300]))

# ======================================================================= F10 two-pass linking
CA = [{"pid": "PA", "mrn": "900301", "room": "1", "name": "A"}, {"pid": "PB", "mrn": "900301", "room": "2", "name": "B"}]
bA, nA = FE.extract({"patients": [entry("PB", "900301", "B", True, "Plan: b")]}, CA)
ok("f10_pid_first_shared_mrn", [b["pid"] for b in bA] == ["PB"] and nA["by_pid"] == 1 and nA["by_mrn"] == 0, (bA, nA))
bB, nB = FE.extract({"patients": [entry("PX", "900301", "X", True, "Plan: x")]}, CA)
ok("f10_ambiguous_mrn_links_no_one", bB == [] and nB["not_on_census"] == 1, (bB, nB))
bC, nC = FE.extract({"patients": [entry("PA", "900301", "A", True, "Plan: a"), entry("PZ", "900302", "Z", True, "Plan: z")]},
                    CA + [{"pid": "PC", "mrn": "900302", "room": "3", "name": "C"}])
ok("f10_mrn_only_for_unmatched_pids", [b["pid"] for b in bC] == ["PA", "PC"] and nC["by_pid"] == 1 and nC["by_mrn"] == 1, (bC, nC))
bD, nD = FE.extract({"patients": [entry("PA", "900301", "A", True, "Plan: a"), entry("PA", "900301", "A2", True, "Plan: dup")]}, CA)
ok("f10_entry_used_once", [b["lines"] for b in bD] == [["Plan: a"]], bD)

# ======================================================================= F4/F5 prep and build on the stage
if STAGE and os.path.isdir(STAGE):
    S = os.path.join(W, "stage")
    shutil.copytree(STAGE, S)
    cen = json.load(open(os.path.join(S, "out", "census.json"), encoding="utf-8"))["patients"]
    PIDS = {c["pid"]: (c["pid"], c.get("mrn") or "") for c in cen}
    json.dump(service_list(PIDS), open(os.path.join(S, "in", "service_list.json"), "w", encoding="utf-8"))
    rc, o = run(os.path.join(I, "run.py"), "prep", "--date", "2026-09-07", "--work", S)
    ok("f4_prep_ok", rc == 0 and "STAGE OK: prep 2026-09-07" in o, o)
    fl = next((l for l in o.splitlines() if l.strip().startswith("fellow edits:")), "")
    ok("f4_probe_line", "PROBE fellow_edits: 6 service list entries, 5 fellow edited (0 marked as text or number), 3 linked to census (2 by pid, 1 by MRN)" in fl
       and "1 with empty text" in fl and "1 removed entries not read" in fl, o)
    cen2 = {c["pid"] for c in json.load(open(os.path.join(S, "out", "census.json"), encoding="utf-8"))["patients"]}
    fe = json.load(open(os.path.join(S, "out", "fellow_edits.json"), encoding="utf-8"))
    ok("f4_blocks", [b["pid"] for b in fe] == [p for p in [c["pid"] for c in cen] if p in ("P0001", "P0003", "P0013")]
       and "P0004" not in cen2 and all(b["pid"] in cen2 for b in fe), ([b["pid"] for b in fe], sorted(cen2)))
    ft = open(os.path.join(S, "out", "fellow_edits.txt"), encoding="utf-8").read()
    ok("f4_text_clean", "Meropenem 1 g IV q8h D4 - Vanco 15mg/kg q12h stopped" in ft and "source: Service list, fellow edited 2026-09-07T07:10:00Z" in ft
       and "Auto text" not in ft and "removed, never read" not in ft and all(ord(ch) < 128 for ch in ft), ft)
    # F5: build on a fresh stage copy (its synth_delta.py matches its base) with today's fellow edits file; the stage
    # delta names every census pid, so one undeclared pid is added to the file
    S5 = os.path.join(W, "stage_build")
    shutil.copytree(STAGE, S5)
    sd5 = open(os.path.join(S5, "synth_delta.py"), encoding="utf-8").read()
    ok("f5_fixture_shape", "'P0002'" in sd5 and "CHANGES = {}" in sd5 and "WAIVED = {'P0001': [" in sd5)
    open(os.path.join(S5, "synth_delta.py"), "w", encoding="utf-8").write(sd5.replace(
        "WAIVED = {'P0001': [", "WAIVED = {'P0001': [{'item': '', 'reason': 'fellow edit: no change to the plan'}, ", 1))
    fe5 = [{"pid": "P0001", "room": "708B", "name": "x", "updated_at": "2026-09-07T07:10:00Z",
            "lines": ["Plan: x", "no change to the plan"]},
           {"pid": "P0002", "room": "ICU4B", "name": "y", "updated_at": "2026-09-07T07:12:00Z", "lines": ["Plan: y"]}]
    json.dump(fe5, open(os.path.join(S5, "out", "fellow_edits.json"), "w", encoding="utf-8"))
    rc, o = run(os.path.join(I, "run.py"), "build", "--date", "2026-09-07", "--long-date", "07 September 2026", "--work", S5)
    rp = os.path.join(S5, "out", "run_items_build.txt")
    ri = open(rp, encoding="utf-8").read() if os.path.exists(rp) else ""
    ok("f5_build_warns_not_gates", rc == 0 and "STAGE OK: build 2026-09-07" in o and "FELLOW CHECK: 1 of 2 not declared" in o
       and "1 waived" in o
       and "[note] P0002 ICU4B: fellow-edited service list text (Service list, fellow edited 2026-09-07T07:12:00Z) has no CHANGES "
           "entry with that source and no WAIVED entry" in ri and "P0001" not in ri.split("fellow-edited")[0], o[-1500:] + ri)

    # F9: no service list today: yesterday's files go, through run.py prep
    S9 = os.path.join(W, "stage_stale")
    shutil.copytree(STAGE, S9)
    for f in ("fellow_edits.txt", "fellow_edits.json"):
        open(os.path.join(S9, "out", f), "w").write("stale")
    rc, o = run(os.path.join(I, "run.py"), "prep", "--date", "2026-09-07", "--work", S9)
    ok("f9_stale_removed", rc == 0 and not os.path.exists(os.path.join(S9, "out", "fellow_edits.txt"))
       and not os.path.exists(os.path.join(S9, "out", "fellow_edits.json"))
       and "no in/service_list.json: stale out/fellow_edits.txt, out/fellow_edits.json removed" in o, o[-800:])

    # ======================================================================= D1 differential against main
    def main_toolkit():
        """The whole tree (idp/idp and tools/) before PR 45, pinned in tests/pinned_tree.py, in W/main_tree, or
        (None, ref) when that commit is not in the checkout."""
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import pinned_tree
        ref = pinned_tree.BEFORE_FELLOW
        return pinned_tree.extract(_REPO, ref, os.path.join(W, "main_tree"), paths=()), ref

    def outputs(d):
        res = {}
        for root, dirs, files in os.walk(d):
            dirs[:] = [x for x in dirs if x != "stage_logs"]
            for f in files:
                res[os.path.relpath(os.path.join(root, f), d)] = open(os.path.join(root, f), "rb").read()
        return res

    MAIN, ref = main_toolkit()
    import pinned_tree   # noqa: E402  (main_toolkit put tests/ on sys.path)
    if MAIN:
        # PR 45 left match.py as it was (its merge commit against the pinned one; a later change, listed_since
        # 10.12.2026, edits match.py and is taken out of the outputs below by pinned_tree.without_listed_since)
        mm = subprocess.run(["git", "-C", _REPO, "diff", "--quiet", ref, pinned_tree.PR45_MERGE, "--", "idp/idp/match.py"]).returncode
        ok("d1_match_py_unchanged", mm == 0 or not pinned_tree.available(_REPO, pinned_tree.PR45_MERGE))
        res, variants = {}, {"no_fellow": lambda d: json.dump(dict(service_list(PIDS), patients=[dict(q, fellow_edited=False)
                                                                                                 for q in service_list(PIDS)["patients"]]),
                                                               open(os.path.join(d, "in", "service_list.json"), "w")),
                             "no_service_list": lambda d: os.path.exists(os.path.join(d, "in", "service_list.json"))
                             and os.remove(os.path.join(d, "in", "service_list.json"))}
        for v, setup in variants.items():
            for who, tk in (("main1", MAIN), ("main2", MAIN), ("branch", I)):
                d = os.path.join(W, "diff_%s_%s" % (v, who))
                shutil.copytree(STAGE, d)
                setup(d)
                r = subprocess.run([PY, os.path.join(tk, "run.py"), "prep", "--date", "2026-09-07", "--work", d], capture_output=True, text=True)
                res[(v, who)] = (r.returncode, pinned_tree.without_listed_since(outputs(d)))   # listed_since (10.12.2026) out
        bad = []
        for v in variants:
            m1, m2, b = res[(v, "main1")], res[(v, "main2")], res[(v, "branch")]
            noisy = {k for k in set(m1[1]) | set(m2[1]) if m1[1].get(k) != m2[1].get(k)}  # differ between two main runs (times)
            diff = sorted(k for k in set(m1[1]) | set(b[1]) if k not in noisy and m1[1].get(k) != b[1].get(k))
            if m1[0] != b[0] or diff:
                bad.append((v, m1[0], b[0], diff))
            print("DIFF vs %s (%s): %d files compared, %d time-stamped files left out, %d differences"
                  % (ref, v, len(set(m1[1]) - noisy), len(noisy), len(diff)))
        ok("d1_prep_byte_identical_vs_main", not bad, bad)
        # build: the stage as test_stages left it (no fellow-edits file), main against the branch
        resb = {}
        for who, tk in (("main1", MAIN), ("main2", MAIN), ("branch", I)):
            d = os.path.join(W, "diffb_%s" % who)
            shutil.copytree(STAGE, d)
            r = subprocess.run([PY, os.path.join(tk, "run.py"), "build", "--date", "2026-09-07", "--long-date", "07 September 2026",
                                "--work", d], capture_output=True, text=True)
            resb[who] = (r.returncode, outputs(d))
        import pinned_tree   # the later culture alerts change (07.12.2026) taken out of both sides
        resb = {w: (rc_, pinned_tree.without_listed_since(pinned_tree.without_culture_alerts(o_))) for w, (rc_, o_) in resb.items()}
        m1, m2, b = resb["main1"], resb["main2"], resb["branch"]
        noisy = {k for k in set(m1[1]) | set(m2[1]) if m1[1].get(k) != m2[1].get(k)}
        diffb = sorted(k for k in set(m1[1]) | set(b[1]) if k not in noisy and m1[1].get(k) != b[1].get(k))
        print("DIFF vs %s (build): %d files compared, %d time-stamped files left out, %d differences"
              % (ref, len(set(m1[1]) - noisy), len(noisy), len(diffb)))
        ok("d1_build_byte_identical_vs_main", m1[0] == b[0] == 0 and not diffb, (m1[0], b[0], diffb))
    else:
        import pinned_tree
        print(pinned_tree.skip_note(ref, "d1"))
else:
    print("SKIP f4/f5/d1: no stage dir given (tests/run_e2e.sh passes it)")

print("FELLOW TESTS OK")
