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
  C1-C9  first-name variants: first_name_variant (same surname; the first names differ only inside vowel runs of two
         letters or more, or by doubled letters: Zoua / Zoaa, Mohamad / Mohammad; never Rami / Rima, Dana / Dina, Maya /
         Maha, Rania / Rana); a link needs the room known and equal, no MRN, age or sex against it, and the day's names
         unambiguous (DayNames: no third spelling, no one source kind with both, no other record with the surname);
         never renamed, the other spelling a tagged alias of the linked record only, the AMS block found by either
         spelling; C3 the single patient links, C4 the two-spelling roster case, C5 two roster lines stay two, C6
         contradictions, C7-C9 siblings and twins in one room in every order of lines and rows never merge
  D1-D4  room '?': id_list writes it UNKNOWN under 'Room unknown:' in the workaround's exact line format, checks_R idlist
         passes, run.py build on a stage with two unknown-room patients ends STAGE OK with no census_wa.json, and the
         WhatsApp Handout carries both cards under their UNKNOWN lines; the ID list read back (email_roster, roster_block,
         parse_roster, match.py the next day) gives room '?' and keeps both patients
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
         "72-year-old man": 72, "69 years old": 69, "75F, DM2": 75, "40 Yo": 40, "80 yo man": 80, "x6 weeks of mero, 66M": 66, "75f": 75, "80m, CAP": 80}
ok("a1_handoff_year_forms", {t: TA(t) for t in YEARS} == YEARS, {t: TA(t) for t in YEARS})
NONE = ["4 m of fluco", "on fluco x6 weeks", "for 6 M", "x 6 M", "3 m/o", "10 d/o", "2 w/o", "28-day-old", "5 months old",
        "28d M, sepsis", "3mo F", "OTHER: Age at admission: 0 yo"]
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
   and FV("Hasan Testwell", "Hassan Testwell") and FV("Zoua Mid Testwell", "Zoaa Mid Testwell")
   and not FV("Omar Testwell", "Amar Testwell") and not FV("Zoua Testwell", "Zoua Testwel") and not FV("Zoua", "Zoaa")
   and not FV("Zoua Testwell", "Zoua Testwell") and not FV("Zoua Testwell", "Zoaa Other") and not FV("Zoua Mid Testwell", "Zoaa Testwell"))
SIBS = [("Rami", "Rima"), ("Dana", "Dina"), ("Maya", "Maha"), ("Rania", "Rana"), ("Karim", "Karima"), ("Sami", "Sima")]
ok("c1_sibling_names_are_never_variants", [p for p in SIBS if FV(p[0] + " Testwell", p[1] + " Testwell") or FV(p[1] + " Testwell", p[0] + " Testwell")] == [])


class _Reg(match.Registry):
    def find(self, *a, **kw):   # the code before the fixes has no room or taken arguments: a failed check, not a crash
        try:
            return match.Registry.find(self, *a, **kw)
        except TypeError:
            return "no room argument", None


def rg(extra=(), **kw):
    """One record 'Zoua Testwell' in room 512, the day's names: its own and `extra` (kind, name)."""
    rec = {"name": "Zoua Testwell", "aliases": [], "mrn": "", "synth": {"_room": "512", "one_liner": ""}}
    rec.update(kw)
    r = _Reg({"patients": {"P0004": rec}, "next_pid": 50})
    if hasattr(match, "DayNames"):
        r.day = match.DayNames()
        r.day.add("registry", rec["name"], "P0004")
        for k, n in extra:
            r.day.add(k, n)
    return r


ROW = [("ward", "Zoaa Testwell")]
ok("c2_same_room_links", rg(ROW).find("Zoaa Testwell", room="512") == ("P0004", "variant"))
ok("c2_no_day_names_never", hasattr(match, "DayNames") and match.Registry({"patients": {"P0004": {"name": "Zoua Testwell", "aliases": [],
   "synth": {"_room": "512"}}}}).find("Zoaa Testwell", room="512") == (None, None))
ok("c2_no_room_or_other_room_never", rg(ROW).find("Zoaa Testwell") == (None, None) and rg(ROW).find("Zoaa Testwell", room="514") == (None, None)
   and rg(ROW, synth={}).find("Zoaa Testwell", room="512") == (None, None) and rg(ROW).find("Zoaa Testwell", room="?") == (None, None))
ok("c2_mrn_age_sex_against_never", rg(ROW, mrn="800004").find("Zoaa Testwell", "800099", room="512") == (None, None)
   and rg(ROW, synth={"_room": "512", "one_liner": "70F, HTN"}).find("Zoaa Testwell", None, "40", room="512") == (None, None)
   and rg(ROW, synth={"_room": "512", "one_liner": "70F, HTN"}).find("Zoaa Testwell", None, "70", "M", room="512") == (None, None)
   and rg(ROW, synth={"_room": "512", "one_liner": "70F, HTN"}).find("Zoaa Testwell", None, "70", "F", room="512") == ("P0004", "variant"))
ok("c2_ambiguous_day_never", rg(ROW + [("ward", "Zoea Testwell")]).find("Zoaa Testwell", room="512") == (None, None)
   and rg(ROW + [("roster", "Zoaa Testwell"), ("roster", "Zoua Testwell")]).find("Zoaa Testwell", room="512") == (None, None)
   and rg(ROW + [("service list", "Zoia Testwell")]).find("Zoaa Testwell", room="512") == (None, None))
ok("c2_taken_never", rg(ROW).find("Zoaa Testwell", room="512", taken={"P0004"}) == (None, None))
TWO = match.DayNames() if hasattr(match, "DayNames") else None
two = _Reg({"patients": {"P0004": {"name": "Zoua Testwell", "aliases": [], "synth": {"_room": "512"}},
                         "P0005": {"name": "Zoui Testwell", "aliases": [], "synth": {"_room": "512"}}}})
if TWO:
    TWO.add("registry", "Zoua Testwell", "P0004"); TWO.add("registry", "Zoui Testwell", "P0005"); two.day = TWO
ok("c2_another_record_with_the_surname_never", two.find("Zoaa Testwell", room="512") == (None, None))
AMS = [{"name": "Zoaa Testwell", "last_date": "2026-09-09"}]
ok("c2_ams_found_by_both_spellings", match.ams_lookup(AMS, "Zoaa Testwell", None, "2026-09-10")[0] is AMS[0]
   and match.ams_lookup(AMS, "Zoua Testwell", None, "2026-09-10")[0] is None
   and (lambda: match.ams_lookup(AMS, "Zoua Testwell", None, "2026-09-10", aliases=["Zoaa Testwell"])[0] is AMS[0])()
   and (lambda: match.ams_lookup([{"name": "Zoua Testwell", "last_date": "2026-09-09"}], "Zoaa Testwell", None, "2026-09-10",
                                 aliases=["Zoua Testwell"])[0] is not None)())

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
AMS_BLOCKS = [{"name": "Zoaa Testwell", "mrn": "", "last_date": "2026-09-09", "fellow": "CH"}]


def run_match(tag, patients, roster, wards, ams=None):
    d = os.path.join(W, tag)
    os.makedirs(d)
    J(os.path.join(d, "state.json"), {"version": 2, "date": "2026-09-09", "next_pid": 40, "observations": [], "roster_last": None,
                                      "patients": dict(KEEP, **patients)})
    J(os.path.join(d, "wards.json"), [KEEP_ROW] + wards)
    if ams is not None:
        J(os.path.join(d, "ams.json"), ams)
    open(os.path.join(d, "roster.txt"), "w").write("501 Alpha Keeper CH\n" + roster)
    r = subprocess.run([PY, os.path.join(I, "match.py"), os.path.join(d, "state.json"), "MISSING", os.path.join(d, "wards.json"),
                        os.path.join(d, "ams.json") if ams is not None else "MISSING", os.path.join(d, "o"), "--date", "10.09.2026",
                        "--roster", os.path.join(d, "roster.txt"), "--allow-orphans"], capture_output=True, text=True)
    ok("c_runs_" + tag, r.returncode == 0, r.stdout + r.stderr)
    o = os.path.join(d, "o")
    c = J(os.path.join(o, "census.json"))
    wr = J(os.path.join(o, "ward_rows.json")) if os.path.exists(os.path.join(o, "ward_rows.json")) else {}
    return {"census": {p["pid"]: dict(p, ward_rows=wr.get(p["pid"]) or []) for p in c["patients"]}, "offlist": c.get("cs_id_offlist") or [],
            "state": J(os.path.join(o, "state_matched.json"))["patients"], "flags": open(os.path.join(o, "flags.txt")).read()}


# C3: the single patient: the service list spelling on the census, the other spelling on a fresh Cs ID row in the same
# room and nowhere else in the day's names: linked, the spelling a tagged alias, the AMS block found under it
o = run_match("c3", {"P0004": rec("Zoua Testwell")}, "512 Zoua Testwell CH\n", [ward("Zoaa Testwell", "512", "(10/09) 70F, CAP, ID consulted")],
              ams=AMS_BLOCKS)
p4 = o["census"].get("P0004") or {}
ok("c3_single_patient_links_no_duplicate", sorted(o["state"]) == ["P0001", "P0004"] and not o["offlist"] and p4.get("orphan") is False
   and p4.get("name") == "Zoua Testwell" and o["state"]["P0004"]["name"] == "Zoua Testwell"
   and o["state"]["P0004"]["aliases"] == ["Zoaa Testwell"] and o["state"]["P0004"].get("variant_aliases") == ["Zoaa Testwell"]
   and "name variant" in o["flags"] and p4.get("ams_status") == "present",
   (sorted(o["state"]), o["offlist"], p4.get("orphan"), o["state"].get("P0004"), p4.get("ams_status"), o["flags"][-600:]))
# C4: the two-spelling roster case: yesterday's record in one spelling, today's service list in the other (same room):
# one record, never renamed, the service list's spelling a tagged alias; the AMS block (in the record's spelling) found
o = run_match("c4", {"P0004": rec("Zoaa Testwell")}, "512 Zoua Testwell CH\n", [ward("Zoaa Testwell", "512", "(10/09) 70F, CAP", consult=False)],
              ams=AMS_BLOCKS)
ok("c4_two_spellings_one_record_never_renamed", sorted(o["state"]) == ["P0001", "P0004"]
   and o["census"]["P0004"]["name"] == "Zoaa Testwell" and o["state"]["P0004"]["name"] == "Zoaa Testwell"
   and o["state"]["P0004"]["aliases"] == ["Zoua Testwell"] and o["state"]["P0004"].get("variant_aliases") == ["Zoua Testwell"]
   and o["census"]["P0004"]["orphan"] is False and o["census"]["P0004"].get("ams_status") == "present",
   (sorted(o["state"]), o["state"].get("P0004"), o["flags"][-600:]))
# C5: two roster lines in two spellings stay two records (another room; the same room)
o = run_match("c5", {}, "512 Zoua Testwell CH\n514 Zoaa Testwell CH\n", [])
o2 = run_match("c5_same_room", {}, "512 Zoua Testwell CH\n512 Zoaa Testwell CH\n", [])
ok("c5_two_lines_two_records", len(o["census"]) == 3 and len(o2["census"]) == 3
   and {p["name"] for p in o2["census"].values()} >= {"Zoua Testwell", "Zoaa Testwell"}, (o["census"], o2["census"]))
# C6: another room, an age a decade off, two different MRNs, a third spelling in the day's names: kept apart
o = run_match("c6_room", {"P0004": rec("Zoua Testwell")}, "512 Zoua Testwell CH\n", [ward("Zoaa Testwell", "514", "(10/09) 70F, ID consulted")])
oa = run_match("c6_age", {"P0004": rec("Zoua Testwell")}, "512 Zoua Testwell CH\n", [ward("Zoaa Testwell", "512", "(10/09) 31-yo F, ID consulted")])
om = run_match("c6_mrn", {"P0004": rec("Zoua Testwell", "800004")}, "512 Zoua Testwell CH\n",
               [ward("Zoaa Testwell", "512", "(10/09) 70F, ID consulted", mrn="800099")])
o3 = run_match("c6_third", {"P0004": rec("Zoua Testwell")}, "512 Zoua Testwell CH\n",
               [ward("Zoaa Testwell", "512", "(10/09) 70F, ID consulted"), dict(ward("Zoea Testwell", "?", "(10/09) seen", consult=False), doc="cardio")])
ok("c6_contradictions_never_link", all(x["census"]["P0004"]["orphan"] and x["offlist"] and "Zoaa Testwell" not in x["state"]["P0004"]["aliases"]
                                       for x in (o, oa, om, o3)), [(x["census"]["P0004"]["orphan"], x["offlist"]) for x in (o, oa, om, o3)])

# C7-C9 (review of PR 63): siblings and twins in one room, every order of the roster lines and the rows. Pairs: names the
# predicate never calls variants (Rami / Rima, Dana / Dina, Maya / Maha) and a pair it does (Zoua / Zoaa). Rania / Rana
# is left out: main's close match (common.translit_key, OVERLAY_6 4o: Raniya / Rania) already reads them as one name.
import itertools  # noqa: E402
PAIRS = [("Rami", "Rima"), ("Dana", "Dina"), ("Maya", "Maha"), ("Zoua", "Zoaa")]
bad, n = [], 0
for x, y in PAIRS:
    X, Y = x + " Testwell", y + " Testwell"
    for a_, b_ in ((X, Y), (Y, X)):
        # C7 (a): a record in one spelling; the roster names both, in either order: two people, the record keeps its own
        for order in itertools.permutations(["512 %s CH" % a_, "512 %s CH" % b_]):
            n += 1
            o = run_match("c7_%d" % n, {"P0004": rec(a_)}, "\n".join(order) + "\n", [])
            names = sorted(p["name"] for p in o["census"].values())
            if names != sorted(["Alpha Keeper", X, Y]) or o["state"]["P0004"]["name"] != a_ or o["state"]["P0004"]["aliases"]:
                bad.append(("a", order, names, o["state"]["P0004"]))
    # C8 (b): both on the census and the roster, each with its own row, every order: each record gets only its own row
    for rorder in itertools.permutations(["512 %s CH" % X, "512 %s CH" % Y]):
        for worder in itertools.permutations([(X, "on cefepime"), (Y, "on meropenem")]):
            n += 1
            o = run_match("c8_%d" % n, {"P0004": rec(X), "P0005": rec(Y)}, "\n".join(rorder) + "\n",
                          [ward(nm, "512", "(10/09) 70F, %s" % t, consult=False) for nm, t in worder])
            for pid, own in (("P0004", X), ("P0005", Y)):
                rows = [r["name"] for r in o["census"][pid].get("ward_rows") or []]
                if rows != [own] or o["state"][pid]["aliases"]:
                    bad.append(("b", rorder, worder, pid, rows, o["state"][pid]["aliases"]))
    # C9 (c): one sibling on the census, the other a fresh Cs ID row in the same room: a new off-list record, never an
    # alias (the transliteration pair is the single-patient case, C3: it links)
    if (x, y) != ("Zoua", "Zoaa"):
        for a_, b_ in ((X, Y), (Y, X)):
            n += 1
            o = run_match("c9_%d" % n, {"P0004": rec(a_)}, "512 %s CH\n" % a_, [ward(b_, "512", "(10/09) 70F, ID consulted")])
            if not o["offlist"] or o["state"]["P0004"]["aliases"] or len(o["state"]) != 3:
                bad.append(("c", a_, b_, o["offlist"], o["state"]["P0004"]["aliases"]))
print("C7-C9: %d sibling and twin runs" % n)
ok("c7_c9_siblings_and_twins_never_merge_in_any_order", not bad, bad[:6])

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

# D4 the ID list read back (review of PR 63): its UNKNOWN lines read as room '?' by email_roster.parse_line, roster_block,
# match.parse_roster, email_roster.py (--yday) and match.py the next day (as the roster and as an update email's full
# roster block): nobody is left out of the block, archived or OFF
import email_roster  # noqa: E402
ILP = os.path.join(S, "out", "id_list_email.txt")
ILT = open(ILP, encoding="utf-8").read()
UL = [l for l in ILT.splitlines() if l.startswith("*UNKNOWN")]
pl = [email_roster.parse_line(l) for l in UL]
blk = {p["name"]: p["room"] for p in match.roster_block(ILT)}
pr = {r["name"]: r["room"] for r in match.parse_roster(ILP)}
ok("d4_unknown_lines_read_back_as_room_unknown", len(UL) == 2 and all(p and p["room"] == "?" for p in pl)
   and all(blk.get(n) == "?" and pr.get(n) == "?" for n in UNK) and len(blk) == len([l for l in ILT.splitlines() if l and not l.endswith(":")]),
   (UL, pl, blk, pr))
ER = os.path.join(W, "d4_roster.txt")
r = subprocess.run([PY, os.path.join(I, "email_roster.py"), ILP, ER, "--yday", ILP], capture_output=True, text=True)
rt = open(ER, encoding="utf-8").read() if os.path.exists(ER) else ""
ok("d4_email_roster_round_trip", r.returncode == 0 and all(n in rt for n in UNK) and "OFF today" not in r.stdout, r.stdout[-800:] + rt)
D4 = os.path.join(W, "d4_match")
os.makedirs(D4)
open(os.path.join(D4, "email.txt"), "w", encoding="utf-8").write("=== 2026-09-08T07:00:00Z\n" + ILT)
r = subprocess.run([PY, os.path.join(I, "match.py"), os.path.join(S, "out", "state_new.json"), "MISSING", "MISSING", "MISSING",
                    os.path.join(D4, "o"), "--date", "08.09.2026", "--roster", ILP, "--update-text", os.path.join(D4, "email.txt"),
                    "--allow-orphans"], capture_output=True, text=True)
c4 = {p["name"]: p for p in J(os.path.join(D4, "o", "census.json"))["patients"]} if r.returncode == 0 else {}
fl4 = open(os.path.join(D4, "o", "flags.txt"), encoding="utf-8").read() if r.returncode == 0 else ""
ok("d4_next_day_keeps_unknown_room_patients", r.returncode == 0 and all(n in c4 and c4[n]["room"] == "?" for n in UNK)
   and not any(n in l for n in UNK for l in fl4.splitlines() if l.startswith("removed:")),
   (r.stdout[-600:], r.stderr[-600:], {n: (c4.get(n) or {}).get("room") for n in UNK}, fl4[-800:]))
ok("d4_census_and_feed_room_stay_unknown", all(p["room"] == "?" for p in J(cp)["patients"] if p["name"] in UNK))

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
