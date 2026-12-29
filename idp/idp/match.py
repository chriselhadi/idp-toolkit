#!/usr/bin/env python3
"""Mechanical pass: membership, identity (pid), room resolution, AMS audit, AS delta, packets.

Usage: match.py <state.json|MISSING> <as_today.json|MISSING> <wards.json|MISSING> <ams.json|MISSING> <outdir>
                --date DD.MM.YYYY [--roster roster.txt] [--as-yday as_yday.json]
                [--update-text email.txt service_list.json] [--as-missing] [--last-delta-sent DD.MM.YYYY]
                [--ward-stats ward_stats.json] [--service-lists sl1.json ...] [--edits edits.json]
Writes outdir/census.json, delta.json, flags.txt, packets.txt, pending_check.txt. Prints counts only.

Membership (rule B, Chris 28.11.2026): the roster plus yesterday's list; a patient leaves only on a fellow removal
(service list removed[] or the app final note; "removed: ..." flags). An update email never removes anyone (Chris
14.12.2026: the active list is the AMS app's latest edit, taken as is): no sign off line, no roster block omission.
Absence from every source flags "possibly gone: <pid> ..."; on 2 complete runs in a row it drops the patient (archived
"absent 2 runs", Chris 10.12.2026; state absent_runs, absent_slots). A removed patient re-enters on an AS list start,
a handoff Cs ID / UC ID row or an update email dated after the removal ("re-entered: <pid> <source>").
App removals stick (Chris 10.12.2026): removed[] of every service list file since the last run (--service-lists) and the
app final notes (--edits) remove; a patient removed in the app comes back only when the app lists them again after
the removal, and any other source naming them is ONE question per run (outdir/membership_q.json).
Pediatrics Handoff rows (doc "Pediatrics", 05.12.2026) only enrich: they link to census patients by MRN (else name
and age) and never add, re-enter or list anyone off-list; a fresh Cs ID row whose MRN is not on the
census or removed[] goes to outdir/peds_cs_id.json (run.py prep: one [membership] run item).
Removed with a Cs ID tag (Chris 19.12.2026): a patient removed in the app (now or on an earlier run) who still carries
a Cs ID / UC ID row in a handoff (adult or Pediatrics, by MRN) is settled: no question, one "not re-entered: ...
settled" flag; a roster line or a new admission (a row's own DOA, or the AS admission date, on or after the removal
day) keeps the question; a row with no known DOA is the same stay only within SAME_STAY_UNKNOWN_DAYS of the removal.
Removed patient new on the AS list (Chris 20.12.2026): removed in the app on an earlier run, new on today's AS list
(no AS row yesterday, once-only included), matched by MRN, by repeated orders that start after the removal day: a new admission (new
pid, readmitted_from; the earlier stay superseded_by), "re-entered: <pid> back on the AS list ...", no question. It wins
over the Cs ID tag rule; that rule's AS admission date question stays only where the orders test fails.
Newer record (Chris 22.12.2026): an update email never reopens a removed record when the patient has a newer one
(newer_record), on the list or not: one settled "not re-entered: ..." line. A roster line, AS row or handoff row that
matches the old record goes to the newer one (Registry.newest).
Orphan guard: main's rules on the adult docs' rows; a separate 15% fall check on the Pediatrics rows, left out when
--ward-stats (parse_wards --stats) says that doc is missing or failed today, or was on the last run. --as-missing (rule C): no AS list by 08:00, rooms from --as-yday, no delta, the state
keeps as_missing_days for the next delta.
"""
import sys, os, re, json, argparse, hashlib, datetime as dt
sys.path.insert(0, os.path.dirname(__file__))
from common import (WARD_ORDER, parse_bed, room_key, norm_name, name_tokens, name_sim, parse_date, ddmm, jload, jdump, DOSE_RE)
from doses import CHECKS_DOSE, LOADING  # noqa: E402  checks_R's dose pattern (a verbatim copy) and the loading-dose pass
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


NAME_MRN_SIM = 0.34   # least name similarity for one patient under one MRN (Registry.find, name_conflict)


class Registry:
    def __init__(self, state):
        self.p = state["patients"]
        self.next = state.get("next_pid", 1)
        self.flags = []
        self.moved = {}   # (newer pid, row name) -> what newest() moved there this run: old pid, name, new_name, doc

    def find(self, name, mrn=None, age=None, sex=None):
        nn = norm_name(name)
        live = [(pid, rec) for pid, rec in self.p.items() if not rec.get("superseded_by")]   # a stay closed by a readmission
        if mrn:
            for pid, rec in live:
                if rec.get("mrn") and rec["mrn"] == mrn:
                    # MRN + phonetic name (02.11.2026): a shared MRN under a different name is flagged, not merged
                    if max(name_sim(name, a) for a in [rec["name"]] + rec.get("aliases", [])) >= NAME_MRN_SIM or len(name_tokens(name)) < 2:
                        return self.newest(pid, mrn, name), "mrn"
                    self.flags.append("MRN %s carries '%s' but %s is %s: not merged, check the MRN" % (mrn, name, pid, rec["name"]))
                    return None, None
        for pid, rec in live:
            if nn and nn in [norm_name(a) for a in [rec["name"]] + rec.get("aliases", [])]:
                return self.newest(pid, mrn, name), "name"
        toks = name_tokens(name)
        best, score = None, 0.0
        for pid, rec in live:
                  toks = name_tokens(name)
        best, score = None, 0.0
        for pid, rec in live:
            if mrn and rec.get("mrn") and rec["mrn"] != mrn:
                continue  # a different stored MRN vetoes a fuzzy name match
            for a in [rec["name"]] + rec.get("aliases", []):
                j = name_sim(name, a)
                if j > score:
                    best, score = pid, j
        self.last_score = score  # OVERLAY_6 4o
        if best and score >= 0.5 and len(toks) >= 2:
            best = self.newest(best, mrn, name)
            self.flags.append("close match: '%s' -> %s (%s), jaccard %.2f: accepted, check" % (name, best, self.p[best]["name"], score))
            return best, "close"
        self.phonetic_candidates(name, mrn, age, sex)
        return None, None

    def newest(self, pid, mrn, name):
        """The record a source's row goes to once it matched `pid`: the patient's newer record (newer_record), else pid
        (Chris 22.12.2026). Never a closed stay, nor for a row whose own MRN is another patient's; and app removals stick:
        an old record removed in the app gives way only to a live record, or to one removed in the app no earlier. A row name
        the newer record does not carry is flagged (new_name; the "read as" flag)."""
        new, old = newer_record(self.p, pid), self.p[pid]
        rec = self.p.get(new)
        if not rec or rec.get("superseded_by") or mrn_differs(mrn, rec.get("mrn")):
            return pid
        if app_removed(old) and not rec.get("active") and not (app_removed(rec) and removal_date(rec) >= removal_date(old)):
            return pid
        nn = norm_name(name)
        self.moved.setdefault((new, nn), {"old": pid, "name": name, "doc": None, "new_name": nn not in
                                          [norm_name(a) for a in [rec["name"]] + rec.get("aliases", [])]})
        return new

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
        if name and norm_name(name) not in [norm_name(a) for a in [rec["name"]] + rec["aliases"]]:
            rec["aliases"].append(name)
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
    """--update-text files -> (service list dict or None, [{"ts", "text"}] update emails). A text file may hold several
    emails, each starting with a line "=== <ISO time>"; text without such a line is an email received today."""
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
        cur = {"ts": today + "T00:00:00", "text": [], "undated": True}   # no '=== <time>' line: read as received today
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
        e["text"] = "\n".join(e["text"])
    emails.sort(key=lambda e: e["ts"])
    return svc, emails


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


def _surname(name):
    toks = [t for t in re.sub(r"[^a-z ]+", " ", (name or "").lower()).split() if len(t) >= 3]
    return toks[-1] if toks else ""


def names_line(line, name, mrn=None):
    """True when an email line names the patient: MRN, or surname plus another name token (spelling variants allowed)."""
    low = line.lower()
    if mrn and re.search(r"(?<!\d)%s(?!\d)" % re.escape(str(mrn)), low):
        return True
    words = re.sub(r"[^a-z ]+", " ", low).split()
    toks = [t for t in re.sub(r"[^a-z ]+", " ", (name or "").lower()).split() if len(t) >= 3]
    if len(toks) < 2:
        return False
    from difflib import SequenceMatcher
    def has(t):
        return any(w == t or (len(t) >= 4 and len(w) >= 4 and SequenceMatcher(None, w, t).ratio() >= 0.8) for w in words)
    return has(toks[-1]) and any(has(t) for t in toks[:-1])


EMAIL_SEEN_DAYS = 30   # a line asked for a removal is asked again on the 30th day after, not before


def line_hash(ln):
    """The key of an email line for the once-per-text rule: the line in lower case with only whitespace runs, quote
    marks, a bullet at the line start, trailing dots and reply markers folded; every other character stays (commas,
    brackets, asterisks, signs, arrows, the real minus, comparison and math symbols).
    Nothing else is removed: a different date, score or count in the same words is a new text, asked again (a digest
    line carrying today's date or a clock time asks every day: the safe direction, never a hidden change)."""
    t = (ln or "").lower()
    t = re.sub(r"^\s*>+(?:\s+>+)*\s+(?=[^\d+\-<>=\u2212.])", "", t)   # reply markers, unless a number or sign follows ('> 10 WBC')
    t = re.sub(r"^\s*[*\u2022\-]\s+", "", t)                              # a bullet at the line start
    t = re.sub(r"\.+\s*$", "", t)                                        # trailing dots
    t = re.sub(r"[\"'\u2018\u2019\u201c\u201d`]", "", t)                  # quote marks
    return hashlib.sha1(" ".join(t.split()).encode("utf-8")).hexdigest()[:10]


def named_for_id(text, name, mrn=None):
    """An email line that names the patient and is not a sign-off line, else None."""
    for ln in (text or "").splitlines():
        if ln.strip() and not SIGNOFF.search(ln) and names_line(ln, name, mrn):
            return ln
    return None


def parse_line_room(line):
    p = _parse_roster_line(line or "")
    if p and p.get("room") and p["room"] != "?":
        room, grp, _ = parse_bed(p["room"])
        return room, grp
    return None


# ---- App removals (Chris 10.12.2026): every service list file since the last run, matched exactly; removals stick ----
def _fold(t):
    """Lower case, accents dropped as common.norm_name drops them (NFKD; 'Zénéa' = 'Zenea'), apostrophes dropped
    ("Ro'ed" = "Roed", "O'Nettle" = "ONettle")."""
    import unicodedata
    t = unicodedata.normalize("NFKD", t or "")
    return "".join(ch for ch in t if not unicodedata.combining(ch)).lower().replace("'", "").replace("\u2019", "")


_TITLE = re.compile(r"^\s*(?:mr|mrs|ms|dr)\.?\s+", re.I)   # never 'Baby' ('Baby Sora Kettle' is not 'Sora Kettle')


def _clean_name(name):
    """A name without a trailing bracketed tag ('X (UC)') or leading titles ('Mr', 'Mrs', 'Ms', 'Dr');
    not text: ''."""
    if not isinstance(name, str):
        return ""
    t = re.sub(r"(?:\s*\([^)]*\))+\s*$", "", name)
    while _TITLE.match(t):
        t = _TITLE.sub("", t, count=1)
    return t


def _entry_words(name):
    """Every word of a name, one-letter initials included ('Golf J. Will' is not 'Golf Will')."""
    return re.sub(r"[^a-z ]+", " ", _fold(_clean_name(name))).split()


def names_equal(a, b):
    """One name is the other: the same words in the same order, initials included, accents folded,
    titles and a trailing bracketed tag left out; a name with no Latin letter by its own text, spaces folded."""
    wa, wb = _entry_words(a), _entry_words(b)
    if wa or wb:
        return wa == wb
    ta, tb = _arabic_fold(a), _arabic_fold(b)
    return bool(ta) and ta == tb


def _arabic_fold(name):
    """A name with no Latin letter compared as text: spaces folded, the alef forms read as one, harakat and tatweel dropped."""
    t = re.sub(r"[\u064B-\u0652\u0670\u0640]", "", _clean_name(name))
    t = re.sub(r"[\u0622\u0623\u0625\u0671]", "\u0627", t)
    return " ".join(t.split())


def same_words(name, rec):
    """The name is the record's name or an alias (names_equal, Arabic script included)."""
    return any(names_equal(name, a) for a in [rec.get("name", "")] + (rec.get("aliases") or []))


def svc_resolve(q, recs):
    """The ONE registry record a service list entry names: ('one', pid), ('amb', [pids]) or ('none', why).
    A pid decides (lenient form: 'p6', '6', ' P0006 '), unless the entry's name and MRN both contradict that record (then
    ambiguous: a question); else the MRN (two set MRNs only; an entry with an MRN never matches by name); else the name,
    every token the same and in the same order. More than one record: ambiguous, nobody is removed."""
    qp, qm = _pid(q.get("pid")), mrn_norm(q.get("mrn"))
    # a record closed by a readmission after sign-off (Chris 16.12.2026) names its successor; it is no record of its own
    seen = set()
    while qp in recs and recs[qp].get("superseded_by") and qp not in seen:
        seen.add(qp); qp = recs[qp]["superseded_by"]
    recs = {k: x for k, x in recs.items() if not x.get("superseded_by")}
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
        if (qm and rm and qm != rm) and (qn and not name_is(r)):
            # the pid decides, unless the entry's MRN AND its name are both another patient's (a stale or reused pid): ask
            return "amb", [qp] + [k for k, x in recs.items() if k != qp and ((qm and mrn_norm(x.get("mrn")) == qm) or name_is(x))][:3]
        return "one", qp
    if qm:
        hits = [k for k, x in recs.items() if mrn_norm(x.get("mrn")) == qm]
        if hits and qn and not any(name_is(recs[k]) for k in hits):
            other = [k for k, x in recs.items() if k not in hits and name_is(x)]
            if other:   # the name is exactly another record's: an MRN typo or a wrong name; nobody, a [note]
                return "amb", (hits + other)[:4]
        if hits or not qn:
            return pick(hits, "MRN %s is no record" % qm)
        # no record carries the MRN: the name, among records with no MRN (a record added from the roster has none)
        return pick([k for k, x in recs.items() if not mrn_norm(x.get("mrn")) and name_is(x)], "MRN %s is no record" % qm)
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
        elif kind == "amb":   # a re-add that fits more than one record re-adds nobody
            extra.setdefault("bad", []).append("a service list patient entry (%s) fits more than one record (%s): nobody re-added"
                                               % (_pid(q.get("pid")) or q.get("name") or "?", ", ".join(v)))
    def live(pid):   # a stay closed by a readmission after sign-off (Chris 16.12.2026): its notes belong to the new record
        seen = set()
        while pid in recs and recs[pid].get("superseded_by") and pid not in seen:
            seen.add(pid); pid = recs[pid]["superseded_by"]
        return pid
    for key in ("notes", "signoff", "signoff_wait", "plan_dc"):
        for n in extra.get(key) or []:
            n["pid"] = live(n["pid"])
    extra["undated"] = [live(p) for p in extra.get("undated") or []]
    for n in extra.get("signoff") or []:
        if n["pid"] not in recs:
            extra.setdefault("bad", []).append("an app plan note signed off for %s, which is no record" % n["pid"])
    for n in extra.get("notes") or []:
        if n["pid"] not in recs:
            extra.setdefault("bad", []).append("an app final note for %s, which is no record" % n["pid"])
    return extra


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
    """True when time a is after time b, both parsed as datetimes; False when either does not parse."""
    x, y = _parse_ts(a), _parse_ts(b)
    return bool(x and y and x > y)   # an unparseable time is no time


try:
    from zoneinfo import ZoneInfo
    BEIRUT = ZoneInfo("Asia/Beirut")
except Exception:   # no tz database: Beirut's winter offset
    BEIRUT = dt.timezone(dt.timedelta(hours=2))


def _local_date(at):
    """The Beirut date (YYYY-MM-DD) of a timestamp ('...T01:00:00+02:00' is that day in Beirut), else ''."""
    d = _parse_ts(at)
    return d.astimezone(BEIRUT).date().isoformat() if d else ""


def _beirut_midnight(day):
    """Midnight starting `day` (YYYY-MM-DD) in Beirut, as an aware datetime."""
    return dt.datetime.combine(dt.date.fromisoformat(day), dt.time(0), BEIRUT)


def _pid(v):
    """A pid as the registry writes it: 'P0002'; an integer 2 becomes 'P0002'."""
    if isinstance(v, bool):
        return ""
    if isinstance(v, int):
        return "P%04d" % v
    if not isinstance(v, str):
        return ""
    m = re.match(r"^\s*[Pp]?\s*0*(\d{1,6})\s*$", v)   # 'p6', '6', ' P0006 ', 'p0006'
    return "P%04d" % int(m.group(1)) if m else v.strip()


FINAL_NOTE = re.compile(r"\s*final\s+note\s*[-:\u2013]?\s*(?:on\s+)?leaving\s+(?:the\s+)?ID\s+list\b", re.I)
# Chris 16.12.2026: "signed off" written in the app plan is a sign-off: the patient leaves the ID list on the next run
# (the first run whose Beirut date is after the note's). Only the words "signed off" count, said by ID: not "signed out",
# not a question, not under a negation or a condition (before or after it in the same sentence), not another service
# ("Surgery signed off", "signed off by pharmacy"), not "Nobody signed off". Text that does not count is the plan note
# question (plan_dc), never a removal.
PLAN_SIGNOFF = re.compile(r"\bsigned[\s-]*off\b", re.I)
PLAN_SIGNOFF_NOT = re.compile(r"\b(?:not|never|no|nobody|none|if|once|when|until|unless|before|be|plan(?:ning)?\s+to)\b", re.I)
PLAN_SIGNOFF_AFTER = re.compile(r"\b(?:after|pending|until|unless|awaiting|await|tomorrow|previous(?:ly)?|in\s+error|on\s+hold|wrong\s+patient|reversed|f/u|follow[\s-]?up|continue\s+(?:to\s+)?monitor\w*)(?![\w/])", re.I)   # in the whole sentence after it
PLAN_SIGNOFF_AFTER_CLAUSE = re.compile(r"\b(?:when|once|if)\b", re.I)   # only up to the next comma ("signed off, call back if fever")
# a re-involvement later in the same plan note cancels it ("Signed off 10/12, re-consulted 15/12, following daily")
PLAN_REINVOLVED = re.compile(r"\b(?:re-?\s*consult(?:ed|s)?|re-?\s*(?:engaged|involved|opened|referred|called)|new\s+consult|consulted\s+again|(?:following|seen|picked\s+up|see)\s+again|(?:still|continu\w*(?:\s+to)?|keep(?:\s+on)?)\s+(?:ID\s+)?follow\w*|now\s+following|resum\w*|restart\w*|readmitted|ID\s+back|back\s+(?:on|under|to))\b", re.I)
PLAN_SIGNOFF_NO = re.compile(r"^\s*[:,=-]?\s*no\b", re.I)   # "signed off: no"
PLAN_SIGNOFF_SUBJ = re.compile(r"^(?:(?:the\s+)?(?:ID|infectious\s+diseases?|AMS|we)(?:\s+(?:team|service|fellow|consult))?\s*)?"
                               r"(?:\s*\b(?:has|have|is|was|now|been|already)\b)*\s*$", re.I)
PLAN_SIGNOFF_BY = re.compile(r"^\s*(?:by|from)\s+(?:the\s+)?(?!(?:the\s+)?(?:ID|infectious\s+diseases?|AMS|us)\b)", re.I)
PLAN_DATE = re.compile(r"^\s*\(?\d{1,2}[/.]\d{1,2}(?:[/.]\d{2,4})?\)?\s*[:,-]?\s*")


def plan_signed_off(plan):
    """True when an app plan text says ID signed the patient off (Chris 16.12.2026, see PLAN_SIGNOFF above). Each
    'signed off' is read in its sentence (split at '.', ';', '!', '?' and line breaks): no negation or condition word
    before it in the sentence, no condition word after it (pending, awaiting, until, after, unless: in the sentence;
    if, when, once: up to the next comma), no '?' ending the sentence, no 'no' right after it, no re-involvement later
    in the note (re-consulted, re-engaged, now following, resumed, back on), no 'by <service>'
    other than ID right after it, and nothing before it in its clause (after the last ',' or ':') but an ID subject
    ('ID', 'ID team', 'we', 'has', 'now') or a date."""
    t = plan or ""
    for m in PLAN_SIGNOFF.finditer(t):
        head = re.split(r"[.;!?\n]", t[:m.start()])[-1]
        tail_m = re.search(r"[.;!?\n]", t[m.end():])
        tail = t[m.end():m.end() + tail_m.start()] if tail_m else t[m.end():]
        if tail_m and t[m.end() + tail_m.start()] == "?":
            continue
        if PLAN_SIGNOFF_NOT.search(head) or PLAN_SIGNOFF_AFTER.search(tail) or PLAN_SIGNOFF_BY.search(tail) \
                or PLAN_SIGNOFF_AFTER_CLAUSE.search(tail.split(",")[0]) or PLAN_SIGNOFF_NO.search(tail) \
                or PLAN_REINVOLVED.search(t[m.end():]):
            continue
        subj = PLAN_DATE.sub("", re.split(r"[,:]", head)[-1]).strip()
        if PLAN_SIGNOFF_SUBJ.match(subj):
            return True
    return False


PLAN_DEPARTURE = re.compile(r"\b(?:discharg\w*|signed\s+(?:off|out)|sign\s*-?\s*off|went\s+home|off\s+(?:the\s+|our\s+)?ID\s+list|"
                            r"passed\s+away|expired)\b", re.I)


def load_removals(svc_paths, edits_path, cutoff, today=None, svc_today=None):
    """Every removal the run reads (Chris 10.12.2026, 'every removal since the last run'), checked the same way for
    today's service list (`svc_today`, the dict) and the other files since the last run (`svc_paths`), plus the app
    edit files whose Plan starts 'Final note on leaving the ID list' (any pid). A removal counts from `cutoff` (the start
    of the last run's day) to the end of tomorrow: an older one was read by an earlier run (reading it again would remove
    a patient who came back since), a later one is an error. A removed[] entry or note with no usable time is a question
    ('undated'), never a removal. Malformed files and entries are read as absent and named in `bad` for a [note]."""
    out = {"removed": [], "patients": [], "notes": [], "undated": [], "undated_q": [], "bad": [], "plan_dc": [],
           "signoff": [], "signoff_wait": []}
    lo = _beirut_midnight(cutoff[:10]) if cutoff else None   # the start of the last run's day, Beirut time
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
        def named(q, what):   # a name that is not text reads as no name, with a [note] naming the file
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
                out["undated_q"].append(q)   # no usable time: a question, never a removal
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
        # Chris 16.12.2026 review: only each record's LATEST plan edit in the window is read for a sign-off or a
        # departure question (a later "Not signed off, continue" wins over an earlier "Signed off"); final notes as before
        latest = {}
        for n_, e in enumerate(eds):
            if isinstance(e, dict) and e.get("kind") == "plan" and isinstance(e.get("fields") or {}, dict) and _pid(e.get("pid")) \
                    and isinstance(e.get("at"), str) and in_window(e.get("at")):
                k_ = _pid(e.get("pid"))
                if k_ not in latest or _parse_ts(e["at"]) >= _parse_ts(eds[latest[k_]]["at"]):
                    latest[k_] = n_
        for n_, e in enumerate(eds):   # a malformed entry is left out (and named in a [note]), never a crash
            if not isinstance(e, dict) or ("fields" in e and not isinstance(e["fields"], dict)):
                out["bad"].append("%s (%s: malformed edit)" % (os.path.basename(edits_path), _pid((e or {}).get("pid")) if isinstance(e, dict) else "?"))
                continue
            plan = str((e.get("fields") or {}).get("Plan") or "")
            pid = _pid(e.get("pid"))
            # the app writes a final note as a plan edit whose Plan starts "Final note on leaving the ID list <dd/mm/yy>"
            # (any case; spacing, a dash or colon and "on"/"the" may vary); a 'finalise' edit marks an AMS block ready, not a
            # departure. A plan edit that says discharged or signed off without that start is one question, never a removal
            if e.get("kind") != "plan" or not pid:
                continue
            at = e.get("at")
            if not FINAL_NOTE.match(plan):
                if latest.get(pid) != n_:
                    continue   # a later plan edit of this record decides
                if plan_signed_off(plan) and isinstance(at, str) and in_window(at):
                    # Chris 16.12.2026: a sign-off in the plan takes the patient off the ID list on the NEXT run: a note
                    # dated today (Beirut) waits; the next run still reads it (its cutoff is the start of this run's day)
                    w = "signoff_wait" if today and _local_date(at) >= today else "signoff"
                    out[w].append({"pid": pid, "at": at, "text": plan})
                elif PLAN_DEPARTURE.search(plan) and isinstance(at, str) and in_window(at):
                    out["plan_dc"].append({"pid": pid, "at": at, "text": plan})
                continue
            if not isinstance(at, str) or not _parse_ts(at):
                out["undated"].append(pid)   # an undated final note: a question, not a removal
            elif in_window(at):
                out["notes"].append({"pid": pid, "at": at})
            elif future(at):
                out["bad"].append("%s (%s final note in the future: %s)" % (os.path.basename(edits_path), pid, at))
    return out


NOTE_MAX = 400   # characters of one [note] line taken from service list entries


def one_line(t):
    """Text on one line: every whitespace run (newlines, tabs) folded to a single space."""
    return " ".join(str(t or "").split())


def note_text(t):
    """A [note] built from service list entry text: on one line, no route tag ('[gemini]') that entry text could carry,
    masked, at most NOTE_MAX characters ('[cut]')."""
    t = mask_doses(re.sub(r"\[[A-Za-z_][\w-]*\]", "", one_line(t)))
    t = one_line(t)
    return t if len(t) <= NOTE_MAX else t[:NOTE_MAX].rstrip() + " [cut]"


def mask_doses(t):
    """Text for a run item: every dose the run's dose pattern catches (common.DOSE_RE, which covers every pattern of
    checks_R's pattern, doses.CHECKS_DOSE, plus a whole-number loading-dose pass; no lab-name exception) replaced with '[dose removed]'; en and em
    dashes with a comma."""
    t = re.sub(r"\s*[\u2013\u2014\u2015]\s*", ", ", t or "")
    for _ in range(3):   # idempotent: the marker holds no digit; at most 3 passes until no pattern finds a dose
        if not (DOSE_RE.search(t) or CHECKS_DOSE.search(t) or LOADING.search(t)):
            break
        t = DOSE_RE.sub("[dose removed]", CHECKS_DOSE.sub("[dose removed]", LOADING.sub("[dose removed]", t)))
    return t


def _quote(ln, cut=100):
    """An email line for a question: short (`cut` characters; None: whole), no dose, no dash."""
    t = re.sub(r"\b\d+(?:\.\d+)?\s*(?:mg|g|gm|mcg|ug|iu|units?|ml|mmol)\b(?:\s*(?:q\d+h|bid|tid|qid|od|bd|iv|po|im|sc))*", " [dose removed] ", ln or "", flags=re.I)
    t = re.sub(r"\s+", " ", re.sub(r"[\u2013\u2014\u2015]+", " ", t)).strip()   # en and em dashes; a hyphen or minus stays
    return t if cut is None else t[:cut] + ("..." if len(t) > cut else "")


APP_REMOVAL = ("removed by a fellow in the service list", "removed by a fellow in the app")

# Absence (Chris 10.12.2026: "drop every patient dropped from the app. Otherwise, yes, 2 runs"): a census patient absent
# from every patient source of the day (the AS list, the roster or a service list patients[] entry, every handoff doc,
# the update emails) on ABSENT_K complete runs in a row is dropped on the last of them. The count lives in the state:
# absent_runs {pid: [n, last counted run, first absent run]} and absent_slots {slot: rows on the last 3 runs, "_on": day}.
ABSENT_K = 2
ABSENT_REASON = "absent %d runs" % ABSENT_K   # archived_reason of a patient dropped for absence (never an APP_REMOVAL)
ADULT_SLOTS = ("floors", "icu", "cardio", "neuro")
SLOT_KEEP = 0.6   # a source read with fewer rows than this share of its baseline is a short read: the count pauses
SLOT_RUNS = 5     # a doc's baseline: the largest row count of its last SLOT_RUNS good reads


def _slot(wstats, s):
    """One slot of parse_wards --stats, cleaned: {"status": str, "rows": int} (a malformed file never crashes)."""
    st = wstats.get(s) if isinstance(wstats, dict) and isinstance(wstats.get(s), dict) else {}
    rows = st.get("rows")
    return {"status": st.get("status") if isinstance(st.get("status"), str) else "missing",
            "rows": rows if isinstance(rows, int) and not isinstance(rows, bool) else 0}


SLOT_SEED = 3     # good reads of a doc before it can count a run (until then an absent patient is recorded at 0)
SHORT_NOTE = 5    # consecutive short reads of one source before the daily [note] that names the reset command
EMAIL_DAYS = 4    # an update email older than this is no evidence of presence (as a handoff row's dates)


def slot_ok(st, hist, floor=0):
    """One handoff doc counts as read for the absence count: status 'read' (a failed read is a missing doc) with rows,
    and at least SLOT_KEEP of its baseline: the largest row count of its last SLOT_RUNS good reads, or `floor` (the
    census patients last seen in that doc) when larger. A short read never enters the history, so a doc that stays short
    keeps pausing the count."""
    rows = st["rows"]
    if st["status"] != "read" or rows <= 0:
        return False
    h = [x for x in (hist or []) if isinstance(x, int) and not isinstance(x, bool)]
    return rows >= SLOT_KEEP * max(h + [floor or 0])


def ward_complete(wstats, hist=None, ref=None, floors=None):
    """{slot: read?} for the absence count; `hist`: each doc's good reads (absent_slots); `floors`: census patients last
    seen per doc (and a reset doc's recent size); `ref`: the largest adult-docs total known, which gates the adult docs
    together while any of them has fewer than SLOT_SEED good reads (a truncated doc in the seeding window does not pass)."""
    if not isinstance(wstats, dict) or not wstats:
        return {}
    hist = hist if isinstance(hist, dict) else {}
    floors = floors or {}
    ok = {s: slot_ok(_slot(wstats, s), hist.get(s) if isinstance(hist.get(s), list) else None, floors.get(s, 0)) for s in SLOTS}
    adult = list(ADULT_SLOTS)
    if isinstance(ref, int) and not isinstance(ref, bool) and ref and any(len(hist.get(s) or []) < SLOT_SEED for s in adult):
        tot = sum(_slot(wstats, s)["rows"] for s in adult if _slot(wstats, s)["status"] == "read")
        if tot < SLOT_KEEP * ref:   # the docs not read take the blame, else all of them
            bad = [s for s in adult if _slot(wstats, s)["status"] != "read"] or adult
            ok.update({s: False for s in bad})
    return ok


def slot_of(doc):
    """The parse_wards slot of a handoff row's doc ('Pediatrics' is the peds slot)."""
    return "peds" if doc == PEDS_DOC else doc if doc in SLOTS else None


def email_names(emails, name, mrn, today):
    """An update email is evidence that a patient is followed: an unquoted line naming them, in an email of the last
    EMAIL_DAYS days, that is not a sign-off line (a sign-off is settled by the removal rules)."""
    lo = (dt.date.fromisoformat(today) - dt.timedelta(days=EMAIL_DAYS)).isoformat()
    for e in emails:
        d = str(e.get("ts") or "")[:10]
        if not d or d < lo or d > today:
            continue
        for ln in str(e.get("text") or "").splitlines():
            t = ln.strip()
            if not t or t.startswith((">", "&gt;")) or SIGNOFF.search(t):
                continue
            if names_line(t.lower(), name, mrn):
                return True
    return False


def _ok_abs(v):
    """An absent_runs entry as the state keeps it: [n, last counted run, first absent run]."""
    return isinstance(v, list) and len(v) == 3 and isinstance(v[0], int) and not isinstance(v[0], bool) and v[0] >= 0 \
        and isinstance(v[1], str) and isinstance(v[2], str)
# the membership fields a same-day re-run restores (run_prev), the once-per-removal question memos among them
RUN_FIELDS = ("active", "archived", "archived_reason", "removed_at", "asked_plan", "asked_plan_on", "asked_email_seen",
              "signed_off", "so_gone", "superseded_by") + tuple(
    k for e in ("handoff", "as", "email", "roster") for k in ("asked_" + e, "asked_" + e + "_on", "asked_" + e + "_ev"))


def row_doa_iso(row, today, need_year=False):
    """The handoff row's own admission date (DOA, dd/mm[/yy]) as YYYY-MM-DD (at most 2 days ahead of today), else ''.
    Blanks around the separators are read ('18/ 12/2026'), and a four-digit year after a blank ('18/12 2026'); with
    need_year a date without its year is unknown ('')."""
    m = re.match(r"\s*(\d{1,2})\s*[./-]\s*(\d{1,2})(?:\s*[./-]\s*(\d{2,4})|\s+(\d{4}))?", str(row.get("doa") or ""))
    t0 = dt.date.fromisoformat(today)
    # a year after a blank only when it reads 20dd within a year of today ('18/12 2130' is a time: yearless 18/12)
    yr = m and (m.group(3) or (m.group(4) if m.group(4) and m.group(4).startswith("20") and abs(int(m.group(4)) - t0.year) <= 1 else None))
    if not m or (need_year and not yr):
        return ""
    try:
        y = int(yr) if yr else t0.year
        x = dt.date(y + 2000 if y < 100 else y, int(m.group(2)), int(m.group(1)))
        if not yr and x > t0 + dt.timedelta(days=2):
            x = x.replace(year=x.year - 1)   # 29/02 has no day last year: unknown
    except ValueError:
        return ""
    return x.isoformat() if x <= t0 + dt.timedelta(days=2) else ""


SAME_STAY_MAX_GAP_DAYS = 150   # a DOA further before the removal is read as unknown (a new-year slip: 10/01/2026 for 10/01/2027)
SAME_STAY_UNKNOWN_DAYS = 7   # Chris 19.12.2026 review: a tag with no known DOA is the same stay only this soon after the removal


def same_stay(row, rem, today):
    """True when a Cs ID / UC ID row of a record removed in the app on `rem` (YYYY-MM-DD) is from the same stay: its own
    DOA (with its year) before the removal day; with no known DOA, only when the removal is at most SAME_STAY_UNKNOWN_DAYS
    days old. A DOA on or after the removal day is a new admission, its year read or inferred (row_doa_iso: this year,
    last year when ahead); a yearless DOA before the removal, or one over SAME_STAY_MAX_GAP_DAYS before it, is unknown."""
    if (row_doa_iso(row, today) or row_doa_iso({"doa": row.get("doa_noyear")}, today)) >= str(rem)[:10] > "":
        return False
    doa = row_doa_iso(row, today, need_year=True)
    try:
        if doa and (dt.date.fromisoformat(str(rem)[:10]) - dt.date.fromisoformat(doa)).days <= SAME_STAY_MAX_GAP_DAYS:
            return True   # before the removal day (on or after it returned above)
        return (dt.date.fromisoformat(today) - dt.date.fromisoformat(str(rem)[:10])).days <= SAME_STAY_UNKNOWN_DAYS
    except ValueError:
        return False


def name_conflict(name, rec):
    """True when a name of two words or more is clearly not the record's (name_sim under NAME_MRN_SIM against its name and aliases,
    the threshold Registry.find uses for an MRN match)."""
    return len(name_tokens(name)) >= 2 and max(name_sim(name, a) for a in [rec.get("name") or ""] + (rec.get("aliases") or [])) < NAME_MRN_SIM


EMAIL_LINE_MAX = 950   # a quoted email line is cut past this many characters (marked "[cut]"): 4 always fit in a question
EMAIL_QUESTION_MAX = 4000   # characters of email lines quoted in one question (the first line always)


def _days_before(day, n):
    return (dt.date.fromisoformat(day) - dt.timedelta(days=n)).isoformat()


def email_seen(sn, rem, today):
    """The email lines already asked for this removal and still inside the window: {key: day asked}. A memo written
    before the per-line keys (asked_email and its evidence date, no asked_email_seen) counts every line of that date or
    earlier as asked (`_legacy`)."""
    if sn.get("asked_email") != rem:
        return {}
    seen = sn.get("asked_email_seen")
    if not isinstance(seen, dict):
        return {"_legacy": sn.get("asked_email_ev") or ""} if sn.get("asked_email_ev") else {}
    return {h: d for h, d in seen.items() if isinstance(d, str) and d > _days_before(today, EMAIL_SEEN_DAYS)}


def _newer(key, memo):
    """An evidence date not asked yet for this removal: a later one."""
    return key > memo


def _dmon(day):
    """'2026-09-10' -> '10 Sep': the evidence date in a question, in a form the reconciliation key keeps (a new date is
    a new item, never one Chris already answered)."""
    try:
        return dt.date.fromisoformat(str(day)[:10]).strftime("%d %b")
    except ValueError:
        return "?"


def app_removed(rec):
    """A record a fellow removed in the app (service list removed[] or the app final note) that is still off the list."""
    return bool(rec.get("archived")) and not rec.get("active") and (rec.get("archived_reason") or "").startswith(APP_REMOVAL)


def removal_date(rec):
    """The day (YYYY-MM-DD, Beirut) an app-removed record left the list: the date of its removal time, else its archive date."""
    return _local_date(rec.get("removed_at")) or rec.get("archived") or ""


def newer_record(recs, pid):
    """The newest record of the same patient as this removed one, on the list or not, else None (Chris 22.12.2026). Step by
    step to the end of the chain, or to the first live record: the record that replaced it (superseded_by, when still in
    the state), else one first seen later with the same MRN and a like name (NAME_MRN_SIM, as Registry.find; the names
    and aliases of two words or more of both), a live one first. No MRN on either side, or no such name: never the same.
    A readmission its earlier stay does not point to (opened by this day's first run, before the re-run) does not count."""
    def names(x):
        return [n for n in [x.get("name") or ""] + (x.get("aliases") or []) if len(name_tokens(n)) >= 2]
    def step(rec):
        if rec.get("superseded_by") in recs:
            return rec["superseded_by"]
        m = mrn_norm(rec.get("mrn"))
        hits = [k for k, x in recs.items() if m and mrn_norm(x.get("mrn")) == m and (x.get("first_seen") or "") > (rec.get("first_seen") or "")
                and (recs.get(x.get("readmitted_from")) or {"superseded_by": k}).get("superseded_by") == k
                and any(name_sim(a, b) >= NAME_MRN_SIM for a in names(rec) for b in names(x))]
        return max(hits, key=lambda k: (bool(recs[k].get("active")), recs[k]["first_seen"], k)) if hits else None
    path = [pid]
    while not recs[path[-1]].get("active"):
        k = step(recs[path[-1]])
        if k in path:   # records that lead to each other: one of them, the same from each, a record not replaced first
            path.append(max(path[path.index(k):], key=lambda q: (not recs[q].get("superseded_by"), recs[q].get("first_seen") or "", q)))
            break
        if not k:
            break
        path.append(k)
    return path[-1] if path[-1] != pid else None


def latest_removal(pid, extra):
    """(time, 'svc' | 'note') of the latest removal of this record read this run, else None."""
    ev = [(q.get("removed_at"), "svc") for q in (extra or {}).get("removed_by", {}).get(pid, [])] + \
         [(n["at"], "note") for n in (extra or {}).get("notes") or [] if n["pid"] == pid] + \
         [(n["at"], "plan") for n in (extra or {}).get("signoff") or [] if n["pid"] == pid]
    ev = [e for e in ev if _parse_ts(e[0])]
    return max(ev, key=lambda e: _parse_ts(e[0])) if ev else None


def app_readded(rec, pid, extra):
    """The service list entry that lists an app-removed record again after its removal (a fellow re-added them in the
    app, the way back), else None. A removal read this run that is newer than the re-add wins."""
    at = rec.get("removed_at") or ((rec.get("archived") or "") + "T00:00:00+02:00")
    last = latest_removal(pid, extra)
    if last and _after(last[0], at):
        at = last[0]
    hits = [p for p in (extra or {}).get("listed_by", {}).get(pid, []) if _after(p.get("updated_at"), at)]
    return sorted(hits, key=lambda p: str(p.get("updated_at")))[-1] if hits else None


def removal_text(kind, at):
    """The archived_reason of an app removal (every form starts with an APP_REMOVAL prefix)."""
    return {"svc": "removed by a fellow in the service list (%s)", "note": "removed by a fellow in the app (final note %s)",
            "plan": "removed by a fellow in the app (plan note signed off %s)"}[kind] % _local_date(at)


def removal_cause(rec, pid, svc, extra=None):
    """Why a known patient leaves the ID list today: (cause, removed_at) or (None, None). Only a fellow removal in the
    app: removed[] of today's or any other service list file read since the last run, or an app edit 'Final note on
    leaving the ID list' (`extra`: load_removals, matched by pid, else MRN, else every name word in order), unless a
    patients[] of any file lists them again after it; an entry that fits more than one record removes nobody.
    An update email never removes (Chris 14.12.2026: the active list is the AMS app's latest edit, service list plus
    edit files, taken as is): neither a sign off / sign out line nor a roster block that omits the patient. The absence
    drop (match ABSENT_REASON) is decided later, on its own."""
    extra = extra if extra is not None else resolve_removals(load_removals([], None, None, None, svc), {pid: rec})
    def back(at):   # listed again, in any file read, after the removal (entries that name this record only)
        return any(_after(p.get("updated_at"), at) for p in extra.get("listed_by", {}).get(pid, []))
    # the latest removal of this record decides (an entry that fits more than one record is no removal of anyone, and no
    # veto of an entry that names this record); a patients[] entry updated after it cancels it
    last = latest_removal(pid, extra)
    if last and not back(last[0]):
        return removal_text(last[1], last[0]), last[0]
    return None, None


EVIDENCE_ORDER = ("handoff", "as", "email", "roster")   # the strongest first: one question per removed record per run


def _ev_key(x):
    """A stable sort key for one piece of evidence: the question never depends on the order the sources were read."""
    return (EVIDENCE_ORDER.index(x["kind"]), str(x.get("doc") or ""), str(x.get("room") or ""), str(x.get("date") or ""),
            str(x.get("detail") or ""))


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


AS_REPEAT_DAYS = 2   # Chris 16.12.2026: "given repeatedly within 24 to 48 hours"; the AS list gives start dates only


def as_repeated(p, py=None):
    """Chris 16.12.2026: a patient new on the AS list counts (is followed by ID) only for a drug given repeatedly within
    24 to 48 hours; a single pre-op prophylaxis dose or a one-off ER dose does not. From what the AS list parser gives:
    True when any order is standing (a regimen: repeated by definition), or when two distinct once-only orders of the
    same drug (today's list and yesterday's row of the same MRN together) start on DIFFERENT calendar dates at most
    AS_REPEAT_DAYS days apart (the same day is one dose event: a pre-op dose and an intra-op redose do not count). Distinct: another order number, else another start date or description. An order with no start date never
    counts as a repetition."""
    orders = [o for o in (p or {}).get("orders") or [] if isinstance(o, dict)]
    if any(not o.get("once") for o in orders):
        return True
    by_drug = {}
    for o in orders + [o for o in (py or {}).get("orders") or [] if isinstance(o, dict) and o.get("once")]:
        v = str(o.get("valid_from") or "").strip()
        if not re.match(r"^\d{4}-\d{2}-\d{2}(?:$|[T ])", v):
            continue   # no date, or a malformed one: never a date
        try:
            d = dt.date.fromisoformat(v[:10])
        except ValueError:
            continue
        key = ("no", str(o.get("order_no"))) if str(o.get("order_no") or "").strip() else ("sd", d.isoformat(), str(o.get("desc") or ""))
        by_drug.setdefault(o.get("drug") or "?", {})[key] = d
    for ds in by_drug.values():
        ds = sorted(set(ds.values()))   # calendar dates: two orders on the same day (a pre-op dose and an intra-op redose) are one
        if any(0 < (b - a).days <= AS_REPEAT_DAYS for a, b in zip(ds, ds[1:])):
            return True
    return False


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
    ap.add_argument("--service-lists", nargs="*", default=[], help="every other service list file since the last run "
                    "(in/service_lists/*.json): their removed[] and patients[] are read with today's (Chris 10.12.2026)")
    ap.add_argument("--edits", help="in/edits.json: app edits whose Plan starts 'Final note on leaving the ID list' remove")
    ap.add_argument("--orphans-confirmed", help="file, one name per line: orphans confirmed absent from every ward doc")  # OVERLAY_6 4q
    ap.add_argument("--last-delta-sent", help="DD.MM.YYYY from the subject of the newest 'AS List Delta Report' already "
                    "in Gmail; the delta baseline becomes the newest stored AS list on or before that date")
    ap.add_argument("--ward-stats", help="parse_wards --stats output: per doc slot read|missing and rows (orphan guard per doc)")
    a = ap.parse_args()
    today = parse_date(a.date)
    os.makedirs(a.out, exist_ok=True)
    state = load_opt(a.state)
    cold = state is None
    if cold:
        state = {"version": 2, "date": None, "next_pid": 1, "patients": {}, "as_snapshot": None, "observations": [], "roster_last": None}
    # App removals (Chris 10.12.2026): a same-day re-run from the run's own state starts from the records' membership
    # fields as they stood before that run (run_prev), so it repeats the run; an older run_prev is dropped
    for _r0 in (state.get("patients") or {}).values():
        _rp = _r0.pop("run_prev", None) if isinstance(_r0, dict) else None
        if isinstance(_rp, dict) and _rp.get("_date") == today:
            for _k in RUN_FIELDS:
                if _k in _rp:
                    _r0[_k] = _rp[_k]
                else:
                    _r0.pop(_k, None)
    for _r0 in (state.get("patients") or {}).values():   # a row name today's earlier run gave a newer record: flagged again
        _ra = _r0.pop("read_as", None) if isinstance(_r0, dict) else None
        if isinstance(_ra, dict) and _ra.get("_date") == today:
            _r0["aliases"] = [x for x in _r0.get("aliases") or [] if x not in _ra["names"]]
    pre_run = {k: {f: v[f] for f in RUN_FIELDS if f in v} for k, v in (state.get("patients") or {}).items() if isinstance(v, dict)}
    as_today = load_opt(a.as_today); wards = load_opt(a.wards); ams = load_opt(a.ams)
    adult_rows = [w for w in (wards or []) if w.get("doc") != PEDS_DOC]  # the rows that may change membership
    if a.as_missing:
        as_today = None
    as_yday = load_opt(a.as_yday) or delta_baseline(state, a.last_delta_sent)
    roster = parse_roster(a.roster) if a.roster and os.path.exists(a.roster) else None
    reg = Registry(state)
    flags = list(reg.flags)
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
    # it) plus every patient on yesterday's list (carry forward). A patient leaves ONLY on a fellow removal in the app
    # (service list removed[] or the app final note) or the absence drop (below). An update email never removes anyone
    # (Chris 14.12.2026: the active list is the AMS app's latest edit taken as is); it stays a source for additions.
    svc, emails = load_updates(a.update_text, today)
    # every removal since the last run (Chris 10.12.2026): today's service list, the other files since the last run and
    # the app final notes, from the start of the last run's day (Beirut); each entry names at most one record
    extra = resolve_removals(load_removals(a.service_lists, a.edits, state.get("date") if isinstance(state.get("date"), str) else "",
                                           today, svc), reg.p)
    # dropped for absence on an earlier run and removed in the app since: an app removal like any other (it sticks); the
    # archive date stays the drop day (off the list since then), and today's sources treat it as removed today
    abs_app = set()
    for pid, rec in reg.p.items():
        if not rec.get("active") and rec.get("archived_reason") == ABSENT_REASON and (rec.get("archived") or "") < today:
            last = latest_removal(pid, extra)
            if last and not any(_after(q.get("updated_at"), last[0]) for q in extra.get("listed_by", {}).get(pid, [])):
                rec["removed_at"] = last[0]; abs_app.add(pid)
                rec["archived_reason"] = removal_text(last[1], last[0])
                flags.append("removed: %s (%s): %s (after the absence drop)" % (rec["name"], pid, rec["archived_reason"]))
    readded = {pid: e for pid, rec in reg.p.items() if app_removed(rec) for e in [app_readded(rec, pid, extra)] if e}
    # the way back: a fellow re-adds the patient in the app. Chris 16.12.2026: a patient back after a sign-off is a NEW
    # admission (a new consult or under our care), never a continuation: the earlier stay is closed (superseded_by, no
    # record of its own any more: Registry.find and svc_resolve skip it) and a new record opens, before the roster and
    # yesterday's list are read. A same-day re-run reuses the record its first run opened.
    readmit = {}
    for pid in sorted(readded):
        old = reg.p[pid]
        new = next((k for k, x in reg.p.items() if x.get("readmitted_from") == pid and x.get("first_seen") == today), None)
        if not new:
            new = reg.add(old["name"], old.get("mrn"), today)
            reg.p[new]["aliases"] = list(old.get("aliases") or [])
            reg.p[new]["readmitted_from"] = pid
        old["signed_off"] = old.get("signed_off") or removal_date(old)
        old["superseded_by"] = new; old["so_gone"] = old.get("so_gone") or today
        old["archived_reason"] = "readmitted as %s: re-added in the app %s after sign-off" % (new, _local_date(readded[pid].get("updated_at")))
        readmit[pid] = new
    evidence = {}   # app-removed pid -> what names them today (handoff row, AS order, update email, roster line)
    prior_active = [pid for pid, rec in reg.p.items() if rec.get("active")]
    # dropped for absence on an earlier run: back on any source (below), with one settled 're-entered:' line
    abs_back = {pid for pid, rec in reg.p.items() if not rec.get("active") and rec.get("archived_reason") == ABSENT_REASON
                and (rec.get("archived") or "") < today}
    cand = []   # (pid, room, group, prov, fellow, tags)
    if roster:
        for r in roster:
            pid, how = reg.find(r["name"])
            if not pid:
                pid = reg.add(r["name"], None, today)
            cand.append((pid, r["name"], None, r["room"], r["group"], "roster", r["fellow"], r["tags"]))
        state["roster_last"] = {"date": today, "lines": [r["raw"] for r in roster]}
    on_roster = {c[0] for c in cand}
    for pid in prior_active:
        if pid not in on_roster:
            rec = reg.p[pid]; prev = rec.get("synth", {})
            cand.append((pid, rec["name"], rec.get("mrn"), prev.get("_room"), prev.get("_group"), "prior",
                         prev.get("_fellow", ""), prev.get("_tags", [])))
    if not roster and not cold:
        flags.append("no ID Active Patients email today: yesterday's list carried forward as today's list (%d patients)" % len(cand))
    removed_today = set(abs_app)
    for (pid, name, mrn, room, grp, prov, fellow, tags) in cand:
        rec = reg.p[pid]
        if pid in abs_app:   # removed in the app after an absence drop: settled above, one line
            continue
        if app_removed(rec) and rec["archived"] < today and pid not in readded:
            # removed in the app on an earlier day and on today's roster: kept off, one question (below)
            evidence.setdefault(pid, []).append({"kind": "roster", "room": room or "?", "date": removal_date(rec),
                                                 "detail": "on today's roster (room %s)" % (room or "?")})
            flags.append(one_line("not re-entered: %s (%s) on today's roster, removed in the app %s: kept off" % (rec["name"], pid, ddmm(removal_date(rec)))))
            continue
        known = (rec.get("first_seen") or today) < today
        cause, at = removal_cause(rec, pid, svc, extra) if known else (None, None)
        if cause:
            rec["active"] = False; rec["archived"] = today; rec["archived_reason"] = cause
            if at:
                rec["removed_at"] = at
            removed_today.add(pid)
            archived_today.append("%s (%s)" % (rec["name"], pid))
            flags.append("removed: %s (%s): %s" % (rec["name"], pid, cause))
            continue
        if roster and prov == "prior":
            flags.append("kept: %s (%s) is not on today's roster but no removal source names them (rule B)" % (rec["name"], pid))
        touch(pid, name, mrn, room, grp, prov, fellow, list(tags))
    # App removals stick (Chris 10.12.2026): the way back is a fellow re-adding the patient in the app (a service list
    # patients[] entry updated after the removal); no other source brings them back, each one is a question (below)
    for pid in sorted(readded):
        rec = reg.p[pid]; prev = rec.get("synth", {}); new = readmit[pid]
        if new not in census:   # on today's roster it came in with the roster's room and fellow above
            # re-added after its latest removal: no removal source applies (an update email never removes)
            touch(new, rec["name"], rec.get("mrn"), prev.get("_room"), prev.get("_group"), "prior", prev.get("_fellow", ""),
                  [t for t in prev.get("_tags", []) if t != "new"])
        census[new]["readmitted_from"] = pid
        flags.append("re-entered: %s re-added in the app (service list %s): a new admission after sign-off (earlier stay %s, "
                     "signed off %s)" % (new, _local_date(readded[pid].get("updated_at")), pid, ddmm(rec["signed_off"])))
    # dropped for absence: a service list patients[] entry read this run brings them back, as a roster line does
    for pid in sorted(abs_back):
        if pid not in census and pid in (extra.get("listed_by") or {}) and not reg.p[pid].get("active"):
            rec = reg.p[pid]; prev = rec.get("synth", {})
            rec["archived"] = None; rec["archived_reason"] = ""
            touch(pid, rec["name"], rec.get("mrn"), prev.get("_room"), prev.get("_group"), "prior", prev.get("_fellow", ""), prev.get("_tags", []))
    # A removed patient re-enters (no longer frozen) when a source dated after the removal names them for ID:
    # an update email here, the AS list and the handoff Cs ID / UC ID rows below (an app removal: a question instead).
    called = {pid: [(rec.get("name") or "", rec.get("mrn"), "")] for pid, rec in reg.p.items()}   # (name, MRN, off the list since)
    for pid, rec in reg.p.items():   # an email that names a closed old record speaks of the newer one (Chris 22.12.2026)
        newer = newer_record(reg.p, pid) if rec.get("archived") and not rec.get("active") and not app_removed(rec) else None
        if newer:
            called[newer].append((rec.get("name") or "", rec.get("mrn"), rec["archived"]))
    for pid, rec in reg.p.items():
        if pid in census or rec.get("active") or not rec.get("archived") or pid in removed_today:
            continue
        if rec["archived"] >= today:
            continue
        for em in emails:
            if em["ts"][:10] <= rec["archived"]:
                continue
            who = [(n, m) for n, m, off in called[pid] if em["ts"][:10] > off]
            if app_removed(rec):
                # evidence for a re-add: every line naming them that is not a sign-off line, asked as before (a line that
                # also says discharged or removed is shown as it is: it may tell of a readmission). Each line is keyed by
                # its text alone, so the same text never asks twice, whatever its date or its place in the email
                for li, l in enumerate(em["text"].splitlines()):
                    if l.strip() and not SIGNOFF.search(l) and any(names_line(l, n, m) for n, m in who):
                        evidence.setdefault(pid, []).append({"kind": "email", "date": em["ts"][:10], "h": line_hash(l), "pos": (em["ts"], li),
                                                             "src": "update email%s" % ("" if em.get("undated") else " of " + _dmon(em["ts"])),
                                                             "text": _quote(l, None),
                                                             "detail": 'update email%s: "%s"' % ("" if em.get("undated") else " of " + _dmon(em["ts"]), _quote(l))})
                continue
            hit = next((h for h in (named_for_id(em["text"], n, m) for n, m in who) if h), None)
            newer = newer_record(reg.p, pid) if hit else None
            if newer:   # Chris 22.12.2026: an update email never reopens an old record when the patient has a newer one
                flags.append("not re-entered: %s an update email names a patient who already has the newer record %s, "
                             "settled, no question" % (pid, newer))
                continue
            if hit:
                prev = rec.get("synth", {})
                pr = parse_line_room(hit) or (prev.get("_room"), prev.get("_group"))
                rec["archived"] = None; rec["archived_reason"] = ""
                touch(pid, rec["name"], rec.get("mrn"), pr[0], pr[1], "roster" if pr[0] else "prior", prev.get("_fellow", ""), prev.get("_tags", []))
                census[pid]["reentered"] = "update email"
                flags.append("re-entered: %s update email %s" % (pid, em["ts"][:10]))
                break

    # 2. AS list: rooms first; new names enter as new consults (standing therapy or ward-doc match); ONCE-only names are shots.
    single_dose = []
    as_offlist = []  # OVERLAY_8 D8
    Y_MRNS = {q.get("mrn") for q in ((as_yday or {}).get("patients") or []) if not q.get("once_only")}  # 11.11.2026: once-only yesterday = new today
    reentered = {}
    as_back = {}   # new pid -> the earlier stay, for a removed patient back new on the AS list (Chris 20.12.2026)
    as_adm_pid = {}   # pid -> the admission date of its row on today's AS list (as the AS loop matches it), Chris 19.12.2026
    Y_ALL = {q.get("mrn"): q for q in ((as_yday or {}).get("patients") or []) if isinstance(q, dict) and q.get("mrn")}
    as_added = set()   # MRNs added today as new on the AS list (repeated orders), for the census (new) rule below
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
            if pid and not mrn_differs(reg.p[pid].get("mrn"), p.get("mrn")):
                as_adm_pid[pid] = max(as_adm_pid.get(pid, ""), str(p.get("admission_date") or ""))
            newly = bool(Y_MRNS) and bool(p.get("mrn")) and p["mrn"] not in Y_MRNS
            rep = as_repeated(p, Y_ALL.get(p.get("mrn")))   # Chris 16.12.2026: repeated within 48h, never a single dose
            if newly and rep and pid in removed_today:
                flags.append("removed today (%s) and new on today's AS list: kept off, re-enters when a later source names them" % pid)
                continue
            # (removed today: above; an app-removed record is never on the census)
            if newly and rep and how == "mrn" and p["mrn"] not in Y_ALL and app_removed(reg.p[pid]) \
                    and not _after((latest_removal(pid, extra) or [""])[0], reg.p[pid].get("removed_at") or (reg.p[pid].get("archived") or "") + "T00:00:00+02:00") \
                    and as_repeated({"orders": [o for o in p.get("orders") or [] if isinstance(o, dict)
                                                and str(o.get("valid_from") or "")[:10] > removal_date(reg.p[pid])]}):
                # Chris 20.12.2026: removed in the app, back NEW on the AS list (no AS row of theirs yesterday, once-only
                # rows included: a once-only order renewed daily is never new) by repeated orders on today's list that all
                # start after the removal day (lingering orders of the earlier stay never bring anyone back), matched by
                # MRN: a new admission, no question. A name match, or a removal read this run that is newer than the
                # record's, keeps them off: a question, as before. The earlier stay
                # is closed as for a re-add in the app (above); a same-day re-run reuses the record its first run opened.
                old, rem0 = reg.p[pid], removal_date(reg.p[pid])
                new = next((k for k, x in reg.p.items() if x.get("readmitted_from") == pid and x.get("first_seen") == today), None)
                if not new:
                    new = reg.add(old["name"], old.get("mrn") or p["mrn"], today)
                    reg.p[new]["aliases"] = list(old.get("aliases") or [])
                    reg.p[new]["readmitted_from"] = pid
                old["signed_off"] = old.get("signed_off") or rem0
                old["superseded_by"] = new; old["so_gone"] = old.get("so_gone") or today
                old["archived_reason"] = "readmitted as %s: back on the AS list %s after removal in the app" % (new, today)
                evidence.pop(pid, None)   # a roster line or an email read before the AS list: no question for the closed stay
                flags[:] = [f for f in flags if not (f.startswith("not re-entered: ") and "(%s) on today's roster" % pid in f)]
                as_back[new] = pid
                reentered[new] = "AS list: a new admission after removal in the app %s (earlier stay %s)" % (ddmm(rem0), pid)
                flags.append("re-entered: %s back on the AS list after removal in the app %s (Chris 20.12.2026)" % (new, ddmm(rem0)))
                pid, newly = new, True
            if newly and rep:  # OVERLAY_R
                if not pid:
                    pid = reg.add(p["name"], p["mrn"], today)
                elif app_removed(reg.p[pid]) and pid not in census:
                    # removed in the app: a new standing order is a question, never a way back (Chris 10.12.2026)
                    st0 = max([str(o.get("valid_from") or "")[:10] for o in p.get("orders") or [] if not o.get("once")] or [today]) or today
                    if p.get("once_only"):   # once-only orders start anew every day: the removal date, so it asks once per removal
                        st0 = removal_date(reg.p[pid]) or today
                    evidence.setdefault(pid, []).append({"kind": "as", "room": p.get("room") or "?", "date": st0,
                                                         "detail": "new on today's AS list (%s, from %s)" % (", ".join(p.get("standing_drugs") or p.get("drugs") or []), _dmon(st0))})
                    flags.append("not re-entered: %s new on today's AS list, removed in the app %s: kept off" % (pid, ddmm(removal_date(reg.p[pid]))))
                    continue
                elif reg.p[pid].get("archived") and pid not in census:
                    reg.p[pid]["archived"] = None; reg.p[pid]["archived_reason"] = ""
                    reentered[pid] = "AS list %s new since removal" % ("orders repeated within 48h" if p.get("once_only") else "standing therapy")
                    flags.append("re-entered: %s %s" % (pid, reentered[pid]))
                # once-only orders given day after day to a patient listed since before today are no new arrival
                if not (p.get("once_only") and pid in prior_active and pid not in reentered):
                    flags.append("new on today's AS list, added (%s)" % pid)
                    as_added.add(p["mrn"])
                    if p.get("once_only"):
                        flags.append("AS once-only orders repeated within 48h: %s counts as new on the list (Chris 16.12.2026)" % pid)
            elif not pid and "paeds" in p.get("flags", []):
                continue  # paeds never enter the adult census from the AS list; listed in the Delta Report instead
            if roster and not newly and not p.get("once_only") and "paeds" not in p.get("flags", []) \
                    and (not pid or (pid not in census and not reg.p[pid].get("active"))):  # OVERLAY_8 D8
                if not pid:
                    pid = reg.add(p["name"], p["mrn"], today)
                r8 = reg.p[pid]; r8["active"] = False; r8["archived"] = r8.get("archived") or today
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
            elif app_removed(reg.p[pid]) and pid not in census:
                continue   # removed in the app: the AS list never puts them back, whatever the roster holds (10.12.2026)
            elif not reg.p[pid].get("active") and roster and (not newly or not rep):  # OVERLAY_10 a single dose never re-enters
                continue  # came off Chris's list today: the AS list does not put them back
            if mrn_differs((census.get(pid) or {}).get("mrn") or reg.p[pid].get("mrn"), p.get("mrn")):
                # 30.11.2026: matched by name, but the row carries another MRN: another patient's facts. Membership
                # as before; no room, age, admission date, CrCl or orders from it (age_from_as takes them by MRN).
                touch(pid, p["name"], p["mrn"], None, None, "as", "", ["paeds"] if "paeds" in p.get("flags", []) else [])
                census[pid]["as_unread"] = True   # 10.12.2026: its standing orders unknown, so no line is hidden as under 24 h
                flags.append("AS row matched %s by name carries another MRN: no room, age, admission date, CrCl or orders taken from it" % pid)
                continue
            rec = touch(pid, p["name"], p["mrn"], p["room"], p["group"], "as", "", ["paeds"] if "paeds" in p.get("flags", []) else [])
            if pid in reentered:
                rec["reentered"] = reentered[pid]
            if pid in as_back:
                rec["readmitted_from"] = as_back[pid]
            rec["as_orders"] = p["orders"]; rec["as_standing"] = p["standing_drugs"]; rec["as_once_only"] = p.get("once_only", False)
            rec["as_age"] = p.get("age"); rec["as_admission"] = p.get("admission_date"); rec["as_crcl"] = p.get("crcl")
            rec["as_age_mrn"] = p.get("mrn")
    else:
        flags.append("no AS list parsed today: rooms from roster > ward doc > prior state")
    # a same-day re-run where the AS newcomer rule no longer fires (a corrected list, a newer removal): the record its
    # first run opened goes (its earlier stay's fields came back with run_prev), never a live duplicate of the patient
    for k in [k for k, x in reg.p.items() if x.get("readmitted_from") and x.get("first_seen") == today and k not in census
              and (reg.p.get(x["readmitted_from"]) or {}).get("superseded_by") != k]:
        del reg.p[k]

    # 2b. Handoff rows marked Cs ID / UC ID (Chris, 28.09.2026): a new name enters as a new
    # consult; a name that came off the ID list is listed once in cs_id_offlist.
    cs_offlist = list(as_offlist)  # OVERLAY_8 D8: AS-list signed-off patients first
    for row in adult_rows:  # Pediatrics rows never change membership (05.12.2026): see peds_cs_id below
        if not (row.get("id_consult") or row.get("uc_id")):
            continue
        if not row_is_fresh(row, today):
            continue  # handoff docs keep old rows for weeks; only rows touched in the last 4 days count
        nm = row_name(row.get("name") or "").strip()
        if len(nm) < 5 or re.search(r"patient x|template", nm, re.I):
            continue
        rr = parse_bed(row["room"])[0] if row.get("room") and row["room"] != "?" else None
        hit = next((c for c in census.values()
                    if ward_lookup([row], c["name"], age=patient_age(c) or patient_age(reg.p.get(c["pid"])))), None)
        if hit:
            if rr and hit.get("room") not in (None, "?", rr):  # the room is reported, never used to identify
                flags.append("handoff doc room %s differs from today's list room %s for %s; kept today's room" % (rr, hit.get("room"), hit["pid"]))
            continue
        same = [c for c in census.values() if len(name_tokens(nm)) >= 2 and name_sim(nm, c["name"]) >= 0.5]
        if same:
            if rr and same[0].get("room") not in (None, "?", rr):
                flags.append("handoff doc room %s differs from today's list room %s for %s; kept today's room" % (rr, same[0].get("room"), same[0]["pid"]))
            continue
        moved0 = set(reg.moved)
        pid, how = reg.find(nm, None, header_age(row), sex_of(row_header(row)))   # a sound-alike name is only flagged
        key = (pid, norm_name(nm))
        if pid and how == "close":
            # never by room (02.11.2026): a fuzzy name hit is another patient only when the stated ages disagree
            def age_fits(k):
                ra, pa = text_age(row.get("text")), patient_age(census.get(k) or reg.p[k])
                return not (ra and pa and abs(ra - pa) > 1)
            if not age_fits(pid):
                old = reg.moved[key]["old"] if key in reg.moved else None
                if old:   # not the newer record's age: the row stays with the old record it matched, when that age fits
                    reg.flags[-1] = reg.flags[-1].replace("-> %s (%s)" % (pid, reg.p[pid]["name"]), "-> %s (%s)" % (old, reg.p[old]["name"]))
                    if key not in moved0:   # moved by this row only
                        del reg.moved[key]
                pid = old if old and age_fits(old) else None
        mv = reg.moved.get((pid, norm_name(nm)))
        if mv and name_sim(nm, reg.p[pid]["name"]) < 0.5:   # ward_lookup will not link this row to the newer record's packet
            mv["doc"] = row.get("doc") or "ward"
        if pid and pid in census:
            continue
        if pid and reg.p[pid].get("archived"):
            arc = reg.p[pid]["archived"]
            nd = row_newest(row, today)
            if pid not in removed_today and arc < today and nd and nd.isoformat() > arc and app_removed(reg.p[pid]):
                # removed in the app: a handoff row dated after the removal is a question, never a way back (Chris 10.12.2026)
                # its date for the once-per-date rule: the row's own admission date when after the removal (a
                # readmission), else the removal date (the same tag every day is asked once)
                doa0 = row_doa_iso(row, today)
                evidence.setdefault(pid, []).append({"kind": "handoff", "doc": row.get("doc"), "room": row.get("room") or "?",
                                                     "date": doa0 if doa0 > removal_date(reg.p[pid]) else removal_date(reg.p[pid]),
                                                     "same_stay": same_stay(row, removal_date(reg.p[pid]), today),
                                                     "tag": "UC ID" if row.get("uc_id") else "Cs ID",
                                                     "detail": "%s handoff %s row of %s" % (row.get("doc"), "UC ID" if row.get("uc_id") else "Cs ID", _dmon(nd.isoformat()))})
            elif pid not in removed_today and arc < today and nd and nd.isoformat() > arc:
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

    # 2c. A fresh Pediatrics row tagged Cs ID (or UC ID) whose MRN is neither on the census nor in the service list's
    # removed[] becomes one question for Chris (run.py prep: a [membership] run item); it changes nothing here.
    cen_mrns = {mrn_norm(c.get("mrn")) for c in census.values()} - {""}
    rem_mrns = {mrn_norm(q.get("mrn")) for q in ((svc or {}).get("removed") or []) + (extra.get("removed") or []) if isinstance(q, dict)} - {""}
    # Chris 19.12.2026: removed in the app on any run (a record still off the list): by MRN, its pid and removal day
    app_rm = {mrn_norm(r.get("mrn")): (k, removal_date(r)) for k, r in sorted(reg.p.items()) if app_removed(r) and not r.get("superseded_by") and mrn_norm(r.get("mrn"))}
    # an AS row whose admission date is on or after the removal day is a new admission, like a row's own DOA (by MRN;
    # the adult re-add loop also by the record the AS loop matched)
    as_adm = {mrn_norm(q.get("mrn")): str(q.get("admission_date") or "") for q in ((as_today or {}).get("patients") or [])
              if isinstance(q, dict) and mrn_norm(q.get("mrn"))}
    peds_cs, settled = [], {}
    for row in (wards or []):
        if row.get("doc") != PEDS_DOC or not (row.get("id_consult") or row.get("uc_id")) or not row_is_fresh(row, today):
            continue
        rm = mrn_norm(row.get("mrn"))
        if rm and (rm in cen_mrns or rm in rem_mrns or rm in {mrn_norm(x.get("mrn")) for x in peds_cs}):
            continue  # on the census, removed, or already asked (one question per MRN)
        if rm in app_rm and same_stay(row, app_rm[rm][1], today) \
                and not as_adm.get(rm, "") >= app_rm[rm][1] > "" \
                and not name_conflict(row_name(row.get("name") or ""), reg.p[app_rm[rm][0]]):   # an AS admission on or after the removal: a new admission
            # removed in the app on an earlier run, tagged in the same stay: ID gave the plan, no question (Chris 19.12.2026)
            settled.setdefault(app_rm[rm][0], set()).add("%s (%s handoff)" % ("UC ID" if row.get("uc_id") and not row.get("id_consult") else "Cs ID", PEDS_DOC))
            continue
        if any(ward_lookup([row], c["name"], age=patient_age(c), mrn=c.get("mrn")) for c in census.values()):
            continue  # links to a census patient (one without an MRN too): not 'not on the service'
        peds_cs.append({"name": row_name(row.get("name") or ""), "mrn": row.get("mrn"), "room": row.get("room"),
                        "tag": "UC ID" if row.get("uc_id") and not row.get("id_consult") else "Cs ID"})
    pcp = os.path.join(a.out, "peds_cs_id.json")
    if len(adult_rows) != len(wards or []):
        jdump(peds_cs, pcp)
    elif os.path.exists(pcp):
        os.remove(pcp)  # no Pediatrics row today: no file (the outputs stay as main's)

    # App removals stick (Chris 10.12.2026): ONE [membership] question per app-removed record per run, for the strongest
    # evidence whose question was not asked yet for this removal (the memos as they stood at the start of the run); the
    # memos are set below, from the final list only
    # A kind of evidence is asked again for the same removal only when it carries a newer date than the one last asked
    # (a readmission weeks later is a new question; the same tag or roster line every day is not)
    member_q = []
    for pid in sorted(evidence):
        rec, rem, sn = reg.p[pid], removal_date(reg.p[pid]), pre_run.get(pid) or {}
        evs = sorted(evidence[pid], key=_ev_key)
        # Chris 19.12.2026: removed in the app and still tagged Cs ID / UC ID in a handoff in the same stay: ID gave the
        # plan, no follow-up. No question (whatever else names them), unless a roster line or a new admission (a row's own
        # DOA, or an AS admission date, on or after the removal day; a row with no known DOA after SAME_STAY_UNKNOWN_DAYS)
        # does: then today's question
        as_new = max(as_adm.get(mrn_norm(rec.get("mrn")) or "-", ""), as_adm_pid.get(pid, "")) >= rem > ""
        if any(e.get("same_stay") for e in evs) and not as_new \
                and not any(e["kind"] == "roster" or (e["kind"] == "handoff" and not e.get("same_stay")) for e in evs):
            settled.setdefault(pid, set()).update("%s (%s handoff)" % (e["tag"], e["doc"]) for e in evs if e.get("same_stay"))
            continue
        kinds = sorted({x["kind"] for x in evs}, key=EVIDENCE_ORDER.index)
        newest = {k: max(e.get("date") or "" for e in evs if e["kind"] == k) for k in kinds}
        seen_h = email_seen(sn, rem, today)
        unseen = lambda e: e["h"] not in seen_h and not (seen_h.get("_legacy") and (e.get("date") or "") <= seen_h["_legacy"])
        def is_open(k):   # email: a line whose text was not asked yet for this removal; the others: a newer date
            if k == "email":
                return any(unseen(e) for e in evs if e["kind"] == "email")
            return sn.get("asked_" + k) != rem or _newer(newest[k], sn.get("asked_" + k + "_ev") or "")
        open_k = [k for k in kinds if is_open(k)]
        if not open_k:
            continue
        cand_x = [e for e in evs if e["kind"] == open_k[0] and (open_k[0] != "email" or unseen(e))]
        x = max(cand_x, key=lambda e: e.get("date") or "")   # the newest; ties by _ev_key
        shown = []
        if open_k[0] == "email":
            # every new line, newest first, up to a length; a line left out stays unseen and is asked on the next run
            # every new line, in full, newest first (a line is cut only past EMAIL_LINE_MAX characters, marked "[cut]");
            # every line quoted is remembered as asked
            # the order: lines never asked, in email order, then lines asked over the window ago (so a long backlog ends
            # before its first lines come round again)
            raw = sn.get("asked_email_seen") if sn.get("asked_email") == rem and isinstance(sn.get("asked_email_seen"), dict) else {}
            new = {}
            for e in sorted(cand_x, key=lambda e: (e["h"] in raw, e.get("pos") or ("", 0))):
                new.setdefault(e["h"], e)
            # up to EMAIL_QUESTION_MAX characters in all (counted after masking), the first line always (so every run
            # marks at least one more line asked); the lines not shown stay unseen and are asked on the next run
            quoted, size = [], 0
            for h, e in new.items():
                t1 = mask_doses(e["text"])   # masked before the cut (12.12.2026): a cut never leaves part of a dose
                q1 = mask_doses('%s: "%s"' % (e["src"], t1 if len(t1) <= EMAIL_LINE_MAX else t1[:EMAIL_LINE_MAX] + " [cut]"))
                if quoted and size + len(q1) > EMAIL_QUESTION_MAX:
                    break
                quoted.append(q1); shown.append(h); size += len(q1) + 2   # with the "; " between lines
            if len(shown) < len(new):
                quoted.append("[%d more line(s) not shown, asked next run]" % (len(new) - len(shown)))
            x = dict(x, detail="; ".join(quoted))
        member_q.append({"kind": "readd", "evidence": open_k[0], "ev_date": newest[open_k[0]], "pid": pid, "name": rec["name"], "mrn": rec.get("mrn") or "",
                         "room": x.get("room") or (rec.get("synth") or {}).get("_room") or "?", "removed_on": rem,
                         "how": rec.get("archived_reason") or "", "detail": mask_doses(x["detail"]),
                         "also": [mask_doses(e["detail"]) for k in kinds if k != open_k[0] for e in evs if e["kind"] == k][:3],
                         "lines": sorted(shown)})
        flags.append(one_line("asked: %s (%s) removed in the app %s; %s: re-add?" % (rec["name"], pid, ddmm(rem), member_q[-1]["detail"])))
    for pid in sorted(settled):   # one settled line per patient, a membership fact only (out/fixed.txt)
        if any(q.get("pid") == pid for q in member_q) or (mrn_norm(reg.p[pid].get("mrn")) or "-") in {mrn_norm(x.get("mrn")) for x in peds_cs}:
            continue   # asked today (a roster line, a new admission): no settled line beside the question
        flags.append("not re-entered: %s removed in the app %s, still tagged %s: settled, no question, not on the ID list "
                     "(Chris 19.12.2026)" % (pid, ddmm(removal_date(reg.p[pid])), ", ".join(sorted(settled[pid]))))
    # an app plan note that says discharged or signed off without the final-note start: one question, never a removal
    pdc = {}
    for n in extra.get("plan_dc") or []:
        if n["pid"] in reg.p and (n["pid"] not in pdc or _after(n["at"], pdc[n["pid"]]["at"])):
            pdc[n["pid"]] = n
    for pid in sorted(pdc):
        rec, n = reg.p[pid], pdc[pid]
        if pid in removed_today or pid in settled or pid in as_back.values() or any(q.get("pid") == pid for q in member_q) or (pre_run.get(pid) or {}).get("asked_plan") == n["at"]:
            continue
        member_q.append({"kind": "plan_note", "pid": pid, "name": rec["name"], "mrn": rec.get("mrn") or "", "at": n["at"],
                         "room": (census.get(pid) or {}).get("room") or (rec.get("synth") or {}).get("_room") or "?",
                         "detail": mask_doses("app plan note of %s: \"%s\"" % (_dmon(_local_date(n["at"])), _quote(n["text"])))})
        flags.append(one_line("asked: %s (%s) app plan note says discharged or signed off, not the final note: remove?" % (rec["name"], pid)))
    # a row moved to the newer record under a name that record does not carry (relatives on one MRN?), or whose handoff
    # text no packet shows: one flag per row name and run, never a question; none beside a settled line of that record
    for (pid, _), mv in sorted(reg.moved.items()):
        if not (mv["new_name"] or mv["doc"]):
            continue
        rec, live = reg.p[pid], newer_record(reg.p, pid) or pid   # live: the new pid, when this run closed the newer record for one
        if not any(f.startswith("not re-entered: %s removed in the app" % pid) and "settled, no question" in f for f in flags):
            flags.append(one_line(mask_doses("read as %s (%s): a row names '%s', which matches the old record %s%s: check the MRN if two patients" % (
                live, reg.p[live]["name"], mv["name"], mv["old"], "; its %s handoff text is in no packet" % mv["doc"] if mv["doc"] else ""))))
        if mv["name"] in rec["aliases"] and mv["new_name"]:
            rec.setdefault("read_as", {"_date": today, "names": []})["names"].append(mv["name"])
    for n in sorted(extra.get("signoff_wait") or [], key=lambda n: (n["pid"], str(n.get("at")))):
        if n["pid"] in census:
            flags.append(one_line("signed off in the app plan %s: %s (%s) leaves the ID list on the next run (Chris 16.12.2026)"
                                  % (ddmm(_local_date(n["at"])), reg.p[n["pid"]]["name"], n["pid"])))
    notes = set(extra.get("bad") or [])
    for pid in sorted(extra.get("amb_by") or {}):
        notes.add("a service list removal fits more than one record (%s): nobody removed" % pid)
    for q in extra.get("undated_q") or []:
        ids = ", ".join("%s %s" % (k, v) for k, v in (("pid", _pid(q.get("pid"))), ("MRN", mrn_norm(q.get("mrn"))), ("name", (q.get("name") or "").strip()
                                                                                                                       if isinstance(q.get("name"), str) else "")) if v)
        notes.add("a service list removal with no usable time (%s): not applied" % (ids or "nothing to identify it"))
    for pid in extra.get("undated") or []:
        notes.add("an app final note with no usable time (%s): not applied" % pid)
    # each note once: the run that first reads it (a same-day re-run repeats it); it stays in the state while it lasts
    # the state keeps a hash of each note's raw text (every identifier of the entry in it), never the text itself; the
    # note shown is masked (no dose from an entry name ever reaches the state or a run item)
    seen0 = state.get("app_notes") if isinstance(state.get("app_notes"), dict) else {}
    keyed = {hashlib.sha1(n.encode("utf-8")).hexdigest()[:16]: n for n in notes}
    seen = {k: seen0[k] if isinstance(seen0.get(k), str) else today for k in keyed}
    if seen:
        state["app_notes"] = seen
    else:
        state.pop("app_notes", None)
    notes = sorted(note_text(keyed[k]) for k in keyed if seen[k] == today)
    if notes:
        member_q.append({"kind": "note", "text": "App removals read as absent: " + "; ".join(notes)})   # every new one shown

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

    # 3b. Rule B: absence from every source is reported ("possibly gone") and the patient stays on, until the absence
    # lasts ABSENT_K complete runs in a row (Chris 10.12.2026: "drop every patient dropped from the app. Otherwise, yes,
    # 2 runs"): then the patient is dropped on that run (archived ABSENT_REASON). Present = on today's AS list, on today's
    # roster or in a service list patients[] entry read this run, in a fresh row of any handoff doc, or on an unquoted
    # line of an update email of the last EMAIL_DAYS days that is not a sign-off line. A run counts only
    # when its sources look complete (each at least SLOT_KEEP of its baseline): today's AS list (dated after the last
    # one), the roster and the service list patients[] (against their last good counts), and every handoff doc the
    # patient needs (the four adult docs, the docs of the patient's last rows, the Pediatrics Handoff for a paediatric
    # patient or one whose docs are not known); a doc's baseline is the larger of its last good reads and the census
    # patients last seen in it. A short, failed or missing source pauses the count (neither counts nor resets it). A
    # doc with fewer than SLOT_SEED good reads is seeding: the patient is recorded at 0, and the adult docs together must
    # reach SLOT_KEEP of the largest total known (_ref). The state keeps the count (absent_runs) and the sources' memory
    # (absent_slots), with a snapshot of both as they stood before the day's first run (_on, _was): a same-day re-run,
    # with the same or other inputs, recomputes from that snapshot. An app-removed patient is off the census.
    as_names = [(q.get("mrn"), q.get("name") or "") for q in ((as_today or {}).get("patients") or [])]
    try:
        wst0 = load_opt(a.ward_stats) if a.ward_stats else None
    except Exception:
        wst0 = None
    wst0 = wst0 if isinstance(wst0, dict) else None
    raw_sl = state.get("absent_slots") if isinstance(state.get("absent_slots"), dict) else {}
    was = raw_sl.get("_was") if raw_sl.get("_on") == today and isinstance(raw_sl.get("_was"), dict) else None
    n_today = len([q for q in ((as_today or {}).get("patients") or []) if isinstance(q, dict)])
    as_y_now = [(as_yday or {}).get("list_date"), len([q for q in ((as_yday or {}).get("patients") or []) if isinstance(q, dict)])]
    if was is None:   # the first run of the day: the state as it stands is the morning's
        was = {"sl": {k: v for k, v in raw_sl.items() if k not in ("_on", "_was")}, "runs": state.get("absent_runs"),
               "adult": (state.get("run_stats") or {}).get("ward_rows"), "as": as_y_now}
    m0 = was.get("sl") if isinstance(was.get("sl"), dict) else {}
    _int = lambda x: isinstance(x, int) and not isinstance(x, bool)
    base0 = {k: [x for x in v if _int(x)][-SLOT_RUNS:] for k, v in m0.items() if k in SLOTS and isinstance(v, list)}
    base0 = {k: v for k, v in base0.items() if v}
    docs0 = {k: [x for x in v if x in SLOTS] for k, v in (m0.get("_docs") if isinstance(m0.get("_docs"), dict) else {}).items()
             if isinstance(v, list)}
    lists0 = {k: v for k, v in (m0.get("_lists") if isinstance(m0.get("_lists"), dict) else {}).items() if _int(v)}
    short0 = {k: v for k, v in (m0.get("_short") if isinstance(m0.get("_short"), dict) else {}).items()
              if isinstance(v, list) and len(v) == 3 and _int(v[0]) and isinstance(v[1], str) and isinstance(v[2], list)}
    ref0 = m0["_ref"] if _int(m0.get("_ref")) else (was.get("adult") if _int(was.get("adult")) else None)
    # a doc reset by run.py absence-reset: its recent (short) size is its floor until it has SLOT_SEED good reads again
    reset0 = {k: v for k, v in (m0.get("_reset") if isinstance(m0.get("_reset"), dict) else {}).items() if k in SLOTS and _int(v)}
    raw_abs = was.get("runs")
    abs0 = raw_abs if isinstance(raw_abs, dict) else {}
    floors = {}   # census patients last seen in each doc, those already counted absent left out
    for pid0, dl in docs0.items():
        if pid0 in census and not (_ok_abs(abs0.get(pid0)) and abs0[pid0][0] >= 1):
            for sl in dl:
                floors[sl] = floors.get(sl, 0) + 1
    for sl, v in reset0.items():
        floors[sl] = max(floors.get(sl, 0), v)
    w_ok = ward_complete(wst0, base0, ref0, floors)
    # the last list: --as-yday as given; with none, the state's baseline as it stood in the morning (a finalized state
    # of today already holds today's list as its baseline)
    as_y = as_y_now if a.as_yday else (was.get("as") if isinstance(was.get("as"), list) and len(was["as"]) == 2 else [None, 0])
    y_date, n_prev = (as_y[0] if isinstance(as_y[0], str) else None), (as_y[1] if _int(as_y[1]) else 0)
    t_date = (as_today or {}).get("list_date") if isinstance((as_today or {}).get("list_date"), str) else None
    as_new = bool(t_date) and (not y_date or t_date > y_date)   # the same list again (or an older one) is no new evidence
    as_ok = bool(as_today) and not a.as_missing and n_today > 0 and as_new and (not n_prev or n_today >= SLOT_KEEP * n_prev)
    n_ro = len(roster or [])
    ro_ok = n_ro > 0 and (not lists0.get("roster") or n_ro >= SLOT_KEEP * lists0["roster"])
    sv_pts = (svc or {}).get("patients") if isinstance((svc or {}).get("patients"), list) else None
    n_sv = len([q for q in sv_pts if isinstance(q, dict)]) if sv_pts is not None else 0   # missing or unreadable: 0
    sv_ok = n_sv > 0 and (not lists0.get("svc") or n_sv >= SLOT_KEEP * lists0["svc"])
    # Signed off is not gone (Chris 16.12.2026): a record removed in the app (a sign-off) is followed off the ID list, in
    # cs_id_offlist, until it disappears from every patient source; its absence is counted like a census patient's
    # a record already archived (archive note sent) or registered was closed before this rule: it stays frozen
    onto = {newer_record(reg.p, k) or k for k, _ in reg.moved} & set(census)
    for pid in set(reg.p) - removed_today:   # every old stay of a patient whose row went to a newer record on the list is over, as for a readmission
        if app_removed(reg.p[pid]) and newer_record(reg.p, pid) in onto:
            reg.p[pid]["so_gone"] = reg.p[pid].get("so_gone") or today
    so_cands = sorted(pid for pid, r in reg.p.items() if pid not in census and app_removed(r) and not r.get("so_gone")
                      and not r.get("superseded_by") and not r.get("archive_note_sent") and not r.get("registered"))
    absent = {k: list(v) for k, v in abs0.items() if (k in census or k in so_cands) and _ok_abs(v)}
    bad_abs = sorted(str(k) for k, v in abs0.items() if not _ok_abs(v))
    if bad_abs or (raw_abs is not None and not isinstance(raw_abs, dict)):
        member_q.append({"kind": "note", "text": "State absent_runs had %d malformed entr%s (%s): read as not counted"
                         % (len(bad_abs) or 1, "y" if len(bad_abs) <= 1 else "ies", ", ".join(bad_abs[:5]) or "not a dict")})
    listed = set(extra.get("listed_by") or {})
    paused, dropped_today, docs1, gone_today = set(), set(), {}, 0
    for pid, rec in list(census.items()):
        rows = rec.get("ward_rows") or []   # any row in any handoff doc, dated or not (any mention is presence)
        seen_docs = sorted({slot_of(w.get("doc")) for w in rows} - {None})
        docs1[pid] = seen_docs or docs0.get(pid)
        if rec.get("first_seen_today") or reg.p[pid].get("first_seen") == today:
            continue
        on_as = bool(rec.get("as_orders")) or any((m and m == rec.get("mrn")) or name_sim(n, rec["name"]) >= 0.67 for m, n in as_names)
        in_mail = email_names(emails, rec["name"], rec.get("mrn"), today)
        on_list = "roster" in (rec.get("provenance") or []) or pid in listed
        if on_as or rows or in_mail or on_list:
            absent.pop(pid, None)
            continue
        gone_today += 1
        paed = "paeds" in (rec.get("tags") or []) or str(rec.get("room") or "").upper().startswith(("NICU", "PICU"))
        need = (set(ADULT_SLOTS) | set(docs0.get(pid) or []) | ({"peds"} if paed or docs0.get(pid) is None else set()))
        docs_ok = bool(w_ok) and all(w_ok.get(sl) for sl in need)
        if as_ok and ro_ok and sv_ok and docs_ok:
            seeding = any(len(base0.get(sl) or []) < SLOT_SEED for sl in need)
            e = absent.get(pid) or [0, "", today]
            if e[1] != today:   # counted once per day (the morning snapshot never holds today's count)
                e = [e[0] + (0 if seeding else 1), today, e[2] or today]
            absent[pid] = e
            if e[0] >= ABSENT_K:
                r0 = reg.p[pid]
                r0["active"] = False; r0["archived"] = today; r0["archived_reason"] = ABSENT_REASON
                removed_today.add(pid); dropped_today.add(pid)
                archived_today.append("%s (%s)" % (r0["name"], pid))
                flags.append("removed: %s (%s): %s from the AS list, the roster and service list, every handoff and the "
                             "update emails (since %s)" % (r0["name"], pid, ABSENT_REASON, ddmm(e[2])))
                member_q.append({"kind": "dropped", "pid": pid, "name": r0["name"], "mrn": r0.get("mrn") or "",
                                 "room": rec.get("room") or "?", "since": e[2], "runs": ABSENT_K})
                del census[pid]; absent.pop(pid, None); docs1.pop(pid, None)
                continue
        elif pid in absent:   # the count is paused today: say which source
            paused |= ({"AS list"} if not as_ok else set()) | ({"roster"} if not ro_ok else set()) | ({"service list"} if not sv_ok else set())
            paused |= {sl for sl in need if not w_ok.get(sl)} if w_ok else {"handoff stats"}
        rec["possibly_gone"] = True
        flags.append("possibly gone: %s absent from AS list, handoffs and emails" % pid)
    # Signed off is not gone (Chris 16.12.2026: "Keep updating signed-off patients until they disappear from your
    # sources"; 16.12.2026: no day limit after the sign-off, only the final ID plan is written). A record removed in the
    # app today, or removed earlier and still carried by a patient source today (the absence drop's presence test: any
    # handoff row of any doc, dated or not, the Pediatrics Handoff by MRN included; today's AS list, any order; an update
    # email line that is not a sign-off line; a roster line), is signed off: listed in cs_id_offlist (a SIGNED_OFF line,
    # the Recap foot), never on the census, the ID list or the roster. It leaves only when absent from every patient
    # source on ABSENT_K counting runs in a row (the same counting, pause and seeding rules), with one settled 'gone:'
    # line. The Register and the Feed are the run's own records, never sources.
    so_track = set()
    so_sign = {n["pid"]: n for n in sorted(extra.get("signoff") or [], key=lambda n: str(n.get("at")))}
    for pid in so_cands:
        r0 = reg.p[pid]; rem = removal_date(r0); nm = r0.get("name") or ""; mrn0 = r0.get("mrn") or ""
        rows = ward_lookup(wards, nm, age=patient_age(r0), mrn=mrn0)
        asp = [q for q in ((as_today or {}).get("patients") or []) if isinstance(q, dict) and
               ((mrn0 and q.get("mrn") == mrn0) or (name_sim(q.get("name") or "", nm) >= 0.67 and not mrn_differs(mrn0, q.get("mrn"))))]
        mail = email_names(emails, nm, mrn0, today)
        ros = any(e.get("kind") == "roster" for e in evidence.get(pid, []))
        srcs = (["AS list"] if asp else []) + sorted({"%s handoff" % (w.get("doc") or "ward") for w in rows}) + \
            (["update email"] if mail else []) + (["roster"] if ros else [])
        if not r0.get("signed_off") and not srcs and pid not in removed_today:
            continue   # removed earlier and carried by no source: frozen, as before
        r0["signed_off"] = r0.get("signed_off") or rem or today
        so_track.add(pid)
        if pid in removed_today:
            absent.pop(pid, None)   # a census count before the removal is not carried: counted afresh from the next run
        seen_docs = sorted({slot_of(w.get("doc")) for w in rows} - {None})
        docs1[pid] = seen_docs or docs0.get(pid)
        room = next((q.get("room") for q in asp if q.get("room") not in (None, "", "?")), None) or \
            next((parse_bed(w["room"])[0] for w in rows if w.get("room") and w["room"] != "?"), None) or \
            (r0.get("synth") or {}).get("_room") or "?"
        if srcs:
            absent.pop(pid, None)
            r0["in_hospital_seen"] = today
            flags.append("signed off: %s removed in the app %s, still in %s" % (pid, ddmm(rem), ", ".join(srcs)))
        elif pid not in removed_today:   # counted from the run after the removal
            tg = (r0.get("synth") or {}).get("_tags") or []
            paed = "paeds" in tg or str(room).upper().startswith(("NICU", "PICU"))
            need = (set(ADULT_SLOTS) | set(docs0.get(pid) or []) | ({"peds"} if paed or docs0.get(pid) is None else set()))
            docs_ok = bool(w_ok) and all(w_ok.get(sl) for sl in need)
            if as_ok and ro_ok and sv_ok and docs_ok:
                seeding = any(len(base0.get(sl) or []) < SLOT_SEED for sl in need)
                e = absent.get(pid) or [0, "", today]
                if e[1] != today:
                    e = [e[0] + (0 if seeding else 1), today, e[2] or today]
                absent[pid] = e
                if e[0] >= ABSENT_K:
                    r0["so_gone"] = today
                    so_track.discard(pid); absent.pop(pid, None); docs1.pop(pid, None)
                    cs_offlist[:] = [o for o in cs_offlist if o["pid"] != pid]
                    flags.append("gone: %s (%s): signed off %s, absent %d runs from every patient source (since %s)"
                                 % (nm, pid, ddmm(r0["signed_off"]), ABSENT_K, ddmm(e[2])))
                    member_q.append({"kind": "gone", "pid": pid, "name": nm, "mrn": mrn0, "room": room, "since": e[2],
                                     "runs": ABSENT_K, "signed_off": r0["signed_off"]})
                    continue
            elif pid in absent:
                paused |= ({"AS list"} if not as_ok else set()) | ({"roster"} if not ro_ok else set()) | ({"service list"} if not sv_ok else set())
                paused |= {sl for sl in need if not w_ok.get(sl)} if w_ok else {"handoff stats"}
            flags.append("signed off, absent: %s absent from every patient source (%d of %d counting runs)"
                         % (pid, (absent.get(pid) or [0])[0], ABSENT_K))
        ent = {"pid": pid, "name": nm, "room": room, "doc": "signed off", "archived": r0.get("archived"),
               "signed_off": r0["signed_off"], "sources": srcs, "row": rows[0] if rows else {},
               "plan_note": mask_doses(one_line((so_sign.get(pid) or {}).get("text") or ""))}
        cs_offlist[:] = [o for o in cs_offlist if o["pid"] != pid] + [ent]
    for pid in sorted(abs_back & set(census)):   # back after an absence drop: one settled line, a membership fact only
        reg.p[pid]["archived"] = None; reg.p[pid]["archived_reason"] = ""
        k = next((i for i, f in enumerate(flags) if f.startswith("re-entered: %s " % pid)), None)
        if k is not None:
            flags[k] += " (back after absence drop)"
        else:
            how = "on today's roster" if "roster" in (census[pid].get("provenance") or []) else \
                "in the service list" if pid in (extra.get("listed_by") or {}) else "on today's sources"
            flags.append("re-entered: %s %s (back after absence drop)" % (pid, how))
    if dropped_today:   # one line per dropped patient: its 'kept:' line (rule B) goes, the 'removed:' line says it
        flags[:] = [f for f in flags if not any(f.startswith("kept: %s (%s) " % (reg.p[p]["name"], p)) for p in dropped_today)]
    if dropped_today:   # the drop is settled: no question about the same patient's departure on the same run
        gone_q = [q for q in member_q if q.get("kind") == "plan_note" and q.get("pid") in dropped_today]
        member_q[:] = [q for q in member_q if q not in gone_q]
        flags[:] = [f for f in flags if not any(f.startswith("asked: %s (%s) app plan note" % (reg.p[q["pid"]]["name"], q["pid"]))
                                                 for q in gone_q)]
    def base_of(sl):
        return max((base0.get(sl) or []) + [floors.get(sl, 0)])
    if paused:
        why = []
        for sl in sorted(paused):
            if sl in SLOTS:
                st0 = _slot(wst0, sl)
                why.append("the %s doc (%s, %d rows; baseline %s)" % (sl, st0["status"], st0["rows"], base_of(sl) or "none"))
            elif sl == "AS list":
                why.append(("the AS list (%d patients dated %s; the last one %d dated %s)" % (n_today, t_date or "?", n_prev, y_date or "?"))
                           if as_today and not a.as_missing else "no AS list")
            elif sl == "roster":
                why.append("the roster (%d lines; the last one %s)" % (n_ro, lists0.get("roster") or "none") if n_ro else "no roster")
            elif sl == "service list":
                why.append("the service list (%d patients; the last one %s)" % (n_sv, lists0.get("svc") or "none") if n_sv else "no service list patients")
            else:
                why.append("no handoff read stats")
        flags.append("absence count paused: " + "; ".join(why))
        member_q.append({"kind": "note", "text": "Absence count paused today: " + "; ".join(why)})
    if absent:
        state["absent_runs"] = {k: absent[k] for k in sorted(absent)}
    else:
        state.pop("absent_runs", None)
    # the sources' memory, kept whoever is absent: each doc's good reads (status read, not short), the last SLOT_RUNS;
    # the largest adult total (_ref); the docs of each census patient's last rows (_docs); the last good roster and
    # service list counts (_lists); the sources read short on consecutive runs (_short); the morning snapshot (_was)
    nb = {k: list(v) for k, v in base0.items()}
    for sl, good in (w_ok or {}).items():
        if good:
            nb[sl] = (nb.get(sl, []) + [_slot(wst0, sl)["rows"]])[-SLOT_RUNS:]
    ad = list(ADULT_SLOTS)
    if w_ok and all(w_ok.get(sl) for sl in ad):
        tot = sum(_slot(wst0, sl)["rows"] for sl in ad)
        nb["_ref"] = max(tot, ref0 or 0)
    elif ref0:
        nb["_ref"] = ref0
    dk = {k: v for k, v in docs1.items() if (k in census or k in so_track) and v}
    if dk:
        nb["_docs"] = {k: dk[k] for k in sorted(dk)}
    li = dict(lists0)
    if ro_ok:
        li["roster"] = n_ro
    if sv_ok:
        li["svc"] = n_sv
    if li:
        nb["_lists"] = li
    rs = {sl: v for sl, v in reset0.items() if len(nb.get(sl) or []) < SLOT_SEED}   # until SLOT_SEED good reads again
    if rs:
        nb["_reset"] = rs
    # sources that paused the count on consecutive runs (read short, or missing, failed or empty), with the rows of the
    # short reads (the size a reset takes as the doc's floor): after SHORT_NOTE runs, one settled [note] per run while a
    # census patient is absent from every source; with no read stats, the docs' streaks stand
    sh = {}
    cur = {}
    for sl in (SLOTS if w_ok else ()):
        st0 = _slot(wst0, sl)
        if not w_ok.get(sl):
            cur[sl] = ("the %s doc at %d vs baseline %s" % (sl, st0["rows"], base_of(sl) or "none")) if st0["status"] == "read" and st0["rows"] > 0 \
                else "the %s doc %s" % (sl, "missing" if st0["status"] == "missing" else "failed or empty")
        else:
            cur[sl] = None
    cur["roster"] = None if ro_ok else ("the roster at %d vs baseline %s" % (n_ro, lists0.get("roster")) if n_ro else "the roster missing or empty")
    cur["service list"] = None if sv_ok else ("the service list at %d vs baseline %s" % (n_sv, lists0.get("svc")) if n_sv
                                              else "the service list missing or empty")
    for src in set(short0) | set(cur):
        if src not in cur:
            if src in SLOTS:
                sh[src] = short0[src]    # not read today (no stats): the streak stands
        elif cur[src]:
            n0, since, rows0 = short0.get(src, [0, today, []])
            st0 = _slot(wst0, src) if src in SLOTS else {"status": "read", "rows": n_ro if src == "roster" else n_sv}
            got = [st0["rows"]] if st0["status"] == "read" and st0["rows"] > 0 else []
            sh[src] = [n0 + 1, since, ([x for x in rows0 if _int(x)] + got)[-SLOT_RUNS:]]
            if n0 + 1 >= SHORT_NOTE and gone_today:   # only while a census patient is absent from every source
                member_q.append({"kind": "note", "text": "Absence count paused: %s for %d runs (since %s); fix the source or edit the "
                                 "roster; if it is smaller for good: run.py absence-reset --doc %s" % (cur[src], n0 + 1, ddmm(since),
                                                                                                       "svc" if src == "service list" else src)})
    if sh:
        nb["_short"] = sh
    if nb or absent or abs0 or raw_abs is not None:
        nb.update({"_on": today, "_was": was})
        state["absent_slots"] = nb
    else:
        state.pop("absent_slots", None)
    for q in member_q:   # one place: a memo stands for a question that is in the final list
        if q["kind"] == "readd":
            r = reg.p[q["pid"]]; k = "asked_" + q["evidence"]
            r[k] = q["removed_on"]; r[k + "_on"] = today; r[k + "_ev"] = q["ev_date"]
            if q["evidence"] == "email":   # the lines quoted in the question, each with the day it was asked
                sn0 = pre_run.get(q["pid"]) or {}
                old = sn0.get("asked_email_seen") if sn0.get("asked_email") == q["removed_on"] and isinstance(sn0.get("asked_email_seen"), dict) else {}
                if sn0.get("asked_email") == q["removed_on"] and not isinstance(sn0.get("asked_email_seen"), dict) and sn0.get("asked_email_ev"):
                    # 12.12.2026: the first line memo after a memo from before the per-line keys: every line of today's
                    # evidence dated on or before its evidence date was asked then, and is marked asked (never re-asked)
                    old = {e["h"]: today for e in evidence.get(q["pid"], []) if e["kind"] == "email"
                           and (e.get("date") or "") <= sn0["asked_email_ev"]}
                r["asked_email_seen"] = dict({h: d for h, d in old.items() if isinstance(d, str) and d > _days_before(today, 2 * EMAIL_SEEN_DAYS)},
                                             **{h: today for h in q["lines"]})
        elif q["kind"] == "plan_note":
            reg.p[q["pid"]]["asked_plan"] = q["at"]; reg.p[q["pid"]]["asked_plan_on"] = today
    for pid, r in reg.p.items():   # every run: a line asked over 30 days ago is asked again; kept 60 days for the order
        r.pop("asked_email_part", None)   # a saved place of an earlier version: no longer used
        if isinstance(r.get("asked_email_seen"), dict):
            keep = {h: d for h, d in r["asked_email_seen"].items() if isinstance(d, str) and d > _days_before(today, 2 * EMAIL_SEEN_DAYS)}
            if keep != r["asked_email_seen"]:
                r["asked_email_seen"] = keep   # kept even when empty: a pruned memo is never read as one of the old format
    for q in member_q:   # no dose and no long dash ever reaches a question (recon.txt is checked by checks_R text)
        for f in ("detail", "text"):
            if isinstance(q.get(f), str):
                q[f] = mask_doses(q[f])
        if q.get("also"):
            q["also"] = [mask_doses(x) for x in q["also"]]
    mqp = os.path.join(a.out, "membership_q.json")
    if member_q:
        jdump(member_q, mqp)
    elif os.path.exists(mqp):
        os.remove(mqp)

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
        (r["mrn"] in (delta_new | as_added) and r["orphan"]) or "new" in r["tags"])})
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
        r["new"] = bool(r.get("mrn") in new_mrns) if new_mrns or delta.get("computed") or as_added else r["new"]
    for r in ordered:  # OVERLAY_6 4c/4l: (new) only on the first day, unless today's email says (new); re-cs is never (new)
        if "re-cs" in r["tags"]:
            r["new"] = False
        elif (reg.p[r["pid"]].get("first_seen") or today) < today and "new" not in r["tags"]:
            r["new"] = False
    # listed_since (Chris 10.12.2026): the first day of the current listing, never census "new" (the (new) header rule).
    # A pid that was not on yesterday's list starts a listing today: a new pid (its first_seen) or a re-entry, whose
    # date the registry keeps for the later days of the listing. render_wa / render hide the antimicrobials under
    # 24 hours given on or before it (datamodel.short_course).
    for r in ordered:
        rs = reg.p[r["pid"]]
        if r["pid"] not in prior_active and (rs.get("first_seen") or today) < today:
            rs["listed_since"] = today
        r["listed_since"] = rs.get("listed_since") or rs.get("first_seen")   # no first_seen: unset, nothing hidden
    out_census["as_rows"] = sum(1 for r in ordered if r.get("as_orders"))   # listed_since: an empty AS list hides nothing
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
    for pid, r in reg.p.items():   # what a same-day re-run restores first (see the load): app removals, absence drops, memos
        cur = {f: r[f] for f in RUN_FIELDS if f in r}
        if pid in pre_run and cur != pre_run[pid] and any(str(x.get("archived_reason") or "").startswith(APP_REMOVAL + (ABSENT_REASON,)) or
                                                          any(k.startswith("asked_") for k in x) for x in (cur, pre_run[pid])):
            r["run_prev"] = dict(pre_run[pid], _date=today)
        elif pid in as_back:   # opened today by the AS newcomer rule (Chris 20.12.2026): a re-run starts with it off the list
            r["run_prev"] = {"active": False, "archived": None, "archived_reason": "", "_date": today}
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
        if r.get("readmitted_from"):   # Chris 16.12.2026: a new admission after a sign-off; the earlier stay is history only
            old0 = reg.p[r["readmitted_from"]]
            L.append("--- NEW ADMISSION after sign-off: earlier stay %s, signed off %s (history only, never continued): %s"
                     % (r["readmitted_from"], ddmm(old0.get("signed_off")), (old0.get("synth") or {}).get("one_liner") or "no one-liner"))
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
        if o.get("doc") == "signed off":   # Chris 16.12.2026: the final ID plan only, no internal medicine detail
            L.append("=== OFFLIST %s | %s | %s | signed off in the app %s | %s -> SIGNED_OFF line: the final ID plan only "
                     "(antimicrobials of that plan on or stopped, discharge), no internal medicine detail"
                     % (o["pid"], o["room"], o["name"], ddmm(o.get("signed_off")),
                        ("still in " + ", ".join(o["sources"])) if o.get("sources") else "absent from every patient source today"))
            if o.get("plan_note"):
                L.append("--- app plan note (sign-off): " + o["plan_note"])
            fp = ((reg.p[o["pid"]].get("synth") or {}).get("id_plan")) or []
            if fp:
                L.append("--- final ID plan (last entry): " + mask_doses(" || ".join(str(x) for x in fp)))
        else:
            L.append("=== OFFLIST %s | %s | %s | off the ID list since %s | still ID consulted or UC ID in the %s doc -> SIGNED_OFF one-liner only"
                     % (o["pid"], o["room"], o["name"], o.get("archived"), o.get("doc")))
        for cell in ("HDR", "ACTIVE", "ABX", "PENDINGS", "SYNTHESIS"):
            if (o.get("row") or {}).get("cells", {}).get(cell):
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
