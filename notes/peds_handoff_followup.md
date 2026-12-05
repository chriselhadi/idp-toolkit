# Pediatrics Handoff parser: limits and follow-ups (05.12.2026)

`parse_wards.parse_peds_rows` was written against the structure of the real export and tested on synthetic rows
only (`tests/peds_fixture.py`). The doc only enriches packets: its rows link to census patients and never change
membership. The adult docs behave as on main (`tests/test_peds.py` D1 compares against main's code).

## Open questions

1. **ID tag from an 'ID:' note alone.** Only a cell 0 consult tags a row. An 'ID:' note or 'ID was consulted' in an
   update does not. `peds_id_consulted` reads ID (or an ID attending's name) anywhere in a consult, except inside
   brackets or with signed off, off, D/C, aware or stopped next to it. Whether the adult docs should read the same
   forms is open; their `id_consulted` is unchanged.
2. **Consult wordings.** A glued lowercase 'cs' followed by a space ('Barcs ID') is not read: it cannot be told from
   a word ending in 'cs' ('physics ID').

## Deferred

3. **A missing doc as a STAGE FAIL.** Not done. A missing or failed doc is a `[note]` run item. The orphan guard keeps
   main's rules on the adult docs' rows (a missing adult doc still stops the run through the row fall), and checks
   the Pediatrics rows on their own, leaving that check out when the Pediatrics doc is missing or failed today or
   was on the last run. The 40% ceiling and the jump of 4 count every census patient, so a failed Pediatrics read on
   a day with 4+ census patients linked only by Pediatrics rows prints an ORPHAN ALERT. It does not stop prep: the
   surname grep after the alert reads the four adult docs only (never in/peds.json, which would mark a mother
   PRESENT by her neonate's row), so those patients are confirmed absent. Check them in in/peds.json by MRN and
   list them in in/orphans_ok.txt. The run stops only when an orphan's surname is in an adult doc, or no adult doc
   file is in in/.

## Limits

4. **Bed token.** Read: NICU n, PICU n (also '#3', ':3', '-3', '3a', '02'), a 3-digit ward room (also 'Room 352',
   '352-Kid'); after a NICU/PICU token a lowercase or accented name is accepted. A 2-digit token (truncated) or a
   4-digit token gives room `?`; 'NICU 0' or a 3+ digit unit number gives the unit alone. A letter after a ward room
   ('352ABob', '352 A Name') stays in the name: no wing letter is guessed.
5. **MRN.** 5 to 9 digits are read, also written with spaces or hyphens ('900 160', '900-111'). Fewer than 5 or
   10+ digits are not read, and the row carries a flag ('MRN with 10 digits not read').
6. **Lost line breaks.** Lines are re-split where a lowercase letter, digit or bracket is glued to a capitalised or
   all-caps word, and after BID/TID/QID/PRN. Lines joined with a space stay one line; a split may fall inside a
   fluid name ('D5NSS' -> 'D5 / NSS').
7. **Antimicrobial lines.** Names: DRUG_SHORT, the listed paediatric generics and brands, 'Pen G', 'Pip-tazo',
   'TMP-SMX', and 5+ letter prefixes of generic names; an unlisted brand is missed. A line keeps its words before and
   after the drug and is cut at the next running antimicrobial name unless a linking word joins them. A mention after
   Allergy, Took, previously, prior, h/o, at home (with no 'on', 'now', 'started' after it), after 'no', or followed by
   'allergy' is not an antimicrobial line.
8. **Doses.** Stripped in every column: amounts and ranges ('80-90 mg/kg/day', '50 000 IU/kg', '15mgkg',
   '50 milligram/kg'), all-caps units, 'U', 'gram(s)', '2x1g', per 24 h drug doses, ratios and per-kg figures after a
   drug ('875/125', '15/kg'), volumes per kg; plain volumes too, except in status clauses without a drug. The status
   column strips only in clauses that name a drug. Concentrations, urine output and lab values stay. `find_doses`
   reads a weight gain in grams and some concentrations ('Albumin 30 g/L') there as doses; they stay on purpose.
   Cell 0 consult and attending text are dose-stripped too.
9. **Linking.** The same MRN links whatever the name; two different MRNs never link. A row aged under 1 or named
   'Baby' / 'Twin' links by MRN only. Other rows without an MRN match link by name and age. A Pediatrics row is an
   owning-doc row (it may set a cardio / neuro row aside) only when it linked by MRN.
10. **Dates.** In Pediatrics rows a decimal is not read as a date when a unit follows at once (ending the text or a
    segment, or running into a digit) or a weight/lab label with ':' or '=' precedes it; never when a year follows.
    A decimal lab value without ':' or '=' ('CRP 3.12') still reads as a date (known limit). A 2-digit year is 20xx;
    a 3-digit year or an impossible date gives no date; a date valid only month-first is read as US format.
11. **Age and weight.** The row text starts with the age at admission from the DOB. The weight is written in grams
    below 10 kg or when not whole (12.5 kg shows as 12500 grams), so it never reads as a date.
12. **Groups.** A row's `group` is display only; match.py takes the group from `parse_bed(room)`.
13. **Run items.** No ward read run item is written when no doc file is in in/ and in/wards.json is used as it is
    (the manual and test path). The toolkit does not see modified times, so it writes no stale-doc item.
14. **Read size.** read_file_content may return less than the whole file; the probe line and the failed-read run item
    (rows against table lines) show a short read.
