#!/usr/bin/env python3
"""WhatsApp Handout: wa_handout.py <id_list_email.txt> <census.json> <synth.py> <out wa_handout.txt> <dd.mm.yyyy>
[<missing_cultures.txt>]. Under each patient the synth's WA lines (4 to 6), then the card's "!!" lines (29.11.2026:
not applied, conflicts; no culture or test line since 07.12.2026, those are in out/culture_alerts.txt). They are taken from out/cards_rendered.json,
written by render_wa.py for the Recap the same day, so both cards carry the same lines for the same patient whatever
census file each reads; without it (or for a patient it lacks) cards.card_set computes them here from the
missing_cultures file (6th argument, else out/missing_cultures.txt next to the output).

Card format (Chris 08.12.2026), applied by the toolkit to the synth's WA lines, WhatsApp Handout only (the Recap is
unchanged):
  Additive only (Chris's zero loss rule): no synth line is ever dropped; antibiotics may appear twice, on On: and in a
  drug story line the synth wrote.
  - the active issues are numbered "1. ", "1.x", "1) " or "1- " (the synth writes them). With no numbered line the
    second WA line is taken as the infection line (no Micro: on it, On: after it, before a Plan: line), and ONE WA
    WARN names every such card (never an error);
  - "On: " is the antibiotics line: every antimicrobial course of the synth (issues' abx and abx_other) in start order
    (the earliest segment start; an unknown start last), "<Drug>[ route if not IV] <freq> <date segments>",
    "; "-joined, the same course twice shown once. A course is struck through, "~<course>~", when every segment is
    closed (in any order) and the latest end is before today. Starts are read with segdates.seg_start, ends with
    segdates.seg_end; an end or start that cannot be read, or a course outside the abx grammar, gets a WA WARN and is
    never struck. No note, no dose; "On: none" when there is no course. It goes where the first hand-written
    antibiotics line stood, else right after the last numbered issue line. "~" is only ever the strikethrough marker;
  - "Support: " is the pressor / oxygen support line (Chris 10.12.2026), kept as written. A hand-written antibiotics
    line ("On:", "On abx" with or without a colon, "Abx:", "Antibiotics:") is split on , ; + and "and" outside
    parentheses (on_kind): a part naming a pressor or oxygen support and no drug (and no "no"/"not") moves to the
    first Support: line (or starts one where the line stood; a part whose words are all there already is not
    repeated); a part textually identical to a synth course (same words, dates, route and frequency, as the synth line
    or as shown on On:) is dropped; every other part stays exactly as written on a line of its own without the label.
    Each gets a WA WARN. Line count toward the 6 line limit: every synth line once; a hand-written antibiotics line
    that leaves no line of its own (identical courses, support moved into an existing Support: line) does not count,
    one that leaves a Support: line and a kept line counts once (so a card shows at most 6 synth lines plus On:, 7,
    and 8 when a hand-written line splits into Support: and a kept line);
  - a WA line that names a culture as a whole word (culture(s), cx, BCx, UCx, Spx, CSF, PCR, MRSA, MRSA screen or
    nares, a rectal, nasal or MDRO screen or swab; not bare blood, urine or stool, and not "cx team") and is not the
    first, an issue, On, Support or Plan line gets "Micro: " in front; a line that already holds "Micro:" anywhere is
    left as is, and "Micro BCx ...", "MICRO - BCx ...", "Micro-BCx ..." or "Microbiology: BCx ..." becomes
    "Micro: BCx ..." (without a colon only before a culture or specimen word or a date)."""
import sys, json, re, runpy, os
import datetime as _dt
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "idp", "idp"))
import cards
from segdates import seg_start, seg_end   # course segment dates (PR 55): the start against today, the end against its start
from validate_synth import ABX_RE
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
byroom = {}
for p in P:
    byroom.setdefault(p["room"].upper(), []).append(p)
out, err, seen, warns, agg = ["ID Handout " + d, ""], [], set(), [], {}
BAD = [(r"[–—]", "dash"), (r"\d+(\.\d+)?\s*(mg|mcg|g|units?|iu)\b", "dose"), (r"[_~`]", "WhatsApp markup"),
       (r"\*", "asterisk"), (r"\((ID email|Floors doc|ICU doc|GS doc|AS list|app edit|updates email|handoff)[^)]*\)", "source tag"),
       (r"\bper ID\b", "'per ID' (Chris is the ID fellow: write the plan as ours)"),
       (r"\d{1,2}/\d{1,2}\s+to\s+\d{1,2}/\d{1,2}", "' to ' between dates (use a hyphen: 14/10-19/10)")]


CULT_WORDS = r"(?:cultures?|cx|bcx|ucx|spx|csf|pcr|mrsa(?:\s+(?:screen|nares))?|(?:rectal|nasal|nares|mdro)\s+(?:screen|swab)s?)"
CULT = re.compile(r"\b%s\b" % CULT_WORDS, re.I)   # whole words; not bare blood, urine, stool
CX_TEAM = re.compile(r"\bcx\s+team\b", re.I)
# a hand-written On:, On abx:, Abx: or Antibiotics: line (classified, on_kind)
ON_LINE = re.compile(r"^\s*(?:on\s*abx\s*:?|on\s*:|abx\s*:|antibiotics\s*:)\s*", re.I)   # "On abx Mero" too
ON_ABX = re.compile(r"^\s*(?:on\s*abx|abx|antibiotics)\s*:", re.I)
SUPPORT_LINE = re.compile(r"^\s*support\s*:", re.I)        # the pressor / oxygen support line (Chris 10.12.2026), kept
# "Micro:", "Micro BCx", "MICRO - BCx", "Microbiology: BCx", "Micro-BCx"; not "micro-organism", "Micro organism grew",
# "Microbiology team to call back", "Micro- organism" or a bare "Micro" (without a colon, only before a culture or
# specimen word or a date: "Micro wound swab 07/12", "Micro 06/12 BCx", "MICRO - BCx")
MICRO_NEXT = r"(?:%s|swabs?|blood|urine|sputum|wound|stool|bal|tip|fluid|tissue|ett|tracheal|nasal|rectal|\d{1,2}/\d{1,2})" % CULT_WORDS
MICRO = re.compile(r"^\s*micro(?:biology)?(?:\s*:\s*|\s*-\s*(?=%s\b)|\s+(?=%s\b))(?=\S)" % (MICRO_NEXT, MICRO_NEXT), re.I)
MICRO_ANY = re.compile(r"\bmicro\s*:", re.I)
ISSUE = re.compile(r"^\d+(?:\)|\.(?!\d)|-(?!\d))")         # "1. x", "1.x", "1) x", "1- x"; not "2.5 L", "2-3 d"
SEG = re.compile(r"^(x1 )?~?(\d{1,2}/\d{1,2}|\?)(-)?(?:~?(\d{1,2}/\d{1,2}))?$")
# support tokens (Chris 10.12.2026): pressors (not "adrenal": hydrocortisone for adrenal insufficiency is no support),
# oxygen and ventilation; a bare "levo" counts as support only when the patient has no Levo course
PRESS_RE = re.compile(r"\b(?:pressors?|levophed|levo|norepi\w*|noradr\w*|ne|dobut\w*|inotrop\w*|vaso|vasopressin|"
                      r"adrenaline|epinephrine|epi|dopamin\w*|milrin\w*)\b", re.I)
O2_RE = re.compile(r"\b(?:hfnc|hfo|nc|nrb|bipap|cpap|niv|vent(?:ed|ilated|ilation|ilator)?|intubated|mv|o2|fio2|peep|ecmo|"
                   r"trach\w*|ra|room air|venturi|face ?mask|\d+\s*l(?:/min)?)\b", re.I)
ABX_WORD = re.compile(r"\b(?:abx|antibiotics?|antimicrobials?|antifungals?|antivirals?)\b", re.I)
ABX_STEMS = tuple(x for x in _GATE_DRUGS if x != "levo")   # antimicrobial name stems; Levo only as a course name
NEG = re.compile(r"^(?:none|nil|no|off|nothing)(?:\s+(?:abx|antibiotics?))?\W*$", re.I)   # "On: none": an abx line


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


UNKNOWN = "unknown"


def course_dates(m, ref):
    """(earliest start or None, end) from the ABX_RE match. end is None while any segment is open (segments in any
    order: an open one anywhere means running), the latest end of the closed segments otherwise, or UNKNOWN when a
    closed segment's end cannot be read (29/02 in a year without it, an end before its start beyond a new year
    crossing): such a course is never struck. A start is read against today (segdates.seg_start: at most 7 days ahead,
    a start 11 months ago is in the past); an end against its OWN segment start (segdates.seg_end)."""
    if not m:
        return None, None
    starts, ends, unknown, is_open = [], [], False, False
    for seg in m.group("segs").split(", "):
        g = SEG.match(seg)
        if not g or g.group(2) == "?":
            if g and g.group(3) and not g.group(4):
                is_open = True                                         # "?-": open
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


def on_line(e, today_iso, warn=None):
    """The 'On:' line of one synth entry: every course in start order (an unknown start last); a course whose last
    date segment ended before today is struck through, "~...~"; every other course stays plain. A course whose end
    cannot be read stays plain and adds a warning to warn."""
    ref = _dt.date.fromisoformat(today_iso)
    lines = [ab for iss in e.get("issues") or [] for ab in iss.get("abx") or []] + list(e.get("abx_other") or [])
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
        rows.append((start.isoformat() if start else "9999", k, "~%s~" % txt if end and end < ref else txt))
    rows.sort()
    return "On: " + ("; ".join(t for _a, _k, t in rows) if rows else "none")


def drug_words(e):
    """The patient's antimicrobial drug names (lower case) from the synth courses."""
    out = set()
    for ab in [ab for iss in e.get("issues") or [] for ab in iss.get("abx") or []] + list(e.get("abx_other") or []):
        m = ABX_RE.match(ab)
        name = m.group("drug") if m else (ab.split() or [""])[0]
        out |= {w for w in re.split(r"[/\-]", name.lower()) if len(w) >= 3}
    return out


def _course_word(w, drugs):
    # a pressor word ("levophed") is an antibiotic only as the exact name of a course ("Levo" the levofloxacin)
    return any(w == d or (not PRESS_RE.search(w) and (w.startswith(d) or (len(w) >= 4 and d.startswith(w)))) for d in drugs)


def _foreign_abx(seg, drugs):
    """The antimicrobial names in seg that are not a course of the patient (coverage_gate.DRUGS stems, Levo left out)."""
    return [w for w in re.findall(r"[a-z]{3,}", seg.lower())
            if not _course_word(w, drugs) and not PRESS_RE.search(w) and any(w.startswith(x) for x in ABX_STEMS)]


def _is_abx(seg, drugs):
    if ABX_RE.match(seg.strip()) or ABX_WORD.search(seg) or NEG.match(seg.strip()) or _foreign_abx(seg, drugs):
        return True
    return any(_course_word(w, drugs) for w in re.findall(r"[a-z]{3,}", seg.lower()))


def _is_support(seg, drugs):
    s = "".join(w for w in re.split(r"(\W+)", seg) if not (len(w) >= 3 and _is_abx(w, drugs)))   # Levo the antibiotic
    return bool(PRESS_RE.search(s) or O2_RE.search(s))


def split_parts(rest):
    """The parts of a hand-written On: line, split on , ; + and the word "and" outside parentheses, each as written."""
    parts, depth, cur, i = [], 0, "", 0
    while i < len(rest):
        ch = rest[i]
        depth = max(0, depth + (ch == "(") - (ch == ")"))
        if depth == 0 and ch in ";,+":
            parts.append(cur); cur = ""; i += 1
            continue
        if depth == 0 and rest[i:i + 3].lower() == "and" and (i == 0 or not rest[i - 1].isalnum()) \
                and (i + 3 == len(rest) or not rest[i + 3].isalnum()):
            parts.append(cur); cur = ""; i += 3
            continue
        cur += ch
        i += 1
    parts.append(cur)
    return [x.strip() for x in parts if x.strip()]


def _tokset(x):
    return set(re.findall(r"[a-z0-9]+", x.lower()))


def _words(x):
    return re.findall(r"[a-z0-9/]+", x.lower())


def on_kind(b, drugs, courses):
    """A hand-written antibiotics line (labelled "On:", "On abx" with or without a colon, "Abx:" or "Antibiotics:";
    Chris 10.12.2026), additive only: nothing is deleted but an exact duplicate of a course on the rendered On: line.
    Returns None for any other line, else a dict with
      support   the parts naming a pressor or oxygen support and no drug: they move to the Support: line;
      kept      every other part, exactly as written (a drug part, "no vanco (allergy)", "hydrocortisone"): kept on a
                line of its own without the label;
      dup       the parts textually identical to a course of the synth (same words, dates, route and frequency, as the
                synth line or as shown on On:), or "none" when the synth has no course: dropped (a warning);
      rest      the text after the label."""
    m = ON_LINE.match(b)
    if not m:
        return None
    rest = b[m.end():].strip()
    same = {tuple(_words(c)) for c in courses}
    sup, kept, dup = [], [], []
    for x in split_parts(rest):
        if tuple(_words(x)) in same:
            dup.append(x)
        elif _is_support(x, drugs) and not _is_abx(x, drugs) and not re.search(r"\b(?:no|not)\b", x, re.I):
            sup.append(x)
        else:
            kept.append(x)
    return {"support": sup, "kept": kept, "dup": dup, "rest": rest}


def card_body(body, e, today_iso):
    """The WA lines with the card format, additive only (Chris's zero loss rule): no synth line is dropped. A rendered
    'On:' line; 'Micro: ' on culture lines; a hand-written antibiotics line (on_kind) replaced by its kept parts on a
    line of their own and its support parts moved to the Support: line (merged into the first Support: line, a part
    whose words are all there already dropped); warnings for each. Returns (lines, warnings, index of the rendered On:
    line, the line count toward the 6 line limit, flags) where flags holds "unnumbered" (no numbered issue line), for
    one aggregated warning. The count: every synth line once, except a hand-written On: line that leaves no line of
    its own (antibiotics identical to On:, or support only)."""
    out, warn, pos, count, flags = [], [], None, 0, set()
    drugs = drug_words(e)
    numbered = any(ISSUE.match(b) for b in body)
    on = on_line(e, today_iso, warn)
    lines = [ab for iss in e.get("issues") or [] for ab in iss.get("abx") or []] + list(e.get("abx_other") or [])
    courses = [re.sub(r"\s*\([^()]*\)\s*$", "", ab) for ab in lines] + [course_text(ABX_RE.match(ab), ab) for ab in lines]
    if not lines:
        courses.append("none")
    sup_tok = set()
    for b in body:
        if SUPPORT_LINE.match(b):
            sup_tok |= _tokset(SUPPORT_LINE.sub("", b, count=1))
    moved, moved_at = [], None                            # support parts from On: lines, where the first one stood
    for i, b in enumerate(body):
        k = on_kind(b, drugs, courses)
        if k:
            if pos is None:
                pos = len(out)                            # the rendered line goes where the first antibiotics line stood
            if k["dup"]:
                warn.append("hand-written antibiotics line: %s identical to On:, dropped: %s" % ("; ".join(k["dup"]), b))
            parts = [x for x in k["support"] if not _tokset(x) <= sup_tok]
            if len(parts) < len(k["support"]):
                warn.append("hand-written antibiotics line: support already on Support:, not repeated: " + b)
            made = False                                  # whether this line leaves a line of its own on the card
            if parts:
                warn.append("hand-written antibiotics line: support moved to Support: (On: is the antibiotics line): " + b)
                if moved_at is None and not any(SUPPORT_LINE.match(x) for x in body):
                    moved_at = len(out)
                    out.append(None)                      # placeholder for a new Support: line
                    made = True
                moved += parts
                for x in parts:
                    sup_tok |= _tokset(x)
            if k["kept"]:
                warn.append("hand-written antibiotics line: kept as written without the On: label (check it against "
                            "On:): " + b)
                out.append(k["rest"] if not (k["dup"] or k["support"]) else ", ".join(k["kept"]))
                made = True
            count += made                                 # a split line counts once
            continue
        count += 1
        if SUPPORT_LINE.match(b):
            out.append(b)                                 # the support line, as written (moved parts added below)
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
    if moved:
        if moved_at is not None:
            out[moved_at] = "Support: " + ", ".join(moved)
        else:                                             # into the first Support: line, wherever it stands
            j = next(j for j, x in enumerate(out) if x is not None and SUPPORT_LINE.match(x))
            out[j] += ", " + ", ".join(moved)
    if pos is None:
        nums = [j for j, b in enumerate(out) if b is not None and ISSUE.match(b)]
        pos = nums[-1] + 1 if nums else min(2, len(out))   # nothing numbered: after the infection line,
        if not nums and pos > 0 and out[pos - 1] is not None and out[pos - 1].lower().startswith("plan:"):
            pos -= 1                                      # but before a Plan: line in that place
    out.insert(pos, on)
    if body and not numbered:
        flags.add("unnumbered")
    return out, warn, pos, count, flags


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
    for b in body:
        for rx, what in BAD:
            if re.search(rx, b, re.I): err.append("%s: %s in: %s" % (pid, what, b))
    fl = FLAGS.get(pid, [])
    for b in fl:   # "!!" lines name both sources by design: dash, dose and markup rules only
        for rx, what in BAD[:4]:
            if re.search(rx, b, re.I): err.append("%s: %s in: %s" % (pid, what, b))
    body, w, at, n, fset = card_body(body, SYNTH.get(pid) or {}, TODAY)   # Chris 08.12.2026: On:, Micro:, numbered issues
    warns += ["%s: %s" % (pid, x) for x in w]
    for f in fset:
        agg.setdefault(f, []).append(pid)
    # the lines the synth wrote, one each (card_body's count: a hand-written On: line that leaves nothing does not count)
    if n > 6: err.append(pid + ": %d lines, max 6 under the header" % n)
    on = body[at]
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
if agg.get("unnumbered"):   # one warning for all cards, not one per card
    warns.append("no numbered issue line on %d card(s) (%s): write the active issues as '1. ...'"
                 % (len(agg["unnumbered"]), ", ".join(agg["unnumbered"])))
if agg.get("story"):
    warns.append("drug story line dropped on %d card(s) (%s): every course in it is on On:"
                 % (len(agg["story"]), ", ".join(agg["story"])))
for w in warns:   # after the verdict line: a warning never blocks the send
    print("WA WARN " + w)
