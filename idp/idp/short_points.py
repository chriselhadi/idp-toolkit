#!/usr/bin/env python3
"""Short Points (Chris 16.12.2026; the layout is fixed by the AMS app): the IDP Feed tab "Short Points", rewritten whole
each run, gives the app a concise form of the run's warnings and updates and, for a warning, a suggested answer.

The synthesis (judgment) writes out/short_points.json, a JSON list of
  {"pid": "P0001", "kind": "warning" | "update", "original": "...", "short": "...", "suggested": "..."}
  original   the run's text exactly as PRINTED, a byte exact part of ONE item of one of that pid's sources, each source
             taken in its printed form (newlines read as " ; " and idp10.clean, as idp11.cell writes a Feed cell, then
             split on " ; " the way the Feed joins items):
             a record `conflicts` item; a `not_applied` line ("<drug>: <reason>", the Feed form; not for a patient
             under our care, whose card never prints it); a "!!" line a card printed (out/cards_rendered.json:
             "!! Conflict: x", "!! ID rec not applied, <drug>: <reason>"); a Gemini Review Statement (column F of
             in/feed_now/review.json, the row's pid in column B); one item of the record's `updates` (the Feed
             "Updates today" cell, written for Active patients only: an update original of a patient who is not Active
             is an ERROR). At least 10 characters with every blank and a leading "!!" left out (the app never matches a
             shorter one), one line, no " ; " inside, no blank at either end, no leading apostrophe (lost under
             USER_ENTERED), plain ASCII, no dose (checks_R text), unchanged by the Feed's cell cleaning; never the same
             as, or a part of, another original of the same pid (the app would map both to one card line).
  short      the concise version: one fact, a few words, points separated by "; " (WARN above 12 words, ERROR above 30)
  suggested  warnings only, one line: a source choice (keep one source's text, confirm one wording), never new
             clinical advice. The toolkit cannot judge meaning: it checks the structure and lists (WARN) a suggested
             line naming a drug or an action word the original does not name.
  A row needs short or suggested (a field of blanks only is an error); kind is warning or update; one row per pid and
  original (case, spacing and a leading "!!" folded); short and suggested pass the printed line checks of every output
  (checks_R text: no dose, no em or en dash) and the Feed's cell cleaning.

Commands:
  check <synth.py> <cards_rendered.json|MISSING> <review.json|MISSING> <short_points.json> --date D
        [--census out/census.json] [--state out/state_new.json]
        build's gate SHORT POINTS: "SHORT POINTS OK: n row(s) ..." (exit 0), "ERROR ..." lines and
        "SHORT POINTS FAILED: n error(s)" (exit 1). A missing out/short_points.json: "SHORT POINTS WARN: ... missing"
        (exit 0; the tab gets its header only, so a run before the spec change still passes). "WARN ..." lines are
        advisory, never a stop. Active (for update originals) = on the census or `active` in the state, as idp11 feed.
  ops   <synth.py> <cards_rendered.json|MISSING> <review.json|MISSING> <short_points.json> <tab read|MISSING> <out ops.json>
        --date D [--census ...] [--state ...]
        post: the same check (an error stops post: the file changed after build), then the update_values ops that
        rewrite the tab whole: the header in row 1, one row per entry from row 2 (an empty cell written as "", never
        null, so nothing of yesterday's row survives), and "" rows over every further row the read shows
        (in/feed_now/short_points.json, 'Short Points'!A1:E5000, optional). A read is usable only as a list, or a dict
        with a "values" list or a "range" key and no "error" or "isError" key. Without a usable read the ops cannot know
        the rows below: it prints "SHORT POINTS TAB: ..." with what the writer does first (get_spreadsheet; no tab:
        update_spreadsheet addSheet "Short Points" with 5000 rows and 5 columns; a tab not read: batch_clear_values
        'Short Points'!A2:E5000, a named exception to "never write a cell no op names").
        Prints "SHORT POINTS OPS: ...".
"""
import argparse, importlib.util, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from state_merge import live_pid  # noqa: E402

TAB = "Short Points"
HDR = ["pid", "Kind", "Original", "Short", "Suggested answer"]
KINDS = ("warning", "update")
KEYS = ("pid", "kind", "original", "short", "suggested")
PID = re.compile(r"^P\d{4}$")
MIN_MATCH = 10           # the app never matches an Original under 10 characters (leading "!!" and every blank left out)
SHORT_WARN, SHORT_MAX = 12, 30   # words of short: WARN above 12, ERROR above 30
READ_RANGE = "'%s'!A1:E5000" % TAB
CLEAR_RANGE = "'%s'!A2:E5000" % TAB
ADD_SHEET = '{"addSheet":{"properties":{"title":"Short Points","gridProperties":{"rowCount":5000,"columnCount":5}}}}'
ACTIONS = ("start", "stop", "add", "switch", "change", "escalate", "deescalate", "de-escalate", "increase", "decrease",
           "reduce", "hold", "resume", "continue", "discontinue", "give", "order", "send", "repeat", "remove", "replace",
           "restart", "extend", "shorten", "narrow", "broaden", "taper", "draw", "consult", "drain", "insert", "image",
           "dose", "load", "prescribe", "administer", "withhold", "cover", "treat")
SUFFIXES = ("s", "es", "ed", "d", "ing", "ping", "ped", "ion", "ation")

_MODS = {}


def _load(name):
    if name in _MODS:
        return _MODS[name]
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, name + ".py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    _MODS[name] = m
    return m


def jload(p):
    if not p or p.upper() == "MISSING" or not os.path.isfile(p):
        return None
    return json.load(open(p, encoding="utf-8-sig"))


def norm_match(t):
    """The app's matching form: a leading "!!" and spacing ignored, case folded."""
    return re.sub(r"\s+", " ", re.sub(r"^\s*!!\s*", "", t or "")).strip().lower()


def compact(t):
    """norm_match with every blank left out: the length the 10 character minimum counts, the form nesting compares."""
    return re.sub(r"\s+", "", norm_match(t))


def printed_items(t):
    """A source text as the Feed prints it (idp11.cell: newlines as " ; ", idp10.clean), split into its " ; " items."""
    v = re.sub(r"\s*\n\s*", " ; ", t if isinstance(t, str) else "").strip()
    return _load("idp10").clean(v).split(" ; ")


def review_rows(p):
    """[(pid, statement)] of every row of the Gemini Review read (column B pid, column F Statement)."""
    try:
        o = jload(p)
    except Exception:
        return []
    vals = o.get("values") if isinstance(o, dict) else o
    out = []
    for r in vals if isinstance(vals, list) else []:
        if isinstance(r, list) and len(r) > 5 and isinstance(r[5], str) and r[5].strip():
            out.append((str(r[1]).strip(), r[5]))
    return out


def sources(S, cards, review, uc=()):
    """({pid: [(kind, label, printed item)]}, [warnings]): every printed item an original may be part of, per pid. A
    malformed card is a WARN (its "!!" lines are no source today), never an ERROR: no entry edit could clear it."""
    src, warns = {}, []

    def put(pid, kind, label, text):
        src.setdefault(pid, []).extend((kind, label, x) for x in printed_items(text))
    for pid, e in S.items():
        if not isinstance(e, dict):
            continue
        src.setdefault(pid, [])
        for x in e.get("conflicts") or []:
            put(pid, "warning", "conflicts", x)
        na = e.get("not_applied") or {}
        if isinstance(na, dict) and pid not in uc:     # under our care: the card never prints it (cards.under_our_care)
            for d, w in na.items():
                put(pid, "warning", "not_applied", "%s: %s" % (d, w))
        for x in e.get("updates") or []:
            put(pid, "update", "updates", x)
    for pid, c in ((cards or {}).get("cards") or {}).items():
        if not isinstance(c, dict) or not isinstance(c.get("flags", []), list):
            warns.append("out/cards_rendered.json: the card of %s is not {room, name, flags: [...]}: its '!!' lines are no source today" % pid)
            continue
        for x in c.get("flags") or []:
            if isinstance(x, str):
                put(pid, "warning", "Recap !! line", x)
    for pid, st in review:
        put(pid, "warning", "Gemini Review", st)
    return src, warns


def drug_keys(text, dm, stems):
    """{canonical drug name} for every word of text that reads as an antimicrobial."""
    out = set()
    shorts = {s.lower() for _, s in dm["short"]}
    for w in re.findall(r"[A-Za-z][A-Za-z/]{2,}", text or ""):
        lw = w.lower()
        if lw in shorts or any(lw.startswith(s) for s in stems) or any(w.upper() == k for k, _ in dm["short"]):
            out.add(dm["canon"](w).lower())
    return out


def action_roots(text):
    out = set()
    for w in re.findall(r"[a-z][a-z-]+", (text or "").lower()):
        for a in ACTIONS:
            if w == a or (w.startswith(a) and w[len(a):] in SUFFIXES):
                out.add(a)
    return out


def status_sets(census_p, state_p):
    """(Active pids or None when unknowable, pids under our care, warnings). Active exactly as idp11.build: a record of
    the state that is no duplicate (dup_of) and not registered, whose pid is on the census or `active`; a pid missing
    from the state never reaches the Feed. Under our care as cards.under_our_care (a UC tag on the census row). A census
    or state that is missing or not of that shape: the update check is skipped with a WARN, never an ERROR. A census
    with "patients": [] is an empty census, not a missing one."""
    def read(p, what):
        try:
            o = jload(p)
        except Exception:
            o = None
        if not isinstance(o, dict) or not isinstance(o.get("patients"), (list if what == "census" else dict)):
            return None
        return o["patients"]
    cen, st = read(census_p, "census"), read(state_p, "state")
    uc = set()
    if cen is not None:
        uc = {p.get("pid") for p in cen if isinstance(p, dict) and any(str(t).lower().startswith("uc") for t in p.get("tags") or [])}
    if cen is None or st is None:
        return None, uc, ["%s not read as {\"patients\": ...}: update check skipped (an update original of a patient who "
                          "is not Active is not caught today)" % ("census" if cen is None else "state")]
    on = {p.get("pid") for p in cen if isinstance(p, dict)}
    active = {pid for pid, r in st.items() if isinstance(r, dict) and not r.get("dup_of") and not r.get("registered")
              and (pid in on or r.get("active"))}
    return active, uc, []


def check(synth_p, cards_p, review_p, sp_p, census_p="MISSING", state_p="MISSING"):
    """(errors, warns, entries or None when the file is missing)."""
    errors, warns = [], []
    if not os.path.isfile(sp_p):
        return errors, warns, None
    try:
        entries = json.load(open(sp_p, encoding="utf-8-sig"))
    except Exception as e:
        return ["%s does not parse (%s)" % (os.path.basename(sp_p), str(e)[:120])], warns, []
    if not isinstance(entries, list):
        return ["%s is not a JSON list of {pid, kind, original, short, suggested}" % os.path.basename(sp_p)], warns, []
    vs = _load("validate_synth")
    S = vs.load_synth(synth_p).SYNTH
    try:
        cards = jload(cards_p)
    except Exception:
        cards = None
    if not isinstance(cards, dict) or not isinstance(cards.get("cards"), dict):
        warns.append("out/cards_rendered.json missing or unreadable: the Recap '!!' lines are not a source today")
        cards = None
    active, uc, w = status_sets(census_p, state_p)
    warns += w
    try:
        state = jload(state_p)
    except Exception:
        state = None
    # a merged record's Gemini Review row is a source of the live pid (Chris 23.12.2026)
    src, w = sources(S, cards, [(live_pid(state, p), t) for p, t in review_rows(review_p)], uc)
    warns += w
    i10 = _load("idp10")
    chk = _load("checks_R")
    cg = _load("coverage_gate")
    from common import DRUG_SHORT
    from datamodel import drug_canon
    dm = {"short": DRUG_SHORT, "canon": drug_canon}
    stems = tuple(s for s in cg.DRUGS if len(s) >= 4)
    seen, kept = set(), {}
    for n, x in enumerate(entries, 1):
        at = "row %d" % n
        if not isinstance(x, dict):
            errors.append("%s: not an object {pid, kind, original, short, suggested}" % at); continue
        extra = sorted(set(x) - set(KEYS))
        if extra:
            errors.append("%s: unknown key(s) %s (keys: %s)" % (at, ", ".join(extra), ", ".join(KEYS)))
        v = {}
        for k in KEYS:
            t = x.get(k)
            if t is None:
                t = ""
            if not isinstance(t, str):
                errors.append("%s: %s is not a string" % (at, k)); t = ""
            v[k] = t
        pid, kind, orig, short, sugg = (v[k] for k in KEYS)
        at = "row %d (%s)" % (n, pid or "no pid")
        if not PID.match(pid):
            errors.append("%s: pid must be P#### (got %r)" % (at, pid))
        elif pid not in S:
            errors.append("%s: pid has no synthesis entry today" % at)
        if kind not in KINDS:
            errors.append("%s: kind must be warning or update (got %r)" % (at, kind))
        for k, t in (("short", short), ("suggested", sugg)):
            if t and not t.strip():
                errors.append("%s: %s has only blanks" % (at, k))
        if not short.strip() and not sugg.strip():
            errors.append("%s: short and suggested both empty (a row needs one)" % at)
        # original: exact, long enough, one item of one line, printed unchanged, from this pid's printed sources
        if not orig:
            errors.append("%s: original empty" % at)
        else:
            if "\n" in orig or "\r" in orig:
                errors.append("%s: original is more than one line" % at)
            if " ; " in orig:
                errors.append("%s: original holds ' ; ' (the Feed splits items there): take one item" % at)
            if orig != orig.strip():
                errors.append("%s: original has a blank at its start or end" % at)
            if orig.startswith("'"):
                errors.append("%s: original starts with an apostrophe (the sheet drops it: the app could not match it)" % at)
            if len(compact(orig)) < MIN_MATCH:
                errors.append("%s: original under %d characters, blanks not counted (the app never matches it): %r" % (at, MIN_MATCH, orig))
            if i10.clean(orig) != orig:
                errors.append("%s: original changes when written to the sheet (%s): the app could not match it: %r"
                              % (at, ", ".join(clean_reasons(orig)), orig))
            for f in chk.text_fails(orig, "%s original" % at):
                errors.append(f)
            mine = [(k, lab) for k, lab, t in src.get(pid, []) if orig in t]
            if not mine:
                other = sorted(p for p, L in src.items() if p != pid and any(orig in t for _, _, t in L))
                errors.append("%s: original not found byte exact in one printed item of this pid's sources (conflicts, "
                              "not_applied, Recap !! lines, Gemini Review, updates)%s: %r"
                              % (at, ("; it is %s's text" % ", ".join(other)) if other else "", orig))
            elif kind in KINDS and kind not in {k for k, _ in mine}:
                warns.append("%s: kind %s but the original is from %s" % (at, kind, ", ".join(sorted({lab for _, lab in mine}))))
            if kind == "update" and active is not None and pid not in active:
                errors.append("%s: an update of a patient who is not Active (the Feed prints no 'Updates today' for them)" % at)
            nm = norm_match(orig)
            if (pid, nm) in seen:
                errors.append("%s: duplicate row (same pid and original, case, spacing and '!!' folded)" % at)
            else:
                c = compact(orig)
                for m2, c2 in kept.get(pid, []):
                    if c and c2 and c != c2 and (c in c2 or c2 in c):
                        errors.append("%s: original is a part of, or holds, row %d's original of the same pid (the app "
                                      "maps both to one card line)" % (at, m2))
                kept.setdefault(pid, []).append((n, c))
            seen.add((pid, nm))
        # short and suggested: the printed line checks of every output, the cell cleaning, one line
        for k, t in (("short", short), ("suggested", sugg)):
            if not t:
                continue
            if "\n" in t or "\r" in t:
                errors.append("%s: %s is more than one line" % (at, k))
            for f in chk.text_fails(t, "%s %s" % (at, k)):
                errors.append(f)
            if i10.clean(t) != t:
                errors.append("%s: %s changes when written to the sheet (%s): %r" % (at, k, ", ".join(clean_reasons(t)), t))
        nw = len(short.split())
        if nw > SHORT_MAX:
            errors.append("%s: short has %d words (at most %d; aim for a few)" % (at, nw, SHORT_MAX))
        elif nw > SHORT_WARN:
            warns.append("%s: short has %d words (aim for %d or fewer)" % (at, nw, SHORT_WARN))
        if sugg and kind == "update":
            errors.append("%s: suggested on an update (warnings only; leave it empty)" % at)
        if sugg and kind == "warning":
            new_d = sorted(drug_keys(sugg, dm, stems) - drug_keys(orig, dm, stems))
            new_a = sorted(action_roots(sugg) - action_roots(orig))
            if new_d or new_a:
                warns.append("%s: suggested names %s not in the original (a source choice only, never new advice): %r"
                             % (at, ", ".join(["drug " + d for d in new_d] + ["action " + a for a in new_a]), sugg))
    return errors, warns, entries


def clean_reasons(t):
    """Why idp10.clean (the Feed's cell cleaning) changes t: its own message per cause."""
    i10, out = _load("idp10"), []
    if any(ord(ch) > 127 for ch in t):
        out.append("non-ASCII")
    if i10.DOSE.search(t):
        out.append("a dose")
    for m in i10.BARE.finditer(t):
        if not re.search(i10.LAB + r"\s*[:=]?\s*$", t[max(0, m.start() - 12):m.start()]):
            out.append("a number before a route or frequency word (%r)" % m.group(0).strip()); break
    if re.search(r" {3,}", t):
        out.append("three blanks in a row")
    return out or ["a character the cleaning folds"]


def text_cell(v):
    """A cell of the tab, as the Feed writes text (idp11.cell); check() has made sure the text itself is unchanged."""
    return _load("idp11").cell(v)


def tab_read(p):
    """(rows or None, why): the 'Short Points' read; None when there is no usable read. Usable: a list, or a dict with a
    "values" list or a "range" key and no "error" or "isError" key (an MCP error comes back as JSON too)."""
    if not p or p.upper() == "MISSING" or not os.path.isfile(p):
        return None, "not read (no in/feed_now/short_points.json)"
    raw = open(p, encoding="utf-8-sig", errors="replace").read()
    absent = lambda t: re.search(r"unable to parse range|not found|no sheet|does not exist", t, re.I)
    try:
        o = json.loads(raw)
    except Exception:
        if absent(raw):
            return None, "absent (the read says: %s)" % raw.strip()[:120]
        return None, "unreadable (%s)" % raw.strip()[:120]
    if isinstance(o, list):
        return o, "read: %d row(s)" % len(o)
    if isinstance(o, dict) and "error" not in o and "isError" not in o and (isinstance(o.get("values"), list) or "range" in o):
        vals = o.get("values")
        vals = vals if isinstance(vals, list) else []
        return vals, "read: %d row(s)" % len(vals)
    t = json.dumps(o)
    if absent(t):
        return None, "absent (the read says: %s)" % t[:120]
    return None, "unreadable (%s)" % t[:120]


def build_ops(entries, now):
    rows = [HDR] + [[text_cell(x.get(k) or "") for k in KEYS] for x in entries]
    last = max(len(rows), len(now or []))
    rows += [[""] * len(HDR) for _ in range(last - len(rows))]
    ops = []
    for i in range(0, len(rows), 40):
        part = rows[i:i + 40]
        ops.append({"range": "'%s'!A%d:E%d" % (TAB, i + 1, i + len(part)), "values": part})
    return ops


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd")
    c = sp.add_parser("check")
    for k in ("synth", "cards", "review", "short_points"):
        c.add_argument(k)
    o = sp.add_parser("ops")
    for k in ("synth", "cards", "review", "short_points", "tab", "out"):
        o.add_argument(k)
    for p in (c, o):
        p.add_argument("--date", required=True)
        p.add_argument("--census", default="MISSING")
        p.add_argument("--state", default="MISSING")
    a = ap.parse_args()
    if not a.cmd:
        print(__doc__); return 2
    errors, warns, entries = check(a.synth, a.cards, a.review, a.short_points, a.census, a.state)
    for w in warns:
        print("WARN", w)
    for e in errors:
        print("ERROR", e)
    if errors:
        print("SHORT POINTS FAILED: %d error(s), %d warning(s) in %s" % (len(errors), len(warns), a.short_points))
        return 1
    if entries is None:
        print("SHORT POINTS WARN: %s missing: the '%s' tab gets its header only today" % (a.short_points, TAB))
        entries = []
    nw, nu = sum(1 for x in entries if x.get("kind") == "warning"), sum(1 for x in entries if x.get("kind") == "update")
    if a.cmd == "check":
        print("SHORT POINTS OK: %d row(s) (%d warning, %d update), %d warning line(s)" % (len(entries), nw, nu, len(warns)))
        return 0
    now, why = tab_read(a.tab)
    ops = build_ops(entries, now)
    json.dump(ops, open(a.out, "w", encoding="utf-8"), ensure_ascii=True)
    if now is None:
        print("SHORT POINTS TAB: %s: before op 1 the writer runs get_spreadsheet on the feed; no tab '%s': "
              "update_spreadsheet with the request %s (5000 rows: the default grid of 1000 is too small for the read "
              "range); the tab there: batch_clear_values %s (the ops cannot blank rows they never read; this clear is "
              "a named exception to 'never write a cell no op names')" % (why, TAB, ADD_SHEET, CLEAR_RANGE))
    print("SHORT POINTS OPS: %d op(s), header + %d row(s), rows %d..%d written; tab %s" % (
        len(ops), len(entries), 1, sum(len(x["values"]) for x in ops), why))
    return 0


if __name__ == "__main__":
    sys.exit(main())
