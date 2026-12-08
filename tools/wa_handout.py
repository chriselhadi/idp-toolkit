#!/usr/bin/env python3
"""WhatsApp Handout: wa_handout.py <id_list_email.txt> <census.json> <synth.py> <out wa_handout.txt> <dd.mm.yyyy>
[<missing_cultures.txt>]. Under each patient the synth's WA lines (4 to 6), then the card's "!!" lines (29.11.2026:
not applied, conflicts; no culture or test line since 07.12.2026, those are in out/culture_alerts.txt). They are taken from out/cards_rendered.json,
written by render_wa.py for the Recap the same day, so both cards carry the same lines for the same patient whatever
census file each reads; without it (or for a patient it lacks) cards.card_set computes them here from the
missing_cultures file (6th argument, else out/missing_cultures.txt next to the output).

Card format (Chris 08.12.2026), applied by the toolkit to the synth's WA lines, WhatsApp Handout only (the Recap is
unchanged):
  - the active issues are numbered "1. ", "1.x" or "1) " (the synth writes them; a card without a numbered line gets
    a WA WARN, never an error);
  - "On: " lists every antimicrobial course of the synth (issues' abx and abx_other) in start order (an unknown start
    last), "<Drug>[ route if not IV] <freq> <date segments>", "; "-joined; a course whose LAST date segment has an end
    date before today is struck through, "~<course>~" (its end date is part of the dates shown). The end date is read
    against its own segment start (the next year when it falls before the start: 28/12-02/01), so an end any distance
    ahead is running; every other course, an open or restarted one included, stays plain whatever its note says; no
    note, no dose; "On: none" when there is no course. It replaces a hand-written "On:" or "On abx:" line (any case) in
    place, which does not count toward the 6 line limit; else it goes right after the last numbered issue line (no
    numbered line: after the first WA line). "~" is only ever the strikethrough marker: an AS-only approximate date is
    shown without its "~";
  - a WA line that names a culture as a whole word (culture(s), cx, BCx, UCx, Spx, CSF, PCR, MRSA screen, MRSA nares;
    not bare blood, urine or stool, and not "cx team") and is not the first, an issue, On or Plan line gets "Micro: " in
    front; a line that already holds "Micro:" anywhere (any case) is left as is, and "Micro BCx ..." or
    "MICRO - BCx ..." becomes "Micro: BCx ..."."""
import sys, json, re, runpy, os
import datetime as _dt
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "idp", "idp"))
import cards
import datamodel
from validate_synth import ABX_RE
idl, cen, syn, outp, d = sys.argv[1:6]
MISSING_P = sys.argv[6] if len(sys.argv) > 6 else os.path.join(os.path.dirname(os.path.abspath(outp)), "missing_cultures.txt")
TODAY = _dt.date(int(d[6:10]), int(d[3:5]), int(d[0:2])).isoformat()
P = json.load(open(cen))["patients"]
_mod = runpy.run_path(syn)
WA = _mod.get("WA", {})
SYNTH = _mod.get("SYNTH", {})
_rp = os.path.join(os.path.dirname(os.path.abspath(outp)), "cards_rendered.json")
_rec = json.load(open(_rp, encoding="utf-8")) if os.path.exists(_rp) else {}
_own = cards.card_set(P, lambda pid: SYNTH.get(pid) or {}, TODAY, MISSING_P)
FLAGS = {pid: c["flags"] for pid, c in _own["cards"].items()}
if _rec.get("date") == TODAY:
    FLAGS.update({pid: c["flags"] for pid, c in (_rec.get("cards") or {}).items()})
byroom = {}
for p in P:
    byroom.setdefault(p["room"].upper(), []).append(p)
out, err, seen, warns = ["ID Handout " + d, ""], [], set(), []
BAD = [(r"[–—]", "dash"), (r"\d+(\.\d+)?\s*(mg|mcg|g|units?|iu)\b", "dose"), (r"[_~`]", "WhatsApp markup"),
       (r"\*", "asterisk"), (r"\((ID email|Floors doc|ICU doc|GS doc|AS list|app edit|updates email|handoff)[^)]*\)", "source tag"),
       (r"\bper ID\b", "'per ID' (Chris is the ID fellow: write the plan as ours)"),
       (r"\d{1,2}/\d{1,2}\s+to\s+\d{1,2}/\d{1,2}", "' to ' between dates (use a hyphen: 14/10-19/10)")]


CULT = re.compile(r"\b(?:cultures?|cx|bcx|ucx|spx|csf|pcr|mrsa\s+(?:screen|nares))\b", re.I)   # whole words; not bare blood, urine, stool
CX_TEAM = re.compile(r"\bcx\s+team\b", re.I)
ON_LINE = re.compile(r"^\s*on\s*(?:abx)?\s*:", re.I)        # a hand-written On: / On abx: line (replaced)
MICRO = re.compile(r"^\s*micro\b\s*(:|-)?\s*", re.I)    # "Micro:", "Micro BCx", "MICRO - BCx"
MICRO_ANY = re.compile(r"\bmicro\s*:", re.I)
ISSUE = re.compile(r"^\d+(?:\)|\.(?!\d))")                  # "1. x", "1.x", "1) x"; not "2.5 L"
SEG = re.compile(r"^(x1 )?~?(\d{1,2}/\d{1,2}|\?)(-)?(?:~?(\d{1,2}/\d{1,2}))?$")


def course_text(m, ab):
    """Drug, route unless IV, frequency (not '?' and not x1 before an x1 segment), segments as written without the
    AS-only '~' (an approximate date is shown as written, without its marker: '~' is the strikethrough); no note."""
    if not m:
        return re.sub(r"\s*\([^()]*\)\s*$", "", ab).replace("~", "").strip()
    route, fr, segs = m.group("route") or "", m.group("freq"), m.group("segs").replace("~", "")
    parts = [m.group("drug")] + ([route] if route not in ("", "IV") else [])
    if fr != "?" and not (fr == "x1" and segs.startswith("x1 ")):
        parts.append(fr)
    return " ".join(parts + [segs])


def course_dates(m, ref):
    """(start, end of the last segment or None while it is open) from the ABX_RE match, as dates; None when unknown.
    A start is read against today (datamodel.parse_day: a past date); an end against its OWN segment start: the same
    year, or the next one when it falls before the start (28/12-02/01), so an end any distance ahead stays ahead."""
    if not m:
        return None, None
    segs = m.group("segs").split(", ")
    f, l = SEG.match(segs[0]), SEG.match(segs[-1])
    start = datamodel.parse_day(f.group(2), ref)[0] if f and f.group(2) != "?" else None
    end = None
    if l and l.group(2) != "?":
        if l.group(1) or not l.group(3):          # x1 dd/mm, or a bare date: one administration
            end = datamodel.parse_day(l.group(2), ref)[0]
        elif l.group(4):                           # dd/mm-dd/mm: the end against this segment's own start
            s0 = datamodel.parse_day(l.group(2), ref)[0]
            end = _after(s0, l.group(4)) if s0 else None
    return start, end


def _after(start, ddmm):
    """dd/mm as the first such date on or after start (the same year, else the next)."""
    dd, mm = (int(x) for x in ddmm.split("/"))
    for y in (start.year, start.year + 1):
        try:
            d = _dt.date(y, mm, dd)
        except ValueError:
            continue
        if d >= start:
            return d
    return None


def on_line(e, today_iso):
    """The 'On:' line of one synth entry: every course in start order (an unknown start last); a course whose last
    date segment ended before today is struck through, "~...~"; every other course stays plain."""
    ref = _dt.date.fromisoformat(today_iso)
    lines = [ab for iss in e.get("issues") or [] for ab in iss.get("abx") or []] + list(e.get("abx_other") or [])
    rows = []
    for k, ab in enumerate(lines):
        m = ABX_RE.match(ab)
        start, end = course_dates(m, ref)
        txt = course_text(m, ab)
        rows.append((start.isoformat() if start else "9999", k, "~%s~" % txt if end and end < ref else txt))
    rows.sort()
    return "On: " + ("; ".join(t for _a, _k, t in rows) if rows else "none")


def card_body(body, e, today_iso):
    """The WA lines with the card format: a rendered 'On:' line, 'Micro: ' on culture lines; and a warning when no
    issue line is numbered."""
    out, warn = [], []
    for i, b in enumerate(body):
        if ON_LINE.match(b):
            continue                                  # replaced by the rendered line below
        mm = MICRO.match(b)
        if MICRO_ANY.search(b) and not (mm and mm.group(1) == "-"):
            pass                                      # already carries "Micro:" somewhere: never doubled
        elif mm:                                      # "Micro BCx ...", "MICRO - BCx ..." -> "Micro: BCx ..."
            b = "Micro: " + b[mm.end():]
        elif i > 0 and not ISSUE.match(b) and not b.lower().startswith("plan:") and CULT.search(CX_TEAM.sub(" ", b)):
            b = "Micro: " + b
        out.append(b)
    on = on_line(e, today_iso)
    pos = next((j for j, b in enumerate(body) if ON_LINE.match(b)), None)
    if pos is not None:
        pos = sum(1 for b in body[:pos] if not ON_LINE.match(b))
    else:
        nums = [j for j, b in enumerate(out) if ISSUE.match(b)]
        pos = nums[-1] + 1 if nums else min(1, len(out))
    out.insert(pos, on)
    if body and not any(ISSUE.match(b) for b in body):
        warn.append("no numbered issue line (write the active issues as '1. ...')")
    return out, warn


def toks(s):
    s = re.sub(r"\([^)]*\)|\*", " ", s).lower()
    return {t for t in re.findall(r"[a-z]{2,}", s)}


def room_of(s):
    return s.strip("*").split()[0].strip("*").upper()


# Several census patients in one room (two ICU6D lines): pair the room's list lines and patients by name, best pairs
# first, over the whole list, so each line gets its own patient whatever the order of the lines.
LINES = [ln.strip() for ln in open(idl, encoding="utf-8").read().splitlines()]
PAIRED, _taken = {}, set()
_byroom_lines = {}
for i, s in enumerate(LINES):
    if s and not (s.endswith(":") and not s.startswith("*")) and len(byroom.get(room_of(s), [])) > 1:
        _byroom_lines.setdefault(room_of(s), []).append(i)
for room, idx in _byroom_lines.items():
    pairs = []
    for i in idx:
        lt = toks(" ".join(LINES[i].strip("*").split()[1:]))
        for p in byroom[room]:
            pairs.append((len(lt & toks(p["name"])) / max(1, len(lt | toks(p["name"]))), -i, p["pid"]))
    for _, ni, pid in sorted(pairs, reverse=True):
        if -ni not in PAIRED and pid not in _taken:
            PAIRED[-ni] = pid; _taken.add(pid)


def pick(i, s):
    if i in PAIRED:
        return PAIRED[i]
    cand = [p for p in byroom.get(room_of(s), []) if p["pid"] not in seen]
    return cand[0]["pid"] if cand else None


for i, s in enumerate(LINES):
    if not s: continue
    if s.endswith(":") and not s.startswith("*"):
        if out[-1] != "": out.append("")
        out += [s]; continue
    pid = pick(i, s)
    if not pid: err.append("no census pid for: " + s); continue
    seen.add(pid); body = WA.get(pid)
    if not body: err.append(pid + ": no WA entry"); body = []
    n_body = sum(1 for b in body if not ON_LINE.match(b))   # a hand-written On: line is replaced, it does not count
    if n_body > 6: err.append(pid + ": %d lines, max 6 under the header" % n_body)
    for b in body:
        for rx, what in BAD:
            if re.search(rx, b, re.I): err.append("%s: %s in: %s" % (pid, what, b))
    fl = FLAGS.get(pid, [])
    for b in fl:   # "!!" lines name both sources by design: dash, dose and markup rules only
        for rx, what in BAD[:4]:
            if re.search(rx, b, re.I): err.append("%s: %s in: %s" % (pid, what, b))
    body, w = card_body(body, SYNTH.get(pid) or {}, TODAY)   # Chris 08.12.2026: On:, Micro:, numbered issues
    warns += ["%s: %s" % (pid, x) for x in w]
    on = next(b for b in body if b.startswith("On: "))
    bare = re.sub(r"~([^~\s][^~]*[^~\s]|[^~\s])~", r"\1", on)   # only the paired strike tildes come out
    for rx, what in BAD:   # the full rule on the rendered On: line (an unpaired ~, _, `, * still an error)
        if re.search(rx, bare, re.I): err.append("%s: %s in: %s" % (pid, what, on))
    out += [s] + body + fl + [""]
for p in P:
    if p["pid"] not in seen: err.append(p["pid"] + " on census but not in the ID list")
for k in WA:
    if k not in seen: err.append(k + ": WA entry for a patient not on the list")
txt = re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip() + "\n"
open(outp, "w", encoding="utf-8").write(txt)
print("\n".join("WA ERROR " + e for e in err) if err else "WA OK: %d patients, %d lines" % (len(seen), txt.count("\n")))
for w in warns:   # after the verdict line: a warning never blocks the send
    print("WA WARN " + w)
