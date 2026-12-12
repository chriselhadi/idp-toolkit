#!/usr/bin/env python3
"""Phonetic name matching (Chris 08.12.2026: "Patient names are approximated phonetically, not by letters"). Synthetic
Arabic-style names only.

Usage: test_phonetic.py <toolkit idp/idp dir> <workdir> <stage dir of test_stages.py>
Prints "CHECK <name> OK" per check; exit 1 on the first failure; "PHONETIC TESTS OK" at the end.

  N1  keys (Arabizi digits A7mad / Ahmad, Oualid / Walid, Abd El X / Abdel-X / AbdelX included): invented names exercise each rule (Bexuri / Beksury, Folmay / Pholmey, Karnuto / Qarnuto / Carnuto,
      Wuzelin / Wudhelin; the owner's own examples are in the owner's request) and common first names (Marie / Mary,
      Joseph / Yusuf, Mohamad / Mohammed / Muhammad, Jamale / Jamal / Gamal, Rayane / Rayan, Chadia / Shadia,
      Fatima / Fatmeh / Fatme, Aisha / Ayesha, Ghassan / Gassan, Abou X / AbouX), order tolerant, particles ignored;
      different names do not
  N2  Registry.find: FLAG ONLY (second review of PR 54): exact, MRN and close matches unchanged; a sound-alike record is
      never linked, even when every fact agrees; one 'phonetic candidate: ... NOT linked, flag only (age ...; sex ...;
      MRN ...; active or archived)' line per candidate; sex read from M/F and the words male, man, woman, female ...
  N3  ward rows: FLAG ONLY: a sound-alike row is never linked; the flag states the row's leading-header age, its sex
      and MRN against the patient's; an exact row raises no sound flag; Pediatrics rows are left out
  N4  collision corpus: 24 first-name groups x 11 invented families (siblings and twins, ages within a year, with and
      without MRN, archived and active, both sexes, plus each person's own respelling): 0 links by sound, every
      unmatched sound-alike flagged
  D1  against the code before the change (commit pinned in tests/pinned_tree.py): run.py prep and build on the stage
      give the same files, census.json, ward_rows.json, state_new.json and state_matched.json byte-identical; a file
      may differ only by added 'phonetic candidate' flag lines; on a stage with one sound-alike ward row (prep then
      build), only flags.txt differs, by that one line (delta.txt and delta.html identical)
  N5  at most 30 candidate lines, most informative first, archived last, one per (source, record), then 'N more not
      listed'; no 'CONFLICT' wording; report.py skips them; the added pass keeps 200 unmatched finds on 2000 records
      within 1.5x of main
"""
import os, shutil, subprocess, sys

I, W, STAGE = os.path.abspath(sys.argv[1]), sys.argv[2], sys.argv[3]
_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if not os.path.isabs(W) or os.path.abspath(W) in (_REPO, os.path.dirname(_REPO), "/") or os.path.abspath(W).startswith(_REPO + os.sep):
    sys.exit("refusing workdir %r: give an absolute path outside the repository (it is deleted first)" % W)
W = os.path.abspath(W)
shutil.rmtree(W, ignore_errors=True)
os.makedirs(W)
PY = sys.executable
sys.path.insert(0, I)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import phonetic  # noqa: E402
import match  # noqa: E402
import pinned_tree  # noqa: E402


def ok(name, cond, detail=""):
    if not cond:
        print("CHECK %s FAILED%s" % (name, (": " + str(detail)[-2500:]) if detail else ""))
        sys.exit(1)
    print("CHECK %s OK" % name)


# ======================================================================= N1 keys
# invented surnames and common first names, each paired with an invented token so no full name is a real person's
SAME = [("Alpha Bexuri", "Alpha Beksury"), ("Alpha Karnuto", "Alpha Qarnuto"), ("Alpha Karnuto", "Alpha Carnuto"),
        ("Bravo Folmay", "Bravo Pholmey"), ("Charlie Wuzelin", "Charlie Wudhelin"), ("Marie Testerian", "Mary Testerian"),
        ("Joseph Exampleton", "Yusuf Exampleton"), ("Mohamad Testerian", "Mohammed Testerian"),
        ("Muhammad Testerian", "Mohamad Testerian"), ("Jamale Exampleton", "Jamal Exampleton"),
        ("Jamal Exampleton", "Gamal Exampleton"), ("Rayane Testerian", "Rayan Testerian"),
        ("Chadia Exampleton", "Shadia Exampleton"), ("Tony Testerian", "Toni Testerian"), ("Delta Wuddax", "Delta Wudax"),
        ("Testerian Tony", "Toni Testerian"), ("Mohamad El Testerian", "Mohammed Testerian"),
        ("Marie Testerian", "TESTERIAN, Mary"), ("Fatima Exampleton", "Fatmeh Exampleton"),
        ("Fatima Exampleton", "Fatme Exampleton"), ("Aisha Testerian", "Ayesha Testerian"),
        ("Ghassan Exampleton", "Gassan Exampleton"), ("Kilo Abou Tesrafi", "Kilo Aboutesrafi"),
        ("Kilo Abu Tesrafi", "Kilo Boutesrafi"), ("Opsquin Testerian", "Upsqueen Testerian"),
        ("A7mad Exampleton", "Ahmad Exampleton"), ("Sa3id Testerian", "Said Testerian"), ("5aled Testerian", "Khaled Testerian"),
        ("Fa6ima Exampleton", "Fatima Exampleton"), ("Fadi9 Testerian", "Fadi Testerian"), ("Rami2 Testerian", "Rami Testerian"),
        ("Oualid Testerian", "Walid Testerian"), ("Abdel-Rahman Testerian", "Abd El Rahman Testerian"),
        ("Abdelrahman Testerian", "Abdul Rahman Testerian"), ("Abdullah Exampleton", "Abdallah Exampleton")]
bad = [(a, b, phonetic.name_key(a), phonetic.name_key(b)) for a, b in SAME if not phonetic.phon_match(a, b)]
ok("n1_requested_pairs_share_a_key", not bad, bad)
DIFF = [("Marie Testerian", "Maha Testerian"), ("Rami Exampleton", "Ramzi Exampleton"), ("Mona Testerian", "Maha Testerian"),
        ("Nada Exampleton", "Hoda Exampleton"), ("Marie Testerian", "Marie"), ("Bexuri", "Beksury"),
        ("Bravo Folmay", "Bravo Hulmek"), ("Tony Testerian", "Tony Exampleton"), ("Ghassan Exampleton", "Hassan Exampleton"),
        ("Elias Testerian", "Lias Testerian"), ("A7mad Exampleton", "Mahmoud Exampleton"),
        ("Abdo Testerian", "Abdelrahman Testerian"), ("Fadi9 Testerian", "Fadiq Testerian"), ("Abdel Testerian", "Abdeltesterian Kilo"), ("Ouri Testerian", "Wuri Testerian")]
bad = [(a, b) for a, b in DIFF if phonetic.phon_match(a, b)]
ok("n1_different_names_do_not", not bad, bad)
ok("n1_coarse_by_design", phonetic.phon_match("Rami Exampleton", "Rima Exampleton") and phonetic.phon_match("Foxtrot Budduk", "Foxtrot Budik")
   and phonetic.phon_match("Omar Testerian", "Amar Testerian"))


# ======================================================================= N2 Registry.find: flag only
def reg(patients):
    return match.Registry({"patients": patients, "next_pid": 50})


def rec(name, age=None, mrn="", aliases=(), sex="F", active=True, archived=None, ol=None):
    return {"name": name, "aliases": list(aliases), "mrn": mrn, "active": active, "archived": archived,
            "synth": {"one_liner": ol if ol is not None else (("%d%s, DM2" % (age, sex or "")) if age else "")}}


R = reg({"P0001": rec("Marie Testerian", 65), "P0002": rec("Joseph Exampleton", 50, mrn="900101")})
ok("n2_exact_first", R.find("Marie Testerian") == ("P0001", "name") and not R.flags)
R = reg({"P0001": rec("Alpha Karnuto", 65)})
ok("n2_sound_alike_never_links_even_when_every_fact_agrees", R.find("Alfa Qarnoto", None, "65", "F") == (None, None)
   and R.flags == ["phonetic candidate: 'Alfa Qarnoto' ~ P0001 (Alpha Karnuto): NOT linked, flag only "
                   "(age 65 and 65: within a year; sex F and F: agree; MRN not compared (? and ?); active record)"], R.flags)
R = reg({"P0001": rec("Alpha Karnuto", 65)})
ok("n2_unknown_facts_stated", R.find("Alfa Qarnoto") == (None, None)
   and R.flags == ["phonetic candidate: 'Alfa Qarnoto' ~ P0001 (Alpha Karnuto): NOT linked, flag only "
                   "(age ? and 65: unknown; sex ? and F: unknown; MRN not compared (? and ?); active record)"], R.flags)
R = reg({"P0001": rec("Yusuf Exampleton", 50, mrn="900101", sex="M", active=False, archived="2026-12-01")})
ok("n2_differences_stated", R.find("Joseph Exampleton", "900999", "40", "F") == (None, None)
   and R.flags == ["phonetic candidate: 'Joseph Exampleton' ~ P0001 (Yusuf Exampleton): NOT linked, flag only "
                   "(age 40 and 50: differ; sex F and M: differ; MRNs differ (900999 and 900101); archived or removed record)"]
   and R.p["P0001"]["mrn"] == "900101" and R.p["P0001"]["active"] is False, R.flags)
R = reg({"P0001": rec("Rami Exampleton", 30), "P0002": rec("Rima Exampleton", 30)})
ok("n2_one_line_per_candidate", R.find("Remy Eksampleton", None, "30") == (None, None)
   and [f.split(":")[1].split("~")[1].split("(")[0].strip() for f in R.flags] == ["P0001", "P0002"], R.flags)
R = reg({"P0001": rec("Yusuf Exampleton", ol="DM2, CKD, known 50 yo male brother")})
ok("n2_record_age_and_sex_from_the_one_liner_header_only", R.find("Joseph Exampleton", None, "50") == (None, None)
   and "(age 50 and ?: unknown; sex ? and ?: unknown;" in R.flags[0], R.flags)
R = reg({"P0001": rec("Toni Testerian", 44)})
ok("n2_one_word_never", R.find("Tony", None, "44") == (None, None) and not R.flags, R.flags)
R = reg({"P0001": rec("Mohammed Testerian", 70)})
ok("n2_close_match_unchanged", R.find("Mohamad Testerian") == ("P0001", "close") and R.flags[0].startswith("close match:"), R.flags)
ok("n2_sex_words", [match.sex_of(t) for t in ("34M, CAP", "35 yo F", "a 60 year old woman", "elderly male", "man with DM",
                                              "female, 70", "Gentleman 80", "DM2, CKD", "Dr Hulmanis's patient")]
   == ["M", "F", "F", "M", "M", "F", "M", None, None])
SRC = open(os.path.join(I, "match.py")).read()
ok("n2_no_link_branch_left", '"phonetic")' not in SRC and "sound=" not in SRC and "PHONETIC_FLAGS" not in SRC
   and "phonetic match" not in SRC)


# ======================================================================= N3 ward rows: flag only
def look(rows, name, age=None, mrn=None, pid="P0007", ol=""):
    fl = []
    got = match.ward_lookup(rows, name, age=age, mrn=mrn, flags=fl, who={"pid": pid, "one_liner": ol, "age": age})
    return got, fl


rows = [{"doc": "floors", "name": "Gamal Exampleton", "text": "HDR: Gamal Exampleton 58 yo male, CAP", "mrn": "880001"},
        {"doc": "icu", "name": "Shadia Testerian", "text": "Shadia Testerian, 41F, septic shock"}]
got, fl = look(rows, "Jamale Exampleton", 58, ol="58M, CAP")
ok("n3_sound_alike_row_never_links_even_when_every_fact_agrees", got == []
   and fl == ["phonetic candidate: ward row 'Gamal Exampleton' (floors) ~ P0007 'Jamale Exampleton': NOT linked, flag only "
              "(age 58 and 58: within a year; sex M and M: agree; MRN not compared (880001 and ?))"], fl)
got, fl = look(rows, "Jamale Exampleton", 58, mrn="880999", ol="58F, CAP")
ok("n3_row_mrn_conflict_and_sex_stated", got == [] and "(age 58 and 58: within a year; sex M and F: differ; MRNs differ (880001 and 880999))" in fl[0], fl)
far = [{"doc": "floors", "name": "Gamal Exampleton", "text": "HDR: Gamal Exampleton, CAP, father 58 yo"}]
got, fl = look(far, "Jamale Exampleton", 58)
ok("n3_row_age_from_the_leading_header_only", got == [] and "(age ? and 58: unknown;" in fl[0], fl)
rows2 = [{"doc": "floors", "name": "Rami Vexbury", "text": "Rami Vexbury 34M, cellulitis"},
         {"doc": "floors", "name": "Rima Vexbury", "text": "Rima Vexbury 35 yo woman, pyelonephritis"}]
got, fl = look(rows2, "Rami Vexbury", 34, ol="34M")
ok("n3_exact_row_only_no_sound_flags", got == [rows2[0]] and fl == [], (got, fl))
got, fl = look(rows2, "Remmo Vexbury", 34, ol="34M")
ok("n3_several_sound_alike_rows_none_linked", got == [] and len(fl) == 2 and "sex F and M: differ" in fl[1], fl)
orow = [{"doc": "floors", "name": "Amar Quilmont", "text": "Amar Quilmont 61M, endocarditis"}]
ok("n3_omar_amar_flag_only", look(orow, "Omar Quilmont", 60, ol="60M")[0] == [] and look(orow, "Omar Quilmont", 60, ol="60M")[1]
   and match.ward_lookup(orow, "Omar Quilmont", age=60) == [])
ok("n3_pediatrics_rows_never_flagged", look([{"doc": "Pediatrics", "name": "Gamal Exampleton", "text": "5 yo"}], "Jamale Exampleton", 5)[1] == [])

# ======================================================================= N4 collision corpus
# 24 first-name groups whose names share one phonetic key; each person: (name, sex, own respelling)
GROUPS = [
    [("Rami", "M", "Ramy"), ("Rima", "F", "Reema"), ("Reem", "F", "Riim")],
    [("Omar", "M", "Oumar"), ("Amar", "M", "Ammar"), ("Amira", "F", "Ameera")],
    [("Hassan", "M", "Hasan"), ("Hussein", "M", "Husein"), ("Hasna", "F", "Hassna")],
    [("Karim", "M", "Kareem"), ("Karima", "F", "Kareema"), ("Kirma", "F", "Kerma")],
    [("Nabil", "M", "Nabeel"), ("Nabila", "F", "Nabeela"), ("Nabli", "M", "Nebli")],
    [("Samir", "M", "Sameer"), ("Samira", "F", "Sameera"), ("Samar", "F", "Sammar")],
    [("Jamil", "M", "Jameel"), ("Jamila", "F", "Djamila"), ("Jamal", "M", "Gamal")],
    [("Imad", "M", "Emad"), ("Ahmad", "M", "Ahmed"), ("Omid", "M", "Oumid")],
    [("Tarek", "M", "Tarik"), ("Turki", "M", "Torki"), ("Tariqa", "F", "Tareqa")],
    [("Fadi", "M", "Fady"), ("Fouad", "M", "Fuad"), ("Fida", "F", "Fidaa")],
    [("Hadi", "M", "Hady"), ("Hoda", "F", "Houda"), ("Huda", "F", "Houdaa")],
    [("Nada", "F", "Nadaa"), ("Nadia", "F", "Nadya"), ("Nadi", "M", "Nady")],
    [("Layla", "F", "Leyla"), ("Lola", "F", "Loula"), ("Lily", "F", "Lilli")],
    [("Rania", "F", "Raniya"), ("Rana", "F", "Ranaa"), ("Rayan", "M", "Rayane")],
    [("Salim", "M", "Saleem"), ("Salma", "F", "Selma"), ("Salem", "M", "Saalem")],
    [("Sami", "M", "Samy"), ("Sima", "F", "Seema"), ("Sama", "F", "Samaa")],
    [("Bassam", "M", "Basam"), ("Basma", "F", "Bassma"), ("Bassem", "M", "Basem")],
    [("Wael", "M", "Wail"), ("Walaa", "F", "Wala"), ("Wiley", "M", "Wily")],
    [("Dina", "F", "Deena"), ("Dana", "F", "Danaa"), ("Dani", "M", "Dany")],
    [("Sara", "F", "Sarah"), ("Soraya", "F", "Suraya"), ("Sari", "M", "Sary")],
    [("Reda", "M", "Rida"), ("Rouda", "F", "Ruda"), ("Raed", "M", "Raid")],
    [("Ali", "M", "Aly"), ("Alia", "F", "Aliya"), ("Ola", "F", "Oula")],
    [("Fatima", "F", "Fatmeh"), ("Fatoum", "F", "Fatum"), ("Fatme", "F", "Fatmé")],
    [("Ghassan", "M", "Gassan"), ("Ghusoun", "F", "Ghousoun"), ("Jassan", "M", "Djassan")],
]
FAMILIES = ["Exampleton", "Testerian", "Bexuri", "Folmay", "Karnuto", "Wuzelin", "Kuexalto", "Gobinesk", "Brimwesh",
            "Folquardi", "Lindopex"]
assert len(GROUPS) == 24 and len(FAMILIES) == 11
OTHER = {"M": "F", "F": "M"}
bad_keys = [(f, a[0], b[0]) for g in GROUPS for f in FAMILIES for a in g for b in g
            if not phonetic.phon_match("%s %s" % (a[0], f), "%s %s" % (b[0], f))
            or not phonetic.phon_match("%s %s" % (a[0], f), "%s %s" % (a[2], f))]
ok("n4_corpus_names_really_sound_alike", not bad_keys, bad_keys[:10])

pairs = links = flagged = trials_n = close_main = 0
link_cases, unflagged = [], []
for fi, fam in enumerate(FAMILIES):
    for gi, g in enumerate(GROUPS):
        for ai, (an, asx, av) in enumerate(g):
            A, Av = "%s %s" % (an, fam), "%s %s" % (av, fam)
            age_a = 20 + (fi * 5 + gi) % 60
            people = [(B, bsx, age_a + (ai + bi) % 2, "77%04d" % (fi * 100 + gi * 4 + bi))
                      for bi, (bn, bsx, _bv) in enumerate(g) if bi != ai for B in ["%s %s" % (bn, fam)]]
            pairs += len(people)
            # sources: every sibling or twin (ages within a year, with and without MRN, both sexes) and the patient's own
            # respelling, against an active and an archived record: the sound path links none of them
            for B, bsx, age_b, mrn_b in people + [(Av, asx, age_a, "")]:
                for active in (True, False):
                    for m in ("", mrn_b):
                        for sx in (bsx, OTHER[bsx]):
                            trials_n += 1
                            R = reg({"P1": rec(A, age_a, sex=asx, active=active, archived=None if active else "2026-11-30")})
                            pid, how = R.find(B, m or None, str(age_b), sx)
                            if how not in (None, "close", "name", "mrn"):
                                links += 1; link_cases.append((A, B, how))
                            elif how:
                                close_main += 1          # exact (diacritics folded) or close: unchanged from main
                            elif any(f.startswith("phonetic candidate: '%s' ~ P1" % B) for f in R.flags):
                                flagged += 1
                            else:
                                unflagged.append((A, B))
                # ward rows: a sound-alike row never attaches by sound, whatever its facts
                row = {"doc": "floors", "name": B, "text": "%s %d%s, admitted" % (B, age_b, bsx), "mrn": None}
                got, fl = look([row], A, age_b, ol="%d%s" % (age_b, bsx))
                trials_n += 1
                if got and match.name_sim(A, B) < 0.5:
                    links += 1; link_cases.append(("ward", A, B))
                elif not got and not fl:
                    unflagged.append(("ward", A, B))
print("N4 corpus: %d different-people pairs, %d trials, %d links by sound, %d sound-alike candidates flagged, "
      "%d taken by the unchanged exact or close match" % (pairs, trials_n, links, flagged, close_main))
ok("n4_corpus_size", pairs >= 900, pairs)
ok("n4_zero_links_by_sound", links == 0, link_cases[:10])
ok("n4_every_unmatched_sound_alike_is_flagged", not unflagged, unflagged[:10])

# ======================================================================= N5 cap, dedupe, report, wording, speed
def cand(i, facts):
    return "phonetic candidate: 'Src%02d Exampleton' ~ P%04d (Rec Exampleton): NOT linked, flag only (%s)" % (i, i, facts)


GOOD = "age 50 and 50: within a year; sex M and M: agree; MRN not compared (? and ?); active record"
BAD = "age 50 and 70: differ; sex M and F: differ; MRNs differ (1 and 2); active record"
ARCH = "age 50 and 50: within a year; sex M and M: agree; MRN not compared (? and ?); archived or removed record"
fl = ["other flag A"] + [cand(i, ARCH) for i in range(10)] + [cand(i, BAD) for i in range(10, 30)] + [cand(i, GOOD) for i in range(30, 50)] \
    + [cand(31, BAD), "other flag B"]
out = match.cap_phonetic(fl)
ph = [f for f in out if f.startswith("phonetic candidate:")]
ok("n5_cap_30_most_informative_first_archived_last_dedupe",
   out[:2] == ["other flag A", "other flag B"] and len(ph) == 31 and ph[-1] == "phonetic candidate: 20 more not listed"
   and all(GOOD in f for f in ph[:20]) and all(BAD in f for f in ph[20:30]) and not any(ARCH in f for f in ph)
   and sum("'Src31 " in f for f in out) == 1 and match.cap_phonetic(["a", "b"]) == ["a", "b"], out)
ok("n5_no_conflict_word_in_candidate_lines", not any("CONFLICT" in f for f in R.flags + fl)
   and match.mrn_fact("12", "13") == "MRNs differ (12 and 13)" and match.mrn_fact("12", "0012") == "MRNs equal"
   and match.mrn_fact(None, "13") == "MRN not compared (? and 13)")
RSRC = open(os.path.join(I, "report.py")).read()
ok("n5_report_skips_candidate_lines", 'if not f.startswith("phonetic candidate:")' in RSRC)

import random, time  # noqa: E402
random.seed(7)
SYL = ["ka", "lo", "mi", "ra", "tu", "ze", "vo", "ni", "sa", "be", "do", "fi", "gu", "ha", "je", "xu", "po", "qi", "wa", "ye"]


def tok(n):
    return "".join(random.choice(SYL) for _ in range(n)).capitalize()


RECS = {"P%04d" % i: {"name": "%s %s" % (tok(2), tok(3)), "aliases": [], "mrn": "", "active": True, "archived": None,
                      "synth": {"one_liner": "50M, x"}} for i in range(2000)}
QS = ["%s %s" % (tok(2), tok(3)) for _ in range(200)]
orig = match.Registry.phonetic_candidates
match.Registry.phonetic_candidates = lambda self, *a, **k: None   # main's find: MRN, exact, close only
R0 = match.Registry({"patients": RECS})
t = time.perf_counter()
for q in QS[:40]:
    R0.find(q)
base = (time.perf_counter() - t) * 5                             # main's time for 200 finds (linear in the finds)
match.Registry.phonetic_candidates = orig
phonetic.name_key.cache_clear()
R1 = match.Registry({"patients": RECS})
t = time.perf_counter()
for q in QS:
    R1.phonetic_candidates(q)                                    # the added work, cold key cache, all 200 finds
extra = time.perf_counter() - t
print("N5 speed: 200 unmatched finds on 2000 records: main %.2fs, added candidate pass %.2fs, ratio %.2f" % (base, extra, (base + extra) / base))
ok("n5_within_1_5x_of_main", (base + extra) / base <= 1.5, (base, extra))

# ======================================================================= D1 against the code before the change (pinned)
ref = pinned_tree.BEFORE_PHONETIC
MAIN = pinned_tree.extract(_REPO, ref, os.path.join(W, "main_tree"), paths=())
if MAIN:
    def outputs(d):
        res = {}
        for root, dirs, fs in os.walk(d):
            dirs[:] = [x for x in dirs if x != "stage_logs"]
            for f in fs:
                res[os.path.relpath(os.path.join(root, f), d)] = open(os.path.join(root, f), "rb").read()
        return res
    for stage, args in (("prep", ["prep", "--date", "2026-09-07"]),
                        ("build", ["build", "--date", "2026-09-07", "--long-date", "07 September 2026"])):
        res = {}
        for who, tk in (("main1", MAIN), ("main2", MAIN), ("branch", I)):
            d = os.path.join(W, "%s_%s" % (stage, who))
            shutil.copytree(STAGE, d)
            r = subprocess.run([PY, os.path.join(tk, "run.py")] + args + ["--work", d], capture_output=True, text=True)
            res[who] = (r.returncode, pinned_tree.without_listed_since(outputs(d)), r.stdout + r.stderr)
        res = pinned_tree.without_wa_format_res(res)   # minus the WA card format (PR 53)
        m1, m2, b = res["main1"], res["main2"], res["branch"]
        noisy = {k for k in set(m1[1]) | set(m2[1]) if m1[1].get(k) != m2[1].get(k)}
        diffb = sorted(k for k in set(m1[1]) | set(b[1]) if k not in noisy and m1[1].get(k) != b[1].get(k))

        def only_candidate_lines(k):
            """The branch file is main's plus 'phonetic candidate' lines only (main's lines kept, in order)."""
            ml = (m1[1].get(k) or b"").decode("utf-8", "replace").splitlines()
            bl = (b[1].get(k) or b"").decode("utf-8", "replace").splitlines()
            return [x for x in bl if "phonetic candidate:" not in x] == ml
        extra = sorted(k for k in diffb if not only_candidate_lines(k))
        print("DIFF vs %s (%s): %d files compared, %d time-stamped files left out, %d differences, %d beyond phonetic candidate lines %s"
              % (ref[:7], stage, len(set(m1[1]) - noisy), len(noisy), len(diffb), len(extra), diffb))
        KEY = ("out/census.json", "out/ward_rows.json", "out/state_new.json", "out/state_matched.json")
        ok("d1_%s_identical_except_phonetic_candidate_flags" % stage, m1[0] == b[0] == 0 and not extra
           and not [k for k in KEY if k in diffb or k in noisy or (stage == "prep" and k not in b[1])]
           and "out/flags.txt" in b[1], (m1[0], b[0], diffb, extra, b[2][-600:]))
    # a stage that does produce a candidate: a ward row for an unknown person whose name sounds like a census patient
    # with no ward row of his own; prep then build in one directory, for main (twice) and the branch
    import json  # noqa: E402
    res = {}
    for who, tk in (("main1", MAIN), ("main2", MAIN), ("branch", I)):
        d = os.path.join(W, "cand_%s" % who)
        shutil.copytree(STAGE, d)
        wp = os.path.join(d, "in", "wards.json")
        rows = json.load(open(wp))
        rows.append({"doc": "floors", "section": "", "room": "426", "name": "Sharly Taysdur Tirih",
                     "cells": {"HDR": "80M, CAP", "SYNTHESIS": "Adm 05/09 for CAP."}, "text": "", "dated_lines": [],
                     "id_consult": False, "uc_id": False, "active": []})
        json.dump(rows, open(wp, "w"))
        rc, log = 0, ""
        for args in (["prep", "--date", "2026-09-07"], ["build", "--date", "2026-09-07", "--long-date", "07 September 2026"]):
            r = subprocess.run([PY, os.path.join(tk, "run.py")] + args + ["--work", d], capture_output=True, text=True)
            rc, log = rc or r.returncode, log + r.stdout + r.stderr
        res[who] = (rc, pinned_tree.without_listed_since(outputs(d)), log)
    res = pinned_tree.without_wa_format_res(res)   # minus the WA card format (PR 53)
    m1, m2, b = res["main1"], res["main2"], res["branch"]
    noisy = {k for k in set(m1[1]) | set(m2[1]) if m1[1].get(k) != m2[1].get(k)}
    diffb = sorted(k for k in set(m1[1]) | set(b[1]) if k not in noisy and m1[1].get(k) != b[1].get(k))
    added = [x for x in (b[1].get("out/flags.txt") or b"").decode().splitlines() if x.startswith("phonetic candidate:")]
    print("DIFF vs %s (stage with a candidate, prep + build): %d files compared, %d time-stamped files left out, differences %s, "
          "%d candidate line(s)" % (ref[:7], len(set(m1[1]) - noisy), len(noisy), diffb, len(added)))
    ok("d1_candidate_stage_only_flags_txt_gains_lines", m1[0] == b[0] == 0 and diffb == ["out/flags.txt"] and len(added) == 1
       and "'Sharly Taysdur Tirih'" in added[0] and "'Charlie Tester Three'" in added[0]
       and [x for x in b[1]["out/flags.txt"].decode().splitlines() if not x.startswith("phonetic candidate:")]
       == m1[1]["out/flags.txt"].decode().splitlines()
       and all(k in b[1] and k not in noisy for k in ("out/delta.txt", "out/delta.html", "out/census.json", "out/ward_rows.json")),
       (m1[0], b[0], diffb, added, b[2][-800:]))
    import export  # noqa: E402
    bundle, _tables = export.build(os.path.join(W, "cand_branch"), "2026-09-07")
    ok("d1_export_bundle_leaves_candidate_lines_out", added and bundle["flags"]
       and not any(x.startswith("phonetic candidate:") for x in bundle["flags"])
       and len(bundle["flags"]) == len([x for x in b[1]["out/flags.txt"].decode().splitlines() if x.strip()]) - len(added),
       bundle["flags"][-5:])
else:
    print(pinned_tree.skip_note(ref, "d1"))

print("PHONETIC TESTS OK")
