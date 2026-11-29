#!/usr/bin/env python3
"""The "!!" lines of a round card (Chris, 29.11.2026). Shared by render_wa.py (the Recap card) and
tools/wa_handout.py (the WhatsApp Handout card), so both cards carry the same lines.

Clinical items that are not technical (conflicts, plans not applied) and cultures not on file or not updated go
ONLY here, never into the ID Reconciliation email (recon.py routes them out):
  !! ID rec not applied, <drug>: <reason>        synth not_applied
  !! Conflict: <a> vs <b>                         synth conflicts
  !! Culture not on file: <what the run wrote>    out/missing_cultures.txt, one line per entry
  !! Culture not updated, no record after 5 d: <item> (<dd/mm>, d<n>); ...
                                                 culture pendings of the synth still open 5 or more days on
Nothing is invented: every line is text the synthesis or out/missing_cultures.txt already holds.

out/missing_cultures.txt, one culture per line, either
  <room> <name> | <specimen> | <collection dd/mm> | <where reported>[ | <result>]
      -> "!! Culture not on file: <specimen> <dd/mm> (reported in <where>[, <result>])"
  or the free form "<room> <name>: <text>" (a leading "- " is allowed; the room may be left out)
      -> "!! Culture not on file: <text>" (a closing "no row in ..." or "not in the Daily Cultures ..." clause is
         dropped: the label already says it)
A line is matched to a card by room and name; a line matching no card is returned by unmatched() for the run log.
"""
import datetime as dt
import os
import re

STALE_DAYS = 5
CULT_RX = re.compile(r"\b(cx|cultures?|bcx|ucx|spx|csf cx|pcr|screens?|swabs?|afb|ast|afst|serology|rapid test|ag)\b", re.I)
PEND_RE = re.compile(r"^(?P<item>.+?) \((?P<date>\d{2}/\d{2})(, d\d+)?\)( -> (?P<gate>.+))?$")
NO_ROW_RX = re.compile(r"[;,.]?\s*(no row in|not in (?:the |any )?daily cultures|no record in)\b[^;]*$", re.I)


def clean(t):
    """One line, no em or en dash, no trailing full stop."""
    t = re.sub(r"\s+", " ", (t or "").replace("\u2014", ",").replace("\u2013", ",")).strip()
    return t.rstrip(" .;,")


def toks(name):
    return {t for t in re.sub(r"[^a-z ]+", " ", (name or "").lower()).split() if len(t) >= 3}


def load_missing(path):
    """Lines of out/missing_cultures.txt as dicts {head, room, line, text} (text is the rendered card text)."""
    out = []
    if not path or not os.path.exists(path):
        return out
    for raw in open(path, encoding="utf-8", errors="ignore").read().splitlines():
        ln = re.sub(r"^\s*[-*•]\s*", "", raw).strip()
        if not ln:
            continue
        f = [x.strip() for x in ln.split("|")]
        if len(f) >= 4 and all(f[:4]):
            head = f[0]
            src = f[3] + (", " + ", ".join(x for x in f[4:] if x) if any(f[4:]) else "")
            text = "%s %s (reported in %s)" % (f[1], f[2], src)
        elif ":" in ln:
            head, text = ln.split(":", 1)
            text = NO_ROW_RX.sub("", text.strip())
        else:
            continue
        first = head.split()[0] if head.split() else ""
        room = first.upper() if re.search(r"\d", first) or first.isupper() and len(first) <= 6 else ""
        out.append({"head": head.strip(), "room": room, "line": ln, "text": clean(text)})
    return out


def _matches(c, m):
    if m["room"] and m["room"] == (c.get("room") or "").upper():
        name = m["head"].split(None, 1)[1] if len(m["head"].split()) > 1 else ""
        return not toks(name) or bool(toks(name) & toks(c.get("name")))
    ta, tb = toks(m["head"]), toks(c.get("name"))
    return bool(ta and tb) and len(ta & tb) >= min(2, len(ta), len(tb))


def missing_for(c, missing):
    return [m for m in missing or [] if _matches(c, m)]


def unmatched(census_patients, missing):
    """Lines of out/missing_cultures.txt that match no card (for the run log, never dropped silently)."""
    return [m["line"] for m in missing or [] if not any(_matches(c, m) for c in census_patients)]


def _age(ddmm_s, today):
    t = dt.date.fromisoformat(today)
    m = re.match(r"^(\d{2})/(\d{2})$", ddmm_s)
    if not m:
        return None
    try:
        d = dt.date(t.year, int(m.group(2)), int(m.group(1)))
    except ValueError:
        return None
    if d > t:
        try:
            d = dt.date(t.year - 1, int(m.group(2)), int(m.group(1)))
        except ValueError:
            return None
    return (t - d).days


def stale_cultures(e, today, said=()):
    """Culture pendings open STALE_DAYS or more days: [(item, dd/mm, age)], minus those a not on file line names."""
    out = []
    low = [s.lower() for s in said]
    for p in e.get("pendings") or []:
        m = PEND_RE.match(p)
        if not m or not CULT_RX.search(m.group("item")):
            continue
        age = _age(m.group("date"), today)
        if age is None or age < STALE_DAYS:
            continue
        word = m.group("item").split()[0].lower()
        if any(m.group("date") in s and word in s for s in low):
            continue
        out.append((clean(m.group("item")), m.group("date"), age))
    return out


def clinical_flags(e):
    L = ["!! ID rec not applied, %s: %s" % (d, clean(why)) for d, why in (e.get("not_applied") or {}).items()]
    L += ["!! Conflict: " + clean(x) for x in e.get("conflicts") or []]
    return L


def culture_flags(c, e, today, missing):
    mine = missing_for(c, missing)
    L = ["!! Culture not on file: " + m["text"] for m in mine if m["text"]]
    st = stale_cultures(e, today, [m["text"] for m in mine])
    if st:
        L.append("!! Culture not updated, no record after %d d: %s" % (
            STALE_DAYS, "; ".join("%s (%s, d%d)" % x for x in st)))
    return L


def flags(c, e, today, missing):
    """Every "!!" line of one card, in order: not applied, conflicts, cultures."""
    return clinical_flags(e) + culture_flags(c, e, today, missing)
