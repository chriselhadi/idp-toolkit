# Spec text: age from the AS list (Chris, 30.11.2026)

Paste each block below into the run spec where it says. Toolkit side: branch `claude/age-from-as-list`
(`match.py`, `validate_synth.py`, `run.py build` and `post`, `idp11.py`, `ams_blocks.py`).

---

## Section 2, Sources and authority

**1. In the sources table, the AS list row: replace its authority cell with**

```
Age (always), room, identity, restricted drugs, admission date; delta
```

**2. In the paragraph "Clinical facts:", replace "(3) AS list for age, admission date, CrCl;" with**

```
(3) AS list for admission date, CrCl (age: below, always the AS list);
```

**3. In the paragraph "Data contract", replace "restricted drugs and admission dates = AS list" with**

```
age, restricted drugs and admission dates = AS list
```

(the rest of the line, ending "Never edit a fact the run does not own", stays as it is: the AS list owns these three;
the run copies them from it, into the Feed and the AMS block, and never sets them against it.)

**4. Add this paragraph after the paragraph "AS list is dogma"**

```
**Age** (Chris 30.11.2026): a patient's age always comes from the pharmacy AS list (the parsed `in/as_today.json` rows; with `--as-missing`, the last list), matched by MRN whenever the MRN is known (compared as digits without leading zeros), else by the AS list's name match. It wins over the ward handout, the AMS workbook, the service list and the synthesis text; never asked, never a conflicts line. The first number of the AS cell is the age in years ("72 Years 3 Months" is 72); an age in days, weeks or months, or under 1 year, is not a year count and the age stays as given. An AS row matched by name that carries another MRN gives nothing (no room, age, admission date, CrCl or orders). The census records `age` and `age_source` (`AS list (MRN)`, `AS list (name)`, `one-liner`); with no usable AS age the age stays as given. The packet says `AGE: <n> (<source>; ...)`: the one_liner age prefix says that age. The Feed Age column takes the AS age; the AMS block's Age cell is corrected to it unless the block is finalised, the difference is cosmetic or the age is under 1 year. A one_liner prefix that differs is a run item from build (`[note] age: <name> (<room>, <pid>): one_liner says <n>, the AS list says <m> ...`, in `out/run_items_build.txt`, never a FAIL): correct the prefix in synth_delta.py and run build again. A handoff row with a similar name whose stated age is more than a year off the AS age is another patient and is not linked (`out/flags.txt`: `age: <pid> <name>: ... kept apart ...`); if it is that patient, the handoff age is the wrong one: the AS list wins.
```

## Section 4, Daily sequence

**5. Step 18 (After prep): in the list of `out/flags.txt` prefixes, after "new on today's AS list", add**

```
, age: (an AS age that replaced or dropped a name matched age; a handoff row kept apart by its stated age), AS row matched ... carries another MRN
```

**6. Step 23 (Build): add at the end of the paragraph**

```
A `[note] age:` line in `out/run_items_build.txt`: correct that one_liner's age prefix to the AS list age in synth_delta.py and run build again (the file is rewritten each build; post hands what is left to recon).
```
