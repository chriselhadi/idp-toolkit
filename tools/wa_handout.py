#!/usr/bin/env python3
"""WhatsApp Handout: wa_handout.py <id_list_email.txt> <census.json> <synth.py> <out wa_handout.txt> <dd.mm.yyyy>
[<missing_cultures.txt>]. Under each patient the synth's WA lines (4 to 6), then the card's "!!" lines (29.11.2026:
not applied, conflicts; no culture or test line since 07.12.2026, those are in out/culture_alerts.txt). They are taken from out/cards_rendered.json,
written by render_wa.py for the Recap the same day, so both cards carry the same lines for the same patient whatever
census file each reads; without it (or for a patient it lacks) cards.card_set computes them here from the
missing_cultures file (6th argument, else out/missing_cultures.txt next to the output).

Card format (Chris 08.12.2026), applied by the toolkit to the synth's WA lines, WhatsApp Handout only (the Recap is
unchanged):
  - the active issues are numbered "1. ", "1.x" or "1) " (the synth writes them). With no numbered line the second
    WA line is taken as the infection line (no Micro: on it), and ONE WA WARN names every such card (never an error);
  - "On: " is the antibiotics line: every antimicrobial course of the synth (issues' abx and abx_other) in start order
    (the earliest segment start; an unknown start last), "<Drug>[ route if not IV] <freq> <date segments>",
    "; "-joined, the same course twice shown once. A course is struck through, "~<course>~" (its end date is part of
    the dates shown), when every segment is closed (in any order: an open segment anywhere means running) and the
    latest end is before today. Starts are read with segdates.seg_start, ends against their own segment start with
    segdates.seg_end; an end that cannot be read (29/02 in a year without it, a wrap beyond 183 days) is never struck
    and gets a WA WARN. Every other course, an open or restarted one included, stays plain whatever its note says; no
    note, no dose; "On: none" when there is no course. It goes where the first hand-written antibiotic line stood,
    else right after the last numbered issue line (no numbered line: after the first WA line). "~" is only ever the
    strikethrough marker: an AS-only approximate date is shown without its "~";
  - "Support: " is the pressor / oxygen support line (Chris 10.12.2026), kept as written. A hand-written line labelled
    "On:", "On abx:", "Abx:" or "Antibiotics:" (any case) is split on , ; + and "and" and read part by part (on_kind);
    nothing but antibiotics is ever deleted: antibiotic parts (the patient's course names, antimicrobial names, "abx",
    "none") are replaced by the rendered line (a WA WARN when one names a drug that is not a course of the synth);
    support parts (pressors, vaso, NC, HFNC, vent, O2 ...; not "adrenal"; Levo is an antibiotic only when the patient
    has a Levo course) go to "Support: ...": a part whose words are all on a Support: line already is dropped, else it
    is merged into the first Support: line, else it starts one; any other part ("hydrocortisone", whatever the label)
    is kept on a line of its own without the label. Each gets a WA WARN. Line count toward the 6 line limit: every
    synth line once; a hand-written On: line that leaves nothing on the card does not count, one that leaves a
    Support: part and another part counts once;
  - a drug story line (every word a course name of the patient that is on On:, a route, a frequency or a connector:
    "Mero IV 04/12- then Pip 06/12-") is dropped, with ONE WA WARN naming the cards; a line with any other word is kept;
  - a WA line that names a culture as a whole word (culture(s), cx, BCx, UCx, Spx, CSF, PCR, MRSA, MRSA screen or
    nares; not bare blood, urine or stool, and not "cx team") and is not the first, an issue, On, Support or Plan line
    gets "Micro: " in front; a line that already holds "Micro:" anywhere (any case) is left as is, and "Micro BCx ...",
    "MICRO - BCx ...", "Micro-BCx ..." or "Microbiology: BCx ..." becomes "Micro: BCx ..." (without a colon only
    before a culture or specimen word or a date: "micro-organism", "Micro- organism", "Micro organism grew" and a bare
    "Micro" stay as written)."""
import sys, json, re, runpy, os
import datetime as _dt
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "idp", "idp"))
import cards
from segdates import seg_start, seg_end   # course segment dates (PR 55): the start against today, the end against its start
from validate_synth import ABX_RE
from freq import FREQ_RE   # frequency tokens of a drug story line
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


CULT_WORDS = r"(?:cultures?|cx|bcx|ucx|spx|csf|pcr|mrsa(?:\s+(?:screen|nares))?)"
CULT = re.compile(r"\b%s\b" % CULT_WORDS, re.I)   # whole words; not bare blood, urine, stool
CX_TEAM = re.compile(r"\bcx\s+team\b", re.I)
# a hand-written On:, On abx:, Abx: or Antibiotics: line (classified, on_kind)
ON_LINE = re.compile(r"^\s*(?:on\s*(?:abx)?|abx|antibiotics)\s*:", re.I)
ON_ABX = re.compile(r"^\s*(?:on\s*abx|abx|antibiotics)\s*:", re.I)
SUPPORT_LINE = re.compile(r"^\s*support\s*:", re.I)        # the pressor / oxygen support line (Chris 10.12.2026), kept
# "Micro:", "Micro BCx", "MICRO - BCx", "Microbiology: BCx", "Micro-BCx"; not "micro-organism", "Micro organism grew",
# "Microbiology team to call back", "Micro- organism" or a bare "Micro" (without a colon, only before a culture or
# specimen word or a date: "Micro wound swab 07/12", "Micro 06/12 BCx", "MICRO - BCx")
MICRO_NEXT = r"(?:%s|swabs?|blood|urine|sputum|wound|stool|bal|tip|fluid|tissue|ett|tracheal|nasal|rectal|\d{1,2}/\d{1,2})" % CULT_WORDS
MICRO = re.compile(r"^\s*micro(?:biology)?(?:\s*:\s*|\s*-\s*(?=%s\b)|\s+(?=%s\b))(?=\S)" % (MICRO_NEXT, MICRO_NEXT), re.I)
MICRO_ANY = re.compile(r"\bmicro\s*:", re.I)
ISSUE = re.compile(r"^\d+(?:\)|\.(?!\d))")                  # "1. x", "1.x", "1) x"; not "2.5 L"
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
SEP = re.compile(r"\s*(?:[;,+]|\band\b)\s*", re.I)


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


def on_kind(b, drugs):
    """A hand-written line starting On: or On abx: (Chris 10.12.2026: the antibiotics line is On:, the pressor / oxygen
    line is Support:), split on , ; + and "and" and read part by part; nothing but antibiotics is ever deleted:
    returns None for any other line, else a dict with
      abx       True when it names an antibiotic (or "none", or it is labelled On abx:, Abx:, Antibiotics:): the rendered On: line goes
                where the first such line stood;
      foreign   the antimicrobials it names that are not a course of the synth (a warning);
      support   the support parts (pressors, NC, HFNC, vent, O2 ...): kept as "Support: ..." (the whole text as written
                when the line holds nothing else);
      other     the remaining parts (not an antibiotic, not support: "hydrocortisone"): kept on a line of their own,
                without the On: label;
      rest      the text after the label."""
    m = ON_LINE.match(b)
    if not m:
        return None
    labelled = bool(ON_ABX.match(b))
    rest = b[m.end():].strip()
    segs = [x for x in SEP.split(rest) if x.strip()]
    abx, sup, other = [], [], []
    for x in segs:
        a, sp = _is_abx(x, drugs), _is_support(x, drugs)
        if sp:
            sup.append(x)                                  # a support part with an antibiotic in it is kept too
        elif a:
            abx.append(x)
        elif re.search(r"[A-Za-z]{3,}", re.sub(r"\b(?:bid|tid|qid|tiw|mwf|biw|qod|prn|since|from|then)\b", "", x, flags=re.I)):
            other.append(x)                                # not an antibiotic, not support: kept (also in On abx:)
        else:
            abx.append(x)                                  # dates, a frequency: part of the antibiotic text
    return {"abx": labelled or bool(abx) or not segs, "foreign": [w for x in abx for w in _foreign_abx(x, drugs)],
            "support": sup, "other": other, "rest": rest}


def _norm(x):
    return re.sub(r"\W+", " ", x.lower()).strip()


def _tokset(x):
    return set(re.findall(r"[a-z0-9]+", x.lower()))


STORY_FILL = re.compile(r"^(?:iv|po|im|sc|pr|inh|it|topical|then|and|to|x1|since|from|until|till|stopped|started|"
                        r"restarted|switched|changed|de|escalated|deescalated|now|on|off|dc|d\d+|days?|abx|for|"
                        r"course|completed?|via)$", re.I)


def story_dup(b, drugs, on):
    """True when b is a drug story line whose every word is a course name of the patient shown on the rendered On:
    line, a route, a frequency or a connector ("Mero 04/12- then Vanco 05/12-"): its courses are all on On:. Any other
    word (a drug not on On:, a clinical note) keeps the line as written."""
    words = re.findall(r"[A-Za-z][A-Za-z0-9]*", b)
    onw = set(re.findall(r"[a-z]{3,}", on.lower()))
    course = [w for w in words if len(w) >= 3 and _course_word(w.lower(), drugs)]
    if not course:
        return False
    for w in words:
        if w in course:
            if not any(o == w.lower() or o.startswith(w.lower()) or w.lower().startswith(o) for o in onw if len(o) >= 3):
                return False
        elif not (STORY_FILL.match(w) or FREQ_RE.match(w)):
            return False
    return True


def card_body(body, e, today_iso):
    """The WA lines with the card format: a rendered 'On:' line, 'Micro: ' on culture lines, hand-written On: lines
    by on_kind (Support: lines kept as written, a converted support part merged into them by token set), a drug story
    line dropped when every course in it is on On: (story_dup); warnings (an On: line converted or kept, a dropped or
    merged support part, an unreadable course end). Returns (lines, warnings, index of the rendered On: line, the line
    count toward the 6 line limit, flags) where flags holds "unnumbered" (no numbered issue line) and "story" (a drug
    story line dropped): the main loop aggregates them into one warning each. The count: every synth line once,
    except a hand-written On: line that leaves nothing (antibiotics only, or support already on Support:); one that
    leaves a Support: part and another part still counts once."""
    out, warn, pos, count, flags = [], [], None, 0, set()
    drugs = drug_words(e)
    numbered = any(ISSUE.match(b) for b in body)
    on = on_line(e, today_iso, warn)
    sup_idx = [j for j, b in enumerate(body) if SUPPORT_LINE.match(b)]
    sup_tok = set().union(*[_tokset(SUPPORT_LINE.sub("", body[j], count=1)) for j in sup_idx]) if sup_idx else set()
    first_sup = None                                      # index in out of the first Support: line
    for i, b in enumerate(body):
        k = on_kind(b, drugs)
        if k:
            if k["abx"] and pos is None:
                pos = len(out)                            # the rendered line goes where the first antibiotic On: stood
            if k["foreign"]:
                warn.append("hand-written On: line names %s, not a course of the synth; replaced by the rendered "
                            "line: %s" % (", ".join(k["foreign"]), b))
            made = False
            if k["support"]:
                whole = not (k["abx"] or k["other"])
                parts = [x for x in k["support"] if not _tokset(x) <= sup_tok]
                if not parts:
                    warn.append("hand-written On: line: its support part is already on Support:, dropped: " + b)
                elif first_sup is not None:
                    out[first_sup] += ", " + ", ".join(parts)
                    warn.append("hand-written On: line: its support part merged into the Support: line: " + b)
                else:
                    text = k["rest"] if whole and len(parts) == len(k["support"]) else ", ".join(parts)
                    warn.append("hand-written On: line %s as Support: (On: is the antibiotics line): %s"
                                % ("kept" if text == k["rest"] else "split, its support part kept", b))
                    first_sup = len(out)
                    out.append("Support: " + text)
                    made = True
                for x in parts:
                    sup_tok |= _tokset(x)
            if k["other"]:
                warn.append("hand-written On: line: not an antibiotic or support, kept on its own line: " + b)
                out.append(", ".join(k["other"]))
                made = True
            count += made
            continue                                      # its antibiotic part is replaced by the rendered line
        count += 1
        if SUPPORT_LINE.match(b):
            if first_sup is None:
                first_sup = len(out)
            out.append(b)                                 # the support line, as written
            continue
        issue = ISSUE.match(b) or (not numbered and i == 1)   # nothing numbered: the second line is the infection line
        if i > 0 and not issue and not b.lower().startswith("plan:") and not CULT.search(b) and story_dup(b, drugs, on):
            flags.add("story")
            continue                                      # a drug story line whose courses are all on On:
        mm = MICRO.match(b)
        if MICRO_ANY.search(b) and not (mm and "-" in mm.group(0)):
            pass                                          # already carries "Micro:" somewhere: never doubled
        elif mm:                                          # "Micro BCx ...", "MICRO - BCx ..." -> "Micro: BCx ..."
            b = "Micro: " + b[mm.end():]
        elif i > 0 and not issue and not b.lower().startswith("plan:") and CULT.search(CX_TEAM.sub(" ", b)):
            b = "Micro: " + b
        out.append(b)
    if pos is None:
        nums = [j for j, b in enumerate(out) if ISSUE.match(b)]
        pos = nums[-1] + 1 if nums else min(1, len(out))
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
