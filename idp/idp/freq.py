#!/usr/bin/env python3
"""Frequencies of antimicrobial lines: the one module (stage 1 of the dose and frequency design, Chris 07.12.2026).

Three layers, one source of truth (the AMS app ports FREQ_RE, canon_token and freq_class line for line):

  FREQ_CANON_RE   the canonical token the synthesis writes: OD BID TID QID q4h q6h q8h q12h q18h q36h q48h q72h TIW
                  BIW weekly x1 ?   (case-sensitive; q24h is written OD, qod is written q48h: one spelling each)
  VALIDATOR_FREQ  what validate_synth accepts in an abx line today: the old tokens (OD BID TID QID q<n>h x1 weekly ?)
                  plus TIW and BIW. It does not narrow in stage 1: a q<n>h outside the canonical list (q24h, q2h, q10h)
                  is still accepted with a WARN (validator_warning); canonical-only becomes an error in a later stage.
  FREQ_RE         the reader token (datamodel.parse_abx, the AMS app): every token the old datamodel regex read
                  (OD BID TID QID q<n>h x<n> weekly daily ?) plus the single-token aliases TIW MWF M/W/F Mon/Wed/Fri
                  3x/wk 3x/week 3xweek BIW QW qwk qod QD once q<n>hrs postHD; case-insensitive. canon_token() maps a
                  reader token to its canonical spelling (q24h, daily, QD -> OD; MWF ... -> TIW; qod -> q48h; once -> x1).
  freq_free()     free text of ONE drug clause (an AS order description, a ward-doc drug clause, an AMS cell) -> the
                  canonical token of the first frequency in it, "?" when ambiguous (biweekly, every 2 weeks, q3wk),
                  None when there is none. Never run it on whole notes.
  freq_class()    the class a regimen-day count compares (design 3.5): q12h and BID one class, q8h and TID, q6h and
                  QID; x1 and ? have none.

Not mapped on purpose: nocte and qhs (Chris has not decided Q5): they are not frequencies here. postHD (Q4 open): read
by FREQ_RE and freq_free as the design's tests say, but not canonical and not accepted by the validator until Q4 is
answered. A bare "q8" with no "h" is not read (q2 and the like are too risky).
"""
import re

CANON = ("OD", "BID", "TID", "QID", "q4h", "q6h", "q8h", "q12h", "q18h", "q36h", "q48h", "q72h", "TIW", "BIW", "weekly",
         "x1", "?")
FREQ_CANON_RE = re.compile(r"^(?:OD|BID|TID|QID|q(?:4|6|8|12|18|36|48|72)h|TIW|BIW|weekly|x1|\?)$")

# validate_synth's ABX_RE fragment (case-sensitive, one capture group): the old tokens plus TIW and BIW
VALIDATOR_FREQ = r"(OD|BID|TID|QID|q\d+h|x1|weekly|TIW|BIW|\?)"

FREQ_RE_SOURCE = (r"^(?:OD|QD|daily|BID|TID|QID|q\d+h|q\d{1,2}hrs?|TIW|MWF|M/W/F|Mon/Wed/Fri|3x/?w(?:ee)?k(?:ly)?|3xweek|"
                  r"BIW|weekly|QW|qwk|qod|x\d+|once|postHD|\?)$")
FREQ_RE = re.compile(FREQ_RE_SOURCE, re.I)

_ALIAS = [(re.compile(r"^(?:OD|QD|daily)$", re.I), "OD"),
          (re.compile(r"^(?:TIW|MWF|M/W/F|Mon/Wed/Fri|3x/?w(?:ee)?k(?:ly)?|3xweek)$", re.I), "TIW"),
          (re.compile(r"^(?:weekly|QW|qwk)$", re.I), "weekly"),
          (re.compile(r"^qod$", re.I), "q48h"),
          (re.compile(r"^once$", re.I), "x1"),
          (re.compile(r"^q(\d+)h(?:rs?)?$", re.I), None)]
_HOURS = {24: "OD", 48: "q48h", 72: "q72h"}


def _qnh(n):
    return _HOURS.get(n, "q%dh" % n)


def canon_token(t):
    """The canonical spelling of a reader token (FREQ_RE), or None when t is not one."""
    t = (t or "").strip()
    if not FREQ_RE.match(t):
        return None
    for rx, c in _ALIAS:
        m = rx.match(t)
        if m:
            return c if c else _qnh(int(m.group(1)))
    for c in ("BID", "TID", "QID", "BIW", "postHD", "?"):
        if t.upper() == c.upper():
            return c
    m = re.match(r"^x(\d+)$", t, re.I)
    return "x%s" % m.group(1) if m else None


def validator_warning(tok):
    """None for a canonical token, else the WARN text for a token the validator still accepts (stage 1)."""
    if FREQ_CANON_RE.match(tok or ""):
        return None
    c = canon_token(tok)
    if c and c != tok and FREQ_CANON_RE.match(c):
        return "non-canonical frequency %s: write %s" % (tok, c)
    return "non-canonical frequency %s" % tok


_CLASS = {"BID": "q12h", "q12h": "q12h", "TID": "q8h", "q8h": "q8h", "QID": "q6h", "q6h": "q6h"}


def freq_class(tok):
    """The frequency class of a token (canonical or reader form): q12h = BID, q8h = TID, q6h = QID, otherwise the
    canonical token itself; None for x1, x<n>, ?, and anything that is not a frequency."""
    c = canon_token(tok) if not FREQ_CANON_RE.match(tok or "") else tok
    if c is None or c == "?" or re.match(r"^x\d+$", c):
        return None
    return _CLASS.get(c, c)


# Layer 2: free text of one drug clause. Ordered; the match that starts first wins; on a tie the earlier rule (longer
# weekly forms before "weekly", BID/TID before OD, so "twice daily" and "2x daily" are never OD). No two \s* touch
# (no catastrophic backtracking on long runs of spaces).
# The short abbreviations (TID TDS BID BD QID QDS OD QD once stat) count only as a clause end (_TAIL): followed by
# the end, a punctuation mark, a digit, x<digit> ("TIDx7d", "OD x 7d"), a spaced dash, an en or em dash or a plus
# ("TID - renal"), or a word that continues a drug order (x, for, then, and, until, from, since, po, iv, im, sc, via,
# with, after, before, prn, D<n>, day(s), renal, inf, neb, inh, started, w/, am, pm, at night, adj, adjusted, dose,
# doses); and never right after one of the words level(s), Dr, CD, Mr, Ms, Mrs (_NOT_AFTER). So "tds level",
# "BD Vacutainer", "stat labs", "once resolved", "once afebrile", "levels BD", "Dr BD", "CD BD" read nothing.
_W = r"(?:a\s+|per\s+|each\s+|every\s+)?"
_X = r"\s*x\s*(?:/\s*)?"            # "3x", "3 x /", "3x/": the x of "3x/week"
_TAIL = (r"(?=\s*(?:$|[,;:.()+–—]|\d|x\s?\d|-\s|(?:x|for|then|and|until|from|since|po|iv|im|sc|via|with|after"
         r"|before|prn|d\d+|days?|renal|inf|neb|inh|started|am|pm|at\s+night|adj|adjusted|doses?)\b|w/)|\s+-)")
_NOT_AFTER = r"(?<!levels\s)(?<!level\s)(?<!Dr\s)(?<!Dr\.\s)(?<!CD\s)(?<!Mr\s)(?<!Ms\s)(?<!Mrs\s)"
_DAY = r"d(?:a(?:y|ily))?"            # d, day, daily
FREQ_FREE_SOURCES = [
    ("TIW", r"\b(?:TIW|MWF|M/W/F|Mon(?:day)?(?:\s*[/,&-]\s*|\s+)(?:and\s+)?Wed(?:nesday)?(?:\s*[/,&-]\s*|\s+)(?:and\s+)?Fri(?:day)?"
            r"|3" + _X + _W + r"w(?:ee)?k(?:ly)?|(?:3|three)\s+times\s+" + _W + r"week(?:ly)?|(?:3|three)\s+times\s+weekly"
            r"|thrice\s+" + _W + r"week(?:ly)?)\b"),
    ("BIW", r"\b(?:BIW|2" + _X + _W + r"w(?:ee)?k(?:ly)?|(?:2|two)\s+times\s+" + _W + r"week(?:ly)?|twice\s+" + _W
            + r"week(?:ly)?)\b"),
    ("QID", _NOT_AFTER + r"\b(?:(?:QID|QDS)" + _TAIL + r"|(?:q\.i\.d\.?|4" + _X + _W + _DAY + r"|(?:4|four)\s+times\s+(?:" + _W
            + r"day|daily))(?![a-z]))"),
    ("TID", _NOT_AFTER + r"\b(?:(?:TID|TDS)" + _TAIL + r"|(?:t\.i\.d\.?|3" + _X + _W + _DAY + r"|(?:3|three)\s+times\s+(?:" + _W
            + r"day|daily)|thrice\s+(?:" + _W + r"day|daily))(?![a-z]))"),
    ("BID", _NOT_AFTER + r"\b(?:(?:BID|BD)" + _TAIL + r"|(?:b\.i\.d\.?|2" + _X + _W + _DAY + r"|(?:2|two)\s+times\s+(?:" + _W
            + r"day|daily)|twice\s+(?:" + _W + r"day|daily)|12\s*(?:-\s*)?hourly)(?![a-z]))"),
    ("q48h", r"\b(?:q\.?o\.?d\.?|every\s+other\s+day|alternate\s+days|on\s+alternate\s+days)(?![a-z])"),
    ("q72h", r"\b(?:q\s?3\s?d|every\s+(?:3|three)\s+days)\b"),
    ("weekly", r"\b(?:QW|q\s?1?\s?w(?:ee)?k|q\s?1\s?w|q\s?7\s?d|once\s+" + _W + r"week(?:ly)?|every\s+week|weekly)\b"),
    ("qNh", r"\bq\s?(\d{1,2})\s?(?:h|hrs?|hours?)(?![a-z])|\bevery\s+(\d{1,2})\s*(?:h|hrs?|hours?)\b"),
    ("postHD", r"\b(?:post[\s-]?(?:HD|dialysis)|after\s+(?:each\s+)?(?:HD|dialysis)(?:\s+session)?)\b"),
    ("OD", _NOT_AFTER + r"\b(?:(?:OD|QD)" + _TAIL + r"|once\s+(?:a\s+|per\s+)?da(?:y|ily)\b|daily\b)|\bq\.d\.(?![a-z])"),
    ("x1", r"\b(?:x\s?1(?!\s*(?:d|days?|wks?|weeks?|/))\b|" + _NOT_AFTER + r"once(?!\s+(?:a|per|daily|weekly|every))\b" + _TAIL
           + r"|" + _NOT_AFTER + r"stat\b" + _TAIL + r"|single\s+dose|loading\s+dose)"),
]
FREQ_FREE = [(c, re.compile(p, re.I)) for c, p in FREQ_FREE_SOURCES]
AMBIG_SOURCE = r"\bbi-?weekly\b|\bfortnightly\b|\bevery\s+(?:2|two|3|three)\s+weeks\b|\bq\s?[234]\s?w(?:(?:ee)?ks?)?\b"
AMBIG = re.compile(AMBIG_SOURCE, re.I)


def freq_free(text):
    """The first frequency in one drug clause -> its canonical token, "?" when ambiguous, None when there is none."""
    text = text or ""
    if AMBIG.search(text):
        return "?"
    best = None
    for c, rx in FREQ_FREE:
        m = rx.search(text)
        if m and (best is None or m.start() < best[0]):
            if c == "qNh":
                c = _qnh(int(m.group(1) or m.group(2)))
                if c not in CANON:      # q1h, q2h, q10h ...: not a canonical frequency, so ambiguous
                    c = "?"
            best = (m.start(), c)
    return best[1] if best else None


# The AS order reader's fallback (common.freq_short, only where its old map found nothing): the order tail after the
# "(GENERIC)" parenthesis only, and only these results; anything else (x1, postHD, a q<n>h outside CANON, ?) stays "?"
# as before (x1 and postHD are for a later stage).
AS_TAIL_ALLOWED = ("TIW", "BIW", "TID", "BID", "QID", "OD", "q48h", "q4h", "q6h", "q8h", "q12h", "q18h", "q36h", "q72h")
_GENERIC = re.compile(r"\([A-Za-z][A-Za-z /\-]*\)")


def all_freqs(text):
    """Every frequency read in a text (not only the first): the non-overlapping matches of all FREQ_FREE rules, the one
    that starts first winning an overlap (as freq_free), as canonical tokens in order; AMBIG adds "?"."""
    text = text or ""
    found = []
    for k, (c, rx) in enumerate(FREQ_FREE):
        for m in rx.finditer(text):
            t = c
            if c == "qNh":
                t = _qnh(int(m.group(1) or m.group(2)))
                if t not in CANON:
                    t = "?"
            found.append((m.start(), k, m.end(), t))
    out, end = [], -1
    for st, k, en, t in sorted(found):
        if st >= end:
            out.append(t)
            end = en
    if AMBIG.search(text):
        out.append("?")
    return out


_ABBREV = re.compile(r"\b(?:TID|TDS|BID|BD|QID|QDS|OD|QD|STAT|ONCE)\b", re.I)


def as_order_tail_freq(desc):
    """The frequency the AS order fallback may read, or None ("?"): the order tail after the first "(GENERIC)"
    parenthesis only (no parenthesis: nothing); None when a whole-word TID TDS BID BD QID QDS OD QD STAT ONCE in the tail is not
    read as a frequency (it fails the clause-end rule), or when the tail holds more than one distinct frequency
    ("TDS RENAL THEN BD", "BD/TDS", "BD MWF", "STAT THEN TDS"); else the one frequency, if in AS_TAIL_ALLOWED."""
    m = _GENERIC.search(desc or "")
    if not m:
        return None
    tail = desc[m.end():]
    got = all_freqs(tail)
    spans = []
    for c, rx in FREQ_FREE:
        spans += [(x.start(), x.end()) for x in rx.finditer(tail)]
    for a in _ABBREV.finditer(tail):
        if not any(s <= a.start() and a.end() <= e for s, e in spans):
            return None
    if len(set(got)) != 1:
        return None
    return got[0] if got[0] in AS_TAIL_ALLOWED else None


if __name__ == "__main__":
    import sys
    for a in sys.argv[1:]:
        print("%r -> token %s, free %s, class %s" % (a, canon_token(a), freq_free(a), freq_class(canon_token(a) or "")))
