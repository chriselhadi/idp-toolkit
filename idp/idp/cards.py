#!/usr/bin/env python3
"""The "!!" lines of a round card and the culture alerts. Shared by render_wa.py (the Recap card) and
tools/wa_handout.py (the WhatsApp Handout card), so both cards carry the same lines.

Clinical items that are not technical (conflicts, plans not applied) go ONLY on the cards, never into the ID
Reconciliation email (recon.py routes them out, and only those build rendered):
  !! ID rec not applied, <drug>: <reason>        synth not_applied
  !! Conflict: <a> vs <b>                         synth conflicts
Culture alerts (Chris 07.12.2026: no culture "!!" line on either card any more, and never in the email; the alerts go
to the Culture Digest session through the Drive file post writes) are written by build to out/culture_alerts.txt,
every one of them, no cap, one line per alert:
  <room> | <name> | <kind> | <specimen or item> | collected <dd/mm> | d<n> | <source>
  kinds: "Culture not on file"          a line of out/missing_cultures.txt (source: where it was reported)
         "Culture not updated, no record after 5 d"   culture pendings of the synth open 5 or more days (cultures
                                        and rectal, nasal or MDRO screens; source: synth pending)
         "Test not updated, no record after 5 d"      the same for PCR, antigen, serology and rapid tests
  A missing_cultures line that matches no patient (or is in neither form) is still an alert: its room and name as
  written, the kind "Culture not on file, on no card: <reason>". "collected ?" and "d?" when the line has no date.
  A culture run item (culture_run_items: routed to the culture route and a pure culture alert) that names a culture
  no other line holds is listed as "Culture alert, run item" (source: run item). A "|" inside a field becomes "/".
Nothing is invented: every line is text the synthesis or out/missing_cultures.txt already holds. A "not on file" line
and a stale pending naming the same specimen and date are listed once (specimen words normalised: Blood cx = BCx,
Urine cx = UCx, Sputum cx = Spx).

out/missing_cultures.txt, one culture per line, either
  <room> <name> | <specimen> | <collection dd/mm> | <where reported>[ | <result>]   (first four fields not empty)
  or the free form "<room> <name>: <text>" (a leading "- " is allowed; the room may be left out; a closing
     "no row in ..." or "not in the Daily Cultures ..." clause is dropped: the kind already says it)
A line in neither form is "unparsed". assign() puts each parsed line on exactly one patient, or none:
  - the head's first word is a room only when it has a digit or is a census room; a room (rooms compared as
    idp9._room_eq: ICU4 = ICU4B) that holds census patients: the line's name, at least two words, must pick exactly
    one of them (the same name rule as below); a room only head matches only a room that holds exactly one patient;
  - no room, or a room that holds nobody (a room change): the name alone, and only when exactly ONE patient
    matches (all name words when the line names one or two words, at least two otherwise);
  - anything else (two candidates, room and name disagreeing) is unmatched.
"""
import datetime as dt
import hashlib
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from idp9 import _room_eq  # noqa: E402

STALE_DAYS = 5
CULT_RX = re.compile(r"\b(cx|cultures?|bcx|ucx|spx|swabs?)\b"
                     r"|\b(rectal|nasal|nose|mrsa|esbl|cre|mdro|vre|surveillance)\b[^;]{0,12}\bscreens?\b"
                     r"|\bscreens?\b[^;]{0,4}\b(mrsa|esbl|cre|mdro|vre)\b", re.I)
TEST_RX = re.compile(r"\b(pcr|ag|antigen|serology|rapid test|afb)\b", re.I)
PEND_RE = re.compile(r"^(?P<item>.+?) \((?P<date>\d{2}/\d{2})(, d\d+)?\)( -> (?P<gate>.+))?$")
NO_ROW_RX = re.compile(r"[;,.]?\s*(no row in|not in (?:the |any )?daily cultures|no record in)\b[^;]*$", re.I)
SPEC = [(r"\b(blood (cx|cultures?)|bcx|hemocultures?)\b", "bcx"), (r"\b(urine (cx|cultures?)|ucx)\b", "ucx"),
        (r"\b(sputum (cx|cultures?)|spx)\b", "spx"), (r"\bcsf\b", "csf"), (r"\bwound\b", "wound"),
        (r"\b(rectal)\b", "rectal"), (r"\b(nasal|nose)\b", "nasal"), (r"\bbal\b", "bal"), (r"\bpleural\b", "pleural")]


def clean(t):
    """One line, no em or en dash, no WhatsApp markup (_ * ~ backtick), no trailing full stop."""
    t = (t or "").replace("\u2014", ",").replace("\u2013", ",")
    t = re.sub(r"[_*~`]", "", t)
    return re.sub(r"\s+", " ", t).strip().rstrip(" .;,")


def norm_line(t):
    return re.sub(r"\s+", " ", re.sub(r"^\s*[-*•]\s*", "", t or "")).strip()


def line_id(t):
    return hashlib.sha1(norm_line(t).encode("utf-8")).hexdigest()[:12]


def toks(name):
    return {t for t in re.sub(r"[^a-z ]+", " ", (name or "").lower()).split() if len(t) >= 3}


def spec_key(s):
    low = (s or "").lower()
    for rx, k in SPEC:
        if re.search(rx, low):
            return k
    w = low.split()
    return w[0] if w else ""


TEST_WORDS = re.compile(r"\b(pcr|serology|antigen|rapid test|swabs?|stool|tip|screens?|afb)\b", re.I)


def spec_words(s):
    """Every normalised specimen or test word of a text (Blood cx and BCx both give bcx; PCR, serology, swab ...)."""
    low = (s or "").lower()
    out = {k for rx, k in SPEC if re.search(rx, low)}
    return out | {m.group(1).rstrip("s") for m in TEST_WORDS.finditer(low)}


def _is_room(tok, patients=()):
    """A head's first word is a room only when it holds a digit or is a census room (idp9._room_eq): "JUAN Perez"
    is a name, "ER Juan Perez" a room when ER is a census room."""
    return bool(tok) and (bool(re.search(r"\d", tok)) or any(_room_eq(tok, p.get("room")) for p in patients))


def load_missing(path):
    """(entries, unparsed). entries: {line, head, text} (assign() adds room and name); unparsed: the raw lines in neither form."""
    out, bad = [], []
    if not path or not os.path.exists(path):
        return out, bad
    for raw in open(path, encoding="utf-8", errors="ignore").read().splitlines():
        ln = norm_line(raw)
        if not ln:
            continue
        if "|" in ln:
            f = [x.strip() for x in ln.split("|")]
            if len(f) < 4 or not all(f[:4]):
                bad.append(ln); continue
            head = f[0]
            src = f[3] + (", " + ", ".join(x for x in f[4:] if x) if any(f[4:]) else "")
            text = "%s %s (reported in %s)" % (f[1], f[2], src)
            what, date, where = f[1], f[2], "reported in " + src
        elif ":" in ln:
            head, text = ln.split(":", 1)
            text = NO_ROW_RX.sub("", text.strip())
            if not head.strip() or not clean(text):
                bad.append(ln); continue
            dm = re.search(r"\b(\d{2}/\d{2})\b", text)
            what, date, where = clean(text), dm.group(1) if dm else "", "out/missing_cultures.txt"
        else:
            bad.append(ln); continue
        out.append({"line": ln, "head": head.strip(), "text": clean(text), "what": clean(what), "date": clean(date),
                    "where": where if where == "out/missing_cultures.txt" else clean(where)})
    return out, bad


def _name_hits(name, pats):
    lt = toks(name)
    if not lt:
        return []
    need = len(lt) if len(lt) <= 2 else 2
    return [p for p in pats if len(lt & toks(p.get("name"))) >= need]


def assign(patients, entries):
    """({pid: [entry]}, [(line, reason)]): each parsed line on exactly one card, or unmatched with the reason."""
    by, un = {}, []
    for m in entries:
        w = m["head"].split()
        m["room"] = w[0] if w and _is_room(w[0], patients) else ""
        m["name"] = " ".join(w[1:] if m["room"] else w)
        pid, why = None, ""
        in_room = [p for p in patients if m["room"] and _room_eq(m["room"], p.get("room"))]
        if in_room:
            if not toks(m["name"]):
                if len(in_room) == 1:
                    pid = in_room[0]["pid"]
                else:
                    why = "room %s holds %d patients and the line names none" % (m["room"], len(in_room))
            elif len(toks(m["name"])) < 2:
                why = "a room and one name word: two name words needed"
            else:
                hits = _name_hits(m["name"], in_room)
                if len(hits) == 1:
                    pid = hits[0]["pid"]
                else:
                    why = ("the name matches no patient in room %s" % m["room"]) if not hits else \
                          ("the name matches %d patients in room %s" % (len(hits), m["room"]))
        else:
            hits = _name_hits(m["name"], patients)
            if len(hits) == 1:
                pid = hits[0]["pid"]
            else:
                why = "no card for this name" if not hits else "the name matches %d patients" % len(hits)
        if pid:
            by.setdefault(pid, []).append(m)
        else:
            un.append((m["line"], why))
    return by, un


def _age(ddmm_s, today):
    t = dt.date.fromisoformat(today)
    m = re.match(r"^(\d{2})/(\d{2})$", ddmm_s)
    if not m:
        return None
    for y in range(t.year, t.year - 5, -1):   # 29/02 falls back to the last leap year
        try:
            d = dt.date(y, int(m.group(2)), int(m.group(1)))
        except ValueError:
            continue
        if d <= t:
            return (t - d).days
    return None


def stale(e, today, said=()):
    """Pendings open STALE_DAYS or more days: (cultures, tests), each [(item, dd/mm, age)], minus those a not on file
    line names (same normalised specimen and date)."""
    cu, te = [], []
    done = [(spec_key(s), s) for s in said]
    for p in e.get("pendings") or []:
        m = PEND_RE.match(p)
        if not m:
            continue
        item = m.group("item")
        kind = cu if CULT_RX.search(item) else te if TEST_RX.search(item) else None
        if kind is None:
            continue
        age = _age(m.group("date"), today)
        if age is None or age < STALE_DAYS:
            continue
        k = spec_key(item)
        if any(k == k2 and m.group("date") in s for k2, s in done):
            continue
        kind.append((clean(item), m.group("date"), age))
    return cu, te


def stale_cultures(e, today, said=()):
    return stale(e, today, said)[0]


def under_our_care(c):
    """UC tag on the census row: the recs are ours to apply, so no "rec not applied" line (Chris, 30.11.2026)."""
    return any(str(t).lower().startswith("uc") for t in (c or {}).get("tags") or [])


def clinical_flags(e, c=None):
    na = {} if under_our_care(c) else (e.get("not_applied") or {})
    L = ["!! ID rec not applied, %s: %s" % (clean(d), clean(why)) for d, why in na.items()]
    L += ["!! Conflict: " + clean(x) for x in e.get("conflicts") or []]
    return L


def flags(c, e):
    """Every "!!" line of one card, in order: not applied, conflicts (no culture line since 07.12.2026)."""
    return clinical_flags(e, c)


def _alert(room, name, kind, what, date, today, source):
    """One alert line, always 7 fields: a "|" inside a field (a missing_cultures line with too few fields, a run
    item) becomes "/"."""
    age = _age(date, today) if date else None
    f = [clean(room) or "?", clean(name) or "?", kind, clean(what), "collected %s" % (date or "?"),
         "d%d" % age if age is not None else "d?", source]   # source: cleaned where read, or a file name
    return " | ".join(x.replace("|", "/") for x in f)


RUN_ITEM_FILES = ("run_items_prep.txt", "run_items_build.txt", "run_items.txt")   # the files post merges for recon


def culture_run_items(out_dir):
    """The run items of out_dir that recon routes to the culture route and that are pure culture alerts
    (recon.pure_culture_alert), tag dropped, in file order."""
    import recon
    res = []
    for f in RUN_ITEM_FILES:
        p = os.path.join(out_dir, f)
        if not os.path.exists(p):
            continue
        for l in open(p, encoding="utf-8", errors="ignore").read().splitlines():
            t = re.sub(r"^\s*[-*\u2022]\s*", "", l).strip()
            if not t:
                continue
            route, t = recon.run_item_route(t)
            if route == "culture" and recon.pure_culture_alert(t):
                res.append(t)
    return res


def run_item_alerts(patients, items, said, today):
    """An alert line per culture run item that names a culture no alert in `said` holds yet (no line there with
    one of its dates and one of its specimen words), so it reaches the Digest too. Room and name: the one census
    patient the item names (all of the name's words, or two of them), else "?"."""
    out = []
    for t in items:
        dates, words = re.findall(r"\b\d{2}/\d{2}\b", t), spec_words(t)
        if any((not dates or any(d in a for d in dates)) and (not words or words & spec_words(a)) for a in said):
            continue
        who = [p for p in patients if toks(p.get("name")) and len(toks(p.get("name")) & toks(t)) >= min(2, len(toks(p.get("name"))))]
        room, name = (who[0].get("room", ""), who[0].get("name", "")) if len(who) == 1 else ("", "")
        out.append(_alert(room, name, "Culture alert, run item", t, dates[0] if dates else "", today, "run item"))
    return out


def alerts(c, e, today, mine):
    """Every culture alert of one patient (no cap): not on file (mine: the entries assign() put on this patient), then
    cultures and tests not updated."""
    room, name = c.get("room", ""), c.get("name", "")
    L = [_alert(room, name, "Culture not on file", m.get("what") or m["text"], m.get("date", ""), today, m.get("where", ""))
         for m in mine or [] if m["text"]]
    cu, te = stale(e, today, [m["text"] for m in mine or []])
    L += [_alert(room, name, "Culture not updated, no record after %d d" % STALE_DAYS, i, d, today, "synth pending") for i, d, _ in cu]
    L += [_alert(room, name, "Test not updated, no record after %d d" % STALE_DAYS, i, d, today, "synth pending") for i, d, _ in te]
    return L


def card_set(patients, synth_of, today, missing_path, items=None):
    """Everything both cards and the culture alerts need, computed once: {"cards": {pid: {room, name, flags}},
    "alerts": [culture alert lines, census order, then the lines on no patient, then culture run items no other line
    names], "unmatched": [[line, reason]], "unparsed": [line], "missing_sha": sha1 of out/missing_cultures.txt,
    "items_sha": sha1 of the culture run items read (culture_run_items)}."""
    entries, bad = load_missing(missing_path)
    by, un = assign(patients, entries)
    out = {"cards": {}, "alerts": [], "unmatched": [list(x) for x in un], "unparsed": bad}
    for c in patients:
        e = synth_of(c["pid"]) or {}
        out["cards"][c["pid"]] = {"room": c.get("room", ""), "name": c.get("name", ""), "flags": flags(c, e)}
        out["alerts"] += alerts(c, e, today, by.get(c["pid"], []))
    ent = {m["line"]: m for m in entries}
    for line, why in un:
        m = ent[line]
        out["alerts"].append(_alert(m.get("room", ""), m.get("name", ""), "Culture not on file, on no card: " + why,
                                    m.get("what") or m["text"], m.get("date", ""), today, m.get("where", "")))
    for line in bad:
        out["alerts"].append(_alert("", "", "Culture not on file, line not read (neither form)", line, "", today,
                                    "out/missing_cultures.txt"))
    out["alerts"] += run_item_alerts(patients, items or [], out["alerts"], today)
    out["items_sha"] = hashlib.sha1("\n".join(items or []).encode("utf-8")).hexdigest()
    raw = open(missing_path, "rb").read() if missing_path and os.path.exists(missing_path) else b""
    out["missing_sha"] = hashlib.sha1(raw).hexdigest()
    return out
