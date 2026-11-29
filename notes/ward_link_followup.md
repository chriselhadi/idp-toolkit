# Ward row linking: deferred rewrite (29.11.2026)

## What shipped instead

The orphan of 29.11.2026 came from the parser, not the matcher: parse_wards split table lines on the escaped
pipes of a small table pasted inside the patient cell, the row read as noise and was dropped. The parser fix
(split_row, flatten_cell, MRN kept on the row) alone links that patient with match.py as it stands on main.
The matching rewrite below was reverted from branch claude/run-speedups before merge; its code is in commit
0ae11ca on that branch (ward_link, ward_candidates, assign_ward_rows in match.py; name_order, given_close,
surname_same, siblings, surname_given_match, mrn_same in common.py).

## The rewrite in short

1. Tiers: same MRN, then room plus surname, then same surname with a close given name (long registry form
   "ZORA ALPHA BETA TESTFAMILY" against a ward row "Zora Testfamily"), then the old name_sim >= 0.5.
2. Vetoes: a different MRN on the row, a stated age more than 1 year off, a sibling (same surname, given names
   that are not close and do not appear in the other name).
3. One to one: each ward row serves one patient; the strongest claim wins, an exact tie links none and is flagged.

## Review findings to settle before it comes back

1. Compound given names split or joined refuse real matches that main links: "Abdel Rahman Testfamily"
   against "Abdelrahman Testfamily", and nicknames or short forms such as "Chris Testfamily" against
   "Christopher Testfamily". given_close needs a joined token comparison and a short form rule that does
   not reopen sibling pairs.
2. Near spellings of short given names are refused: "Mirna Testfamily" against "Merna Testfamily" (difflib
   0.75, under 6 letters, different transliteration keys). Main links them.
3. Sibling pairs that differ by one vowel pass at full confidence: "Hani Testfamily" and "Hana Testfamily"
   share a transliteration key, so given_close calls them one name and the sibling veto never fires. Gender
   endings (i/a, final a, final e) must not collapse when the surname is shared.
4. MRN prefix rule: "123456" against "1234567" linked as one patient (the AMS sheet appends a digit). Another
   patient whose MRN is the same six digits plus a different seventh would link too. Use exact MRNs only, or
   strip the AMS digit only where the source is known to append it.
5. MRN typo: a row whose MRN differs by one mistyped digit is ruled out outright, and the patient becomes an
   orphan. Prefer a flag ("ward row MRN differs") and fall back to the name tiers.
6. Age phrase: text_age reads the first age in the row text, which can be a relative's age ("son 40 yo
   at bedside") or a past event, and then vetoes the right row. Read the age from the HDR opening only.
7. Weak family links: father and son with one given name and one surname ("Kamal Testfamily" senior and
   junior), and "Baby of Rima Testfamily" against the mother "Rima Testfamily", link at full confidence.
   "baby of", "son of", "jr", "sr" need their own handling.
8. Silent losing claimant: in assign_ward_rows a patient who loses a row to a stronger claim gets no flag; it
   may turn into an orphan with no hint why. Flag every lost claim.
9. Consult loop: section 2b (Cs ID and UC ID rows) still tests rows one by one with ward_lookup([row], ...),
   so a row can be counted as "already in the census" for one patient while step 3 gives it to another. The
   one to one rule has to cover that loop too.

## Before it is merged again

Tests with synthetic names for every item above, a replay of several real days in /tmp (counts only in the
PR, never names) showing no link lost against main, and the Elephant Goldfish review per CLAUDE.md.
