# Spec text: sections 9.1 and 9.2 after the routing rule of 29.11.2026

> Superseded for cultures by Chris 07.12.2026: no culture "!!" lines on the cards; culture items go to the run log only and every alert to out/culture_alerts.txt (Drive file IDP Culture Alerts). See the RUNBOOK, Culture alerts. Since 13.12.2026 (Chris) there is no Drive file: out/culture_alerts.txt is a local run log file and the email carries a VITAL CULTURES section (RUNBOOK, VITAL CULTURES).

Paste each block below in place of the whole section of the same number in the run spec. Toolkit side: branch
`claude/recon-routing` (`recon.py`, `cards.py`, `render_wa.py`, `tools/wa_handout.py`, `run.py post`).

---

### 9.1 Run items

Everything this spec calls a "run item" (and anything else for Chris that is not a FAIL) is one line in
`out/run_items.txt`, with patient name and room where it concerns a patient, never in the closing note. Each line
starts with its route tag (Chris 29.11.2026):

- `[membership]` (or `[decision]`): a membership or process decision only Chris can take: is an off-list patient
  followed, remove a discharged or deceased patient from the list, an ambiguous same-stay merge, a re-entry by a
  Cs ID row alone, a patient new by standing therapy with no ID consult, a state chain problem (a lost patch can lose
  membership changes), anything about Chris's answers or rules. The only tag that reaches NEEDS YOU; a line with a
  membership word, a chain item or an answer item reaches it whatever its tag.
- `[clinical]`: a conflict, a plan not applied, a dispute between specialties or between ID and another team. It
  must also be in the synthesis (`conflicts` or `not_applied`, §6.6) and name the patient: the cards carry it as a
  "!!" line; unless the named patient's card shows its drug or its conflict, the item stays under NEEDS YOU.
- `[culture]`: a culture not on file or not updated ("no record after 5 d", §6.5). The culture itself goes in
  `out/missing_cultures.txt` or stays a pending; the cards carry it as a "!!" line; unless each named patient's card
  shows that specimen and date (a line past the cap of 3 does not count), the item stays under NEEDS YOU.
- `[gemini]`: anything about Gemini filling the register or the AMS sheet (register coverage, register blocks
  missing items, Gemini review rows and our replies, Verification findings). Left with Gemini.
- `[note]`: a technical run note that needs no decision (toolkit behaviour, handoff reads and exports, display
  quirks, orphans, container restarts, build notes). Run log only.

An untagged line is classified by the toolkit (`recon.run_item_route`); a line it does not recognise stays under
NEEDS YOU, so tag every line. Settled items (removals with source, re-entries, a test row dropped) go to
`out/fixed.txt` (membership and room facts only, no clinical statements). Possible missing cultures go to
`out/missing_cultures.txt`, one culture per line, preferably as
`<room> <name> | <specimen> | <collection dd/mm> | <where reported>[ | <result>]` (the free form
`<room> <name>: <text>` is still read), written before build (step 20); nothing goes there that no source reported.
Write the room as the census has it (a word without a digit counts as a room only when it is a census room) and
the patient's first and last name. A line build cannot put on exactly one card (room and name disagree, two patients match, a room only head for a
shared room, neither form) is on no card and goes under NEEDS YOU; so does a line added after build. Items after the reconciliation
is sent (filing, writes, pruning) go to `out/run_items_late.txt`; at step 30, if not empty, `create_file`
`IDP Run Items <YYYY-MM-DD>` (IDP_State, text/plain, disableConversionToGoogleType true, size check) for tomorrow's
reconciliation (step 7). A write failure is also a FAIL line.

### 9.2 ID Reconciliation (BP, Chris 27.11.2026; routing, Chris 29.11.2026)

The tasks sharing IDP data (culture digest, AMS app, this run, Gemini, history audit) do not talk to each other;
this is Chris's one list of decisions, built by post after the clinical sends as `out/recon.txt` (RECON OK,
CHECKS R OK) from every input (answered items skipped while in force). post merges `out/run_items_prep.txt` and
`out/run_items.txt` into `out/run_items_all.txt` for `recon.py --items` (never append by hand), and runs recon
before the state patch so its counters travel with tomorrow's state.

What goes where:

| Item | Where it appears | Never in |
|---|---|---|
| Membership or process decision for Chris (off-list patient followed or not; remove a discharged or deceased patient; ambiguous same-stay merge; state chain trouble; Chris's answers or rules; AMS app import gaps; a culture digest without its Daily Cultures file) | NEEDS YOU, one line with its key `[kXXXXXXXX]` | |
| Any item meant for a card that is not on it (a culture line on no card, a clinical or culture run item whose patient's card lacks the line) | NEEDS YOU | |
| Clinical, not technical: conflicts, plans not applied, disputes between specialties or between ID and another team | "!!" lines of the Recap and WhatsApp Handout cards only (`!! Conflict: ...`, `!! ID rec not applied, <drug>: ...`) | the email |
| Cultures not on file or not updated (`out/missing_cultures.txt`, "no record after 5 d") | "!!" lines of both cards only: `!! Culture not on file: <specimen> <dd/mm> (reported in <source>)` per line of `out/missing_cultures.txt`; `!! Culture not updated, no record after 5 d: <item> (<dd/mm>, d<n>); ...` from culture and rectal, nasal or MDRO screen pendings open 5 days or more, and `!! Test not updated, ...` for PCR, antigen, serology and rapid tests; at most 3 items a line, then `+N more (run log)` | the email |
| Gemini and the register or AMS sheet: register block counts, register blocks missing items the feed holds, Gemini queue and log, Gemini review rows and our replies, Verification findings | left with Gemini; in NEEDS YOU only when unsolved after several rounds (below) | the email before that |
| Technical run notes (toolkit, handoff reads, display quirks, orphans needing no decision) | `out/run_log.txt` and the state | the email |

Unsolved after several rounds: an item left with Gemini reaches NEEDS YOU, as "Unsolved with Gemini for N runs:
...", when the same item (its hold id, specific to that item: the review row's date, pid and point; the Verification
row id; the log's orders and tab; for the one daily register coverage, block gap or queue count, its kind) was raised
on each of the last 3 days its source was read, that is its review row or Verification finding is still open on the
third run. Absent on a day its source was read, it is solved and its count starts again; a day its source was not
read leaves the count alone. The surfaced line carries the hold id as its key, so Chris's answer suppresses it on
later days. The counts live in the state's top-level "recon" block; a same-day re-run does not count twice.

Build writes `out/cards_rendered.json`; without one of the day, recon routes nothing to the cards (every such item
under NEEDS YOU, with a warning). Nothing routed out is dropped: every item keeps its key and is listed by route in `out/run_log.txt` (and in the
state's "recon" block, "log", for audit), with the culture lines that match no card. The "!!" lines are rendered by
build from the synthesis and `out/missing_cultures.txt` (so they must be in place before build, step 20), are
checked by checks_R (no dose, no dash, house style) and are never written by hand or invented.

Sections: NEEDS YOU (decisions only); SETTLED BY THE RUN (membership and room facts only, no clinical statements);
CHECKED, IN AGREEMENT; NOT CHECKED TODAY when any; RULES LEARNED FROM YOUR ANSWERS; the HOW TO ANSWER footer. Keys
are stable across days, so an answer keeps matching its item. Nothing sent is rebuilt: settling means only
`out/verification_requests.json`, rules (§7.4), "Applied as", fixed and run items, then post again; a clinical
correction is a run item and tomorrow's CHANGES (`AMENDED`), or §11 when Chris asks. Send it, even when NEEDS YOU is
"none". Separate from the Recap because the AMS app reads the Recap.

---

Consistency notes for the lead (other sections that mention these items; no change of rule, only wording):

- §6.5: "No record anywhere after 5 days: stays, run item ("no record after 5 d")" becomes "... stays as a pending;
  the cards show it as `!! Culture not updated`; run item tagged `[culture]`".
- §6.6: conflicts and not_applied are now rendered as "!!" lines on both cards (Recap and WhatsApp Handout), not
  only the Recap.
- §6.8: the WhatsApp Handout card ends with the toolkit's "!!" lines after the 4 to 6 WA lines; they do not count
  toward the 6 and are never typed into `WA`.
- §9.3: the push counts possible missing cultures from `out/run_log.txt` (cultures route) now that they are not in
  the email. (Superseded 07.12.2026: the push carries no culture count. Since 13.12.2026 there is no IDP Culture
  Alerts Drive file either: out/culture_alerts.txt is a local run log file and the email has VITAL CULTURES.)
