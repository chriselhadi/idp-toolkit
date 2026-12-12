#!/usr/bin/env python3
"""Toolkit fixes of 12.12.2026. Invented names and numbers only; a dose string is built at run time.

Usage: test_fixes_1212.py <toolkit idp/idp dir> <workdir> <stage dir of test_stages.py>
Prints "CHECK <name> OK" per check; exit 1 on the first failure; "FIXES 1212 TESTS OK" at the end.

  A1-A3  match.text_age reads the handoff age forms ('71-yo M', '83 yo', 'n y/o', 'n yrs', 'nyo', 'n-year-old', '75F');
         a number in a drug duration ('4 m of fluco', 'x6 weeks', 'for 6 M') is never an age; an age in days, weeks or
         months ('3 m/o', '10 d/o', '2 w/o', '28-day-old', '28d M') is no year count (None); ward_lookup links the
         '71-yo M ... 4 m of fluco' row to a patient aged 71 (before: age 4, kept apart)
  B1-B4  parse_as keeps the AS list's age unit column (Day/Month/Year): '28' with 'D' reads '28d' ('3w', '5mo'), a paeds
         age; 'Y' or no unit leaves the age exactly as before (no new key); downstream: age_int None, census age None
         with as_age '28d', the AMS Age cell '28d', the Feed Age '28d'
  C1-C6  first-name variants: first_name_variant (same surname, a vowel swap or one letter); Registry.find links only in
         the same known room with no MRN, age or sex against it; match.py: a Cs ID handoff row under the other spelling
         links to the census patient (no off-list duplicate, no orphan, the spelling kept as an alias, the name the
         service list's); the two-spelling roster case (yesterday one spelling, today the service list's: one record,
         shown in the service list's spelling); two roster lines in two spellings stay two records; another room, an
         age a decade off or another MRN never link
  D1-D3  room '?': id_list writes it UNKNOWN under 'Room unknown:' in the workaround's exact line format, checks_R idlist
         passes, run.py build on a stage with two unknown-room patients ends STAGE OK with no census_wa.json, and the
         WhatsApp Handout carries both cards under their UNKNOWN lines
  E1-E2  recover.py reads subagent transcripts (projects/*/*/subagents/*.jsonl) the same way, --list names every
         transcript with its result count (no content), --root keeps it to one tree
  G1-G3  run.py sendcheck: CRLF, &#39; / &#x27;, a no-break space and interior spaces collapsed by the readback compare
         EQ_mod_transport (SENDCHECK OK); a changed word, a changed number, &amp; for &, an added space, a collapsed
         indentation still DIFF (SENDCHECK FAIL)
  X1     against the code before these fixes (commit pinned in tests/pinned_tree.py): run.py prep and build on the stage
         give byte-identical files (the stage holds none of the cases above)
"""
import json, os, re, shutil, subprocess, sys

I, W, STAGE = [os.path.abspath(x) for x in sys.argv[1:4]]
_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if os.path.abspath(W) in (_REPO, os.path.dirname(_REPO), "/") or os.path.abspath(W).startswith(_REPO + os.sep):
    sys.exit("refusing workdir %r: give an absolute path outside the repository (it is deleted first)" % W)
shutil.rmtree(W, ignore_errors=True)
os.makedirs(W)
PY = sys.executable
TOOLS = os.path.join(os.path.dirname(os.path.dirname(I)), "tools")
sys.path.insert(0, I)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import match  # noqa: E402
import parse_as  # noqa: E402
import ams_blocks  # noqa: E402
import ams_rows as AR  # noqa: E402
import idp11  # noqa: E402
import run as runmod  # noqa: E402
import pinned_tree  # noqa: E402


FAILED = []


def ok(name, cond, detail=""):
    """FIXES_ALL=1 lists every failure (e.g. run against the code before the fixes) instead of stopping at the first."""
    if not cond:
        print("CHECK %s FAILED%s" % (name, (": " + str(detail)[-2500:]) if detail else ""))
        if not os.environ.get("FIXES_ALL"):
            sys.exit(1)
        FAILED.append(name)
        return
    print("CHECK %s OK" % name)


def J(p, o=None):
    if o is None:
        return json.load(open(p, encoding="utf-8"))
    json.dump(o, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


# ======================================================================= A text_age
TA = match.text_age
YEARS = {"71-yo M, 4 m of fluco then stopped": 71, "83-yo F": 83, "83 yo": 83, "64 y/o F": 64, "58 yrs": 58, "81yo": 81,
         "72-year-old man": 72, "69 years old": 69, "75F, DM2": 75, "40 Yo": 40, "80 yo man": 80, "x6 weeks of mero, 66M": 66}
ok("a1_handoff_year_forms", {t: TA(t) for t in YEARS} == YEARS, {t: TA(t) for t in YEARS})
NONE = ["4 m of fluco", "on fluco x6 weeks", "for 6 M", "x 6 M", "3 m/o", "10 d/o", "2 w/o", "28-day-old", "5 months old",
        "28d M, sepsis", "3mo F", "OTHER: Age at admission: 0 yo", "bed 4 m"]
ok("a2_durations_and_infants_never_years", [t for t in NONE if TA(t) is not None] == [], {t: TA(t) for t in NONE})
ok("a2_infant_units_read", [getattr(match, "text_age_unit", lambda t: None)(t) for t in ("3 m/o", "10 d/o", "2 w/o", "28-day-old", "28d M", "3mo F")]
   == [(3, "m"), (10, "d"), (2, "w"), (28, "d"), (28, "d"), (3, "m")])
ROW = {"doc": "floors", "section": "", "room": "512", "name": "Kilo Sample", "doa": None, "mrn": None,
       "text": "HDR: Kilo Sample 71-yo M, CAP, 4 m of fluco for candida (stopped)", "cells": {}, "dated_lines": []}
ok("a3_row_links_by_its_real_age", match.ward_lookup([ROW], "Kilo Sample", age=71) == [ROW]
   and match.ward_lookup([ROW], "Kilo Sample", age=40) == [], match.text_age(ROW["text"]))

# ======================================================================= B AS list age unit
HDR = ["MRN", "Ordering Physician Name", "Patient Name", "Age/(Day-Month-Year)", "Day/Month/Year", "Patient Weight",
       "Patient Weight Unit", "Bed", "Description of Order", "Order Duration", "Order Duration Unit", "Valid From Date",
       "Valid To Date", "Creatinine clearance", "Admission Date", "Template Name", "Template ID", "Order Number"]
cols = parse_as.map_header(HDR)
ok("b1_unit_column_mapped", cols.get("age") == 3 and cols.get("age_unit") == 4, cols)
DESC = "MERONEM 1 g INJ, I-VENOUS, %d MG (MEROPENEM), Q8H" % (500 * 2)


def as_row(mrn, name, age, unit):
    return [mrn, "Dr Test", name, age, unit, "3", "KG", "B512", DESC, "48", "H", "06/09/2026", "", "", "04/09/2026", "", "", "1"]


rows = parse_as.table_rows([HDR, as_row("900301", "BABY TESTNEST ONE", "28", "D"), as_row("900302", "BABY TESTNEST TWO", "3", "W"),
                            as_row("900303", "INFANT TESTNEST", "5", "M"), as_row("900304", "ADULT TESTNEST", "70", "Y"),
                            as_row("900305", "ADULT NOUNIT", "66", "")])
pats = {p["mrn"]: p for p in parse_as.build_patients(rows)}
ok("b2_sub_year_ages_keep_their_unit", [pats[m]["age"] for m in ("900301", "900302", "900303")] == ["28d", "3w", "5mo"]
   and all(pats[m]["age_unit"] in "DWM" and "paeds age" in pats[m]["flags"] for m in ("900301", "900302", "900303")),
   [(pats[m]["age"], pats[m].get("age_unit"), pats[m]["flags"]) for m in pats])
ok("b3_adult_ages_unchanged", pats["900304"]["age"] == "70" and pats["900305"]["age"] == "66"
   and "age_unit" not in pats["900304"] and "age_unit" not in pats["900305"]
   and "paeds age" not in pats["900304"]["flags"], (pats["900304"], pats["900305"]))
cen = {"P1": {"pid": "P1", "mrn": "900301", "as_age": "28d", "as_age_mrn": "900301"}}
reg = match.Registry({"patients": {"P1": {"name": "Baby Testnest One", "mrn": "900301", "synth": {}}}})
match.age_from_as(cen, reg, {"patients": [pats["900301"]]})
blk = AR.Block([[""] * AR.COLS], [[None] * AR.COLS], None)
ams_blocks.prefill(blk, cen["P1"])
ok("b4_downstream_renders_the_unit", match.age_int("28d") is None and cen["P1"]["age"] is None and cen["P1"]["as_age"] == "28d"
   and blk.cells[0][AR.C_AGE - 1] == "28d" and idp11.feed_age(cen["P1"], "") == "28d"
   and idp11.feed_age({"age": 70, "age_source": "AS list (MRN)", "as_age": "70"}, "71") == "70",
   (cen["P1"], blk.cells[0][AR.C_AGE - 1]))

# ======================================================================= C first-name variants
FV = getattr(match, "first_name_variant", lambda a, b: None)
ok("c1_variant_predicate", FV("Zoua Testwell", "Zoaa Testwell") and FV("Mohamad Testwell", "Mohammad Testwell")
   and FV("Zoua Mid Testwell", "Zoaa Mid Testwell") and not FV("Omar Testwell", "Amar Testwell")
   and not FV("Zoua Testwell", "Zoua Testwel") and not FV("Zoua", "Zoaa") and not FV("Zoua Testwell", "Zoua Testwell")
   and not FV("Zoua Testwell", "Zoaa Other") and not FV("Zoua Mid Testwell", "Zoaa Testwell"))


class _Reg(match.Registry):
    def find(self, *a, **kw):   # the code before the fixes has no room or taken arguments: a failed check, not a crash
        try:
            return match.Registry.find(self, *a, **kw)
        except TypeError:
            return "no room argument", None


def rg(**kw):
    rec = {"name": "Zoua Testwell", "aliases": [], "mrn": "", "synth": {"_room": "512", "one_liner": ""}}
    rec.update(kw)
    return _Reg({"patients": {"P0004": rec}, "next_pid": 50})


ok("c2_same_room_links", rg().find("Zoaa Testwell", room="512") == ("P0004", "variant"))
ok("c2_no_room_or_other_room_never", rg().find("Zoaa Testwell") == (None, None) and rg().find("Zoaa Testwell", room="514") == (None, None)
   and rg(synth={}).find("Zoaa Testwell", room="512") == (None, None) and rg().find("Zoaa Testwell", room="?") == (None, None))
ok("c2_mrn_age_sex_against_never", rg(mrn="800004").find("Zoaa Testwell", "800099", room="512") == (None, None)
   and rg(synth={"_room": "512", "one_liner": "70F, HTN"}).find("Zoaa Testwell", None, "40", room="512") == (None, None)
   and rg(synth={"_room": "512", "one_liner": "70F, HTN"}).find("Zoaa Testwell", None, "70", "M", room="512") == (None, None)
   and rg(synth={"_room": "512", "one_liner": "70F, HTN"}).find("Zoaa Testwell", None, "70", "F", room="512") == ("P0004", "variant"))
two = _Reg({"patients": {"P0004": {"name": "Zoua Testwell", "aliases": [], "synth": {"_room": "512"}},
                                   "P0005": {"name": "Zoui Testwell", "aliases": [], "synth": {"_room": "512"}}}})
ok("c2_two_fits_none", two.find("Zoaa Testwell", room="512") == (None, None) and any("fits" in f for f in two.flags), two.flags)
ok("c2_taken_never", rg().find("Zoaa Testwell", room="512", taken={"P0004"}) == (None, None))

D0 = "2026-09-10"


def rec(name, mrn="", room="512", ol="70F, CAP"):
    return {"name": name, "aliases": [], "mrn": mrn, "first_seen": "2026-08-20", "last_seen": "2026-09-09", "active": True,
            "archived": None, "archived_reason": "", "abx_history": [], "pendings_state": [],
            "synth": {"_room": room, "_group": "5th floor", "_fellow": "CH", "_tags": [], "one_liner": ol}}


def ward(name, room, text, consult=True, mrn=None):
    return {"doc": "floors", "section": "", "room": room, "name": name, "doa": None, "cells": {"SYNTHESIS": text},
            "text": "SYNTHESIS: " + text, "dated_lines": [], "id_consult": consult, "uc_id": False, "consults": [], "active": [], "mrn": mrn}


KEEP = {"P0001": rec("Alpha Keeper", "900001", "501", "60M")}
KEEP_ROW = ward("Alpha Keeper", "501", "(10/09) ok", consult=False)


def run_match(tag, patients, roster, wards):
    d = os.path.join(W, tag)
    os.makedirs(d)
    J(os.path.join(d, "state.json"), {"version": 2, "date": "2026-09-09", "next_pid": 40, "observations": [], "roster_last": None,
                                      "patients": dict(KEEP, **patients)})
    J(os.path.join(d, "wards.json"), [KEEP_ROW] + wards)
    open(os.path.join(d, "roster.txt"), "w").write("501 Alpha Keeper CH\n" + roster)
    r = subprocess.run([PY, os.path.join(I, "match.py"), os.path.join(d, "state.json"), "MISSING", os.path.join(d, "wards.json"),
                        "MISSING", os.path.join(d, "o"), "--date", "10.09.2026", "--roster", os.path.join(d, "roster.txt"),
                        "--allow-orphans"], capture_output=True, text=True)
    ok("c_runs_" + tag, r.returncode == 0, r.stdout + r.stderr)
    o = os.path.join(d, "o")
    c = J(os.path.join(o, "census.json"))
    return {"census": {p["pid"]: p for p in c["patients"]}, "offlist": c.get("cs_id_offlist") or [],
            "state": J(os.path.join(o, "state_matched.json"))["patients"], "flags": open(os.path.join(o, "flags.txt")).read()}


# C3: the service list spelling on the census, the other spelling on a fresh Cs ID handoff row in the same room
o = run_match("c3", {"P0004": rec("Zoua Testwell")}, "512 Zoua Testwell CH\n", [ward("Zoaa Testwell", "512", "(10/09) 70F, CAP, ID consulted")])
p4 = o["census"].get("P0004") or {}
ok("c3_handoff_spelling_links_no_duplicate", sorted(o["state"]) == ["P0001", "P0004"] and not o["offlist"] and p4.get("orphan") is False
   and p4.get("name") == "Zoua Testwell" and o["state"]["P0004"]["name"] == "Zoua Testwell"
   and "Zoaa Testwell" in o["state"]["P0004"]["aliases"] and "name variant" in o["flags"],
   (sorted(o["state"]), o["offlist"], p4.get("orphan"), o["state"].get("P0004", {}).get("aliases"), o["flags"][-600:]))
# C4: the two-spelling roster case: yesterday's record in one spelling, today's service list in the other (same room)
o = run_match("c4", {"P0004": rec("Zoaa Testwell")}, "512 Zoua Testwell CH\n", [ward("Zoaa Testwell", "512", "(10/09) 70F, CAP", consult=False)])
ok("c4_two_spellings_one_record_service_list_name", sorted(o["state"]) == ["P0001", "P0004"]
   and o["census"]["P0004"]["name"] == "Zoua Testwell" and o["state"]["P0004"]["name"] == "Zoua Testwell"
   and o["state"]["P0004"]["aliases"] == ["Zoaa Testwell"] and o["census"]["P0004"]["orphan"] is False,
   (sorted(o["state"]), o["state"].get("P0004"), o["flags"][-600:]))
# C5: two roster lines in the two spellings stay two records (another room; the same room: never onto a taken record)
o = run_match("c5", {}, "512 Zoua Testwell CH\n514 Zoaa Testwell CH\n", [])
o2 = run_match("c5_same_room", {}, "512 Zoua Testwell CH\n512 Zoaa Testwell CH\n", [])
ok("c5_two_lines_two_records", len(o["census"]) == 3 and len(o2["census"]) == 3
   and {p["name"] for p in o2["census"].values()} >= {"Zoua Testwell", "Zoaa Testwell"}, (o["census"], o2["census"]))
# C6: another room, an age a decade off, two different MRNs: kept apart (main's outcome: an off-list record)
o = run_match("c6_room", {"P0004": rec("Zoua Testwell")}, "512 Zoua Testwell CH\n", [ward("Zoaa Testwell", "514", "(10/09) 70F, ID consulted")])
oa = run_match("c6_age", {"P0004": rec("Zoua Testwell")}, "512 Zoua Testwell CH\n", [ward("Zoaa Testwell", "512", "(10/09) 31-yo F, ID consulted")])
om = run_match("c6_mrn", {"P0004": rec("Zoua Testwell", "800004")}, "512 Zoua Testwell CH\n",
               [ward("Zoaa Testwell", "512", "(10/09) 70F, ID consulted", mrn="800099")])
ok("c6_contradictions_never_link", all(x["census"]["P0004"]["orphan"] and x["offlist"] and "Zoaa Testwell" not in x["state"]["P0004"]["aliases"]
                                       for x in (o, oa, om)), [(x["census"]["P0004"]["orphan"], x["offlist"]) for x in (o, oa, om)])

# ======================================================================= D room '?'
S = os.path.join(W, "d_stage")
shutil.copytree(STAGE, S)
for x in ("census_wa.json",):
    if os.path.exists(os.path.join(S, "out", x)):
        os.remove(os.path.join(S, "out", x))
cp = os.path.join(S, "out", "census.json")
c = J(cp)
UNK = {"Alpha Tester One", "Lima Tester Ten"}
for p in c["patients"]:
    if p["name"] in UNK:
        p["room"], p["group"] = "?", "Other"
J(cp, c)
ro = os.path.join(S, "out", "roster_out.txt")
txt = open(ro, encoding="utf-8").read()
ok("d0_stage_lines_present", "*708B Alpha Tester One (UC)* CH" in txt and "*206* Lima Tester Ten (new) CH" in txt, txt)
open(ro, "w", encoding="utf-8").write(txt.replace("*708B Alpha Tester One (UC)* CH", "*? Alpha Tester One (new) (UC)* ?")
                                      .replace("*206* Lima Tester Ten (new) CH", "*?* Lima Tester Ten (new) CH"))
r = subprocess.run([PY, os.path.join(I, "id_list.py"), ro], capture_output=True, text=True)
il = r.stdout.splitlines()
ok("d1_unknown_room_group_and_line", "Room unknown:" in il and il[il.index("Room unknown:") + 1:il.index("Room unknown:") + 3]
   == ["*UNKNOWN Alpha Tester One (new) (UC)* ?", "*UNKNOWN* Lima Tester Ten (new) CH"], r.stdout + r.stderr)
r = subprocess.run([PY, os.path.join(I, "run.py"), "build", "--date", "2026-09-07", "--long-date", "07 September 2026", "--work", S],
                   capture_output=True, text=True)
ok("d2_build_ok_without_census_wa", r.returncode == 0 and "STAGE OK: build 2026-09-07" in r.stdout and "checks_R idlist: CHECKS R OK" in r.stdout
   and not os.path.exists(os.path.join(S, "out", "census_wa.json")), r.stdout[-1500:] + r.stderr[-800:])
wa = open(os.path.join(S, "out", "wa_handout.txt"), encoding="utf-8").read().split("\n\n")
blocks = [[l for l in b.splitlines() if not (l.endswith(":") and not l.startswith("*"))] for b in wa]
cards = {b[0]: b[1:] for b in blocks if b}
AL = "*UNKNOWN Alpha Tester One (UC)* ?"   # build passes --state: Alpha was first seen before today, so '(new)' is dropped
ok("d3_wa_cards_under_unknown", "Room unknown:" in "\n".join(wa) and len(cards.get(AL, [])) >= 2
   and len(cards.get("*UNKNOWN* Lima Tester Ten (new) CH", [])) >= 2 and "On: Mero" in "\n".join(cards.get(AL, [])),
   list(cards)[:14])

# ======================================================================= E recover.py
R = os.path.join(W, "projects")
os.makedirs(os.path.join(R, "proj", "sess1", "subagents"))


def tr(path, text):
    line = {"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1",
                                                                     "content": [{"type": "text", "text": text}]}]}}
    open(path, "w", encoding="utf-8").write(json.dumps(line) + "\n" + json.dumps({"type": "assistant", "message": {"content": "x"}}) + "\n")


tr(os.path.join(R, "proj", "sess1.jsonl"), "top level result needle-top-7f3")
tr(os.path.join(R, "proj", "sess1", "subagents", "agent-a1.jsonl"), "subagent result needle-sub-9c2")
rec_py = os.path.join(I, "recover.py")
outp = os.path.join(W, "recovered.txt")
r1 = subprocess.run([PY, rec_py, "--root", R, "--needle", "needle-sub-9c2", outp], capture_output=True, text=True)
got = open(outp, encoding="utf-8").read() if os.path.exists(outp) else ""
outp2 = os.path.join(W, "recovered2.txt")
r2 = subprocess.run([PY, rec_py, "--root", R, "--needle", "needle-top-7f3", outp2], capture_output=True, text=True)
got2 = open(outp2, encoding="utf-8").read() if os.path.exists(outp2) else ""
ok("e1_subagent_transcript_read", r1.returncode == 0 and got == "subagent result needle-sub-9c2" and r2.returncode == 0
   and got2 == "top level result needle-top-7f3", (r1.stdout, r1.stderr, got))
r3 = subprocess.run([PY, rec_py, "--list", "--root", R], capture_output=True, text=True)
env = dict(os.environ, IDP_TRANSCRIPT_ROOT=R)
r4 = subprocess.run([PY, rec_py, "--list"], capture_output=True, text=True, env=env)
ok("e2_list_names_both_without_content", r3.returncode == 0 and "recover: 2 transcript(s)" in r3.stdout
   and re.search(r"^top\t1 tool result\(s\)\t.*sess1\.jsonl$", r3.stdout, re.M)
   and re.search(r"^subagent\t1 tool result\(s\)\t.*agent-a1\.jsonl$", r3.stdout, re.M)
   and "needle" not in r3.stdout and r4.stdout == r3.stdout, r3.stdout + r3.stderr)

# ======================================================================= G sendcheck transport changes
CS = runmod.compare_sent
NB = " "
POS = [("It&#39;s day 3\r\nnext\r\n", "It's day 3\nnext\n"), ("It&#x27;s ok\n", "It's ok\n"), ("Mero" + NB + "q8h\n", "Mero q8h\n"),
       ("a&nbsp;b\n", "a b\n"), ("Plan: keep going\n", "Plan: keep    going\n"),
       ("  1. CAP: keep going\n", "  1. CAP:   keep going\n"), ("x  y z\n", "x  y   z\n")]
ok("g1_transport_changes_pass", [CS(g, w)[0] for g, w in POS] == ["EQ_mod_transport"] * len(POS), [(g, w, CS(g, w)) for g, w in POS])
NEG = [("It's day 4\n", "It's day 3\n"), ("Plan: stop going\n", "Plan: keep going\n"), ("Tom & Jerry\n", "Tom &amp; Jerry\n"),
       ("Plan: keep   going\n", "Plan: keep going\n"), ("1. CAP\n", "  1. CAP\n"), ("It&#39;s day 3\n", "It\"s day 3\n"),
       ("Mero q8h\nextra line\n", "Mero" + NB + "q8h\n"), ("abc  d\n", "ab   cd\n")]
ok("g2_real_differences_still_fail", [CS(g, w)[0] for g, w in NEG] == ["DIFF"] * len(NEG), [(g, w, CS(g, w)) for g, w in NEG])
ADDR = "user@example.invalid"


def sendcheck(body_sent, body_file):
    d = os.path.join(W, "g_run", "in")
    os.makedirs(d, exist_ok=True)
    J(os.path.join(d, "sent_1.json"), {"id": "m1", "subject": "Delta Report 07.09.2026", "plaintextBody": body_sent, "sender": ADDR,
                                        "toRecipients": [ADDR], "addressDisplayNames": [{"displayName": "Run", "emailAddress": ADDR}]})
    open(os.path.join(d, "subject.txt"), "w", encoding="utf-8").write("Delta Report 07.09.2026")
    open(os.path.join(d, "body.txt"), "w", encoding="utf-8", newline="").write(body_file)
    return subprocess.run([PY, os.path.join(I, "run.py"), "sendcheck", os.path.join(d, "sent_1.json"), "subject=" + os.path.join(d, "subject.txt"),
                           "plaintextBody=" + os.path.join(d, "body.txt")], capture_output=True, text=True,
                          env=dict(os.environ, IDP_RECIPIENT=ADDR))


ok("g3_sendcheck_ok_on_the_readback", (lambda r: r.returncode == 0 and "plaintextBody: EQ_mod_transport" in r.stdout
                                       and "SENDCHECK OK: 2 field(s)" in r.stdout)(
    sendcheck("Delta: Kilo&#39;s list\r\n708B Mero D4\r\n", "Delta: Kilo's list\n708B    Mero D4\n")),
   sendcheck("Delta: Kilo&#39;s list\r\n708B Mero D4\r\n", "Delta: Kilo's list\n708B    Mero D4\n").stdout)
ok("g3_sendcheck_fails_on_a_changed_word", (lambda r: r.returncode == 1 and "plaintextBody: DIFF" in r.stdout and "SENDCHECK FAIL" in r.stdout)(
    sendcheck("Delta: Kilo&#39;s list\r\n708B Mero D5\r\n", "Delta: Kilo's list\n708B    Mero D4\n")))

# ======================================================================= X1 against the code before these fixes (pinned)
ref = pinned_tree.BEFORE_TOOLKIT_FIXES_1212


def outputs(dd):
    res = {}
    for root, dirs, fs in os.walk(dd):
        dirs[:] = [x for x in dirs if x not in ("stage_logs", "__pycache__")]
        for f in fs:
            res[os.path.relpath(os.path.join(root, f), dd)] = open(os.path.join(root, f), "rb").read()
    return res


MAIN = pinned_tree.extract(_REPO, ref, os.path.join(W, "main_tree"), paths=())
if MAIN:
    for stage, args in (("prep", ["prep", "--date", "2026-09-07"]),
                        ("build", ["build", "--date", "2026-09-07", "--long-date", "07 September 2026"])):
        res = {}
        for who, tk in (("main1", MAIN), ("main2", MAIN), ("branch", I)):
            dd = os.path.join(W, "x_%s_%s" % (stage, who))
            shutil.copytree(STAGE, dd)
            rr = subprocess.run([PY, os.path.join(tk, "run.py")] + args + ["--work", dd], capture_output=True, text=True)
            res[who] = (rr.returncode, outputs(dd), rr.stdout + rr.stderr)
        m1, m2, b = res["main1"], res["main2"], res["branch"]
        noisy = {k for k in set(m1[1]) | set(m2[1]) if m1[1].get(k) != m2[1].get(k)}
        diffb = sorted(k for k in set(m1[1]) | set(b[1]) if k not in noisy and m1[1].get(k) != b[1].get(k))
        print("DIFF vs %s (%s): %d files compared, %d time-stamped files left out, %d differences"
              % (ref[:7], stage, len(set(m1[1]) - noisy), len(noisy), len(diffb)))
        ok("x1_%s_byte_identical" % stage, m1[0] == b[0] == 0 and not diffb, (m1[0], b[0], diffb, b[2][-600:]))
else:
    print(pinned_tree.skip_note(ref, "x1"))

if FAILED:
    print("%d check(s) failed: %s" % (len(FAILED), ", ".join(FAILED)))
    sys.exit(1)
print("FIXES 1212 TESTS OK")
