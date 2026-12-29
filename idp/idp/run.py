#!/usr/bin/env python3
"""Stage commands for the daily run (Chris, 28.11.2026, decision A). Run from the work dir (/tmp/idp).

The agent keeps every MCP read and write (Gmail, Drive, Sheets) and the judgment (roster.txt, synth_delta.py,
roster_out.txt, replies); run.py only runs the local steps, in order, and stops at the first failed gate:

  run.py prep  --date YYYY-MM-DD [--as-missing] [--allow-orphans] [--skip-base] [--accept-chain]
  run.py build --date YYYY-MM-DD --long-date "28 November 2026" [--coverage-warn]
  run.py post  --date YYYY-MM-DD [--op-gap N]
  run.py op    <ops.json> <n>                       print op n (from 1) of an ops file for update_values
  run.py chkw  <ops.json> <n> <readback.json>       compare op n with a get_values read-back: CHKW MATCH / MISMATCH
  run.py chkw-range <ops.json> <k1> <k2> <readback.json>   one read-back covering ops k1..k2: CHKW MATCH / MISMATCH per
                                                    op, then CHKW RANGE MATCH / MISMATCH
  run.py coalesce <ops.json> <out.json> [--max-chars N] [--max-gap N]   merge adjacent ranges of one tab (post does it)
  run.py sendcheck <sent_message.json> <field=file>...   a sent email (Gmail get_message) against its files, per field
  run.py sendcheck <readback.json> --recipient-only       the recipient rule alone on a parsed or RAW readback
                                                    EXACT / EQ_mod_trailing_ws / EQ_mod_transport / DIFF; SENDCHECK OK
  run.py chaincheck <chain.txt> --date YYYY-MM-DD [--state in/state.json] [--accept-chain]
                                                    CHAIN CHECK OK / WARN / FAIL (the check prep runs on in/chain.txt)
  run.py absence-reset --doc floors|icu|cardio|neuro|peds|roster|svc [--state in/state.json]
                                                    a source smaller for good: a fresh absence baseline (it seeds again)

Round 2 (28.11.2026): prep and post stop (STAGE FAIL: feed reads: ...) unless every in/feed_now/<tab>.json of
patients antimicrobials micro labcx dailyreport changes evolution review rules answered exists, parses and has a header
row (and in/reg_Verification.json, when present); no write op is ever emitted for a tab whose read is missing. A prep
re-run keeps the judgment work (synth_delta.py, out/review_replies.json, out/roster_out.txt, in/roster*.txt,
out/verification_requests.json; "Applied as" in out/answered_rows.json; addrule rows in out/rule_rows.json) and prints
"preserved: ...". prep checks in/chain.txt (the unpackchain output) and the state date (yesterday), prints the state's
last_run_utc and the NEW / READMISSION lines of the base; a failed base no longer stops the later steps (prep still
ends STAGE FAIL: base; --skip-base skips it). post writes state["last_run_utc"], turns out/verification_requests.json
into C- rows, and writes a full base when 6+ patches follow the base, the chain fell back, or the base is dated today.
The state patch is built on the state the chain unpacked to (in/state_chain.json once in/state.json was edited);
when in/chain.txt does not give that state's sha256, or no file has it, post writes a full base.

Each step prints one summary line ("  <step>: <its result line>"); its full output goes to out/stage_logs/.
A failed gate prints "STAGE FAIL: <step>: <reason>" and exits 1; a finished stage prints "STAGE OK: <stage> ...".

prep (after the morning gather; inputs under in/):
  feed snapshot  in/feed_now -> in/feed_before (the feed as Gemini last had it, before any feed write today)
  parse_wards    in/floors.json in/icu.json in/cardio.json in/neuro.json in/peds.json -> in/wards.json, out/ward_stats.json
                 (each optional: a missing file goes as MISSING; peds = the Pediatrics Handoff, rows doc "Pediatrics");
                 one [note] run item per missing doc and per failed read (0 rows, or rows < a quarter of 20+ table
                 lines); none when no doc file is in in/ and in/wards.json is used as it is. match's ward-row-fall
                 reason leaves out missing docs and a failed Pediatrics read (not a failed adult doc); the 40%
                 ceiling and the jump of 4 always apply
  parse_ams      in/ams_spill.json, in/ams2_spill.json -> in/ams.json (merged)
  edits          in/edits_dl/ -> in/edits.json (or {"edits": []})
  state_merge    in/state.json --find (report only)
  regjoin2       in/reg_Register.json + in/reg_History_*.json -> in/register.json (when the register was read)
  match          in/state.json in/as_today.json in/wards.json in/ams.json, --roster in/roster.txt, --ward-stats,
                 --last-delta-sent $(cat in/last_delta_sent.txt), --as-yday in/as_yday.json (if present),
                 --update-text in/email_today.txt in/service_list.json; --as-missing: yesterday's list for rooms only,
                 no delta, the state records the missed day (rule C); out/peds_cs_id.json -> one [membership] run item per fresh
                 Pediatrics Handoff Cs ID row whose MRN is not on the census or removed[] (nor a record removed in the app,
                 Chris 19.12.2026); --service-lists
                 in/service_lists/*.json (every other service list file since the last run, when the folder exists) and
                 --edits in/edits.json (app 'Final note on leaving the ID list' edits): app removals stick; out/membership_q.json
                 -> one [membership] run item per app-removed patient named again today (re-add?; none for a same-stay Cs ID
                 tag alone, Chris 19.12.2026; none for one new on the AS list by repeated orders,
                 back as a new admission, Chris 20.12.2026) and a [note] for removal
                 entries read as absent (Chris 10.12.2026); a [note] "Dropped from the ID list (settled)" per patient
                 dropped after 2 complete runs absent from every patient source, and a [note] when a short or missing
                 source paused that count (Chris 10.12.2026)
  day updates    out/packets.txt -> out/day_updates.txt; in/service_list.json -> out/app_handoffs.txt
  fellow edits   in/service_list.json + out/census.json -> out/fellow_edits.txt/.json: fellow-edited write-ups of census
                 patients (pid, else MRN), the text as written (ASCII folded), Plan block first, labelled "Service list,
                 fellow edited <updated_at>"; a source only (the output rules and their checks apply to the synthesis);
                 no service list: yesterday's out/fellow_edits.* removed
  cultures       in/cultures.txt (--archive in/cx_archive.json) -> out/cultures.json, out/cultures_packets.txt
  historical     in/cx_historical.json (the archive's 'Historical (unverified)' tab, Chris 13.12.2026) ->
                 out/cultures_historical.txt/.json (cultures_hist.py): rows of census patients by MRN, clashes with
                 'Finalised results' or a daily Cultures file dropped, every line tagged '(unverified historical:
                 <source>)'; patient history only, never cultures.json, the Feed, alerts, membership, age or room;
                 absent: not read, nothing written; missing, empty or unreadable tab: a [note] run item, never a failure
  base           idp10 base -> synth_base.py
  vqueue         in/reg_Verification.json -> out/vqueue.txt
  review         in/feed_now/review.json -> out/review_open.txt (if read)
  recon reply    in/recon_prev.txt -> in/recon_prev.json (parsed here); in/recon_reply.txt (if not empty) ->
                 out/chris_answers.*, answered_rows.json, rule_rows.json, undo_ops.json; then promote: proposed rules
                 shown in one email without an undo -> out/promote_ops.json and in/active_rules.txt (rules that bind)
  svccheck       in/service_list.json vs in/roster_yday.txt
build (after synth_delta.py and out/roster_out.txt are written):
  apply, validate_synth (0 errors; 'WARN [note] age:' lines -> out/run_items_build.txt), evolve (0 unexplained),
  fellow check (warning: fellow-edited patients with no labelled CHANGES entry and no WAIVED entry -> [note] run items), coverage gate (out/coverage_gate.txt; synth.py WAIVED),
  id_list.py + checks_R idlist/text, build.py (PREFLIGHT OK and BUILD OK on its stdout; render_wa writes the cards and
  out/culture_alerts.txt, every culture alert, none on the cards since 07.12.2026), recap_html.py,
  wa_handout.py (out/census_wa.json when present), checks_R text on every output that is sent. No HTML handout.
  short points (Chris 16.12.2026): short_points.py check on out/short_points.json, the synthesis's judgment file for the
  IDP Feed tab 'Short Points' (SHORT POINTS OK; FAILED stops build; a missing file is SHORT POINTS WARN, header only).
post (after the sends, out/feed/replies.json, out/review_replies.json and out/answered_rows.json "Applied as"):
  ams_blocks, idp11 final, idp10 watch, backfill key, idp11 feed (pre-write state in/feed_before), schema, checkreg,
  vwrite, reviewreply, recon.py (every input; --items out/run_items_all.txt when present; --run-log out/run_log.txt
  --keep-state: routes items out of the email, hold counters into out/state_new.json; --archive in/cx_archive.json
  for the VITAL CULTURES section, Chris 13.12.2026; Gemini disputes it auto-closed, Chris 18.12.2026, in
  out/autoclose_rows.json, appended to Answered Items after out/answered_rows.json), checks_R text out/recon.txt,
  drive_state patch or full base; short_points.py ops (the same check; in/feed_now/short_points.json, the optional
  read of 'Short Points'!A1:E5000) -> out/feed/short_points_ops.json, the tab rewritten whole; then
  IDP Feed schema 8 (Chris 17.12.2026): idp11 feed also gives the Feed WA, Feed Off List and Feed AS List ops
  (NN_feed_wa|feed_off_list|feed_as_list.json right after NN_feed_ops.json, the last with FEED MATCH --tabs; a FEED
  TABS block when a tab was not read, or on the day Feed Patients is widened: schema 9, 24.12.2026, 31 columns); then
  out/post_ops/NN_<what>.json and out/post_ops/INDEX.txt: the Drive/Sheets writes in order, their target and how to
  verify each; the last Drive file is the state (base or patch parts). No IDP Culture Alerts Drive file since
  13.12.2026 (Chris): post still rebuilds the local run log file out/culture_alerts.txt with build's function
  (render_wa.py --alerts-only) and folds dashes; a difference from build's saved copy (out/culture_alerts_build.txt)
  is a [note] run item; the culture machinery never stops post or build (checks_R on it a warning line only). Targets: in/targets.json {"feed": id, "register": id, "state_folder": id} (kept out of the repo).
"""
import argparse, datetime as dt, glob, json, os, re, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
PY = sys.executable
TOOLS_CANDIDATES = [os.path.join(HERE, "..", "..", "tools"), os.path.join(os.getcwd(), "tools")]


class StageFail(Exception):
    pass


class Stage:
    def __init__(self, name, work):
        self.name, self.work, self.n, self.soft = name, work, 0, False
        self.logs = os.path.join(work, "out", "stage_logs")
        os.makedirs(self.logs, exist_ok=True)
        print("STAGE %s (%s)" % (name, work))

    def p(self, *parts):
        return os.path.join(self.work, *parts)

    def has(self, *parts):
        q = self.p(*parts)
        if os.path.isdir(q):
            return bool(os.listdir(q))                  # round 2 T1: an empty directory is not a read
        return os.path.exists(q) and os.path.getsize(q) > 0

    def opt(self, *parts):
        return self.p(*parts) if self.has(*parts) else "MISSING"

    def fail(self, step, reason):
        if self.soft:                                   # a deferred gate (prep base): the later steps run first
            print("  %s: FAILED (STAGE FAIL deferred to the end of the stage): %s" % (step, reason))
            raise StageFail(reason)
        print("STAGE FAIL: %s: %s" % (step, reason))
        raise StageFail(step)

    def note(self, step, text):
        print("  %s: %s" % (step, text))

    def run(self, step, argv, ok=None, okrc=(0,), tee=None, must_not=None, summary=None, ok_any=None):
        """Run a toolkit script; gate on exit code and (optional) a token on stdout. Returns stdout."""
        self.n += 1
        r = subprocess.run([PY] + [str(x) for x in argv], capture_output=True, text=True, cwd=self.work)
        out = r.stdout + (("\n[stderr]\n" + r.stderr) if r.stderr.strip() else "")
        log = os.path.join(self.logs, "%s_%02d_%s.txt" % (self.name, self.n, re.sub(r"\W+", "_", step)))
        open(log, "w", encoding="utf-8").write(out)
        if tee:
            open(self.p(tee), "w", encoding="utf-8").write(r.stdout)
        lines = [l for l in r.stdout.splitlines() if l.strip()]
        tokens = list(ok) if isinstance(ok, (list, tuple)) else ([ok] if ok else [])   # every token must appear
        anyt = list(ok_any or [])                                                  # one of these must appear
        hit = [l for l in lines if any(t in l for t in tokens + anyt)] if tokens or anyt else []
        summ = (hit[-1] if hit else (lines[-1] if lines else "(no output)")).strip()
        if r.returncode not in okrc:
            err = [l for l in (r.stderr or "").splitlines() if l.strip()]
            why = (err[-1] if err and r.returncode == 1 and not lines else summ)
            self.fail(step, "exit %d: %s (log %s)" % (r.returncode, why[:300], os.path.relpath(log, self.work)))
        for t in tokens:
            if not any(t in l for l in lines):
                self.fail(step, "no '%s' in its output; last line: %s (log %s)" % (t, summ[:300], os.path.relpath(log, self.work)))
        if anyt and not hit:
            self.fail(step, "none of %s in its output; last line: %s (log %s)" % (" / ".join(anyt), summ[:300], os.path.relpath(log, self.work)))
        if must_not:
            bad = [l for l in lines if must_not in l]
            if bad:
                self.fail(step, "%d line(s) '%s', e.g. %s" % (len(bad), must_not, bad[0][:200]))
        self.note(step, (summary or summ)[:300])
        return r.stdout


def T(script):
    return os.path.join(HERE, script)


def tool(script):
    for d in TOOLS_CANDIDATES:
        if os.path.exists(os.path.join(d, script)):
            return os.path.abspath(os.path.join(d, script))
    return os.path.join(TOOLS_CANDIDATES[0], script)


def dmy(iso, sep="."):
    d = dt.date.fromisoformat(iso)
    return d.strftime("%d" + sep + "%m" + sep + "%Y")


def jload(p, default=None):
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return default


def tab_values(p):
    o = jload(p)
    if isinstance(o, dict):
        return o.get("values") or []
    return o if isinstance(o, list) else []


# ------------------------------------------------------------------ round 2 gates and helpers
# T1: every feed tab the run reads; prep and post stop (STAGE FAIL naming the tab) when one is missing, does not parse or
# has no header row, so no write op is ever emitted for a tab whose read is missing (a missing read written "by position"
# overwrites the live tab from row 1 or 2).
FEED_TABS = ("patients", "antimicrobials", "micro", "labcx", "dailyreport", "changes", "evolution", "review", "rules", "answered")


SCHEMA8_TABS = ("wa", "off_list", "as_list")   # Chris 17.12.2026: Feed WA, Feed Off List, Feed AS List


def schema8_live(d):
    """The Feed Patients read carries schema 8's 'Updates other' and 'Listed since' (the migration has happened): the
    three schema 8 tabs exist, so their reads are required like every other (idp11 new_tabs_required)."""
    v = tab_values(os.path.join(d, "patients.json"))
    return bool(v) and isinstance(v[0], list) and {"Updates other", "Listed since"} <= {str(x).strip() for x in v[0]}


def tab8_problem(p):
    """A schema 8 tab read once schema 8 is live: present and a get_values result (an empty tab is a read: the feed writes
    its header); missing, an error text or an error result is not. The text says how to recover a tab that is absent."""
    o = jload(p, "BAD") if os.path.isfile(p) else None
    rows = (o.get("values") or []) if isinstance(o, dict) and not ("error" in o or o.get("isError")) and ("values" in o or "range" in o) \
        else (o if isinstance(o, list) else None)
    if isinstance(rows, list) and all(isinstance(r, list) for r in rows):   # a list of rows; a tool-result wrapper is not
        return None
    return ("%s (schema 8 tab; absent on the feed after a migration day that stopped part way: get_spreadsheet, "
            "update_spreadsheet addSheet as idp11 EXTRA_TABS gives its grid, save its read and run again)"
            % ("missing" if o is None else "not a read"))


def read_problem(p):
    """None when p is a get_values result with at least a header row; else why not."""
    if not os.path.isfile(p):
        return "missing"
    try:
        o = json.load(open(p, encoding="utf-8"))
    except Exception as e:
        return "does not parse (%s)" % str(e)[:80]
    vals = o.get("values") if isinstance(o, dict) else o
    if not isinstance(vals, list):
        return "has no values list"
    if not vals or not isinstance(vals[0], list) or not any(str(c).strip() for c in vals[0] if c is not None):
        return "empty (no header row)"
    return None


def gate_reads(S, step, d, names=FEED_TABS):
    rel = os.path.relpath(d, S.work)
    if not os.path.isdir(d) or not os.listdir(d):
        S.fail(step, "%s is %s: read every feed tab first (%s); no write op is emitted for a tab whose read is missing"
               % (rel, "empty" if os.path.isdir(d) else "missing", ", ".join(n + ".json" for n in names)))
    extra = SCHEMA8_TABS if schema8_live(d) and names == FEED_TABS else ()
    bad = [(n, read_problem(os.path.join(d, n + ".json"))) for n in names] + \
          [(n, tab8_problem(os.path.join(d, n + ".json"))) for n in extra]
    names = tuple(names) + extra
    bad = [(n, w) for n, w in bad if w]
    if bad:
        S.fail(step, "feed tab read %s: re-read the tab(s) and run the stage again (no write op is emitted for a tab whose "
               "read is missing)" % "; ".join("%s/%s.json %s" % (rel, n, w) for n, w in bad))
    S.note(step, "%s: all %d feed tab reads present with a header row" % (rel, len(names)))


def gate_one(S, step, *parts):
    """A register tab read that the run writes after (Verification): present means it has a header row."""
    w = read_problem(S.p(*parts))
    if w:
        S.fail(step, "%s %s: re-read it (no write op is emitted for a tab whose read is missing)" % ("/".join(parts), w))


CHAIN_OK = re.compile(r"CHAIN OK: base (\S+) \+ (\d+) patch\(es\) (\S+) -> state dated (\S+?),")


def chain_check(text, date, state_date=None):
    """T4: the unpackchain output (in/chain.txt) against today's date -> (fails, chain_warns, warns, info).
    fails: no CHAIN OK, state.json not the chain's state, state dated today or later. chain_warns: 'sha mismatch' /
    'not applied' lines (STAGE FAIL in prep unless --accept-chain). warns: state not dated yesterday."""
    yday = (dt.date.fromisoformat(date) - dt.timedelta(days=1)).isoformat()
    info = {"base": None, "patches": None, "state": None, "fallback": False}
    fails, cw, warns = [], [], []
    m = CHAIN_OK.search(text or "")
    if m:
        info.update(base=m.group(1), patches=int(m.group(2)), state=m.group(4))
    elif text is not None:
        fails.append("no CHAIN OK line in in/chain.txt%s" % (" (CHAIN FAILED)" if "CHAIN FAILED" in text else ""))
    lines = (text or "").splitlines()
    info["fallback"] = any(re.match(r"chain: (base \S+ incomplete .*skipped|fallback\b)", l) for l in lines)
    cw = [l.strip() for l in lines if "sha mismatch" in l or "not applied" in l]
    if state_date and info["state"] and state_date != info["state"]:
        fails.append("in/state.json is dated %s but the chain output says %s (save the unpackchain output as in/state.json)"
                     % (state_date, info["state"]))
    st = info["state"] or state_date
    if st:
        if st >= date:
            fails.append("the state is dated %s, not before today %s (today's own output, or the wrong state)" % (st, date))
        elif st != yday:
            warns.append("the state is dated %s, not yesterday %s: a missed day or a chain that stopped early" % (st, yday))
    return fails, cw, warns, info


def utc_now():
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def run_start(S, date):
    """T10: the run's start (first prep of the day, out/run_start_utc.txt '<date> <utc>'); None when not recorded."""
    try:
        d, t = open(S.p("out", "run_start_utc.txt"), encoding="utf-8").read().split()[:2]
        return t if d == date else None
    except Exception:
        return None


def base_lines(stdout):
    """T8: the NEW and READMISSION lines of idp10 base, shown on the console."""
    return [l.strip() for l in stdout.splitlines() if ": NEW (" in l or ": READMISSION," in l]


# T2: judgment work a prep re-run must never destroy
KEEP_FILES = [("synth_delta.py",), ("out", "review_replies.json"), ("out", "roster_out.txt"), ("out", "verification_requests.json"),
              ("in", "roster.txt"), ("in", "roster_yday.txt")]
KEEP_MERGE = [("out", "answered_rows.json"), ("out", "rule_rows.json")]


def keep_snapshot(S):
    snap, d = {}, S.p("out", "prep_keep")
    for parts in KEEP_FILES + KEEP_MERGE:
        if os.path.isfile(S.p(*parts)):
            snap[parts] = open(S.p(*parts), "rb").read()
            os.makedirs(d, exist_ok=True)                 # a copy on disk as well, for a by-hand recovery
            open(os.path.join(d, "_".join(parts)), "wb").write(snap[parts])
    return snap


def keep_restore(S, snap):
    """Put back what prep must not change; merge answered/rule rows: 'Applied as'/'Until' and addrule (proposed) rows."""
    msgs = []
    for parts in KEEP_FILES:
        if parts not in snap:
            continue
        p = S.p(*parts)
        cur = open(p, "rb").read() if os.path.isfile(p) else None
        if cur != snap[parts]:
            open(p, "wb").write(snap[parts])
            msgs.append("/".join(parts) + " (restored)")
        else:
            msgs.append("/".join(parts))
    k = ("out", "answered_rows.json")
    if k in snap:
        try:
            old = json.loads(snap[k].decode("utf-8")) or []
        except Exception:
            old = []
        new = jload(S.p(*k), []) or []
        by = {}
        for r in new:
            r += [""] * (6 - len(r))
            by[r[0]] = r
        na = nk = 0
        for r in old:
            r = list(r) + [""] * (6 - len(r))
            if r[0] in by:
                if r[4] and not by[r[0]][4]:
                    by[r[0]][4] = r[4]; na += 1
                if r[5] and not by[r[0]][5]:
                    by[r[0]][5] = r[5]
            elif r[4]:
                new.append(r); by[r[0]] = r; nk += 1
        json.dump(new, open(S.p(*k), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        msgs.append("out/answered_rows.json (%d 'Applied as' kept%s)" % (na + nk, (", %d row(s) no longer in the reply kept" % nk) if nk else ""))
    k = ("out", "rule_rows.json")
    if k in snap:
        try:
            old = json.loads(snap[k].decode("utf-8")) or []
        except Exception:
            old = []
        new = jload(S.p(*k), []) or []
        texts = {str(r[2]).strip() for r in new if len(r) > 2}
        tab = S.p("in", "feed_now", "rules.json")
        from recon_reply import _next_no
        na = 0
        for r in old:
            if len(r) > 4 and r[4] == "proposed" and str(r[2]).strip() not in texts:
                new.append([_next_no(tab if os.path.exists(tab) else None, new)] + list(r[1:]))
                texts.add(str(r[2]).strip()); na += 1
        json.dump(new, open(S.p(*k), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        msgs.append("out/rule_rows.json (%d addrule row(s) kept)" % na)
    return msgs


def add_run_items(S, items, append=False):
    """Run items prep raises (chain check, ward doc reads, Pediatrics Cs ID rows): out/run_items_prep.txt, rewritten by
    the first call of each prep (the chain check) and appended to after; post hands them to recon --items."""
    p = S.p("out", "run_items_prep.txt")
    open(p, "a" if append else "w", encoding="utf-8").write("".join(i + "\n" for i in items))


def _dm(iso):
    return "%s/%s" % (iso[8:10], iso[5:7]) if isinstance(iso, str) and len(iso) >= 10 else "?"


def membership_item(x):
    """A run item from match.py's out/membership_q.json (Chris 10.12.2026), on one line (every whitespace run folded)."""
    return " ".join(_membership_item(x).split())


def _mrn(x):
    """' (MRN n)', or nothing when the MRN is not known: a missing MRN is never mentioned to Chris (28.12.2026)."""
    return " (MRN %s)" % x["mrn"] if x.get("mrn") else ""


def _membership_item(x):
    """An app-removed patient named again today (kept off, re-add?) or a [note] for removal entries read as absent."""
    if x.get("kind") == "note":
        return "[note] " + str(x.get("text") or "")
    if x.get("kind") == "dropped":   # settled, a membership fact only (its "removed:" flag line goes to out/fixed.txt)
        return "[note] Dropped from the ID list (settled): %s %s%s: absent %d runs from every patient source since %s" % (
            x.get("room") or "?", x.get("name") or "?", _mrn(x), x.get("runs") or 2, _dm(x.get("since")))
    if x.get("kind") == "gone":   # Chris 16.12.2026: a signed-off patient gone from every source, settled (its flag goes to out/fixed.txt)
        return "[note] Signed off, absent from every patient source (settled): %s %s%s: %d runs since %s, signed off %s" % (
            x.get("room") or "?", x.get("name") or "?", _mrn(x), x.get("runs") or 2, _dm(x.get("since")), _dm(x.get("signed_off")))
    if x.get("kind") == "plan_note":
        return "[membership] %s %s%s: %s: discharged or signed off? remove from the list?" % (
            x.get("room") or "?", x.get("name") or "?", _mrn(x), x.get("detail") or "?")
    also = ("; also %s" % "; ".join(x["also"])) if x.get("also") else ""
    return ("[membership] %s %s%s: removed in the app %s; %s%s: kept off the list; re-add?"
            % (x.get("room") or "?", x.get("name") or "?", _mrn(x), _dm(x.get("removed_on")), x.get("detail") or "?", also))


WARD_SLOTS = [("floors", "floors"), ("icu", "ICU"), ("cardio", "cardiology"), ("neuro", "neurology"), ("peds", "Pediatrics Handoff")]


def ward_read_items(stats):
    """[note] run items for the ward docs (05.12.2026): one per slot missing today, one per doc that looks like a
    failed read (0 patient rows, or over 20 table lines with fewer rows than a quarter of them)."""
    items = []
    for slot, label in WARD_SLOTS:
        st = stats.get(slot) if isinstance(stats.get(slot), dict) else {"status": "missing"}
        if st.get("status") not in ("read", "failed"):
            items.append("[note] Ward handoff not read today: the %s doc (in/%s.json missing); its patients have no ward row "
                         "from it" % (label, slot))
        elif st.get("status") == "failed" or not st.get("rows") or (st.get("table_lines", 0) > 20 and st["rows"] * 4 < st["table_lines"]):
            items.append("[note] Ward handoff read looks failed: the %s doc (in/%s.json) gave %d patient row(s) from %d table "
                         "line(s); re-read it" % (label, slot, st.get("rows", 0), st.get("table_lines", 0)))
    return items


# ------------------------------------------------------------------ prep
def write_day_updates(packets, out):
    """Spec 7.0 1b (was an awk line): headers of census packets with their [PENDINGS], [SYNTHESIS] and ward doc lines."""
    L, keep = [], False
    for ln in open(packets, encoding="utf-8", errors="ignore").read().splitlines():
        if ln.startswith("=== "):
            keep = "OFFLIST" not in ln
            if keep:
                L.append(ln)
            continue
        if keep and (ln.startswith("[PENDINGS]") or ln.startswith("[SYNTHESIS]") or ln.startswith("--- ward doc")):
            L.append(ln)
    open(out, "w", encoding="utf-8").write("\n".join(L) + ("\n" if L else ""))
    return sum(1 for l in L if l.startswith("=== "))


def write_app_handoffs(svc_p, out):
    """out/app_handoffs.txt, the App write-ups source: last_edit_at, every patients[] entry's write-up as written
    (fellow edited or not; '(no write-up)' when empty), then the service list's handoff_text. Unchanged by the
    fellow-edits step, which adds out/fellow_edits.txt for the fellow-edited entries only."""
    s = jload(svc_p, {}) or {}
    L = ["last_edit_at %s" % s.get("last_edit_at")]
    for q in s.get("patients") or []:
        L.append("\n## %s %s %s %s \n %s" % (q.get("pid"), q.get("room"), q.get("name"), q.get("updated_at"), q.get("handoff") or "(no write-up)"))
    L.append("\n## handoff_text\n %s" % s.get("handoff_text", ""))
    open(out, "w", encoding="utf-8").write("\n".join(L) + "\n")
    return len(s.get("patients") or []), sum(1 for q in s.get("patients") or [] if q.get("handoff"))


def prep(a, S):
    snap = keep_snapshot(S)
    ok = False
    try:
        res = prep_steps(a, S)
        ok = True
        return res
    finally:
        msgs = keep_restore(S, snap)
        if ok:
            S.note("preserved", ", ".join(msgs) if msgs else "nothing to preserve (first prep of the day)")


def prep_chain(a, S):
    """T4 and T10: the state the run starts from."""
    D = a.date
    st = jload(S.p("in", "state.json"), {}) if S.has("in", "state.json") else None
    if st is None:
        S.note("chain check", "no in/state.json (cold start): nothing to check")
        return []
    lr = st.get("last_run_utc")
    S.note("last run", "state last_run_utc %s" % lr if lr else
           "state has no last_run_utc: 'since yesterday's run' = the send time of the newest AS List Delta Report before today, else 24 h")
    text = open(S.p("in", "chain.txt"), encoding="utf-8", errors="ignore").read() if S.has("in", "chain.txt") else None
    fails, cw, warns, info = chain_check(text, D, st.get("date"))
    if fails:
        S.fail("chain check", "; ".join(fails))
    items = []
    if cw:
        if not a.accept_chain:
            S.fail("chain check", "%d chain line(s): %s. The state may be older than yesterday's run: find the missing or broken "
                   "part, or run prep --accept-chain (WARN and a run item)" % (len(cw), " | ".join(cw)[:300]))
        for l in cw:
            S.note("chain check", "WARN (--accept-chain): " + l)
            items.append("State chain: %s (accepted, state dated %s)" % (l, info["state"] or st.get("date")))
    for w in warns:
        S.note("chain check", "WARN: " + w)
        items.append("State chain: " + w)
    if info["fallback"]:
        S.note("chain check", "WARN: the chain fell back to the older base %s (post writes a full base)" % info["base"])
    if text is None:
        S.note("chain check", "no in/chain.txt (save the unpackchain output there): state dated %s checked only" % st.get("date"))
    elif not cw and not warns:
        S.note("chain check", "CHAIN CHECK OK: base %s + %d patch(es) -> state dated %s (yesterday)" % (info["base"], info["patches"], info["state"]))
    return items


def prep_steps(a, S):
    D, W = a.date, S.work
    # T1: every feed tab read present before anything else (an empty in/feed_now is not a read)
    gate_reads(S, "feed reads", S.p("in", "feed_now"))
    if S.has("in", "reg_Verification.json"):
        gate_one(S, "feed reads", "in", "reg_Verification.json")
    if run_start(S, D) is None:
        open(S.p("out", "run_start_utc.txt"), "w").write("%s %s\n" % (D, utc_now()))
    add_run_items(S, prep_chain(a, S))
    # feed snapshot before any feed write today (review item 1): post and recon read in/feed_before
    fb = S.p("in", "feed_before")
    shutil.rmtree(fb, ignore_errors=True)
    shutil.copytree(S.p("in", "feed_now"), fb)
    S.note("feed snapshot", "in/feed_now -> in/feed_before (%d tab files)" % len(os.listdir(fb)))
    docs = [S.opt("in", f + ".json") for f, _ in WARD_SLOTS]  # peds: 05.12.2026, optional like the others
    wstats = None
    if all(d == "MISSING" for d in docs) and S.has("in", "wards.json"):
        S.note("parse_wards", "no ward doc in in/: in/wards.json used as it is")
    else:
        wstats = S.p("out", "ward_stats.json")
        S.run("parse_wards", [T("parse_wards.py")] + docs + [S.p("in", "wards.json"), "--probe", "--stats=" + wstats])
        wi = ward_read_items(jload(wstats, {}))
        add_run_items(S, wi, append=True)
        if wi:
            S.note("ward reads", "%d [note] run item(s) in out/run_items_prep.txt (missing or failed ward doc reads)" % len(wi))
    if S.has("in", "ams_spill.json"):
        S.run("parse_ams", [T("parse_ams.py"), S.p("in", "ams_spill.json"), S.p("in", "ams.json"), "--probe", "--date=" + D])
        if S.has("in", "ams2_spill.json"):
            S.run("parse_ams2", [T("parse_ams.py"), S.p("in", "ams2_spill.json"), S.p("in", "ams2.json"), "--probe", "--date=" + D])
            A, B = jload(S.p("in", "ams.json"), []), jload(S.p("in", "ams2.json"), [])
            json.dump(A + B, open(S.p("in", "ams.json"), "w", encoding="utf-8"))
            S.note("ams merge", "%d + %d blocks -> in/ams.json" % (len(A), len(B)))
        else:
            S.note("ams merge", "no history workbook (in/ams2_spill.json): live workbook only")
    else:
        S.note("parse_ams", "no in/ams_spill.json: %s" % ("in/ams.json used as it is" if S.has("in", "ams.json") else "AMS MISSING"))
    if S.has("in", "edits_dl") and os.listdir(S.p("in", "edits_dl")):
        S.run("edits", [T("edits.py"), "collect", S.p("in", "edits_dl"), S.p("in", "edits.json")], ok="EDITS OK")
    elif not S.has("in", "edits.json"):
        json.dump({"edits": []}, open(S.p("in", "edits.json"), "w"))
        S.note("edits", "no app edit files: in/edits.json = {\"edits\": []}")
    else:
        S.note("edits", "no in/edits_dl: in/edits.json kept")
    if S.has("in", "state.json"):
        S.run("state_merge --find", [T("state_merge.py"), S.p("in", "state.json"), "--find"])
    else:
        S.note("state_merge --find", "no in/state.json (cold start)")
    if S.has("in", "reg_Register.json"):
        hist = sorted(glob.glob(S.p("in", "reg_History_*_H[12].json"))) or ([S.p("in", "reg_History.json")] if S.has("in", "reg_History.json") else [])
        S.run("regjoin2", [T("idp11.py"), "regjoin2", S.p("in", "register.json"), S.p("in", "reg_Register.json")] + hist, ok="REGJOIN OK")
    # match.py
    roster = S.p("in", "roster.txt")
    if not S.has("in", "roster.txt"):
        S.fail("match", "in/roster.txt missing (write it from the service list, spec 6.1)")
    argv = [T("match.py"), S.opt("in", "state.json"), "MISSING" if a.as_missing else S.opt("in", "as_today.json"),
            S.opt("in", "wards.json"), S.opt("in", "ams.json"), S.p("out"), "--date", dmy(D), "--roster", roster]
    if S.has("in", "last_delta_sent.txt"):
        argv += ["--last-delta-sent", open(S.p("in", "last_delta_sent.txt")).read().strip()]
    if S.has("in", "as_yday.json"):
        argv += ["--as-yday", S.p("in", "as_yday.json")]
    if a.as_missing:
        argv += ["--as-missing"]
    elif not S.has("in", "as_today.json"):
        S.fail("match", "in/as_today.json missing: wait for the AS list, or after 08:00 Beirut run prep --as-missing")
    upd = [S.p("in", f) for f in ("email_today.txt", "service_list.json") if S.has("in", f)]
    if upd:
        argv += ["--update-text"] + upd
    if a.allow_orphans:
        argv += ["--allow-orphans"]
    if wstats:
        argv += ["--ward-stats", wstats]
    # 10.12.2026: every app removal since the last run: the other service list files (in/service_lists/*.json, saved by
    # the gather step) and the app edits carrying a 'Final note on leaving the ID list' (in/edits.json, collected above)
    svcs = sorted(glob.glob(S.p("in", "service_lists", "*.json")))
    if svcs:
        argv += ["--service-lists"] + svcs
    if S.has("in", "edits.json"):
        argv += ["--edits", S.p("in", "edits.json")]
    if S.has("in", "orphans_ok.txt"):
        argv += ["--orphans-confirmed", S.p("in", "orphans_ok.txt")]
    S.n += 1
    r = subprocess.run([PY] + argv, capture_output=True, text=True, cwd=W)
    open(os.path.join(S.logs, "prep_%02d_match.txt" % S.n), "w", encoding="utf-8").write(r.stdout + r.stderr)
    first = next((l for l in r.stdout.splitlines() if l.startswith("census ")), "")
    if r.returncode == 2:
        al = next((l for l in r.stdout.splitlines() if l.startswith("ORPHAN ALERT")), "orphan guard")
        S.fail("match", "%s (check the names printed PRESENT in out/stage_logs, then in/orphans_ok.txt or --allow-orphans)" % al)
    if r.returncode != 0 or not first:
        S.fail("match", "exit %d: %s" % (r.returncode, ((r.stderr or r.stdout).strip().splitlines() or ["no output"])[-1][:300]))
    S.note("match", first[:300])
    pc = jload(S.p("out", "peds_cs_id.json"), []) if S.has("out", "peds_cs_id.json") else []
    if pc:
        add_run_items(S, ["[membership] Pediatrics Handoff row for %s tagged %s, not on the service: followed by us?"
                          % (x.get("name") or "?", x.get("tag") or "Cs ID") for x in pc], append=True)
        S.note("pediatrics", "%d [membership] run item(s): fresh Pediatrics Handoff Cs ID rows not on the service" % len(pc))
    fl = open(S.p("out", "flags.txt"), encoding="utf-8").read().splitlines() if S.has("out", "flags.txt") else []
    mq = jload(S.p("out", "membership_q.json"), []) if S.has("out", "membership_q.json") else []
    if mq:   # Chris 10.12.2026: an app-removed patient named again today: one question per patient and run
        add_run_items(S, [membership_item(x) for x in mq], append=True)
        S.note("membership", "%d [membership] run item(s) from out/membership_q.json" % len(mq))
    for k in ("removed:", "re-entered:", "not re-entered:", "asked:", "possibly gone:", "kept:"):
        c = sum(1 for f in fl if f.startswith(k))
        if c:
            S.note("membership", "%d %s line(s) in out/flags.txt" % (c, k.rstrip(":")))
    n = write_day_updates(S.p("out", "packets.txt"), S.p("out", "day_updates.txt"))
    S.note("day updates", "out/day_updates.txt: %d census packets" % n)
    if S.has("in", "service_list.json"):
        np_, nw = write_app_handoffs(S.p("in", "service_list.json"), S.p("out", "app_handoffs.txt"))
        S.note("app write-ups", "out/app_handoffs.txt: %d patients, %d with a write-up" % (np_, nw))
        # 06.12.2026: fellow-edited write-ups are a source (out/fellow_edits.txt); membership stays with match.py
        S.run("fellow edits", [T("fellow_edits.py"), S.p("in", "service_list.json"), S.p("out", "census.json"), S.p("out")],
              ok=("FELLOW EDITS OK", "PROBE fellow_edits"))  # the step line is the PROBE line (printed last)
    else:  # no service list today: yesterday's fellow edits must not be read as today's
        gone = [f for f in ("fellow_edits.txt", "fellow_edits.json") if S.has("out", f)]
        for f in gone:
            os.remove(S.p("out", f))
        if gone:
            S.note("fellow edits", "no in/service_list.json: stale out/%s removed" % ", out/".join(gone))
    if S.has("in", "cultures.txt"):
        S.run("cultures", [T("cultures.py"), S.p("in", "cultures.txt"), S.p("out", "census.json"), S.p("out"), "--date", D,
                           "--archive", S.opt("in", "cx_archive.json")], ok="CULTURES OK")
    else:
        S.note("cultures", "no in/cultures.txt: cultures not read")
    historical_cultures(S, D)   # Chris 13.12.2026: patient history only, its own files; never a failure
    base_fail = None
    if a.skip_base:   # T3: the base by hand; every other prep step still runs
        S.note("base", "SKIPPED (--skip-base): %s" % ("synth_base.py kept as it is" if S.has("synth_base.py")
                                                      else "no synth_base.py yet: write it before build"))
    else:
        S.soft = True     # T3: a base failure no longer stops the later prep steps; prep still ends STAGE FAIL: base
        try:
            o = S.run("base", [T("idp10.py"), "base", S.opt("in", "state.json"), S.p("out", "census.json"), S.opt("in", "register.json"),
                               S.p("synth_base.py"), "--date", D], ok="BASE OK")
            for l in base_lines(o):   # T8
                S.note("base", l[:300])
        except StageFail as e:
            base_fail = str(e)
        finally:
            S.soft = False
    if S.has("in", "reg_Verification.json"):
        S.run("vqueue", [T("idp11.py"), "vqueue", S.p("in", "reg_Verification.json"), "--date", D], ok="VQUEUE OK", tee="out/vqueue.txt")
    else:
        S.note("vqueue", "no in/reg_Verification.json: Verification not read")
    if S.has("in", "feed_now", "review.json"):
        S.run("review", [T("idp11.py"), "review", S.p("in", "feed_now", "review.json"), S.p("out"), "--date", D,
                         "--state", S.opt("in", "state.json")])
    # Chris's reply to yesterday's reconciliation
    if S.has("in", "recon_prev.txt"):
        S.run("recon_prev", [T("recon_reply.py"), "prev", S.p("in", "recon_prev.txt"), S.p("in", "recon_prev.json")], ok="PREV OK")
    if S.has("in", "recon_reply.txt") and open(S.p("in", "recon_reply.txt"), encoding="utf-8", errors="ignore").read().strip():
        if not S.has("in", "recon_prev.json"):
            S.fail("recon_reply", "in/recon_reply.txt is not empty but in/recon_prev.txt (the email it answers) is missing")
        argv = [T("recon_reply.py"), S.p("in", "recon_reply.txt"), S.p("in", "recon_prev.json"), S.p("out"), "--date", D]
        if S.has("in", "feed_now", "rules.json"):
            argv += ["--rules-tab", S.p("in", "feed_now", "rules.json")]
        if S.has("in", "feed_now", "answered.json"):
            argv += ["--answered-tab", S.p("in", "feed_now", "answered.json")]
        S.run("recon_reply", argv, ok="REPLY OK")
    else:
        S.note("recon_reply", "no reply to yesterday's reconciliation")
        for f, v in (("answered_rows.json", []), ("rule_rows.json", []), ("undo_ops.json", [])):
            if not S.has("out", f):
                json.dump(v, open(S.p("out", f), "w"))
    argv = [T("recon_reply.py"), "promote", S.p("out"), "--date", D]
    if S.has("in", "feed_now", "rules.json"):
        argv += ["--rules-tab", S.p("in", "feed_now", "rules.json")]
    if S.has("out", "chris_answers.json"):
        argv += ["--answers", S.p("out", "chris_answers.json")]
    S.run("rules", argv, ok="PROMOTE OK")
    shutil.copy(S.p("out", "active_rules.txt"), S.p("in", "active_rules.txt"))
    if S.has("in", "service_list.json") and S.has("in", "roster_yday.txt"):
        S.run("svccheck", [T("idp11.py"), "svccheck", S.p("in", "service_list.json"), S.p("in", "roster_yday.txt")], ok="SVCCHECK")
    else:
        S.note("svccheck", "service list or in/roster_yday.txt missing: not checked")
    if base_fail:
        S.fail("base", "%s. Every later prep step ran; fix the cause and run prep again, or write synth_base.py by hand and "
               "run prep --skip-base" % base_fail[:300])
    return "census %s" % first.split()[1] if first else ""


# ------------------------------------------------------------------ build
def historical_cultures(S, D):
    """prep (Chris 13.12.2026): in/cx_historical.json, the archive's 'Historical (unverified)' tab, ->
    out/cultures_historical.txt/.json (cultures_hist.py). Absent: nothing written (a stale copy removed). A missing,
    empty or unreadable tab, or any error, is a [note] run item, never a stage failure."""
    try:
        import cultures_hist
        notes, items = cultures_hist.prep_step(S.work, D, S.logs)
    except Exception as e:
        notes, items = [], ["[note] Historical cultures not read: error %s: %s" % (e.__class__.__name__, str(e)[:160])]
    for l in notes:
        S.note("historical cultures", l[:300])
    if items:
        add_run_items(S, items, append=True)
        S.note("historical cultures", "%d [note] run item(s) in out/run_items_prep.txt" % len(items))


def historical_log(S):
    """post (Chris 13.12.2026): 'HISTORICAL cultures read: N rows, M for census patients, K dropped as clashes'
    appended to out/run_log.txt when prep read the tab today; never stops post."""
    try:
        import cultures_hist
        line = cultures_hist.post_log(S.work)
    except Exception as e:
        line = "WARN not written (%s: %s)" % (e.__class__.__name__, str(e)[:120])
    if line:
        S.note("historical cultures", "run log: " + line)


def write_age_items(S, validate_out):
    """Chris, 30.11.2026: 'WARN [note] age: ...' lines of validate_synth (a one_liner age prefix that differs from the AS
    list age) become run items in out/run_items_build.txt, rewritten each build; post hands them to recon --items."""
    items = [l[5:].strip() for l in (validate_out or "").splitlines() if l.startswith("WARN [note] age: ")]
    open(S.p("out", "run_items_build.txt"), "w", encoding="utf-8").write("".join(i + "\n" for i in items))
    return len(items)


def merge_run_items(S):
    """post: out/run_items_prep.txt (chain check), out/run_items_build.txt (age check), the agent's
    out/run_items.txt and post's own out/run_items_post.txt (culture alerts rebuilt), in that order, into out/run_items_all.txt for recon --items. False when there is none."""
    items = [S.p("out", f) for f in ("run_items_prep.txt", "run_items_build.txt", "run_items.txt", "run_items_post.txt")
             if os.path.exists(S.p("out", f)) and (f == "run_items.txt" or S.has("out", f))]
    if not items:
        return False
    open(S.p("out", "run_items_all.txt"), "w", encoding="utf-8").write(
        "\n".join(open(f, encoding="utf-8", errors="ignore").read().strip("\n") for f in items) + "\n")
    return True


def build(a, S):
    D = a.date
    if not S.has("synth_delta.py"):
        S.fail("apply", "synth_delta.py missing")
    S.run("apply", [T("idp10.py"), "apply", S.p("synth_base.py"), S.p("synth_delta.py"), S.p("synth.py"), "--date", D],
          ok="APPLY OK", must_not="carried unchanged (no DELTA)")
    vo = S.run("validate_synth", [T("validate_synth.py"), S.p("synth.py"), S.p("out", "census.json"), D] +
               ([S.p("in", "state.json")] if S.has("in", "state.json") else []), ok="0 errors")
    ages = write_age_items(S, vo)
    if ages:
        S.note("age check", "%d one_liner age prefix(es) differ from the AS list: run items in out/run_items_build.txt" % ages)
    if S.has("in", "state.json"):
        S.run("evolve", [T("idp10.py"), "evolve", S.p("synth.py"), S.p("in", "state.json"), S.p("out"), "--date", D], ok=" 0 unexplained")
    else:
        S.note("evolve", "cold start: nothing to compare")
    if S.has("out", "fellow_edits.json"):  # a warning, never a gate: fellow-edited text the delta does not name
        fo = S.run("fellow check", [T("fellow_edits.py"), "check", S.p("synth_delta.py"), S.p("out", "fellow_edits.json")],
                   ok="FELLOW CHECK")
        miss = [l for l in fo.splitlines() if l.startswith("FELLOW UNDECLARED ")]
        if miss:
            with open(S.p("out", "run_items_build.txt"), "a", encoding="utf-8") as f:
                f.write("".join("[note] " + l[len("FELLOW UNDECLARED "):] + "\n" for l in miss))
    argv = [T("coverage_gate.py"), S.p("synth.py"), S.p("out", "census.json"), S.p("out"), "--date", D,
            "--day-updates", S.p("out", "day_updates.txt")]
    if S.has("in", "service_list.json"):
        argv += ["--service-list", S.p("in", "service_list.json")]
    if S.has("out", "cultures.json"):
        argv += ["--cultures", S.p("out", "cultures.json")]
    if a.coverage_warn:
        argv += ["--warn-only"]
    S.run("coverage gate", argv, ok_any=("COVERAGE OK", "COVERAGE WARN"))
    if not S.has("out", "roster_out.txt"):
        S.fail("id_list", "out/roster_out.txt missing (write the ID list lines, spec 8)")
    argv = [T("id_list.py"), S.p("out", "roster_out.txt"), "--date", D]
    if S.has("in", "state.json"):
        argv[2:2] = ["--state", S.p("in", "state.json")]
    o = S.run("id_list", argv, tee="out/id_list_email.txt", summary="out/id_list_email.txt written")
    S.note("id_list", "%d patient line(s) under %d group header(s)" % (
        sum(1 for l in o.splitlines() if l.strip() and not l.endswith(":")), sum(1 for l in o.splitlines() if l.endswith(":"))))
    S.run("checks_R idlist", [T("checks_R.py"), "idlist", S.p("out", "id_list_email.txt")], ok="CHECKS R OK")
    delta = jload(S.p("out", "delta.json"), {}) or {}
    as_today = "MISSING" if delta.get("as_missing") else S.opt("in", "as_today.json")
    out = S.run("build.py", [T("build.py"), S.work, a.long_date, "--date", D, "--as-today", as_today, "--ams", S.opt("in", "ams.json")],
                ok=("PREFLIGHT OK", "BUILD OK"))
    if not re.search(r"^BUILD OK$", out, re.M):
        S.fail("build.py", "no 'BUILD OK' line on its stdout")
    for l in dict.fromkeys(l.strip() for l in out.splitlines() if l.startswith("AD order:") or l.startswith("coverage:")):
        S.note("build.py", l[:300])
    S.run("recap_html", [tool("recap_html.py"), S.p("out", "recap_email.txt"), S.p("out", "recap_email.html")], ok="RECAP HTML OK")
    cen = S.p("out", "census_wa.json") if S.has("out", "census_wa.json") else S.p("out", "census.json")
    wo = S.run("wa_handout", [tool("wa_handout.py"), S.p("out", "id_list_email.txt"), cen, S.p("synth.py"), S.p("out", "wa_handout.txt"),
                              dmy(D)], ok="WA OK")
    for l in (wo or "").splitlines():   # 08.12.2026: card warnings (no numbered issue) go to the run note, never a gate
        if l.startswith("WA WARN "):
            S.note("wa_handout", l)
    sent = ["recap_email.txt", "recap_email.html", "wa_handout.txt", "delta2.html", "delta2.txt", "id_list_email.txt"]
    check_culture_alerts(S, S.p("out", "culture_alerts.txt"), keep_copy=True)   # local run log file: dashes folded, never a gate
    S.run("checks_R text", [T("checks_R.py"), "text"] + [S.p("out", f) for f in sent], ok="CHECKS R OK")
    short_points_gate(S, D)
    return "%s%s" % ("delta: AS list missing (one-line report) " if delta.get("as_missing") else "", "outputs to send: " + ", ".join("out/" + f for f in sent))


def short_points_args(S):
    """The inputs of short_points.py check and ops: synth.py, the cards build printed, today's Gemini Review read, the
    synthesis's judgment file."""
    return [S.p("synth.py"), S.opt("out", "cards_rendered.json"), S.opt("in", "feed_now", "review.json"),
            S.p("out", "short_points.json")]


def short_points_opts(S, D):
    """--date, and the census and state that say who is Active (an update original needs an Active patient: the Feed
    prints 'Updates today' only for them) and who is under our care (no not_applied line on their card)."""
    return ["--date", D, "--census", S.opt("out", "census.json"), "--state", S.opt("out", "state_new.json")]


def short_points_gate(S, D):
    """build (Chris 16.12.2026): gate SHORT POINTS on out/short_points.json (short_points.py check). A missing file is a
    WARN (the tab gets its header only); an error stops build; WARN lines go to the run note, never a stop."""
    o = S.run("short points", [T("short_points.py"), "check"] + short_points_args(S) + short_points_opts(S, D),
              ok_any=("SHORT POINTS OK", "SHORT POINTS WARN"))
    for l in (o or "").splitlines():
        if l.startswith("WARN ") or l.startswith("SHORT POINTS WARN"):
            S.note("short points", l)


def short_points_ops(S, D):
    """post (Chris 16.12.2026): the ops that rewrite the IDP Feed tab 'Short Points' whole -> out/feed/short_points_ops.json;
    the same check first (an error stops post: the file changed after build). Returns the SHORT POINTS TAB line (what
    the writer does before op 1 when the tab was not read) or ''."""
    o = S.run("short points", [T("short_points.py"), "ops"] + short_points_args(S) +
              [S.opt("in", "feed_now", "short_points.json"), S.p("out", "feed", "short_points_ops.json")] + short_points_opts(S, D),
              ok="SHORT POINTS OPS")
    tab = ""
    for l in (o or "").splitlines():
        if l.startswith("WARN ") or l.startswith("SHORT POINTS WARN"):
            S.note("short points", l)
        elif l.startswith("SHORT POINTS TAB: "):
            tab = l
    return tab


# ------------------------------------------------------------------ post
FEED_READS = ["'Feed Patients'!A1:AE5000 -> in/feed_now/patients.json", "'Feed Antimicrobials'!A1:I20000 -> antimicrobials.json",
              "'Feed Micro'!A1:G20000 -> micro.json", "'Feed Cultures'!A1:M20000 -> labcx.json",
              "'Feed Daily Report'!A1:F20000 -> dailyreport.json", "'Feed Changes'!A1:A100000 -> changes.json"]
# schema 8 (Chris 17.12.2026): the three tabs outside idp11 TABS; optional reads until the migration (idp11
# new_tabs_required: the Feed Patients read carries 'Updates other' and 'Listed since'), mandatory after it
FEED_TAB_READS = ["'Feed WA'!A1:F5000 -> in/feed_now/wa.json", "'Feed Off List'!A1:G1000 -> off_list.json",
                  "'Feed AS List'!A1:M50000 -> as_list.json"]
FEED_TAB_FILES = (("feed_wa", "wa", "Feed WA"), ("feed_off_list", "off_list", "Feed Off List"), ("feed_as_list", "as_list", "Feed AS List"))
ANSWERED_HDR = ["Key", "Date answered", "Item", "Chris answer", "Applied as", "Until"]
RULES_HDR = ["No", "Date", "Rule", "From", "Status", "Notes"]


def append_ops(tab, now_values, rows, hdr, width="F"):
    """update_values ops appending rows after the rows a tab holds now (header written when the tab is empty)."""
    if not rows:
        return []
    ops, start = [], len(now_values) + 1
    if not now_values:
        ops.append({"range": "'%s'!A1:%s1" % (tab, width), "values": [hdr]}); start = 2
    for i in range(0, len(rows), 40):
        part = rows[i:i + 40]
        ops.append({"range": "'%s'!A%d:%s%d" % (tab, start + i, width, start + i + len(part) - 1), "values": part})
    return ops


def merged_rules(S):
    """'Learned Rules' as read this morning, statuses as they will stand after today's writes, plus today's rows."""
    vals = [list(r) for r in tab_values(S.p("in", "feed_now", "rules.json"))]
    if not vals:
        vals = [RULES_HDR]
    undo = {o["range"] for o in jload(S.p("out", "undo_ops.json"), []) or []}
    prom = {o["range"] for o in jload(S.p("out", "promote_ops.json"), []) or []}
    for i, r in enumerate(vals, 1):
        rng = "'Learned Rules'!E%d" % i
        r += [""] * (6 - len(r))
        if rng in undo:
            r[4] = "undone"
        elif rng in prom:
            r[4] = "active"
    vals += [list(r) for r in jload(S.p("out", "rule_rows.json"), []) or []]
    return {"values": vals}


STALE_OPS = ("ops.json", "vrows_ops.json", "vreply_ops.json", "review_ops.json", "vreq_ops.json", "schema_feed_ops.json",
             "schema_reg_ops.json", "short_points_ops.json", "tab_wa_ops.json", "tab_off_list_ops.json", "tab_as_list_ops.json",
             "feed_tabs_desired.json")


def post(a, S):
    D = a.date
    # T1: no op file of an earlier post may survive into this one, and none is written for a tab whose read is missing
    shutil.rmtree(S.p("out", "post_ops"), ignore_errors=True)
    for f in STALE_OPS:
        if os.path.exists(S.p("out", "feed", f)):
            os.remove(S.p("out", "feed", f))
    for f in ("state_new.json", "census.json"):
        if not S.has("out", f):
            S.fail("post", "out/%s missing (run build first)" % f)
    nowdir = S.p("in", "feed_before") if S.has("in", "feed_before") else S.p("in", "feed_now")
    gate_reads(S, "feed reads", nowdir)
    if nowdir != S.p("in", "feed_now"):
        gate_reads(S, "feed reads", S.p("in", "feed_now"))
    if S.has("in", "reg_Verification.json"):
        gate_one(S, "feed reads", "in", "reg_Verification.json")
    vreq = jload(S.p("out", "verification_requests.json"), None) if S.has("out", "verification_requests.json") else None
    if S.has("out", "verification_requests.json") and not isinstance(vreq, list):
        S.fail("verification requests", "out/verification_requests.json is not a JSON list of {key, column, value_checked, "
               "value_in_source, source, severity, note}")
    if vreq and not S.has("in", "reg_Verification.json"):
        S.fail("verification requests", "%d request(s) in out/verification_requests.json but in/reg_Verification.json was not "
               "read (read 'Verification'!A1:N5000 first)" % len(vreq))
    if S.has("in", "ams_spill.json"):
        S.run("ams_blocks", [T("ams_blocks.py"), S.p("in", "ams_spill.json"), S.p("out", "state_new.json"), S.p("out", "census.json"),
                             S.p("out"), "--date", D, "--edits", S.p("in", "edits.json")], ok="AMS BLOCKS OK")
    else:
        S.note("ams_blocks", "no live workbook (in/ams_spill.json): the feed gets MISSING")
    if S.has("in", "reg_Index.json"):
        S.run("final", [T("idp11.py"), "final", S.p("out", "state_new.json"), S.p("in", "reg_Index.json"), S.opt("out", "cultures.json"),
                        "--date", D], ok="FINAL OK")
    else:
        S.note("final", "no in/reg_Index.json: no record leaves the state today")
    S.run("watch", [T("idp10.py"), "watch", S.p("out", "state_new.json"), S.opt("out", "cultures.json"), S.opt("in", "register.json"),
                    S.p("out", "register"), "--date", D], ok="WATCH OK")
    st = jload(S.p("out", "state_new.json"), {}) or {}
    if "backfill" not in st:
        if not S.has("in", "bfq.json"):
            S.fail("backfill", "out/state_new.json has no backfill key and in/bfq.json is missing (download 'IDP Backfill Queue 2026-10-30')")
        st["backfill"] = jload(S.p("in", "bfq.json"))
        json.dump(st, open(S.p("out", "state_new.json"), "w"))
        S.note("backfill", "backfill key restored from in/bfq.json")
    else:
        S.note("backfill", "backfill key present")
    # T10: the run's own time, for tomorrow's "since yesterday's run" cutoff
    st = jload(S.p("out", "state_new.json"), {}) or {}
    st["last_run_utc"] = run_start(S, D) or utc_now()
    json.dump(st, open(S.p("out", "state_new.json"), "w"))
    S.note("last run", "state last_run_utc = %s (%s)" % (st["last_run_utc"], "this run's start, out/run_start_utc.txt"
                                                         if run_start(S, D) else "now: no prep start recorded for today"))
    nts = "new_to_service.json" if S.has("out", "new_to_service.json") else "new_mrns.json"   # as build.py gives render_delta
    fo = S.run("feed", [T("idp11.py"), "feed", S.p("out", "state_new.json"), S.p("out", "census.json"), S.opt("out", "ams_blocks.json"),
                        S.opt("out", "cultures.json"), nowdir, S.p("out", "feed"), "--date", D, "--evolution", S.p("out", "evolution.json"),
                        "--strict", "--as-today", S.opt("in", "as_today.json"), "--delta", S.opt("out", "delta.json"),
                        "--new-to-service", S.opt("out", nts), "--tabs-now", S.p("in", "feed_now")], ok="FEED OPS")
    # the same command for a rerun after a FEED MATCH --tabs mismatch (INDEX.txt prints it), paths relative to the work dir
    a.feed_cmd = "python3 $T/idp11.py feed out/state_new.json out/census.json %s %s %s out/feed --date %s --evolution " \
                 "out/evolution.json --strict --as-today %s --delta %s --new-to-service %s --tabs-now in/feed_now" % (
                     "out/ams_blocks.json" if S.has("out", "ams_blocks.json") else "MISSING",
                     "out/cultures.json" if S.has("out", "cultures.json") else "MISSING", os.path.relpath(nowdir, S.work), D,
                     "in/as_today.json" if S.has("in", "as_today.json") else "MISSING",
                     "out/delta.json" if S.has("out", "delta.json") else "MISSING",
                     ("out/" + nts) if S.has("out", nts) else "MISSING")
    a.feed_tab_lines = [l for l in (fo or "").splitlines() if l.startswith("FEED TAB ")]   # schema 8 tabs not read
    a.feed_grid = next((l for l in (fo or "").splitlines() if l.startswith("FEED GRID: ")), "")   # the migration day
    for l in (fo or "").splitlines():
        if l.startswith(("FEED TABS: ", "FEED NOTE: ")):
            S.note("feed", l)
    sch = S.run("schema", [T("idp11.py"), "schema", "--date", D], ok="IDP Feed Meta:",
                summary="SCHEMA: Feed Schema + Feed Meta (feed), Register Schema (register) -> out/feed/schema_*_ops.json")
    feed_s, reg_s, meta = None, None, None
    for l in sch.splitlines():
        if l.startswith("IDP Feed Meta: "):
            meta = json.loads(l.split(": ", 1)[1])
        elif l.startswith("IDP Feed: "):
            feed_s = json.loads(l.split(": ", 1)[1])
        elif l.startswith("IDP Discharge Register: "):
            reg_s = json.loads(l.split(": ", 1)[1])
    json.dump([x for x in (feed_s, meta) if x], open(S.p("out", "feed", "schema_feed_ops.json"), "w"))
    json.dump([reg_s] if reg_s else [], open(S.p("out", "feed", "schema_reg_ops.json"), "w"))
    if S.has("in", "reg_Register.json") and S.has("in", "reg_Verification.json"):
        S.run("checkreg", [T("idp11.py"), "checkreg", S.p("in", "reg_Register.json"), S.p("out", "feed", "feed_desired.json"),
                           S.p("in", "reg_Verification.json"), S.opt("out", "cultures.json"), S.p("out", "feed"), "--date", D,
                           "--index", S.opt("in", "reg_Index.json")], ok="CHECKREG OK")
        if not S.has("out", "feed", "replies.json"):
            json.dump([], open(S.p("out", "feed", "replies.json"), "w"))
            S.note("replies", "out/feed/replies.json missing: written as [] (no Verification answers)")
        S.run("vwrite", [T("idp11.py"), "vwrite", S.p("in", "reg_Verification.json"), S.p("out", "feed", "replies.json"), S.p("out", "feed")],
              ok="VWRITE OK")
    else:
        S.note("checkreg", "register or Verification not read: register check skipped")
    if vreq:   # T6: the synthesis's Verification requests -> C- rows after checkreg's
        argv = [T("idp11.py"), "vrequests", S.p("in", "reg_Verification.json"), S.p("out", "verification_requests.json"),
                S.p("out", "feed"), "--date", D]
        if os.path.exists(S.p("out", "feed", "vrows_ops.json")):
            argv += ["--after", S.p("out", "feed", "vrows_ops.json")]
        S.run("verification requests", argv, ok="VREQUESTS OK")
    else:
        S.note("verification requests", "no out/verification_requests.json entries")
    if S.has("out", "review_replies.json"):
        if not S.has("in", "feed_now", "review.json"):
            S.fail("reviewreply", "out/review_replies.json present but in/feed_now/review.json missing")
        S.run("reviewreply", [T("idp11.py"), "reviewreply", S.p("out", "review_replies.json"), S.p("in", "feed_now", "review.json"),
                              S.p("out", "feed"), "--date", D], ok="REVIEWREPLY OK")
    # reconciliation (before the state patch: recon writes its "recon" block into out/state_new.json): the feed as Gemini had it, answered items and learned rules as they stand after today's writes
    ans = tab_values(S.p("in", "feed_now", "answered.json")) or [ANSWERED_HDR]
    ans = ans + (jload(S.p("out", "answered_rows.json"), []) or [])
    json.dump({"values": ans}, open(S.p("out", "answered_merged.json"), "w"), ensure_ascii=False)
    json.dump(merged_rules(S), open(S.p("out", "rules_merged.json"), "w"), ensure_ascii=False)
    for f in ("missing_cultures.txt", "fixed.txt"):
        if not os.path.exists(S.p("out", f)):
            open(S.p("out", f), "w").close()
    regen_culture_alerts(S, D)   # 07.12.2026: the local alerts file is rebuilt from today's inputs (not filed since 13.12.2026); never stops post
    argv = [T("recon.py"), "--date", D, "--out", S.p("out", "recon.txt")]
    for flag, path in (("--svc", "in/service_list.json"), ("--roster-yday", "in/roster_yday.txt"), ("--recaps", "in/recaps_yday.txt"),
                       ("--state", "out/state_new.json"), ("--census", "out/census.json"), ("--coverage", "out/feed/coverage.txt"),
                       ("--vqueue", "out/vqueue.txt"), ("--queue", "in/reg_queue.json"), ("--glog", "in/reg_glog.json"),
                       ("--digest", "in/digest.txt"), ("--cultures", "in/cultures.txt"), ("--missing", "out/missing_cultures.txt"),
                       ("--fixed", "out/fixed.txt"), ("--reg-sheet", "in/reg_Register.json"), ("--evolution", "out/evolution.json"),
                       ("--review", "in/feed_now/review.json"), ("--resolved", "out/answered_merged.json"),
                       ("--learned", "out/rules_merged.json"), ("--archive", "in/cx_archive.json")):
        argv += [flag, S.p(*path.split("/"))]
    argv += ["--feed-dir", nowdir]
    if merge_run_items(S):   # prep's own run items (chain check), build's (age check) and the agent's
        argv += ["--items", S.p("out", "run_items_all.txt")]
    argv += ["--run-log", S.p("out", "run_log.txt"), "--keep-state"]   # 29.11.2026: routes, hold counters into the state
    S.run("recon", argv, ok="RECON OK")
    S.run("checks_R recon", [T("checks_R.py"), "text", S.p("out", "recon.txt")], ok="CHECKS R OK")
    historical_log(S)   # Chris 13.12.2026: the counts line, only when prep read in/cx_historical.json
    # state for tomorrow: a patch on the morning's chain, or a full base (T5: post decides, the INDEX says why)
    base_p, why = patch_base(S)
    a.full_reasons = full_base_reasons(S, D) + why
    shutil.rmtree(S.p("out", "patch_parts"), ignore_errors=True)
    if not a.full_reasons:
        o = S.run("state patch", [T("drive_state.py"), "patch", base_p, S.p("out", "state_new.json"), S.p("out", "patch_parts")],
                  ok="PATCH OK")
        if "PATCH LARGE" in o:
            a.full_reasons.append("PATCH LARGE (the patch is over 60% of the full state)")
            shutil.rmtree(S.p("out", "patch_parts"), ignore_errors=True)
    if a.full_reasons:
        shutil.rmtree(S.p("out", "state_parts"), ignore_errors=True)
        S.run("state base", [T("state_io.py"), "pack", S.p("out", "state_new.json"), S.p("out", "state_parts"), "12000"])
        S.note("state base", "FULL BASE: " + "; ".join(a.full_reasons))
    a.short_points_tab = short_points_ops(S, D)
    n, calls = write_post_ops(a, S)
    S.note("post ops", "out/post_ops/INDEX.txt: %d op files, %d write call(s) for the agent" % (n, calls))
    return "post ops %d files, %d calls" % (n, calls)


def patch_base(S):
    """(state file tomorrow's patch is built on, full base reasons). The patch must start from the state the Drive chain
    unpacks to, not from in/state.json once state_merge or absence-reset edited it: the file whose sha256 is the one on
    the CHAIN OK line of in/chain.txt, in/state.json or its untouched copy in/state_chain.json; neither, or no such line: a full base."""
    st = S.p("in", "state.json")
    if not S.has("in", "state.json"):
        return st, []
    import drive_state
    text = open(S.p("in", "chain.txt"), encoding="utf-8", errors="ignore").read() if S.has("in", "chain.txt") else ""
    m = re.search(r"CHAIN OK: .* sha256=([0-9a-f]{64})", text)
    if not m:
        return st, ["no CHAIN OK line with a sha256 in in/chain.txt"]
    for p in (st, drive_state.chain_copy(st)):
        if os.path.exists(p) and drive_state._sha(jload(p, {})) == m.group(1):
            return p, []
    return st, ["neither in/state.json nor in/state_chain.json has the sha256 of the CHAIN OK line in in/chain.txt"]


def full_base_reasons(S, D):
    """T5: write a full base instead of a patch when the morning's chain says so (in/chain.txt) or there is no state."""
    if not S.has("in", "state.json"):
        return ["cold start (no in/state.json)"]
    if not S.has("in", "chain.txt"):
        S.note("state", "no in/chain.txt: full-base triggers (6 patches, fallback base, base dated today) not checked")
        return []
    _, _, _, info = chain_check(open(S.p("in", "chain.txt"), encoding="utf-8", errors="ignore").read(), D)
    r = []
    if info["patches"] is not None and info["patches"] >= 6:
        r.append("%d patches already follow base %s" % (info["patches"], info["base"]))
    if info["fallback"]:
        r.append("the chain fell back to the older base %s" % info["base"])
    if info["base"] == D:
        r.append("the chain's base is dated today (%s)" % D)
    return r


def check_culture_alerts(S, path, keep_copy=False):
    """out/culture_alerts.txt never stops a stage (07.12.2026): dashes are folded; checks_R text runs on it as a
    warning line only (the text is never changed for it). Any error: a WARN, the file as it was. keep_copy: also save
    it as out/culture_alerts_build.txt (build), which post compares with."""
    try:
        if not os.path.isfile(path):
            return
        t = open(path, "rb").read().decode("utf-8", "replace")
        t2 = t.replace("\u2014", ",").replace("\u2013", ",")
        if t2 != t:
            open(path, "w", encoding="utf-8").write(t2)
        r = subprocess.run([sys.executable, T("checks_R.py"), "text", path], capture_output=True, text=True)
        if r.returncode != 0:
            print("  culture alerts: WARN checks_R text flags %d line(s) in %s (left as written)"
                  % (sum(1 for l in r.stdout.splitlines() if l.startswith("FAIL")), os.path.basename(path)))
        if keep_copy:
            shutil.copy(path, S.p("out", "culture_alerts_build.txt"))
    except Exception as e:   # never a gate
        print("  culture alerts: WARN culture alerts check of %s failed (%s): file left as it was" % (os.path.basename(path), e.__class__.__name__))


def regen_culture_alerts(S, D):
    """post (07.12.2026): rebuild out/culture_alerts.txt with build's own function (render_wa.py --alerts-only: from
    out/missing_cultures.txt, the synthesis pendings and the culture run items) and check it like build; a local run
    log file since 13.12.2026 (no Drive file).
    Only the alerts file is regenerated, never anything sent. A rebuilt file that differs from build's saved copy
    (out/culture_alerts_build.txt) gives a [note] run item (out/run_items_post.txt). Never stops post: any error is a
    WARN and build's file stays."""
    rp = S.p("out", "run_items_post.txt")
    try:
        if os.path.exists(rp):
            os.remove(rp)
        ap, tmp, bp = S.p("out", "culture_alerts.txt"), S.p("out", "culture_alerts_post.txt"), S.p("out", "culture_alerts_build.txt")
        if not (os.path.exists(S.p("synth.py")) and os.path.exists(S.p("out", "census.json"))):
            print("  culture alerts: WARN synth.py or out/census.json missing: out/culture_alerts.txt not rebuilt")
            return
        cr = jload(S.p("out", "cards_rendered.json"), {})
        if not isinstance(cr, dict) or cr.get("date") != D:
            print("  culture alerts: WARN no usable out/cards_rendered.json of today's build: rebuilding out/culture_alerts.txt anyway")
        st = S.p("out", "state_matched.json") if os.path.exists(S.p("out", "state_matched.json")) else "MISSING"
        r = subprocess.run([sys.executable, T("render_wa.py"), S.p("synth.py"), S.p("out", "census.json"), st, D, S.p("out"),
                            "--alerts-only", tmp], capture_output=True, text=True)
        if r.returncode != 0 or not os.path.exists(tmp):
            print("  culture alerts: WARN rebuild failed (%s): build's out/culture_alerts.txt kept"
                  % ((r.stdout + r.stderr).strip().splitlines() or ["no output"])[-1][:200])
            return
        check_culture_alerts(S, tmp)
        new = open(tmp, "rb").read().decode("utf-8", "replace")
        old = open(bp, "rb").read().decode("utf-8", "replace") if os.path.exists(bp) else None
        os.replace(tmp, ap)
        n = len(new.splitlines())
        if old != new:
            why = "build saved none" if old is None else "build's had %d line(s)" % len(old.splitlines())
            open(rp, "w", encoding="utf-8").write("[note] out/culture_alerts.txt rebuilt by post differs from build's (%d line(s) "
                                                  "now, %s): the rebuilt file is kept\n" % (n, why))
            print("  culture alerts: rebuilt, differs from build's (%d line(s) now, %s): [note] run item" % (n, why))
        else:
            print("  culture alerts: rebuilt, same as build's (%d line(s))" % n)
    except Exception as e:   # never stops post
        print("  culture alerts: WARN rebuild step failed (%s: %s): continuing" % (e.__class__.__name__, str(e)[:120]))


def write_post_ops(a, S):
    D = a.date
    tg = jload(S.p("in", "targets.json"), {}) or {}
    name = {"feed": "IDP Feed", "register": "IDP Discharge Register", "state": "IDP_State folder"}
    tid = lambda k: tg.get("state_folder" if k == "state" else k) or "<id: spec section 2>"
    d = S.p("out", "post_ops")
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    chk = "chkw"
    entries = []

    def add(what, target, ops, verify, kind="sheet"):
        if not ops:
            return
        if kind == "sheet":
            ops = coalesce_ops(ops, max_gap=getattr(a, "op_gap", OP_MAX_GAP))
        nn = "%02d" % (len(entries) + 1)
        f = "%s_%s.json" % (nn, what)
        json.dump(ops, open(os.path.join(d, f), "w", encoding="utf-8"), ensure_ascii=True)
        entries.append((nn, f, target, ops, verify.replace("{f}", f).replace("{nn}", nn), kind))

    feed_ops = jload(S.p("out", "feed", "ops.json"), []) or []
    ntab = sum(1 for _, f, _ in FEED_TAB_FILES if jload(S.p("out", "feed", "tab_%s_ops.json" % f), []))
    tl = {l.split(":", 1)[0][len("FEED TAB "):]: l for l in getattr(a, "feed_tab_lines", []) or []}
    first = bool(tl or getattr(a, "feed_grid", ""))   # schema 8: decided before op 1, while post can still run again
    add("feed_ops", "feed", feed_ops, ("FIRST see FEED TABS below; then " if first else "") + chk + "; after the last op re-read the six tabs (" + "; ".join(FEED_READS) +
        ") and run idp11.py feedcheck out/feed/feed_desired.json in/feed_now --date %s: FEED MATCH (its Meta op is replaced by %02d)"
        % (D, 2 + ntab if feed_ops else 1 + ntab))
    # schema 8 tabs (Chris 17.12.2026): right after the feed ops and before Feed Schema and Meta (Meta last_run is the 'feed
    # complete' signal Gemini waits for); FEED MATCH over every Feed tab after the last of them
    tab_entries = []
    for what, fname, tab in FEED_TAB_FILES:
        ops = jload(S.p("out", "feed", "tab_%s_ops.json" % fname), []) or []
        if not ops:
            continue
        whole = fname != "as_list"
        add(what, "feed", ops, chk +
            (" (tab '%s' rewritten whole: \"\" cells blank, no null)" % tab if whole else
             " (tab '%s' append only: rows after the ones it holds; never clear it)" % tab))
        tab_entries.append((entries[-1][0], entries[-1][1], tab))
    if tab_entries:
        entries[-1] = entries[-1][:4] + (entries[-1][4] + "; then re-read the Feed tabs (" + "; ".join(FEED_READS + FEED_TAB_READS) +
                                         ") and run idp11.py feedcheck out/feed/feed_desired.json in/feed_now --date %s --tabs "
                                         "out/feed/feed_tabs_desired.json: FEED MATCH. A mismatch: re-read the three "
                                         "schema 8 tabs into in/feed_now, run %s once, then write the ops of "
                                         "out/feed/tab_<file>_ops.json of each mismatching tab (python3 $T/run.py op "
                                         "out/feed/tab_<file>_ops.json <k>; never this stale NN file again), re-read and "
                                         "feedcheck again; a second mismatch: FAIL" % (D, getattr(a, "feed_cmd", "idp11.py feed")),) + entries[-1][5:]
    add("feed_schema", "feed", jload(S.p("out", "feed", "schema_feed_ops.json"), []) or [], chk)
    add("register_schema", "register", jload(S.p("out", "feed", "schema_reg_ops.json"), []) or [], chk)
    add("verification_rows", "register", jload(S.p("out", "feed", "vrows_ops.json"), []) or [], chk)
    add("verification_requests", "register", jload(S.p("out", "feed", "vreq_ops.json"), []) or [], chk)
    add("verification_replies", "register", jload(S.p("out", "feed", "vreply_ops.json"), []) or [], chk)
    add("review_replies", "feed", jload(S.p("out", "feed", "review_ops.json"), []) or [] if S.has("out", "review_replies.json") else [],
        chk + " (columns H..K only)")
    arows = jload(S.p("out", "answered_rows.json"), []) or []
    for f in ("answered", "rules"):   # T1 (gated at the start of post): an append needs the tab's header row as read
        if read_problem(S.p("in", "feed_now", f + ".json")):
            S.fail("post ops", "in/feed_now/%s.json %s" % (f, read_problem(S.p("in", "feed_now", f + ".json"))))
    if any(not (r[4] if len(r) > 4 else "") for r in arows):
        print("  post ops: WARN %d answered row(s) without 'Applied as' (fill out/answered_rows.json, rerun post)"
              % sum(1 for r in arows if not (r[4] if len(r) > 4 else "")))
    # Gemini disputes recon auto-closed today (Chris 18.12.2026): after the answered rows, in the same append (one start
    # row), never a key the tab or out/answered_rows.json already holds
    acr = jload(S.p("out", "autoclose_rows.json"), []) or [] if S.has("out", "autoclose_rows.json") else []
    if acr:
        have = {(r[0] if r else "").strip().lstrip("'") for r in (tab_values(S.p("in", "feed_now", "answered.json")) or []) + arows}
        acr = [r for r in acr if r and r[0] not in have]
        arows = arows + acr
        print("  post ops: %d Gemini dispute(s) auto-closed by recon, appended to Answered Items" % len(acr))
    add("answered_rows", "feed", append_ops("Answered Items", tab_values(S.p("in", "feed_now", "answered.json")), arows, ANSWERED_HDR), chk)
    add("rule_rows", "feed", append_ops("Learned Rules", tab_values(S.p("in", "feed_now", "rules.json")),
                                        jload(S.p("out", "rule_rows.json"), []) or [], RULES_HDR), chk)
    add("undo_ops", "feed", jload(S.p("out", "undo_ops.json"), []) or [], chk)
    add("rule_promote", "feed", jload(S.p("out", "promote_ops.json"), []) or [], chk)
    sp_tab = getattr(a, "short_points_tab", "")
    add("short_points", "feed", jload(S.p("out", "feed", "short_points_ops.json"), []) or [],
        ("FIRST see SHORT POINTS below (its clear is a named exception to 'never write a cell no op names'); then "
         if sp_tab else "") + chk + " (tab 'Short Points' rewritten whole: \"\" cells blank, no null)")
    files = []
    if os.path.isdir(S.p("out", "patch_parts")) and glob.glob(S.p("out", "patch_parts", "patch*.txt")):
        parts = sorted(glob.glob(S.p("out", "patch_parts", "patch*.txt")), key=lambda p: int(re.search(r"(\d+)", os.path.basename(p)).group(1)))
        files = [{"title": "IDP State Patch %s (part %d of %d)" % (D, i, len(parts)), "path": os.path.relpath(p, S.work),
                  "bytes": os.path.getsize(p)} for i, p in enumerate(parts, 1)]
    elif os.path.isdir(S.p("out", "state_parts")):
        parts = sorted(glob.glob(S.p("out", "state_parts", "part*.txt")), key=lambda p: int(re.search(r"(\d+)", os.path.basename(p)).group(1)))
        files = [{"title": "IDP State %s (part %d of %d)" % (D, i, len(parts)), "path": os.path.relpath(p, S.work),
                  "bytes": os.path.getsize(p)} for i, p in enumerate(parts, 1)]
    reasons = getattr(a, "full_reasons", None) or []
    state_kind = ("FULL BASE (%s): " % "; ".join(reasons)) if reasons and files and "Patch" not in files[0]["title"] else \
        ("patch on the morning's chain: " if files else "")
    add("state_parts", "state", files, state_kind + "create_file per entry (title, parentId = target, text/plain, disableConversionToGoogleType "
        "true, textContent = the file verbatim); returned fileSize must equal bytes; download_file_content it and run "
        "drive_state.py verify <saved> <path>: drive part MATCH", kind="drive")
    # 13.12.2026 (Chris): no Drive file for the culture alerts any more (IDP Culture Alerts <date> is not written);
    # out/culture_alerts.txt stays a local run log file. The vital cultures go to the ID Reconciliation email instead.
    L = ["POST OPS %s: perform in this order, after every send. Sheets ops: one update_values call per op, range and values "
         "verbatim (print op k with: python3 $T/run.py op out/post_ops/<file> <k>; it prints range and values only). Ops are "
         "coalesced: adjacent ranges of one tab are merged into one op (under %d characters); rows of null between them "
         "are skipped by update_values: pass every null as JSON null, never as \"\" and never omitted (verified live on "
         "29.11.2026: a null cell is left untouched, a \"\" cell is blanked). Drive files: one create_file per entry."
         % (D, OP_MAX_CHARS),
         "Targets: " + "; ".join("%s = %s %s" % (k, name[k], tid(k)) for k in ("feed", "register", "state")),
         "chkw = read back per tab block, not per op: write all ops of the file first, then for each READS line below "
         "(ops k1..k2 of NN_x.json) ONE get_values on its range, save it as in/readback/NN_k1-k2.json, then python3 $T/run.py "
         "chkw-range out/post_ops/NN_x.json k1 k2 in/readback/NN_k1-k2.json must end CHKW RANGE MATCH (a READS line with "
         "chkw instead: that op is not a plain range, read it and check it alone). A CHKW MISMATCH op: rewrite it once and "
         "read its block back again, but only if no later op of the file names the same cells (see OVERLAPS: the later op "
         "wins there and must not be overwritten). chkw per op still works: run.py chkw <file> <k> <readback>.",
         "Input mode: update_values with valueInputOption USER_ENTERED: a value written with a leading apostrophe ('05/09/26, "
         "'100001) is stored as text without it; chkw expects it so (a read-back that still shows the apostrophe is a MISMATCH).",
         "State: " + (("FULL BASE IDP State %s, because: %s" % (D, "; ".join(reasons))) if reasons else
                      "patch IDP State Patch %s on the morning's chain" % D),
         "", "NN | file | target | calls | verify"]
    calls = 0
    for nn, f, target, ops, verify, kind in entries:
        calls += len(ops)
        L.append("%s | %s | %s %s | %d %s | %s" % (nn, f, name[target], tid(target), len(ops), "file(s)" if kind == "drive" else "call(s)", verify))
    if not entries:
        L.append("(nothing to write)")
    reads, ovl = [], []
    for nn, f, target, ops, verify, kind in entries:
        if kind != "sheet":
            continue
        for k1, k2, rng, plain in read_blocks(ops):
            if plain:
                reads.append("%s | %s | ops %d..%d | get_values %s | chkw-range out/post_ops/%s %d %d in/readback/%s_%d-%d.json"
                             % (nn, f, k1, k2, rng, f, k1, k2, nn, k1, k2))
            else:
                reads.append("%s | %s | ops %d..%d | get_values %s | chkw out/post_ops/%s %d in/readback/%s_%d.json"
                             % (nn, f, k1, k2, rng, f, k1, nn, k1))
        for j, k in overlaps(ops):
            ovl.append("%s | %s | op %d names cells op %d also names: op %d is written last; a mismatch of op %d in those "
                       "cells is expected, do not rewrite it" % (nn, f, k, j, k, j))
    if reads:
        L += ["", "READS (%d get_values for %d op(s)): NN | file | ops | read | check" % (
            len(reads), sum(len(e[3]) for e in entries if e[5] == "sheet"))] + reads
    if ovl:
        L += ["", "OVERLAPS (%d): NN | file | ops" % len(ovl)] + ovl
    sp = [e for e in entries if e[1].endswith("_short_points.json")]
    if sp:   # Chris 16.12.2026: a post write guard on the row count; the steps first when the tab was not read
        rows = sum(1 for op in sp[0][3] for r in op.get("values") or [] if any(c not in ("", None) for c in r))
        L += ["", "SHORT POINTS GUARD (%s): after its READS check, one get_values of %s must return exactly %d row(s) "
              "(the header and %d entr%s); more rows: rows of an earlier run survived (blank them as the SHORT POINTS line "
              "says, then read again); fewer: write the file's ops again" % (sp[0][1], "'Short Points'!A1:E5000", rows,
                                                                            rows - 1, "y" if rows == 2 else "ies")]
        if getattr(a, "short_points_tab", ""):   # the tab may not exist yet, or was not read
            L += ["SHORT POINTS (%s): %s" % (sp[0][1], a.short_points_tab[len("SHORT POINTS TAB: "):])]
    fe = [e for e in entries if e[1].endswith("_feed_ops.json")]
    if first and fe:   # schema 8: before op 1 of the feed ops (nothing written yet: post can still run again)
        L += ["", "FEED TABS (before op 1 of %s; nothing is written yet): load the tool with ToolSearch "
              "select:mcp__Google_Sheets__update_spreadsheet,mcp__Google_Sheets__batch_clear_values (the second one only for "
              "Short Points), get_spreadsheet on the IDP Feed, then each line below" % fe[0][1]]
        if getattr(a, "feed_grid", ""):   # one time: the migration widens a narrower grid (28 columns at schema 7, 30 at 8)
            L += ["Feed Patients grid (one time; nothing to do once it has 31 columns): " + a.feed_grid[len("FEED GRID: "):]]
        L += ["%s: %s" % (tab, tl[tab].split(": ", 1)[1]) for _, _, tab in FEED_TAB_FILES if tab in tl]
    L += ["", "A failed write: retry once; a second failure is a FAIL for the closing note. Never write a cell no op names."]
    open(os.path.join(d, "INDEX.txt"), "w", encoding="utf-8").write("\n".join(L) + "\n")
    return len(entries), calls


# ------------------------------------------------------------------ coalesce / op / chkw / chkw-range
OP_MAX_CHARS = 35000   # JSON characters of one coalesced op (range and values), ensure_ascii as the op files are written
OP_MAX_GAP = 25        # rows of a gap a coalesced op may bridge with null rows (nulls are skipped, never written)
RANGE_RE = re.compile(r"^(?:'((?:[^']|'')+)'|([^!']+))!([A-Z]{1,3})(\d+)(?::([A-Z]{1,3})(\d+))?$")


def col_num(c):
    n = 0
    for ch in c:
        n = n * 26 + ord(ch) - 64
    return n


def col_name(n):
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def parse_range(rng):
    """'Tab'!A5:G9 -> (tab, row1, col1, row2, col2), columns from 1; None when not a plain A1 box."""
    m = RANGE_RE.match((rng or "").strip())
    if not m:
        return None
    tab = (m.group(1) or "").replace("''", "'") if m.group(1) is not None else m.group(2)
    r1, c1 = int(m.group(4)), col_num(m.group(3))
    r2, c2 = (int(m.group(6)), col_num(m.group(5))) if m.group(5) else (r1, c1)
    return tab, min(r1, r2), min(c1, c2), max(r1, r2), max(c1, c2)


def fmt_range(tab, r1, c1, r2, c2):
    return "'%s'!%s%d:%s%d" % (tab.replace("'", "''"), col_name(c1), r1, col_name(c2), r2)


def op_chars(op):
    return len(json.dumps(op, ensure_ascii=True))


def coalesce_ops(ops, max_chars=OP_MAX_CHARS, max_gap=OP_MAX_GAP):
    """Fewer update_values calls for the same writes. Consecutive ops (the order is kept) on the same tab and the same
    columns merge when the next starts right below the previous one, or after a gap of at most max_gap rows, which is
    filled with null rows: update_values skips null cells, so no cell is written that no original op named. Never
    across tabs, never past max_chars of JSON. An op that is not a plain box, or whose values do not fill its rows,
    is kept as it is. Each merged op carries "parts": the original ranges it holds, in order."""
    out, cur, curbox = [], None, None
    for op in ops:
        box = parse_range(op.get("range"))
        vals = op.get("values")
        plain = box is not None and isinstance(vals, list) and len(vals) == box[3] - box[1] + 1 \
            and all(isinstance(r, list) and len(r) <= box[4] - box[2] + 1 for r in vals) and set(op) <= {"range", "values"}
        if cur is not None and plain and box[0] == curbox[0] and box[2] == curbox[2] and box[4] == curbox[4] \
                and 0 <= box[1] - curbox[3] - 1 <= max_gap:
            gap = box[1] - curbox[3] - 1
            width = box[4] - box[2] + 1
            cand = {"range": fmt_range(box[0], curbox[1], box[2], box[3], box[4]),
                    "values": cur["values"] + [[None] * width for _ in range(gap)] + vals,
                    "parts": cur["parts"] + [op["range"]]}
            if op_chars({"range": cand["range"], "values": cand["values"]}) <= max_chars:
                cur, curbox = cand, (box[0], curbox[1], box[2], box[3], box[4])
                continue
        if cur is not None:
            out.append(cur)
        if plain:
            cur, curbox = {"range": op["range"], "values": vals, "parts": [op["range"]]}, box
        else:
            out.append(op); cur = curbox = None
    if cur is not None:
        out.append(cur)
    return [o if len(o.get("parts") or []) > 1 else {k: v for k, v in o.items() if k != "parts"} for o in out]


def boxes_meet(a, b):
    """Two parsed boxes share at least one cell."""
    return a[0] == b[0] and a[1] <= b[3] and b[1] <= a[3] and a[2] <= b[4] and b[2] <= a[4]


def overlaps(ops):
    """[(j, k)]: op k (later) names cells op j (earlier) also names, in one ops file; k from 1."""
    boxes = [parse_range(o.get("range")) for o in ops]
    return [(j + 1, k + 1) for k in range(len(boxes)) for j in range(k)
            if boxes[j] and boxes[k] and boxes_meet(boxes[j], boxes[k])]


def read_blocks(ops, max_rows=400, max_chars=OP_MAX_CHARS):
    """Groups of consecutive ops on one tab: one get_values per group, checked with chkw-range. The read-back also
    holds the rows between the ops, so a group grows only while its union box, at the ops' average characters per
    written row, stays within max_chars (about the size of one write) and within max_rows rows. An op that names a
    cell an earlier op of the file also names always starts a new group (M2: a block must never set the later write
    against the earlier op). An op that is not a plain A1 range is its own group, checked with chkw.
    [(first k, last k, range, plain)]."""
    def rowsize(o):
        v = [r for r in (o.get("values") or []) if any(c is not None for c in r)]
        return len(json.dumps(v, ensure_ascii=True)), len(v)
    later = {k for _, k in overlaps(ops)}
    blocks, cur, size, nrows = [], None, 0, 0
    for k, op in enumerate(ops, 1):
        box = parse_range(op.get("range"))
        n, r = rowsize(op)
        if cur and box and box[0] == cur[2][0] and k not in later:
            span = max(cur[2][3], box[3]) - min(cur[2][1], box[1]) + 1
            if span <= max_rows and span * (size + n) / max(1, nrows + r) <= max_chars:
                b = cur[2]
                cur = (cur[0], k, (b[0], min(b[1], box[1]), min(b[2], box[2]), max(b[3], box[3]), max(b[4], box[4])))
                size += n; nrows += r
                continue
        size, nrows = n, r
        if cur:
            blocks.append(cur)
        cur = (k, k, box) if box else None
        if not box:
            blocks.append((k, k, None))
    if cur:
        blocks.append(cur)
    return [(a, b, fmt_range(*box), True) if box else (a, b, ops[a - 1].get("range"), False) for a, b, box in blocks]


def norm_cell(v):
    """A desired cell as USER_ENTERED stores it: one leading apostrophe makes the cell text and is not stored."""
    v = "" if v is None else str(v)
    return v[1:] if v.startswith("'") else v


def read_cell(v):
    """A read-back cell, compared verbatim (T9: an apostrophe still there means the write was not USER_ENTERED)."""
    return "" if v is None else str(v)


def trim(rows, f=norm_cell):
    out = [[f(c) for c in r] for r in rows]
    for r in out:
        while r and r[-1] == "":
            r.pop()
    while out and not out[-1]:
        out.pop()
    return out


def cmd_op(argv):
    """The op as update_values takes it: range and values only ("parts" is bookkeeping for chkw-range)."""
    ops = jload(argv[0], [])
    n = int(argv[1])
    print(json.dumps({k: v for k, v in ops[n - 1].items() if k != "parts"}, ensure_ascii=False))
    return 0


def cmd_chkw(argv):
    ops = jload(argv[0], [])
    n = int(argv[1])
    op = ops[n - 1]
    want = trim(op.get("values") or [])
    got = trim(tab_values(argv[2]), read_cell)
    if len(got) < len(want):
        got += [[] for _ in range(len(want) - len(got))]
    raw = op.get("values") or []
    for i, (w, g) in enumerate(zip(want, got)):
        g = g + [""] * (len(w) - len(g))
        for j, (x, y) in enumerate(zip(w, g)):
            if j < len(raw[i]) and raw[i][j] is None:
                continue  # a null cell is skipped by update_values: nothing written, nothing to compare
            if x != y and not (x == "" and y == ""):
                print("CHKW MISMATCH %s op %d: row %d col %d: wrote %r, read %r" % (os.path.basename(argv[0]), n, i + 1, j + 1, x[:80], y[:80]))
                return 1
    print("CHKW MATCH %s op %d: %d row(s) %s" % (os.path.basename(argv[0]), n, len(want), op.get("range")))
    return 0


def cmd_coalesce(argv):
    """run.py coalesce <ops.json> <out.json> [--max-chars N] [--max-gap N]: an ops file with adjacent ranges merged
    (post does this for every Sheets op file it writes; this command is for an ops file made by hand)."""
    ap = argparse.ArgumentParser(prog="run.py coalesce")
    ap.add_argument("ops"); ap.add_argument("out")
    ap.add_argument("--max-chars", type=int, default=OP_MAX_CHARS); ap.add_argument("--max-gap", type=int, default=OP_MAX_GAP)
    a = ap.parse_args(argv)
    ops = jload(a.ops, []) or []
    co = coalesce_ops(ops, a.max_chars, a.max_gap)
    json.dump(co, open(a.out, "w", encoding="utf-8"), ensure_ascii=True)
    print("COALESCE OK: %d op(s) -> %d op(s), largest %d chars" % (len(ops), len(co), max([op_chars(o) for o in co] or [0])))
    return 0


def cmd_chkw_range(argv):
    """run.py chkw-range <ops.json> <first k> <last k> <readback.json>: ONE get_values read-back of a range that covers
    ops first..last (one coalesced op, or a tab block from INDEX.txt) compared with each op on its own slice. The
    read-back's "range" places it; without one it is taken to start at the top left of the ops' union box. Null cells
    are not compared (nothing was written there). One CHKW MATCH / MISMATCH line per op, then CHKW RANGE MATCH /
    MISMATCH. Exit 1 on any mismatch."""
    if len(argv) != 4:
        print("usage: run.py chkw-range <ops.json> <first k> <last k> <readback.json>"); return 2
    ops = jload(argv[0], [])
    k1, k2 = int(argv[1]), int(argv[2])
    fn = os.path.basename(argv[0])
    if not (1 <= k1 <= k2 <= len(ops)):
        print("CHKW RANGE MISMATCH %s: ops %d..%d outside 1..%d" % (fn, k1, k2, len(ops))); return 1
    boxes = [parse_range(ops[k - 1].get("range")) for k in range(k1, k2 + 1)]
    if any(b is None for b in boxes) or len({b[0] for b in boxes}) > 1:
        print("CHKW RANGE MISMATCH %s: ops %d..%d are not plain ranges of one tab (use chkw per op)" % (fn, k1, k2)); return 1
    rb = jload(argv[3])
    rbox = parse_range(rb.get("range")) if isinstance(rb, dict) else None
    if rbox and rbox[0] != boxes[0][0]:
        print("CHKW RANGE MISMATCH %s: read-back is tab %r, ops are tab %r" % (fn, rbox[0], boxes[0][0])); return 1
    top, left = (rbox[1], rbox[2]) if rbox else (min(b[1] for b in boxes), min(b[2] for b in boxes))
    got = tab_values(argv[3])
    bad, rows = 0, 0
    for k, b in zip(range(k1, k2 + 1), boxes):
        op = ops[k - 1]
        why = None
        if rbox and (b[1] < rbox[1] or b[3] > rbox[3] or b[2] < rbox[2] or b[4] > rbox[4]):
            why = "range %s not inside the read-back %s" % (op.get("range"), rb.get("range"))
        for i, wrow in enumerate(op.get("values") or []):
            if why:
                break
            grow = got[b[1] - top + i] if 0 <= b[1] - top + i < len(got) else []
            for j, x in enumerate(wrow):
                if x is None:
                    continue
                gi = b[2] - left + j
                y = read_cell(grow[gi]) if 0 <= gi < len(grow) else ""
                if norm_cell(x) != y:
                    why = "row %d col %d: wrote %r, read %r" % (i + 1, j + 1, norm_cell(x)[:80], y[:80]); break
        n = len(op.get("values") or [])
        rows += n
        if why:
            bad += 1
            print("CHKW MISMATCH %s op %d: %s" % (fn, k, why))
        else:
            print("CHKW MATCH %s op %d: %d row(s) %s" % (fn, k, n, op.get("range")))
    nops = k2 - k1 + 1
    if bad:
        print("CHKW RANGE MISMATCH %s ops %d..%d: %d of %d op(s) differ (rewrite those ops once)" % (fn, k1, k2, bad, nops)); return 1
    print("CHKW RANGE MATCH %s ops %d..%d: %d op(s), %d row(s)" % (fn, k1, k2, nops, rows))
    return 0


# ------------------------------------------------------------------ sendcheck / chaincheck
def find_field(o, name):
    """A field of a Gmail get_message result: a key (any depth, any case) or a {name, value} header."""
    lname = name.lower()
    if isinstance(o, dict):
        for k, v in o.items():
            if k.lower() == lname and isinstance(v, str):
                return v
        if str(o.get("name", "")).lower() == lname and isinstance(o.get("value"), str):
            return o["value"]
        for v in o.values():
            r = find_field(v, name)
            if r is not None:
                return r
    elif isinstance(o, list):
        for v in o:
            r = find_field(v, name)
            if r is not None:
                return r
    return None


def transport_norm(line):
    """One line with the changes the Gmail readback makes in transport undone (12.12.2026), on both sides alike: the
    apostrophe entities &#39; and &#x27; read as ', and a no-break space (U+00A0 or &nbsp;) as a space. Nothing else."""
    return re.sub(r"&#(?:39|[xX]27);", "'", line).replace("&nbsp;", " ").replace(" ", " ")


def collapsed_match(got, want):
    """True when `got` is `want` with some of its interior runs of spaces collapsed to one space, as the readback does:
    the indentation (leading spaces) and every other character are the same, and a run is never longer in `got`."""
    lead = len(want) - len(want.lstrip(" "))
    if got[:lead] != want[:lead]:
        return False
    parts = re.split(r"( {2,})", want[lead:])
    rx = "".join(("(?: |%s)" % p) if i % 2 else re.escape(p) for i, p in enumerate(parts))
    return re.fullmatch(rx, got[lead:]) is not None


def compare_sent(got, want):
    """EXACT (byte-exact) / EQ_mod_trailing_ws (line endings and trailing blanks only) / EQ_mod_transport (12.12.2026:
    also the readback's transport changes, transport_norm and collapsed_match, on every line) / DIFF (first differing
    line)."""
    if got.encode("utf-8") == want.encode("utf-8"):
        return "EXACT", ""
    g = [l.rstrip() for l in got.replace("\r\n", "\n").split("\n")]
    w = [l.rstrip() for l in want.replace("\r\n", "\n").split("\n")]
    while g and not g[-1]:
        g.pop()
    while w and not w[-1]:
        w.pop()
    if g == w:
        return "EQ_mod_trailing_ws", ""
    gt, wt = [transport_norm(l) for l in g], [transport_norm(l) for l in w]
    if len(gt) == len(wt) and all(x == y or collapsed_match(x, y) for x, y in zip(gt, wt)):
        return "EQ_mod_transport", ""
    for i in range(max(len(g), len(w))):
        x, y = (g[i] if i < len(g) else "<end>"), (w[i] if i < len(w) else "<end>")
        if x != y:
            return "DIFF", "line %d: sent %r, file %r" % (i + 1, x[:80], y[:80])
    return "DIFF", ""


# Recipient-bearing keys of a readback (07.12.2026), matched at any depth on the normalised name (lowercase, stripped,
# '-' and '_' removed). TO_KEYS must name exactly the recipient; EMPTY_KEYS must carry no address at all.
TO_KEYS = {"to", "torecipients", "recipients", "xoriginalto", "envelopeto", "deliveredto"}
EMPTY_KEYS = {"cc", "bcc", "ccrecipients", "bccrecipients", "replyto", "apparentlyto"}
TO_FORMS = {"to", "torecipients", "recipients"}            # the keys that say whom the message went to
EXTRA_HEADERS = ("X-Original-To", "Envelope-To", "Delivered-To")   # judged like To in raw MIME and header lists
NAME_BAD = re.compile(r"[\s\x00-\x1f\x7f]")


def norm_key(k):
    return re.sub(r"[-_]", "", str(k).strip().lower())


def key_role(k):
    """'to', 'empty' or None for a key of the readback."""
    n = norm_key(k)
    if n in EMPTY_KEYS or n.startswith("resent") or (n.startswith(("cc", "bcc")) and "recipient" in n):
        return "empty"
    if n in TO_KEYS or "recipient" in n:
        return "to"
    return None


def strings_in(v):
    """Every string inside a value (lists and dicts at any depth); booleans, numbers and None are ignored."""
    if isinstance(v, str):
        return [v]
    if isinstance(v, dict):
        return [x for w in v.values() for x in strings_in(w)]
    if isinstance(v, list):
        return [x for w in v for x in strings_in(w)]
    return []


def sent_recipient_check(msg, run_dir):
    """None when the sent message goes to the configured recipient and nobody else, else why (07.12.2026). Fail closed.
    Every recipient-bearing form of the readback, at any depth (wrappers such as {'message': {...}} or 'payload'
    included), is judged with recipient.message_recipients' rule:
      - 'raw' (base64url MIME): message_recipients, and X-Original-To / Envelope-To / Delivered-To name only the recipient;
      - {name, value} header lists: the recipient headers rebuilt as a header block (two To fail), the extra headers
        above like To; an element without a string value, or a name with whitespace or a control character, fails;
      - every key named like a recipient (TO_KEYS, or any name containing 'recipient'): its string or list value
        (dicts searched too) holds exactly one address and it is the recipient; to / toRecipients / recipients must
        hold one; EMPTY_KEYS (cc, bcc, ccRecipients, bccRecipients, replyTo, resent*, apparentlyTo) hold no address.
        A null value is absent; booleans and numbers are ignored (isReply: false);
      - addressDisplayNames: a list whose entries ({emailAddress|address|email} or a plain address string) are the
        recipient or the message's sender; another shape (a dict, a string, an entry with no address) fails.
    A readback with no raw message, no To header and no to / toRecipients / recipients key: 'recipient fields missing'."""
    import base64, email
    from email import policy
    from email.utils import getaddresses
    import recipient
    want, _, why = recipient.configured(run_dir)
    if why:
        return why
    if not isinstance(msg, (dict, list)):
        return "recipient fields missing (the readback is not a message)"
    seen = {"to": 0}

    def to_value(strs, what, must):
        """The strings of a To-like value: exactly one carries an address, and it is the recipient."""
        at = [x for x in strs if "@" in x]
        if not at:
            return "%s carries no address" % what if must else None
        if len(at) > 1:
            return "%d addresses in %s (exactly one is allowed)" % (len(at), what)
        m = email.message_from_bytes(("To: %s\r\n\r\n" % at[0]).encode("utf-8", "surrogateescape"), policy=policy.default)
        ok, w = recipient.message_recipients(m, want, fold_case=True)
        return None if ok else "%s (%s)" % (w, what)

    def raw_check(rv, where):
        try:
            m = email.message_from_bytes(base64.urlsafe_b64decode(rv + "=" * (-len(rv) % 4)), policy=policy.default)
        except Exception as e:
            return "raw message does not parse (%s, %s)" % (e.__class__.__name__, where)
        ok, w = recipient.message_recipients(m, want, fold_case=True)
        if not ok:
            return "%s (raw message)" % w
        extra = {h.lower(): h for h in EXTRA_HEADERS}
        for k, v in m.raw_items():
            if k.strip().lower() in extra:
                w = to_value([str(v)], "raw %s" % extra[k.strip().lower()], True)
                if w:
                    return w
        seen["to"] += 1
        return None

    def header_list(hl, where):
        rh = {h.lower(): h for h in recipient.RECIPIENT_HEADERS}
        extra = {h.lower(): h for h in EXTRA_HEADERS}
        block = []
        for x in hl:
            if not isinstance(x, dict) or "name" not in x:
                continue
            name = x["name"]
            if not isinstance(name, str) or NAME_BAD.search(name):
                return "header name with whitespace or a control character (%s)" % where
            if "value" not in x or not isinstance(x["value"], str):
                return "header %s without a value (%s)" % (name[:40], where)
            n = name.strip().lower()
            if n in rh:
                block.append("%s: %s\r\n" % (rh[n], x["value"]))
            elif n in extra:
                w = to_value([x["value"]], "%s header (%s)" % (extra[n], where), True)
                if w:
                    return w
            elif key_role(name) == "empty" and "@" in x["value"]:
                return "%s header carries a recipient (%s)" % (name[:40], where)
            elif key_role(name) == "to":
                w = to_value([x["value"]], "%s header (%s)" % (name[:40], where), False)
                if w:
                    return w
        if block:
            m = email.message_from_bytes("".join(block).encode("utf-8", "surrogateescape") + b"\r\n", policy=policy.default)
            ok, w = recipient.message_recipients(m, want, fold_case=True)
            if not ok:
                return "%s (%s)" % (w, where)
            seen["to"] += 1
        return None

    def adn_check(adn, sender):
        if not isinstance(adn, list):
            return "unknown addressDisplayNames shape (%s)" % type(adn).__name__
        mine = {a.lower() for _, a in getaddresses([sender]) if a} if isinstance(sender, str) else set()
        for d in adn:
            e = None
            if isinstance(d, dict):
                e = next((d[k] for k in ("emailAddress", "address", "email") if isinstance(d.get(k), str)), None)
            elif isinstance(d, str) and recipient.PLAIN.match(d.strip()):
                e = d
            if e is None:
                return "unknown addressDisplayNames shape (an entry with no address)"
            e = e.strip()
            if e.lower() in mine:
                continue                     # the sender's own entry
            if not recipient.PLAIN.match(e) or e.lower() != want.lower():
                return "addressDisplayNames carries another address"
        return None

    def walk(o, where, sender):
        if isinstance(o, list):
            if any(isinstance(x, dict) and "name" in x and "value" in x for x in o) or \
                    any(isinstance(x, dict) and isinstance(x.get("name"), str) and key_role(x["name"]) for x in o):
                w = header_list(o, where)
                if w:
                    return w
            for x in o:
                w = walk(x, where, sender)
                if w:
                    return w
            return None
        if not isinstance(o, dict):
            return None
        if isinstance(o.get("name"), str) and key_role(o["name"]):
            w = header_list([o], where or "header")      # a single {name, value} header, also one without value
            if w:
                return w
        if isinstance(o.get("sender"), str):
            sender = o["sender"]
        for k, v in o.items():
            if v is None or isinstance(v, (bool, int, float)):
                continue                     # absent, or a flag such as isReply: false
            n = norm_key(k)
            here = "%s.%s" % (where, k) if where else str(k)
            if n == "raw" and isinstance(v, str):
                w = raw_check(v, here)
            elif n == "addressdisplaynames":
                w = adn_check(v, sender)
            elif key_role(k) == "empty":
                w = "%s carries a recipient" % here if any("@" in x for x in strings_in(v)) else None
            elif key_role(k) == "to":
                must = n in TO_FORMS
                w = to_value(strings_in(v), here, must)
                if not w and must:
                    seen["to"] += 1
            else:
                w = None
            if w:
                return w
            if isinstance(v, (dict, list)) and n != "addressdisplaynames":
                w = walk(v, here, sender)
                if w:
                    return w
        return None

    w = walk(msg, "", None)
    if w:
        return w
    if not seen["to"]:
        return "recipient fields missing (no raw message, To header or to / toRecipients / recipients field in the readback)"
    return None


def cmd_sendcheck(argv):
    """T7: run.py sendcheck <sent_message.json> <field=file>... : the sent email (a Gmail get_message result) against the
    files it was built from. One line per field; then the recipient rule (sent_recipient_check: the configured
    recipient and nobody else; 'SENDCHECK FAIL: recipient ...' otherwise, fail closed when the readback carries no
    recipient field or no recipient is configured); SENDCHECK OK when every field is EXACT, EQ_mod_trailing_ws or
    EQ_mod_transport and the recipient rule holds.
    run.py sendcheck <readback.json> --recipient-only : the recipient rule alone (parsed or RAW readback, no field
    arguments): 'SENDCHECK OK: recipient' (exit 0) or 'SENDCHECK FAIL: recipient <why>' (exit 1)."""
    import recipient
    if "--recipient-only" in argv:
        rest = [x for x in argv if x != "--recipient-only"]
        if len(rest) != 1 or "=" in rest[0]:
            print("usage: run.py sendcheck <readback.json> --recipient-only")
            return 2
        msg = jload(rest[0])
        if msg is None:
            print("SENDCHECK FAIL: recipient %s does not parse" % rest[0]); return 1
        rwhy = sent_recipient_check(msg, recipient.run_dir_of_file(rest[0]))
        print("SENDCHECK FAIL: recipient %s" % rwhy if rwhy else "SENDCHECK OK: recipient")
        return 1 if rwhy else 0
    if len(argv) < 2 or any("=" not in x for x in argv[1:]):
        print("usage: run.py sendcheck <sent_message.json> <field=file>...  (e.g. subject=out/subject.txt plaintextBody=out/recon.txt)")
        return 2
    msg = jload(argv[0])
    if msg is None:
        print("SENDCHECK FAIL: %s does not parse" % argv[0]); return 1
    bad = 0
    for spec in argv[1:]:
        field, path = spec.split("=", 1)
        got = find_field(msg, field)
        if got is None:
            print("%s: MISSING (no field %r in the sent message)" % (field, field)); bad += 1; continue
        try:
            want = open(path, encoding="utf-8", newline="").read()
        except Exception as e:
            print("%s: DIFF (file %s unreadable: %s)" % (field, path, e)); bad += 1; continue
        verdict, why = compare_sent(got, want)
        print("%s: %s %s%s" % (field, verdict, path, (" (" + why + ")") if why else ""))
        bad += verdict == "DIFF"
    rwhy = sent_recipient_check(msg, recipient.run_dir_of_file(argv[0]))   # 07.12.2026: the live recipient guard
    if rwhy:
        print("SENDCHECK FAIL: recipient %s" % rwhy)
    if bad:
        print("SENDCHECK FAIL: %d of %d field(s) differ" % (bad, len(argv) - 1))
    elif not rwhy:
        print("SENDCHECK OK: %d field(s)" % (len(argv) - 1))
    return 1 if bad or rwhy else 0


def cmd_chaincheck(argv):
    """T4: run.py chaincheck <chain.txt> --date YYYY-MM-DD [--state in/state.json] [--accept-chain]"""
    ap = argparse.ArgumentParser(prog="run.py chaincheck")
    ap.add_argument("chain"); ap.add_argument("--date", required=True); ap.add_argument("--state"); ap.add_argument("--accept-chain", action="store_true")
    a = ap.parse_args(argv)
    st = (jload(a.state, {}) or {}).get("date") if a.state else None
    text = open(a.chain, encoding="utf-8", errors="ignore").read() if os.path.exists(a.chain) else ""
    fails, cw, warns, info = chain_check(text, a.date, st)
    if cw and not a.accept_chain:
        fails += cw
    else:
        warns += cw
    if fails:
        print("CHAIN CHECK FAIL: " + "; ".join(fails)); return 1
    if warns:
        print("CHAIN CHECK WARN: " + "; ".join(warns) + " (a run item for the reconciliation)"); return 0
    print("CHAIN CHECK OK: base %s + %d patch(es) -> state dated %s (yesterday)%s" % (
        info["base"], info["patches"], info["state"], "; fallback base: post writes a full base" if info["fallback"] else ""))
    return 0


ABSENCE_SOURCES = ("floors", "icu", "cardio", "neuro", "peds", "roster", "svc")


def cmd_absence_reset(argv):
    """run.py absence-reset --doc X [--state in/state.json]: a source smaller for good (read under 0.6 of its baseline run
    after run) gets a fresh baseline. A handoff doc: its good reads and the census patients' memory of it are cleared,
    its recent short size becomes its floor, and it seeds again: absence runs of the patients who need it count only
    after 3 good reads of it (the adult docs together against the last run's rows, as on a first run). The roster or the
    service list: its last count is cleared. A doc that is missing or failed is not helped by a reset: it pauses the
    count until it is read again (fix the source, or edit the roster). Both in the state and in the same-day snapshot."""
    ap = argparse.ArgumentParser(prog="run.py absence-reset")
    ap.add_argument("--doc", required=True, choices=ABSENCE_SOURCES)
    ap.add_argument("--state", default=os.path.join("in", "state.json"))
    a = ap.parse_args(argv)
    try:
        st = json.load(open(a.state, encoding="utf-8"))
    except (OSError, ValueError) as e:
        print("ABSENCE RESET FAIL: %s: %s" % (a.state, e)); return 1
    if not isinstance(st, dict):
        print("ABSENCE RESET FAIL: %s: not a state (a JSON object)" % a.state); return 1
    sl = st.get("absent_slots")
    if sl is None:
        print("ABSENCE RESET OK: %s has no absence history (nothing to clear)" % a.state); return 0
    if not isinstance(sl, dict):
        print("ABSENCE RESET FAIL: %s: absent_slots is not an object" % a.state); return 1
    src = "service list" if a.doc == "svc" else a.doc
    was = sl.get("_was") if isinstance(sl.get("_was"), dict) else None
    floor = None
    for m in [sl] + ([was["sl"]] if was and isinstance(was.get("sl"), dict) else []):
        sh = m.get("_short") if isinstance(m.get("_short"), dict) else {}
        e = sh.pop(src, None)
        if a.doc in ("roster", "svc"):
            if isinstance(m.get("_lists"), dict):
                m["_lists"].pop(a.doc, None)
            continue
        m.pop(a.doc, None)
        rows = [x for x in (e[2] if isinstance(e, list) and len(e) == 3 and isinstance(e[2], list) else [])
                if isinstance(x, int) and not isinstance(x, bool) and x > 0]
        if m is sl:
            floor = max(rows) if rows else None
        rs = m.get("_reset") if isinstance(m.get("_reset"), dict) else {}
        if rows:
            rs[a.doc] = max(rows)
        else:
            rs.pop(a.doc, None)
        if rs:
            m["_reset"] = rs
        else:
            m.pop("_reset", None)
        if isinstance(m.get("_docs"), dict):
            m["_docs"] = {k: [x for x in v if x != a.doc] for k, v in m["_docs"].items() if isinstance(v, list)}
        if a.doc != "peds":
            m.pop("_ref", None)   # the adult docs together are gated against the last run's rows, as on a first run
    if was and a.doc not in ("peds", "roster", "svc"):
        was["adult"] = st.get("run_stats", {}).get("ward_rows") if isinstance(st.get("run_stats"), dict) else None
    with open(a.state, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    if a.doc in ("roster", "svc"):
        print("ABSENCE RESET OK: the %s count cleared in %s; the next good read is its new baseline" % (src, a.state))
    else:
        print("ABSENCE RESET OK: the %s doc seeds again in %s (floor %s); absence runs of the patients who need it count after "
              "3 good reads" % (a.doc, a.state, floor if floor is not None else "none: no recent read"))
    return 0


def main():
    cmds = {"absence-reset": cmd_absence_reset, "op": cmd_op, "chkw": cmd_chkw, "chkw-range": cmd_chkw_range, "coalesce": cmd_coalesce,
            "sendcheck": cmd_sendcheck, "chaincheck": cmd_chaincheck}
    if len(sys.argv) > 1 and sys.argv[1] in cmds:
        return cmds[sys.argv[1]](sys.argv[2:])
    ap = argparse.ArgumentParser(description="IDP daily run stages")
    ap.add_argument("stage", choices=("prep", "build", "post"))
    ap.add_argument("--date", required=True); ap.add_argument("--long-date"); ap.add_argument("--work", default=".")
    ap.add_argument("--as-missing", action="store_true"); ap.add_argument("--allow-orphans", action="store_true")
    ap.add_argument("--coverage-warn", action="store_true", help="coverage gate reports misses without stopping the build")
    ap.add_argument("--skip-base", action="store_true", help="prep: do not run idp10 base (synth_base.py written by hand)")
    ap.add_argument("--accept-chain", action="store_true", help="prep: continue past 'sha mismatch'/'not applied' chain lines (WARN + run item)")
    ap.add_argument("--op-gap", type=int, default=OP_MAX_GAP,
                    help="post: rows of gap a coalesced Sheets op may bridge with null rows (0 = only ranges that touch)")
    a = ap.parse_args()
    dt.date.fromisoformat(a.date)
    if a.stage == "build" and not a.long_date:
        a.long_date = dt.date.fromisoformat(a.date).strftime("%d %B %Y")
    S = Stage(a.stage, os.path.abspath(a.work))
    try:
        res = {"prep": prep, "build": build, "post": post}[a.stage](a, S)
    except StageFail:
        return 1
    print("STAGE OK: %s %s%s" % (a.stage, a.date, (": " + res) if res else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
