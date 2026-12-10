#!/usr/bin/env python3
"""Structured reading of the synth.py grammars (issues, abx lines, micro, pendings, status line).

The pipeline stores each fact as a short typed string (see the pipeline instructions, section 4). This module turns
those strings into records with real dates, so the dashboard, the research tables and the cross-day verification all
read the same structure. Pure functions, no I/O, no patient data.
"""
import datetime as dt
import unicodedata
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from segdates import seg_start, seg_end  # noqa: E402
from freq import FREQ_RE  # noqa: E402  the reader token (07.12.2026): every old token plus TIW, MWF, BIW, qod ... (freq.py)

ROUTES = {"IV", "PO", "IM", "SC", "INH", "NEB", "IT", "TOP"}
DM_RE = re.compile(r"(~?)(\d{1,2})/(\d{1,2})")
SEG_RE = re.compile(r"^(x1\s+)?(~?\d{1,2}/\d{1,2}|\?)(-)?(~?\d{1,2}/\d{1,2})?$")
DOSE_RE = re.compile(r"\b\d+(\.\d+)?\s?(mg|g|mcg|µg|units?|IU|mL/h|mg/kg)\b", re.I)


def iso(d):
    return d.isoformat() if d else None


def parse_day(token, ref):
    """'03/09' or '~03/09' -> (date, approx). The year is the one that puts the date no more than 31 days after ref."""
    m = DM_RE.fullmatch(token.strip())
    if not m:
        return None, False
    approx, dd, mm = m.group(1) == "~", int(m.group(2)), int(m.group(3))
    for y in (ref.year, ref.year - 1, ref.year + 1):
        try:
            d = dt.date(y, mm, dd)
        except ValueError:
            continue
        if d <= ref + dt.timedelta(days=31) and d > ref - dt.timedelta(days=330):
            return d, approx
    return None, approx


def parse_abx(line, ref, issue=None):
    """'Piptazo IV q6h 29/08-02/09, 04/09- (note)' -> course record with segments and the day count."""
    raw = line.strip()
    note = ""
    m = re.search(r"\s*\(([^()]*)\)\s*$", raw)
    if m:
        note, raw = m.group(1), raw[:m.start()]
    toks = raw.split()
    rec = {"line": line.strip(), "drug": toks[0] if toks else "", "route": "", "freq": "", "segments": [],
           "note": note, "issue": issue, "running": False, "days": 0, "start": None, "stop": None,
           "start_approx": False, "parse_ok": True}
    i = 1
    if i < len(toks) and toks[i].upper() in ROUTES:
        rec["route"] = toks[i].upper(); i += 1
    if i < len(toks) and FREQ_RE.match(toks[i]):
        rec["freq"] = toks[i]; i += 1
    rest = " ".join(toks[i:])
    for seg in [s.strip() for s in rest.split(",") if s.strip()]:
        sm = SEG_RE.match(seg)
        if not sm:
            rec["parse_ok"] = False
            continue
        single, a, dash, b = sm.group(1), sm.group(2), sm.group(3), sm.group(4)
        # year boundary (08.12.2026; review 10.12.2026): a start as segdates.seg_start (at most 7 days ahead, never a
        # start 11 months ago read as ahead), the end against its own start (segdates.seg_end)
        s_date, s_approx = (None, False) if a == "?" else (seg_start(a, ref), a.startswith("~"))
        unreadable = False
        if single or (not dash and not b):            # x1 03/09 or a bare date: one dose
            e_date, e_approx, is_open = s_date, s_approx, False
        elif dash and not b:                            # 03/09- running
            e_date, e_approx, is_open = None, False, True
        else:
            e_approx = b.startswith("~")
            e_date = seg_end(b, s_date) if s_date else parse_day(b, ref)[0]
            unreadable = bool(s_date) and e_date is None   # 29/02 in a year without it, a reversed segment: not running
            is_open = False
        days = 0
        if unreadable:
            rec["parse_ok"] = False
        elif s_date:
            end = e_date or ref
            days = max(0, (end - s_date).days)  # end minus start: started today = 0, one dose = 0, a start ahead = 0
        rec["segments"].append({"start": iso(s_date), "start_approx": s_approx, "end": iso(e_date),
                                "end_approx": e_approx, "open": is_open, "single": bool(single) or (not dash and not b),
                                "days": days})
    if rec["segments"]:
        rec["running"] = rec["segments"][-1]["open"]
        rec["days"] = sum(s["days"] for s in rec["segments"])
        rec["start"] = rec["segments"][0]["start"]
        rec["start_approx"] = rec["segments"][0]["start_approx"]
        rec["stop"] = None if rec["running"] else rec["segments"][-1]["end"]
    else:
        rec["parse_ok"] = False
    return rec


def parse_issue(text, ref):
    parts = [p.strip() for p in text.split("|")]
    head = parts[0]
    m = re.match(r"^(.*?)\s*\(([^()]*)\)\s*$", head)
    dx, when = (m.group(1), m.group(2)) if m else (head, "")
    d, _ = parse_day(when, ref) if DM_RE.fullmatch(when or "x") else (None, False)
    return {"dx": dx, "onset": iso(d), "onset_text": when, "facts": parts[1] if len(parts) > 1 else "",
            "status": parts[2] if len(parts) > 2 else "", "text": text}


MICRO_STATUS = [
    ("pending", re.compile(r"\bpend", re.I)),
    ("prelim", re.compile(r"\bprelim|\bGram\b|\bflagged\b|\bID pending|\bAST pending", re.I)),
    ("negative", re.compile(r"\bneg\b|\bnegative\b|no growth|\bNG\b|sterile|normal flora|commensal", re.I)),
]


def parse_micro(text, ref):
    toks = text.split(None, 2)
    rec = {"text": text, "date": None, "prior": False, "specimen": "", "result": "", "status": "positive",
           "verify": "(?)" in text or "to verify" in text}
    if not toks:
        return rec
    if toks[0].lower() == "prior":
        rec["prior"] = True
    else:
        d, _ = parse_day(toks[0], ref)
        rec["date"] = iso(d)
    rec["specimen"] = toks[1] if len(toks) > 1 else ""
    rec["result"] = toks[2] if len(toks) > 2 else ""
    # A genus initial is not a specimen: "30/11 C. diff Ag + toxin pos" -> "C. diff" | "Ag + toxin pos" (as in the app).
    # A status word after the initial stays the result: "21/11 C. pending" is pending, not specimen "C. pending".
    head, rest = (rec["result"].split(None, 1) + [""])[:2] if rec["result"] else ("", "")
    if re.match(r"^[A-Z]\.$", rec["specimen"]) and head and not any(rx.search(head) for _, rx in MICRO_STATUS):
        rec["specimen"] = rec["specimen"] + " " + head
        rec["result"] = rest.strip()
    for status, rx in MICRO_STATUS:
        if rx.search(rec["result"]):
            rec["status"] = status
            break
    return rec


def parse_pending(text, ref):
    m = re.match(r"^(.*?)\s*\((~?\d{1,2}/\d{1,2})\)\s*(?:->\s*(.*))?$", text.strip())
    if not m:
        return {"text": text, "item": text.strip(), "since": None, "gate": "", "age_days": None}
    d, _ = parse_day(m.group(2), ref)
    return {"text": text, "item": m.group(1), "since": iso(d), "gate": m.group(3) or "",
            "age_days": (ref - d).days if d else None}


def parse_status(text):
    parts = [p.strip() for p in (text or "").split("|")]
    while len(parts) < 3:
        parts.append("")
    return {"fever": parts[0], "pressors": parts[1], "resp": parts[2], "text": text or ""}


def patient_record(pid, rec, ref):
    """One state patient (state_new.json 'patients' value) -> the structured record the dashboard shows."""
    s = rec.get("synth") or {}
    issues, courses = [], []
    for it in s.get("issues") or []:
        i = parse_issue(it.get("dx", ""), ref)
        i["abx"] = [parse_abx(a, ref, issue=i["dx"]) for a in it.get("abx") or []]
        courses += i["abx"]
        issues.append(i)
    other = [parse_abx(a, ref, issue=None) for a in s.get("abx_other") or []]
    courses += other
    vitals = s.get("vitals") or []
    return {
        "pid": pid, "mrn": rec.get("mrn", ""), "name": s.get("name") or rec.get("name", ""),
        "aliases": rec.get("aliases") or [], "active": bool(rec.get("active")),
        "first_seen": rec.get("first_seen"), "last_seen": rec.get("last_seen"),
        "archived": rec.get("archived"), "archived_reason": rec.get("archived_reason", ""),
        "room": s.get("_room", ""), "group": s.get("_group", ""), "fellow": s.get("_fellow", ""),
        "tags": s.get("_tags") or [], "one_liner": s.get("one_liner", ""),
        "updates": s.get("updates") or [], "updates_nonid": s.get("updates_nonid") or [],
        "issues": issues, "abx_other": other, "courses": courses,
        "micro": [parse_micro(m, ref) for m in s.get("micro") or []], "micro_recap": s.get("micro_recap", ""),
        "status": parse_status(vitals[0] if vitals else ""), "imaging": vitals[1:],
        "pendings": [parse_pending(p, ref) for p in s.get("pendings") or []],
        "conflicts": s.get("conflicts") or [], "not_applied": s.get("not_applied") or {},
        "im_detail": s.get("im_detail") or [],
        "steroids": s.get("steroids") or [], "devices": s.get("devices") or [],  # BF 19.11.2026
        # Carried in state day to day and found nowhere else (not in the AMS sheet, not in any email): the uncapped
        # narratives, the carry-over line, the drug history and the pending ledger. Kept here so the daily file in
        # Drive, which is never deleted, holds them permanently once the rolling state files are pruned.
        "log_id": s.get("log_id", ""), "log_im": s.get("log_im", ""), "carry": s.get("carry", ""),
        "since_new": s.get("since_new", ""), "since_pending": s.get("since_pending", ""),
        "since_resolved": s.get("since_resolved", ""),
        "abx_history": rec.get("abx_history") or [], "pendings_state": rec.get("pendings_state") or [],
    }


# ------------------------------------------------------------------ antimicrobials under 24 hours (Chris 10.12.2026)
# "For antibiotics that last < 24h, do not mention them in the new patients." A WHITELIST (review round 3): a line is
# hidden only when it is one exact dose before the listing, its note names an explicit one-shot reason (ER, intra-op,
# RRT, surgical prophylaxis ...), nothing in the note hints at continuation, the drug is a known one with no AS order and not
# long acting. Any other line, a line with no note among them, stays: an active drug wrongly hidden is worse than an
# extra mention.
REASON_RE = re.compile(r"\b(?:ER|OR|RRT)\b|(?i:\bemergency|\bintra.?op|\bperi.?op|\bpre.?op|\btheatre|\bprocedur|\bsurgical)")
KEEP_RE = re.compile(r"trough|level|\brandom\b|\bTDM\b|\bAUC\b|dialys|\bi?HD\b|\bCRRT\b|\bCVVH|\bSLED\b|\bPD\b"
                     r"|once then|\bthen\b|followed by|\bafter\b|\bLD\b|\bload|\bcont\b|\bcont[.'\u2019]|\bcontd\b|continu"
                     r"|on.?going|\buntil\b|planned|re-?dose|repeat|next dose|restart|still on|before adm|prior to adm|\bPTA\b"
                     r"|outpatient|transfer|at home|\bhome\b|weekly|long.acting|benzathine|bicillin|fortgesetzt|weiter"
                     r"|\bBD\b|\bTDS\b|\bQDS\b|[bt]\.i\.d|hourly|\bx\d+\s*d\b|course|maint|pharmac|dose due|\bdue\b|again"
                     r"|re-?given|kept on|\bPJP\b|\bCMV\b|\bHSV\b|antifungal|suppress|long.term", re.I)
# a dose at another hospital (ER before the transfer) is a one-shot; it keeps the line only with a sign it went on
OTHER_HOSP_RE = re.compile(r"other hospital|outside hospital|\bSJH\b", re.I)
OTHER_ON_RE = re.compile(r"\bsince\b|\bon\b", re.I)
NOTE_DATE_RE = re.compile(r"\b\d{1,2}/\d{1,2}\b")
NOTE_DURATION_RE = re.compile(r"\b\d+\s*-?\s*(?:d|days?|wks?|weeks?|h|hrs?|hours?)\b", re.I)
LONG_ACTING = ("dalba", "orita", "benza", "bicillin", "fosfo", "azithro", "rezaf", "xydalba", "orbactiv", "kimyrsa",
               "extencill", "monurol")   # prefixes, case-insensitive; PenG IM besides
SINGLE_SEG_RE = re.compile(r"x1 (\d{2}/\d{2})")   # no "~": a date approximated from the AS list is never hidden


def _as_date(x):
    if isinstance(x, dt.date):
        return x
    try:
        return dt.date.fromisoformat(str(x)[:10]) if x else None
    except ValueError:
        return None


def drug_canon(name):
    """One spelling per drug for comparing names (generous: used where a match keeps a line), through
    common.DRUG_SHORT both ways: a short name ('Mero') or its generic ('Meropenem') gives the short name, a prefix of a
    generic too ('Ampic'); any other name is kept as written (case folded)."""
    from common import DRUG_SHORT
    n = (name or "").strip()
    for _key, short in DRUG_SHORT:
        if n.lower() == short.lower():
            return short
    for key, short in DRUG_SHORT:
        if n and (key in n.upper() or (len(n) >= 4 and key.startswith(n.upper()))):
            return short
    return n.lower()


def known_short(name):
    """The DRUG_SHORT short name for a name that is exactly one (case folded) or contains a whole generic
    ('Meropenem'); None for anything else (a brand name, a parse_as fallback like 'Cefid', a prefix)."""
    from common import DRUG_SHORT
    n = (name or "").strip()
    for key, short in DRUG_SHORT:
        if n.lower() == short.lower() or (len(n) >= 5 and key in n.upper()):
            return short
    return None


def long_acting(drug, note="", route=""):
    d = drug_canon(drug)
    return any(x.lower().startswith(LONG_ACTING) for x in (drug or "", d)) or bool(re.search(r"benzathine|bicillin", note or "", re.I)) \
        or (d == "PenG" and (route or "").upper() == "IM")


def note_keeps(note):
    """True when the note hints the drug went on: a frequency token, a date, a duration, or a KEEP_RE word."""
    from freq import FREQ_RE
    if KEEP_RE.search(note) or NOTE_DATE_RE.search(note) or NOTE_DURATION_RE.search(note):
        return True
    if OTHER_HOSP_RE.search(note) and OTHER_ON_RE.search(note):
        return True
    return any(FREQ_RE.match(t) for t in re.findall(r"[A-Za-z0-9/?]+", note))


def short_course(line, today, as_drugs, listed_since):
    """True when the abx line is an antimicrobial given for under 24 hours before the listing (a whitelist; in doubt,
    False). All of these must hold: (i) the frequency is x1 or ? and the one segment is 'x1 dd/mm' with an exact date
    (no '~'), before today and on or before listed_since (the first day of the current listing); (ii) the note names an
    explicit one-shot reason (REASON_RE: ER, emergency, intra-op, peri-op, pre-op, OR, theatre, RRT, procedure,
    surgical; prophylaxis alone is no reason, long-term prophylaxis is given once too); (iii) the note shows no sign of continuation (note_keeps: a frequency token, a date, a duration, a
    KEEP_RE word); (iv) the drug is a known DRUG_SHORT drug (known_short); (v) the drug has no AS order today, standing
    or once (as_drugs, names compared through DRUG_SHORT both ways); (vi) it is not long acting. today and
    listed_since: ISO strings or dates."""
    from validate_synth import ABX_RE   # here, not at the top: validate_synth imports this module (the under-24-hour warning)
    m = ABX_RE.match((line or "").strip())
    if not m or m.group("freq") not in ("x1", "?"):
        return False
    sm = SINGLE_SEG_RE.fullmatch(m.group("segs"))
    t, since = _as_date(today), _as_date(listed_since)
    if not sm or not t or not since:
        return False
    note = unicodedata.normalize("NFKC", m.group("note") or "")   # full-width 'q8h' reads as q8h
    d = seg_start(sm.group(1), t)   # the renders' year rule; None (29/02 in a year without it) keeps the line
    if d is None or d >= t or d > since:
        return False
    if not REASON_RE.search(note) or note_keeps(note):
        return False
    drug = m.group("drug")
    if not known_short(drug) or long_acting(drug, note, m.group("route")):
        return False
    return drug_canon(drug) not in {drug_canon(x) for x in as_drugs or []}


def not_applied_drugs(e):
    """The drugs an entry's not_applied names, canonical: a {drug: why} dict, or a list of names or of dicts."""
    na = (e or {}).get("not_applied") or {}
    items = na.keys() if isinstance(na, dict) else [x.get("drug", "") if isinstance(x, dict) else x for x in na if isinstance(x, (str, dict))]
    return {drug_canon(d) for d in items if isinstance(d, str)}


def hide_short_courses(e, c, today, list_date):
    """(entry, hidden lines): the entry with its under-24-hour lines left out (short_course), for the Recap and
    render.json (Chris 10.12.2026); synth, state, the Feed and the AMS rows keep every line. c: the census record, whose
    listed_since (match.py) is the first day of the current listing; every AS order of today (standing or once) keeps
    its drug. Nothing is hidden without listed_since, without
    an AS list dated today (list_date None or older: no standing order can be checked), for a patient whose AS row was
    not read (census as_unread: matched by name under another MRN), or for a drug an ID rec names (not_applied: a
    source says it ran on). The entry itself is returned when nothing is hidden; otherwise a copy (lists copied)."""
    since = (c or {}).get("listed_since")
    if not since or not isinstance(e, dict) or (c or {}).get("as_unread") or _as_date(list_date) != _as_date(today):
        return e, []   # no listing date, or no AS list of today (missing, stale, or the patient's row unread)
    keep_drugs = not_applied_drugs(e)
    st = list((c or {}).get("as_standing") or []) + [o.get("drug") for o in (c or {}).get("as_orders") or [] if isinstance(o, dict)]

    def hide(line):
        return short_course(line, today, st, since) and drug_canon(line.split(" ", 1)[0]) not in keep_drugs
    hidden = [ab for iss in e.get("issues") or [] for ab in iss.get("abx") or [] if hide(ab)]
    hidden += [ab for ab in e.get("abx_other") or [] if hide(ab)]
    if not hidden:
        return e, []
    e2 = dict(e)
    e2["issues"] = [dict(iss, abx=[ab for ab in iss.get("abx") or [] if not hide(ab)]) for iss in e.get("issues") or []]
    e2["abx_other"] = [ab for ab in e.get("abx_other") or [] if not hide(ab)]
    return e2, hidden
