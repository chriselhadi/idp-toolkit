# IDP research tables

Written every run by `idp/idp/export.py` into the Drive folder `IDP_Data/tables`, one CSV per table per day:
`<table> YYYY-MM-DD.csv`. Columns never change within a schema version, so a month or a year is one concatenation
(`pandas.concat(map(pd.read_csv, glob("abx_courses *.csv")))`). Dates are ISO `YYYY-MM-DD`. Every table is keyed by
`pid`, the stable patient id the pipeline assigns on first appearance and carries across days and spelling changes.

The AMS workbook is the backbone: `ams_sheet` + `ams_first_row` locate each patient's current entry in the AMS sheet
(the tab and the row the block starts on), so every daily row joins to the AMS register and to its history.
`ams_courses` and `ams_cultures` hold what the AMS sheet itself recorded, next to what the morning run recorded
(`abx_courses`, `micro`); the `verification` rows with codes `X_...` are where the two disagreed.

Identifiers (MRN, name, aliases) live only in `identifiers`. Share the other tables without it and the data set is
pseudonymised.

| Table | One row per | Columns |
|---|---|---|
| patient_days | patient on the census, per day | date, pid, active, new, uc, room, ward_group, fellow, tags, n_issues, n_running_abx, n_micro, n_pendings, fever, pressors, resp, one_liner, first_seen, days_on_service, ams_sheet, ams_first_row, ams_last_row, ams_finalised |
| abx_courses | antimicrobial line, per day | date, pid, drug, route, freq, issue, running, start, start_approx, stop, days, n_segments, note, line, phase_start, phase_days, phase_freq, n_phases |
| abx_segments | administration window | date, pid, drug, seg, start, start_approx, end, end_approx, open, single, days, route, freq, change, restart |
| micro | resulted or pending specimen, per day | date, pid, collected, prior, specimen, status (positive, prelim, pending, negative), result, to_verify, text |
| issues | ID issue, per day | date, pid, rank, dx, onset, onset_text, facts, status, n_abx |
| pendings | awaited item, per day | date, pid, item, since, age_days, gate, text |
| verification | finding of the cross-day checks | date, id, severity, code, pid, key, message, acknowledged |
| ams_courses | antimicrobial row in the patient's AMS-sheet entry, per day | date, pid, ams_sheet, ams_row, drug, drug_key, indication, start, end, ongoing |
| ams_cultures | culture row in the patient's AMS-sheet entry, per day | date, pid, ams_sheet, ams_row, collected, specimen_family, text, status, organism, ast, positive |
| identifiers | patient known to the state | date, pid, mrn, name, aliases, first_seen, last_seen, archived, ams_sheet, ams_first_row, ams_name, ams_mrn |

Notes
- `start_approx` / `end_approx` true: the date comes from the AS list only (pharmacy verification, not administration).
- Stage 2 (10.12.2026): a segment may carry its own route and frequency (a regimen change). Per segment `route` and `freq` are the regimen in force (inherited by a bare segment; `x1` for a single dose), `change` = the segment carries a prefix, `restart` = bare after a gap. Per course `freq` is the current regimen's frequency; `phase_start`, `phase_days`, `phase_freq` and `n_phases` describe the current phase, which starts at the last segment whose frequency class changed (q12h = BID; a single dose never opens a phase). `phase_days` sums that phase's segments like `days`.
- `days` sums the segments, so a drug held and restarted is not inflated. Each segment counts end minus start (a running one ends today): started today, or a single dose, is 0 (changed 17.11.2026; it was end minus start plus one).
- The daily snapshot design means a course appears on every day it is on record; deduplicate on (pid, drug, start)
  for course-level analysis, and take the last date per course for its final state.
- `IDP Dashboard YYYY-MM-DD.json` in the same folder holds the full structured day the app reads (schema 1).

`one_liner` (patient_days, state synth): four segments separated by " ; ": `<age><sex>, <background>...` ;
`prior adm <mm/yyyy> <what for>` (optional) ; `adm <dd/mm> <how / where> w/ <presentation>` ; `IM: ...` (last).
Preferred layout, checked by validate_synth.py as an advisory WARN only ("one_liner shape (advisory)"); the AMS Register app reads these segments for the round card.
