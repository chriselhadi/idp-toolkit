#!/usr/bin/env python3
"""Mechanical pass: membership, identity (pid), room resolution, AMS audit, AS delta, packets.

Usage: match.py <state.json|MISSING> <as_today.json|MISSING> <wards.json|MISSING> <ams.json|MISSING> <outdir>
                --date DD.MM.YYYY [--roster roster.txt] [--as-yday as_yday.json]
                [--update-text email.txt service_list.json] [--as-missing] [--last-delta-sent DD.MM.YYYY]
                [--ward-stats ward_stats.json] [--service-lists svc1.json ...] [--edits edits.json]
Writes outdir/census.json, delta.json, flags.txt, packets.txt, pending_check.txt (and membership_q.json when a
[membership] question is due). Prints counts only.

Membership (rule B, Chris 28.11.2026; leaving for good and ask-only free text, Chris 10.12.2026): the roster plus
yesterday's list; a patient leaves only on a fellow removal (removed[] of today's or another service list file read
since the last run, or an app edit 'Final note on leaving the ID list') or on absence from every source on 2 complete
runs in a row ("removed: ..." flags; the reason carries the removal date). Update email free text never removes and never
re-enters anyone: a discharge or sign-off line, a roster block that omits them, an email naming a removed patient for ID
is one [membership] question per patient per run (membership_q.json). A removed patient re-enters automatically only on a
standing AS order for a drug new on the list with valid_from after the removal, or a handoff Cs ID / UC ID row whose DOA
is after the removal (not on a row that tells of a transfer: a question) or with a line dated after it stating an ID
consult ("re-entered: <pid> <source>"); a same-stay or undated tag stays off-list (one question per removal). Pediatrics Handoff rows (doc "Pediatrics", 05.12.2026) only enrich: they link to
census patients by MRN (else name and age) and never add, re-enter or list anyone off-list; a fresh Cs ID row whose
MRN is not on the census or removed[] goes to outdir/peds_cs_id.json (run.py prep: one [membership] run item).
Orphan guard: main's rules on the adult docs' rows; a separate 15% fall check on the Pediatrics rows, left out when
--ward-stats (parse_wards --stats) says that doc is missing or failed today, or was on the last run. --as-missing (rule C): no AS list by 08:00, rooms from --as-yday, no delta, the state
keeps as_missing_days for the next delta.
"""
import sys, os, re, json, argparse, datetime as dt
sys.path.insert(0, os.path.dirname(__file__))
from common import (WARD_ORDER, parse_bed, room_key, norm_name, name_tokens, name_sim, parse_date, ddmm, jload, jdump)
import phonetic  # noqa: E402  phonetic name keys (Chris 08.12.2026): flag only, never a link


def load_opt(p):
    if not p or p.upper() == "MISSING" or not os.path.exists(p):
        return None
    return jload(p)


def parse_roster(path):
    """Lines '<Room> <Name> [(new)|(UC)] <Initials>' -> list of dicts. Tolerates missing initials."""
    out = []
    for raw in open(path, encoding="utf-8"):
        line = raw.strip().replace("*", "").strip()
        if not line or len(line) < 4:
            continue
        m = re.match(r"^(\S+)\s+(.+?)\s*$", line)
        if not m:
            continue
        room_tok, rest = m.group(1), m.group(2)
        if room_tok.upper() == "ER" and re.match(r"^IN\s+", rest):  # OVERLAY_6 4j: 'ER IN <name>'
            rest = re.sub(r"^IN\s+", "", rest)
        if room_tok.lower() == "room" and re.match(r"^unknown\b", rest, re.I):  # 'Room unknown <name>'
            room_tok, rest = room_tok + " " + rest[:7], rest[7:].strip()
        if line.endswith(":") or not rest.strip(" -:"):
            continue  # a heading line, not a patient
        tags = [t.lower() for t in re.findall(r"\(([^)]+)\)", rest)]
        rest = re.sub(r"\([^)]*\)", " ", rest).strip()
        fellow = ""
        mm = re.match(r"^(.*?)[\s,]+([A-Z]{2,3})$", rest)
        if mm and mm.group(1).strip():
            rest, fellow = mm.group(1).strip(), mm.group(2)
        room, grp, _ = parse_bed(room_tok)
        rest = re.sub(r"\s+\?+$", "", rest).strip()
        r = {"room": room, "group": grp, "name": rest.strip(" -:"), "tags": tags, "fellow": fellow, "raw": line}
        if grp == "Other" and not re.search(r"\d", room_tok) and not re.match(r"^(CCU|CSU|ER|NICU|PICU|SCT)", room_tok, re.I) and room_tok != "?":  # OVERLAY_6 4s
            # a word where the room goes ('OBGYN Jane Doe CH', 'Room unknown ...'): a patient whose room is not known
            r.update(room="?", group="Other", room_hint=room_tok)
        out.append(r)
    return out


class Registry:
    def __init__(self, state):
        self.p = state["patients"]
        self.next = state.get("next_pid", 1)
        self.flags = []
        self._idx, self._idx_n = None, -1

    def _index(self):
        """Exact-name index (round 10, speed): name key (norm_name, or the space-folded text of a name with no Latin
        letter) -> pids, built lazily and rebuilt when a record or an alias is added."""
        if self._idx is None or self._idx_n != len(self.p):
            idx = {}
            for pid, rec in self.p.items():
                for a in [rec.get("name") or ""] + list(rec.get("aliases") or []):
                    k = name_key(a)
                    if k and pid not in idx.setdefault(k, []):
                        idx[k].append(pid)
            self._idx, self._idx_n = idx, len(self.p)
        return self._idx

    def find(self, name, mrn=None, age=None, sex=None):
        nn = norm_name(name)
        if mrn:
            for pid, rec in self.p.items():
                if rec.get("mrn") and rec["mrn"] == mrn:
                    # MRN + phonetic name (02.11.2026): a shared MRN under a different name is flagged, not merged
                    if max(name_sim(name, a) for a in [rec["name"]] + rec.get("aliases", [])) >= 0.34 or len(name_tokens(name)) < 2:
                        return pid, "mrn"
                    self.flags.append("MRN %s carries '%s' but %s is %s: not merged, check the MRN" % (mrn, name, pid, rec["name"]))
                    return None, None
        # rounds 9, 10: exact hits by the sorted name key (a name with no Latin letter: its own text); a record whose
        # stored MRN differs from the incoming one is another patient; prefer the same words in the same order, then an
        # active record (a removed homonym never shadows today's patient, yesterday's new record is found again)
        # round 11: the MRN skip is for off-list records only; an active record keeps main's rule (matched by name, the
        # other MRN flagged by the caller, no facts taken from it)
        exact = [pid for pid in self._index().get(name_key(name), []) if pid in self.p
                 and not (mrn and not self.p[pid].get("active") and self.p[pid].get("mrn") and mrn_differs(self.p[pid]["mrn"], mrn))]
        if exact:
            exact.sort(key=lambda pid: (not same_words(name, self.p[pid]), not self.p[pid].get("active")))
            return exact[0], "name"
        toks = name_tokens(name)
        best, score = None, 0.0
        for pid, rec in self.p.items():
                  toks = name_tokens(name)
        best, score = None, 0.0
        for pid, rec in self.p.items():
            if mrn and rec.get("mrn") and rec["mrn"] != mrn:
                continue  # a different stored MRN vetoes a fuzzy name match
            for a in [rec["name"]] + rec.get("aliases", []):
                j = name_sim(name, a)
                if j > score:
                    best, score = pid, j
        self.last_score = score  # OVERLAY_6 4o
        if best and score >= 0.5 and len(toks) >= 2:
            self.flags.append("close match: '%s' -> %s (%s), jaccard %.2f: accepted, check" % (name, best, self.p[best]["name"], score))
            return best, "close"
        self.phonetic_candidates(name, mrn, age, sex)
        return None, None

    def phonetic_candidates(self, name, mrn=None, age=None, sex=None):
        """Chris 08.12.2026, phonetic names: FLAG ONLY (second review of PR 54: a link by sound risks attributing one
        patient's antimicrobials and cultures to another, so nothing is ever linked by sound). When neither MRN, exact
        nor close match found anyone, every record whose name or an alias sounds like the source's (phonetic.phon_match,
        2 tokens or more) gets one flag line with the facts the roster and synthesis agent needs to judge it: the ages
        (source and the record's one-liner prefix), the sexes, the MRNs and whether the record is archived. The agent
        resolves a true match by writing the right name or alias into roster.txt."""
        key = phonetic.name_key(name)   # computed once per source; the record keys are cached (phonetic.name_key)
        if len(key) < 2:
            return
        for pid, rec in self.p.items():
            if any(phonetic.name_key(a) == key for a in [rec["name"]] + rec.get("aliases", [])):
                ol = (rec.get("synth") or {}).get("one_liner", "")
                state = "archived or removed record" if (rec.get("archived") or rec.get("active") is False) else "active record"
                self.flags.append("phonetic candidate: '%s' ~ %s (%s): NOT linked, flag only (%s; %s; %s; %s)"
                                  % (name, pid, rec["name"], age_fact(age_int(age), one_liner_age(ol)),
                                     sex_fact((sex or "").upper()[:1] or None, sex_of(ol)), mrn_fact(mrn, rec.get("mrn")), state))

    def add(self, name, mrn, today):
        pid = "P%04d" % self.next; self.next += 1
        self.p[pid] = {"name": name, "aliases": [], "mrn": mrn or "", "first_seen": today, "last_seen": today,
                       "active": True, "archived": None, "archived_reason": "", "synth": {}, "abx_history": [],
                       "pendings_state": []}
        return pid

    def alias(self, pid, name, mrn=None):
        rec = self.p[pid]
        if isinstance(name, str) and name.strip() and name_key(name) not in [name_key(a) for a in [rec.get("name")] + list(rec.get("aliases") or [])]:
            rec.setdefault("aliases", []).append(name)   # round 11: deduped on name_key (an Arabic variant is kept)
            self._idx = None
        if mrn and not rec.get("mrn"):
            rec["mrn"] = mrn


def row_is_fresh(row, today, days=4):
    """True when the newest dd/mm date in a handoff row is within `days` of today."""
    best = row_newest(row, today)
    return best is not None and (dt.date.fromisoformat(today) - best).days <= days


def row_newest(row, today):
    """Newest dd/mm date written in a handoff row (not more than 2 days ahead of today), else None.
    Rows of the Pediatrics Handoff go to peds_row_newest (a decimal there may be a weight or a lab value)."""
    if row.get("doc") == PEDS_DOC:
        return peds_row_newest(row, today)
    t0 = dt.date.fromisoformat(today); best = None
    txt = (row.get("text") or "") + " " + " ".join(row.get("dated_lines") or [])
    for d, m in re.findall(r"\b(\d{1,2})[./](\d{1,2})\b", txt):
        try:
            x = dt.date(t0.year, int(m), int(d))
        except ValueError:
            continue
        if x > t0 + dt.timedelta(days=2):
            continue
        best = x if best is None or x > best else best
    return best


# Pediatrics rows only (05.12.2026): a decimal copied from the doc ('BW: 1.12 kg', 'CRP = 3.12', 'Wt 3.12kg') is not a
# dd.mm date when a unit follows it immediately and the unit ends the text, a segment ('/') or runs into a digit, or
# when a weight or lab label with ':' or '=' comes before it; never when a year follows ('03.12.2026' is a date).
_PEDS_UNIT_AFTER = re.compile(r"\s?(?:kg|g|gr|grams?|mg|mcg|mmol|meq|mEq|L|dL|dl|%|cm|mm|mL|ml|cc|kcal)(?=\s*$|\s*/|\d)", re.M)  # not U: '3.12 U/S abd' is a date
_PEDS_LABEL_BEFORE = re.compile(r"\b(?:BW|CW|Wt|W|weight|CRP|PCT|procalcitonin|Hb|Hgb|Hct|Cr|crea\w*|K|Na|Cl|Mg|Ca|Phos\w*|pH|"
                                r"WBC|Plt|INR|PTT|lactate|temp|T|Tmax|bili\w*|alb\w*|glucose|Hgt|BUN|ammonia|TSH|ANC|ESR|"
                                r"HCO3-?|pCO2|pO2|IgG|fibrinogen)\s*[:=]\s*[<>]?\s*$", re.I)


def peds_row_newest(row, today):
    t0 = dt.date.fromisoformat(today); best = None
    txt = (row.get("text") or "") + "\n" + "\n".join(row.get("dated_lines") or [])
    for mt in re.finditer(r"\b(\d{1,2})[./](\d{1,2})\b", txt):
        d, m = mt.groups()
        if "." in mt.group(0) and not re.match(r"[./]\d{2,4}\b", txt[mt.end():]) and (
                _PEDS_UNIT_AFTER.match(txt, mt.end()) or _PEDS_LABEL_BEFORE.search(txt[max(0, mt.start() - 24):mt.start()])):
            continue
        try:
            x = dt.date(t0.year, int(m), int(d))
        except ValueError:
            continue
        if x > t0 + dt.timedelta(days=2):
            continue
        best = x if best is None or x > best else best
    return best


_AGE_RE = re.compile(r"\b(\d{1,3})\s*(?:yo\b|y/o\b|yrs?\b|years?[- ]old\b|year[- ]old\b|[MF]\b)", re.I)


def text_age(text):
    """Age stated in a handoff row or one-liner ('40 Yo', '75F', '80 yo man'), else None."""
    m = _AGE_RE.search(text or "")
    if m and 0 < int(m.group(1)) < 120:
        return int(m.group(1))
    return None


def mrn_norm(v):
    """An MRN with digits only and no leading zeros ('MRN 0012-34' and '1234' compare equal)."""
    return re.sub(r"\D", "", str(v or "")).lstrip("0")


def mrn_differs(a, b):
    """True only when both MRNs are known and differ once normalised to digits."""
    a, b = mrn_norm(a), mrn_norm(b)
    return bool(a and b and a != b)


_SUBYEAR_RE = re.compile(r"^\s*\d+\s*(?:d|w|wks?|mo|mos|days?|weeks?|months?)\b", re.I)


def age_int(v):
    """An AS list age cell as whole years, else None. The FIRST number counts: '72', '72 Y', '72 Years 3 Months',
    '72Y 4M 3D' are 72. An age whose first number carries a day, week or month unit ('15 D', '3 mo') and an age
    under 1 year ('0 Y 10 M') are not comparable year counts: None, and the age stays as given."""
    t = str(v if v is not None else "").strip()
    if not t or _SUBYEAR_RE.match(t):
        return None
    m = re.match(r"^(\d{1,3})(?!\d)", t)
    if not m:
        return None
    n = int(m.group(1))
    return n if 1 <= n < 120 else None


_OL_AGE_RE = re.compile(r"^\W*(\d{1,3})\s*-?\s*(?:yo\b|y/o\b|yrs?\b|years?[- ]old\b|[MF]\b|\?(?=[\s,;.)]|$))", re.I)


def one_liner_age(one_liner):
    """The age prefix of a one_liner ('72M, ...', '72 yo F ...', '72-year-old ...'), else None. Only the prefix counts."""
    m = _OL_AGE_RE.match(one_liner or "")
    return int(m.group(1)) if m and 0 < int(m.group(1)) < 120 else None


def patient_age(rec):
    """Age of a census or state record: today's AS list, else the stored one-liner."""
    a = age_int((rec or {}).get("as_age"))
    if a is not None:
        return a
    return text_age(((rec or {}).get("synth") or {}).get("one_liner", ""))


def age_from_as(census, reg, as_list, full=True):
    """Chris, 30.11.2026: a patient's age always comes from the pharmacy AS list, matched by MRN whenever the MRN is
    known (digits only), else by the name match the AS pass made; it wins over the ward handout, the AMS workbook, the
    service list and the synthesis. Sets rec['age'] and rec['age_source'] ('AS list (MRN)', 'AS list (name)',
    'one-liner', '') on every census record; with no usable AS age the age stays as given (the stored one-liner) and
    the raw AS cell is kept in as_age. When the AS pass did not attach the patient's own MRN row, its facts are taken
    from that row (full: admission date, CrCl, orders, room; else admission date only). A name matched row under
    another MRN gives nothing. Run it after every step that adds census records. Returns the counts."""
    by_mrn = {}
    for p in ((as_list or {}).get("patients") or []):
        m = mrn_norm(p.get("mrn"))
        if m:
            by_mrn.setdefault(m, p)
    n = {"AS list (MRN)": 0, "AS list (name)": 0, "one-liner": 0, "": 0, "replaced": 0, "dropped": 0}
    for pid, rec in census.items():
        st = reg.p.get(pid) or {}
        mrn = mrn_norm(rec.get("mrn") or st.get("mrn"))
        row = by_mrn.get(mrn) if mrn else None
        a, src = None, ""
        if row is not None:
            if mrn_norm(rec.get("as_age_mrn")) != mrn:          # the AS pass attached no row, or another one
                if rec.get("as_age_mrn") and age_int(rec.get("as_age")) not in (None, age_int(row.get("age"))):
                    n["replaced"] += 1
                rec["as_admission"] = row.get("admission_date")
                if full:
                    rec["as_crcl"] = row.get("crcl")
                    rec["as_orders"] = row.get("orders") or []
                    rec["as_standing"] = row.get("standing_drugs") or []
                    rec["as_once_only"] = row.get("once_only", False)
                if row.get("room") and row["room"] != "?":
                    rec["room"], rec["group"], rec["room_source"] = row["room"], row.get("group"), "as"
                if "as" not in rec.setdefault("provenance", []):
                    rec["provenance"].append("as")
                rec["as_age_mrn"] = row.get("mrn")
            rec["as_age"] = row.get("age")
            a = age_int(row.get("age"))
            src = "AS list (MRN)" if a is not None else ""
        elif rec.get("as_age_mrn") and mrn_differs(rec["as_age_mrn"], mrn):
            if str(rec.get("as_age") or "").strip() not in ("", "?"):
                n["dropped"] += 1
            rec["as_age"] = None   # an AS row under another MRN is another patient's age
        elif age_int(rec.get("as_age")) is not None:
            a, src = age_int(rec.get("as_age")), "AS list (name)"
        if a is None:
            a = text_age((st.get("synth") or {}).get("one_liner", ""))
            src = "one-liner" if a is not None else ""
        rec["age"], rec["age_source"] = a, src
        n[src] += 1
    return n


def row_name(name):
    """A handoff row's patient name without trailing care notes ('Jane Doe Uc dr X')."""
    return re.sub(r"\s+(?:uc|cs|c/s|under care|consult|dr\.?)\b.*$", "", (name or "").strip(), flags=re.I) or (name or "")


# Docs that own their patients (05.12.2026: the Pediatrics Handoff is a unit's own doc, like floors and ICU; the
# cardio and neuro docs are second docs whose rows may duplicate an owned patient).
OWN_DOCS = ("floors", "icu", "Pediatrics")


PEDS_DOC = "Pediatrics"
SLOTS = ("floors", "icu", "cardio", "neuro", "peds")   # parse_wards doc slots (in/<slot>.json)


_SEX_WORD = re.compile(r"\b(?:(female|woman|girl|lady)|(male|man|boy|gentleman))\b", re.I)
_SEX_AGE = re.compile(r"^\W*\d{1,3}\s*-?\s*(?:yo\b|y/o\b|yrs?\b|years?[- ]old\b|year[- ]old\b)?\s*([MF])\b", re.I)
_HDR_AGE = re.compile(r"^\W*(\d{1,3})\s*-?\s*(?:yo\b|y/o\b|yrs?\b|years?[- ]old\b|year[- ]old\b|[MF]\b)", re.I)


def sex_of(text):
    """'M' or 'F' from the leading header of a one-liner or ward row: an age with M or F ('34M', '35 yo F'), or the
    words male, man, boy / female, woman, girl before its first comma, semicolon, bracket or 'with'; else None."""
    t = (text or "")[:60]
    m = _SEX_AGE.match(t)
    if m:
        return m.group(1).upper()
    w = _SEX_WORD.search(re.split(r"[,;(]|\bwith\b", t, maxsplit=1)[0])
    return ("F" if w.group(1) else "M") if w else None


def row_header(row):
    """A ward row's leading header: the HDR cell, else the row text without a leading 'HDR:' label or the row name."""
    h = ((row.get("cells") or {}).get("HDR") or row.get("text") or "").strip()
    h = re.sub(r"^HDR:\s*", "", h)
    n = (row.get("name") or "").strip()
    return h[len(n):] if n and h.lower().startswith(n.lower()) else h


def header_age(row):
    """The age at the start of a ward row's leading header ('58 yo, CAP', '61M'), else None; nothing further in."""
    m = _HDR_AGE.match(row_header(row))
    return int(m.group(1)) if m and 0 < int(m.group(1)) < 120 else None


def age_fact(a, b):
    if a is None or b is None:
        return "age %s and %s: unknown" % ("?" if a is None else a, "?" if b is None else b)
    return "age %d and %d: %s" % (a, b, "within a year" if abs(a - b) <= 1 else "differ")


def sex_fact(a, b):
    if not a or not b:
        return "sex %s and %s: unknown" % (a or "?", b or "?")
    return "sex %s and %s: %s" % (a, b, "agree" if a == b else "differ")


def mrn_fact(a, b):
    if mrn_norm(a) and mrn_norm(b):
        return "MRNs %s" % ("equal" if mrn_norm(a) == mrn_norm(b) else "differ (%s and %s)" % (a, b))
    return "MRN not compared (%s and %s)" % (a or "?", b or "?")


PHON_CAP = 30   # at most this many 'phonetic candidate' lines per run (review of PR 54); the rest are counted
_PH_REC = re.compile(r"^phonetic candidate: '(.*?)' ~ (P\d+) ")
_PH_ROW = re.compile(r"^phonetic candidate: ward row '(.*?)' \((.*?)\) ~ (?:(P\d+) )?'(.*?)'")


def cap_phonetic(fl, cap=PHON_CAP):
    """The flag list with its 'phonetic candidate' lines deduplicated per (source name, record) pair (the most
    informative line kept), ordered most informative first (ages within a year, sexes agree, MRNs not differing;
    archived records last) and capped at `cap`, then 'phonetic candidate: N more not listed'. They go after every
    other flag; a list without candidates is returned unchanged."""
    other = [f for f in fl if not f.startswith("phonetic candidate:")]
    cands = [f for f in fl if f.startswith("phonetic candidate:")]
    if not cands:
        return fl

    def rank(f):
        return ("archived or removed record" in f, "within a year" not in f, ": agree" not in f, "MRNs differ" in f)

    def key(f):
        m = _PH_REC.match(f) or _PH_ROW.match(f)
        return ("row",) + m.groups() if m and m.re is _PH_ROW else (m.groups() if m else (f,))
    seen, keep = set(), []
    for f in sorted(cands, key=rank):   # sorted() is stable: the run order breaks ties
        k = key(f)
        if k not in seen:
            seen.add(k); keep.append(f)
    more = len(keep) - cap
    return other + keep[:cap] + (["phonetic candidate: %d more not listed" % more] if more > 0 else [])


def ward_lookup(wards, name, room=None, age=None, mrn=None, flags=None, who=None):
    """Find ward rows for a patient by phonetic name, never by room (Gemini/Chris 02.11.2026: rooms change and
    are shared; a room never identifies a patient). A row whose stated age differs from the patient's by more
    than 1 year is another patient with a similar name. `room` is accepted for old callers and ignored.
    Owning doc (OWN_DOCS) wins over cardio/neuro duplicates.
    Pediatrics rows (05.12.2026; every row states an MRN): the same MRN links whatever the name; both MRNs known and
    different never link (a mother and her neonate share a surname, twins share a row name); a row aged under 1 or
    named 'Baby ...' / 'Twin ...' links only by MRN, never by name; otherwise (no MRN on one side) the name rule, and
    a row aged under 1 never links to a patient aged 2 or more. A Pediatrics row counts as an owning-doc row (it may
    set aside a cardio / neuro row) only when it linked by MRN. Rows of the other docs keep the name rule alone.
    flags, who (Chris 08.12.2026, phonetic names; only the per-patient row lookup passes them; who: {"pid", "one_liner",
    "age"} for the flag's facts): when no row matched by MRN or
    by name, each non-Pediatrics row whose name sounds like the patient's (phonetic.phon_match) adds one flag line
    'phonetic candidate: ward row ...: NOT linked, flag only (age ...; sex ...; MRN ...)' to this list. Rows are never
    linked by sound; the roster and synthesis agent resolves a true match through roster.txt."""
    if not wards:
        return []
    hits, pm = [], mrn_norm(mrn)
    for row in wards:
        if row.get("doc") == PEDS_DOC:
            rm = mrn_norm(row.get("mrn"))
            if pm and rm:
                if pm == rm:
                    hits.append((1.0, row, True))
                continue
            ra = row.get("age_years")
            if (ra is not None and ra < 1) or re.match(r"\s*(?:baby|twin)\b", row.get("name") or "", re.I):
                continue  # a neonate or twin row links by MRN only
            if age is not None and age >= 2 and ra is not None and ra < 1:
                continue
        j = name_sim(name, row_name(row.get("name", "")))
        if j >= 0.5:
            hits.append((j, row, False))
    if flags is not None and not hits:
        who = who or {}
        sx, pa = sex_of(who.get("one_liner")), who.get("age", age)
        for row in wards:
            rn = row_name(row.get("name", ""))
            if row.get("doc") != PEDS_DOC and phonetic.phon_match(name, rn):
                flags.append("phonetic candidate: ward row '%s' (%s) ~ %s'%s': NOT linked, flag only (%s; %s; %s)"
                             % (rn, row.get("doc") or "ward", (who["pid"] + " ") if who.get("pid") else "",
                                name, age_fact(header_age(row), pa), sex_fact(sex_of(row_header(row)), sx), mrn_fact(row.get("mrn"), mrn)))
    if age:
        hits = [h for h in hits if h[2] or text_age(h[1].get("text")) is None or abs(text_age(h[1].get("text")) - age) <= 1]
    # A second-doc row (cardio/neuro) with a different admission date from the owning floors/ICU row is another
    # patient with a similar name (27.09.2026: a cardiology bigeminy row, DOA 26/09, attached to a patient
    # admitted 24/09). Near-exact names (>= 0.8) are kept.
    def own(h):
        return h[1].get("doc") in OWN_DOCS and (h[1].get("doc") != PEDS_DOC or h[2])
    own_doa = {h[1]["doa"] for h in hits if own(h) and h[1].get("doa")}
    if own_doa:
        hits = [h for h in hits if own(h) or h[0] >= 0.8
                or not h[1].get("doa") or h[1]["doa"] in own_doa]
    hits.sort(key=lambda h: (-own(h), -h[0]))
    return [h[1] for h in hits]


def ams_lookup(ams, name, mrn, today):
    if not ams:
        return None, "absent"
    toks = name_tokens(name)
    best, score = None, 0.0
    for b in ams:
        if mrn and b.get("mrn") and b["mrn"] == mrn:
            best, score = b, 1.0; break
        j = name_sim(name, b.get("name", ""))
        if j > score:
            best, score = b, j
    if not best or score < 0.5:
        return None, "absent"
    ld = best.get("last_date")
    stale = "stale" if (ld and (dt.date.fromisoformat(today) - dt.date.fromisoformat(ld)).days > 3) else "present"
    return best, stale


def missed_dates(yday, today):
    """Calendar days strictly between the two list dates: the days that had no AS list.

    The baseline is the LAST AS LIST ACTUALLY CONSUMED (state as_snapshot), not the
    calendar's yesterday. When a day had no list the snapshot is not advanced, so the next
    list is compared with the day before, or the day before that, however many were
    missed in a row. The report names those days so nobody reads a two-day delta as one.
    """
    try:
        a, b = dt.date.fromisoformat(yday), dt.date.fromisoformat(today)
    except (TypeError, ValueError):
        return []
    return [(a + dt.timedelta(days=i)).isoformat() for i in range(1, (b - a).days)]


# ---- Membership sources (rule B, Chris 28.11.2026) ----
SIGNOFF = re.compile(r"\bsign(?:ed|ing|s)?[\s-]*(?:off|out)\b", re.I)
EMAIL_SEP = re.compile(r"^===\s*(?:email\s*)?(\d{4}-\d{2}-\d{2}(?:[T ][\d:.]+)?(?:Z|[+-]\d\d:?\d\d)?)\s*(?:===)?\s*$", re.I)
BLOCK_MIN = 3   # roster lines that make a full roster block


def load_updates(paths, today):
    """--update-text files -> (service list dict or None, [{"ts", "text", "quoted"}] update emails). A text file may hold
    several emails, each starting with a line "=== <ISO time>"; text without such a line is an email received today.
    Quoted and forwarded text goes to "quoted" (split_quoted)."""
    svc, emails = None, []
    for f in paths or []:
        try:
            raw = open(f, encoding="utf-8", errors="ignore").read()
        except OSError:
            continue
        if f.endswith(".json"):
            try:
                o = json.loads(raw)
                if isinstance(o, dict) and "patients" in o:
                    svc = o
            except Exception:
                pass
            continue
        cur = {"ts": today + "T00:00:00", "text": []}
        for ln in raw.splitlines():
            m = EMAIL_SEP.match(ln.strip())
            if m:
                if any(x.strip() for x in cur["text"]):
                    emails.append(cur)
                cur = {"ts": m.group(1).replace(" ", "T"), "text": []}
                continue
            cur["text"].append(ln)
        if any(x.strip() for x in cur["text"]):
            emails.append(cur)
    for e in emails:
        e["text"], e["quoted"] = split_quoted(e["text"])
    emails.sort(key=lambda e: e["ts"])
    return svc, emails


QUOTE_HEAD = re.compile(r"^\s*(?:On\s.+wrote:\s*$|-{2,}\s*(?:Forwarded|Original)\s+message|Begin\s+forwarded\s+message|_{8,}\s*$)|"
                        r"\ba\s+écrit\s*:\s*$|\bescribió\s*:\s*$", re.I)
QUOTE_FROM = re.compile(r"^\s*From:\s", re.I)
QUOTE_SENT = re.compile(r"^\s*(?:Sent|Date):\s", re.I)


def split_quoted(lines):
    """(new text, quoted text) of one email (rounds 4 and 5), after HTML unescaping ('&gt;'): everything from a reply
    or forward header on is quoted, and so is every line starting with '>'; quoted text is never read as new and can
    at most raise a question. Headers: 'On ... wrote:' (also wrapped over up to 3 lines), '... a écrit :', '...
    escribió:', '---------- Forwarded message', 'Begin forwarded message', a line of 8 or more underscores, and a
    'From:' line with a 'Sent:' or 'Date:' line within the next 3 (Outlook)."""
    import html
    lines = [html.unescape(ln) for ln in lines]
    new, old, cut = [], [], False
    for i, ln in enumerate(lines):
        if not cut:
            joined = " ".join(x.strip() for x in lines[i:i + 3])
            cut = bool(QUOTE_HEAD.search(ln) or (re.match(r"^\s*(?:On|Le|El)\s", ln) and QUOTE_HEAD.search(joined))
                       or (QUOTE_FROM.match(ln) and any(QUOTE_SENT.match(x) for x in lines[i + 1:i + 4])))
        (old if cut or ln.lstrip().startswith(">") else new).append(ln)
    return "\n".join(new), "\n".join(re.sub(r"^\s*(?:>\s?)+", "", ln) for ln in old)


def _parse_roster_line(s):
    try:
        from email_roster import parse_line
    except Exception:
        return None
    return parse_line(s)


def roster_block(text):
    """Roster lines ('<Room> <Name> [(new)|(UC)] <initials>') in an email; a block when there are at least BLOCK_MIN."""
    out = [p for p in (_parse_roster_line(l) for l in (text or "").splitlines()) if p]
    return out if len(out) >= BLOCK_MIN else []


def latest_block(emails, svc_edit):
    """The roster block of the latest email that carries one and is newer than the service list's last edit."""
    for e in reversed(emails or []):
        b = roster_block(e["text"])
        if b and (not svc_edit or e["ts"] > svc_edit[:19]):
            return {"ts": e["ts"], "lines": b}
    return None


def _fold(t):
    """Lower case, accents dropped as common.norm_name drops them (NFKD; 'Zénéa' = 'Zenea', round 9), apostrophes dropped
    ("Ro'ed" = "Roed", "O'Nettle" = "ONettle"; round 6)."""
    import unicodedata
    t = unicodedata.normalize("NFKD", t or "")
    return "".join(ch for ch in t if not unicodedata.combining(ch)).lower().replace("'", "").replace("\u2019", "")


_TITLE = re.compile(r"^\s*(?:mr|mrs|ms|dr)\.?\s+", re.I)   # round 11: never 'Baby' ('Baby Sora Kettle' is not 'Sora Kettle')


def _clean_name(name):
    """A name without a trailing bracketed tag ('X (UC)') or leading titles ('Mr', 'Mrs', 'Ms', 'Dr'; rounds 10, 11);
    not text: ''."""
    if not isinstance(name, str):
        return ""
    t = re.sub(r"(?:\s*\([^)]*\))+\s*$", "", name)
    while _TITLE.match(t):
        t = _TITLE.sub("", t, count=1)
    return t


def _entry_words(name):
    """Every word of a name, one-letter initials included (round 9: 'Golf J. Will' is not 'Golf Will')."""
    return re.sub(r"[^a-z ]+", " ", _fold(_clean_name(name))).split()


def name_key(name):
    """The exact-match key of a name: common.norm_name (sorted words, accents dropped), else, for a name with no Latin
    letter (Arabic script), its own text with spaces folded; '' for no name."""
    if not isinstance(name, str):
        return ""
    name = _clean_name(name)   # round 11: the key is cleaned like the comparison
    k = norm_name(name)
    return k if k else ("text:" + " ".join(name.split()) if name.strip() else "")


def names_equal(a, b):
    """One name is the other (rounds 8 to 10): the same words in the same order, initials included, accents folded,
    titles and a trailing bracketed tag left out; a name with no Latin letter by its own text, spaces folded."""
    wa, wb = _entry_words(a), _entry_words(b)
    if wa or wb:
        return wa == wb
    ta, tb = " ".join(_clean_name(a).split()), " ".join(_clean_name(b).split())
    return bool(ta) and ta == tb


def _surname(name):
    toks = [t for t in re.sub(r"[^a-z ]+", " ", _fold(name)).split() if len(t) >= 3]
    return toks[-1] if toks else ""


def names_line(line, name, mrn=None):
    """True when an email line names the patient: MRN, or surname plus another name token (spelling variants allowed)."""
    low = _fold(line)
    if mrn and re.search(r"(?<!\d)%s(?!\d)" % re.escape(str(mrn)), low):
        return True
    words = re.sub(r"[^a-z ]+", " ", low).split()
    toks = [t for t in re.sub(r"[^a-z ]+", " ", _fold(name)).split() if len(t) >= 3]
    if len(toks) < 2:
        return False
    from difflib import SequenceMatcher
    def has(t):
        return any(w == t or (len(t) >= 4 and len(w) >= 4 and SequenceMatcher(None, w, t).ratio() >= 0.8) for w in words)
    return has(toks[-1]) and any(has(t) for t in toks[:-1])


ID_EVENT = re.compile(r"\b(?:re-?consulted|consulted|re-?consult\s+requested|(?-i:ID)\s+re-?consult\w*|seen\s+by\s+(?-i:ID)|"
                      r"(?-i:ID)\s+(?:is\s+)?following|re-?involved|we\s+(?:will\s+)?follow(?!\s*-?\s*up))\b", re.I)
NOT_ID_EVENT = re.compile(r"\bno\s+(?-i:ID)\b|\b(?-i:ID)\s+clinic\b|\bconsultant\b|\bconsult\s+note\b|\bnot\s+(?:re-?)?consulted\b|"
                          r"\bno\s+need\b|\bdeclined\b|\bago\b|\bnot\s+involved\b|\bfollow\s*-?\s*up\b|"
                          r"\?|\bif\b|\bto\s+be\b|\bpending\b|\bshould\b|\bnot\b|n't\b|\bneed(?:s|ed)?\b|\blast\s+admission\b|"
                          r"\bprevious\w*\b|\bprior\s+admission\b", re.I)   # round 6: a question, a condition or a past stay is no event
# round 5: when the line names another service, the consult verb must sit next to ID ('ID consulted', 'consulted ID',
# 'ID team re-consulted', 'infectious diseases consulted'); 'consulted ortho' or 'nephrology consulted' is not ours
OTHER_SERVICE = re.compile(r"\b(?:ortho\w*|surg\w*|nephro\w*|psych\w*|cardio\w*|neuro\w*|GI|gastro\w*|pulm\w*|chest|heme\w*|"
                           r"hemato\w*|onc\w*|endo\w*|derm\w*|urolog\w*|uro|ENT|plastic\w*|vascular|ICU|OB|gyn\w*|rheum\w*|"
                           r"hepato\w*|palliative|pain|PT|physio\w*|cardiac|thoracic|renal)\b", re.I)
ID_NEAR = re.compile(r"(?:(?-i:\bID\b)|\binfectious\s+diseases?\b)(?:\s+team)?\s*:?\s*(?:was\s+|is\s+|has\s+been\s+)?"
                     r"(?:re-?consult\w*|consulted|following|re-?involved)|\b(?:re-?consult\w*|consulted|seen\s+by)\s+(?:the\s+)?"
                     r"(?:(?-i:ID)\b|infectious)", re.I)


def is_id_event(ln):
    """A real ID event on the line (round 5): a consult verb, no veto ('no ID', 'not involved', 'ago', 'follow up',
    'consultant', 'consult note', 'ID clinic'), and, when another service is named, the verb next to ID."""
    if not ID_EVENT.search(ln) or NOT_ID_EVENT.search(ln):
        return False
    return not OTHER_SERVICE.search(ln) or bool(ID_NEAR.search(ln))


def name_in_order(text, name, mrn=None):
    """True when every token of the patient's name (2 letters or more) is written in the text in the record's order,
    exactly (round 5: 'Hollow Alec' is not 'Alec Hollow'), or the MRN is."""
    if mrn and re.search(r"(?<!\d)%s(?!\d)" % re.escape(str(mrn)), text or ""):
        return True
    toks = [t for t in re.sub(r"[^a-z ]+", " ", _fold(name)).split() if len(t) >= 2]
    words, i = re.sub(r"[^a-z ]+", " ", _fold(text)).split(), 0
    for w in words:
        if i < len(toks) and w == toks[i]:
            i += 1
    return bool(toks) and i == len(toks)


def surname_exact(ln, name, known=()):
    """True when the line carries the patient's surname exactly; False when it carries it only by a near spelling;
    None when another known patient's surname is on the line exactly and this one's only by a near spelling (round 4:
    'Alec Hollows' is never 'Alec Hollow')."""
    words = set(re.sub(r"[^a-z ]+", " ", _fold(ln)).split())
    sur = _surname(name)
    if not sur or sur in words:
        return True
    own = norm_name(name)
    if any(norm_name(k) != own and _surname(k) in words and names_line(ln, k) for k in known):
        return None
    return False


def id_event_line(text, name, mrn=None, known=()):
    """A line naming the patient (exact surname) with a consult verb (consulted, re-consulted, re-consult requested,
    seen by ID, ID following, re-involved, we follow), no negation ('no ID issues', 'consultant aware', 'consult note',
    'ID clinic') and no discharge or sign-off word, else None (round 4)."""
    for ln in (text or "").splitlines():
        if ln.strip() and is_id_event(ln) and not SIGNOFF.search(ln) and not DC_WORD.search(ln) \
                and names_line(ln, name, mrn) and name_in_order(ln, name, mrn):
            return ln
    return None


def named_for_id(text, name, mrn=None, known=()):
    """An email line that names the patient (exact surname) for ID: a consult verb (id_event_line) or a roster line of
    the ID list '<room> <name> <initials>', with no sign-off or discharge word anywhere on it, else None (round 4)."""
    for ln in (text or "").splitlines():
        if ln.strip() and not SIGNOFF.search(ln) and not DC_WORD.search(ln) and names_line(ln, name, mrn) \
                and name_in_order(ln, name, mrn) and (is_id_event(ln) or _parse_roster_line(ln)):   # a roster line of the ID list counts
            return ln
    return None


def parse_line_room(line):
    p = _parse_roster_line(line or "")
    if p and p.get("room") and p["room"] != "?":
        room, grp, _ = parse_bed(p["room"])
        return room, grp
    return None


def same_words(name, rec):
    """The name is the record's name or an alias (names_equal; rounds 8 to 10, Arabic script included)."""
    return any(names_equal(name, a) for a in [rec.get("name", "")] + (rec.get("aliases") or []))


def svc_resolve(q, recs):
    """The ONE registry record a service list entry names (round 8): ('one', pid), ('amb', [pids]) or ('none', why).
    A pid decides (lenient form: 'p6', '6', ' P0006 '), unless the entry's name and MRN both contradict that record (then
    ambiguous: a question); else the MRN (two set MRNs only; an entry with an MRN never matches by name); else the name,
    every token the same and in the same order. More than one record: ambiguous, nobody is removed."""
    qp, qm = _pid(q.get("pid")), mrn_norm(q.get("mrn"))
    raw = q.get("name").strip() if isinstance(q.get("name"), str) else ""
    qn = bool(raw and _clean_name(raw).strip())
    def name_is(r):
        return qn and same_words(raw, r)
    def pick(hits, why):
        return ("one", hits[0]) if len(hits) == 1 else ("amb", hits[:4]) if hits else ("none", why)
    if qp:
        if qp not in recs:
            return "none", "pid %s is no record" % qp
        r, rm = recs[qp], mrn_norm(recs[qp].get("mrn"))
        if qm and rm and qm == rm:
            return "one", qp   # the MRN confirms the pid
        if (qm and rm and qm != rm) or (qn and not name_is(r)):   # round 10: another MRN always asks
            # round 9: a pid whose record carries another name (a stale or reused pid) or another MRN: ask
            return "amb", [qp] + [k for k, x in recs.items() if k != qp and ((qm and mrn_norm(x.get("mrn")) == qm) or name_is(x))][:3]
        return "one", qp
    if qm:
        return pick([k for k, x in recs.items() if mrn_norm(x.get("mrn")) == qm], "MRN %s is no record" % qm)
    if qn:
        return pick([k for k, x in recs.items() if name_is(x)], "name '%s' is no record" % raw)
    return "none", "no pid, MRN or name"


def resolve_removals(extra, recs):
    """Index the checked removal sources by the one record each names (svc_resolve): removed_by, listed_by, undated_by,
    amb_by (pid -> entries); entries that name no record go to extra['bad'] for the [note]."""
    for k in ("removed_by", "listed_by", "undated_by", "amb_by"):
        extra[k] = {}
    for key, src in (("removed_by", extra.get("removed") or []), ("undated_by", extra.get("undated_q") or [])):
        for q in src:
            kind, v = svc_resolve(q, recs)
            if kind == "one":
                extra[key].setdefault(v, []).append(q)
            elif kind == "amb":
                for pid in v:
                    extra["amb_by"].setdefault(pid, []).append(q)
            else:
                extra.setdefault("bad", []).append("a removed entry (%s) names no record: %s" % (_pid(q.get("pid")) or q.get("name") or "?", v))
    for q in extra.get("patients") or []:
        kind, v = svc_resolve(q, recs)
        if kind == "one":
            extra["listed_by"].setdefault(v, []).append(q)
    for n in extra.get("notes") or []:
        if n["pid"] not in recs:
            extra.setdefault("bad", []).append("an app final note for %s, which is no record" % n["pid"])
    return extra


def _in_block(line_name, rec_name):
    """A roster line names the record: whole-name similarity, or the same surname with a close first name
    (Fatma, Fatima, Fatme)."""
    if name_sim(line_name, rec_name) >= 0.5:
        return True
    from difflib import SequenceMatcher
    def toks(n):
        return [t for t in re.sub(r"[^a-z ]+", " ", (n or "").lower()).split() if len(t) >= 3]
    a, b = toks(line_name), toks(rec_name)
    if len(a) < 2 or len(b) < 2:
        return False
    r = lambda x, y: SequenceMatcher(None, x, y).ratio()
    return r(a[-1], b[-1]) >= 0.8 and r(a[0], b[0]) >= 0.7


def _parse_ts(v):
    """A timestamp as an aware datetime in UTC (a time with no zone is read as UTC), else None (ints, junk)."""
    if not isinstance(v, str) or not v.strip():
        return None
    try:
        d = dt.datetime.fromisoformat(v.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)


def _after(a, b):
    """True when time a is after time b, both parsed as datetimes (round 6); False when either does not parse."""
    x, y = _parse_ts(a), _parse_ts(b)
    return bool(x and y and x > y)   # an unparseable time is no time (round 6)


try:
    from zoneinfo import ZoneInfo
    BEIRUT = ZoneInfo("Asia/Beirut")
except Exception:   # no tz database: Beirut's winter offset
    BEIRUT = dt.timezone(dt.timedelta(hours=2))


def _local_date(at):
    """The Beirut date (YYYY-MM-DD) of a timestamp (round 8: '...T01:00:00+02:00' is that day in Beirut), else ''."""
    d = _parse_ts(at)
    return d.astimezone(BEIRUT).date().isoformat() if d else ""


def _beirut_midnight(day):
    """Midnight starting `day` (YYYY-MM-DD) in Beirut, as an aware datetime."""
    return dt.datetime.combine(dt.date.fromisoformat(day), dt.time(0), BEIRUT)


def _hhmm(at):
    d = _parse_ts(at)
    return d.strftime("%H:%M UTC %d/%m") if d else (str(at)[:10] or "?")


def removal_cause(rec, pid, svc, emails, block, extra=None, known=(), asks=None):
    """Why a known patient leaves the ID list today: (cause, removed_at) or (None, None). Ask-only free text (Chris
    10.12.2026): only a fellow removal removes: removed[] of today's or another service list file read since the last run
    (unless a patients[] of any file lists them again after it), or an app edit 'Final note on leaving the ID list'
    (`extra`: load_removals). Update email text never removes: a discharge or sign-off line naming them, quoted text
    naming them so, or a full roster block that omits them adds one question to `asks`. A later email naming them for ID
    after a fellow removal does not cancel it: a question too. An app final note with no date is a question."""
    extra = extra or {"removed": [], "patients": [], "notes": [], "undated": []}
    if "removed_by" not in extra:
        resolve_removals(extra, {pid: rec})
    nm, mr = rec.get("name") or "", rec.get("mrn")
    asks = asks if asks is not None else []
    def ask(ts, ln, why):
        if not asks:
            asks.append({"ts": ts or "", "line": _quote(ln), "why": why})
    def back(at):   # listed again, in any file read, after the removal (entries that name this record only)
        return any(_after(p.get("updated_at"), at) for p in extra.get("listed_by", {}).get(pid, []))
    def later_id(at):
        rt, day = _parse_ts(at) if isinstance(at, str) and "T" in at else None, str(at or "")[:10]
        for e in reversed(emails or []):
            ln = id_event_line(e["text"], nm, mr, known)   # a consult verb; a roster line of the list is not one here
            if not ln:
                continue
            et = _utc(e["ts"])
            if (et and rt and et <= rt) or (not (et and rt) and day and e["ts"][:10] < day):
                continue
            ask(e["ts"], ln, "removed on the app at %s, later email mentions ID: re-add?" % _hhmm(at))
            return
    if extra.get("amb_by", {}).get(pid):   # round 8: an entry that fits more than one record removes nobody
        ask("", "removed in the service list: the entry fits more than one patient",
            "removed entry fits more than one patient: is it this one?")
        return None, None
    for q in extra.get("removed_by", {}).get(pid, []):
        if not back(q.get("removed_at")):
            at = q.get("removed_at") if isinstance(q.get("removed_at"), str) else ""
            later_id(at)
            return "removed by a fellow in the service list (%s)" % (_local_date(at) or "no date"), at
    for n in extra["notes"]:
        if n["pid"] == pid and not back(n["at"]):
            later_id(n["at"])
            return "removed by a fellow in the app (final note %s)" % _local_date(n["at"]), n["at"]
    if pid in extra.get("undated", []):
        ask("", "app final note on leaving the ID list, no date", "final note with no date: remove from the list?")
    if extra.get("undated_by", {}).get(pid):
        ask("", "removed in the service list, no time", "removed with no time: remove from the list?")
    for e in reversed(emails or []):
        for ln in e["text"].splitlines():
            if dc_mention(ln, nm, mr, known):
                ask(e["ts"], ln, "discharged or signed off? remove from the list?")
        for ln in (e.get("quoted") or "").splitlines():
            if dc_mention(ln, nm, mr, known) or (is_id_event(ln) and names_line(ln, nm, mr) and _about(ln, nm, mr, known)):
                ask(e["ts"], "(quoted) " + ln, "quoted text mentions them: remove from the list?")
    if block and not any(_in_block(l["name"], a) for l in block["lines"] for a in [rec.get("name", "")] + rec.get("aliases", [])):
        ask(block["ts"], "not in the full roster block of the update email", "omitted from the roster block: remove from the list?")
    return None, None


def _quote(ln):
    """An email line for a question: short, no dose, no dash (round 6)."""
    t = re.sub(r"\b\d+(?:\.\d+)?\s*(?:mg|g|gm|mcg|ug|iu|units?|ml|mmol)\b(?:\s*(?:q\d+h|bid|tid|qid|od|bd|iv|po|im|sc))*", " ", ln or "", flags=re.I)
    t = re.sub(r"\s+", " ", re.sub(r"[\u2010-\u2015-]+", " ", t)).strip()
    return t[:100] + ("..." if len(t) > 100 else "")


# ---- Leaving for good (Chris 10.12.2026): ask-only free text ----
# An update email line naming a patient with a discharge, sign-off or departure word never removes anyone: it is one
# [membership] question. The name must be the patient's (exact matching) so the questions are few and correct.
DC_WORD = re.compile(r"\b(?:discharg\w*|d/?c(?:'?e?d\b|\s+home)|went\s+home|going\s+home|passed\s+away|expired|"
                     r"left\s+the\s+hospital|left\s+(?:AMA|against)|home\s+today|off\s+our\s+list)|" + SIGNOFF.pattern, re.I)
DC_LIST = re.compile(r"^\s*(?:discharged|d/?c'?e?d|(?:ID\s+)?signed\s+(?:off|out))(?:\s+(?:today|yesterday|overnight|this\s+morning))?"
                     r"\s*:\s*(.+)$", re.I)
DC_SPLIT = re.compile(r"[;,]|\.(?=\s|$)|\s-\s|\b(?:and|but|while|vs)\b", re.I)


def _name_words(name):
    return [t for t in re.sub(r"[^a-z ]+", " ", _fold(name)).split() if len(t) >= 2]


def _about(ln, name, mrn=None, known=()):
    """The line is about THIS patient: their name in order (or MRN); never when another known patient's name is there
    in order and theirs is not ('Hollow Alec' is not 'Alec Hollow'); else their exact surname (not a near spelling)."""
    own = set(_name_words(name))
    others = [k for k in known if norm_name(k) != norm_name(name) and len(_name_words(k)) >= 2 and name_in_order(ln, k)]
    if any(own < set(_name_words(k)) for k in others):   # 'Baby of Mayo Kettle' is about the baby, not 'Mayo Kettle'
        return False
    if name_in_order(ln, name, mrn):
        return True
    if others:
        return False
    return surname_exact(ln, name, known) is True


def dc_mention(ln, name, mrn=None, known=()):
    """True when an update email line mentions THIS patient with a discharge, sign-off or departure word in the same
    clause (';', ',', '.', ' - ', and, but, while, vs split it; a clause that is the name alone goes with the next), or
    on a line naming no other known patient. 'Discharged (today): X, Y' takes each listed name for itself."""
    if not ln.strip() or not DC_WORD.search(ln):
        return False
    ln = re.sub(r"^\s*(?:>\s?)+", "", ln)
    m = DC_LIST.match(ln)
    if m:
        nw = set(t for t in _name_words(name) if len(t) >= 3)
        for t in (x.strip(" .:") for x in re.split(r"[,;]|\band\b", m.group(1))):
            if t and (name_in_order(t, name, mrn) or (nw & set(_name_words(t)) and not any(
                    norm_name(k) != norm_name(name) and name_in_order(t, k) for k in known))):
                return True
        return False
    if not names_line(ln, name, mrn) or not _about(ln, name, mrn, known):
        return False
    toks = set(_name_words(name))
    parts, i, clauses = [c for c in DC_SPLIT.split(ln) if c and c.strip()], 0, []
    while i < len(parts):
        c = parts[i]
        if names_line(c, name, mrn) and not [w for w in _name_words(c) if w not in toks] and i + 1 < len(parts):
            c, i = c + " " + parts[i + 1], i + 1
        clauses.append(c); i += 1
    if any(names_line(c, name, mrn) and DC_WORD.search(c) for c in clauses):
        return True
    return not any(norm_name(k) != norm_name(name) and names_line(ln, k) for k in known)


REMOVAL_REASONS = ("removed by a fellow", "update email", "omitted from the full roster block", "absent from every source")
LEGACY_REASON = "not on today's ID Active Patients list"   # an older state's archive reason: no cause on file
_REASON_DATE = re.compile(r"(\d{4}-\d{2}-\d{2})")


def removal_date(rec):
    """The date a removed record left the ID list (YYYY-MM-DD): the date its removal reason carries (removed_at of
    the service list or the app note, the email's date), else the archive date (a drop for absence, a removal with no
    date); None when the record was never removed (off-list only: a handoff Cs ID row or AS therapy)."""
    if rec.get("archived") and (rec.get("archived_reason") or "").strip() in ("", LEGACY_REASON):
        # rounds 12, 13: no reason on file (None, empty, or the old roster-era reason) = an unknown removal cause, read as
        # a removal on its archive date (never rule B)
        return rec["archived"]
    rs = rec.get("archived_reason") or ""
    if rs.startswith(REMOVAL_REASONS):
        m = _REASON_DATE.search(rs)
        return m.group(1) if m else rec.get("archived")
    return None


# round 16: the questions that say 'kept off the list' (dropped once a later step re-enters the record), and those the
# different-MRN question replaces
# round 17: a name check stays (the swapped-name row may be another patient), with or without a re-entry
MEMOS = ("asked_reentry", "asked_roster", "asked_transfer", "asked_byname", "asked_mrn")   # once-per-removal memos
MEMO_OF_KIND = {"roster": "asked_roster", "doa_transfer": "asked_transfer", "reentry": "asked_reentry", "reentry_name": "asked_byname",
                "reentry_mrn": "asked_mrn"}   # round 19: the question kind each memo stands for
KEPT_OFF_KINDS = ("roster", "email", "as_nodate", "reentry", "reentry_name", "doa_transfer", "reentry_mrn")
SUPERSEDED_BY_REENTRY = ("roster", "email", "as_nodate")
NAME_CHECK_FLAG = "does not carry the record's name words"


def _flag_of(f, pid, what):
    """Round 17: True for a 'kept off' flag of this record (roster, email, AS date, handoff), never a name-check flag."""
    return (what == "kept" and f.startswith("not re-entered: ") and NAME_CHECK_FLAG not in f
            and (f.startswith("not re-entered: %s " % pid) or "(%s)" % pid in f))


def _row_key(x):
    """A stable sort key for a handoff row: the outcome never depends on doc or row order (round 15)."""
    r = x["row"]
    return (r.get("doc") or "", r.get("room") or "", r.get("name") or "", r.get("text") or "", x["mrn"])


def handoff_decide(evs, rec_mrn):
    """Round 15: ONE decision for a removed record from the evidence of all its handoff rows, in priority order:
    1 any row under a DIFFERENT MRN (both known): kept off, one reentry_mrn question;
    2 else a dated ID consult line after the removal (any row): re-entry;
    3 else a DOA after the removal on a row that tells of no transfer: re-entry, unless the record has an MRN that no
      row carries (then kept off, one reentry_name question);
    4 else a DOA on a transfer row: kept off, one doa_transfer question;
    5 else (same stay or undated tag): kept off, one reentry question.
    Returns (kind, the deciding row's evidence); the deciding row is the first by _row_key among those that qualify."""
    evs = sorted(evs, key=_row_key)
    diff = [x for x in evs if rec_mrn and x["mrn"] and x["mrn"] != rec_mrn]
    if diff:
        return "reentry_mrn", diff[0]
    cl = [x for x in evs if x["cl"]]
    if cl:
        return "reenter_cl", cl[0]
    doa = [x for x in evs if x["doa"] and not x["transfer"]]
    if doa:
        if rec_mrn and not any(x["mrn"] == rec_mrn for x in evs):
            return "reentry_name", doa[0]
        return "reenter_doa", doa[0]
    tr = [x for x in evs if x["transfer"]]
    if tr:
        return "doa_transfer", tr[0]
    return "reentry", evs[0]


def _pid(v):
    """A pid as the registry writes it: 'P0002'; an integer 2 becomes 'P0002' (round 7)."""
    if isinstance(v, bool):
        return ""
    if isinstance(v, int):
        return "P%04d" % v
    if not isinstance(v, str):
        return ""
    m = re.match(r"^\s*[Pp]?\s*0*(\d{1,6})\s*$", v)   # round 8: 'p6', '6', ' P0006 ', 'p0006'
    return "P%04d" % int(m.group(1)) if m else v.strip()


def load_removals(svc_paths, edits_path, cutoff, today=None, svc_today=None):
    """Every removal the run reads (Chris 10.12.2026, 'every removal since the last run'), checked the same way for
    today's service list (`svc_today`, the dict) and the other files since the last run (`svc_paths`), plus the app
    edit files whose Plan starts 'Final note on leaving the ID list' (any pid). A removal counts from `cutoff` (the start
    of the last run's day) to the end of tomorrow: an older one was read by an earlier run (reading it again would remove
    a patient who came back since), a later one is an error. A removed[] entry or note with no usable time is a question
    ('undated'), never a removal. Malformed files and entries are read as absent and named in `bad` for a [note]."""
    out = {"removed": [], "patients": [], "notes": [], "undated": [], "undated_q": [], "bad": []}
    lo = _beirut_midnight(cutoff[:10]) if cutoff else None   # the start of the last run's day, Beirut time (round 8)
    hi = _beirut_midnight((dt.date.fromisoformat(today) + dt.timedelta(days=2)).isoformat()) if today else None
    def in_window(at):
        d = _parse_ts(at)
        return bool(d) and (lo is None or d >= lo) and (hi is None or d < hi)
    def future(at):
        d = _parse_ts(at)
        return bool(d and hi is not None and d >= hi)
    srcs = [("today's service list", svc_today)] if svc_today is not None else []
    for f in svc_paths or []:
        try:
            srcs.append((os.path.basename(f), jload(f)))
        except Exception:
            out["bad"].append("%s (unreadable)" % os.path.basename(f))
    for name, o in srcs:
        if not isinstance(o, dict):
            out["bad"].append("%s (not a service list)" % name)
            continue
        pl, rl = o.get("patients") or [], o.get("removed") or []
        if not isinstance(pl, list) or not isinstance(rl, list):
            out["bad"].append("%s (patients or removed not a list)" % name)
            pl, rl = pl if isinstance(pl, list) else [], rl if isinstance(rl, list) else []
        def named(q, what):   # round 10: a name that is not text reads as no name, with a [note] naming the file
            if isinstance(q, dict) and q.get("name") is not None and not isinstance(q.get("name"), str):
                out["bad"].append("%s (%s %s: name is not text)" % (name, what, _pid(q.get("pid")) or "?"))
                return dict(q, name="")
            return q
        out["patients"] += [named(p, "patient") for p in pl if isinstance(p, dict)]
        for q in rl:
            q = named(q, "removed entry")
            if not isinstance(q, dict):
                out["bad"].append("%s (a removed entry that is not an object)" % name)
            elif not _parse_ts(q.get("removed_at")):
                out["undated_q"].append(q)   # round 7: no usable time: a question, never a removal
            elif not in_window(q.get("removed_at")):
                if future(q.get("removed_at")):
                    out["bad"].append("%s (%s removed in the future: %s)" % (name, _pid(q.get("pid")) or q.get("name") or "?", q.get("removed_at")))
            else:
                out["removed"].append(q)
    if edits_path and os.path.exists(edits_path):
        try:
            eds = jload(edits_path)
        except Exception:
            eds = None
        eds = eds.get("edits") if isinstance(eds, dict) else None
        if not isinstance(eds, list):
            eds = []
            out["bad"].append("%s (not an edits file)" % os.path.basename(edits_path))
        for e in eds:   # round 6: a malformed entry is left out (and named in a [note]), never a crash
            if not isinstance(e, dict) or ("fields" in e and not isinstance(e["fields"], dict)):
                out["bad"].append("%s (%s: malformed edit)" % (os.path.basename(edits_path), _pid((e or {}).get("pid")) if isinstance(e, dict) else "?"))
                continue
            plan = str((e.get("fields") or {}).get("Plan") or "")
            pid = _pid(e.get("pid"))
            if e.get("kind") != "plan" or not pid or not re.match(r"\s*final note on leaving the ID list", plan, re.I):
                continue
            at = e.get("at")
            if not isinstance(at, str) or not _parse_ts(at):
                out["undated"].append(pid)   # an undated final note: a question, not a removal
            elif in_window(at):
                out["notes"].append({"pid": pid, "at": at})
            elif future(at):
                out["bad"].append("%s (%s final note in the future: %s)" % (os.path.basename(edits_path), pid, at))
    return out


def _event_date(d, m, y, t0):
    """dd/mm[/yy[yy]] -> date; with no year, the year that keeps it at most 2 days ahead of today."""
    try:
        if y:
            y = int(y); y = y + 2000 if y < 100 else y
            return dt.date(y, int(m), int(d))
        x = dt.date(t0.year, int(m), int(d))
        return x if x <= t0 + dt.timedelta(days=2) else dt.date(t0.year - 1, int(m), int(d))
    except ValueError:
        return None


TRANSFER = re.compile(r"\btransferr?\w*\b|\bfrom\s+(?:the\s+)?(?:ICU|CCU|CSU|SICU|MICU|floor|ward|ER|ED|OR)\b|"
                      r"\bto\s+(?:the\s+)?(?:floor|ward|ICU|CCU|CSU)\b|\bstep-?down\b", re.I)


def row_doa(row, today):
    """The handoff row's own admission date (DOA) as a date, else None."""
    m = re.match(r"\s*(\d{1,2})[./-]\s?(\d{1,2})(?:[./-]\s?(\d{2,4}))?", row.get("doa") or "")
    return _event_date(m.group(1), m.group(2), m.group(3), dt.date.fromisoformat(today)) if m else None


from parse_wards import ATTENDINGS as _ATTENDINGS  # noqa: E402  the ID attendings, one list (parse_wards)
_ID = r"(?-i:ID)(?![A-Za-z])"
ID_CONSULT_LINE = re.compile(r"\bC[sS]\.?\s*:?\s*" + _ID + r"|\b" + _ID + r"\s+(?:was\s+|is\s+|re-?)?(?:re-?)?consult(?:ed|s|ation)?\b|"
                             r"\b(?:re-?)?consult(?:ed|s)?\s+(?:to\s+|with\s+|by\s+)?" + _ID + r"|\bre-?consult(?:ed|s|ation)?\b.*\b" + _ID +
                             r"|\bseen\s+by\s+" + _ID + r"|\bC[sS]\.?\s*(?:Dr\.?\s*)?" + _ATTENDINGS, re.I)
ID_OFF_LINE = re.compile(r"\b" + _ID + r"\s*(?:\(\s*off\s*\)|off\b|signed|d/c\b|stopped|cleared|done)|" + SIGNOFF.pattern +
                         r"|\b(?:d/c|stopped|no)\s+" + _ID, re.I)


CONSULT_VERB = re.compile(r"\b(?:re-?consult\w*|consulted|consult\s+requested|seen\s+by\s+" + _ID + r")", re.I)
_DATE_RX = re.compile(r"(?<![\d/.])(\d{1,2})[./](\d{1,2})(?:[./](\d{2,4}))?(?![\d])")
_GAP_OK = {"on", "at", "since", "dated", "requested", "again", "today"}
_LINE_HEAD = re.compile(r"^\s*(?:[A-Za-z]+\s+){0,2}?\(?(\d{1,2})[./](\d{1,2})(?:[./](\d{2,4}))?\)?\s*:")


def consult_line_date(row, after, today):
    """The newest date of a handoff line (cells 1 to 5, never the cell 0 tags) that states an ID consult and is dated
    after `after` (YYYY-MM-DD). Round 3: a line with a sign-off anywhere never counts; the date must sit right next to
    the consult phrase in the same clause (',', ';', '.', ' / ' split), with only 'on', 'at', 'since', 'dated',
    'requested', 'again', 'today' between them (no other word, no 'Cs <service>' tag, no second date): '09/12: ID
    consulted again', 'Cs ID 09/12 for new fever', 'ID consult requested 09/12'; a phrase followed by '?' or in a clause
    with 'if' or 'pending' is no consult. A line led by a date ('NF 09/12: ...') dates a consult verb anywhere in it
    (consulted, re-consulted, consult requested, seen by ID; never the bare tag). The DOA never counts. Date or None."""
    t0, best = dt.date.fromisoformat(today), None
    def take(d, m, y):
        nonlocal best
        x = _event_date(d, m, y, t0)
        if x and x <= t0 + dt.timedelta(days=2) and x.isoformat() > after and (best is None or x > best):
            best = x
    for line in re.split(r"\n| / ", row.get("text") or ""):
        line = re.sub(r"^\s*[A-Z]+:\s", "", line)   # the cell label of the row text ('SYNTHESIS: ')
        if ID_OFF_LINE.search(line):
            continue
        head = _LINE_HEAD.match(line)
        for seg in re.split(r"[;,]|(?<=\.)\s+", line):
            if "?" in seg or re.search(r"\b(?:if|pending)\b", seg, re.I):   # round 6: a question anywhere in the clause
                continue
            cms = [cm for cm in ID_CONSULT_LINE.finditer(seg) if not re.match(r"\s*\?", seg[cm.end():])]
            if not cms:
                continue
            if head and any(CONSULT_VERB.search(seg[cm.start():cm.end() + 12]) or CONSULT_VERB.search(cm.group(0)) for cm in cms):
                take(*head.groups())
            for mt in _DATE_RX.finditer(seg):
                if re.search(r"DOA\W{0,3}$", seg[:mt.start()], re.I):
                    continue
                for cm in cms:
                    gap = seg[cm.end():mt.start()] if mt.start() >= cm.end() else seg[mt.end():cm.start()] if mt.end() <= cm.start() else None
                    if gap is None or "?" in gap or _DATE_RX.search(gap) or re.search(r"\bC[sS]\b", gap):
                        continue
                    if all(w.lower() in _GAP_OK for w in re.findall(r"[A-Za-z0-9]+", gap)):
                        take(*mt.groups())
                        break
    return best


ABSENT_K = 2   # complete runs in a row absent from every source before a patient is dropped (Chris 10.12.2026)


ADULT_SLOTS = ("floors", "icu", "cardio", "neuro")
SLOT_KEEP = 0.6   # a slot read with fewer rows than this share of its rows on the last complete run is a short read


def _utc(ts):
    """An ISO time with a zone ('Z', '+00:00') as an aware datetime, else None (a time with no zone is not compared)."""
    try:
        d = dt.datetime.fromisoformat(str(ts or "").strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else None


def _slot(wstats, s):
    """One slot of parse_wards --stats, cleaned: {"status": str, "rows": int} (a malformed file never crashes)."""
    st = wstats.get(s) if isinstance(wstats, dict) and isinstance(wstats.get(s), dict) else {}
    rows = st.get("rows")
    return {"status": st.get("status") if isinstance(st.get("status"), str) else "missing",
            "rows": rows if isinstance(rows, int) and not isinstance(rows, bool) else 0}


def slot_ok(st, hist):
    """One handoff doc counts as read for the absence count (round 4): its file was present and it gave at least
    SLOT_KEEP of the median of its last 3 runs' rows (whatever its 'looks failed' flag); with no history, any rows. The
    history follows the doc, so a doc that shrinks for good passes again after two runs."""
    rows = st["rows"]
    if st["status"] not in ("read", "failed") or rows <= 0:
        return False
    h = sorted(x for x in (hist or []) if isinstance(x, int))
    return not h or rows >= SLOT_KEEP * h[len(h) // 2]


def ward_complete(wstats, hist=None, prev_adult=None):
    """({slot: read?}, adult docs all read, Pediatrics Handoff read too) for a complete run (Chris 10.12.2026); `hist`:
    rows per slot on the last runs while someone is being counted; `prev_adult`: the adult docs' rows on the last run
    (run_stats), which also gates a run with no slot history (a truncated doc on the first absent run does not pass).
    An adult patient needs the four adult docs, a paediatric patient the Pediatrics Handoff too."""
    if not isinstance(wstats, dict) or not wstats:
        return {}, False, False
    hist = hist if isinstance(hist, dict) else {}
    ok = {s: slot_ok(_slot(wstats, s), hist.get(s) if isinstance(hist.get(s), list) else None) for s in SLOTS}
    if isinstance(prev_adult, int) and prev_adult and not any(hist.get(s) for s in ADULT_SLOTS):
        tot = sum(_slot(wstats, s)["rows"] for s in ADULT_SLOTS)
        if tot < SLOT_KEEP * prev_adult:   # the docs marked failed take the blame, else all four
            bad = [s for s in ADULT_SLOTS if _slot(wstats, s)["status"] != "read"] or list(ADULT_SLOTS)
            ok.update({s: False for s in bad})
    adult = all(ok[s] for s in ADULT_SLOTS)
    return ok, adult, adult and ok["peds"]


def delta_baseline(state, last_delta_sent):
    """The AS list the delta is taken against.

    Default: the last list consumed (as_snapshot). If the caller says which day's delta
    report was last actually sent, use the newest stored list dated on or before that day,
    so that a day whose delta never went out (no list, or a run that died before the send)
    is folded into today's report. as_history holds the last few lists for this.
    """
    snap = state.get("as_snapshot")
    if not last_delta_sent:
        return snap
    try:
        sent = parse_date(last_delta_sent)
    except Exception:
        return snap
    cands = [h for h in (state.get("as_history") or []) if (h.get("list_date") or "9999") <= sent]
    if snap and (snap.get("list_date") or "9999") <= sent:
        cands.append(snap)
    if not cands:
        return snap
    return max(cands, key=lambda h: h.get("list_date") or "")


def compute_delta(as_today, as_yday):
    if not as_today or not as_yday:
        return {"computed": False, "reason": "missing today" if not as_today else "no earlier AS list in state"}
    td, yd = as_today.get("list_date"), as_yday.get("list_date")
    if td and yd and td <= yd:  # Chris 01.11.2026: always today's list vs an earlier day's, never the same day
        return {"computed": False, "reason": "same-day comparison refused: list %s vs baseline %s (today's AS list not in yet?)" % (td, yd)}
    # 11.11.2026 (Chris): a patient whose orders yesterday were all once-only was not on yesterday's list in any
    # sense that matters; starting standing therapy today makes them NEW ON LIST, not a change.
    Y = {p["mrn"]: p for p in as_yday["patients"] if not p.get("once_only")}
    T = {p["mrn"]: p for p in as_today["patients"]}
    new = [T[m] for m in T if m not in Y and not T[m].get("once_only")]
    off = [Y[m] for m in Y if m not in T and not Y[m].get("once_only")]
    changes = []
    for m in T:
        if m in Y:
            a, b = set(Y[m].get("standing_drugs", [])), set(T[m].get("standing_drugs", []))
            started, stopped = sorted(b - a), sorted(a - b)
            moved = (Y[m].get("room"), T[m].get("room")) if Y[m].get("room") != T[m].get("room") else None
            if started or stopped or moved:
                changes.append({"mrn": m, "name": T[m]["name"], "room": T[m]["room"], "started": started,
                                "stopped": stopped, "moved": moved})
    return {"computed": True, "yday_date": as_yday.get("list_date"), "today_date": as_today.get("list_date"),
            "missed_dates": missed_dates(as_yday.get("list_date"), as_today.get("list_date")),
            "new": [{"mrn": p["mrn"], "name": p["name"], "room": p["room"], "drugs": p["standing_drugs"]} for p in new],
            "off": [{"mrn": p["mrn"], "name": p["name"], "room": p["room"], "drugs": p.get("standing_drugs", [])} for p in off],
            "changes": changes,
            "counts": {"today": len([p for p in T.values() if not p.get("once_only")]),
                       "yday": len([p for p in Y.values() if not p.get("once_only")]),
                       "new": len(new), "off": len(off), "changed": len(changes)}}


# Orphan guard thresholds. Six genuine orphans out of 27 is a normal morning here, so a
# flat count is useless. What signalled the 08.09.2026 parser fault was the JUMP: orphans
# went 6 -> 11 and ward rows fell 76 -> 62 between two runs of the same four documents.
ORPHAN_FRACTION = 0.40   # absolute ceiling: this many orphans is not a records failure
ORPHAN_JUMP = 4          # rise in orphan count vs the previous run
WARDROW_DROP = 0.15      # fractional fall in parsed ward rows vs the previous run


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("state"); ap.add_argument("as_today"); ap.add_argument("wards"); ap.add_argument("ams"); ap.add_argument("out")
    ap.add_argument("--date", required=True); ap.add_argument("--roster"); ap.add_argument("--allow-orphans", action="store_true",
                    help="proceed past the orphan guard once the ward parse is confirmed sound")
    ap.add_argument("--as-yday")
    ap.add_argument("--as-missing", action="store_true", help="no AS list by 08:00 Beirut (rule C): rooms from --as-yday "
                    "(or the state's last list), no membership change from it, no delta; the state records the missed day")
    ap.add_argument("--update-text", nargs="*", default=[], help="update emails / service list read today: a new-on-list patient named "
                    "or MRN-cited in any of them is known to the service and is not tagged NEW TO SERVICE (Chris, 11.11.2026)")
    ap.add_argument("--orphans-confirmed", help="file, one name per line: orphans confirmed absent from every ward doc")  # OVERLAY_6 4q
    ap.add_argument("--last-delta-sent", help="DD.MM.YYYY from the subject of the newest 'AS List Delta Report' already "
                    "in Gmail; the delta baseline becomes the newest stored AS list on or before that date")
    ap.add_argument("--ward-stats", help="parse_wards --stats output: per doc slot read|missing and rows (orphan guard per doc)")
    ap.add_argument("--service-lists", nargs="*", default=[], help="every other service list file read since the last run: "
                    "their removed[] (from the last run's day on) and patients[] count with today's (Chris 10.12.2026)")
    ap.add_argument("--edits", help="in/edits.json: an app edit whose Plan starts 'Final note on leaving the ID list' from the "
                    "last run's day on removes that pid (Chris 10.12.2026)")
    a = ap.parse_args()
    today = parse_date(a.date)
    os.makedirs(a.out, exist_ok=True)
    state = load_opt(a.state)
    cold = state is None
    if cold:
        state = {"version": 2, "date": None, "next_pid": 1, "patients": {}, "as_snapshot": None, "observations": [], "roster_last": None}
    as_today = load_opt(a.as_today); wards = load_opt(a.wards); ams = load_opt(a.ams)
    adult_rows = [w for w in (wards or []) if w.get("doc") != PEDS_DOC]  # the rows that may change membership
    if a.as_missing:
        as_today = None
    def _clean_orders(lst):   # round 7: a valid_from that is not text is no start date (never a crash)
        for _p in ((lst or {}).get("patients") or []):
            for _o in (_p.get("orders") or []) if isinstance(_p, dict) else []:
                if isinstance(_o, dict) and not isinstance(_o.get("valid_from"), str):
                    _o["valid_from"] = None
    _clean_orders(as_today)
    as_yday = load_opt(a.as_yday) or delta_baseline(state, a.last_delta_sent)
    roster = parse_roster(a.roster) if a.roster and os.path.exists(a.roster) else None
    for _pid0, _r0 in list(state["patients"].items()):   # rounds 11, 12: a malformed record never crashes the run
        if not isinstance(_r0, dict):
            del state["patients"][_pid0]; state.setdefault("_bad_records", []).append("state record %s is not an object: left out" % _pid0)
            continue
        if isinstance(_r0.get("mrn"), int) and not isinstance(_r0.get("mrn"), bool):
            _r0["mrn"] = str(_r0["mrn"])
        elif _r0.get("mrn") is not None and not isinstance(_r0.get("mrn"), str):
            _r0["mrn"] = ""; state.setdefault("_bad_records", []).append("state record %s has an MRN that is not text: read as none" % _pid0)
        if _r0.get("archived") is not None and not isinstance(_r0.get("archived"), str):
            _r0["archived"] = "1970-01-01"; state.setdefault("_bad_records", []).append("state record %s has an archive date that is not text: read as unknown" % _pid0)
        if _r0.get("archived_reason") is not None and not isinstance(_r0.get("archived_reason"), str):
            _r0["archived_reason"] = None
        if not isinstance(_r0.get("synth"), dict):
            _r0["synth"] = {}
        for _k in ("asked_on",) + MEMOS + tuple(m + "_on" for m in MEMOS):
            if _k in _r0 and not isinstance(_r0[_k], str):
                _r0.pop(_k)
        # round 18: one asked-on date per memo; an older state's shared asked_on applies to every memo that is set
        if "asked_on" in _r0:
            _on = _r0.pop("asked_on")
            for _m in MEMOS:
                if _r0.get(_m) and not _r0.get(_m + "_on"):
                    _r0[_m + "_on"] = _on
        # round 18: a same-day re-run from the run's own state starts from the memos as they stood before that run
        _mp = _r0.pop("memo_prev", None)
        if isinstance(_mp, dict) and _mp.get("_date") == today:
            for _m in MEMOS:
                for _k in (_m, _m + "_on"):
                    if isinstance(_mp.get(_k), str):
                        _r0[_k] = _mp[_k]
                    else:
                        _r0.pop(_k, None)
        if _r0.get("name_q_on") != today:   # round 18: a roster name check of a record added today (same-day re-run)
            _r0.pop("name_q", None); _r0.pop("name_q_on", None)
        if not isinstance(_r0.get("name"), str):
            _r0["name"] = ""
            reg_bad = "state record %s has no name: read as ''" % _pid0
            state.setdefault("_bad_records", []).append(reg_bad)
        if not isinstance(_r0.get("aliases"), list) or any(not isinstance(x, str) for x in _r0.get("aliases") or []):
            _r0["aliases"] = [x for x in (_r0.get("aliases") or []) if isinstance(x, str)] if isinstance(_r0.get("aliases"), list) else []
    # round 17: a same-day re-run from the run's own state: a record re-entered today goes back to its state before the
    # re-entry, so the run replays the same decision (room, fellow, questions and flags); an older marker is dropped
    _RE_KEYS = ("active", "archived", "archived_reason", "last_seen")
    for _r0 in (state.get("patients") or {}).values():
        if not isinstance(_r0, dict) or "reentered_on" not in _r0:
            continue
        _prev = _r0.get("reentered_prev")
        if _r0.get("reentered_on") == today and isinstance(_prev, dict):
            for _k in _RE_KEYS:
                if _k in _prev:
                    _r0[_k] = _prev[_k]
        for _k in ("reentered_on", "reentered_by", "reentered_prev"):
            _r0.pop(_k, None)
    pre_run = {k: {x: v.get(x) for x in _RE_KEYS} for k, v in (state.get("patients") or {}).items() if isinstance(v, dict)}
    # round 18: the memos as they stood at the start of the run; every gate reads this snapshot, never a memo this run set
    memo_snap = {k: {x: v.get(x) for m in MEMOS for x in (m, m + "_on")} for k, v in (state.get("patients") or {}).items() if isinstance(v, dict)}

    def memo_open(pid, memo, rem):
        """Once per removal: open unless this memo held this removal date at the start of the run (an older state's memo
        dated today, from a same-day run of earlier code, is open: asked again)."""
        sn = memo_snap.get(pid) or {}
        return sn.get(memo) != rem or sn.get(memo + "_on") == today

    def memo_set(pid, memo, rem):
        r = reg.p[pid]
        if "memo_prev" not in r:   # restored first by a same-day re-run (see the load)
            r["memo_prev"] = dict(memo_snap.get(pid) or {}, _date=today)
        r[memo] = rem; r[memo + "_on"] = today
    reg = Registry(state)
    flags = list(reg.flags) + list(state.pop("_bad_records", []))
    if cold:
        flags.append("state rebuilt cold: no prior state found; every patient renders NEW to roster, no baseline")

    census = {}   # pid -> record
    archived_today = []

    def touch(pid, name, mrn, room, grp, prov, fellow="", tags=None):
        rec = census.setdefault(pid, {"pid": pid, "name": reg.p[pid]["name"], "mrn": reg.p[pid].get("mrn", ""), "room": None,
                                       "group": None, "room_source": None, "fellow": "", "tags": [], "provenance": [],
                                       "as_orders": [], "as_standing": [], "as_once_only": False, "new": reg.p[pid]["first_seen"] == today,
                                       "orphan": False})
        reg.alias(pid, name, mrn)
        if mrn and not rec["mrn"]:
            rec["mrn"] = mrn
        if prov not in rec["provenance"]:
            rec["provenance"].append(prov)
        if room and room != "?" and (rec["room"] in (None, "?") or PRIORITY[prov] < PRIORITY[rec["room_source"]]):
            rec["room"], rec["group"], rec["room_source"] = room, grp, prov
        if fellow:
            rec["fellow"] = fellow
        for t in (tags or []):
            if t not in rec["tags"]:
                rec["tags"].append(t)
        reg.p[pid]["last_seen"] = today
        reg.p[pid]["active"] = True
        return rec

    PRIORITY = {"as": 0, "roster": 1, "ward": 2, "prior": 3, None: 9}

    # 1. Membership (Chris, 28.11.2026, rule B). The service = today's roster (the service list as the agent wrote
    # it) plus every patient on yesterday's list (carry forward). A patient leaves ONLY on (1) a fellow removal
    # (service list removed[]), (2) an update email saying signed off / signed out, (3) a newer full roster block in
    # an update email that omits them. Absence from every source alone never removes (flag "possibly gone", below).
    svc, emails = load_updates(a.update_text, today)
    blk_mail = latest_block(emails, (svc or {}).get("last_edit_at"))
    prior_active = [pid for pid, rec in reg.p.items() if rec.get("active")]
    cand = []   # (pid, room, group, prov, fellow, tags)
    name_qs = []   # round 8: roster lines that only resemble a removed record (asked below)
    if roster:
        # round 11: lines whose words are a record's name exactly claim their record first, then the rest ('Hollow Alec'
        # listed before 'Alec Hollow' never takes the 'Alec Hollow' record)
        found = [reg.find(r["name"])[0] for r in roster]
        exact_first = [i for i, r in enumerate(roster) if found[i] and same_words(r["name"], reg.p[found[i]])]
        pids, claimed = [None] * len(roster), set()
        for i in exact_first + [i for i in range(len(roster)) if i not in exact_first]:
            r = roster[i]
            pid = found[i] or (reg.find(r["name"])[0] if claimed else None)   # a name added by an earlier line
            if pid and pid in claimed and not same_words(r["name"], reg.p[pid]):
                # round 10: two roster lines whose words only sort alike ('Alec Hollow', 'Hollow Alec') are two patients
                name_qs.append({"kind": "name_check", "line": r["name"], "other": reg.p[pid]["name"], "room": r["room"], "other_is": "also on today's roster"})
                pid = reg.add(r["name"], None, today)
                name_qs[-1]["pid"], name_qs[-1]["name"] = pid, r["name"]
            if pid and not reg.p[pid].get("active") and removal_date(reg.p[pid]) and not same_words(r["name"], reg.p[pid]):
                # round 8: the registry's match ignores word order; a removed record is kept off or comes back only by its
                # own name words: this roster line is another patient, added new, with a question
                name_qs.append({"kind": "name_check", "line": r["name"], "other": reg.p[pid]["name"], "room": r["room"]})
                pid = reg.add(r["name"], None, today)
                name_qs[-1]["pid"], name_qs[-1]["name"] = pid, r["name"]
            if not pid:
                pid = reg.add(r["name"], None, today)
            pids[i] = pid; claimed.add(pid)
        for nq in name_qs:   # round 18: kept on the new record, so a same-day re-run asks it again
            reg.p[nq["pid"]]["name_q"] = {k: v for k, v in nq.items() if k != "pid"}; reg.p[nq["pid"]]["name_q_on"] = today
        for i, r in enumerate(roster):
            q0 = reg.p[pids[i]].get("name_q")
            if reg.p[pids[i]].get("name_q_on") == today and q0 and not any(n["pid"] == pids[i] for n in name_qs):
                name_qs.append(dict(q0, pid=pids[i]))
            cand.append((pids[i], r["name"], None, r["room"], r["group"], "roster", r["fellow"], r["tags"]))
        state["roster_last"] = {"date": today, "lines": [r["raw"] for r in roster]}
    on_roster = {c[0] for c in cand}
    for pid in prior_active:
        if pid not in on_roster:
            rec = reg.p[pid]; prev = rec.get("synth", {})
            cand.append((pid, rec["name"], rec.get("mrn"), prev.get("_room"), prev.get("_group"), "prior",
                         prev.get("_fellow", ""), prev.get("_tags", [])))
    if not roster and not cold:
        flags.append("no ID Active Patients email today: yesterday's list carried forward as today's list (%d patients)" % len(cand))
    if blk_mail and cand:
        # round 6: a roster block that names under half of the list (e.g. 'New today:' lines) is not a full roster block
        hit = sum(1 for c in cand if any(_in_block(l["name"], c[1] or "") for l in blk_mail["lines"]))
        if hit * 2 < len(cand):
            flags.append("roster lines in the update email %s name %d of %d patients: not a full roster block" % (blk_mail["ts"][:10], hit, len(cand)))
            blk_mail = None
    removed_today = set()
    extra_rm = load_removals(a.service_lists, a.edits, (state.get("date") + "T00:00:00") if isinstance(state.get("date"), str) else "",
                             today, svc if svc is not None else None)
    roster_kept = {}   # round 17: roster lines of removed records kept off by the roster step
    member_q = []   # [membership] questions for run.py prep (Chris 10.12.2026): out/membership_q.json

    def ask_q(item):
        """One question per patient per run (round 6): a second question for the same pid is dropped."""
        if any(q.get("pid") == item.get("pid") and q.get("kind") not in ("dropped", "paused", "note") for q in member_q):
            return False
        member_q.append(item)
        return True
    for nq in name_qs:
        if ask_q(nq):
            flags.append("new record: %s (%s) from the roster, not %s (other word order or name): asked"
                         % (nq["name"], nq["pid"], ("%s, %s" % (nq["other"], nq["other_is"])) if nq.get("other_is") else "the removed " + nq["other"]))
    known_names = sorted({r.get("name") or "" for r in reg.p.values()} - {""})
    resolve_removals(extra_rm, reg.p)
    if extra_rm.get("bad"):   # round 7: the [note] names the file and the pid
        member_q.append({"kind": "note", "text": "Removal sources read as absent: %s" % "; ".join(extra_rm["bad"][:6])
                         + ("; %d more" % (len(extra_rm["bad"]) - 6) if len(extra_rm["bad"]) > 6 else "")})
    for (pid, name, mrn, room, grp, prov, fellow, tags) in cand:
        rec = reg.p[pid]
        known = (rec.get("first_seen") or today) < today
        asks = []
        cause, _ = removal_cause(rec, pid, svc, emails, blk_mail, extra_rm, known_names, asks) if known else (None, None)
        if asks:   # ask-only free text (Chris 10.12.2026): one question, nothing changes
            ask_q({"kind": "discharge", "pid": pid, "name": rec["name"], "room": room or (rec.get("synth") or {}).get("_room") or "?",
                   "ts": asks[0]["ts"], "line": asks[0]["line"], "why": asks[0].get("why")})
            flags.append("asked: %s (%s): %s" % (rec["name"], pid, asks[0].get("why")))
        rem0 = removal_date(rec) if not rec.get("active") and rec.get("archived") else None
        if not cause and rem0:
            if rec["archived"] == today:
                cause = rec["archived_reason"]   # a same-day re-run from the finalized state keeps today's removal
            else:
                # round 5: removed by us and back on the roster (the app's list) with no event: kept off, one question per
                # removal; an event later in this run (an AS order, a handoff row) can still bring them back
                if memo_open(pid, "asked_roster", rem0):   # round 19: its memo is set at the end of the run, if still asked
                    ask_q({"kind": "roster", "pid": pid, "name": rec["name"], "removed_on": rem0,
                           "room": room or (rec.get("synth") or {}).get("_room") or "?",
                           "old_room": (rec.get("synth") or {}).get("_room") or "?", "mrn": rec.get("mrn") or "?"})
                flags.append("not re-entered: %s (%s) on the roster but removed %s with no event since: kept off" % (rec["name"], pid, ddmm(rem0)))
                roster_kept[pid] = (pid, name, mrn, room, grp, prov, fellow, list(tags))   # round 17: room and fellow if re-entered later
                continue
        if cause:
            rec["active"] = False; rec["archived"] = today; rec["archived_reason"] = cause
            removed_today.add(pid)
            archived_today.append("%s (%s)" % (rec["name"], pid))
            flags.append("removed: %s (%s): %s" % (rec["name"], pid, cause))
            continue
        if roster and prov == "prior":
            flags.append("kept: %s (%s) is not on today's roster but no removal source names them (rule B)" % (rec["name"], pid))
        touch(pid, name, mrn, room, grp, prov, fellow, list(tags))
    # A removed patient re-enters (no longer frozen) when a source dated after the removal names them for ID:
    # an update email here, the AS list and the handoff Cs ID / UC ID rows below.
    for pid, rec in reg.p.items():
        if pid in census or rec.get("active") or not rec.get("archived") or pid in removed_today:
            continue
        if rec["archived"] >= today:
            continue
        since = removal_date(rec) or rec["archived"]   # a removed record: the removal date (Chris 10.12.2026)
        for em in reversed(emails):
            if em["ts"][:10] < since:
                continue
            hit = named_for_id(em["text"], rec.get("name") or "", rec.get("mrn"), known_names)
            if hit:   # ask-only free text (Chris 10.12.2026): an email never re-enters anyone; one question
                if ask_q({"kind": "email", "pid": pid, "name": rec["name"], "room": (rec.get("synth") or {}).get("_room") or "?",
                          "ts": em["ts"], "line": _quote(hit), "why": "off the list since %s, update email names them for ID: re-add?" % ddmm(since)}):
                    flags.append("not re-entered: %s update email %s names them for ID: asked" % (pid, em["ts"][:10]))   # round 17: only when asked
                break

    # 2. AS list: rooms first; new names enter as new consults (standing therapy or ward-doc match); ONCE-only names are shots.
    single_dose = []
    as_offlist = []  # OVERLAY_8 D8
    Y_MRNS = {q.get("mrn") for q in ((as_yday or {}).get("patients") or []) if not q.get("once_only")}  # 11.11.2026: once-only yesterday = new today
    Y_STAND = {q.get("mrn"): q.get("standing_drugs") or [] for q in ((as_yday or {}).get("patients") or []) if not q.get("once_only")}
    AS_LISTS = [h for h in (state.get("as_history") or []) + [state.get("as_snapshot") or {}] if isinstance(h, dict)]
    reentered = {}
    if a.as_missing:
        # Rule C (Chris, 28.11.2026): no AS list by 08:00 Beirut. Yesterday's list gives rooms only: no membership
        # change and no delta from it (the delta follows when today's list arrives).
        for p in ((as_yday or {}).get("patients") or []):
            pid, how = reg.find(p["name"], p.get("mrn"), p.get("age"))
            if pid and pid in census and p.get("room") and p["room"] != "?" \
                    and not mrn_differs(census[pid].get("mrn") or reg.p[pid].get("mrn"), p.get("mrn")):
                rec = census[pid]
                if rec["room"] in (None, "?") or PRIORITY["as"] < PRIORITY[rec["room_source"]]:
                    rec["room"], rec["group"], rec["room_source"] = p["room"], p.get("group"), "as"
                rec["as_age"] = p.get("age"); rec["as_admission"] = p.get("admission_date"); rec["as_age_mrn"] = p.get("mrn")
        flags.append("AS list %s not received by 08:00: rooms from the last list (%s), no delta today"
                     % (dt.date.fromisoformat(today).strftime("%d.%m.%Y"), (as_yday or {}).get("list_date") or "none"))
    elif as_today:
        for p in as_today["patients"]:
            pid, how = reg.find(p["name"], p["mrn"], p.get("age"))
            if pid and not reg.p[pid].get("active") and pid not in census and mrn_differs(reg.p[pid].get("mrn"), p.get("mrn")):
                pid = None   # round 8: an off-list record with another MRN is another patient (added new, never a re-entry)
            newly = bool(Y_MRNS) and bool(p.get("mrn")) and p["mrn"] not in Y_MRNS
            rem = removal_date(reg.p[pid]) if pid and pid not in census and pid not in removed_today \
                and not reg.p[pid].get("active") and reg.p[pid].get("archived") else None
            as_new = ""
            if rem:
                # Chris 10.12.2026: a removed patient returns by the AS list only on a new event: a standing order whose
                # start (valid_from) is after the removal, for a drug standing on no AS list since the removal (a renewal of a
                # running drug moves valid_from too). Absent from yesterday's list alone no longer re-enters.
                ystand = set(Y_STAND.get(p.get("mrn")) or [])
                for h in AS_LISTS:   # round 2: every stored AS list since the removal, not yesterday's alone
                    if (h.get("list_date") or "") >= rem:
                        ystand |= {d for q in h.get("patients") or [] if q.get("mrn") == p.get("mrn") and not q.get("once_only")
                                   for d in q.get("standing_drugs") or []}
                fresh = [o for o in p.get("orders") or [] if not o.get("once") and o.get("drug") not in ystand
                         and (o.get("valid_from") or "") > rem]
                if any(o.get("valid_from") for o in p.get("orders") or []):
                    newly = bool(Y_MRNS) and bool(fresh) and not p.get("once_only")
                    as_new = ": %s from %s" % (fresh[0].get("drug"), ddmm(fresh[0].get("valid_from"))) if newly else ""
                else:   # round 6: no start date on any order: a question, never a re-entry
                    if newly and not p.get("once_only") and ask_q({"kind": "as_nodate", "pid": pid, "name": reg.p[pid]["name"],
                                                                   "room": p.get("room") or "?", "removed_on": rem,
                                                                   "drugs": ", ".join(p.get("standing_drugs") or [])}):
                        flags.append("not re-entered: %s on the AS list with orders that carry no start date: asked" % pid)
                    newly = False
            if newly and not p.get("once_only") and pid in removed_today:
                flags.append("removed today (%s) and new on today's AS list: kept off, re-enters when a later source names them" % pid)
                continue
            if newly and not p.get("once_only"):  # OVERLAY_R
                if not pid:
                    pid = reg.add(p["name"], p["mrn"], today)
                elif reg.p[pid].get("archived") and pid not in census:
                    reg.p[pid]["archived"] = None; reg.p[pid]["archived_reason"] = ""
                    reentered[pid] = "AS list standing therapy new since removal" + as_new
                    if pid in roster_kept:   # round 17: on today's roster too: its room, fellow and tags
                        touch(*roster_kept[pid])
                    flags.append("re-entered: %s AS list standing therapy new since removal%s" % (pid, as_new))
                flags.append("new on today's AS list, added (%s)" % pid)
            elif not pid and "paeds" in p.get("flags", []):
                continue  # paeds never enter the adult census from the AS list; listed in the Delta Report instead
            if roster and not newly and not p.get("once_only") and "paeds" not in p.get("flags", []) \
                    and (not pid or (pid not in census and not reg.p[pid].get("active"))):  # OVERLAY_8 D8
                if not pid:
                    pid = reg.add(p["name"], p["mrn"], today)
                r8 = reg.p[pid]; r8["active"] = False
                if not r8.get("archived"):   # round 14: an archived record keeps its reason, an unknown cause ('' / None) too
                    r8["archived"] = today
                    r8["archived_reason"] = r8.get("archived_reason") or "AS list standing therapy, not on the ID list"
                reg.alias(pid, p["name"], p["mrn"])
                if not any(o["pid"] == pid for o in as_offlist):
                    as_offlist.append({"pid": pid, "name": r8["name"], "room": p.get("room") or "?", "doc": "AS list",
                                       "archived": r8["archived"],
                                       "row": {"cells": {"ABX": "AS list: " + ", ".join(p.get("standing_drugs") or p.get("drugs") or [])}}})
                flags.append("on the AS list (standing therapy), not on the ID list: signed-off block (%s)" % pid)
                continue
            if not pid:
                if p.get("once_only"):  # OVERLAY_R: once-only never enters, ward row or not
                    single_dose.append("%s %s: %s" % (p["room"], p["name"], ", ".join(p["drugs"])))
                    continue
                if not p.get("once_only") or ward_lookup(adult_rows, p["name"], age=patient_age({"as_age": p.get("age")})):
                    pid = reg.add(p["name"], p["mrn"], today)
                else:
                    continue
            elif not reg.p[pid].get("active") and roster and (not newly or p.get("once_only")):  # OVERLAY_10 once-only never re-enters
                continue  # came off Chris's list today: the AS list does not put them back
            if mrn_differs((census.get(pid) or {}).get("mrn") or reg.p[pid].get("mrn"), p.get("mrn")):
                # 30.11.2026: matched by name, but the row carries another MRN: another patient's facts. Membership
                # as before; no room, age, admission date, CrCl or orders from it (age_from_as takes them by MRN).
                touch(pid, p["name"], p["mrn"], None, None, "as", "", ["paeds"] if "paeds" in p.get("flags", []) else [])
                flags.append("AS row matched %s by name carries another MRN: no room, age, admission date, CrCl or orders taken from it" % pid)
                continue
            rec = touch(pid, p["name"], p["mrn"], p["room"], p["group"], "as", "", ["paeds"] if "paeds" in p.get("flags", []) else [])
            if pid in reentered:
                rec["reentered"] = reentered[pid]
            rec["as_orders"] = p["orders"]; rec["as_standing"] = p["standing_drugs"]; rec["as_once_only"] = p.get("once_only", False)
            rec["as_age"] = p.get("age"); rec["as_admission"] = p.get("admission_date"); rec["as_crcl"] = p.get("crcl")
            rec["as_age_mrn"] = p.get("mrn")
    else:
        flags.append("no AS list parsed today: rooms from roster > ward doc > prior state")

    # 2b. Handoff rows marked Cs ID / UC ID (Chris, 28.09.2026): a new name enters as a new
    # consult; a name that came off the ID list is listed once in cs_id_offlist.
    cs_offlist = list(as_offlist)  # OVERLAY_8 D8: AS-list signed-off patients first
    # round 15: two passes. Pass 1 (this loop) collects, for each removed record, the evidence of EVERY handoff row of
    # every doc that names it; pass 2 (after the loop) decides once per record, so the outcome never depends on the
    # order of the docs or rows (handoff_decide).
    ho_ev, ho_nc = {}, {}
    for row in adult_rows:  # Pediatrics rows never change membership (05.12.2026): see peds_cs_id below
        if not (row.get("id_consult") or row.get("uc_id")):
            continue
        if not row_is_fresh(row, today):
            continue  # handoff docs keep old rows for weeks; only rows touched in the last 4 days count
        nm = row_name(row.get("name") or "").strip()
        if len(nm) < 5 or re.search(r"patient x|template", nm, re.I):
            continue
        rr = parse_bed(row["room"])[0] if row.get("room") and row["room"] != "?" else None
        # round 19: a record added today from a roster line that only resembles a removed record (a name check) takes a
        # handoff row only when the row carries its own name words: 'Mike Member' never attaches to the new 'Member Mike'
        nq_new = lambda c: (reg.p.get(c["pid"]) or {}).get("name_q_on") == today and not same_words(nm, reg.p[c["pid"]])
        hit = next((c for c in census.values()
                    if not nq_new(c) and ward_lookup([row], c["name"], age=patient_age(c) or patient_age(reg.p.get(c["pid"])))), None)
        same = [c for c in census.values() if not nq_new(c) and len(name_tokens(nm)) >= 2 and name_sim(nm, c["name"]) >= 0.5]
        if hit:
            if rr and hit.get("room") not in (None, "?", rr):  # the room is reported, never used to identify
                flags.append("handoff doc room %s differs from today's list room %s for %s; kept today's room" % (rr, hit.get("room"), hit["pid"]))
            continue
        if same:
            if rr and same[0].get("room") not in (None, "?", rr):
                flags.append("handoff doc room %s differs from today's list room %s for %s; kept today's room" % (rr, same[0].get("room"), same[0]["pid"]))
            continue
        pid, how = reg.find(nm, None, header_age(row), sex_of(row_header(row)))   # a sound-alike name is only flagged
        if pid and how == "close":
            # never by room (02.11.2026): a fuzzy name hit is another patient only when the stated ages disagree
            ra, pa = text_age(row.get("text")), patient_age(census.get(pid) or reg.p[pid])
            if ra and pa and abs(ra - pa) > 1:
                pid = None
        if pid and pid in census:
            continue
        if pid and reg.p[pid].get("archived"):
            arc = reg.p[pid]["archived"]
            rem = removal_date(reg.p[pid])
            tag = "UC ID" if row.get("uc_id") else "Cs ID"
            if rem and pid not in removed_today and arc < today and not same_words(nm, reg.p[pid]):
                # round 8: the row's name words are not this removed record's: never a re-entry; a question (round 16: asked
                # after the loop, from the first such row by _row_key, so the doc it names never depends on row order)
                ho_nc.setdefault(pid, []).append({"row": row, "nm": nm, "mrn": mrn_norm(row.get("mrn"))})
                continue
            if rem and pid not in removed_today and arc < today:
                # Chris 10.12.2026: a removed patient returns by a handoff row only on an event dated after the removal:
                # the row's own DOA (a new admission), or a line dated after the removal that states an ID consult.
                # The Cs ID / UC ID tag carries no date, and a recent date elsewhere in the row (a night note) never
                # dates it. Round 15: collected here, decided once per record after the loop.
                doa, cl = row_doa(row, today), consult_line_date(row, rem, today)
                doa = doa if doa and doa.isoformat() > rem else None
                ho_ev.setdefault(pid, []).append({"row": row, "nm": nm, "rr": rr, "tag": tag, "doa": doa, "cl": cl,
                                                  "transfer": bool(doa and not cl and TRANSFER.search(row.get("text") or "")),
                                                  "mrn": mrn_norm(row.get("mrn"))})
                continue
            nd = None if rem else row_newest(row, today)
            if not rem and pid not in removed_today and arc < today and nd and nd.isoformat() > arc:
                # rule B: a Cs ID / UC ID row dated after the removal brings the patient back on the service
                reg.p[pid]["archived"] = None; reg.p[pid]["archived_reason"] = ""
                rb = parse_bed(row["room"]) if rr else (None, None, None)
                rec1 = touch(pid, nm, None, rb[0], rb[1], "ward")
                rec1["reentered"] = "handoff %s %s row %s" % (row.get("doc"), "UC ID" if row.get("uc_id") else "Cs ID", ddmm(nd.isoformat()))
                if row.get("uc_id") and "uc" not in rec1["tags"]:
                    rec1["tags"].append("uc")
                flags.append("re-entered: %s %s" % (pid, rec1["reentered"]))
                continue
            if not any(o["pid"] == pid for o in cs_offlist):
                prev0 = reg.p[pid].get("synth") or {}
                cs_offlist.append({"pid": pid, "name": reg.p[pid]["name"], "room": row.get("room") or prev0.get("_room") or "?",
                                   "doc": row.get("doc"), "archived": reg.p[pid].get("archived"), "row": row})
            continue
        if not pid:
            pid = reg.add(nm, None, today)
        rec0 = reg.p[pid]
        rec0["active"] = False; rec0["archived"] = rec0.get("archived") or today
        rec0["archived_reason"] = rec0.get("archived_reason") or "ID consult in a handoff, not on the ID Active Patients list"
        if not any(o["pid"] == pid for o in cs_offlist):
            cs_offlist.append({"pid": pid, "name": rec0["name"], "room": row.get("room") or "?",
                               "doc": row.get("doc"), "archived": rec0["archived"], "row": row})
        flags.append("ID consult in the %s handoff, not on the ID list: listed off-list only (%s)" % (row.get("doc"), pid))

    for pid in sorted(ho_nc):
        x = min(ho_nc[pid], key=_row_key)
        if ask_q({"kind": "name_check", "pid": pid, "name": reg.p[pid]["name"], "line": x["nm"], "other": reg.p[pid]["name"],
                  "room": x["row"].get("room") or "?", "doc": x["row"].get("doc")}):
            flags.append("not re-entered: %s %s handoff row '%s' %s: asked" % (pid, x["row"].get("doc"), x["nm"], NAME_CHECK_FLAG))
    # round 15, pass 2: one decision per removed record from all its handoff rows (handoff_decide), sorted by pid
    for pid in sorted(ho_ev):
        r9 = reg.p[pid]
        rem = removal_date(r9)
        kind, e = handoff_decide(ho_ev[pid], mrn_norm(r9.get("mrn")))
        ev = ("DOA " + ddmm(e["doa"].isoformat())) if e["doa"] and kind != "reenter_cl" else (ddmm(e["cl"].isoformat()) if e["cl"] else "")
        row, tag = e["row"], e["tag"]
        room = row.get("room") or (r9.get("synth") or {}).get("_room") or "?"
        if kind in ("reenter_cl", "reenter_doa"):
            r9["archived"] = None; r9["archived_reason"] = ""
            if pid in roster_kept:   # round 17: on today's roster too: its room, fellow and tags come first
                touch(*roster_kept[pid])
            rb = parse_bed(row["room"]) if e["rr"] else (None, None, None)
            rec1 = touch(pid, e["nm"], None, rb[0], rb[1], "ward")
            rec1["reentered"] = "handoff %s %s row %s" % (row.get("doc"), tag, ev)
            if any(x["row"].get("uc_id") for x in ho_ev[pid]) and "uc" not in rec1["tags"]:
                rec1["tags"].append("uc")
            flags.append("re-entered: %s %s" % (pid, rec1["reentered"]))
            continue
        memo = {"reentry_mrn": "asked_mrn", "reentry_name": "asked_byname", "doa_transfer": "asked_transfer", "reentry": "asked_reentry"}[kind]
        item = {"kind": kind, "pid": pid, "name": r9["name"], "room": room, "doc": row.get("doc"), "tag": tag, "removed_on": rem}
        if kind in ("reentry_mrn", "reentry_name"):
            item.update(event=ev, mrn=r9.get("mrn"), row_mrn=row.get("mrn"))
        if kind == "doa_transfer":
            item["doa"] = e["doa"].isoformat()
        # once per removal, by the memo as it stood at the start of the run (round 18)
        gate = memo_open(pid, memo, rem)
        if gate and kind == "reentry_mrn":
            # rounds 16, 17: the different-MRN question replaces an earlier roster, email or AS-date question, only when
            # it is asked (its memo lets it): otherwise the earlier question and its flag stay
            sup = [q for q in member_q if q.get("pid") == pid and q.get("kind") in SUPERSEDED_BY_REENTRY]
            if sup and not any(q.get("pid") == pid and q.get("kind") not in SUPERSEDED_BY_REENTRY + ("dropped", "paused", "note") for q in member_q):
                member_q[:] = [q for q in member_q if q not in sup]
                ro = [q for q in sup if q.get("kind") == "roster"]
                if ro:   # round 19: the question names the roster line too (its own memo stays unset: asked again later)
                    item["roster_room"] = ro[0].get("room") or "?"
                flags[:] = [f for f in flags if not _flag_of(f, pid, "kept")]
        if gate and ask_q(item):
            flags.append({
                "reentry_mrn": "not re-entered: %s %s %s row%s carries a different MRN %s (the record has MRN %s): asked"
                               % (pid, row.get("doc"), tag, (" " + ev + " after the removal") if ev else "", row.get("mrn"), r9.get("mrn")),
                "reentry_name": "not re-entered: %s %s %s row %s after the removal names them by name only (the record has MRN %s): asked"
                                % (pid, row.get("doc"), tag, ev, r9.get("mrn")),
                "doa_transfer": "not re-entered: %s %s %s row DOA %s after the removal, but the row tells of a transfer: asked"
                                % (pid, row.get("doc"), tag, ddmm(e["doa"].isoformat()) if e["doa"] else "?"),
                "reentry": "not re-entered: %s %s %s row with no event dated after the removal %s (same stay or undated tag)"
                           % (pid, row.get("doc"), tag, ddmm(rem))}[kind])
        if not any(o["pid"] == pid for o in cs_offlist):
            cs_offlist.append({"pid": pid, "name": r9["name"], "room": room, "doc": row.get("doc"), "archived": r9.get("archived"), "row": row})
    # a census patient is never also off the list (an AS-list off-list line of a record a handoff row brought back)
    cs_offlist[:] = [o for o in cs_offlist if o["pid"] not in census]
    # round 16: a record re-entered by any step of this run (AS list, handoff) keeps no kept-off question or flag from an
    # earlier step (roster, update email, AS order without a date, handoff); round 17: a name check stays, and is asked
    # now when a kept-off question had taken its place
    back = {pid for pid, c in census.items() if c.get("reentered")}
    for pid in sorted(back):
        # round 17: the record remembers today's re-entry and its state before it: a same-day re-run from the run's own
        # state restores that state first (see the load), so it replays the same decision, room, fellow and flags
        reg.p[pid]["reentered_on"] = today; reg.p[pid]["reentered_by"] = census[pid]["reentered"]
        reg.p[pid]["reentered_prev"] = pre_run.get(pid) or {}
    if back:
        member_q[:] = [q for q in member_q if not (q.get("pid") in back and q.get("kind") in KEPT_OFF_KINDS)]
        flags[:] = [f for f in flags if not any(_flag_of(f, b, "kept") for b in back)]
        for pid in sorted(back & set(ho_nc)):
            if not any(q.get("pid") == pid and q.get("kind") not in ("dropped", "paused", "note") for q in member_q):
                x = min(ho_nc[pid], key=_row_key)
                ask_q({"kind": "name_check", "pid": pid, "name": reg.p[pid]["name"], "line": x["nm"], "other": reg.p[pid]["name"],
                       "room": x["row"].get("room") or "?", "doc": x["row"].get("doc")})
                flags.append("not re-entered: %s %s handoff row '%s' %s: asked" % (pid, x["row"].get("doc"), x["nm"], NAME_CHECK_FLAG))
    # 2c. A fresh Pediatrics row tagged Cs ID (or UC ID) whose MRN is neither on the census nor in the service list's
    # removed[] becomes one question for Chris (run.py prep: a [membership] run item); it changes nothing here.
    cen_mrns = {mrn_norm(c.get("mrn")) for c in census.values()} - {""}
    # round 8: the same removal sources as the main path (every service list file read, app final notes)
    rem_mrns = ({mrn_norm(q.get("mrn")) for q in (extra_rm.get("removed") or []) + (extra_rm.get("undated_q") or [])}
                | {mrn_norm((reg.p.get(k) or {}).get("mrn")) for k in list(extra_rm.get("removed_by") or {}) + [n["pid"] for n in extra_rm.get("notes") or []]}
                | {mrn_norm(q.get("mrn")) for q in ((svc or {}).get("removed") or []) if isinstance(q, dict)}) - {""}
    peds_cs = []
    for row in (wards or []):
        if row.get("doc") != PEDS_DOC or not (row.get("id_consult") or row.get("uc_id")) or not row_is_fresh(row, today):
            continue
        rm = mrn_norm(row.get("mrn"))
        if rm and (rm in cen_mrns or rm in rem_mrns or rm in {mrn_norm(x.get("mrn")) for x in peds_cs}):
            continue  # on the census, removed, or already asked (one question per MRN)
        if any(ward_lookup([row], c["name"], age=patient_age(c), mrn=c.get("mrn")) for c in census.values()):
            continue  # links to a census patient (one without an MRN too): not 'not on the service'
        peds_cs.append({"name": row_name(row.get("name") or ""), "mrn": row.get("mrn"), "room": row.get("room"),
                        "tag": "UC ID" if row.get("uc_id") and not row.get("id_consult") else "Cs ID"})
    pcp = os.path.join(a.out, "peds_cs_id.json")
    if len(adult_rows) != len(wards or []):
        jdump(peds_cs, pcp)
    elif os.path.exists(pcp):
        os.remove(pcp)  # no Pediatrics row today: no file (the outputs stay as main's)

    # Age (Chris, 30.11.2026): after 2b, so every census record (rule B re-entries from handoff rows too) gets it:
    # from the AS list by MRN, else the AS name match, else as given; the source is recorded.
    _ages = age_from_as(census, reg, as_yday if a.as_missing else as_today, full=not a.as_missing)
    if _ages["replaced"]:
        flags.append("age: %d census age(s) set from the AS list row with the patient's MRN (the name match had another row)" % _ages["replaced"])
    if _ages["dropped"]:
        flags.append("age: %d AS list age(s) dropped: the AS row matched by name carries another MRN" % _ages["dropped"])

    # 3. Ward rows enrich; AMS enriches and audits.
    def _who(pid, rec):   # facts for a phonetic candidate flag (flag only)
        ol = ((reg.p.get(pid) or {}).get("synth") or {}).get("one_liner", "")
        return {"pid": pid, "one_liner": ol, "age": age_int(rec.get("as_age")) or one_liner_age(ol)}
    for pid, rec in census.items():
        rows = ward_lookup(wards, rec["name"], age=patient_age(rec) or patient_age(reg.p.get(rec["pid"])),
                           mrn=rec.get("mrn") or reg.p[pid].get("mrn"),
                           flags=flags, who=_who(pid, rec))
        rec["ward_rows"] = rows
        if not rows and str(rec.get("age_source") or "").startswith("AS list"):
            # 30.11.2026: the AS age kept a similar name handoff row apart; say so, the handoff age may be the wrong one
            for x in ward_lookup(wards, rec["name"], mrn=rec.get("mrn"))[:1]:
                flags.append("age: %s %s: a %s handoff row with a similar name states age %s, the AS list says %s: kept apart "
                             "(not linked); if it is this patient, the handoff age is wrong (the AS list wins)"
                             % (rec["pid"], rec["name"], x.get("doc") or "ward", text_age(x.get("text")), rec["age"]))
        if rows[:1] and rows[0].get("uc_id") and "uc" not in rec["tags"]:
            rec["tags"].append("uc")
        if any(t.startswith("uc") for t in rec["tags"]) and "uc" not in rec["tags"]:
            rec["tags"].append("uc")
        if rows and (not rec["room"] or rec["room"] in ("?", "ER")):  # OVERLAY_6 4d: AS > ward row room > ward section
            r0 = next((x for x in rows if x.get("room") and x["room"] != "?"), rows[0])
            if r0.get("room") and r0["room"] != "?":
                room, grp, _ = parse_bed(r0["room"]); rec["room"], rec["group"], rec["room_source"] = room, grp, "ward"
            else:
                sec = (r0.get("section") or "").upper()
                for unit in ("NICU", "PICU", "CCU", "CSU"):
                    if unit in sec:
                        room, grp, _ = parse_bed(unit); rec["room"], rec["group"], rec["room_source"] = room, grp, "ward section"
                        break
        rec["orphan"] = not rows
        blk, status = ams_lookup(ams, rec["name"], rec["mrn"], today)
        rec["ams_status"] = status; rec["ams_block"] = blk
        rec["ams_fellow"] = (blk or {}).get("fellow", "") if status == "present" else ""  # OVERLAY_8 D4: earlier admission -> ?
        if not rec["room"]:
            rec["room"], rec["group"], rec["room_source"] = "?", "Other", None
            flags.append("no room for %s (%s) from any source" % (rec["name"], pid))
        if rec["room"] in ("?", "ER"):  # OVERLAY_6 4d
            flags.append("ROOM UNRESOLVED: %s (%s) room %s; list it in the closing note" % (rec["name"], pid, rec["room"]))
        if rec.get("as_standing") and not rec["fellow"] and not rec["ams_fellow"]:
            rec["no_fellow"] = True
        # carry display fields into the registry so tomorrow's no-list day still has room/fellow/tags
        s = reg.p[pid].setdefault("synth", {})
        s["_room"], s["_group"], s["_fellow"], s["_tags"] = rec["room"], rec["group"], rec["fellow"], rec["tags"]

    # 3b. Rule B: absence from every source alone never removes; it is reported and the patient stays on.
    mail_all = "\n".join(e["text"] for e in emails).lower()
    as_names = [(q.get("mrn"), q.get("name") or "") for q in ((as_today or {}).get("patients") or [])]
    # Chris 10.12.2026: absent from every source on ABSENT_K complete runs in a row (today's AS list and every handoff
    # doc read) = dropped. The count lives in the state (absent_runs: pid -> [n, on, since]); an incomplete run neither
    # counts nor resets it, a same-day re-run does not count twice, and a patient seen in any source resets it.
    try:
        wst0 = load_opt(a.ward_stats) if a.ward_stats else None
    except Exception:
        wst0 = None
    base0 = state.get("absent_slots") if isinstance(state.get("absent_slots"), dict) else {}
    w_ok, w_adult, w_peds = ward_complete(wst0, base0, (state.get("run_stats") or {}).get("ward_rows"))
    paused = set()
    seeding = not any(isinstance(base0.get(s0), list) and base0.get(s0) for s0 in ADULT_SLOTS)
    # round 7: an AS list that parsed to no patient, or to under 0.6 of the last list's patients, is not complete
    n_today = len([q for q in ((as_today or {}).get("patients") or []) if isinstance(q, dict)])
    n_prev = len([q for q in ((as_yday or {}).get("patients") or []) if isinstance(q, dict)])
    as_ok = bool(as_today) and not a.as_missing and n_today > 0 and (not n_prev or n_today >= SLOT_KEEP * n_prev)
    if as_today and not a.as_missing and not as_ok and state.get("absent_runs"):
        member_q.append({"kind": "note", "text": "Absence count paused today: the AS list has %d patient(s), the last one had %d" % (n_today, n_prev)})
    # absent_runs: pid -> [n, last counted run, first absent run], compact (it rides on one line of a state part)
    raw_abs = state.get("absent_runs") if isinstance(state.get("absent_runs"), dict) else {}
    def _ok_abs(v):
        return isinstance(v, list) and len(v) == 3 and isinstance(v[0], int) and not isinstance(v[0], bool) \
            and isinstance(v[1], str) and isinstance(v[2], str)
    absent = {k: list(v) for k, v in raw_abs.items() if k in census and _ok_abs(v)}
    bad_abs = sorted(k for k, v in raw_abs.items() if not _ok_abs(v))
    if bad_abs or (state.get("absent_runs") is not None and not isinstance(state.get("absent_runs"), dict)):
        member_q.append({"kind": "note", "text": "State absent_runs had %d malformed entr%s (%s): read as not counted"
                         % (len(bad_abs) or 1, "y" if len(bad_abs) <= 1 else "ies", ", ".join(bad_abs[:5]) or "not a dict")})
    for pid, rec in list(census.items()):
        if rec.get("first_seen_today") or reg.p[pid].get("first_seen") == today:
            continue
        on_as = bool(rec.get("as_orders")) or any((m and m == rec.get("mrn")) or name_sim(n, rec["name"]) >= 0.67 for m, n in as_names)
        in_ho = any(row_is_fresh(w, today) for w in rec.get("ward_rows") or [])
        in_mail = any(names_line(ln, rec["name"], rec.get("mrn")) for ln in mail_all.splitlines() if ln.strip())
        if on_as or in_ho or in_mail:
            absent.pop(pid, None)
            continue
        paed = "paeds" in (rec.get("tags") or []) or str(rec.get("room") or "").upper().startswith(("NICU", "PICU"))
        if as_ok and not (w_peds if paed else w_adult):
            # a missing doc has its own [note] already (run.py ward reads): name only a doc read short
            paused |= {s for s, v in w_ok.items() if not v and (paed or s != "peds") and _slot(wst0, s)["status"] in ("read", "failed")}
        if as_ok and (w_peds if paed else w_adult):
            e = absent.get(pid) or [0, "", today]
            if e[1] != today:
                # round 5: with no doc history yet (nobody was being counted), this run only records the docs' rows
                # (absent_slots) and the patient at 0: the count starts on the next run, against that history
                e = [int(e[0] or 0) + (0 if seeding else 1), today, e[2] or today]
            absent[pid] = e
            n_abs, since_abs = e[0], e[2]
            if n_abs >= ABSENT_K:
                r0 = reg.p[pid]
                cause = "absent from every source for %d complete runs (since %s)" % (n_abs, ddmm(since_abs))
                r0["active"] = False; r0["archived"] = today; r0["archived_reason"] = cause
                archived_today.append("%s (%s)" % (r0["name"], pid))
                flags.append("removed: %s (%s): %s" % (r0["name"], pid, cause))
                member_q.append({"kind": "dropped", "pid": pid, "name": r0["name"], "room": rec.get("room") or "?", "reason": cause})
                del census[pid]; absent.pop(pid, None)
                continue
        rec["possibly_gone"] = True
        flags.append("possibly gone: %s absent from AS list, handoffs and emails" % pid)
    for sl in sorted(paused):   # round 4: say which doc paused the count
        st0, h0 = _slot(wst0, sl), (base0.get(sl) if isinstance(base0.get(sl), list) else [])[-3:]
        member_q.append({"kind": "paused", "slot": sl, "rows": st0["rows"], "status": st0["status"], "hist": h0})
        flags.append("absence count paused: the %s doc (%s, %s rows; last runs %s)" % (sl, st0["status"], st0["rows"], h0))
    # a same-day re-run from the finalized state: the patient dropped today is archived already; the item comes again
    for pid, r0 in reg.p.items():
        if r0.get("archived") == today and not r0.get("active") and pid not in census and (r0.get("archived_reason") or "").startswith(
                "absent from every source") and not any(q.get("pid") == pid for q in member_q):
            member_q.append({"kind": "dropped", "pid": pid, "name": r0["name"], "room": (r0.get("synth") or {}).get("_room") or "?",
                             "reason": r0["archived_reason"]})
    if absent:
        state["absent_runs"] = absent
        # rows per slot on the last 3 runs, every run while someone is being counted (absent when nobody is)
        nb = {k: list(v)[-3:] for k, v in base0.items() if isinstance(v, list)}
        if base0.get("_on") != today:   # round 6: a same-day re-run does not add today's rows again
            for sl in SLOTS:
                st0 = _slot(wst0, sl)
                if st0["status"] in ("read", "failed"):
                    nb[sl] = (nb.get(sl, []) + [st0["rows"]])[-3:]
            if wst0:
                nb["_on"] = today
        elif base0.get("_on"):
            nb["_on"] = base0["_on"]
        if nb:
            state["absent_slots"] = nb
    else:
        state.pop("absent_runs", None); state.pop("absent_slots", None)
    # round 19: every once-per-removal memo is set here, in one place, from the questions in the final list: a question
    # dropped or replaced later in the run never leaves a memo behind (and its question is asked again on a later run)
    for q in member_q:
        if q.get("kind") in MEMO_OF_KIND and q.get("pid") in reg.p and q.get("removed_on"):
            memo_set(q["pid"], MEMO_OF_KIND[q["kind"]], q["removed_on"])
    mq = os.path.join(a.out, "membership_q.json")
    if member_q:
        jdump(member_q, mq)
    elif os.path.exists(mq):
        os.remove(mq)

    # 4. Pending continuity check (non-blocking).
    pend_lines = []
    for pid, rec in census.items():
        for pd in reg.p[pid].get("pendings_state", []):
            age = (dt.date.fromisoformat(today) - dt.date.fromisoformat(pd["since"])).days if pd.get("since") else None
            pend_lines.append("%s %s: '%s' since %s (d%s) -> must resolve to micro, persist, or close with a stated reason" % (
                rec["room"], rec["name"], pd["item"], ddmm(pd.get("since")), age))

    # 5. Delta.
    if a.as_missing:
        dmy_today = dt.date.fromisoformat(today).strftime("%d.%m.%Y")
        delta = {"computed": False, "as_missing": True, "missing_date": today,
                 "last_list": (as_yday or {}).get("list_date"),
                 "reason": "AS list %s not received by 08:00; delta follows when it arrives" % dmy_today}
        # the state remembers the day; the next run with a list takes its delta against the last list consumed
        # (as_snapshot is not advanced without a list) and names the missed days (missed_dates)
        state["as_missing_days"] = sorted(set(state.get("as_missing_days") or []) | {today})
    else:
        delta = compute_delta(as_today, as_yday)
        if delta.get("computed"):
            late = [d for d in (state.pop("as_missing_days", None) or []) if d < (delta.get("today_date") or today)]
            if late:
                delta["late_days"] = late
    if as_today and not delta["computed"]:
        flags.append("delta_computed=False: %s" % delta["reason"])

    # 6. Order and write.
    def okey(r):
        g = r["group"] if r["group"] in WARD_ORDER else "Other"
        return (WARD_ORDER.index(g), room_key(r["room"]))
    ordered = sorted(census.values(), key=okey)
    for r in ordered:
        r.pop("ward_rows_full", None)
    out_census = {"date": today, "cold": cold, "roster_sent": bool(roster), "list_date": (as_today or {}).get("list_date"),
                  "patients": [{k: v for k, v in r.items() if k not in ("ward_rows", "ams_block")} for r in ordered],
                  "archived_today": archived_today, "single_dose": single_dose,
                  "paeds": [r["name"] + " " + r["room"] for r in ordered if "paeds" in r["tags"]] + [
                      "%s %s (AS list, not on census)" % (p["room"], p["name"]) for p in (as_today or {}).get("patients", [])
                      if "paeds" in p.get("flags", []) and not any(c["mrn"] == p["mrn"] for c in ordered)],
                  "no_fellow": [r["name"] + " " + r["room"] for r in ordered if r.get("no_fellow")],
                  "ams_summary": {k: [r["name"] for r in ordered if r["ams_status"] == k] for k in ("present", "stale", "absent")}}
    jdump(out_census, os.path.join(a.out, "census.json"))
    # Rule E (Chris, 07.09.2026): "new to service" = on today's AS list and not yesterday's
    # AND no row in any ward handoff doc, OR named (new) on today's roster. Written here so
    # render_delta.py and the handout shading never depend on a hand-made list.
    delta_new = {p["mrn"] for p in delta.get("new", [])} if delta.get("computed") else set()
    new_mrns = sorted({r["mrn"] for r in ordered if r.get("mrn") and (
        (r["mrn"] in delta_new and r["orphan"]) or "new" in r["tags"])})
    jdump(new_mrns, os.path.join(a.out, "new_mrns.json"))
    # 11.11.2026 (Chris): NEW TO SERVICE in the Delta Report = new on today's list AND not mentioned in that day's
    # update (update emails, fellows' service list): practically unknown to the service until the email.
    upd = ""
    for f in (a.update_text or []):
        try:
            upd += "\n" + open(f, encoding="utf-8", errors="ignore").read().lower()
        except OSError:
            pass
    def _mentioned(p):
        if p.get("mrn") and re.search(r"(?<!\d)%s(?!\d)" % re.escape(str(p["mrn"])), upd):
            return True
        toks = [t for t in re.sub(r"[^a-z ]+", " ", (p.get("name") or "").lower()).split() if len(t) >= 4]
        return bool(toks) and re.search(r"\b%s\b" % re.escape(toks[-1]), upd) is not None  # surname, in name order
    nts = sorted(p["mrn"] for p in delta.get("new", []) if p.get("mrn") and not _mentioned(p)) if delta.get("computed") else []
    jdump(nts, os.path.join(a.out, "new_to_service.json"))
    # census "new" follows the same rule, so the handout shades exactly the rule-E patients.
    for r in ordered:
        r["new"] = bool(r.get("mrn") in new_mrns) if new_mrns or delta.get("computed") else r["new"]
    for r in ordered:  # OVERLAY_6 4c/4l: (new) only on the first day, unless today's email says (new); re-cs is never (new)
        if "re-cs" in r["tags"]:
            r["new"] = False
        elif (reg.p[r["pid"]].get("first_seen") or today) < today and "new" not in r["tags"]:
            r["new"] = False
    out_census["patients"] = [{k: v for k, v in r.items() if k not in ("ward_rows", "ams_block")} for r in ordered]
    out_census["cs_id_offlist"] = [{k: v for k, v in o.items() if k != "row"} for o in cs_offlist]
    jdump(out_census, os.path.join(a.out, "census.json"))
    jdump(delta, os.path.join(a.out, "delta.json"))
    jdump({r["pid"]: r["ward_rows"] for r in ordered}, os.path.join(a.out, "ward_rows.json"))
    # 27.11.2026 (Chris): a record that left the ID list becomes Discharged only when every source drops the patient.
    # Seen today on the AS list (any order, MRN), in a fresh handoff row (name, age-checked) or in an update email
    # (MRN or surname) = still in hospital: in_hospital_seen = today keeps the feed status at Off service.
    as_mrns = {str(q.get("mrn")) for q in ((as_today or {}).get("patients") or []) if q.get("mrn")}
    fresh_rows = [w for w in (wards or []) if row_is_fresh(w, today)]
    mail = ""
    for f in (a.update_text or []):
        if not f.endswith(".json"):
            try:
                mail += "\n" + open(f, encoding="utf-8", errors="ignore").read().lower()
            except OSError:
                pass
    def _in_mail(rec):
        if rec.get("mrn") and re.search(r"(?<!\d)%s(?!\d)" % re.escape(str(rec["mrn"])), mail):
            return True
        toks = [t for t in re.sub(r"[^a-z ]+", " ", (rec.get("name") or "").lower()).split() if len(t) >= 4]
        return bool(toks) and re.search(r"\b%s\b" % re.escape(toks[-1]), mail) is not None
    for pid, rec in reg.p.items():
        if pid in census or rec.get("active") or not (rec.get("archived") or rec.get("archive_note_sent")):
            continue
        if (rec.get("mrn") and str(rec["mrn"]) in as_mrns) or _in_mail(rec) \
                or ward_lookup(fresh_rows, rec.get("name") or "", age=patient_age(rec), mrn=rec.get("mrn")):
            rec["in_hospital_seen"] = today
    state["next_pid"] = reg.next
    state["_census_pids"] = [r["pid"] for r in ordered]
    orphans = [r for r in ordered if r["orphan"]]
    nrows = len(adult_rows)  # the adult docs' rows: main's guard counts exactly these
    prev_stats = dict(state.get("run_stats") or {})   # keep the PREVIOUS run for the guard
    state["run_stats"] = {"orphans": len(orphans), "ward_rows": nrows, "census": len(ordered)}
    # Pediatrics Handoff (05.12.2026): its own numbers, kept only when the doc is in play, for its own fall check
    try:
        wstats = load_opt(a.ward_stats) if a.ward_stats else None
    except Exception:
        wstats = None
    wstats = wstats if isinstance(wstats, dict) else {}
    pst = wstats.get("peds") if isinstance(wstats.get("peds"), dict) else {}
    npeds = len(wards or []) - nrows
    peds_out = pst.get("status") in ("missing", "failed") if pst else npeds == 0
    if npeds or pst:
        state["run_stats"]["ward_rows_peds"] = npeds
        state["run_stats"]["peds_left_out"] = bool(peds_out)
    jdump(state, os.path.join(a.out, "state_matched.json"))
    flags += reg.flags[len(flags) and 0:]  # registry flags gathered during matching
    seen = set(); fl = cap_phonetic([f for f in flags if not (f in seen or seen.add(f))])
    open(os.path.join(a.out, "flags.txt"), "w", encoding="utf-8").write("\n".join(fl) + ("\n" if fl else ""))
    open(os.path.join(a.out, "pending_check.txt"), "w", encoding="utf-8").write("\n".join(pend_lines) + ("\n" if pend_lines else ""))

    # 7. Packets: the only patient text the synthesiser reads.
    L = []
    for r in ordered:
        prev = reg.p[r["pid"]].get("synth", {})
        hdr = "=== %s | %s | %s | fellow:%s | tags:%s | %s | %s | prov:%s | AS:%s | AMS:%s" % (
            r["pid"], r["room"], r["name"], r["fellow"] or r.get("ams_fellow", "") or "?", ",".join(r["tags"]) or "-",
            "NEW" if r["new"] else "known", "ORPHAN(no ward row)" if r["orphan"] else "ward row",
            ">".join(r["provenance"]), "; ".join("%s %s %s" % (o["drug"], o["freq"], "~" + ddmm(o["valid_from"])) for o in r["as_orders"]) or "-",
            r["ams_status"])
        L.append(hdr)
        if r.get("as_age"):
            L.append("AS: age %s, admitted %s, CrCl %s" % (r.get("as_age"), ddmm(r.get("as_admission")), (r.get("as_crcl") or "?")[:12]))
        if r.get("age_source", "").startswith("AS list"):
            L.append("AGE: %s (%s; the one_liner age prefix says this, whatever a handoff or the AMS sheet says)" % (r["age"], r["age_source"]))
        for row in r["ward_rows"][:2]:
            L.append("--- ward doc %s | room %s | DOA %s | UC %s | consults %s" % (row.get("doc"), row.get("room"), row.get("doa") or "?", row.get("uc") or "?", ", ".join(row.get("consults", [])) or "-"))
            for cell in ("HDR", "ACTIVE", "ABX", "MEDS", "PENDINGS", "SYNTHESIS", "OTHER"):
                if row.get("cells", {}).get(cell):
                    L.append("[%s] %s" % (cell, row["cells"][cell]))
            if not row.get("cells"):
                L.append("[TEXT] " + (row.get("text") or ""))
        if r["orphan"] and r.get("ams_block"):
            L.append("--- AMS archive (deep text, not current): " + (r["ams_block"].get("text") or "")[:3000])
        if prev.get("one_liner"):
            L.append("--- yesterday: " + prev["one_liner"])
            for i in prev.get("issues", []):
                L.append("  issue: %s | abx: %s" % (i.get("dx"), "; ".join(i.get("abx", []))))
            if prev.get("abx_other"): L.append("  abx_other: " + "; ".join(prev["abx_other"]))
            if prev.get("micro"): L.append("  micro: " + " || ".join(prev["micro"]))
            if prev.get("vitals"): L.append("  vitals: " + " || ".join(prev["vitals"]))
            if prev.get("pendings"): L.append("  pendings: " + " || ".join(prev["pendings"]))
            if prev.get("log_im"): L.append("  log_im: " + prev["log_im"])
            if prev.get("log_id"): L.append("  log_id: " + prev["log_id"])
        L.append("")
    for o in cs_offlist:
        L.append("=== OFFLIST %s | %s | %s | off the ID list since %s | still ID consulted or UC ID in the %s doc -> SIGNED_OFF one-liner only"
                 % (o["pid"], o["room"], o["name"], o.get("archived"), o.get("doc")))
        for cell in ("HDR", "ACTIVE", "ABX", "PENDINGS", "SYNTHESIS"):
            if o["row"].get("cells", {}).get(cell):
                L.append("[%s] %s" % (cell, o["row"]["cells"][cell]))
        prev0 = reg.p[o["pid"]].get("synth") or {}
        if prev0.get("one_liner"):
            L.append("--- last entry: " + prev0["one_liner"])
        L.append("")
    open(os.path.join(a.out, "packets.txt"), "w", encoding="utf-8").write("\n".join(L))
    print("census %d (new %d, orphans %d, archived today %d, single-dose shots %d), roster=%s, AS list=%s, wards rows=%s, AMS blocks=%s, delta_computed=%s, flags=%d, pending checks=%d, cold=%s" % (
        len(ordered), sum(r["new"] for r in ordered), sum(r["orphan"] for r in ordered), len(archived_today), len(single_dose),
        "sent" if roster else "none", (as_today or {}).get("list_date"), len(wards) if wards else 0, len(ams) if ams else 0,
        delta["computed"], len(fl), len(pend_lines), cold))

    # Orphan guard. On 08.09.2026 a parser fault silently dropped 14 ward rows and five
    # patients were published as "no documentation anywhere" when the ward docs held full
    # entries. A cluster of orphans is far more likely to be a parsing failure than a
    # hospital-wide documentation failure, so stop and make someone look.
    prev = prev_stats
    reasons = []
    if ordered and len(orphans) / len(ordered) > ORPHAN_FRACTION:
        reasons.append("%d of %d patients (%.0f%%) have no ward row, over the %.0f%% ceiling"
                       % (len(orphans), len(ordered), 100 * len(orphans) / len(ordered),
                          100 * ORPHAN_FRACTION))
    if prev.get("orphans") is not None and len(orphans) - prev["orphans"] >= ORPHAN_JUMP:
        reasons.append("orphans jumped %d -> %d since the last run" % (prev["orphans"], len(orphans)))
    if prev.get("ward_rows") and nrows < prev["ward_rows"] * (1 - WARDROW_DROP):
        reasons.append("parsed ward rows fell %d -> %d" % (prev["ward_rows"], nrows))
    # the Pediatrics Handoff only: its rows fell 15%+ since the last run, unless it is missing or failed today or
    # was on the last run (then it is left out, and its rows were never in the adult count above)
    if prev.get("ward_rows_peds") and not peds_out and not prev.get("peds_left_out") \
            and npeds < prev["ward_rows_peds"] * (1 - WARDROW_DROP):
        reasons.append("parsed Pediatrics Handoff rows fell %d -> %d" % (prev["ward_rows_peds"], npeds))
    if reasons:
        print("")
        print("ORPHAN ALERT: " + "; ".join(reasons) + ".")
        for r in orphans:
            print("   %-6s %-8s %s" % (r["pid"], r.get("room", "?"), r["name"][:34]))
        print("Check the ward-doc parser before building. Confirm each name really is absent "
              "from the floors, ICU, cardiology and neurology documents:")
        print("   for f in floors icu cardio neuro; do grep -ci '<surname>' in/$f.json; done")
        print("Re-run with --allow-orphans once the parse is confirmed sound.")
        if not a.allow_orphans:
            # OVERLAY_6 4q: grep the ward JSONs for each orphan's surname instead of all-or-nothing.
            wd = os.path.dirname(os.path.abspath(a.wards))
            blobs = [open(os.path.join(wd, f + ".json"), encoding="utf-8", errors="ignore").read().lower()
                     for f in ("floors", "icu", "cardio", "neuro") if os.path.exists(os.path.join(wd, f + ".json"))]
            conf = set()
            if a.orphans_confirmed and os.path.exists(a.orphans_confirmed):
                conf = {norm_name(l) for l in open(a.orphans_confirmed, encoding="utf-8") if l.strip()}
            unconfirmed = []
            for r in orphans:
                toks = [t for t in re.findall(r"[a-z]+", r["name"].lower()) if len(t) > 3]
                sur = toks[-1] if toks else ""
                hits = sum(b.count(sur) for b in blobs) if sur else -1
                ok = norm_name(r["name"]) in conf or (blobs and sur and hits == 0)
                print("   grep %-14s %s in %d ward docs: %s" % (sur or "?", hits, len(blobs), "absent, confirmed" if ok else "PRESENT or unchecked"))
                if not ok:
                    unconfirmed.append(r["name"])
            if unconfirmed:
                print("orphan guard: %d orphan(s) not confirmed absent: %s" % (len(unconfirmed), ", ".join(unconfirmed)))
                sys.exit(2)
            print("orphan guard: all %d orphans confirmed absent by grep or --orphans-confirmed; proceeding" % len(orphans))
    else:
        print("orphan guard: %d/%d orphans, %d ward rows, no jump vs last run"
              % (len(orphans), len(ordered), nrows))


if __name__ == "__main__":
    main()
