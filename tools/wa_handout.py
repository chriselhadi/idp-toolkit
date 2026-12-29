#!/usr/bin/env python3
"""WhatsApp Handout: wa_handout.py <id_list_email.txt> <census.json> <synth.py> <out wa_handout.txt> <dd.mm.yyyy>
[<missing_cultures.txt>]. Under each patient the synth's WA lines (4 to 6), then the card's "!!" lines (29.11.2026:
not applied, conflicts; no culture or test line since 07.12.2026, those are in out/culture_alerts.txt). They are taken from out/cards_rendered.json,
written by render_wa.py for the Recap the same day, so both cards carry the same lines for the same patient whatever
census file each reads; without it (or for a patient it lacks) cards.card_set computes them here from the
missing_cultures file (6th argument, else out/missing_cultures.txt next to the output).

Card format (Chris 08.12.2026), applied by the toolkit to the synth's WA lines, WhatsApp Handout only (the Recap is
unchanged):
  Zero loss (Chris): no synth line is ever dropped, and a hand-written line passes through as written; an antibiotic
  may appear twice, on On: and in a drug story line the synth wrote.
  - the active issues are numbered "1. ", "1.x", "1) " or "1- " (the synth writes them). With no numbered line the
    second WA line is taken as the infection line (no Micro: on it, On: after it, before a Plan: line), and ONE WA
    WARN names every such card (never an error);
  - "On: " is the antibiotics line: antimicrobial courses of the synth in start order (the earliest segment start; an
    unknown start last), "<Drug>[ route if not IV] <freq> <date segments>", "; "-joined, the same course twice on one
    line shown once. A course is struck through, "~<course>~", when every segment is closed (in any order) and the
    latest end is before today. Starts are read with segdates.seg_start, ends with segdates.seg_end; a segment may
    carry a "[route ]freq " change prefix (PR 56); an end or start that cannot be read, or a course outside the abx
    grammar, gets a WA WARN and is never struck. A drug never started or off with no date reads "<Drug> OFF".
    No note, no dose. "~" is only ever the strikethrough marker.
    Placement (Chris 14.12.2026, each issue carries its own antibiotics; third review of PR 68: the writer declares
    the mapping): each numbered WA issue line ends with a tag {iK}, K the 1-based index of the synth issue it
    describes; the tag is never printed (every tag is taken out of every line; one off a numbered line gets a WA WARN).
    A card is mapped (idp/idp/wa_align.plan) only when every numbered line carries exactly one tag, the tags are
    unique, each K is within the synth issue count, and every issue with a course is tagged. On a mapped card, in the
    writer's line order, each numbered line whose tagged issue has courses gets that issue's own On: line right under
    it (a course listed under two issues is shown under each), and the courses of no issue (abx_other, less any already
    shown under an issue) get one "Also on: " line after the last numbered line and its own On: line. A line whose
    issue has no course gets no On: line. No position or word logic ever decides where a drug goes. Every other
    numbered card keeps the single line of every course right after the last numbered line, labelled "On: " only on a
    card of one numbered line, one synth issue and no abx_other (so "On:" under a numbered line always means that
    issue's own courses), else "All abx: ", with one aggregated WA WARN "single On: line on N card(s) (<pid>: line 2
    untagged; <pid>: line 2 has a malformed tag; <pid>: duplicate tag i1; ...)"; a one-line, one-issue card is quiet only
    when its line is plainly untagged. Tag-like text a valid tag did not take ('{i1', '{i-1}', '{i}', a tag of more than 3
    digits; an i followed by a letter is free text) printed on any line (header, card, '!!') is a WA ERROR, any other
    brace a WA WARN. The dash, dose and markup rules run on every printed line (after the tags are
    taken out). "On: none" when the card has no course at all. When the last numbered line's issue has no course, the
    "Also on:" line sits directly under that line (accepted: its label says it is not that issue's).
    Without a numbered line, see the infection line above;
  - a hand-written line starting "On:", "On abx" (with or without a colon), "Also on:", "All abx:", "Abx:",
    "Antibiotics:" or "Support:"
    passes through exactly as written, in place: no splitting, no stripping, no duplicate removal, no moving. The one
    change: an "On:" line whose whole text is support words (NE, levophed, norepinephrine, vaso, vasopressin,
    epinephrine, HFNC, NC, NIV, BiPAP, CPAP, vent, intubated, O2 ..., with numbers, litres, percent, "since" and
    dates; never a bare "levo") gets the label "Support:" instead, every other character the same. A WA WARN names
    the card when a hand-written antibiotics line stands next to a rendered On: line, when an issue's own On: line goes
    right above a hand-written antibiotics line written under that issue (both kept), when a hand-written line mixes
    antibiotic and support words, when two Support: lines result, and when an On: line is relabelled.
    Hand-written lines count toward the 6 line limit as the lines they are;
  - a WA line that names a culture as a whole word (culture(s), cx, BCx, UCx, Spx, CSF, PCR, MRSA, MRSA screen or
    nares, a rectal, nasal or MDRO screen or swab; not bare blood, urine or stool, and not "cx team") and is not the
    first, an issue, On, Support or Plan line gets "Micro: " in front; a line that already holds "Micro:" or
    "Microbiology:" anywhere is left as is, and "Micro BCx ...", "MICRO - BCx ..." or "Micro-BCx ..." becomes
    "Micro: BCx ..." (without a colon only before a culture or specimen word or a date)."""
import sys, json, re, runpy, os
import datetime as _dt
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "idp", "idp"))
import cards
import wa_align   # do the numbered issue lines line up with the synth issues (PR 68 review, 14.12.2026)
from segdates import seg_start, seg_end   # course segment dates (PR 55): the start against today, the end against its start
from validate_synth import ABX_RE, OFF
from coverage_gate import DRUGS as _GATE_DRUGS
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
def room_key(r):
    """A room as the ID list writes it: a room not known (None, '', '?') is UNKNOWN (id_list.py, 12.12.2026)."""
    r = str(r or "").strip().upper()
    return "UNKNOWN" if r.strip("?") == "" else r


byroom = {}
for p in P:
    byroom.setdefault(room_key(p.get("room")), []).append(p)
out, err, seen, warns, agg = ["ID Handout " + d, ""], [], set(), [], {}
BAD = [(r"[–—]", "dash"), (r"\d+(\.\d+)?\s*(mg|mcg|g|units?|iu)\b", "dose"), (r"[_~`]", "WhatsApp markup"),
       (r"\*", "asterisk"), (r"\((ID email|Floors doc|ICU doc|GS doc|AS list|app edit|updates email|handoff)[^)]*\)", "source tag"),
       (r"\bper ID\b", "'per ID' (Chris is the ID fellow: write the plan as ours)"),
       (r"\d{1,2}/\d{1,2}\s+to\s+\d{1,2}/\d{1,2}", "' to ' between dates (use a hyphen: 14/10-19/10)")]


CULT_WORDS = r"(?:cultures?|cx|bcx|ucx|spx|csf|pcr|mrsa(?:\s+(?:screen|nares))?|(?:rectal|nasal|nares|mdro)\s+(?:screen|swab)s?)"
CULT = re.compile(r"\b%s\b" % CULT_WORDS, re.I)   # whole words; not bare blood, urine, stool
CX_TEAM = re.compile(r"\bcx\s+team\b", re.I)
# a hand-written On:, On abx:, Abx: or Antibiotics: line (classified, on_kind)
# a hand-written antibiotics line (On:, On abx with or without a colon, Abx:, Antibiotics:): passed through as written
ON_LINE = re.compile(r"^\s*(?:on\s*abx\b\s*:?|on\s*:|also\s+on\s*:|all\s+abx\s*:|abx\s*:|antibiotics\s*:)", re.I)
ON_COLON = re.compile(r"^(\s*)(on)(\s*:)", re.I)       # the plain "On:" label, the only one swapped for "Support:"
SUPPORT_LINE = re.compile(r"^\s*support\s*:", re.I)        # the pressor / oxygen support line (Chris 10.12.2026), kept
# "Micro:", "Micro BCx", "MICRO - BCx", "Microbiology: BCx", "Micro-BCx"; not "micro-organism", "Micro organism grew",
# "Microbiology team to call back", "Micro- organism" or a bare "Micro" (without a colon, only before a culture or
# specimen word or a date: "Micro wound swab 07/12", "Micro 06/12 BCx", "MICRO - BCx")
MICRO_NEXT = r"(?:%s|swabs?|blood|urine|sputum|wound|stool|bal|tip|fluid|tissue|ett|tracheal|nasal|rectal|\d{1,2}/\d{1,2})" % CULT_WORDS
MICRO = re.compile(r"^\s*micro(?:\s*:\s*|\s*-\s*(?=%s\b)|\s+(?=%s\b))(?=\S)" % (MICRO_NEXT, MICRO_NEXT), re.I)
MICRO_ANY = re.compile(r"\bmicro(?:biology)?\s*:", re.I)   # "Microbiology:" is a label already: kept as written
ISSUE = re.compile(r"^\d+(?:\)|\.(?!\d)|-(?!\d))")         # "1. x", "1.x", "1) x", "1- x"; not "2.5 L", "2-3 d"
# a segment, with the optional "[route ]freq " of a change segment (PR 56: "Cipro IV q12h 01/12-04/12, PO BID 04/12-06/12")
SEG = re.compile(r"^(?:[A-Za-z?][A-Za-z0-9/?]* ){0,2}?(x1 )?~?(\d{1,2}/\d{1,2}|\?)(-)?(?:~?(\d{1,2}/\d{1,2}))?$")
# support words (Chris 10.12.2026): a hand-written "On:" line made of these alone (and numbers, units, "since") gets the
# label "Support:" instead; a bare "levo" is never one (Levo the levofloxacin)
SUPPORT_TOK = re.compile(r"^(?:ne|levophed|norepinephrine|norepi|noradrenaline|noradr|vaso|vasopressin|epinephrine|epi|"
                         r"adrenaline|dobutamine|dobut|dopamine|milrinone|pressors?|hfnc|nc|niv|bipap|cpap|vent|ventilator|"
                         r"ventilated|intubated|o2|fio2|peep|nrb|ra)$", re.I)
SUPPORT_FILL = re.compile(r"^(?:\d+(?:[.,]\d+)?(?:/\d+)?|l|lpm|l/min|min|since|at|on|room|air|mask|face|venturi|\d+l)$", re.I)
ABX_WORD = re.compile(r"\b(?:abx|antibiotics?|antimicrobials?|antifungals?|antivirals?)\b", re.I)
ABX_STEMS = tuple(x for x in _GATE_DRUGS if x != "levo")   # antimicrobial name stems; Levo only as a course name


def course_text(m, ab):
    """Drug, route unless IV, frequency (not '?' and not x1 before an x1 segment), segments as written without the
    AS-only '~' (an approximate date is shown as written, without its marker: '~' is the strikethrough); no note."""
    if not m:
        return re.sub(r"\s*\([^()]*\)\s*$", "", ab).replace("~", "").strip()
    route, fr, segs = m.group("route") or "", m.group("freq"), m.group("segs").replace("~", "")
    parts = [m.group("drug")] + ([route] if route not in ("", "IV") else [])
    if fr != "?" and segs != OFF and not (fr == "x1" and segs.startswith("x1 ")):
        parts.append(fr)
    return " ".join(parts + [segs])


UNKNOWN = "unknown"


def course_dates(m, ref):
    """(earliest start or None, end) from the ABX_RE match. end is None while any segment is open (segments in any
    order: an open one anywhere means running), the latest end of the closed segments otherwise, or UNKNOWN when a
    closed segment's end cannot be read (29/02 in a year without it, an end before its start beyond a new year
    crossing): such a course is never struck. A start is read against today (segdates.seg_start: at most 7 days ahead,
    a start 11 months ago is in the past); an end against its OWN segment start (segdates.seg_end)."""
    if not m or m.group("segs") == OFF:   # never started or off: "OFF" says so, no date, no strike
        return None, None
    starts, ends, unknown, is_open = [], [], False, False
    for seg in m.group("segs").split(", "):
        g = SEG.match(seg)
        if not g or g.group(2) == "?":
            if g and g.group(3) and not g.group(4):
                is_open = True                                         # "?-": open
            elif g and g.group(3) and seg_start(g.group(4), ref):
                ends.append(seg_start(g.group(4), ref))                # "?-dd/mm": stopped, start not known
            else:
                unknown = True
            continue
        s0 = seg_start(g.group(2), ref)
        if s0:
            starts.append(s0)
        if g.group(3) and not g.group(4) and not g.group(1):           # dd/mm-: open
            is_open = True
            continue
        if g.group(1) or not g.group(3):                               # x1 dd/mm, or a bare date: one administration
            e = s0
        else:                                                          # dd/mm-dd/mm: the end against its own start
            e = seg_end(g.group(4), s0) if s0 else None
        if e:
            ends.append(e)
        else:
            unknown = True
    start = min(starts) if starts else None
    if is_open:
        return start, None
    if unknown or not ends:
        return start, UNKNOWN
    return start, max(ends)


def on_line(e, today_iso, warn=None, lines=None):
    """The 'On:' line of one synth entry: every course in start order (an unknown start last); a course whose last
    date segment ended before today is struck through, "~...~"; every other course stays plain. A course whose end
    cannot be read stays plain and adds a warning to warn. `lines`: only these abx lines (one issue's own courses, or
    the courses of no issue) instead of all of the entry's."""
    ref = _dt.date.fromisoformat(today_iso)
    if lines is None:
        lines = all_courses(e)
    rows, shown = [], set()
    for k, ab in enumerate(lines):
        m = ABX_RE.match(ab)
        start, end = course_dates(m, ref)
        txt = course_text(m, ab)
        if warn is not None and not m:
            warn.append("course not in the abx grammar, shown as written (check it): " + ab)
        elif warn is not None and any(g and g.group(2) != "?" and seg_start(g.group(2), ref) is None
                                      for g in (SEG.match(x) for x in m.group("segs").split(", "))):
            warn.append("course start date not readable (check the dates): " + ab)
        if txt in shown:
            continue                                      # the same course twice in the synth: shown once
        shown.add(txt)
        if end == UNKNOWN:
            if warn is not None:
                warn.append("course end date not readable, shown plain (check the dates): " + ab)
            end = None
        # closed the day it starts, today, and no single dose: never started (28.12.2026)
        never = start == end == ref and not re.search(r"\bx1 ", m.group("segs"))
        rows.append((start.isoformat() if start else "9999", k, "~%s~" % txt if end and (end < ref or never) else txt))
    rows.sort()
    return "On: " + ("; ".join(t for _a, _k, t in rows) if rows else "none")


def all_courses(e):
    """Every abx line of a synth entry: the issues' abx lines, then abx_other."""
    return [ab for iss in e.get("issues") or [] for ab in iss.get("abx") or []] + list(e.get("abx_other") or [])


def shown_texts(lines):
    """The course texts (as the On: line writes them, before strikethrough) of abx lines."""
    return {course_text(ABX_RE.match(ab), ab) for ab in lines}


def issue_on_lines(e, today_iso, texts):
    """Chris 14.12.2026: each numbered issue carries its own antibiotics; third review of PR 68: by the writer's tags.
    texts: the numbered WA lines as written (tags kept), in card order. Returns (split, reason, label) from
    wa_align.plan. split is ([the On: line under each numbered line: the courses of the synth issue its {iK} tag names,
    or None when that issue has none], the "Also on: " line of the courses of no issue (abx_other, less any already
    shown under an issue), or None) on a mapped card; else None, and the card keeps the single line of every course
    labelled `label` ("On: " only on one numbered line for one synth issue and no abx_other; else "All abx: "), with
    reason for the aggregated WARN. No course at all: (None, None, "On: "). A course listed under two issues is shown
    under each."""
    issues = [i for i in e.get("issues") or [] if isinstance(i, dict)]
    if not all_courses(e):
        return None, None, "On: "
    mapping, label, why = wa_align.plan(issues, bool(e.get("abx_other")), texts)
    if mapping is None:
        return None, why, label
    per = [on_line(e, today_iso, lines=list(issues[k].get("abx") or [])) if issues[k].get("abx") else None for k in mapping]
    have = shown_texts([ab for iss in issues for ab in iss.get("abx") or []])
    other = [ab for ab in e.get("abx_other") or [] if course_text(ABX_RE.match(ab), ab) not in have]
    return (per, ("Also on: " + on_line(e, today_iso, lines=other)[4:]) if other else None), None, "On: "


def drug_words(e):
    """The patient's antimicrobial drug names (lower case) from the synth courses."""
    out = set()
    for ab in all_courses(e):
        m = ABX_RE.match(ab)
        name = m.group("drug") if m else (ab.split() or [""])[0]
        out |= {w for w in re.split(r"[/\-]", name.lower()) if len(w) >= 3}
    return out


def _course_word(w, drugs):
    return any(w == d or w.startswith(d) or (len(w) >= 4 and d.startswith(w)) for d in drugs)


def _names_abx(x, drugs):
    """True when x names an antimicrobial: a course name of the patient or an antimicrobial stem (Levo only as a course)."""
    return bool(ABX_WORD.search(x)) or any(_course_word(w, drugs) or any(w.startswith(t) for t in ABX_STEMS)
                                           for w in re.findall(r"[a-z]{3,}", x.lower()))


def _support_words(x):
    return [w for w in re.findall(r"[A-Za-z0-9]+", x) if SUPPORT_TOK.match(w)]


def whole_support(rest):
    """True when the text after a label holds support words only (and numbers, units, "since"; dates), no drug."""
    words = re.findall(r"[A-Za-z0-9./]+", rest)
    return bool(words) and any(SUPPORT_TOK.match(w) for w in words) and all(
        SUPPORT_TOK.match(w) or SUPPORT_FILL.match(w) or re.match(r"^\d{1,2}/\d{1,2}$", w) or re.match(r"^\d+%?$", w)
        or re.match(r"^\d+(?:\.\d+)?l(?:/min)?$", w, re.I) for w in words)


def card_body(body, e, today_iso):
    """The WA lines with the card format: the rendered 'On:' line, 'Micro: ' on culture lines. A hand-written line
    starting On:, On abx, Abx:, Antibiotics: or Support: passes through exactly as written, in place (Chris's zero loss
    rule); the one change: an "On:" line whose whole text is support words gets the label "Support:" instead (a pure
    label swap). Warnings: a hand-written antibiotics line next to the rendered one, a hand-written line mixing
    antibiotic and support words, two Support: lines, an unreadable course, an issue's own On: line above a
    hand-written antibiotics line under that issue. Returns (lines,
    warnings, indices of the rendered On: lines, the line count toward the 6 line limit: every synth line once, flags)
    where flags holds "unnumbered" (no numbered issue line) and ("single", why) (a numbered card not mapped by its
    {iK} tags: wa_align.plan), for one aggregated warning each. Every {iK} tag is taken out of the printed lines."""
    out, warn, flags = [], [], set()
    drugs = drug_words(e)
    raw = list(body)                                      # as written, tags kept (texts below: the same indices as nums)
    for b in body:                                        # a tag is never printed; one off a numbered line is warned
        if wa_align.tags(b) and not ISSUE.match(wa_align.strip_tags(b)):
            warn.append("issue tag on a line that is not a numbered issue line, taken out (tag the numbered line): " + b)
    body = [wa_align.strip_tags(b) if wa_align.tags(b) else b for b in body]
    numbered = any(ISSUE.match(b) for b in body)
    on = on_line(e, today_iso, warn)
    hand = []
    for i, b in enumerate(body):
        if ON_LINE.match(b) or SUPPORT_LINE.match(b):
            m = ON_LINE.match(b)
            rest = b[m.end():] if m else SUPPORT_LINE.sub("", b, count=1)
            if m and ON_COLON.match(b) and whole_support(rest):
                b = ON_COLON.sub(lambda g: g.group(1) + "Support" + g.group(3), b, count=1)   # the label only
                warn.append("hand-written On: line of support words: labelled Support: (On: is the antibiotics line): " + body[i])
            elif m:
                hand.append(b)
            if _support_words(rest) and _names_abx(rest, drugs):
                warn.append("hand-written line mixes antibiotics and support, kept as written (split it in the synthesis): " + b)
            out.append(b)                                 # as written
            continue
        issue = ISSUE.match(b) or (not numbered and i == 1)   # nothing numbered: the second line is the infection line
        mm = MICRO.match(b)
        if MICRO_ANY.search(b) and not (mm and "-" in mm.group(0)):
            pass                                          # already carries "Micro:" somewhere: never doubled
        elif mm:                                          # "Micro BCx ...", "MICRO - BCx ..." -> "Micro: BCx ..."
            b = "Micro: " + b[mm.end():]
        elif i > 0 and not issue and not b.lower().startswith("plan:") and CULT.search(CX_TEAM.sub(" ", b)):
            b = "Micro: " + b
        out.append(b)
    if hand:
        warn.append("hand-written antibiotics line kept as written next to the rendered On: line (drop it from the "
                    "synthesis): " + " | ".join(hand))
    if sum(1 for b in out if SUPPORT_LINE.match(b)) > 1:
        warn.append("two Support: lines on the card (merge them in the synthesis)")
    nums = [j for j, b in enumerate(out) if ISSUE.match(b)]
    texts = [raw[j] for j in nums]                        # the numbered lines as written, one per printed numbered line
    split, why, label = issue_on_lines(e, today_iso, texts) if nums else (None, None, "On: ")   # unnumbered: as before
    if nums and on != "On: none":
        on = label + on[4:]                               # "All abx: " on a numbered card that is not mapped
    if why:
        flags.add(("single", why))                        # one aggregated WARN for the run
    if split is not None and len(split[0]) != len(nums):   # never reached (texts follow nums): fail closed, never crash
        split, why, label = None, "numbered lines not read alike (toolkit fault)", "All abx: "
        on = label + on_line(e, today_iso)[4:]
        flags.add(("single", why))
    if split is not None:                                 # Chris 14.12.2026: each numbered issue carries its own On:
        per, other = split
        res, at = [], []
        for j, b in enumerate(out):
            res.append(b)
            if j in nums:
                k = nums.index(j)
                if per[k] is not None:
                    at.append(len(res)); res.append(per[k])
                    if j + 1 < len(out) and ON_LINE.match(out[j + 1]):
                        warn.append("line %d: its issue's own On: line goes right under it, above the hand-written "
                                    "antibiotics line kept as written there (drop it from the synthesis): %s" % (k + 1, out[j + 1]))
                if k == len(nums) - 1 and other is not None:
                    at.append(len(res)); res.append(other)   # "Also on:" the courses of no issue, after the last issue
        if body and not numbered:
            flags.add("unnumbered")
        return res, warn, at, len(body), flags
    pos = nums[-1] + 1 if nums else min(2, len(out))      # nothing numbered: after the infection line,
    if not nums and pos > 0 and out[pos - 1].lower().startswith("plan:"):
        pos -= 1                                          # but before a Plan: line in that place
    out.insert(pos, on)
    if body and not numbered:
        flags.add("unnumbered")
    return out, warn, [pos], len(body), flags


def toks(s):
    s = re.sub(r"\([^)]*\)|\*", " ", s).lower()
    return {t for t in re.findall(r"[a-z]{2,}", s)}


def room_of(s):
    return room_key(s.strip("*").split()[0].strip("*"))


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
    fl = FLAGS.get(pid, [])
    for b in fl:   # "!!" lines name both sources by design: dash, dose and markup rules only
        for rx, what in BAD[:4]:
            if re.search(rx, b, re.I): err.append("%s: %s in: %s" % (pid, what, b))
    body, w, at, n, fset = card_body(body, SYNTH.get(pid) or {}, TODAY)   # Chris 08.12.2026: On:, Micro:, numbered issues
    warns += ["%s: %s" % (pid, x) for x in w]
    for f in fset:
        if isinstance(f, tuple):                          # ("single", why): the card keeps the single On: line
            agg.setdefault(f[0], []).append("%s: %s" % (pid, f[1]))
        else:
            agg.setdefault(f, []).append(pid)
    # the lines the synth wrote, one each (card_body's count: a hand-written On: line that leaves nothing does not count)
    if n > 6: err.append(pid + ": %d lines, max 6 under the header" % n)
    # fourth review of PR 68: the rules run on every line as printed (tags taken out, which can join text: "2 {i1}mg"
    # prints "2mg"): the card's lines in full, the rendered On:, Also on: and All abx: lines with only their paired
    # strike tildes taken out (an unpaired ~, _, `, * still an error)
    for j, x in enumerate(body):
        bare = re.sub(r"~([^~\s][^~]*[^~\s]|[^~\s])~", r"\1", x) if j in at else x
        for rx, what in BAD:
            if re.search(rx, bare, re.I): err.append("%s: %s in: %s" % (pid, what, x))
    for x in [s] + body + fl:                             # every printed line: header, card lines, "!!" lines
        if wa_align.LEFTOVER.search(x):                   # a tag that was not read is never printed silently
            err.append("%s: malformed tag text printed in: %s" % (pid, x))
        elif wa_align.BRACE.search(x):
            warns.append("%s: brace text printed (check for a malformed tag): %s" % (pid, x))
    out += [s] + body + fl + [""]
for p in P:
    if p["pid"] not in seen: err.append(p["pid"] + " on census but not in the ID list")
for k in WA:
    if k not in seen: err.append(k + ": WA entry for a patient not on the list")
txt = re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip() + "\n"
open(outp, "w", encoding="utf-8").write(txt)
print("\n".join("WA ERROR " + e for e in err) if err else "WA OK: %d patients, %d lines" % (len(seen), txt.count("\n")))
if agg.get("unnumbered"):   # one warning for all cards, not one per card
    warns.append("no numbered issue line on %d card(s) (%s): write the active issues as '1. ...'"
                 % (len(agg["unnumbered"]), ", ".join(agg["unnumbered"])))
if agg.get("single"):   # one warning for all cards whose numbered lines do not line up with the synth issues
    warns.append("single On: line on %d card(s) (%s)" % (len(agg["single"]), "; ".join(agg["single"])))
for w in warns:   # after the verdict line: a warning never blocks the send
    print("WA WARN " + w)
