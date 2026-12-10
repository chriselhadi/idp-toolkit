#!/usr/bin/env python3
"""Structured reading of the synth.py grammars (issues, abx lines, micro, pendings, status line).

The pipeline stores each fact as a short typed string (see the pipeline instructions, section 4). This module turns
those strings into records with real dates, so the dashboard, the research tables and the cross-day verification all
read the same structure. Pure functions, no I/O, no patient data.
"""
import datetime as dt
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
# "For antibiotics that last < 24h, do not mention them in the new patients." A line is under 24 hours only when the
# synth line itself says one dose before today, no standing AS order of the drug runs, and nothing in its note says the
# drug runs on. In doubt, it stays (an active drug wrongly hidden is worse than an extra mention).
LONG_ACTING = ("dalba", "orita", "benza", "bicillin", "fosfo")   # prefixes, case-insensitive (Dalbavancin, Fosfomycin ...)
KEEP_RE = re.compile(r"trough|level|dialysis|\bHD\b|\bCRRT\b|\bCVVH|\bSLED\b|\bPD\b|once then|loading|\bthen\b|continu"
                     r"|ongoing|re-?dose|repeat|next dose due|restart|still on|before adm|prior to adm|\bPTA\b|outpatient"
                     r"|at home|\bhome\b|weekly|long.acting|benzathine|bicillin", re.I)
# a dose given on the listing day itself is hidden only when the line states why it was a single shot
REASON_RE = re.compile(r"\bER\b|intra.?op|peri.?op|\bRRT\b", re.I)
SINGLE_SEG_RE = re.compile(r"x1 (\d{2}/\d{2})")   # no "~": a date approximated from the AS list is never hidden


def _as_date(x):
    if isinstance(x, dt.date):
        return x
    try:
        return dt.date.fromisoformat(str(x)[:10]) if x else None
    except ValueError:
        return None


def drug_canon(name):
    """One spelling per drug for comparing names, through common.DRUG_SHORT both ways: a short name ('Mero') or its
    generic ('Meropenem', 'MEROPENEM') gives the short name; any other name is kept as written (case folded)."""
    from common import DRUG_SHORT
    n = (name or "").strip()
    for _key, short in DRUG_SHORT:
        if n.lower() == short.lower():
            return short
    for key, short in DRUG_SHORT:
        if n and (key in n.upper() or (len(n) >= 4 and key.startswith(n.upper()))):
            return short
    return n.lower()


def long_acting(drug, note=""):
    d = drug_canon(drug)
    return any(x.lower().startswith(LONG_ACTING) for x in (drug or "", d)) or bool(re.search(r"benzathine|bicillin", note or "", re.I))


def short_course(line, today, as_standing, listed_since):
    """True when the abx line is an antimicrobial given for under 24 hours before the listing. In doubt, False.
    All of these must hold: the frequency is x1 or ? (a line naming a regimen stays, even with one segment); its one
    segment is 'x1 dd/mm' with an exact date (a '~' date, approximated from the AS list, stays), before today and before
    listed_since (the first day of the current listing), or on listed_since when the note states why it was a single
    shot (ER, intra-op, peri-op, RRT); the drug has no standing AS order today (as_standing, names compared through
    DRUG_SHORT both ways); it is not long acting (Dalba, Orita, benzathine PenG, Fosfo, by prefix and either name); its
    note says nothing that keeps it (KEEP_RE: by trough or level, dialysis or CRRT, once then, loading, continued,
    ongoing, redose, restart, a course begun before admission ...). today and listed_since: ISO strings or dates."""
    from validate_synth import ABX_RE   # here, not at the top: validate_synth imports this module (the under-24-hour warning)
    m = ABX_RE.match((line or "").strip())
    if not m or m.group("freq") not in ("x1", "?"):
        return False
    sm = SINGLE_SEG_RE.fullmatch(m.group("segs"))
    t, since = _as_date(today), _as_date(listed_since)
    if not sm or not t or not since:
        return False
    note = m.group("note") or ""
    d = seg_start(sm.group(1), t)   # the renders' year rule; None (29/02 in a year without it) keeps the line
    if d is None or d >= t or d > since or (d == since and not REASON_RE.search(note)):
        return False
    if drug_canon(m.group("drug")) in {drug_canon(x) for x in as_standing or []} or long_acting(m.group("drug"), note):
        return False
    return not KEEP_RE.search(note)


def hide_short_courses(e, c, today, list_date):
    """(entry, hidden lines): the entry with its under-24-hour lines left out (short_course), for the Recap and
    render.json (Chris 10.12.2026); synth, state, the Feed and the AMS rows keep every line. c: the census record, whose
    listed_since (match.py) is the first day of the current listing. Nothing is hidden without listed_since, without
    an AS list dated today (list_date None or older: no standing order can be checked), for a patient whose AS row was
    not read (census as_unread: matched by name under another MRN), or for a drug an ID rec names (not_applied: a
    source says it ran on). The entry itself is returned when nothing is hidden; otherwise a copy (lists copied)."""
    since = (c or {}).get("listed_since")
    if not since or not isinstance(e, dict) or (c or {}).get("as_unread") or _as_date(list_date) != _as_date(today):
        return e, []   # no listing date, or no AS list of today (missing, stale, or the patient's row unread)
    keep_drugs = {drug_canon(d) for d in (e.get("not_applied") or {})}
    st = (c or {}).get("as_standing") or []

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
