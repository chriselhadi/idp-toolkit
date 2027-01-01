# ID Daily Pipeline: send + verify procedure

Changed 08.09.2026 after a morning that pushed ~1.1 MB of text through the model,
almost all of it mechanical copying. Changed again 14.09.2026: handout as HTML email
body (no attachment ever again), compact recap, delta baseline = last SENT delta.

## Stage commands (28.11.2026): what the run executes

Since 28.11.2026 the daily run no longer types about forty commands by hand. The agent keeps every
MCP read and write (Gmail, Drive, Sheets) and the judgment (`in/roster.txt`, `synth_delta.py`,
`out/roster_out.txt`, the replies). Everything local runs through three stage commands, from `/tmp/idp`:

```
T=/tmp/idp/toolkit/idp/idp
python3 $T/run.py prep  --date YYYY-MM-DD [--as-missing] [--allow-orphans] [--skip-base] [--accept-chain]
python3 $T/run.py build --date YYYY-MM-DD --long-date "28 November 2026" [--coverage-warn]
python3 $T/run.py post  --date YYYY-MM-DD
python3 $T/run.py op         <ops.json> <k>
python3 $T/run.py chkw       <ops.json> <k> <readback.json>
python3 $T/run.py sendcheck  <sent_message.json> <field=file>...
python3 $T/run.py sendcheck  <sent_message.json> --recipient-only
python3 $T/run.py chaincheck in/chain.txt --date YYYY-MM-DD [--state in/state.json] [--accept-chain]
```

Each step prints one line (`  <step>: <result>`), its full output goes to `out/stage_logs/`. The first
failed gate prints `STAGE FAIL: <step>: <reason>` and exits 1: fix the input it names and run the
stage again (every stage can be re-run). A finished stage ends with `STAGE OK: <stage> <date>`.

**prep** (after the morning gather). Inputs in `in/`: the five ward docs `floors.json`, `icu.json`, `cardio.json`, `neuro.json` and `peds.json` (the
Pediatrics Handoff .docx; each one optional, a missing or failed read is a `[note]` run item; a Pediatrics row's
`group` is display only, match.py takes the group from `parse_bed(room)`; a Pediatrics row links by MRN (5 to 9
digits read, spaces or hyphens allowed; fewer than 5 or 10+ digits are not read and the row is flagged), never
changes membership, and owns its patient over a cardio/neuro row only when it linked by MRN) or `wards.json`,
`ams_spill.json`, `ams2_spill.json`, `edits_dl/`, `state.json`, `reg_Register.json` + `reg_History_*.json`,
`roster.txt`, `as_today.json` (or `--as-missing`), `as_yday.json`, `last_delta_sent.txt` (dd.mm.yyyy),
`email_today.txt`, `service_list.json`, `cultures.txt`, `cx_archive.json`, `cx_historical.json`, `reg_Verification.json`,
`feed_now/` (feed tabs, `review.json`, `rules.json`, `answered.json`), `recon_prev.txt`, `recon_reply.txt`,
`roster_yday.txt`, `chain.txt` (the stdout of `drive_state.py unpackchain`, saved as it printed), `state_chain.json` (unpackchain writes it next to `state.json`). Steps: feed snapshot (`in/feed_now` copied to `in/feed_before` before any feed
write), parse_wards, parse_ams x2 + merge, edits collect, state_merge --find (report only), regjoin2,
match.py, `out/day_updates.txt` and `out/app_handoffs.txt`, cultures.py, cultures_hist.py, idp10 base, idp11 vqueue
(written to `out/vqueue.txt`), idp11 review, `recon_reply.py prev` (builds `in/recon_prev.json` from
`in/recon_prev.txt`; an item without a key gets `"k" + sha1(text)[:8]`), recon_reply.py (when the reply
is not empty), `recon_reply.py promote` (writes `out/promote_ops.json` and `in/active_rules.txt`, the
rules that bind today's synthesis), svccheck.

Round 2 additions to prep (28.11.2026):
- **Feed read gate (T1, first step).** Every `in/feed_now/<tab>.json` of `patients antimicrobials micro labcx
  dailyreport changes evolution review rules answered` must exist, parse and have a header row (and
  `in/reg_Verification.json`, when present; from schema 8 also `wa off_list as_list` once the Feed Patients read has
  the AC/AD header). Otherwise `STAGE FAIL: feed reads: in/feed_now/<tab>.json missing |
  empty (no header row) | does not parse`, or `in/feed_now is empty`; nothing else runs and `in/feed_before` is not
  touched. Re-read the tab and run prep again. An empty directory is never a read.
- **State check (T4, T10).** `last run: state last_run_utc <UTC>` (or the fallback when the state has none). Then
  `in/chain.txt` against today: no `CHAIN OK` line, `in/state.json` not the chain's state, or a state dated today or
  later: `STAGE FAIL: chain check`. A `sha mismatch` or `not applied` line: `STAGE FAIL: chain check` unless
  `--accept-chain`, which prints `chain check: WARN (--accept-chain): ...` and raises a run item. A state not dated
  yesterday: `chain check: WARN: ...` and a run item. A fallback base: WARN (post writes a full base). Clean:
  `chain check: CHAIN CHECK OK: base X + n patch(es) -> state dated <yesterday> (yesterday)`. Without
  `in/chain.txt` only the state date is checked. prep's run items go to `out/run_items_prep.txt` (rewritten each
  prep); post adds them to `out/run_items.txt` for recon (`out/run_items_all.txt`). `run.py chaincheck` runs the same
  check alone: `CHAIN CHECK OK | WARN | FAIL`.
- **Base (T3, T8).** The NEW and READMISSION lines of idp10 base are printed (`  base: P0123 Name: NEW ...`). A failed
  base prints `base: FAILED (STAGE FAIL deferred to the end of the stage)`, every later step still runs, and prep ends
  `STAGE FAIL: base: ...`. `--skip-base` does not run the base at all (`base: SKIPPED (--skip-base)`): write
  `synth_base.py` by hand, the rest of prep runs as usual.
- **Re-run safety (T2).** A prep re-run never destroys judgment work: `synth_delta.py`, `out/review_replies.json`,
  `out/roster_out.txt`, `out/verification_requests.json`, `in/roster.txt`, `in/roster_yday.txt` are put back if a
  step changed them; "Applied as" and "Until" in `out/answered_rows.json` are kept by Key (rows no longer in the reply
  but already filled are kept); `proposed` (addrule) rows of `out/rule_rows.json` are kept, numbered after the tab and
  the new rows. Copies are left in `out/prep_keep/`. prep prints `preserved: <file> ..., out/answered_rows.json (n
  'Applied as' kept), out/rule_rows.json (n addrule row(s) kept)`.
- prep records the run's start in `out/run_start_utc.txt` (`<date> <UTC>`, first prep of the date only).

**build** (after `synth_delta.py` and `out/roster_out.txt`). idp10 apply (no "carried unchanged"),
validate_synth (`0 errors`; its `WARN [note] age:` lines become run items in
`out/run_items_build.txt`), idp10 evolve (`0 unexplained`), the coverage gate (below), id_list.py +
checks_R idlist/text, build.py (gate on `PREFLIGHT OK` and `BUILD OK` on its own stdout, not on
`run_status.txt`), recap_html.py, wa_handout.py (`out/census_wa.json` when present), checks_R text on
`recap_email.txt/.html`, `wa_handout.txt`, `delta2.html/.txt`, `id_list_email.txt`. The HTML handout
(`out/handout.html`, `build_html.py`) is no longer built: it has not been emailed since 23.10.2026 and
nothing read it. The reconciliation is not built here.

**post** (after the sends; with `out/feed/replies.json`, `out/review_replies.json` and "Applied as" filled
in `out/answered_rows.json`). First: `out/post_ops/` and the per-op files of an earlier post are deleted, and the
feed read gate (T1) runs on `in/feed_before` and `in/feed_now` (and `in/reg_Verification.json`): a missing or empty
read is `STAGE FAIL: feed reads: ...` and no op file is written; idp11 feed runs with `--strict` (FEED FAILED rather
than treating a missing read as an empty tab). post writes `state["last_run_utc"]` into `out/state_new.json` (T10:
the run's start from `out/run_start_utc.txt`, else now), prints `last run: state last_run_utc = <UTC>`, and the
next prep prints it: it is the "since yesterday's run" cutoff. ams_blocks, idp11 final, idp10 watch, backfill key (`in/bfq.json` when the
key is missing), idp11 feed (pre-write state from `in/feed_before`), idp11 schema, checkreg, vwrite,
reviewreply, verification requests (T6: `out/verification_requests.json`, a list of `{key, column, value_checked,
value_in_source, source, severity, note}` (optional `tab`, default `Register`) written by the synthesis for merge
requests and register corrections -> `idp11.py vrequests` -> C- rows in the Verification format (Found by Claude,
State open, the note after the source), appended after checkreg's rows with ids continuing them; `VREQUESTS OK`;
a request already open is not repeated; requests without a Verification read, or lacking key, column,
value_in_source, source or severity: STAGE FAIL), recon.py with every input (`--feed-dir in/feed_before`,
`--resolved` and `--learned` = this morning's tabs plus today's rows, `--evolution`, `--review`, `--run-log
out/run_log.txt --keep-state`; before the state patch since 29.11.2026, so its "recon" block travels with the state),
checks_R text `out/recon.txt`, then drive_state patch or a full base (T5: post decides; a full base
on a cold start, PATCH LARGE, or from `in/chain.txt`: 6 or more patches already follow the base, the chain fell
back to an older base (`chain: fallback to base X` / `chain: base X incomplete ... skipped`), or the chain's base
is dated today; `state base: FULL BASE: <reasons>`).

**State merge and the patch (23.12.2026).** The patch is built on the state the Drive chain unpacks to, never on an
edited `in/state.json`. `drive_state.py unpackchain ... in/state.json` also writes the same state to
`in/state_chain.json` and prints its sha256 on the `CHAIN OK` line. `state_merge.py` and `run.py absence-reset` edit
only `in/state.json`; never edit `in/state_chain.json`. post takes the file with that sha256 as the patch base, so a
merge travels as ordinary patch ops (the duplicate pid deleted, `merged` and the aliases set) and the next chain
replays. A full base, with the reason, when neither file has it (e.g. the state was unpacked elsewhere, copied in and
then edited, or `in/chain.txt` holds an older `CHAIN OK` line first), or when `in/chain.txt` is missing or has no
`CHAIN OK` line with a sha256. Test: `tests/test_patch_base.py`.

**Gemini disputes of a patient who left.** Since 01.01.2027 (Chris) a dispute no longer closes because its patient left the list
(`recon.AUTOCLOSE_OFF_ON = False`; one closed that way before stays closed), and a Gemini Review row with Resolved filled and
Escalated empty is never raised. Where this file says such a dispute closes, it describes the switch turned on.

**Gemini disputes after a merge (Chris 23.12.2026).** When an old record is merged into a newer one, its open Gemini
disputes follow it. prep's `out/review_open.txt`, the reconciliation email, the run log and the Short Points gate read
a row's pid through the state's `merged` map to the live pid (`state_merge.live_pid`, chains followed), and auto-close
judges the dispute by the live patient, so it closes when that patient is off service and stays open while Active. The
Gemini Review tab is never rewritten, replies go by row number, and keys keep the pid as written, so the count goes on
and an answered item stays answered (also when a run item left with Gemini, or
tagged `[gemini]`, now names the live pid; an untagged membership item is asked again under a new pid). One point (same
date, field, view and statement) in rows of both pids is one item. What was closed under the old pid
stays closed. `out/vqueue.txt` prints the Verification tab as it is. Test: `tests/test_merged_disputes.py`.

post then writes **`out/post_ops/`**: the Drive and
Sheets writes the agent performs, in order, one file each (`NN_<what>.json`: a list of `{range, values}`
update_values ops, or for `state_parts` a list of `{title, path, bytes}` create_file entries), and
`INDEX.txt`:

```
POST OPS <date>: perform in this order, after every send. ...
Targets: feed = IDP Feed <id>; register = IDP Discharge Register <id>; state = IDP_State folder <id>
chkw = after op k of file NN_x.json: get_values on the op's range, save it as in/readback/NN_k.json, then
python3 $T/run.py chkw out/post_ops/NN_x.json k in/readback/NN_k.json must print CHKW MATCH ...
NN | file | target | calls | verify
01 | 01_feed_ops.json | IDP Feed <id> | 4 call(s) | chkw; after the last op re-read the six tabs ... feedcheck: FEED MATCH
02 | 02_feed_schema.json | IDP Feed <id> | 2 call(s) | chkw
...
NN | NN_state_parts.json | IDP_State folder <id> | 4 file(s) | create_file ...; fileSize == bytes; drive part MATCH
```

INDEX.txt also says `Input mode: update_values with valueInputOption USER_ENTERED` (T9: a leading apostrophe makes
the cell text and is not stored; chkw expects it so and compares the read-back verbatim, so a read-back still showing
the apostrophe, i.e. a RAW write, is a CHKW MISMATCH) and `State: FULL BASE IDP State <date>, because: <reasons>` or
`State: patch IDP State Patch <date> on the morning's chain`; a full base's NN_state_parts.json entries carry the
titles `IDP State <date> (part i of n)` and their bytes.

**Culture alerts (Chris 07.12.2026: "stop sending alerts for non updated cultures; both kinds; the alerts go to the
Culture Digest session, not to the run's emails"; the Drive file was dropped 13.12.2026, see below).** build no longer renders a culture or test "!!" line on either card
(Recap text and html, WhatsApp Handout); the clinical "!!" lines (conflicts, not applied) stay. Culture items are those
the toolkit's router already classified as culture before this change, unchanged: the `[culture]` tag, or a line
starting "no record after N d", "possible missing culture" or "culture(s) not on file / not updated", and every line
of out/missing_cultures.txt; membership, chain and answer words still send an item to NEEDS YOU first, as before. The
synthesis agent tags every culture item `[culture]`; there is no new text classification. The only routing change:
such an item no longer falls back to NEEDS YOU when no card shows it; it goes to `out/run_log.txt` under CULTURE
ALERTS. A `[culture]` tag on other text still makes it a culture item (it goes to the alerts, not the email).
render_wa writes `out/culture_alerts.txt` (build), one line per alert:
`<room> | <name> | <kind> | <specimen or item> | collected <dd/mm> | d<n> | <source>`, no cap: kinds `Culture not on
file` (a line of out/missing_cultures.txt; source: where it was reported), `Culture not updated, no record after 5 d`
and `Test not updated, no record after 5 d` (pendings open 5 days or more; source: synth pending), `Culture not on
file, on no card: <reason>` and `Culture not on file, line not read (neither form)` (missing_cultures lines on no
patient), and `Culture alert, run item` for every run item the router sent to the culture route, verbatim, with room,
name, date and day count `?` and no de-duplication. A "|" inside a field becomes "/". The file holds patient names:
never chat or the repo. It never stops build or post: dashes are folded, the text is otherwise left as
written, and checks_R text on it is a warning line only. build keeps a copy as `out/culture_alerts_build.txt`; a run
item file it cannot read is a WARN (no run item lines). post first rebuilds the file with build's function
(`render_wa.py ... --alerts-only`, from out/missing_cultures.txt, the synthesis pendings and the culture run items;
nothing sent is rebuilt) and folds dashes the same way; when it differs
from build's copy, the run item `[note] out/culture_alerts.txt rebuilt by post differs from build's ...` goes to
`out/run_items_post.txt` (merged for recon). Any error in this step (an unusable cards_rendered.json, bytes that are
not UTF-8, a failed rebuild or write) is a WARN: build's file is kept, and the other post ops and INDEX.txt are written.
**No Drive file since 13.12.2026 (Chris):** post no longer writes `IDP Culture Alerts <date>` (no
`NN_culture_alerts.json`, no INDEX line, no verify step); `out/culture_alerts.txt` stays a local run log file (it holds
patient names: never chat or the repo). Old `IDP Culture Alerts` files on Drive are left as they are; the spec's
pruning list may drop the name. The email carries VITAL CULTURES instead (below).

**VITAL CULTURES (Chris 13.12.2026; structured rows only since review round 2).** recon.py (`vital.py`, with
`--archive in/cx_archive.json`, which post passes with every other input) adds a short section to `out/recon.txt`,
after SETTLED BY THE RUN.
- Seen: only structured culture rows of census patients, never free text: the Register's block culture rows
  (`in/reg_Register.json`: column 30 `dd/mm/yy Specimen`, its leading date the collection date; 31 the result
  Positive | Negative | Contaminant | Non finalised | Pending; 32 the organism; the block put on a patient by the pid in
  its Key) and Feed Cultures (Collected, Specimen, Organisms, Pattern, by pid; a row without a Collected date is never
  checked). The handoffs and Feed Micro are not read (free text; the same cultures reach the Register's columns).
- Positive: Register result Positive (dropped only when the organism field says negative, no growth, negative so
  far, sterile, normal or mixed flora, or contaminant; "Pending identification" keeps it positive), or Non finalised
  with an organism (an organism field reading as a result, those words or pending, is no organism); Gram-negative,
  Lactose-negative, Coagulase-negative or "carbapenemase neg" describe an organism; Feed Cultures with an Organisms
  entry.
- Vital: a positive row of a sterile site by the specimen field (blood, BC, H/C, hemoculture; CSF, LP, lumbar
  puncture, spinal or ventricular fluid, EVD, shunt; pleural fluid or thoracentesis; peritoneal or ascitic fluid or
  paracentesis; joint or synovial fluid, arthrocentesis, knee or hip aspirate; pericardial fluid), or a positive row
  whose organism (or the Feed's Pattern) names CRE, CPE, CRAB, CRKP, CRPA, KPC, NDM, VIM, IMP, VRE (any case),
  OXA-48, OXA-181, OXA-232, VanA or VanB, a carbapenemase (not "carbapenemase neg"), carbapenem R or resistant, or
  vancomycin resistant, any site,
  screens included. Never a culture: a virus in the organism or specimen field (CMV, EBV, HSV, VZV, influenza, SARS or
  COVID, RSV, rhinovirus, any virus or viral) or a specimen naming a non culture test (PCR, antigen, serology,
  galactomannan, rapid, toxin, cytology, BioFire, multiplex) without "cx" or "culture". MRSA, ESBL, AmpC, yeast or MDR
  alone are not vital. Undated rows are left out.
- One window: a culture collected in the last 14 days is checked against every row of the Daily Cultures Archive
  ('Finalised results' only, read by `cultures.read_archive`; no Flags reader), the Culture Digest the run read
  (`in/digest.txt`, whatever date it lists: the plain text email body read by `vital.read_digest_email`, DAILY REPORT
  rows, RESULTS BY PATIENT `Name (MRN n)` and `- [TAG] <specimen> (coll. dd/mm ...)` lines of every tag, INCOMPLETE,
  NO UPDATE lines; the WhatsApp form too; PENDING PER RECAP and CULTURE ALERTS lines are not records) and the daily
  Cultures files of the last 14 days (`in/cultures.txt`; specimens and Daily Report rows). A Daily Report row or a
  digest line without "coll." is dated by its file's or digest's date (see Matching). The run log gives the records read (archive,
  digest, daily files); recon warns when a digest was read but gave no record.
- Matching: same patient (MRN equal, leading zeros ignored; never when both MRNs are known and differ; without an
  MRN the same first and last name words, "Baby (X) Surname" read as X Surname (the naming the lists use for
  newborns), Mohamad/Mohammad/Mohammed, Hussein/Hussain, Ahmad/Ahmed as one; a one word record name, an INCOMPLETE
  line, when it is in the patient's name; a record that two census patients could be is nobody's, so siblings and
  twins never mask each other); specimen kinds that meet: a specimen field gives every kind it names (`kinds_of`:
  "Throat/nose" is throat and nasal, "Axilla/inguinal" axillary and groin; Blood, CSF, ..., Urine, Mycology,
  Respiratory, Throat, Genital, Ear, Eye, Bile with gallbladder, Stool, Catheter tip, Wound with foot, heel, toe,
  sacral, pressure, decubitus, stump; the generic words screen, swab, drain, fluid, aspirate, blood "sets" only when
  no specific kind is named; an abscess or pus at the axilla or groin is a wound, not a screen) and two specimens
  meet when any kind is shared (screen sites apart: rectal and perianal one site, axilla, groin, nasal each their
  own; a plain "screen" meets any site only on the Culture Digest, elsewhere only a plain screen). An archive or
  daily-file record holds a culture only on its decisive kinds: a sterile site culture only when the record names
  that sterile site ("Blood culture CVC" is not held by a "CVC tip", "Blood & urine" not by a "Urine"), a screen of
  several sites only when the patient's records within the tolerance together name every site (the archive files one
  site per row); a digest record holds a sterile site culture only by naming its own sterile kind (the kind the line
  shows), other cultures on any shared kind. A record's site word that the table lacks is its own kind (it meets only
  the same word, so it never holds a sterile site culture; the run log counts such digest records as "digest sites
  unknown" so the table can be extended), and so is a generic fluid that names its site ("Fluid (breast)"). Only an
  unspecified wording ("Site not specified", "Unspecified site", "sample not legible", "type not written", LIQ, "?")
  leaves a record without a kind, and a "site not on label" statement does so whatever else the text names
  ("Mycology, site not on label" holds any culture; "Mycology" alone is a named kind).
  A label note in any written form ("(...; label: pus swab)", "(labelled Pus Swab)", ', label "Pus Swab"') is not
  read as the site when the rest names one; a Culture Digest record keeps every screen site it names even beside a
  wound word ("Pus swab, axillary"), and a generic digest fluid naming no site ("Drain fluid") holds a pleural,
  peritoneal, joint or pericardial fluid culture (never blood or CSF); archive and daily records keep the
  same-sterile-site rule. Sterile site synonyms: cerebrospinal;
  chest tube, empyema; PD fluid, PD effluent, dialysate; "set N", aerobic, anaerobic and paediatric bottles read as
  blood only when nothing else is named ("Ascitic fluid (aerobic bottle)" is peritoneal fluid), a text starting with
  "set" is a blood set ("Set 1 (L arm)"), and a bare "bottle" is not blood. Wound also covers leg, thigh, calf,
  arm, hand, finger, coccyx, buttock, gluteal, knee and hip surfaces (a knee or hip aspirate, fluid or tap is joint
  fluid); KT is a catheter; a shunt tip is a catheter tip, not CSF; "blood pressure" is not blood. Collection date
  within 2 days either way.
- A culture on a recent Culture Digest is never questioned: a dated digest record of the patient within 2 days holds
  a culture without a kind ("Isolate"), and a digest record whose site is unspecified ("Site not specified") holds
  any kind.
  Elsewhere an Isolate is held only by a dated record without a kind, and a record without a kind holds nothing else.
- A record without a date holds nothing. A Daily Report row or digest line without "coll." takes its file's or
  digest's date (2 or 4 digit year; today when the digest header has none), an archive row without a Collected date
  its Sign-off, else First reported date; a date taken from a report holds only cultures collected on or before it.
- A row naming several cultures ("Blood cx + Urine cx", "Blood cx, Urine cx & CSF cx", split at &, +, ;, "," and
  "and" outside parentheses) gives one vital culture per sterile culture it names, each held only on its own kind;
  with a carbapenem resistant or VRE organism also one per other culture (the screen sites of the row together as
  one screen). A specimen in a blood culture bottle is that specimen ("Pleural fluid in BCx bottles" is pleural fluid,
  "Pus in BCx bottle" pus); a line named without a tip ("CVC", "Central line", "Port-a-cath", "A-line") is blood drawn
  through it; pus of a sterile site ("Intra-op peritoneal pus") is held on the Culture Digest also by a pus or wound
  record that names no other body site. A generic fluid naming a body region reads as its sterile fluid ("Fluid
  (chest)", "Fluid (left side)" pleural; "Abdominal fluid", "Fluid (pelvic)" peritoneal; "Fluid (left knee)" joint;
  "(bottle)", "(aerobic)" nothing); only a genuine non-sterile site ("Fluid (breast)") is its own kind, and a drain
  fluid culture naming no site is held by such a digest record. A plain digest screen also holds a throat culture.
- One line per culture (one patient, one kind, each screen site its own, collection dates within 2 days of its first
  date; every source once; the resistance word, the strongest when sources differ, is a label, not part of the key):
  `<room> <Name> | <kind> | collected dd/mm/yy | seen in the Register, the Feed [v<8 hex>]`; the kind is a fixed
  label, so no dose and no dash reaches the email (checks_R text gates it with the rest). Informational: not under
  NEEDS YOU, not numbered, not in the NEEDS YOU counts or keys; the key `v` + 8 hex of sha1(pid | kind | first
  collection date) stays the same from day to day.
- **Answering:** Chris dismisses a line by replying `v1a2b3c4d: <answer>` (any line starting with the key), or by
  writing under the quoted line; `recon_reply.py` reads it (prev keeps the lines as "vital"), writes it to
  `out/answered_rows.json` like any item (fill "Applied as"), and recon leaves a key in Answered Items out the next
  day. An unknown v-key, or an answer under a quoted line whose key is unknown, is unparsed; a line starting with a
  v-key never answers a NEEDS YOU item. `recon_reply.py prev` ends NEEDS YOU at the section heading.
- The section is left out when nothing is listed, and when the archive was not read (no `in/cx_archive.json`, or no
  SID header row); the run log then says "VITAL CULTURES (email, ...): not checked, ...", else how many lines, seen
  and on record.
- Accepted misses: a new positive within 2 days of a record of the same patient and kind (an earlier negative masks
  it); a Feed Cultures row without a Collected date; a Register row still Pending or Non finalised without an
  organism ("flagged positive" in the notes only); a culture written only in a handoff or the synthesis; an organism
  or resistance named only in the antibiogram or notes columns ("Mero R"); a specimen naming a test word without "cx".
- The `[culture]` run items and the missing_cultures lines stay in the run log under CULTURE ALERTS, as before.
  Tests: `tests/test_vital_cultures.py` (in run_e2e.sh; with no arguments it runs V1 and V2 on its own; `VITAL_ALL=1`
  lists every failure), with a differential against `pinned_tree.BEFORE_VITAL_CULTURES`: post on the stage is
  byte-identical once the culture alerts file and the section are taken out.

Order: feed_ops, feed_schema, register_schema, verification_rows, verification_requests, verification_replies, review_replies,
answered_rows, rule_rows, undo_ops, rule_promote, short_points, state_parts (files with no op are left out; no culture_alerts
since 13.12.2026). The ids
come from `in/targets.json` (`{"feed": ..., "register": ..., "state_folder": ...}`, written by the agent,
never committed). `run.py op <file> <k>` prints op k. The per-op files (`out/feed/ops.json`,
`vrows_ops.json`, `vreq_ops.json`, ...) are still written.

**Send verification (T7).** After each send, `get_message` the sent email, save the result, and run
`python3 $T/run.py sendcheck <sent_message.json> subject=<file> plaintextBody=<file> [htmlBody=<file>]`: one line per
field, `EXACT` (byte-exact), `EQ_mod_trailing_ws` (only line endings and trailing blanks differ), `EQ_mod_transport`
(12.12.2026: also the readback's transport changes, on both sides alike: `&#39;` and `&#x27;` read as `'`, a no-break
space (U+00A0, `&nbsp;`) as a space, and an interior run of spaces of the file that the readback shows as one space;
indentation, every other character and a run longer in the readback still differ) or `DIFF` (with the first
differing line) or `MISSING`; `SENDCHECK OK: n field(s)` when none differs, else `SENDCHECK FAIL` (exit 1).
A field is a key of the result at any depth, or a `{name, value}` header (e.g. `Subject`).
Since 07.12.2026 sendcheck also enforces the recipient rule on the same readback, so it is the live recipient guard.
Save the readback as `in/sent_<n>.json` inside the run dir: the recipient is looked up from the run dir derived from
that path (the parent of the readback's folder), in its `in/recipient.txt`, otherwise from `IDP_RECIPIENT` (when both
are set they must agree; `recipient.py`). The rule: the configured recipient and nobody else. sendcheck checks every
recipient-bearing form of the readback, at any depth and through wrappers such as `{"message": {...}}` or `payload`:
the RAW MIME (`raw`: one `To` header naming the recipient; no Cc, Bcc, Resent-*, Reply-To or Apparently-To; any
X-Original-To, Envelope-To or Delivered-To names only the recipient; a header name with whitespace or a control
character fails); `{name, value}` header lists and single header objects (the same rule; an element without a
value fails); every key named like a recipient, after lowercasing and dropping `-` and `_` (`to`, `toRecipients`,
`recipients`, `xOriginalTo`, `envelopeTo`, `deliveredTo` or any name containing `recipient`: at most one address, the
recipient, and `to` / `toRecipients` / `recipients` must hold it; `cc`, `bcc`, `ccRecipients`, `bccRecipients`, `replyTo`, `resent*`, `apparentlyTo`: no address at all),
headers dicts included; a null value counts as absent and booleans or numbers are ignored (`isReply: false`); and
`addressDisplayNames` (a list; each entry's `emailAddress`, `address` or `email` is the recipient or the message's
sender; any other shape fails). A failure prints `SENDCHECK FAIL: recipient <why>` (exit 1). A readback with no raw
message, no `To` header and no `to` / `toRecipients` / `recipients` field fails closed (`recipient fields missing`),
as does a missing or invalid recipient configuration. A passing message prints exactly what it printed before.
For the recipient rule alone (a RAW readback has no field to compare), run
`python3 $T/run.py sendcheck in/sent_<n>.json --recipient-only`: `SENDCHECK OK: recipient` (exit 0) or
`SENDCHECK FAIL: recipient <why>` (exit 1).

**Membership (rule B, Chris 28.11.2026, match.py).** The service is today's roster plus everyone on
yesterday's list. A patient leaves ONLY on (1) a fellow removal in the app (service list `removed[]` or
the app final note, unless the fellows put them back later), or (4) absence from every patient source on 2
complete runs in a row (below). Rules (2) and (3) are gone (Chris 14.12.2026: "the active patient list is the
AMS app's latest edit (service list plus edit files) taken as is; do not drop patients based on the ID Active
Patients email"): an update email never removes anyone, neither a signed off / signed out line nor a roster
block that omits a patient. The email stays a source for additions, `(new)` tags and re-entry (below); an
email may carry a `=== <ISO time>` line, else it counts as received today. Before that, absence only flags
`possibly gone: <pid> absent from AS list, handoffs and emails` (kept on).
A removed patient re-enters when a source dated after the removal names them for ID: standing therapy
new on the AS list, a handoff Cs ID / UC ID row dated after the removal, or an update email naming them
(not a sign-off line): `re-entered: <pid> <source>`. All of these are in `out/flags.txt`.

**App removals stick (Chris 10.12.2026, match.py).** Rule (1) reads `removed[]` of today's service list and
of every other service list file since the last run (`in/service_lists/*.json`, saved by the gather step;
`run.py prep` passes them as `--service-lists`), plus the app edits whose Plan starts "Final note on leaving
the ID list" (`--edits in/edits.json`). A removal counts from the start of the last run's day (Beirut). An
entry names one record: by pid, else MRN, else every name word in order; an entry that fits more than one
record removes nobody (`[note]`). A patient removed in the app never re-enters by a handoff row, an AS
order, an update email or the roster: each of these is evidence, and the record gets ONE
`[membership] ... removed in the app <dd/mm>; <evidence>: kept off the list; re-add?` run item per run
(the strongest evidence first: handoff row, AS order, update email, roster line), each kind once per
removal (memos `asked_<kind>` / `asked_<kind>_on`, set at the end of the run from the questions sent). The
way back is a re-add in the app: a service list `patients[]` entry updated after the removal. Since
16.12.2026 that is a NEW admission (Chris: a patient back after a sign-off is a new consult or under our
care, never a continuation): the earlier record is closed (`superseded_by`, skipped by name, MRN and service
list matching) and a new pid opens (`readmitted_from`), with `re-entered: <new pid> re-added in the app
(service list <date>): a new admission after sign-off (earlier stay <old pid>, signed off <dd/mm>)`. A
same-day re-run from the run's own state restores the removal fields first (`run_prev`), so it repeats the
run (and reuses the record its first run opened).

**Removed with a Cs ID tag: settled (Chris 19.12.2026, match.py).** A patient removed in the app (any removal the
run knows: `removed[]` of a service list since the last run, an app final note, an app plan note signed off, or an
earlier removal kept in the state) who still carries a Cs ID / UC ID row in a handoff was given a plan by ID: no
follow-up. No `[membership] ... re-add?` run item and no Pediatrics `[membership] Pediatrics Handoff row ... followed
by us?` item for them, and they stay off the ID list. The run writes one settled flag line per patient instead, a
membership fact only (for `out/fixed.txt`): `not re-entered: <pid> removed in the app <dd/mm>, still tagged Cs ID
(<doc> handoff): settled, no question, not on the ID list (Chris 19.12.2026)`. Adult rows: the AS order or update
email evidence of the same patient is not asked either (Chris's call: an email line next to a stale tag stays silent).
Today's question stays when a roster line names them, or on a new admission (since 20.12.2026 an AS newcomer by repeated orders is back with no question, below): a handoff row's own DOA, or the admission
date of the patient's row on today's AS list (by MRN, or the record the AS step matched by name when the record has
no MRN yet; for a Pediatrics row, the AS row with the row's MRN), on or after the removal day (a DOA on the removal day is a new
admission). The DOA's year is read (also after a blank: `18/12 2026`, but only a
20dd year within a year of today; `18/12 2130` is a time, read as yearless 18/12) or, when missing, inferred (this
year, last year when the date would be more than 2 days ahead; a 29/02 with no day last year is unknown). A yearless
`DOA: 18/12` in a handoff (adult or Pediatrics) is kept by parse_wards in its own row field `doa_noyear` (the `doa`
field is unchanged), read only by this rule: a DOA on or after the removal
day either way is a new admission. A row with no known DOA (none, unreadable, or a yearless DOA that falls before the
removal) is the same stay only when the removal is at most `SAME_STAY_UNKNOWN_DAYS` (7) days old; after that it gets today's single question. A DOA more than
`SAME_STAY_MAX_GAP_DAYS` (150) days before the removal day is read as unknown (a new-year slip such as `10/01/2026`
typed for `10/01/2027`). A row copied over from an old stay with its old DOA cannot be detected unless the AS list
shows the new admission. A Pediatrics row whose name clearly is not the record's (name similarity under `NAME_MRN_SIM`
= 0.34, the Registry.find threshold) is never settled by its MRN, and neither is a record closed by a readmission
(`superseded_by`). Blanks around the DOA
separators are read (`18/ 12/2026`). No settled line is written beside a question or a Pediatrics `followed by us?`
item for the same record. Known limits: a DOA typed with a future year, or a December DOA typed with the new year in
January, is a date in the future and reads as unknown: the same stay within 7 days of the removal, today's question
after that. A service list `patients[]` entry after the removal brings them back as before. A signed-off patient is still followed in the "Not on the ID list" block
(`cs_id_offlist`, `signed off: ... still in ...`), unchanged. Pediatrics rows are matched to a removed record by
MRN only; a person removed from the list who never had a record (no pid, and no MRN in a `removed[]` entry of this
run) cannot be recognised and is still asked.

**Removed patient new on the AS list: back, no question (Chris 20.12.2026, match.py).** A patient removed in the app
on an earlier run (any removal the run knows, as above) who comes back NEW on today's AS list by repeated orders
(`match.as_repeated`: a standing order, or two once-only orders of one drug on different days at most 2 days apart) goes
back on the ID list with no question. New means no AS row of theirs on yesterday's list at all, once-only rows included
(stricter than match.py's newly for other patients): a once-only order renewed every day is never new and keeps the one
re-add question per removal (the conservative reading; Chris may widen it later). The repeated orders test reads only
today's orders that START AFTER the removal day: an order of the earlier stay started on or before it never brings anyone
back (a death or a discharge with lingering orders). The AS row must match the record by MRN: a match by name (a record without an MRN, or another MRN)
keeps the question. It is a NEW admission, as for
a re-add in the app: the earlier record is closed (`superseded_by`, `archived_reason` `readmitted as <new pid>: back on
the AS list <date> after removal in the app`) and a new pid opens (`readmitted_from`; its packet carries the `NEW
ADMISSION after sign-off` line), added as any AS newcomer (`new on today's AS list, added (<pid>)`, (new) when no handoff
row names them: the census (new) rule), with one settled line for `out/fixed.txt`: `re-entered: <new pid> back on the AS
list after removal in the app <dd/mm> (Chris 20.12.2026)`. No `[membership]` run item: a roster line, an update email or
a Cs ID row naming them the same day asks nothing (their evidence for the closed stay is dropped, and so is the `not
re-entered: ... on today's roster` line), nor does an app plan note for the closed stay. A same-day re-run reuses the
record its first run opened; when the rule no longer fires on the re-run (a corrected AS list, a newer removal read),
that record is deleted (the earlier stay's fields come back with `run_prev`), so no second record of the patient stays. Unchanged: a roster line alone, a Cs ID row alone (settled or asked, as above), a single
dose, a patient on yesterday's AS list whatever new order starts (an oral step down after a sign-off by plan text stays
off), repeated orders started on or before the removal day (the question as before), a match by name only (the
question as before), a removal today (`removed today ... kept off`), and a removal read this run that is newer than
the record's (removed again: the question as before). Which rule wins: the AS newcomer re-add,
whenever the repeated orders test passes; the Cs ID tag rule's question for an AS admission date on or after the removal
day stays only where the orders test fails (a single dose).

**Newer record: an update email never reopens the old one (Chris 22.12.2026, match.py `newer_record`).** When an update
email names a removed patient who has a newer record, the old record stays closed and the run writes one settled line, a
membership fact only (for `out/fixed.txt`): `not re-entered: <old pid> an update email names a patient who already has the
newer record <new pid>, settled, no question`. Newer: the record that replaced it (`superseded_by`, when still in the state),
else one first seen later with the same MRN and a like name (`NAME_MRN_SIM`, the names and aliases of both; a one-word name
or alias never counts). The steps are followed to the end of the chain, or to the first live record: the settled line names
that final record. It holds when the final record is itself off the list: that record alone is read for re-entry, under its
own name or that of any earlier record of the chain (an app removal: the re-add question, as above). Unchanged: a namesake with no MRN on
either side, and an old record removed in the app (its re-add question).

**Newer record: a roster line, AS row or handoff row goes to it too (Chris 22.12.2026, match.py `Registry.newest`).** When
one of these rows matches an old record off the list (`Registry.find`: MRN, exact name or close name), it goes to the
patient's newer record (`newer_record`, above), so one patient never holds two pids: a live newer record takes the row; one
off the list re-enters by the rules above, under its own pid (an app removal: the question, or a new pid when back new on
the AS list, PR 74's rule on that record). Once a row went to a record on the list, the
patient's old records removed in the app are no longer followed as signed off (`so_gone`), from the day after their own
removal. Forwarding is flagged, not asked: when the row's name is not one the newer record carries, or a handoff row's name
scores under 0.5 against it (its text then reaches no packet), the run writes one line per row name and run in
`out/flags.txt`, `read as <pid> (<name>): a row names '<row name>', which matches the old record <old pid>: check the MRN if
two patients`, for the synthesis step to judge; none beside a settled line of that record. It repeats daily for a handoff
row and for a record off the list; a roster or AS name on the list becomes an alias and is flagged on the first day only (a
same-day re-run flags it again, state `read_as`). A wrong merge of two relatives on one mistyped MRN shows there; the way
out is to correct the MRN. The old record keeps the row when: the row's MRN is not the newer record's (a
namesake); a handoff row under a close name states an age over 1 year from the newer record's and fits the old one's; the chain ends on a closed stay whose successor is no longer in the state; or the old record was removed in the
app and the newer one is off the list for another reason, or was removed in the app earlier (an app removal sticks: the
question about the old pid, or a new pid). An MRN shared by two names that are not alike stays two patients. Known limits: a
live record with no MRN is never the newer one, so an AS row carrying the old record's MRN still reopens the old record
beside it (the likeliest in practice); nor is a record first seen on the same day as the old one, or a live one first seen
earlier.

**Membership rules (Chris 16.12.2026, match.py, state_io.py).**
- Sign-off by plan text: only the record's latest plan edit in the window is read. "Signed off" (not "signed
  out") said by ID is an app removal on the NEXT run. It does not count under a negation or condition word in its
  sentence (not, never, no, nobody, if, once, when, until, unless, before, be, plan to; after it: pending, awaiting,
  until, after, unless, tomorrow, previously, in error, on hold, wrong patient, reversed, f/u, follow up,
  continue to monitor or continue monitoring in the sentence, if, when,
  once only up to the next comma, so "Signed off, call back if fever" counts), when the sentence ends in "?", with
  "no" right after it ("signed off: no"), after "by <service>" or "from <service>" other than ID ("Signed off from
  ID perspective" counts), with a non-ID subject ("Surgery signed off"), or when the same note later says ID is
  involved again (re-consulted, re-involved, re-opened, new consult, consulted or seen again, still or continue to
  follow, resumed, restarted, readmitted, back on or under ID, and the like). So "Signed off, f/u BCx" and
  "Signed off, but continue to monitor" are the question, never a removal. Known gaps, all the cheap direction
  (they become the question, pinned in tests/test_membership_rules.py): "Fellow signed off", "Attending signed
  off", "Dr X signed off", "ID signed off after discussion with team", "Signed off pending nothing", and an
  outpatient or clinic follow-up in the same sentence ("Signed off, will follow up in clinic", "Signed off, will
  f/u as outpatient"); a follow-up in the next sentence ("Signed off. F/u BCx") still counts. A note dated today (Beirut) waits, flag `signed off in the app plan <dd/mm>:
  <name> (<pid>) leaves the ID list on the next run`; the next run archives it `removed by a fellow in the app (plan
  note signed off <date>)`. Text that does not count, and other departure words, stay one `[membership]` plan note
  question. A note under a pid closed by a readmission follows `superseded_by`. An update email still never removes
  (14.12.2026): only the app's own files do.
- Signed off is not gone: a record removed in the app today, or removed earlier (not yet archived: no archive
  note sent, not registered) and carried today by a patient
  source (any handoff row, dated or not; today's AS list, any order; an update email line that is not a
  sign-off line; a roster line), is listed in `census.cs_id_offlist` with `doc` = `signed off` (a SIGNED_OFF
  line, the final ID plan only, at the Recap foot), flag `signed off: <pid> removed in the app <dd/mm>, still
  in <sources>`; never on the census, the ID list or roster_out. No day limit. Absent from every source: flag
  `signed off, absent: ...`, counted like the absence drop from the run after the removal; after 2 counting
  runs `gone: <name> (<pid>): signed off <dd/mm>, absent 2 runs ...` and one settled run item `[note] Signed
  off, absent from every patient source (settled): ...`; then frozen (`so_gone`). The archive note (and so the
  Register leaving entry) waits until then; the record is never purged meanwhile, keeps its final `id_plan` in
  the slimmed state, and keeps its Feed Patients row as `Off service` (idp11). The Register and the Feed are never
  membership sources. The Register is the primary database (Chris 16.12.2026): when a current admission does not add
  up, the run consults it every time before deciding. That is spec only: match.py reads no Register data.
- AS newcomer: a patient new on today's AS list is added only for orders repeated within 48 hours: a standing
  order, or two distinct once-only orders of the same drug (today's list, or yesterday's and today's
  together; without in/as_yday.json, the state's AS snapshot, which keeps each ONCE-ONLY order's drug, once,
  start and number: standing orders are left out to keep the state small) starting on DIFFERENT calendar dates at most 2 days apart (the same day is one dose event) (distinct: another order number, else another start date
  or description). A single once-only order stays in `census.single_dose` (`match.as_repeated`). Once-only
  orders given day after day are added once (no daily `added` or (new)); for a patient removed in the app they
  are one re-add question per removal (an AS row yesterday: not new for the AS newcomer return of Chris
  20.12.2026, below the Cs ID tag rule).

**Absence drop (Chris 10.12.2026, match.py: "drop every patient dropped from the app. Otherwise, yes, 2 runs").**
A census patient on none of today's patient sources on 2 complete runs in a row is dropped on the second.
Any mention is presence: a row in any handoff doc (dated or not, however old), a row of today's AS list (MRN
or name), today's roster or a service list `patients[]` entry read this run, or an unquoted line of an update
email of the last 4 days that is not a sign-off line. A patient the app still lists is present
through the roster or the service list; stale handoff tags no longer keep anyone on, since app removals stick.
The drop: archived `absent 2 runs`, `removed: <name> (<pid>): absent 2 runs ... (since <dd/mm>)` in
`out/flags.txt` (copied to `out/fixed.txt` like every `removed:` line) and one run item `[note] Dropped from
the ID list (settled): <room> <name> (MRN <mrn>): absent 2 runs from every patient source since <dd/mm>`. An app
plan note question about the same patient on that run is withdrawn (one line per patient). A patient dropped for
absence who is named again (a roster line, a service list `patients[]` entry, or a re-entry source of rule B)
is back, with one settled flag line `re-entered: <pid> ... (back after absence drop)`; no re-add question.

A run counts for a patient only when every source looks complete (at least 0.6 of its baseline):
- today's AS list: not missing, dated after the last list, at least 0.6 of its patients;
- the roster and the service list `patients[]`: against their last good counts; a missing, empty or unreadable
  roster or service list pauses the count;
- every handoff doc the patient needs: the four adult docs, the docs of the patient's last rows, and the
  Pediatrics Handoff for a paediatric patient or one whose docs are not known. A failed read counts as missing.
  A doc's baseline is the larger of its largest row count over its last 5 good reads and the census patients
  last seen in it (those already counted absent left out); a short read never enters the history.

A short, empty, stale or missing source pauses the count (`absence count paused: ...` flag and `[note]`, while
someone is being counted); presence in any source resets it. Seeding: a doc with fewer than 3 good reads cannot
count a run (the patient is recorded at 0), and while an adult doc is seeding the adult docs together must reach
0.6 of the largest total known (at first, the last run's `run_stats.ward_rows`).

A source that pauses the count on 5 runs in a row (read short, or missing, failed or empty) gives, while a census
patient is absent from every source, one `[note] Absence count paused: <source> ... for <N> runs (since <dd/mm>);
fix the source or edit the roster; if it is smaller for good: run.py absence-reset --doc <doc>` per run (no
patient names). There is no way to retire a doc: a doc that is missing or failed keeps pausing until it is read.
When a source is smaller for good, run `python3 $T/run.py absence-reset --doc floors|icu|cardio|neuro|peds|roster|svc
[--state in/state.json]` before prep (`ABSENCE RESET OK: ...`). For a handoff doc it clears the doc's good reads
and the census patients' memory of it, takes its recent short size as its floor, and drops `_ref` (the adult
docs together are then gated against the last run's rows, as on a first run): the doc seeds again, and the
patients who need it count only after 3 good reads. For the roster or the service list it clears the last count.

State: `absent_runs` {pid: [n, last counted day, first absent day]} and `absent_slots` {slot: good reads (last
5); `_ref`: the largest adult total; `_docs`: each census patient's last docs; `_lists`: the last good roster and
service list counts; `_short`: sources pausing on consecutive runs, with the rows of their short reads; `_reset`:
a reset doc's floor until it seeds; `_on`, `_was`: the day and the morning snapshot of all of it, the count and
the last AS list}. A same-day re-run, with the same or other inputs, recomputes from `_was`, so it gives what a
first run on its inputs would. An app-removed patient is off the census and never counted.

**AS gate on a quoted list and the reply guard (13.12.2026, `as_gate.py`, `parse_as.py`).** A list whose rows
come only from the quoted part of a reply or forward (`source=inline html (quoted part)`) is dated by the quoted
message's own header, never by the reply's Date header or its `Re: AS List <today>` subject. parse_as cuts the quoted
part at every quoted header (`From:` and `De`/`Von`/`Van`, a forwarded-message line, `On <date> ... wrote:` and
`Le`/`Am` forms) and at every quote marker; the table takes the date of the header its own piece starts with (or of
the header-only piece just before a marker, as Gmail's `On ... wrote:` before its blockquote). The machine-written
`Sent:`/`Date:` (or wrote-line) date decides, read as written; a quoted subject dated otherwise is noted, not trusted
(replies into old threads keep stale subjects). Fail closed: a header block of fewer than 3 lines (a signature
`From:/Date:`), a second dated header line, or text above the table in a piece of its own (another language's
header, an attribution) leaves the list undated. parse_as writes the date as `list_date` and the evidence under
`quoted`. AS GATE OK only when that date is today. Otherwise `AS GATE WAIT` (exit 3): quoted from another day (`list
quoted from <date>, not today`, even when byte-identical to yesterday's list), no readable date (other languages'
month names, a US-style 12/13/2026), or a nested quote of unknown form.

Reply guard: a message is a reply or forward when it has an In-Reply-To, References, Resent-Date or Resent-From
header (a gateway re-send), a reply/forward
subject prefix (`Re:`, `RE:`, `RES:`, `RIF:`, `R:`, `Fw:`, `Fwd:`, `TR:`, `WG:`, `AW:`, `RV:`, `SV:`, `VS:`, `I:`, `ENC:`,
`VB:`, `Doorst:`, `PD:`, Arabic `رد:`, `إعادة توجيه:`, `تحويل:`, after any `[EXTERNAL]`-style tags), a forwarded message
attached (message/rfc822), or in its body an `On ... wrote:` line (and its localized forms), an original or
forwarded-message line, or a quoted header block (consecutive label lines with a From, a Sent/Date and a Subject
label, also in French, German, Dutch, Italian, Spanish and Arabic). A bare `<blockquote>` (Gmail indent), a lone
`From:`/`De:` line, From/Date lines without a Subject (a list footer, a letterhead, a report header table), a rule of
underscores or a `--- x ---` line are not evidence: an original message with them is read exactly as before (no false
WAIT on an original). A table inside a mail client's reply/forward marker (any quote marker but a bare `<blockquote>`:
`divRplyFwdMsg`, `appendonsend`, `gmail_quote`, an Outlook border-top, Outlook for Mac and Thunderbird containers, a
`<blockquote type="cite">`) is always a quoted list, dated by its own quoted header whatever the subject or header
language; with no readable date it WAITs. A list labelled `quoted part` never takes the received-today rule, except a
bare `<blockquote>` in an original message (`quoted.original` in as_today.json), which is read as before. parse_as writes the evidence as `reply`. For a reply or forward an inline or
plain-text table outside the quote is not taken as today's list: `AS GATE WAIT: reply or forward without an attachment
dated today or a readable quoted date: fetch the attachment or wait`. A pharmacist's own list e-mail is an original
message or carries an attachment; a reply with only an inline table needs a human look, the run then searches again
and at 08:00 goes to `--as-missing`. Attachments keep their ranking and acceptance (an xlsx in a reply still passes),
and an original message with its own table is unchanged. A list inside a forwarded message (message/rfc822 part) is
dated by that message's Date (`forwarded` in as_today.json) and passes only when that is today. Always download the
attachments the message lists (spec rule, added separately). An as_today.json parsed before this rule WAITs when its
source is a quoted part and its subject is a reply's.

Known residual risks (not handled): an original message that pastes yesterday's table under a signature dated today;
an attachment whose filename carries an older date (it still ranks above a quoted table); an undated .htm attachment
in a reply.

**AS list deadline (rule C).** No AS list by 08:00 Beirut: `run.py prep --as-missing`. match.py takes
rooms from `in/as_yday.json` (or the state's last list), changes no membership from it and computes no
delta; build.py renders the one-line Delta Report `AS list dd.mm.yyyy not received by 08:00; delta follows
when it arrives`, and the state keeps `as_missing_days`, so the next run's delta is taken against the
last list consumed and names the missed day. A list that arrives later the same morning: run prep again
without the flag.

**Age (Chris, 30.11.2026, match.py).** A patient's age always comes from the pharmacy AS list (the parsed
`in/as_today.json` rows; with `--as-missing`, the last list), matched by MRN whenever the MRN is known (both sides
compared as digits without leading zeros), else by the AS pass's name match. It wins over the ward handout, the AMS
workbook, the service list and the synthesis text. It is set after the handoff Cs ID / UC ID step, so a rule B
re-entry gets it too. The census records `age` and `age_source` (`AS list (MRN)`, `AS list (name)`, `one-liner`
when the AS list has no usable age for the patient, so the age stays as given, or empty). The first number of the
AS cell is the age in years (`72 Years 3 Months` and `72Y 4M 3D` are 72); an age whose first number is in days,
weeks or months (`15 D`, `3 mo`) or is under 1 year (`0 Y 10 M`) is not a year count: the raw cell stays in
`as_age` and the age stays as given. An AS row matched by name that carries another MRN gives nothing: no room,
age, admission date, CrCl or orders (`AS row matched <pid> by name carries another MRN ...` in `out/flags.txt`);
those come from the row with the patient's own MRN when there is one. A handoff row with a similar name whose
stated age is more than a year off the AS age is kept apart (not linked), and `out/flags.txt` says `age: <pid>
<name>: a <doc> handoff row with a similar name states age <n>, the AS list says <m>: kept apart ...`: if it is
that patient, the handoff age is the wrong one. The packet says `AGE: <n> (<source>; ...)`; the Feed Age column
takes the AS age, and the AMS block's Age cell is corrected to it when both read as whole years and differ (`70 Y`
against 70 is no change; a finalised block, a cell like `10 mo` and ages under 1 year are left alone; the block
logs `Age from the AS list (was <n>)`). validate_synth prints `WARN [note] age: <name> (<room>, <pid>): one_liner
says <n>, the AS list says <m> ...` when the one_liner's age prefix differs; build writes those lines to
`out/run_items_build.txt` (rewritten each build, never a failure) and post puts them in `out/run_items_all.txt`
for recon. Correct the one_liner prefix in `synth_delta.py` and run build again; the Recap and WhatsApp renders
print the one_liner, so they follow.

**Learned rules (decision D).** A `RULE:` line binds at once (Status `active`). A rule drawn from a
plain answer is added with `recon_reply.py addrule out --date D --from <item key> "<rule>"` as `proposed`;
recon.py lists it under RULES LEARNED with "binds tomorrow unless you reply undo"; the next prep promotes
it (`out/promote_ops.json`) unless the reply undid it. Only active rules bind: `in/active_rules.txt`
(python: `recon_reply.active_rules(rules.json)`).

**Coverage gate (decision E, review item 11).** `coverage_gate.py` (also `idp10.py coverage`): every
dated fragment (today or yesterday) of the ward-doc lines in `out/day_updates.txt` and of each app
write-up, and every final culture row of the current admission (negatives when they are 3 days old or
newer), must show in a rendered field of the patient's synth entry or WA lines, or be waived in
`synth_delta.py` with `WAIVED = {pid: [{"item": <source text or a distinctive part>, "reason": ...}]}`
(apply carries it into synth.py). Matching is tolerant: the date (plus or minus one day) and one key noun
(specimen, organism or its abbreviation, drug stem, imaging, procedure, event), or half the key nouns in
one item. Misses go to `out/coverage_gate.txt`; the build stops on any miss. `--coverage-warn` turns
it into a warning (use it only when a miss is a toolkit fault, and say so in the closing note).

The sections below are the older procedure and history; where they disagree with this section, this
section wins.

## Short Points, the IDP Feed tab the AMS app reads (Chris 16.12.2026)

The IDP Feed has a tab named exactly `Short Points` (the layout is fixed by the AMS app), rewritten whole each run.
Row 1 is the header `pid | Kind | Original | Short | Suggested answer` (A to E). The app matches a row by the same pid
and the card line that contains Original (spacing, case and a leading `!!` ignored; an Original under 10 characters is
never matched), so Original must be byte exact. When the tab is missing the app shows its own view.

- **Judgment file** (synthesis, step 20): `out/short_points.json`, a JSON list of `{pid, kind, original, short,
  suggested}`. `kind` is `warning` or `update`. `original` is the run's text exactly as written, part of one of that
  pid's sources: a `conflicts` item, a `not_applied` line in the Feed form (`<drug>: <reason>`), a `!!` line of the
  Recap (`out/cards_rendered.json`), a Gemini Review Statement (column F of `in/feed_now/review.json`, its pid in
  column B), or one `updates` item (the Feed "Updates today" cell split on ` ; `). `short` is one fact in a few words,
  points separated by `; `. `suggested` is for warnings only, one line, a source choice (keep one source's text,
  confirm one wording), never new clinical advice. A row needs short or suggested.
- **Gate** (`run.py build`, after checks_R text; `short_points.py check`): `SHORT POINTS OK` or `SHORT POINTS FAILED`
  (the build stops). ERROR: an original not found byte exact in that pid's sources (another pid's text is named), under
  10 characters once a leading `!!` and blanks are left out, more than one line, a blank at either end, or changed by
  the Feed's cell cleaning (non-ASCII, a dose, a run of 3 blanks); short or suggested with a dose or an em or en dash
  (the checks_R text check), more than one line or changed by the cell cleaning; a suggested on an update; short and
  suggested both empty; short over 30 words; a kind other than warning or update; a pid not `P####` or with no
  synthesis entry; an unknown key; a duplicate (pid, original). WARN (the run note, never a stop): short over 12
  words; a kind that does not match where the original comes from; a suggested that names a drug or an action word
  the original does not name (the toolkit cannot judge meaning: check it is only a source choice). A missing
  `out/short_points.json` is a WARN (`SHORT POINTS WARN`) and the tab gets its header only, so a run before the spec
  change passes.
- **Read** (optional, step 14): `'Short Points'!A1:E5000` to `in/feed_now/short_points.json`, the result as it came back
  (an error text when the tab is missing). It is not one of the gated feed reads: prep and post never stop on it.
- **post** (`short_points.py ops`, the same check first: an error stops post, the file changed after build) writes
  `out/feed/short_points_ops.json`, then `out/post_ops/NN_short_points.json` after rule_promote and before
  state_parts: the header in row 1, one row per entry from row 2, every empty cell `""` (never null, so nothing of
  yesterday's row survives), and `""` rows over every further row the read shows. Its READS line checks it with
  chkw-range (get_values leaves the blanked rows out; that is a MATCH). Without a usable read the ops cannot blank rows
  they never saw: INDEX.txt then has a `SHORT POINTS (NN_short_points.json): ...` line and the row says `FIRST see
  SHORT POINTS below`: before op 1, `get_spreadsheet` on the feed; no tab `Short Points`: `update_spreadsheet` addSheet
  with that exact title; the tab there but not read: `batch_clear_values` `'Short Points'!A2:E5000` (the one named
  exception to "never write a cell no op names").
- **Originals, as the gate reads them** (review of PR 69): each source is taken in its printed form (newlines read as
  ` ; `, `idp10.clean`, as a Feed cell is written) and split on ` ; `; an original must sit inside one item. It may not
  hold ` ; ` or a newline, start with an apostrophe (USER_ENTERED drops it), carry a dose (checks_R text) or be under 10
  characters with every blank left out. Duplicates are compared with case, spacing and a leading `!!` folded, and an
  original inside another original of the same pid is an ERROR (the app maps both to one card line). An `updates`
  original needs an Active patient, exactly as idp11.build: a record of `out/state_new.json` with no `dup_of`, not
  registered, on the census or `active` (the Feed prints "Updates today" only for them); a census or state missing or
  not of that shape skips this check with a WARN (`update check skipped`); `"patients": []` is an empty census. A
  `not_applied` line of a patient under our care (UC tag) is no source (its card never prints it). A card in
  `out/cards_rendered.json` that is not an object, or whose flags are not a list, is a WARN (its "!!" lines are no source
  today): an ERROR there could not be cleared by removing entries. Text the Feed cleaning would change gets its cause
  named (non-ASCII, a dose, a number before a route or frequency word, three blanks); a number right after a lab name
  (`CRP 2 IV`) is let through, as the cleaning does. The file is read as UTF-8 with or without a BOM.
- **The read** counts only as a list, or a dict with a `values` list or a `range` key and no `error` or `isError` key;
  anything else (an MCP error as text or JSON) is "not read" or "absent" and gets the steps line. addSheet takes the
  request `{"addSheet":{"properties":{"title":"Short Points","gridProperties":{"rowCount":5000,"columnCount":5}}}}`
  (the default grid of 1000 rows is smaller than the read range).
- **Guard.** INDEX always has `SHORT POINTS GUARD (NN_short_points.json): ...`: after the READS check, one get_values of
  `'Short Points'!A1:E5000` must return exactly the header plus the entries; more rows mean an earlier run's rows
  survived.
- **Op file names.** NN_short_points.json shifts NN_state_parts.json by one: writer briefs name op files by their suffix
  (`*_short_points.json`, `*_state_parts.json`), never by a fixed number.
- The feed schema version, the Schema and Meta rows and FEED MATCH are unchanged (the six Feed tabs only).
- Tests: `tests/test_short_points.py` (in run_e2e.sh): every source kind, mutants (wrong original, another pid's
  original, a dose, a dash, a suggested on an update, a duplicate and more), the ops and their read-back, build and
  post on the stage, and the differential against `pinned_tree.BEFORE_SHORT_POINTS` (build byte identical; post
  identical once `pinned_tree.without_short_points` takes the op out, which the older post differentials also use).

## Historical, unverified cultures (Chris 13.12.2026)

The Daily Cultures Archive workbook has a tab `Historical (unverified)` beside `Finalised results`: older culture rows
(3,776 on 13.12.2026) in 19 columns A to S: `SID, Patient, DOB, MRN, Unit, Specimen, Collected, Status, Result,
Organism(s), AST S, AST R, AST notes, Sign-off, Daily Report no., First reported, Last updated, Stage, Source`, the
first 17 as in `Finalised results` (`cultures.ARCHIVE_COLS`; header names are matched with case, spacing,
punctuation and a trailing `(s)` ignored, so `Organism(s)` is `Organism`), column S (`Source`) reading `Unverified
historical: <source>`. SID is blank on the historical rows. They are patient history, never a current result.

- **Gather.** Read `'Historical (unverified)'!A1:S7000` of the Daily Cultures Archive with `get_values` (the same
  workbook as `in/cx_archive.json`) and save the result as it came back to `in/cx_historical.json`. When the read
  fails or the tab is not there, save the error text as it came back (or an empty file): prep turns it into a
  `[note]` run item. Leave the file out only when the gather step was not run at all: an absent file means "not
  gathered", nothing is read or written, and the run is exactly as before.
- **prep** (`cultures_hist.py`, after cultures.py; never a stage failure) reads the tab, by its header row when there
  is one, else by position; column S gives the source (`source not given` when blank). A row needs a patient (name or
  MRN) and a specimen or a result; no SID is needed. A row is **dropped as a clash** when `Finalised results`
  (`in/cx_archive.json`) or a daily Cultures file (`in/cultures.txt`) has a row for the same patient (MRN when both
  rows have one, else the name, case and spacing folded), the same specimen kind (`cultures.family`; two `other`
  specimens compare by their text) and a collection date within 2 days, or the same SID: Finalised always wins. A
  historical row without a collection date never clashes. The rows left for **census patients, matched by MRN only**
  (a row without an MRN never reaches a packet) go to `out/cultures_historical.txt`: headed `HISTORICAL, UNVERIFIED`,
  then the rule line, then per patient `=== <room> <name> (<pid>, MRN <mrn>): n historical, unverified` and one line
  per specimen, `<dd/mm/yyyy> <specimen> <organisms or result> (R ..; S ..) (unverified historical: <source>)
  [SID x, row n]` (identical printed rows of one patient are one line, their sources merged into one tag `a; b`,
  `rows n, m`) (the year is kept: an old culture must not read as this year's). Counts and rows in
  `out/cultures_historical.json`. The step line: `historical cultures: HISTORICAL cultures read: N rows, M for census
  patients, K dropped as clashes`.
- **Never** in `out/cultures.json`, `out/cultures_packets.txt`, the Feed Cultures rows, the culture alerts, the vital
  cultures, the coverage gate, membership, age or room: only the two files above read them.
- **Synthesis rule.** Historical rows are patient history for the Recap, the WhatsApp Handout and the ID list. Any
  text written from one keeps the literal tag `(unverified historical: <source>)`, with the date as dd/mm/yyyy
  (e.g. `Hx: UCx 03/02/2019 E. coli ESBL (unverified historical: <source>)`). Where it goes: on the Recap in the
  history part of the `one_liner`; on the WhatsApp Handout in a WA line; on the ID list only as that tagged text.
  **Never** in `micro`, `micro_recap` or `pendings`: idp11 feed turns `micro` lines into Feed Micro rows, idp10 into
  the Register's culture columns and ams_rows into AMS sheet culture rows, and `micro_recap` goes to the Feed.
  validate_synth stops the build on a tagged line in one of those fields (`ERROR <pid>: micro carries a historical,
  unverified culture ...`). A historical row never replaces, contradicts or updates a Finalised or daily result. A
  carried patient's one_liner that gains a historical mention is a change like any other (a CHANGES entry, source
  `Daily Cultures Archive, Historical (unverified)`). validate_synth also warns (never an error) on a synthesis text
  of a census patient that quotes one of that patient's historical rows (its SID, or an organism with its collection
  date) without the words `unverified historical`: `WARN historical tag: <pid> quotes a historical, unverified
  culture ...`. Fix the text; the warning is advisory because a date and organism can match a current result by chance.
- **Run items and run log.** A missing, empty or unreadable tab, a tab with no culture rows, or any error: a `[note]`
  run item (RUN NOTES of the run log, never the email), and the packet says `not read today: <why>`. A read that
  fills the whole range (7000 rows): a `[note]` to widen the range. post appends the counts line `HISTORICAL cultures
  read: N rows, M for census patients, K dropped as clashes` to `out/run_log.txt` (only when prep read the file today).
- **Where the tagged text travels.** The tagged one_liner history reaches the Feed Patients one_liner column, the
  Register one-liner cells and the Evolution log, as tagged text, never as a culture row (Feed Micro, Feed Cultures,
  the Register's culture columns, AMS sheet culture rows).

## Fellow-edited service list text (Chris, 06.12.2026)

The service list export (`in/service_list.json`, the AMS app) holds one write-up per patient. A write-up the fellows
edited (`patients[].fellow_edited: true`) is the team's update or correction to the alerts, conflicts and plan the
run raised: it gets its own labelled block and the clash rule below. A write-up they did not edit stays a source
exactly as before (`out/app_handoffs.txt`, the coverage gate); it gets no block and no clash rule.
- prep, after `out/app_handoffs.txt`: `fellow_edits.py in/service_list.json out/census.json out` links each census
  patient to its service list entry by pid (every patient first), else by MRN (only entries whose pid matches no
  census patient, and only when one census patient has that MRN; each entry used once); `removed[]` entries are
  never read. For each fellow-edited
  entry (true, 1, "true") with text it writes a block to `out/fellow_edits.txt` (`=== <pid> | <room> | <name> |
  source: Service list, fellow edited <updated_at>`, then the fellow's text as written, ASCII folded, with the
  top-level Plan block first: the Plan heading and every line after it up to the next top-level heading or blank
  line, moved together; other lines keep their order, indentation and blank lines. The only changes are CRLF to LF,
  bullets, dashes and typographic signs folded, accents dropped, anything else non-ASCII dropped (never a '?'),
  trailing spaces stripped, header fields included) and the same in `out/fellow_edits.json`. Nothing is removed from the text: doses, dates and labs
  stay as written. It is a source: the output rules (no dose, no dash, no invention) apply to everything the
  synthesis writes from it, and validate_synth and checks_R stay the gate. With no such text, or with no service
  list, neither file exists (yesterday's are removed). The step line is a counts-only PROBE line.
  Membership is not touched: the service list still drives it in match.py, as before. `out/app_handoffs.txt` is
  unchanged: it still shows every entry's raw text.
- The synthesis reads `out/fellow_edits.txt` with the day's updates. What an edit changes is declared in CHANGES like
  any other update (source: the block's label), or waived when it changes nothing: a WAIVED entry with an empty item
  and a reason starting "fellow edit: ..." (the coverage gate ignores a waiver with an empty item). On a marked clash with another
  source the fellow's edit wins as the patient's value, and a `conflicts` entry names what disagrees (build renders
  it as a "!!" line on the next Recap). Not overridden: restricted and broad-spectrum antimicrobials (whether given,
  per the AS list; drug dates follow section 2), the admission date, and culture results (Daily Cultures and the
  Culture Digest); for those a fellow edit only raises the `conflicts` entry. Age, room, identity and membership are
  outside the rule (no `conflicts` entry for them). A source received after the edit's `updated_at` that reports a
  new event is a newer update, not a clash (Chris, 06.12.2026).
- build, after evolve: `fellow_edits.py check synth_delta.py out/fellow_edits.json` lists fellow-edited patients with
  neither a CHANGES entry whose source carries "Service list, fellow edited" nor a WAIVED entry whose reason contains
  "fellow edit" (only the reason declares; the synth_delta DELTA and NEW dicts alone do not count). A warning, never a gate: each becomes a `[note]` run item in `out/run_items_build.txt`.

## The allowed recipient (Chris, 06.12.2026)

The one address the run's emails may go to is configuration, never code (this repository is public). `recipient.py`
reads it from the environment variable `IDP_RECIPIENT` and from `in/recipient.txt` in the run dir; the run writes
that file right after the spec step (step 2), with the one recipient address the spec names. When both are set they
must agree. The file is read only from the run dir of the files being checked (the parent of `out/`); the current
folder and `IDP_RUN_DIR` (default `/tmp/idp`) are tried only when no run dir can be derived. Each value must be one
plain address (no comma, space or angle bracket). Preflight's INFO line names the address and where it came from. `draft_relay.py`, `verify_handout.py` and `verify_part.py` check
every sent message against it (To, Cc and Bcc: that address and nobody else), and `preflight.py` names it in its
INFO line. Fail closed, never a default: nothing configured, a value that is not one plain address (an empty
`IDP_RECIPIENT` too), a recipient file that exists but cannot be read, or env and file that differ; each check
then fails with "no recipient configured" and preflight prints a FAIL line and `PREFLIGHT FAILED`. The check reads every recipient header (07.12.2026): exactly one `To` header holding exactly one plain address,
the configured one; `Cc`, `Bcc`, `Resent-To`/`-Cc`/`-Bcc`, `Reply-To` and `Apparently-To` must be empty or absent;
a quoted local part, an IP literal, a group (`undisclosed-recipients:;`), a control character, a second `To` header
or any other address-like text anywhere in those headers (a comment, an encoded display name) fails.

## Emails (up to four, in this order)

1. **AS List Delta Report** - `out/delta2.html` as htmlBody, `out/delta2.txt` as body.
   Subject `AS List Delta Report - dd.mm.yyyy`.
2. **ID Daily Handout** - `out/handout.html` as htmlBody, `out/handout_body.txt` as body,
   subject from `out/handout_manifest.json`. **The handout IS the email**: a printable A4
   three-column table with columns 2 and 3 blank for handwriting, built by `build_html.py`.
   There is no attachment. The DOCX path was retired 14.09.2026 after two months of
   corrupted attachments: base64 does not survive transcription past about 2,000
   characters (three identical single-character corruptions at offset 1833 on 14.09),
   while structured text goes through byte-exact at 25,000 and a 48,000-char HTML body
   arrived with every word intact the same morning. Never send a DOCX again.
3. **ID Daily Recap** - body is `out/recap_email.txt` (`render_wa.py`, compact form).
   Plain text, ONE email, about 14,000 chars for a 17-patient census. Do not split it.
4. **Archive notes: NO EMAIL (amendment P2, 03.10.2026).** `out/archive_notes.txt` is split with
   `archive_split.py` and each note is uploaded to the ID_Archive_Notes Drive folder. Never email it. The old rule was: skip it when the file is empty,
   which is the common case: most mornings nobody has left the service. Never send an empty
   or header-only archive email.

Then the IDP State parts (6 or so emails, `IDP-State` label only), then the run note.

## The one-liner's shape (Chris, 14.11.2026)

The AMS Register app lays each round card's one-liner out as WHO / NOW / BEFORE / IM. The preferred layout is four
segments separated by " ; ", in this order; `validate_synth.py` checks it as a WARNING only, never an error:

1. `<age><sex>, <background>, <background>` (sex `?` when unknown), e.g. `65F, DM2, CKD 3`
2. `prior adm <mm/yyyy>[ + <mm/yyyy>] <what for>`, only when there are earlier stays
3. `adm <dd/mm> <how / where> w/ <presentation>` for this admission (`adm ?` when the date is unknown)
4. `IM: <internal medicine picture>`, always last

Invented example: `65F, DM2, CKD 3 ; prior adm 01/2020 cellulitis ; adm 01/01 via ER w/ fever, dysuria ;
IM: AKI on IV fluids`.
Everything from the first "IM:" on is the IM part, so "IM: a; b" and ", IM:" are fine. A one-liner in the spec's
grammar (`comorbidities ; Presentation ; IM: Story`) still passes with 0 errors. Each patient gets at most one
"one_liner shape (advisory)" WARNING naming every point; it never blocks the run or the send. The recap text is unchanged.

## Verification policy

Measured on 08.09.2026 and again 14.09.2026: prose and HTML transcription byte-exact at
25,000 to 48,000 chars; base64 fails past ~2,000. Verify accordingly.

- **Handout (email 2):** `out/handout_manifest.json` lists the email(s): one (`handout.html`)
  normally, two by ward group when the HTML would exceed 55 K chars (`handout_part1.html`,
  `handout_part2.html`, subjects carry `part n of 2`). For each: `send_message` with `htmlBody` = that file, then
  `get_message` RAW on the returned id (it spills to a tool-result file; leave it there) and
  `verify_handout.py out <messageId> <file>`. It compares the VISIBLE TEXT of the sent HTML with
  the local file, recipient checked, and prints `handout MATCH`. Text and not bytes because
  Gmail rewrites markup in transit. On MISMATCH: fix the string and resend as a reply in
  the same thread, then trash the bad message. Never leave the handout unverified.
- **State parts:** send each, then `get_message` RAW and `state_io.py verify-part` on the
  first, the last, and any odd one. All six matched on 14.09 and the reassembled state was
  byte-identical to the local build, so a full check costs little: do all of them when time
  allows.
- **Delta, recap, archive notes: no verification.** Plain text and short HTML go through.
- `draft_relay.py` and the create_draft / update_draft loop are no longer used: they
  existed for the attachment.

## Writing register (Chris, 14.09.2026)

Highly abbreviated, straightforward, peer to peer. Jargon is fine, it is written for an ID
fellow. Articles and copulas dropped. "adm 12/09 w/ 2d fever 40, prod cough" not "admitted
on 12/09 with two days of fever to 40 and a productive cough". Standard short forms never
expanded: FN, CAP, HAP, VAP, PJI, CLABSI, SSTI, IAI, cUTI, PNA, BCx, UCx, cx, PCT, CRP, dc,
s/p, r/o, 2ry, proph, POD, o/n, RA, NC, HFNC, PRVC, FiO2, PEEP, NE (norad), SBP, MAP, ANC,
Plt, Cr, CrCl, LFTs, EF, RLL, GGO, dx, tx, hx, pt, bilat, w/, w/o, +/-.

## Vitals (Chris, 14.09.2026): status line always, routine labs never

`vitals[0]` is the STATUS line and is mandatory (the validator blocks the build without it):

```
<fever>  |  <haemodynamics>  |  <respiratory>
afebrile since 12/09 | no pressors | RA
Tmax 38.4 o/n, last fever 14/09 | NE 0.1 since 13/09 | intubated PRVC FiO2 40% PEEP 8 since 12/09
afebrile since 10/09 | off pressors since 12/09 | HFNC 60 L/50%
```

Fever state with the date of the last fever or since when afebrile; pressors yes/no and
since when; oxygen: RA, NC flow, HFNC, BIPAP, or intubated with mode and settings and since
when. Every other vitals line is imaging or a PIVOTAL lab, one that made the diagnosis
(lactate 11 on arrival, ANC 20, a trough that drove a switch). Routine labs (CrCl, Cr, Na,
Hb, Plt, LFTs, trop, CRP trends, INR) are NOT on the handout: the renderer drops them and
the validator warns. Prefix a line with `!` to keep a lab that the rule would drop.
The handout prints `Status:` then `Imaging/key labs:`; the recap prints `Status:` only.

## Delta report: mobile first (Chris, 14.09.2026)

`render_delta.py` renders one column of short lines per patient (bed, name, on / started /
stopped / now on). No tables, no fixed width: it reads the same on a phone. New to service
comes from `out/new_mrns.json`, which `match.py` now writes by rule E (new on the AS list
AND no ward row, OR `(new)` on the roster line). If the updates email names a new patient
who is not tagged on the roster, add `(new)` to that line in `in/roster.txt` and re-run
`match.py`; do not hand-edit new_mrns.json. `build.py` runs `render_delta.py` itself.

## Preflight (added 14.09.2026)

`build.py` ends with `preflight.py`, which checks every deliverable before the first send:
files present, sizes under the transcription limits, no dashes, no `background:`, state
headers carry today's date and the manifest sha256, handout subject carries today. The
build prints `PREFLIGHT OK` before `BUILD OK`; without both, nothing is sent.

## Guards that stop the build

- `match.py` exits 2 on ORPHAN ALERT: orphans over 40% of census, or a jump of 4+ since the
  last run, or parsed ward rows down 15%+. Any of these is far more likely to be a parser
  fault than a hospital-wide documentation failure. Confirm the names really are absent
  from the ward docs read today before passing `--allow-orphans`. The row-fall rule counts the adult docs' rows
  exactly as before; the Pediatrics Handoff rows get their own 15% fall check, left out when that doc is missing or
  failed today or was on the last run. The 40% ceiling and the jump of 4 count every census patient, so a failed
  Pediatrics read can print an ORPHAN ALERT. After an alert (without `--allow-orphans`) each orphan's surname is
  grepped in the four adult docs only (`in/floors.json`, `icu`, `cardio`, `neuro`; never `in/peds.json`, so a mother
  is not marked PRESENT by her neonate's row): a patient linked only by a Pediatrics row is confirmed absent and
  prep goes on. Check those names in `in/peds.json` by MRN and list them in `in/orphans_ok.txt`. The run stops
  (exit 2) only when an orphan's surname is found in an adult doc, or no adult doc file is in `in/`.
- `validate_synth.py` must print `0 errors` (a missing or malformed status line in
  `vitals[0]` is an error).
- `preflight.py` must print `PREFLIGHT OK`.
- `build_html.py` must print `handout html ... patient rows` (it asserts no dashes and no `background:`).

## Delta baseline when a day had no AS list (added 14.09.2026, Chris's rule)

The delta is taken against the last AS list whose delta report was actually SENT, not
against the calendar's yesterday. `state_io.py finalize` keeps the last 7 lists in
`as_history`. Before `match.py`, search Gmail: `from:me subject:"AS List Delta Report"`
newest first, read the date in that subject, and pass it as `--last-delta-sent dd.mm.yyyy`.
`match.py` then picks the newest stored list on or before that date. So:

- no AS list on 13.09: the 14.09 report is 14.09 vs 12.09 and its subtitle says
  "no AS list on 13.09.2026, so this delta covers 2 days";
- two or more days missed in a row: same, all the missed days are named;
- a run that built but died before sending: the next morning's report covers both days.

A day with no AS list still gets no delta report of its own (there is nothing to diff);
the gap is reported on the next day that has a list.

## Things that silently break in Gmail

- `style="background:..."` is **deleted in transit**. Use the `bgcolor` attribute, and never
  let shading be the only carrier of meaning; add a text tag as well.
- `<div style="height:1px;background:#ccc">` renders as nothing. Use `border-top`.
- Space-padded columns in text/plain collapse: mail clients use a proportional font.
  One field per line instead.

## Archive notes (added 08.09.2026)

`out/archive_notes.txt` is written by `state_io.py finalize`. It holds one block per patient
who has left the service, emitted ONCE, on the first morning they are absent from the AS
list and all five ward docs.

Since 03.10.2026 (amendment P2) it is NOT emailed: archive_split.py splits it and each note goes to the
ID_Archive_Notes Drive folder. Until then it went as its own email, number 4, decided by Chris 10.09.2026. It used to be specified as
a section at the end of the recap, but the two together run to about 38500 chars on a normal
day and the recap alone is already 25000, so appending it forces a split of the one email
that must not be split. A separate email also keeps the sealing work in one place: this is
the note Chris works from, not something to scroll past at the end of the handoff.

Chris seals the AMS row block from this note by hand and the record is then deleted here.
So the note has to stand alone: the daily handout is a mid-stream snapshot and was never
written to close a case. The block carries the one-liner, every problem with its dates and
reasoning, the full antimicrobial course with start and stop dates, all microbiology, and
what was still outstanding on the day they left.

Order matters: the note is built from the last day the patient was on the census, so it is
written BEFORE the purge, not at it. A patient who vanishes without a final good day gets a
thinner note; nothing can be done about that.

## The recap / WhatsApp handoff (email 3), compact since 14.09.2026

`render_wa.py` writes `out/whatsapp.txt`, which becomes the body of email 3. It is the
handout's short form for whoever is on call. Chris, 14.09.2026: "very compact, at least
half the size". The verbose Findings/Labs/Micro form is gone; that content is on the handout.

Shape per patient:

```
ROOM NAME (new) (UC)
<age/sex (age from the AS list), ID-relevant background only>; adm <date> with <why>, <room>.
1. <dx> (<date>); <Drug> <segs>; <Drug> <segs>. <status / plan>
2. ...
Rx (unlinked): ...
Pending: <item>; <item>
```

One line per issue: diagnosis and date, the drugs with their date segments (no frequency,
no day counter, no note, route only when not IV; a drug whose line records a regimen change prints its frequencies,
and `D<course> (<freq> D<regimen>)` when the frequency class changed, stage 2), then the status sentence from the synth.
Pending is item names only. No Findings, no Labs, no Micro, no Update line.

Content rules, set by Chris:

- ID only. Diagnoses, findings, treatments, rationale, pendings. Nothing else.
- **No dose, no frequency.** The renderer strips frequency from the abx grammar; keep
  writing the grammar as it is, the WhatsApp render drops it (except a drug whose line records a regimen change,
  stage 2: see "Segments with their own frequency"). Route prints only when it
  is not IV, so PO and IM stand out and IV is silent.
- Start and stop dates always. Day counts and drug notes are on the handout, not here.
- Switches go in the `Why` line, in words. The renderer no longer infers them from
  dates; an inferred switch between two unrelated agents is a lie.
- **No cap.** A four-problem ICU patient is allowed to run long. Do not compress a
  complex case to match a simple one.
- **No commentary.** Nothing about the AS list, the ward docs, the AMS workbook, the
  parser, what is missing from a source, what should be reconciled, or what I noticed.
  If a patient has no documentation, the block says the diagnosis is not documented and
  stops there. "carried by the AS list alone", "unreconciled", "no ward row in any
  handoff doc" and everything like it does not belong in a handoff.
- Non-ID vitals are filtered out to `out/wa_dropped.txt`. Read that file each morning:
  it is the only place a wrongly dropped line will show.

Inherit, do not rewrite. This is also what makes the morning fast. The block is a pure
function of the synth entry, so an entry that has not changed renders byte-identical to
yesterday. Each morning, start from yesterday's synth (it is in `state_matched.json`),
paste it, and change only the fields a source actually changed: the `updates` line, a new
segment on a drug, a new pending, a status sentence when the plan moved. Do not re-read
the whole admission and write the patient afresh; that is where the hours went. `out/wa_diff.txt` lists every line that moved: read it before sending
and confirm every single change traces to something a source said today. A line that
moved because I reworded it is a defect, not an improvement.

Writing register. Short clauses. Abbreviations a fellow reads without pausing: RLL, GGO,
UCx, BCx, cx, neg, pos, R/L, wk, d. Drop articles and hedges. "CTA 26/08 loculated
bilateral effusions, new RLL/RML consolidation" not "pan CTA on 26/08 showed large
loculated right and large left pleural effusions with new right lower and middle lobe
consolidation".

## Amendments O to T (07.10.2026)

The run follows IDP_amendments_NO.txt in the Drive overlay folder (O second AMS workbook, P ID list first and no archive email, Q overlay 4 and membership, R overlay 5, S strict rules and checks_R.py, T overlays 6 and 7 and the helper scripts). It overrides this file where they conflict. It stays on Drive because it names patients.

## Register coverage, backfill and Schema (29.10.2026, Chris)

Every admission the ID service follows has a block in the IDP Discharge Register from its first day on the service.
- `idp11.py feed` puts each pid in Feed Patients on its first morning (Status Active). New column "AMS block"
  (sheet!first row of a hand-made AMS workbook block for the same admission) before "Updated": schema_version 2.
  The existing read range 'Feed Patients'!A1:V5000 still covers every compared column (A..V); W is "Updated".
- `idp11.py checkreg` also checks coverage against `reg_Index.json` next to the register file (or `--index`): every
  Feed pid must have exactly one Index Key. Missing or duplicate ones become Verification rows ("missing block",
  "duplicate block", Found by Claude) in vrows_ops.json, and the line "register: N admissions, M without a block"
  goes to out/feed/coverage.txt and out/run_status.txt. Put that line in the closing note when M > 0.
- `idp11.py backfill <state_new> <reg_Index.json> <dir of identifiers CSVs> --date D` reports the admissions with no
  block (count and dates only). After Chris's go, the same command with `--queue` stores them in state["backfill"];
  `feed` then adds them as "Discharged dd/mm/yy", sharing the daily cap (--backlog, 10) with the departed backlog,
  oldest first, until `final` sees their block FINAL in Index.
- `idp11.py schema --date D` prints the Schema tab ops for both sheets and the Meta op. Rewrite them whenever a
  header changes, and bump SCHEMA_VERSION in idp11.py with it. Never rename a header without the bump.
- Cells that look like numbers, dates or formulas (MRNs, dd/mm) are written with a leading apostrophe; dates in
  Updated, Feed Changes, Verification and Meta are dd/mm/yy.

## Notes evolve, never rewritten; Gemini Review (28.11.2026, Chris)

Each day starts from yesterday's synthesis and amends only what today's sources change; every change is explained.
- synth_delta.py may carry `CHANGES = {pid: [{"field", "kind": NEW|AMENDED|RETRACTED, "old", "new", "source"}]}`;
  `idp10.py apply` (alias `assemble`) copies it into synth.py.
- `idp10.py evolve synth.py in/state.json out --date D` compares every carried pid field by field (one_liner, issues
  (dx), abx (issue and abx_other drug lines), id_plan, im_detail, steroids, devices, micro, micro_recap, pendings,
  conflicts, not_applied, vitals; lists item by item) and writes out/evolution.txt and out/evolution.json. It exits 1
  while any difference has no CHANGES entry with a source: add the entry or restore yesterday's text. A rewording of
  yesterday's text is a difference.
- `idp11.py feed` appends today's rows of out/evolution.json to the "Evolution" tab (nowdir/evolution.json = the tab
  as it is now; a rerun writes no duplicates) and creates "Gemini Review" with its header only when that tab is absent
  (nowdir/review.json empty). Schema version 6.
- Gemini writes Date..Evidence of "Gemini Review"; the run answers the next morning: `idp11.py review
  in/feed_now/review.json out --date D --state in/state.json` lists open points in out/review_open.txt; write out/review_replies.json
  ({row: {reply: accepted|rejected|partly, reason}}), then `idp11.py reviewreply out/review_replies.json
  in/feed_now/review.json out/feed --date D` gives out/feed/review_ops.json (columns H..K only). An unresolved point
  (rejected, partly, or unanswered for more than one round) gets Escalated Y.
- `recon.py --evolution out/evolution.json --review in/feed_now/review.json`: the Evolution counts go under CHECKED;
  every Escalated row and every rejected Gemini point is held with Gemini (run log) and reaches NEEDS YOU only once
  unsolved for 3 runs (29.11.2026, below).

## Reconciliation routing (Chris, 29.11.2026)
- NEEDS YOU holds only membership or process decisions that need Chris (an off-list patient followed or not, a
  discharged or deceased patient to remove, an ambiguous same-stay merge, state chain trouble, items about Chris's
  answers, the AMS app import, a digest without its file), plus any clinical item meant for a card that is not on it.
  SETTLED BY THE RUN, CHECKED, IN AGREEMENT and RULES LEARNED are unchanged. Keys are unchanged.
- Everything else keeps its key and goes one of four routes, each listed in `out/run_log.txt` and in the state's
  top-level "recon" block ("log"), never dropped:
  1. clinical (conflicts, plans not applied, disputes between teams): only the "!!" lines of the Recap and the
     WhatsApp Handout cards (`cards.py`, from synth conflicts and not_applied);
  2. culture alerts (Chris 07.12.2026, superseding the culture "!!" lines of 29.11.2026): the items the router
     classifies as culture (out/missing_cultures.txt lines, `[culture]`, lines starting "no record after N d",
     "possible missing culture", "culture(s) not on file / not updated"): the run log only, under CULTURE ALERTS,
     never on the cards or in the email, and no fallback to NEEDS YOU; every alert is in out/culture_alerts.txt
     (build), a local run log file since 13.12.2026 (no Drive file); the email carries VITAL CULTURES instead (see
     Culture alerts above);
  3. Gemini and the register (coverage, block gaps, queue, log, review rows, Verification findings): held with
     Gemini; in NEEDS YOU as "Unsolved with Gemini for N runs: ..." only when raised on each of the last 3 days its
     source was read (an absent item on a day its source was read is solved; a day the source was not read leaves
     the count alone); the surfaced line carries the item's hold id as its key, so an answer sticks;
     auto-close (Chris 18.12.2026): a Gemini dispute (a Gemini Review row, or a held run item that reads as a disputed
     point: "Gemini review", "Gemini's point", rejected, partly, disagree, dispute) closes instead of surfacing when
     its patient is off the list and it was raised on 2 runs, whenever the patient left (Chris 23.12.2026: removed in
     the app, died, discharged, archived). Today's census decides, not the feed: neither the pid, nor the record it
     was merged into (the state's "merged"), nor a newer record of the patient (match.newer_record), nor another one
     with its MRN is on it. Census `cs_id_offlist` is not the list: signed off patients still followed and AS list
     patients off the ID list are off it, so their disputes close. The Feed Patients row only names the reason: Off
     service; Discharged or Watch (a final block, for weeks after the stay: before 23.12.2026 it kept the dispute
     open) read discharged; no row (a pid Gemini mistyped too), or a row still Active in the feed written before the
     removal, read removed. A run item names exactly one pid, read without the run's reply, and is a dispute only by
     its own side (the run's reply never makes one). A dispute closed because its patient was gone comes back while
     its own pid is on the census (the feed and the census both read; a merge or a new record brings nothing back);
     closed again, it writes no new row (counted under CHECKED, its first reason stands). Rule closures ship switched
     off (`recon.AUTOCLOSE_RULES_ON = False`, fourth review 18.12.2026: free
     text keyword matching cannot yet tell whether Gemini or the run is right); the code, table and tests stay. Only
     with the switch on, it also closes when a spec rule settles it and it was raised on 3 runs (`recon.AUTOCLOSE_RULES`,
     one table: `updates_nonid` spec 6.4, `abx_line_grammar` spec 6.2, `as_list_wins` spec 2), matched against
     Gemini's statement only (a review row's Statement; a run item's point without its header and the run's reply),
     and only when Gemini's own statement plainly affirms the run's choice: every word group matching, a "toward"
     pattern (updates_nonid: Gemini asks for the event in updates, with should be, belongs, go or move, never a
     describing verb such as placed or put; abx_line_grammar: Gemini says the line follows the grammar; as_list_wins:
     Gemini says the run used the AS list), no "against" pattern (Gemini says the run broke the rule or missed
     something: wrong, disagree, omitted, missing, requires; for as_list_wins any value per, from or taken from a
     handoff or ward doc; for every rule any negation, contrast or clinical word: not, no,
     never, but, yet, however, though, except, rather than, mistake, outdated, stale, typo, previous, another,
     different, "is ID", infection, fever, sepsis, bacteremia), no "unless" word (for as_list_wins a drug's start, stop or since date, and any date in a
     statement that does not speak of the admission). The deny list reads the whole item text, the run's reply
     included: clinical words (dose, dosage, a digit with a unit, per kg, q 8h, hourly, BID, TDS, TID, renal, kidney,
     CKD, Cr, creatinine, eGFR, HD, trough, CDI, AKI, switch, IV to PO, step down, escalation, ESBL, MRSA, VRE, CRE,
     KPC, CRAB, NDM, carbapenemase, anaphylaxis and the like) and, for the two format rules, a drug name (with the
     toolkit's list, common._DRUGS) keep it open. The run's reply is cut at "; Claude", ". Claude:", " Claude:", a dash
     before Claude, any "Claude:" token, "Claude's", "our reply", "our reason", "; our", "; run", "; we", ". we",
     ". reply" or ". reason". The SETTLED line's classes read exactly `patient discharged`, `patient off service
     (signed off patients still followed included)`, `patient removed` (`rule <name>` only with the switch on). Unclear stays open; fewer closures is fine. The closed item text in the rows, the run
     log and recon.json carries no dose and no dash.
     recon writes each closure to out/autoclose_rows.json, an Answered Items row with "Applied as" `auto-closed:
     patient off service|discharged|removed after N runs` or `auto-closed: rule <name> after N runs (<cite>)`; post
     appends it after out/answered_rows.json in the one answered_rows op (never a key the tab or that file holds).
     Its key is the dispute's fact: a review row's hold id (Gemini's date, pid and statement) or a run item's text
     without the run's reply, "row N" counts masked, pids and dates kept. The point is then skipped ("N Gemini dispute(s) auto-closed on an earlier run" under CHECKED)
     until Gemini states a new fact, a new key counted from 1 (the held entry keeps "closed_key", so a hold closed on
     another fact restarts). Today's closures are one counted line under SETTLED BY THE RUN (no patient names), the
     run log section AUTO-CLOSED WITH GEMINI and "auto_closed" in out/recon.json; the first day with closures also
     prints `AUTOCLOSE FIRST RUN: [note] auto-close: <n> held disputes closed on the first run` (the run carries it as
     a late run item; the state's recon block keeps "autoclose_since"); with no closure nothing changes. The Gemini
     Review tab is never touched by a closure. A merged record's dispute is judged by the live pid (Chris 23.12.2026,
     Gemini disputes after a merge, above).
  4. technical run notes (toolkit behaviour, handoff reads, display quirks, orphans needing no decision): run log only.
- Culture line matching (`cards.assign`): a missing_cultures line names exactly one patient. Its room (ICU4 = ICU4B)
  must hold the patient its name picks; a room only head needs a room with one patient; with no room, or a room
  holding nobody (a room change), the name alone must pick exactly one patient. Anything else, and a line in neither
  form, is still a culture alert, listed as on no card. render_wa writes out/cards_rendered.json (the clinical lines
  of every card, the sha of out/missing_cultures.txt); wa_handout reuses it so both cards carry the same lines, and
  recon routes to the cards only what it shows (without a cards_rendered.json of the day, WARN and every clinical
  item stays under NEEDS YOU; a missing_cultures file changed after build gives a WARN, and post rebuilds
  out/culture_alerts.txt). A clinical run item must find its drug or 3 words of its conflict on each named
  patient's card. A head's first word is a room only with a digit or as a census room.
- Run items may start with a route tag: `[membership]`, `[decision]`, `[clinical]`, `[culture]`, `[gemini]`,
  `[note]`. Membership words, chain items and answer items stay under NEEDS YOU whatever the tag; untagged lines are
  classified by `recon.run_item_route()` (unchanged; clinical words beat technical ones: the card check decides); a
  line no rule recognises stays under NEEDS YOU. A late note of the day before, `(late dd/mm) [note] ...`, goes to the
  run log only, whatever words it holds; any other line with a `(late dd/mm)` prefix is read as untagged text.

## Chris answers the ID Reconciliation email (28.11.2026)
- Every NEEDS YOU line ends with a stable key `[k<8 hex>]` (sha1 of scope | kind | text without dates and times);
  out/recon.json "need" is a list of {n, key, text}. The body ends with the HOW TO ANSWER footer.
- Chris replies to the email (to himself). Next morning, before recon: save the reply's plaintextBody to
  in/recon_reply.txt and yesterday's recon.json to in/recon_yday.json, read the feed tabs 'Learned Rules' and
  'Answered Items' (get_values) into in/rules_tab.json and in/answered_tab.json, then
  `recon_reply.py in/recon_reply.txt in/recon_yday.json out --date D --rules-tab in/rules_tab.json --answered-tab in/answered_tab.json`
  (REPLY OK: a answers, r rules, u undo, x unparsed). Apply every answer in out/chris_answers.json; append
  out/answered_rows.json to 'Answered Items' (fill "Applied as"), out/rule_rows.json to 'Learned Rules', and run each
  op of out/undo_ops.json (Status undone). Show every "unparsed" line to Chris in the recon.
- Then `recon.py ... --resolved in/answered_tab.json --learned in/rules_tab.json` (re-read both tabs after the
  appends): answered keys are skipped while Until is empty or not passed, and new active rules are listed as L<No>.

## WhatsApp Handout card format (Chris 08.12.2026; labels On: and Support: Chris 10.12.2026)

`tools/wa_handout.py` puts the synth's WA lines (spec 6.8) into this card shape; the Recap (which the AMS app reads) is
unchanged. Zero loss (Chris): no synth line is ever dropped and a hand-written line passes through as written; an
antibiotic may appear twice, on `On:` and in a drug story line the synth wrote.
- the active issues are numbered, `1. ...`, `2. ...` (`1.x`, `1) x` and `1- x` count too; `2.5 L` and `2-3 d` do not),
  as the synth writes them. With no numbered line the second WA line is taken as the infection line (no `Micro:` on
  it, the single `On:` line right after it, before a `Plan:` line) and one `WA WARN no numbered issue line on N card(s) (...)` names
  every such card (never an error; build copies WA WARN lines into its run note);
- `On: ` is the antibiotics line: antimicrobial courses of the synth in start order (the earliest segment start; an
  unknown start last), `<Drug>[ route unless IV] <freq> <date segments>`, `; `-joined, no note, no dose, the same
  course twice on one line shown once. A course is struck through with WhatsApp tildes,
  `~Ceftriax OD 01/12-04/12~`, when every segment is closed (in any order) and the latest end is before today. Starts
  are read with `segdates.seg_start`, ends with `segdates.seg_end`; a segment may carry a `[route ]freq ` change
  prefix (PR 56, `Cipro IV q12h 01/12-04/12, PO BID 04/12-06/12`); a start or end that cannot be read or a course
  outside the abx grammar (until PR 56, a change segment is one) gets a `WA WARN` and is never struck. `On: none` when
  the card has no course at all. A course under 24 hours that PR 57 leaves out of a new patient's Recap is still listed
  on `On:` (an open point for Chris). `~` is only the strikethrough marker (a `~` in a WA line the synth writes is a
  `WA ERROR`);
- placement (Chris 14.12.2026: each numbered issue carries its own antibiotics; third review of PR 68: the writer
  declares the mapping, no word logic decides where a drug goes): each numbered WA issue line ends with a tag `{iK}` (1 to 3 digits),
  K the 1-based index of the synth issue it describes (`2. Line infection {i2}`). Every tag is taken out of the printed
  card (blanks inside the braces are read; a tag on a line that is not a numbered issue line is taken out with a
  `WA WARN`). A card is mapped (`idp/idp/wa_align.plan`) only when every numbered line carries exactly one tag, the
  tags are unique, each K is within the synth issue count, and every issue with a course is tagged. On a mapped card,
  in the writer's line order, each numbered line whose tagged issue has courses gets that issue's own `On:` line right
  under it (a course listed under two issues is shown under each; validate_synth already refuses a drug in two
  issues); a line whose issue has no course gets none; the courses of no issue (abx_other, less any already shown
  under an issue) get one `Also on: ` line after the last numbered line and its own `On:` line. Every other numbered
  card keeps the single line of every course right after the last numbered line: `On: ` only on a card of one numbered
  line, one synth issue and no abx_other (so `On:` under a numbered line always means that issue's own courses), else
  `All abx: `, with one aggregated `WA WARN single On: line on N card(s) (<pid>: line 2 untagged; <pid>: duplicate tag
  i1; <pid>: line 2: tag i3 out of range (2 synth issues); <pid>: line 1 has 2 tags; <pid>: issue 2 has courses but no
  line tags it)` for the run. `On: none` when the card has no course; an unnumbered card keeps the single `On:` line as
  before. Malformed tags (fourth review): a numbered line whose text, its valid tags taken out, still holds tag-like
  text (an opening brace, ASCII or fullwidth, blanks, an i of any case, ASCII or fullwidth, not followed by a letter,
  and then, before any letter, a digit, a closing brace or the line end: `{i1`, `{i-1}`, `{i1.0}`, `{ｉ1}`, `{i{i1}}`,
  `{ I2`, `{i¹}`, `{i 1 2}`, `{i}`, `{I}`, a tag of more than 3 digits) is a fault, `line N has a malformed tag`
  (never `untagged`; `{i100}` is a tag, out of range), and every printed line holding such text (header, card lines,
  `!!` lines) is a `WA ERROR malformed tag text printed in: ...`. Free text in braces (`CMV {IgG pending}`, `{I think
  resolved}`, `{I/O balance}`, `{I:E 1:2}`, `{i.e. no abx}`, `{i.v. to p.o.}`, `{i-STAT K 3.1}`, `{ii2}`) and any
  other brace-like character left on a printed line (every character whose Unicode name holds CURLY BRACKET or BRACE:
  ASCII, fullwidth, small, white, vertical, ornate, math pieces) is a `WA WARN brace text printed` (an untagged
  numbered line is still the fault `line N untagged`). A one-line, one-issue
  card is quiet only when its line is plainly untagged: a bad tag there (`{i5}`, `{i1`) is named in the aggregated
  WARN and by validate_synth. The dash, dose, markup, `per ID` and ` to ` rules run on every line as printed (tags
  taken out, which can join text: `2 {i1}mg` prints `2mg`, a dose ERROR), the rendered `On:`, `Also on:` and
  `All abx:` lines with only their paired strike tildes taken out. Known and accepted: when the last numbered line's
  issue has no course, the `Also on:` line sits directly under that line (its label says it is not that issue's).
  `validate_synth.py` prints the same verdict as an advisory `WARN [note] WA issue tags: ...`, a malformed tag, a tag off a
  numbered line, and a cheap word cross-check (a tagged line that shares no word with its issue's dx name or drug
  stems: check the tag); advisory only, never an error, never a change to the render. Example (synthetic): `1. UTI
  {i1}` / `2. Line infection {i2}` print as `1. UTI` / `On: ~Ceftriax OD 01/12-04/12~; Mero q8h 04/12-` / `2. Line
  infection` / `On: ~Vanco x1 02/12~` / `Also on: Bactrim PO TIW 20/11-`;
- a hand-written line starting `On:`, `On abx` (with or without a colon), `Also on:`, `All abx:`, `Abx:`, `Antibiotics:` or
  `Support:` passes
  through exactly as written, in place: no splitting, no stripping, no duplicate removal, no moving. The one change:
  an `On:` line whose whole text is support words (NE, levophed, norepinephrine, vaso, vasopressin, epinephrine, HFNC,
  NC, NIV, BiPAP, CPAP, vent, intubated, O2 ..., with numbers, litres, percent, `since` and dates; never a bare
  `levo`) gets the label `Support:`, every other character the same. A `WA WARN` names the card when a hand-written
  antibiotics line stands next to a rendered `On:` line, when an issue's own `On:` line goes right above a hand-written
  antibiotics line written under that issue (`issue N: its own On: line goes right under it, above the hand-written
  antibiotics line kept as written there`; both kept), when a hand-written line mixes antibiotic and support words,
  when two `Support:` lines result, and when an `On:` line is relabelled: the synthesis is fixed, never the card;
- line count toward the 6 line limit: every synth line once, hand-written lines included as the lines they are; the
  rendered `On:`, `Also on:` and `All abx:` lines do not count, so a card shows at most 6 lines plus its rendered lines under its
  header;
- a WA line that names a culture as a whole word (culture(s), cx, BCx, UCx, Spx, CSF, PCR, MRSA, MRSA screen, MRSA
  nares, a rectal, nasal or MDRO screen or swab; not the bare words blood, urine or stool, and not "cx team") and is
  not the first, an issue, On, Support or Plan line gets `Micro: ` in front; a line that already holds `Micro:`
  or `Microbiology:` anywhere (any case) is left as is, and `Micro BCx ...`, `MICRO - BCx ...` or `Micro-BCx ...`
  becomes `Micro: BCx ...`; without a colon only before a culture or specimen word or a date, so `micro-organism`,
  `Micro- organism`, `Micro organism grew`, `Microbiology team to call back` and a bare `Micro` stay as written.
Doses and dashes stay forbidden (spec 1.3); checks_R text accepts the tilde.
Differentials against a commit before this format (`tests/pinned_tree.without_wa_format_res`, `wa_without_card_format`)
take out only what it adds, card by card: on the branch side only the rendered `On:` lines at the places the renderer
puts them (one right under each numbered issue, then one, `On:`, `Also on:` or `All abx:`, at the place of the single line; a hand-written line in the
exact rendered form right there would be taken out too; every other branch line compared as it stands); on the side before the format the `Support:` relabel and `Micro:`
prefixes the renderer would apply; so a hand-written line or label the branch loses is still a difference. A
`wa_handout.txt` the same on both sides is left alone. The differential of the per-issue lines
(`pinned_tree.BEFORE_WA_ON_PER_ISSUE`, test_wa_format D2) builds the stage with numbered cards on both sides (one
tagged; the pinned main prints the tags as text, so its side is compared without them): only
`out/wa_handout.txt` differs, only in rendered `On:`, `Also on:` and `All abx:` lines, with every course of each card still shown.

## Phonetic name matching (Chris 08.12.2026): candidates, flag only

Chris: "Patient names are approximated phonetically, not by letters." `phonetic.py` writes a name as a rough phoneme
key and keeps its consonant skeleton: kh, q, c and k one sound; sh and ch one; th, dh, d and z one; j, dj, g and gh
one; a leading y before a vowel as j; ph as f; x as ks; h before a consonant dropped; every vowel and y after the first
letter dropped (a leading vowel kept as one "a"); double letters single; token order and particles el, al, abou, bin ...
ignored, and a particle joined to the name (abou, abu, bou, el + a consonant) taken off; Arabizi digits between two
letters or leading a word mapped first (7 h, 5 kh, 8 gh, 9 q, 6 t, 2 and 3 nothing: A7mad / Ahmad, Fa6ima / Fatima;
a trailing digit dropped: Fadi9 / Fadi); a leading ou before a vowel as w (Oualid /
Walid); abd el / abdel- / abdul + a name joined into one token in a name of 3 tokens or more. The owner's own example names
are in the owner's request, not in this repository; the tests use invented names that exercise the same rules
(Bexuri / Beksury, Folmay / Pholmey, Karnuto / Qarnuto / Carnuto, Wuzelin / Wudhelin) and common first names (Marie /
Mary, Joseph / Yusuf, Mohamad / Muhammad, Jamal / Gamal, Chadia / Shadia, Fatima / Fatmeh / Fatme, Aisha / Ayesha,
Ghassan / Gassan).

FLAG ONLY. Sound linking is deliberately NOT done: the second review of PR 54 found wrong attribution risks (a link by
sound can put one patient's antimicrobials and cultures on another). The key is coarse on purpose (Rami and Rima share
one, so do Omar and Amar). No patient, record or ward row is ever linked by sound; census.json, ward_rows.json and the
state are exactly what they would be without it. match.py only adds lines to out/flags.txt:
- `phonetic candidate: 'X' ~ P0012 (Y): NOT linked, flag only (age 65 and 64: within a year; sex M and M: agree;
  MRN not compared (? and 1234); active record)`: a roster, AS list, email or Cs ID / UC ID handoff name that matched no
  record by MRN, exact or close name, one line per state record that sounds alike. Ages: the source's and the record's
  one-liner prefix; sex: M/F after an age, or male, man, boy / female, woman, girl in the leading header; MRN: same,
  "MRNs equal", "MRNs differ (a and b)" or "MRN not compared"; whether the record is archived or removed.
- `phonetic candidate: ward row 'X' (floors) ~ P0012 'Y': NOT linked, flag only (age 61 and 60: within a year; sex M and
  M: agree; MRN not compared (5678 and ?))`: a non-Pediatrics ward row that sounds like a census patient none of whose rows
  matched by MRN or name. The row's age is read from its leading header only.
At most 30 candidate lines per run, one per (source name, record), most informative first (ages within a year, sexes
agree, MRNs not differing; archived records last), then `phonetic candidate: N more not listed`. report.py leaves them
out of the delta report's AMS conflicts, and export.py leaves them out of the dashboard bundle the AMS app reads. The roster and synthesis agent (with the sources) resolves each candidate:
when it is the same patient, it writes the right name or an alias into roster.txt. An unresolved candidate goes ONLY
into the reconciliation email, as a [membership] or [decision] run item (patient names only there); never into chat,
the closing note or the push. Name matching elsewhere (id_list, email_roster, idp9
ID-list pairing, coverage gate, state merge, AMS lookup) is unchanged.

## Course segments across the new year (08.12.2026)

A course segment's dd/mm dates are resolved in order (`segdates.py`): the start against today (the year that puts it
at most 7 days ahead and less than 358 days back, `segdates.seg_start`: one reading for every dd/mm, so a start 11
months ago is in the past, never a date ahead), the end against its own start (the same year, else the next when that
is at most 183 days after the start: `segdates.seg_end`), so on 05/01/2027 `Mero IV q8h 20/12-03/01` runs 20/12/2026
to 03/01/2027 and an end more than 31 days ahead stays ahead. A start after today adds 0 days (never a negative day
count). An end that cannot be read (29/02 in a year without it, an end more than 183 days on in the next year) is
not running: datamodel.parse_abx marks the course parse_ok False with 0 days. validate_synth (segment order and
dates), datamodel.parse_abx (data model and export), render.seg_days and render_wa (Recap day counts, start order) use
it. validate_synth errors on a segment whose end falls before its start unless it can cross the new year within 183
days (`10/12-05/12` is a typo, `20/12-03/01` is not, `01/06-02/01` is an error), and on a segment date that is not a
date (`29/02` in a year without it).

## Antimicrobial frequencies (stage 1 of the dose and frequency design, Chris 07.12.2026)

One module, `freq.py`, defines the frequency of an abx line; the renders are unchanged (the Recap still drops it, no
dose rule changed). The synthesis writes the canonical token: `OD BID TID QID q4h q6h q8h q12h q18h q36h q48h q72h
TIW BIW weekly x1 ?` (q24h is written OD, qod is written q48h; thrice weekly is `TIW`, twice weekly `BIW`, e.g.
`Bactrim PO TIW 01/10-`). validate_synth accepts the old tokens plus TIW and BIW; any other `q<n>h` (q24h, q10h) is
still accepted with the WARN `non-canonical frequency ...` (`write OD` for q24h), and becomes an error only in a later
stage. datamodel reads every old token plus the aliases (MWF, M/W/F, Mon/Wed/Fri, 3x/wk, 3x/week, BIW, QW, qod, QD,
once, q8hrs, postHD) and `freq.canon_token` gives the canonical spelling; `freq.freq_class` the class a regimen-day
count compares (q12h = BID, q8h = TID, q6h = QID); parse_abx keeps the raw token as written. postHD is read but is not
a canonical token until Q4 is decided.

The AS order reader (`common.freq_short`) is unchanged in stage 1 (its old map only, wrong readings included: ONCE
DAILY and ONCE WEEKLY read x1, TWICE DAILY and THREE TIMES DAILY read OD, TWICE and THREE TIMES WEEKLY read weekly).

`freq.freq_free` and `freq.all_freqs` (free text of one drug clause) are library functions for stage 3, not used by
any pipeline path in stage 1. Known limits: not read: "8 hourly", "T.D.S.", "every 2 days", "3 days/week", "1x3" forms,
a bare `q8`; false positives: "CBC stat", "once 2 negative cultures", "OD" as the left or right eye, "BD 10ml syringe";
nocte and qhs are not frequencies (Chris has not decided Q5).

## Segments with their own frequency (stage 2 of the dose and frequency design, Chris 10.12.2026)

One line per drug per patient is the course (one bar). A segment after the first may record a regimen change: it
carries its own frequency, and its route when the route changes: `[route ]<freq> <dates>`. A bare segment inherits
the regimen and is a restart after a gap. Examples (synthetic): `Bactrim PO TIW 01/10-15/11, TID 15/11- (PJP proph
then tx)`; `Mero IV q8h 25/11-30/11, q12h 30/11-`; a route switch `Cipro IV q12h 01/12-04/12, PO BID 04/12-`; a loading
dose `Mero IV x1 x1 03/12, q8h 03/12-`. A change restates the frequency (a route-only prefix is refused); the previous
segment closes on the change date (the same date means contiguous). Still no dose anywhere: a dose in a segment fails
the grammar and the dose gate (stage 3 lifts spec section 1.3 and the gates in one PR).

validate_synth: a change segment that overlaps the one before, starts before it, follows a segment still running, or
restates the same route and frequency the day the one before ends, is an ERROR; the same faults between bare segments
are a WARN only (carried lines may hold them).

Day counts: the course D is unchanged (sum of the segments, gaps left out). The regimen D counts the current phase,
which starts at the last segment whose frequency class changed (freq.freq_class: q12h = BID, so IV q12h -> PO BID
does not reset; a single x1 dose never opens or closes a phase). The handout prints `D67 (TID D22)` when the class
changed, `D<n>` otherwise. The Recap prints a drug with a change segment with its frequencies, plus `D<course>
(<freq> D<regimen>)` when the class changed; every other drug renders as before, byte for byte.

IDP Feed schema 7: Feed Antimicrobials gains `Segments`, appended after Updated (A..H keep their place): every segment
as `dd/mm/yy | route | dose | frequency`, joined by ` ; ` (the regimen in force from that start; the dose field is
empty until stage 3). run.py reads `A1:I20000` of the tab. The Dashboard JSON (export.py, schema 1, additive) carries
per segment `route freq change restart` and per course `phase_start phase_days phase_freq n_phases`; a course's `freq`
is the current regimen's.

Not in stage 2: doses; `abx_seg_add` (the delta key that appends a segment); one parser for `ams_rows.parse_abx`
(it reads the first start and the last end of a changed line correctly, and the head frequency); the Register text
in the AMS style (the drug text is the head: drug, route, first frequency); the AS order reader (unchanged).

## Toolkit fixes (12.12.2026)

- **AS list age unit (`parse_as`).** The unit column (`Day/Month/Year`, or a header `Age unit`) is kept: an age in days,
  weeks or months is written the way a one-liner writes it (`28` with `D` is `28d`, `3w`, `5mo`), the row carries
  `age_unit` and the `paeds age` flag. An age in years (`Y` or no unit) is exactly as before (no new key). Downstream
  it is no year count (`age_int` None, census `age` None, `as_age` `28d`): the packet's `AS: age 28d`, the AMS Age cell
  `28d`, the Feed Age `28d`.
- **Room `?`.** `id_list.py` writes a leading room `?` as `UNKNOWN` (`*UNKNOWN Name (new) (UC)* ?`, `*UNKNOWN* Name (new)
  CH`) under `Room unknown:`, the form checks_R idlist reads; `wa_handout.py` pairs it with a census room `?` (or none).
  `out/census_wa.json` is no longer needed (still read when present). Read back, an `UNKNOWN` room is `?` everywhere
  (`email_roster.parse_line`, so `roster_block` and `--yday`; `match.parse_roster`; idp9's ID list pairing); the census
  and the Feed keep `?`.
- **recover.py** reads the subagent transcripts (`projects/*/*/subagents/*.jsonl`) as well as the session's own, the same
  way; `--list` prints each transcript with its number of tool results (never their content); `--root <projects dir>` or
  `IDP_TRANSCRIPT_ROOT` reads only that tree.
- **App removal email memos (PR 60 review).** A memo from before the per-line keys (`asked_email` with no
  `asked_email_seen`): the first line memo written marks every line of today's evidence dated on or before its
  `asked_email_ev` as asked, so a line asked under the old format is never asked again. A quoted line is masked before
  it is cut at 950 characters, so a cut never leaves part of a dose.
- Tests: `tests/test_fixes_1212.py` (in run_e2e.sh; `FIXES_ALL=1` lists every failure) and two checks in
  `tests/test_app_removals.py`; the differential against `pinned_tree.BEFORE_TOOLKIT_FIXES_1212` (prep and build on the
  stage) is byte-identical.

## IDP Feed schema 8: the emails' content in Drive (Chris 17.12.2026)

Every fact the five emails state is also in the IDP Feed in structured form; the emails are unchanged.
- **Feed Patients** gains `Updates other` (AC: the Recap's `Update (other)` line, the pooled form the Recap prints,
  else the day's list) and `Listed since` (AD: dd/mm/yy, the first day of the current listing, census `listed_since`:
  the ID list's `(new)` day or a re-entry day, which First seen misses), appended after Updated (A..AB keep their place),
  on Active rows only. `SCHEMA_VERSION` 8; Feed Schema rows and the Meta `tabs` note name the new columns and tabs.
  Step 14 reads `'Feed Patients'!A1:AD5000` (to AE since schema 9, below). The first run at schema 8 (a read with no AC/AD header) writes the header
  and the AC, AD cells of every row that has them, once, with no Feed Changes rows, and prints `FEED NOTE` (a read
  still ending at AB makes every run such a migration: header and rows rewritten, AC/AD changes never logged). That
  day INDEX.txt also has a FEED PATIENTS GRID line (the 01 row says `FIRST see FEED PATIENTS GRID below`):
  `get_spreadsheet`, and a 'Feed Patients' grid under 30 columns (31 since schema 9) is widened first (`update_spreadsheet`
  `appendDimension` COLUMNS), since AC and AD lie past a 28 column grid.
- **Three new tabs**, outside the diffed tabs (no Feed Changes rows), written by post right after `01_feed_ops.json`
  and before Feed Schema and Meta (Meta `last_run` stays the "feed complete" signal):
  - `Feed WA` (`pid | No | Issue | Kind | Text | Updated`, read `A1:F5000`, rewritten whole): the synthesis WA lines of
    every Active pid (the state keeps them as synth `_wa`, state_io.finalize); Issue = the `{iK}` tags, Text without
    them; Kind summary | issue | micro | support | plan | abx | other.
  - `Feed Off List` (`pid | MRN | Room | Name | Kind | Line | Updated`, read `A1:G1000`, rewritten whole): the Recap's
    "Not on the ID list" block (census `cs_id_offlist`, the SIGNED_OFF line kept in the state as `off_list`, dated);
    Kind signed off | consult only | AS list. Never a Feed Patients row of its own.
  - `Feed AS List` (`List date | pid | MRN | Name | Room | Drug | Frequency | Standing/Once | Order no | Valid from |
    Delta kind | New to service | Updated`, read `A1:M50000`, append only): the Delta Report's content from
    `in/as_today.json`, `out/delta.json` and `out/new_to_service.json` (one row per AS order, no dose; stopped and off
    rows; Delta kind new | started | unchanged | stopped | off | once), only when the delta was computed for that list.
    A same-day rerun rewrites its own rows (Updated today) in place; a list date an earlier run logged gets nothing.
- **Reads.** The three reads go to `in/feed_now/wa.json`, `off_list.json`, `as_list.json`; post reads them from
  `in/feed_now` (`idp11 feed --tabs-now`), never from prep's `in/feed_before` snapshot, so a tab read or created in the
  day counts on a post rerun. They are optional while the Feed Patients read has no AC/AD header (the first run creates
  the tabs) and required once it has (run.py gate, `idp11 feed --strict`); an empty tab is a read (its header is
  written, Feed AS List included on a day with no AS row), an error text or error result is not (never a traceback).
  A tab absent after a migration day that stopped part way: the STAGE FAIL text says addSheet it, save its read, run
  again. A tab not read, or the migration day's grid: the `01_feed_ops.json` row says `FIRST see FEED TABS below`, and
  the FEED TABS block (before op 1, nothing written yet, so post can still run again): load
  `mcp__Google_Sheets__update_spreadsheet` with ToolSearch, `get_spreadsheet`; a Feed Patients grid under 31 columns:
  `appendDimension` (one time); no tab: addSheet (grid given), then the ops as written; the tab there: read it into
  `in/feed_now` and run post again. Feed AS List stops at row 50000 (grid and read cap): `FEED FAILED`.
- **FEED MATCH.** After the last new tab file: re-read every Feed tab (FEED_READS plus the three) and
  `idp11.py feedcheck out/feed/feed_desired.json in/feed_now --date D --tabs out/feed/feed_tabs_desired.json`: the
  whole tabs must hold exactly today's rows in order, the AS list exactly today's rows for its list date (a feed run
  without `--as-today` and `--delta` is a mismatch, never a silent pass). A mismatch: INDEX.txt prints the exact
  `idp11.py feed` command (with the `new_mrns.json` fallback); run it once, write the mismatching tab's
  `out/feed/tab_<file>_ops.json` (never the stale NN file), re-read, check again; a second mismatch is a FAIL.
- Tests: `tests/test_feed_tabs.py` (in run_e2e.sh), the differential against `pinned_tree.BEFORE_FEED_TABS`
  (`pinned_tree.without_feed_tabs`, on every differential through `without_absence_keys`).

## Feed CrCl and Weight: the AS list only (Chris 22.12.2026)

`Feed Patients` CrCl and Weight come from the patient's row of today's AS list (`in/as_today.json`, by MRN; weight in kg:
grams and pounds converted, 0 or another unit empty; only a list dated the run date counts; over several rows the CrCl with the newest date in its text and the
weight of the newest order), never from the AMS block. No AS row today, an empty AS cell or a missing AS
list: the cell is empty (the state keeps no AS CrCl or weight). Test: `tests/test_feed_as_facts.py`.

## IDP Feed schema 9: Feed Patients `Earlier pid(s)` (Chris 24.12.2026)

`Feed Patients` gains `Earlier pid(s)` (AE), appended after Listed since (A..AD keep their place), on every row whatever
its Status, so the AMS app and Gemini link a patient's earlier stays and merged records to the current pid.
- **Content** (`idp11.earlier_pids`, from the state): the pid's `readmitted_from`, every pid whose `superseded_by` is this
  pid, every pid the `merged` map sends to it, and their own earlier pids in turn (a loop ends, a pid never lists
  itself; a record merged into a later pid of the chain does not bring that later pid); joined by `, `, ascending;
  empty when none is known; a stay whose record left the state before the readmission is not linked.
- **State key `pid_links`** `{earlier pid: later pid}` (additive; absent until the first link, an older state loads without
  it): `state_merge.keep_links` writes a record's two links there before `idp10 strip` (FINAL), the `state_io finalize`
  purge or a merge (`state_merge.py`) deletes it, so a chain survives. It only grows. Links of records
  that left the state before 24.12.2026 are not recovered.
- **Reads.** Step 14 and every FEED MATCH re-read take `'Feed Patients'!A1:AE5000`. The three schema 8 tabs stay
  mandatory on the migration day (that test looks at AC and AD only).
- **First run at schema 9** (a read whose header has no `Earlier pid(s)`, 30 columns): nothing stops. post prints
  `FEED NOTE`; the `01_feed_ops.json` row says `FIRST see FEED TABS below`, and that block has the line `Feed Patients
  grid (one time; nothing to do once it has 31 columns)`: `get_spreadsheet`, then `update_spreadsheet` `appendDimension`
  COLUMNS by 31 minus the count. The ops then write the header `A1:AE1` and only the rows with a non empty cell, with no Feed
  Changes rows. A read to AD on that day (a reader that refuses a range past the grid) gives the same migration; a read
  that keeps ending at AD makes every run one, and changes of the column are never logged.
- `SCHEMA_VERSION` 9 (Feed and Register Schema text, Meta); Feed Schema has its own row, the Meta `tabs` note names it.
- Tests: `tests/test_earlier_pids.py` (in run_e2e.sh), the differential against `pinned_tree.BEFORE_EARLIER_PIDS`
  (`pinned_tree.without_earlier_pids`).

## Preliminary cultures, drugs that are off, missing MRNs (Chris 28.12.2026)

- **Preliminary cultures.** `'Finalised results'` also holds results with no sign-off. `cultures.read_archive` reads column
  R `Stage`: `PRELIM` is preliminary, `FINAL` final. Any other Stage (blank, a typo, a read that ends before R): a Sign-off
  that starts "No sign-off" is preliminary, anything else final. Read `'Finalised results'!A1:U5000`. The packets say `OPEN ... prelim`,
  Feed Cultures says `Not final, latest dd/mm/yy`; post compares every cell, so rows written Final before are rewritten on
  the next run, each with its Feed Changes row. In Feed Micro, the register rows and the AMS rows a micro line tagged
  `(not signed off ...)`, `(unchanged since ...)`, `(unsigned)` or `prelim` is Preliminary. The coverage gate asks for each
  such culture (`preliminary culture`: a micro line with one of these words or "no ID", or a pending) and stops build
  (`prelim culture as final`) on a micro, micro_recap or WA line that gives it without one: on a card line (micro_recap; a WA line
  labelled Micro or naming a culture, never an issue, On, Support or Plan line) each part between `|` or `;` is read by
  culture: any text after the specimen and its date, up to the next culture's date, is a result, and it needs its own open
  word, a bracketed tag closing the part, or the line closing with one `(unsigned)` or saying "all prelim". Dates listed
  together share the text after them. A part naming the specimen with no date counts when it gives what the row grew. A
  specimen of no family (oral, bile ...) is found by its own words. The collection date counts, never the date in
  `(final dd/mm)`. Beside a signed off culture of the same day and site, only a line naming its own organism counts.
- **Mixed results.** The Feed Cultures summary of a partly positive result gives its positive parts first, never "negative".
  The cards print micro_recap, updates and WA lines as written: a positive and a negative result in one comma list there
  is a validate_synth WARN (`mixed result`).
- **Drugs that are off.** `?-22/12` = stopped 22/12, start not known (`?-20/12, 24/12-`: restarted, the AMS row starts 24/12). `OFF` alone in place of the segments = never started,
  or off with no date: `Valac PO BID OFF (never started)`; the cards print `Valac PO OFF`, the Feed End `OFF`, Running N. An
  open `?-` whose note says never started, not given, stopped, withheld or on hold is a validate_synth ERROR, unless the
  drug is standing on today's AS list.
- **checks_R.** A bracketed date or room number is no dose (`is_room`): a census room
  (`census.json` beside the file) that is no round number, a room word before it, a lettered room beside it, or a census
  name after it. A drug or dose word before the bracket (across "." and ":" too) still fails, and so does a capitalised
  word that is no census name right before or right after the bracket (`Zyvox (457)`).
- **Missing MRNs.** Never mentioned in the reconciliation email: the mention is taken out of an item where it stands on
  its own (in brackets, opening a sentence, closing a clause) and the item stays; inside a sentence it is left as written.
  Only an item with no "?" and no word beyond the mention, filler words and one census or state patient's own name, room
  or pid goes to the run log (`recon.mrn_only`; recon needs `--census` or `--state` to know a name). A Gemini item is
  judged without the run's own reply. MRNs that differ stay a question.
- Tests: `tests/test_prelim_off_mrn.py` (in run_e2e.sh).
