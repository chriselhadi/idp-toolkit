# idp-toolkit

Python toolkit for the ID service daily handout pipeline (LAU Medical Center AMS service). Contains no patient data and no document IDs: those live in the scheduled task prompt.

Runs in a fresh cloud container each morning: `bash bootstrap.sh <repo_url> /tmp/idp` clones this repo to `/tmp/idp/toolkit`.

## Scripts (`idp/`)

| Script | Role |
|---|---|
| `recover.py` | Pull an inline tool result out of the session transcript (`--needle`, `--gmail-raw`) so nothing is retyped |
| `parse_as.py` | Pharmacy AS list email (RAW) -> patients + orders; reads attachments and inline HTML tables |
| `parse_wards.py` | Ward handoff Google Docs and the Pediatrics Handoff .docx (`read_file_content` spills) -> patient rows with HDR/MEDS/PENDINGS/SYNTHESIS cells; `--probe` shows shape |
| `fellow_edits.py` | Fellow-edited service list write-ups of census patients -> out/fellow_edits.txt (labelled source: the fellow's text as written, ASCII folded, Plan block first); `check`: fellow-edited patients with no labelled CHANGES entry and no WAIVED entry |
| `recipient.py` | The one allowed email recipient from `IDP_RECIPIENT` and `in/recipient.txt` of the run dir (no address in the code); fails closed when missing, unreadable, not one plain address, or env and file differ |
| `parse_ams.py` | AMS workbook xlsx (`download_file_content` spill) -> archive blocks with fellow, last date, to-dos; `--probe` shows sheets |
| `match.py` | Membership, stable `pid`, room resolution, AMS audit, AS delta; writes `census.json`, `delta.json`, `flags.txt`, `packets.txt` |
| `validate_synth.py` | Grammar and voice checks on the hand-written `synth.py`; errors block the build |
| `render.py` | Column 1 text per patient (handout with `Update:`, recap without), day counts and pending ages computed |
| `build_html.py` / `verify_handout.py` | The handout as a printable HTML email body (since 14.09.2026, no attachment) and the check that the sent text matches |
| `verify_part.py` | Byte-level check of what arrived in Gmail (state parts) |
| `build_docx.py` / `verify_docx.py` / `split_docx.py` | Retired DOCX attachment path, kept for reference only |
| `report.py` | Run-status line, Delta Report text + HTML with the AMS block, flags for the handout email |
| `state_io.py` | `finalize` today's state, `pack` it into plain-text email parts, `verify-part` a sent part, `unpack` tomorrow |
| `preflight.py` | Pre-send checks on every deliverable (sizes, dashes, background:, state headers); `build.py` runs it last |
| `run.py` | Stage commands `prep` / `build` / `post` (28.11.2026): every local step in order, one line each, `STAGE FAIL: <step>: <reason>` at the first failed gate; `post` writes `out/post_ops/` (ordered Drive/Sheets writes + INDEX.txt; no `IDP Culture Alerts` Drive file since 13.12.2026, out/culture_alerts.txt is a local run log file); `op`, `chkw`, `sendcheck`, `chaincheck`; round 2: feed read gate, `--skip-base`, `--accept-chain`, full-base triggers, `last_run_utc` |
| `coverage_gate.py` | Zero-loss gate: dated source sentences and final cultures of census patients must be in a rendered field or in `WAIVED` (also `idp10.py coverage`) |
| `build.py` | Orchestrator: validate -> report -> render -> delta -> state -> coverage -> recap (no HTML handout since 28.11.2026) |
| `cards.py` / `recon.py` | The clinical "!!" lines of both round cards (conflicts, not applied) and the culture alerts: since 07.12.2026 no culture line on a card; every alert, both kinds, no cap, in `out/culture_alerts.txt` (a local run log file; no Drive file since 13.12.2026), culture items (as the router classifies them) in the run log only, never in the ID Reconciliation |
| `vital.py` | VITAL CULTURES of the ID Reconciliation email (Chris 13.12.2026, called by recon.py with `--archive`): positive sterile site cultures and carbapenem resistant or VRE isolates in the structured culture rows of the Register and Feed Cultures (never free text), collected in the last 14 days, on no record in the Daily Cultures Archive ('Finalised results'), the Culture Digest or the daily Cultures files of the last 14 days; informational, own `[v...]` keys (a reply `v...: answer` dismisses a line), never under NEEDS YOU |
| `freq.py` | Antimicrobial frequencies (07.12.2026): canonical token for the synthesis and validator (TIW, BIW, q48h, OD ...), the reader token `FREQ_RE` and `canon_token` (datamodel, the AMS app's port) and `freq_class` (q12h = BID); `freq_free`/`all_freqs` (free text) are a library for stage 3, not used by any pipeline path yet |
| `datamodel.py` (stage 2, 10.12.2026) | `parse_abx` reads segments with their own route and frequency (a regimen change): per segment regimen, course and regimen day counts (phase); `split_segment`, `dates_only`, `dates_only_line` for the renderers, the validator, the Feed `Segments` column (schema 7) and `idp10.abx_row`; no doses |
| `phonetic.py` | Phonetic name keys (Chris 08.12.2026): one key for the spellings of a name that sound alike (Marie / Mary, Fatima / Fatmeh). FLAG ONLY: match.py never links by sound; it writes `phonetic candidate: ... NOT linked, flag only (age, sex, MRN facts)` lines into flags.txt for the roster and synthesis agent to resolve |
| `segdates.py` | Course segment dates across the new year (08.12.2026): the start against today, the end against its own start (20/12-03/01 runs into the next year); used by validate_synth, datamodel, render and render_wa |
| `cultures_hist.py` | Historical, unverified culture rows (Chris 13.12.2026): the archive's `Historical (unverified)` tab (`in/cx_historical.json`) -> `out/cultures_historical.txt` (headed `HISTORICAL, UNVERIFIED`, census patients by MRN, every line tagged `(unverified historical: <source>)`, clashes with `Finalised results` or a daily Cultures file dropped); patient history only, never cultures.json, the Feed, alerts or membership; absent file: nothing read |

## Dry run

`tests/run_e2e.sh` builds a fictional census end to end and must print `E2E OK`.

CI (`.github/workflows/tests.yml`) runs the full test set on every pull request and every push to main. After a green run on main, the tag `tested` moves to that commit: the daily run and the side sessions use `tested` (main only as a fallback that writes a run item).
