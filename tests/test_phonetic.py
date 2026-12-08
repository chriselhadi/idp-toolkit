#!/usr/bin/env python3
"""Phonetic name matching (Chris 08.12.2026: "Patient names are approximated phonetically, not by letters"). Synthetic
Arabic-style names only.

Usage: test_phonetic.py <toolkit idp/idp dir> <workdir> <stage dir of test_stages.py>
Prints "CHECK <name> OK" per check; exit 1 on the first failure; "PHONETIC TESTS OK" at the end.

  N1  keys: invented names exercise each rule (Qudrafi / Kodrafy / Cudrafi, Vaymori / Veimauri, Polhem / Polhim,
      Dravelko / Travelko; the owner's own examples are in the owner's request) and common first names (Marie / Mary,
      Joseph / Yusuf, Mohamad / Mohammed / Muhammad, Jamale / Jamal / Gamal, Rayane / Rayan, Chadia / Shadia,
      Fatima / Fatmeh / Fatme, Aisha / Ayesha, Ghassan / Gassan, Abou X / AbouX), order tolerant, particles ignored;
      different names do not
  N2  Registry.find: exact first, close match unchanged, then the sound-alike candidate: links only with one candidate,
      no MRN on the source, an active record, ages (one-liner prefix only) within 1 year and sexes agreeing when both
      known; otherwise 'phonetic candidate: ... NOT linked (why)'; the Cs ID / UC ID handoff path is flag only
  N3  ward rows: an exact name wins over a sound-alike row; a sound-alike row links only when it sounds like exactly
      one known person, the age agrees within 1 year and the sexes agree when both are known; flags per call, no
      module list
  N4  collision corpus: 24 first-name groups x 11 invented families of different people whose names sound alike
      (siblings and twins, ages within a year, with and without MRN, archived and active, differing sexes): no link by
      sound to the wrong person; each person's own respelling still links when it is safe
  D1  against the code before the change (commit pinned in tests/pinned_tree.py): run.py prep and build on the stage
      give the same files (flags.txt included)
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
SAME = [("Alpha Qudrafi", "Alpha Kodrafy"), ("Alpha Qudrafi", "Alpha Cudrafi"), ("Marie Testerian", "Mary Testerian"),
        ("Joseph Exampleton", "Yusuf Exampleton"), ("Bravo Vaymori", "Bravo Veimauri"),
        ("Mohamad Testerian", "Mohammed Testerian"), ("Muhammad Testerian", "Mohamad Testerian"),
        ("Jamale Exampleton", "Jamal Exampleton"), ("Jamal Exampleton", "Gamal Exampleton"), ("Charlie Polhem", "Charlie Polhim"),
        ("Rayane Testerian", "Rayan Testerian"), ("Chadia Exampleton", "Shadia Exampleton"), ("Tony Testerian", "Toni Testerian"),
        ("Delta Haddad", "Delta Hadad"), ("Echo Dravelko", "Echo Travelko"), ("Testerian Tony", "Toni Testerian"),
        ("Mohamad El Testerian", "Mohammed Testerian"), ("Marie Testerian", "TESTERIAN, Mary"),
        ("Fatima Exampleton", "Fatmeh Exampleton"), ("Fatima Exampleton", "Fatme Exampleton"),
        ("Aisha Testerian", "Ayesha Testerian"), ("Ghassan Exampleton", "Gassan Exampleton"),
        ("Kilo Abou Tesrafi", "Kilo Aboutesrafi"), ("Kilo Abu Tesrafi", "Kilo Boutesrafi")]
bad = [(a, b, phonetic.name_key(a), phonetic.name_key(b)) for a, b in SAME if not phonetic.phon_match(a, b)]
ok("n1_requested_pairs_sound_alike", not bad, bad)
DIFF = [("Marie Testerian", "Maha Testerian"), ("Rami Exampleton", "Ramzi Exampleton"), ("Mona Testerian", "Maha Testerian"),
        ("Nada Exampleton", "Hoda Exampleton"), ("Marie Testerian", "Marie"), ("Qudrafi", "Kodrafy"), ("Bravo Vaymori", "Bravo Hamdan"),
        ("Tony Testerian", "Tony Exampleton"), ("Ghassan Exampleton", "Hassan Exampleton"), ("Elias Testerian", "Lias Testerian")]
bad = [(a, b) for a, b in DIFF if phonetic.phon_match(a, b)]
ok("n1_different_names_do_not", not bad, bad)
ok("n1_coarse_by_design", phonetic.phon_match("Rami Exampleton", "Rima Exampleton") and phonetic.phon_match("Foxtrot Haddad", "Foxtrot Hadid")
   and phonetic.phon_match("Omar Saleh", "Amar Saleh"))


# ======================================================================= N2 Registry.find
def reg(patients):
    return match.Registry({"patients": patients, "next_pid": 50})


def rec(name, age=None, mrn="", aliases=(), sex="F", active=True, archived=None, ol=None):
    return {"name": name, "aliases": list(aliases), "mrn": mrn, "active": active, "archived": archived,
            "synth": {"one_liner": ol if ol is not None else (("%d%s, DM2" % (age, sex or "")) if age else "")}}


R = reg({"P0001": rec("Marie Testerian", 65), "P0002": rec("Joseph Exampleton", 50, mrn="900101")})
ok("n2_exact_first", R.find("Marie Testerian") == ("P0001", "name") and not R.flags)
R = reg({"P0001": rec("Alpha Qudrafi", 65)})
ok("n2_phonetic_with_age_agreement_links", R.find("Alfa Kodrafy", None, "65") == ("P0001", "phonetic")
   and R.flags == ["phonetic match: 'Alfa Kodrafy' ~ P0001 (Alpha Qudrafi), age 65 and 65: accepted, check"], R.flags)
R = reg({"P0001": rec("Alpha Qudrafi", 65)})
ok("n2_phonetic_without_age_not_linked", R.find("Alfa Kodrafy") == (None, None)
   and R.flags == ["phonetic candidate: 'Alfa Kodrafy' ~ P0001 (Alpha Qudrafi): NOT linked (no age on both sides (age ?, record 65))"], R.flags)
R = reg({"P0001": rec("Alpha Qudrafi", 65)})
ok("n2_phonetic_age_apart_not_linked", R.find("Alfa Kodrafy", None, "40") == (None, None) and "NOT linked (ages 40 and 65)" in R.flags[0], R.flags)
R = reg({"P0001": rec("Rami Exampleton", 30), "P0002": rec("Rima Exampleton", 30)})
ok("n2_two_records_alike_never_link", R.find("Remy Eksampleton", None, "30") == (None, None)
   and R.flags == ["phonetic candidate: 'Remy Eksampleton' ~ P0001 (Rami Exampleton), P0002 (Rima Exampleton): NOT linked (2 records sound alike)"], R.flags)
R = reg({"P0001": rec("Yusuf Exampleton", 50, mrn="900101")})
ok("n2_different_mrn_vetoes", R.find("Joseph Exampleton", "900999", "50") == (None, None) and not R.flags, R.flags)
R = reg({"P0001": rec("Yusuf Exampleton", 50)})
ok("n2_source_mrn_never_links_to_a_record_without_mrn", R.find("Joseph Exampleton", "900999", "50") == (None, None)
   and R.p["P0001"]["mrn"] == "" and "NOT linked (the source carries an MRN" in R.flags[0], R.flags)
R = reg({"P0001": rec("Yusuf Exampleton", 50, active=False, archived="2026-12-01")})
ok("n2_archived_never_revived", R.find("Joseph Exampleton", None, "50") == (None, None)
   and R.p["P0001"]["active"] is False and "never revived by sound" in R.flags[0], R.flags)
R = reg({"P0001": rec("Yusuf Exampleton", 50, sex="M")})
ok("n2_sexes_must_agree", R.find("Joseph Exampleton", None, "50", "F") == (None, None) and "NOT linked (sexes F and M)" in R.flags[0]
   and reg({"P0001": rec("Yusuf Exampleton", 50, sex="M")}).find("Joseph Exampleton", None, "50", "M") == ("P0001", "phonetic")
   and reg({"P0001": rec("Yusuf Exampleton", ol="50 yo, DM2")}).find("Joseph Exampleton", None, "50", "F") == ("P0001", "phonetic"), R.flags)
R = reg({"P0001": rec("Yusuf Exampleton", ol="DM2, CKD, known 50M brother")})
ok("n2_record_age_is_the_one_liner_prefix_only", R.find("Joseph Exampleton", None, "50") == (None, None)
   and "no age on both sides (age 50, record ?)" in R.flags[0], R.flags)
R = reg({"P0001": rec("Yusuf Exampleton", 50)})
ok("n2_flag_only_path", R.find("Joseph Exampleton", None, "50", sound="flag") == (None, None)
   and "NOT linked (flag only on this path)" in R.flags[0], R.flags)
R = reg({"P0001": rec("Toni Testerian", 44)})
ok("n2_one_word_never", R.find("Tony", None, "44") == (None, None) and not R.flags, R.flags)
R = reg({"P0001": rec("Mohammed Testerian", 70)})
ok("n2_close_match_unchanged", R.find("Mohamad Testerian") == ("P0001", "close") and R.flags[0].startswith("close match:"), R.flags)
R = reg({"P0001": rec("Yusuf Kuexalto", 70)})
ok("n2_other_spellings_link_with_age", R.find("Joseph Quexalto", None, "71") == ("P0001", "phonetic"), R.flags)
R = reg({"P0001": rec("Foxtrot Hadid", 33)})
ok("n2_negative_similar_keys_no_age", R.find("Foxtrot Haddad") == (None, None) and "NOT linked" in R.flags[0], R.flags)
R = reg({"P0001": rec("Foxtrot Hadid", 33)})
ok("n2_negative_similar_keys_age_apart", R.find("Foxtrot Haddad", None, "62") == (None, None) and "NOT linked" in R.flags[0], R.flags)
SRC = open(os.path.join(I, "match.py")).read()
ok("n2_handoff_and_in_hospital_paths_never_link_by_sound",
   SRC.count('sound="flag"') == 1 and SRC.count("sound={") == 1 and "PHONETIC_FLAGS" not in SRC)


# ======================================================================= N3 ward rows
def snd(people, age, sex=None):
    return {"people": [[p] for p in people], "age": age, "sex": sex, "flags": []}


rows = [{"doc": "floors", "name": "Gamal Exampleton", "text": "Gamal Exampleton 58 yo, CAP"},
        {"doc": "icu", "name": "Shadia Testerian", "text": "Shadia Testerian, 41F, septic shock"}]
S = snd(["Jamale Exampleton", "Chadia Testerian"], 58)
ok("n3_ward_row_links_with_age", match.ward_lookup(rows, "Jamale Exampleton", age=58, sound=S) == [rows[0]]
   and S["flags"] == ["phonetic match: ward row 'Gamal Exampleton' (floors) ~ 'Jamale Exampleton', age 58: linked, check"], S["flags"])
ok("n3_ward_row_without_or_other_age_not",
   match.ward_lookup(rows, "Jamale Exampleton", sound=snd(["Jamale Exampleton"], None)) == []
   and match.ward_lookup(rows, "Jamale Exampleton", age=70, sound=snd(["Jamale Exampleton"], 70)) == []
   and match.ward_lookup(rows, "Chadia Testerian", age=41, sound=snd(["Chadia Testerian"], 41, "F")) == [rows[1]]
   and match.ward_lookup(rows, "Jamale Exampleton", age=58) == [])
rows = [{"doc": "floors", "name": "Rami Haddad", "text": "Rami Haddad 34M, cellulitis"},
        {"doc": "floors", "name": "Rima Haddad", "text": "Rima Haddad 35F, pyelonephritis"}]
S = snd(["Rami Haddad"], 34, "M")
ok("n3_exact_row_wins_over_sound_alike", match.ward_lookup(rows, "Rami Haddad", age=34, sound=S) == [rows[0]] and S["flags"] == [], S["flags"])
S = snd(["Ramy Haddad"], 34, "M")
ok("n3_sound_alike_sexes_differ_flag_only", match.ward_lookup(rows[1:], "Ramy Haddad", age=34, sound=S) == []
   and S["flags"] == ["phonetic candidate: ward row 'Rima Haddad' (floors) ~ 'Ramy Haddad': NOT linked (sexes F and M)"], S["flags"])
S = snd(["Ramy Haddad", "Rima Haddad"], 35)
ok("n3_row_sounding_like_two_people_flag_only", match.ward_lookup(rows[1:], "Ramy Haddad", age=35, sound=S) == []
   and "NOT linked (it sounds like 2 known people)" in S["flags"][0], S["flags"])
orow = [{"doc": "floors", "name": "Amar Saleh", "text": "Amar Saleh 61M, endocarditis"}]
S = snd(["Omar Saleh"], 60)
ok("n3_omar_amar_links_only_when_safe", match.ward_lookup(orow, "Omar Saleh", age=60, sound=dict(S, sex="M")) == orow
   and match.ward_lookup(orow, "Omar Saleh", age=60, sound=snd(["Omar Saleh"], 60, "F")) == []
   and match.ward_lookup(orow, "Omar Saleh", age=58, sound=snd(["Omar Saleh"], 58, "M")) == []
   and match.ward_lookup(orow, "Omar Saleh", sound=snd(["Omar Saleh"], None, "M")) == []
   and match.ward_lookup(orow, "Omar Saleh", age=60, sound=snd(["Omar Saleh", "Amar Saleh"], 60, "M")) == [])
ok("n3_flags_per_call_no_module_list", not hasattr(match, "PHONETIC_FLAGS"))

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
FAMILIES = ["Exampleton", "Testerian", "Qudrafi", "Vaymori", "Polhem", "Dravelko", "Kuexalto", "Zandorvi", "Brimwesh",
            "Folquardi", "Nestravo"]
assert len(GROUPS) == 24 and len(FAMILIES) == 11
OTHER = {"M": "F", "F": "M"}
bad_keys = [(f, a[0], b[0]) for g in GROUPS for f in FAMILIES for a in g for b in g
            if not phonetic.phon_match("%s %s" % (a[0], f), "%s %s" % (b[0], f))
            or not phonetic.phon_match("%s %s" % (a[0], f), "%s %s" % (a[2], f))]
ok("n4_corpus_names_really_sound_alike", not bad_keys, bad_keys[:10])

pairs = wrong = safe_links = safe_cases = close_main = 0
wrong_cases, missed = [], []
for fi, fam in enumerate(FAMILIES):
    for gi, g in enumerate(GROUPS):
        for ai, (an, asx, _av) in enumerate(g):
            for bi, (bn, bsx, bv) in enumerate(g):
                if ai == bi:
                    continue
                pairs += 1
                A, B, Bv = "%s %s" % (an, fam), "%s %s" % (bn, fam), "%s %s" % (bv, fam)
                age_a = 20 + (fi * 5 + gi) % 60
                age_b = age_a + (ai + bi) % 2            # siblings and twins: ages within a year
                mrn_b = "77%04d" % (fi * 100 + gi * 4 + bi)
                trials = [
                    ("mrn_on_source", {"P1": rec(A, age_a, sex=asx)}, (B, mrn_b, str(age_b), asx, "link")),
                    ("archived", {"P1": rec(A, age_a, sex=asx, active=False, archived="2026-11-30")}, (B, None, str(age_b), asx, "link")),
                    ("removed", {"P1": rec(A, age_a, sex=asx, active=False)}, (B, None, str(age_b), asx, "link")),
                    ("sexes_differ", {"P1": rec(A, age_a, sex=asx)}, (B, None, str(age_b), OTHER[asx], "link")),
                    ("both_known", {"P1": rec(A, age_a, sex=asx), "P2": rec(B, age_b, sex=asx)}, (Bv, None, str(age_b), asx, "link")),
                    ("handoff_flag_only", {"P1": rec(A, age_a, sex=asx)}, (B, None, str(age_b), asx, "flag")),
                ]
                for what, pats, (q, m, ag, sx, mode) in trials:
                    R = reg(pats)
                    pid, how = R.find_phonetic(q, m, ag, sx, mode == "link")
                    if pid == "P1":
                        wrong += 1; wrong_cases.append((what, A, q))
                    R = reg(pats)
                    pid, how = R.find(q, m, ag, sx, mode)
                    if pid == "P1" and how == "phonetic":
                        wrong += 1; wrong_cases.append(("find " + what, A, q))
                    elif pid == "P1":
                        close_main += 1                  # the close match (unchanged from main) took it
                # ward rows: a sibling's row never attaches to the patient by sound
                row = {"doc": "floors", "name": B, "text": "%s %d%s, admitted" % (B, age_b, bsx)}
                for what, people, sx in (("ward_both_known", [A, B], bsx), ("ward_sexes_differ", [A], OTHER[bsx])):
                    S = snd(people, age_b, sx)
                    if match.ward_lookup([row], A, age=age_b, sound=S) and match.name_sim(A, B) < 0.5:
                        wrong += 1; wrong_cases.append((what, A, B))
        # each person's own respelling still links when it is safe (no MRN, active, same age band and sex)
        for an, asx, av in g:
            A, Av = "%s %s" % (an, fam), "%s %s" % (av, fam)
            age_a = 25 + (fi * 7) % 50
            safe_cases += 2
            R = reg({"P1": rec(A, age_a, sex=asx)})
            if R.find_phonetic(Av, None, str(age_a + 1), asx) == ("P1", "phonetic") \
                    and reg({"P1": rec(A, age_a, sex=asx)}).find(Av, None, str(age_a), asx)[0] == "P1":
                safe_links += 1
            else:
                missed.append((A, Av))
            row = {"doc": "floors", "name": Av, "text": "%s %d%s, admitted" % (Av, age_a, asx)}
            if match.ward_lookup([row], A, age=age_a, sound=snd([A], age_a, asx)) == [row]:
                safe_links += 1
            else:
                missed.append(("ward", A, Av))
print("N4 corpus: %d different-people pairs, %d wrong links, %d of %d safe respellings linked, %d taken by the unchanged close match"
      % (pairs, wrong, safe_links, safe_cases, close_main))
ok("n4_corpus_size", pairs >= 900, pairs)
ok("n4_no_wrong_link_by_sound", wrong == 0, wrong_cases[:10])
ok("n4_safe_respellings_still_link", safe_links == safe_cases, missed[:10])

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
            res[who] = (r.returncode, outputs(d), r.stdout + r.stderr)
        m1, m2, b = res["main1"], res["main2"], res["branch"]
        noisy = {k for k in set(m1[1]) | set(m2[1]) if m1[1].get(k) != m2[1].get(k)}
        diffb = sorted(k for k in set(m1[1]) | set(b[1]) if k not in noisy and m1[1].get(k) != b[1].get(k))
        print("DIFF vs %s (%s): %d files compared, %d time-stamped files left out, %d differences"
              % (ref[:7], stage, len(set(m1[1]) - noisy), len(noisy), len(diffb)))
        ok("d1_%s_byte_identical" % stage, m1[0] == b[0] == 0 and not diffb and all(k in b[1] for k in ("out/flags.txt", "out/census.json", "out/ward_rows.json")), (m1[0], b[0], diffb, b[2][-600:]))
else:
    print(pinned_tree.skip_note(ref, "d1"))

print("PHONETIC TESTS OK")
