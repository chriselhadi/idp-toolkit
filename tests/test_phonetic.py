#!/usr/bin/env python3
"""Phonetic name matching (Chris 08.12.2026: "Patient names are approximated phonetically, not by letters"). Synthetic
Arabic-style names only.

Usage: test_phonetic.py <toolkit idp/idp dir> <workdir> <stage dir of test_stages.py>
Prints "CHECK <name> OK" per check; exit 1 on the first failure; "PHONETIC TESTS OK" at the end.

  N1  keys: the requested spellings sound alike (Kudsi / Cudsi / Codsi, Marie / Mary, Joseph / Yusuf, Haymari / Hemeiri,
      Mohamad / Mohammed / Muhammad, Jamale / Jamal / Gamal, Melhem / Melhim, Rayane / Rayan, Chadia / Shadia,
      Tony / Toni, Haddad / Hadad, Itani / Eteni), each paired with a synthetic token, order tolerant, particles
      ignored; different names do not
  N2  Registry.find: exact first, close match unchanged, then the phonetic candidate: links only with one candidate
      and age agreement (flag 'phonetic match: ... accepted'); no age, an age apart, two records alike, a different
      stored MRN or a one-word name never link (flag says why where there is one candidate)
  N3  ward rows: a row whose name sounds the same links only when its stated age agrees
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
# token variants from the request, each paired with a synthetic token so no full name is a real person's
SAME = [("Alpha Kudsi", "Alpha Cudsi"), ("Alpha Kudsi", "Alpha Codsi"), ("Marie Testerian", "Mary Testerian"),
        ("Joseph Exampleton", "Yusuf Exampleton"), ("Bravo Haymari", "Bravo Hemeiri"),
        ("Mohamad Testerian", "Mohammed Testerian"), ("Muhammad Testerian", "Mohamad Testerian"),
        ("Jamale Exampleton", "Jamal Exampleton"), ("Jamal Exampleton", "Gamal Exampleton"), ("Charlie Melhem", "Charlie Melhim"),
        ("Rayane Testerian", "Rayan Testerian"), ("Chadia Exampleton", "Shadia Exampleton"), ("Tony Testerian", "Toni Testerian"),
        ("Delta Haddad", "Delta Hadad"), ("Echo Itani", "Echo Eteni"), ("Testerian Tony", "Toni Testerian"),
        ("Mohamad El Testerian", "Mohammed Testerian"), ("Marie Testerian", "TESTERIAN, Mary")]
bad = [(a, b, phonetic.name_key(a), phonetic.name_key(b)) for a, b in SAME if not phonetic.phon_match(a, b)]
ok("n1_requested_pairs_sound_alike", not bad, bad)
DIFF = [("Marie Testerian", "Maha Testerian"), ("Rami Exampleton", "Ramzi Exampleton"), ("Mona Testerian", "Maha Testerian"),
        ("Nada Exampleton", "Hoda Exampleton"), ("Marie Testerian", "Marie"), ("Kudsi", "Cudsi"), ("Bravo Haymari", "Bravo Hamdan"),
        ("Tony Testerian", "Tony Exampleton")]
bad = [(a, b) for a, b in DIFF if phonetic.phon_match(a, b)]
ok("n1_different_names_do_not", not bad, bad)
ok("n1_coarse_by_design", phonetic.phon_match("Rami Exampleton", "Rima Exampleton") and phonetic.phon_match("Foxtrot Haddad", "Foxtrot Hadid"))


# ======================================================================= N2 Registry.find
def reg(patients):
    return match.Registry({"patients": patients, "next_pid": 50})


def rec(name, age=None, mrn="", aliases=()):
    return {"name": name, "aliases": list(aliases), "mrn": mrn, "synth": {"one_liner": ("%dF, DM2" % age) if age else ""}}


R = reg({"P0001": rec("Marie Testerian", 65), "P0002": rec("Joseph Exampleton", 50, mrn="900101")})
ok("n2_exact_first", R.find("Marie Testerian") == ("P0001", "name") and not R.flags)
R = reg({"P0001": rec("Alpha Kudsi", 65)})
ok("n2_phonetic_with_age_agreement_links", R.find("Alfa Codsi", None, "65") == ("P0001", "phonetic")
   and R.flags == ["phonetic match: 'Alfa Codsi' ~ P0001 (Alpha Kudsi), age 65 and 65: accepted, check"], R.flags)
R = reg({"P0001": rec("Alpha Kudsi", 65)})
ok("n2_phonetic_without_age_not_linked", R.find("Alfa Codsi") == (None, None)
   and R.flags == ["phonetic match: 'Alfa Codsi' ~ P0001 (Alpha Kudsi): not linked, no MRN or age agreement (age ?, record 65)"], R.flags)
R = reg({"P0001": rec("Alpha Kudsi", 65)})
ok("n2_phonetic_age_apart_not_linked", R.find("Alfa Codsi", None, "40") == (None, None) and "not linked" in R.flags[0], R.flags)
R = reg({"P0001": rec("Rami Exampleton", 30), "P0002": rec("Rima Exampleton", 30)})
ok("n2_two_records_alike_never_link", R.find("Remy Eksampleton", None, "30") == (None, None)
   and R.flags == ["phonetic match: 'Remy Eksampleton' ~ P0001 (Rami Exampleton), P0002 (Rima Exampleton): 2 records sound alike, not linked"], R.flags)
R = reg({"P0001": rec("Yusuf Exampleton", 50, mrn="900101")})
ok("n2_different_mrn_vetoes", R.find("Joseph Exampleton", "900999", "50") == (None, None) and not R.flags, R.flags)
R = reg({"P0001": rec("Toni Testerian", 44)})
ok("n2_one_word_never", R.find("Tony", None, "44") == (None, None) and not R.flags, R.flags)
R = reg({"P0001": rec("Mohammed Testerian", 70)})
ok("n2_close_match_unchanged", R.find("Mohamad Testerian") == ("P0001", "close") and R.flags[0].startswith("close match:"), R.flags)
R = reg({"P0001": rec("Yusuf Kuexalto", 70)})
ok("n2_other_spellings_link_with_age", R.find("Joseph Quexalto", None, "71") == ("P0001", "phonetic"), R.flags)
R = reg({"P0001": rec("Foxtrot Hadid", 33)})
ok("n2_negative_similar_keys_no_age", R.find("Foxtrot Haddad") == (None, None) and "not linked" in R.flags[0], R.flags)
R = reg({"P0001": rec("Foxtrot Hadid", 33)})
ok("n2_negative_similar_keys_age_apart", R.find("Foxtrot Haddad", None, "62") == (None, None) and "not linked" in R.flags[0], R.flags)

# ======================================================================= N3 ward rows
match.PHONETIC_FLAGS.clear()
rows = [{"doc": "floors", "name": "Gamal Exampleton", "text": "Gamal Exampleton 58 yo, CAP"},
        {"doc": "icu", "name": "Shadia Testerian", "text": "Shadia Testerian, 41F, septic shock"}]
ok("n3_ward_row_links_with_age", match.ward_lookup(rows, "Jamale Exampleton", age=58) == [rows[0]]
   and match.PHONETIC_FLAGS == ["phonetic match: ward row 'Gamal Exampleton' (floors) ~ 'Jamale Exampleton', age 58: linked, check"], match.PHONETIC_FLAGS)
ok("n3_ward_row_without_or_other_age_not", match.ward_lookup(rows, "Jamale Exampleton") == []
   and match.ward_lookup(rows, "Jamale Exampleton", age=70) == [] and match.ward_lookup(rows, "Chadia Testerian", age=41) == [rows[1]])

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
        ok("d1_%s_byte_identical" % stage, m1[0] == b[0] == 0 and not diffb and "out/flags.txt" in b[1], (m1[0], b[0], diffb, b[2][-600:]))
else:
    print(pinned_tree.skip_note(ref, "d1"))

print("PHONETIC TESTS OK")
