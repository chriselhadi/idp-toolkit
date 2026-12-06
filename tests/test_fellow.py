#!/usr/bin/env python3
"""Fellow-edited service list text as a source (06.12.2026). Fictional data only.

Usage: test_fellow.py <toolkit idp/idp dir> <workdir> [<stage dir left by test_stages.py>]
Prints "CHECK <name> OK" per check; exit 1 on the first failure; "FELLOW TESTS OK" at the end.

  F1  extract: fellow_edited true linked by pid, else by MRN; fellow_edited false and removed[] entries give nothing;
      a missing or empty handoff gives nothing; Plan lines first; no dose, no en/em dash, ASCII
  F2  CLI: out/fellow_edits.txt and .json with the label and updated_at, a counts-only PROBE line; no fellow-edited
      text: no files (stale ones removed)
  F3  check: pids with fellow-edited text in none of DELTA, NEW, CHANGES, WAIVED; always exit 0
  F4  run.py prep on the stage: the fellow edits step, its PROBE line, the files; a patient the fellow removed in the
      service list is off the census and has no block
  F5  run.py build: an undeclared fellow-edited pid becomes a [note] run item; the build still passes
  D1  run.py prep against main's code: byte-identical outputs when no service list entry is fellow edited, and
      when there is no service list; match.py unchanged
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
from common import find_doses  # noqa: E402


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
       {"pid": "P5", "mrn": "900105", "room": "405", "name": "Eve Example"}, {"pid": "P6", "mrn": "900106", "room": "406", "name": "Fay Example"}]
SVC = {"patients": [entry("P1", "900101", "Ann Example", True, TEXT_A), entry("P2", "900102", "Ben Example", False, "Plan: auto"),
                    entry("PX", "0900103", "Cid Example", True, "Plan: by MRN"), entry("P4", "", "Dee Example", True),
                    entry("P5", "900105", "Eve Example", True, "   \n  "), entry("P9", "900109", "Not Oncensus", True, "Plan: x")],
       "removed": [entry("P6", "900106", "Fay Example", True, "Plan: removed")]}
blocks, n = FE.extract(SVC, CEN)
B = {b["pid"]: b for b in blocks}
ok("f1_linked", set(B) == {"P1", "P3"} and n["by_pid"] == 1 and n["by_mrn"] == 1 and n["linked"] == 2, (sorted(B), n))
ok("f1_not_edited_removed_empty", "P2" not in B and "P6" not in B and "P4" not in B and "P5" not in B and n["empty"] == 2
   and n["removed"] == 1 and n["not_on_census"] == 1 and n["fellow"] == 5, n)
ok("f1_plan_first", B["P1"]["lines"][0].startswith("Plan: narrow to ceftriaxone") and len(B["P1"]["lines"]) == 3
   and FE.ordered_lines(TEXT_C) == ["Plan: no antibiotics", "Plan: review 08/09", "Self-limiting rash", "Covid negative"],
   B["P1"]["lines"])
allt = " ".join(l for b in blocks for l in b["lines"])
ok("f1_no_dose_no_dash", not find_doses(allt) and not re.search(r"\d\s?(?:g|mg)\b|\d\s?mg/kg", allt) and "–" not in allt
   and "—" not in allt and all(ord(ch) < 128 for ch in allt)
   and "Meropenem IV q8h D4 - Vanco q12h stopped" in B["P1"]["lines"], B["P1"]["lines"])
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
   and "=== P3 |" in txt and len(json.load(open(os.path.join(od, "fellow_edits.json")))) == 2, o + txt)
pl = [l for l in o.splitlines() if l.startswith("PROBE fellow_edits:")]
ok("f2_probe_counts_only", pl and pl[0] == ("PROBE fellow_edits: 6 service list entries, 5 fellow edited, 2 linked to census (1 by pid, "
                                            "1 by MRN), 1 fellow edited not on census, 2 with empty text, 1 removed entries not read; "
                                            "4 lines, 2 Plan lines") and o.strip().splitlines()[-1] == pl[0]
   and not any(x in o for x in ("Example", "900101", "ceftriaxone")), o)
json.dump({"patients": [dict(q, fellow_edited=False) for q in SVC["patients"]]}, open(sp, "w"))
rc, o = run(os.path.join(I, "fellow_edits.py"), sp, cp, od)
ok("f2_none_no_files", rc == 0 and not os.path.exists(os.path.join(od, "fellow_edits.txt"))
   and not os.path.exists(os.path.join(od, "fellow_edits.json")) and "no fellow-edited text" in o, o)
rc, o = run(os.path.join(I, "fellow_edits.py"), os.path.join(W, "absent.json"), cp, od)
ok("f2_missing_service_list", rc == 0 and "0 service list entries" in o, o)

# ======================================================================= F3 check
dp = os.path.join(W, "synth_delta.py")
open(dp, "w").write("DELTA = {'P1': {'updates': ['x']}}\nNEW = {}\nCHANGES = {'P2': []}\nWAIVED = {}\n")
jp = os.path.join(W, "fe.json")
json.dump([{"pid": "P1", "room": "401", "updated_at": "t"}, {"pid": "P2", "room": "402", "updated_at": "t"},
           {"pid": "P3", "room": "403", "updated_at": "t"}], open(jp, "w"))
rc, o = run(os.path.join(I, "fellow_edits.py"), "check", dp, jp)
ok("f3_undeclared", rc == 0 and [l.split()[2] for l in o.splitlines() if l.startswith("FELLOW UNDECLARED")] == ["P3"]
   and "FELLOW CHECK: 1 of 3 not declared" in o, o)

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
    ok("f4_probe_line", "PROBE fellow_edits: 6 service list entries, 5 fellow edited, 3 linked to census (2 by pid, 1 by MRN)" in fl
       and "1 with empty text" in fl and "1 removed entries not read" in fl, o)
    cen2 = {c["pid"] for c in json.load(open(os.path.join(S, "out", "census.json"), encoding="utf-8"))["patients"]}
    fe = json.load(open(os.path.join(S, "out", "fellow_edits.json"), encoding="utf-8"))
    ok("f4_blocks", [b["pid"] for b in fe] == [p for p in [c["pid"] for c in cen] if p in ("P0001", "P0003", "P0013")]
       and "P0004" not in cen2 and all(b["pid"] in cen2 for b in fe), ([b["pid"] for b in fe], sorted(cen2)))
    ft = open(os.path.join(S, "out", "fellow_edits.txt"), encoding="utf-8").read()
    ok("f4_text_clean", not find_doses(ft) and "source: Service list, fellow edited 2026-09-07T07:10:00Z" in ft
       and "Auto text" not in ft and "removed, never read" not in ft and all(ord(ch) < 128 for ch in ft), ft)
    # F5: build on a fresh stage copy (its synth_delta.py matches its base) with today's fellow edits file; the stage
    # delta names every census pid, so one undeclared pid is added to the file
    S5 = os.path.join(W, "stage_build")
    shutil.copytree(STAGE, S5)
    fe.append({"pid": "P0042", "room": "499", "name": "Undeclared Example", "updated_at": "2026-09-07T07:12:00Z", "lines": ["Plan: x"]})
    json.dump(fe, open(os.path.join(S5, "out", "fellow_edits.json"), "w", encoding="utf-8"))
    rc, o = run(os.path.join(I, "run.py"), "build", "--date", "2026-09-07", "--long-date", "07 September 2026", "--work", S5)
    rp = os.path.join(S5, "out", "run_items_build.txt")
    ri = open(rp, encoding="utf-8").read() if os.path.exists(rp) else ""
    ok("f5_build_warns_not_gates", rc == 0 and "STAGE OK: build 2026-09-07" in o and "FELLOW CHECK: 1 of 4 not declared" in o
       and "[note] P0042 499: fellow-edited service list text (Service list, fellow edited 2026-09-07T07:12:00Z) is in none of "
           "DELTA, NEW, CHANGES, WAIVED" in ri, o[-1500:] + ri)

    # ======================================================================= D1 differential against main
    def main_toolkit():
        for ref in ("main", "origin/main"):
            r = subprocess.run(["git", "-C", _REPO, "ls-tree", "--name-only", ref, "idp/idp/"], capture_output=True, text=True)
            if r.returncode == 0 and r.stdout.strip():
                d = os.path.join(W, "main_idp")
                os.makedirs(d, exist_ok=True)
                for f in r.stdout.split():
                    if f.endswith(".py"):
                        open(os.path.join(d, os.path.basename(f)), "wb").write(
                            subprocess.run(["git", "-C", _REPO, "show", "%s:%s" % (ref, f)], capture_output=True).stdout)
                return d, ref
        return None, None

    def outputs(d):
        res = {}
        for root, dirs, files in os.walk(d):
            dirs[:] = [x for x in dirs if x != "stage_logs"]
            for f in files:
                res[os.path.relpath(os.path.join(root, f), d)] = open(os.path.join(root, f), "rb").read()
        return res

    MAIN, ref = main_toolkit()
    if MAIN:
        mm = subprocess.run(["git", "-C", _REPO, "diff", "--quiet", ref, "--", "idp/idp/match.py"]).returncode
        ok("d1_match_py_unchanged", mm == 0)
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
                res[(v, who)] = (r.returncode, outputs(d))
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
    else:
        print("SKIP d1: no main ref")
else:
    print("SKIP f4/f5/d1: no stage dir given (tests/run_e2e.sh passes it)")

print("FELLOW TESTS OK")
