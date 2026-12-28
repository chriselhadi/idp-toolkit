#!/usr/bin/env python3
"""Validate synth.py against the grammars. Errors block the build; warnings print.

Usage: validate_synth.py <synth.py> <census.json> <today ISO> [<yesterday's state.json>]   (exit 1 on any error)
A one_liner age prefix that differs from the AS list age (census age_source 'AS list ...') prints 'WARN [note] age: ...';
run.py build turns those lines into run items (out/run_items_build.txt). With the state file it warns when not_applied or conflicts are carried verbatim from yesterday (OVERLAY_6 4f):
keep them only when a source restated them today.
"""
import sys, os, re, json, importlib.util, datetime as dt
sys.path.insert(0, os.path.dirname(__file__))
from common import jload, status_line_ok, ROUTINE_LAB, IMAGING, find_doses, current_doa, before_doa  # OVERLAY_6 4a
from segdates import seg_reversed, seg_start, seg_end  # noqa: E402  year boundary (08.12.2026)


def _strings(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for v in x.values():
            yield from _strings(v)
    elif isinstance(x, (list, tuple)):
        for v in x:
            yield from _strings(v)

from freq import VALIDATOR_FREQ as FREQ, validator_warning, freq_class  # noqa: E402  (07.12.2026: old tokens plus TIW and BIW; freq.py)
from datamodel import OFF, drug_canon, parse_abx, segment_prefixes, dates_only  # noqa: E402  (stage 2, 10.12.2026: segments with a regimen change)
from datamodel import WRITTEN_ROUTES  # noqa: E402  the one route set (stage 2 review, 10.12.2026), shared with datamodel
ROUTE = "(" + "|".join(WRITTEN_ROUTES) + ")"
DATE = r"~?\d{2}/\d{2}"
SEG = r"(%s-(%s)?|x1 %s|\?-(%s)?)" % (DATE, DATE, DATE, DATE)
# Chris 28.12.2026: a drug that is off never prints as running. '?-22/12' = stopped 22/12, start not known; 'OFF' alone in
# place of the segments = never started, or off with no known date. An open '?-' whose note says so is an ERROR.
OFF_NOTE = re.compile(r"\b(never|not) (started|given)\b|\bstopped\b|\b(withheld|on hold)\b", re.I)
# Stage 2 of the dose and frequency design (Chris 10.12.2026): a segment after the first may record a regimen change,
# '[route ]<freq> <dates>' ('Bactrim PO TIW 01/10-15/11, TID 15/11-', 'Cipro IV q12h 01/12-04/12, PO BID 04/12-'). A
# change restates the frequency (a route-only prefix is refused, CHANGE_NO_FREQ names it); a bare segment inherits the
# regimen. No dose slot: a dose in a segment fails the grammar, and the dose gate below stays (doses wait for stage 3).
# a change: '[route ]<freq> <range>' or '[route ]x1 <date>' (a single dose: x1 is its frequency, no other prefix)
CSEG = r"(?:(?:%s )?%s (%s-(%s)?|\?-)|%s x1 %s)" % (ROUTE, FREQ, DATE, DATE, ROUTE, DATE)
X1_WITH_FREQ = re.compile(r", (?:%s )?%s x1 %s" % (ROUTE, FREQ, DATE))
ABX_RE = re.compile(r"^(?P<drug>[A-Z][A-Za-z0-9/]*)( (?P<route>%s))? (?P<freq>%s) (?P<segs>%s|%s(, (%s|%s))*)( \((?P<note>[^()]*)\))?$"
                    % (ROUTE, FREQ, OFF, SEG, SEG, CSEG))
CHANGE_NO_FREQ = re.compile(r"^(?P<drug>[A-Z][A-Za-z0-9/]*)( %s)? %s %s(, (%s )?(%s )?%s)*( \([^()]*\))?$" % (ROUTE, FREQ, SEG, ROUTE, FREQ, SEG))
DX_RE = re.compile(r"^(?P<dx>.+?) \((?P<date>\d{2}/\d{2}|prior|chronic|undated)\) \| (?P<facts>.+?) \| (?P<status>.+)$")
MICRO_RE = re.compile(r"^(\d{2}/\d{2}|prior)\b.+")
PEND_RE = re.compile(r"^(?P<item>.+?) \((?P<date>\d{2}/\d{2})(, d\d+)?\)( -> (?P<gate>.+))?$")
UPD_RE = re.compile(r"^(o/n: .+|\d{2}/\d{2}: .+|no change since \d{2}/\d{2} handout|new to service today)$")
FORBID = re.compile(r"\b(consider(ed|ing)?|recommend(s|ed|ation)?|suggest(s|ed)?|advis(e|ed|es)|should|may need|would benefit)\b", re.I)
OWNER = re.compile(r"(\b[A-Z][A-Za-z]{1,7}\b[^.;|]{0,20}\b(plan|rec|asks?|wants?|requests?|to)\b|\bper [A-Z]|\b[A-Z]{2,5} (recommend|suggest|advis)|\bplan\b)")
DASH = "—"


def segment_checks(ab, segs, today, w, errors, warns):
    """Stage 2 (Chris 10.12.2026): the order of an abx line's segments. A change segment (one with a prefix) that
    overlaps the segment before it, starts before it, follows a segment still running, or restates the same route and
    frequency the day the one before ends, is an ERROR; a change that only respells the frequency within its class
    (q8h -> TID) is a WARN; an undocumented start '?-' closes on the date of the change that follows it (datamodel) (a new form, so no carried line has it). The same faults between bare segments, and a bare segment that starts the day the one
    before ends ('same regimen continues: no new segment'), are a WARN only: carried lines may hold them today."""
    sp = segment_prefixes(segs) or []
    for r, f, _ in sp:
        fw = validator_warning(f) if f else None
        if fw: warns.append("%s: %s: %s" % (w, fw, ab))
    rec = parse_abx(ab, dt.date.fromisoformat(today))
    sg = rec["segments"]
    if len(sg) != len(sp):
        return
    for a, b in zip(sg, sg[1:]):
        fault = None
        if (b["change"] and not b["single"] and not a["single"] and a["route"] == b["route"] and a["freq"] != b["freq"]
                and freq_class(a["freq"] or "") and freq_class(a["freq"] or "") == freq_class(b["freq"] or "")):
            warns.append("%s: same-class respelling %s -> %s is not a regimen change (keep one spelling): %s" % (w, a["freq"], b["freq"], ab))
        if b["change"] and b["start"] is None and not b["single"]:
            errors.append("%s: a regimen change needs its start date ('?-' only as the first segment): %s" % (w, ab))
        if b["change"] and not b["single"] and b["start"] and b["start"] == b["end"]:
            errors.append("%s: a regimen change that ends the day it starts (write a single dose as 'x1 dd/mm'): %s" % (w, ab))
        if a["open"]:
            fault = "a segment follows one still running (close it on the change date)"
        elif a["start"] and b["start"] and b["start"] < a["start"]:
            fault = "segments out of order (a start before the previous start)"
        elif a["end"] and b["start"] and b["start"] < a["end"]:
            fault = "segments overlap"
        elif (not a["single"] and not b["single"] and a["end"] and b["start"] == a["end"]
              and (not b["change"] or (b["route"], b["freq"]) == (a["route"], a["freq"]))):
            fault = "same regimen continues: no new segment"   # bare, or a prefix that restates the same route and frequency
        if fault and b["change"]:
            errors.append("%s: %s: %s" % (w, fault, ab))
        elif fault:
            warns.append("%s: %s: %s" % (w, fault, ab))


def load_synth(path):
    spec = importlib.util.spec_from_file_location("synth", path)
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod


def windows(s, n=30):
    s = re.sub(r"\s+", " ", s.lower()).strip()
    return {s[i:i + n] for i in range(0, max(0, len(s) - n + 1))}


def check_forbidden(text, where, errors):
    for m in FORBID.finditer(text):
        before = text[max(0, m.start() - 45):m.start()]
        if not OWNER.search(before):
            errors.append("%s: unattributed '%s' in: %s" % (where, m.group(0), text))


def age_items(S, cens):
    """Chris, 30.11.2026: the age is the AS list's (census age, age_source 'AS list ...'). A one_liner whose age
    prefix differs from it is a run item (never an error): the synthesis author corrects the prefix."""
    from match import one_liner_age
    out = []
    for pid, e in (S or {}).items():
        c = cens.get(pid) or {}
        if not isinstance(e, dict) or not str(c.get("age_source") or "").startswith("AS list") or c.get("age") in (None, ""):
            continue
        ol_age = one_liner_age(e.get("one_liner") if isinstance(e.get("one_liner"), str) else "")
        if ol_age is not None and ol_age != int(c["age"]):
            out.append("[note] age: %s (%s, %s): one_liner says %d, the AS list says %s (%s); correct the one_liner age prefix"
                       % (c.get("name") or e.get("name") or pid, c.get("room") or "?", pid, ol_age, c["age"], c["age_source"]))
    return out


# The one-liner's shape (14.11.2026): the AMS Register app lays it out as WHO / NOW / BEFORE / IM, reading these
# segments. Preferred layout, checked as WARN only (never an error): segments separated by " ; ", in this order:
#   1. "<age><sex>, <background>, <background>"   e.g. "71M, DM2, CKD 3b, recurrent ESBL UTI"   (sex ? if unknown)
#   2. "prior adm <mm/yyyy>[ + <mm/yyyy>] <what for>"   only when there are earlier stays
#   3. "adm <dd/mm> <how / where> w/ <presentation>"   this admission ("adm ?" when the date is unknown)
#   4. "IM: <internal medicine picture>"              always last
ONE_AGE = re.compile(r"^\d{1,3}\s*(?:y|yo|yrs?|m|mo|w|wk|d)?\s*(?:[MF]\b|\?(?=[\s,;.)]|$))", re.I)
ONE_ADM = re.compile(r"^(?:re)?adm(?:itted)?\b", re.I)
ONE_PRIOR = re.compile(r"^prior\b", re.I)
ONE_EARLIER = re.compile(r"\b(?:prior|previous|prev)\s+(?:adm|admission|stay)", re.I)   # words only: dates are not stays
ONE_IM = re.compile(r"(?<![A-Za-z0-9])IM:")


def one_liner_segments(ol):
    out, depth, cur = [], 0, ""
    for ch in ol:
        depth = depth + 1 if ch == "(" else max(0, depth - 1) if ch == ")" else depth
        if ch == ";" and depth <= 0:
            out.append(cur.strip()); cur = ""; continue
        cur += ch
    out.append(cur.strip())
    return [x for x in out if x]


def one_liner_split_im(ol):
    """(before, im): split once at the first 'IM:' outside brackets; im is None when there is none."""
    depth = 0
    for i, ch in enumerate(ol):
        depth = depth + 1 if ch == "(" else max(0, depth - 1) if ch == ")" else depth
        if depth <= 0 and ONE_IM.match(ol, i):
            return ol[:i].rstrip(" ;,."), ol[i:]
    return ol, None


def one_liner_shape(ol, w, errors, warns):
    """WARN only, never an error (30.11.2026): the spec's 'comorbidities ; Presentation ; IM: Story' must keep passing.
    One WARN per patient at most, naming every point. Everything from the first 'IM:' on is the IM part, so
    'IM: a; b' and ', IM:' are fine."""
    before, im = one_liner_split_im(ol)
    if im is None:
        warns.append("%s: one_liner shape: no 'IM:' outside brackets: %s" % (w, ol))
        return
    segs = one_liner_segments(before)
    head, rest = (segs[0] if segs else ""), segs[1:]
    pts = []
    if not ONE_AGE.match(head):
        pts.append("start with age and sex, e.g. '71M, DM2, CKD 3b' (sex ? if unknown)")
    adm = [x for x in rest if ONE_ADM.match(x)]
    if len(adm) != 1:
        pts.append("one segment 'adm <dd/mm> <how / where> w/ <presentation>' ('adm ?' if unknown)")
    if any(ONE_EARLIER.search(x) for x in [head] + adm):
        pts.append("earlier stays in their own segment 'prior adm <mm/yyyy> <what for>'")
    odd = [x for x in rest if not (ONE_ADM.match(x) or ONE_PRIOR.match(x))]
    if odd:
        pts.append("segment neither 'prior adm ...' nor 'adm ...': " + " | ".join(odd))
    if pts:
        warns.append("%s: one_liner shape (advisory): %s: %s" % (w, "; ".join(pts), ol))


ONE_SHOT_PLACE = re.compile(r"\bER\b|intra.?op|\bRRT\b", re.I)


def short_course_warnings(mod, cens, today, list_date):
    """Chris 10.12.2026 (spec 6.2): a new patient's antimicrobial under 24 hours (datamodel.short_course) is written as
    its abx line and mentioned nowhere else. Advisory WARN lines only, never an error (free text matching is noisy:
    'once' also reads 'vomiting once'). New = listed_since today (census, match.py). (1) a hidden line whose drug, or
    its generic name, appears in the updates, the one_liner, id_plan or the WA lines; (2) a single 'x1' line from the ER, intra-op
    or at the RRT whose drug has a standing AS order today: probably the first of the course, check the line."""
    from datamodel import short_course, drug_canon, not_applied_drugs
    from common import DRUG_SHORT
    out, WA = [], getattr(mod, "WA", {}) or {}
    if (list_date or "")[:10] != today:
        return out   # no AS list of today: nothing is hidden, nothing to check
    for pid, e in (getattr(mod, "SYNTH", {}) or {}).items():
        c = cens.get(pid) or {}
        if not isinstance(e, dict) or c.get("listed_since") != today or c.get("as_unread"):
            continue
        st, na = c.get("as_standing") or [], not_applied_drugs(e)
        allas = list(st) + [o.get("drug") for o in c.get("as_orders") or [] if isinstance(o, dict)]
        lines = [ab for iss in e.get("issues") or [] if isinstance(iss, dict) for ab in iss.get("abx") or []] + list(e.get("abx_other") or [])
        text = " ".join(x for x in list(e.get("updates") or []) + [e.get("one_liner")] + list(e.get("id_plan") or [])
                        + list(WA.get(pid) or []) if isinstance(x, str))
        for ab in lines:
            m = ABX_RE.match(ab) if isinstance(ab, str) else None
            if not m:
                continue
            drug = m.group("drug")
            if short_course(ab, today, allas, today) and drug_canon(drug) not in na:
                names = [drug] + [k for k, v in DRUG_SHORT if v == drug]
                if any(re.search(r"(?<![A-Za-z])" + re.escape(n), text, re.I) for n in names):
                    out.append("[note] new patient mentions an antimicrobial under 24 hours: %s %s (\u00a76.2)" % (pid, drug))
            elif re.fullmatch(r"x1 ~?\d{2}/\d{2}", m.group("segs")) and drug_canon(drug) in {drug_canon(x) for x in st} \
                    and ONE_SHOT_PLACE.search(m.group("note") or ""):
                out.append("[note] new patient: %s %s reads as a single x1 (%s) but the AS list has a standing order of it today: "
                           "check the line (probably the first of the course)" % (pid, drug, m.group("note")))
    return out


def mixed_result_warnings(mod):
    """Chris 28.12.2026: 'BCx GNB, UCx yeast, both lactose neg' or 'RS ESBL, NS neg' reads as all negative on the cards,
    which print these texts as written. Advisory WARN: a positive and a negative result in one comma list of a
    micro_recap, update or WA line (parts between ';' and '|' are read apart)."""
    from coverage_gate import keys_in
    from vital import DESCRIPTOR
    neg = re.compile(r"\bneg(ative)?\b", re.I)
    out = []
    for pid, e in (getattr(mod, "SYNTH", {}) or {}).items():
        e = e if isinstance(e, dict) else {}
        for x in [e.get("micro_recap"), *(e.get("updates") or []), *((getattr(mod, "WA", {}) or {}).get(pid) or [])]:
            for cl in re.split(r"[;|]", x) if isinstance(x, str) else []:
                parts = DESCRIPTOR.sub(lambda m: m.group(0) if " " in m.group(0) else " ", cl).split(",")
                pos = [p for p in parts if not neg.search(p) and (re.search(r"\b(pos|grew)\b", p) or any(k.startswith("org:") or k in ("gnb", "gpc", "yeast") for k in keys_in(p)))]
                if pos and any(neg.search(p) for p in parts):
                    out.append("[note] mixed result: %s: a positive and a negative result in one comma list can read as all negative; "
                               "separate them with ' | ' or ';', the positive first: %s" % (pid, cl.strip()))
    return out


def wa_issue_order_warnings(mod):
    """PR 68, third review (Chris 14.12.2026): the WhatsApp Handout maps each numbered issue line to a synth issue by
    the writer's {iK} tag only (wa_align.plan). Advisory WARN lines, never an error, never a change to the render:
    (1) a numbered card with courses that the tags do not map (the card prints the single 'All abx:' line); (2) a tag
    on a line that is not a numbered issue line; (3) a cheap cross-check: a tagged line that shares no word with its
    issue's dx name or drug stems (check the tag)."""
    import wa_align
    out = []
    for pid, lines in (getattr(mod, "WA", {}) or {}).items():
        e = (getattr(mod, "SYNTH", {}) or {}).get(pid)
        if not isinstance(e, dict) or not isinstance(lines, list):
            continue
        issues = [i for i in e.get("issues") or [] if isinstance(i, dict)]
        for x in lines:
            if isinstance(x, str) and wa_align.malformed(x):
                out.append("[note] WA issue tags: %s: malformed tag (the WhatsApp Handout stops on it): %s" % (pid, x))
            elif isinstance(x, str) and wa_align.tags(x) and not wa_align.ISSUE.match(wa_align.strip_tags(x)):
                out.append("[note] WA issue tags: %s: tag on a line that is not a numbered issue line: %s" % (pid, x))
        texts = wa_align.numbered_texts(lines)
        courses = any(i.get("abx") for i in issues) or bool(e.get("abx_other"))
        if not texts or not courses:
            continue
        mapping, label, why = wa_align.plan(issues, bool(e.get("abx_other")), texts)
        if why:
            out.append("[note] WA issue tags: %s: %s; the WhatsApp Handout prints the single '%s' line (end each "
                       "numbered issue line with {iK}, K its synth issue)" % (pid, why, label.strip()))
        for j, k in enumerate(mapping or []):
            if not wa_align.shares_word(issues[k], texts[j]):
                out.append("[note] WA issue tags: %s: line %d is tagged i%d but shares no word with that issue's dx or "
                           "drugs (check the tag): %s" % (pid, j + 1, k + 1, texts[j]))
    return out


def validate(mod, census, today):
    errors, warns = [], []
    S = getattr(mod, "SYNTH", None)
    if not isinstance(S, dict):
        return ["SYNTH missing or not a dict"], warns
    cens = {p["pid"]: p for p in census["patients"]}
    for pid in cens:
        if pid not in S:
            errors.append("missing entry for %s (%s %s)" % (pid, cens[pid]["room"], cens[pid]["name"]))
    for pid in S:
        if pid not in cens:
            errors.append("entry %s is not on today's census: remove it" % pid)
    for pid, e in S.items():
        w = "%s" % pid
        if not isinstance(e, dict):
            errors.append(w + ": entry not a dict"); continue
        for k in ("name", "one_liner", "updates", "issues", "abx_other", "micro", "vitals", "pendings", "log_im", "log_id", "id_plan"):  # OVERLAY_9
            if k not in e:
                errors.append("%s: missing key %s" % (w, k))
        if errors and any(x.startswith(w + ": missing key") for x in errors):
            continue
        if pid in cens and e["name"] != cens[pid]["name"]:
            errors.append("%s: name '%s' differs from census name '%s'" % (w, e["name"], cens[pid]["name"]))
        if "non_id" in e:
            errors.append(w + ": non_id key is not allowed (non-ID lives in the one_liner)")
        ol = e["one_liner"]
        if not isinstance(ol, str) or "IM:" not in ol:
            errors.append(w + ": one_liner must be a string containing 'IM:'")
        else:
            check_forbidden(ol, w + " one_liner", errors)
            if len(ol) > 400: warns.append("%s: one_liner %d chars, long" % (w, len(ol)))
            one_liner_shape(ol, w, errors, warns)
            # three-way date separation (02.11.2026): an issue dated before this admission's DOA is an earlier
            # stay; it belongs in the one_liner / log_id (register: last hospitalization, Abx history), not in issues
            doa = (cens[pid].get("as_admission") or "") and "%s/%s" % (cens[pid]["as_admission"][8:10], cens[pid]["as_admission"][5:7])
            doa = doa or current_doa(ol, today)
            for iss in (e.get("issues") or []) if doa else []:
                mm = re.search(r"\((\d{1,2}/\d{1,2})\)\s*(?:\||$)", (iss or {}).get("dx", "") if isinstance(iss, dict) else "")
                ends = [re.search(r"\d{1,2}/\d{1,2}-~?(\d{1,2}/\d{1,2})\b", l) for l in iss.get("abx") or []]
                if mm and before_doa(mm.group(1), doa, today) and ends and all(x and before_doa(x.group(1), doa, today) for x in ends):
                    errors.append("%s: issue dated %s is before this admission (DOA %s): an earlier stay goes in the one_liner/log_id, not issues: %s"
                                  % (w, mm.group(1), doa, iss["dx"][:80]))
        if not isinstance(e["updates"], list) or not e["updates"]:
            errors.append(w + ": updates must be a non-empty list")
        else:
            for u in e["updates"]:
                if not UPD_RE.match(u): errors.append("%s: update grammar: %s" % (w, u))
                check_forbidden(u, w + " update", errors)
        drugs_seen = {}
        all_abx = []
        for i, iss in enumerate(e["issues"]):
            if not isinstance(iss, dict) or "dx" not in iss or "abx" not in iss:
                errors.append("%s: issue %d must be {dx, abx}" % (w, i + 1)); continue
            if not DX_RE.match(iss["dx"]):
                errors.append("%s: issue grammar '<dx> (<dd/mm|prior|chronic|undated>) | <facts or -> | <status>': %s" % (w, iss["dx"]))
            check_forbidden(iss["dx"], w + " issue", errors)
            if re.search(r"\d{2}/\d{2}-", iss["dx"]):
                errors.append("%s: drug window restated inside issue line: %s" % (w, iss["dx"]))
            for ab in iss["abx"]:
                all_abx.append(("issue%d" % (i + 1), ab))
        for ab in e["abx_other"]:
            all_abx.append(("abx_other", ab))
            warns.append("%s: unlinked antimicrobial in abx_other: %s" % (w, ab))
        for blk, ab in all_abx:
            m = ABX_RE.match(ab)
            if not m:
                if X1_WITH_FREQ.search(ab):
                    errors.append("%s: a single dose takes no frequency prefix (write 'x1 dd/mm', or '<route> x1 dd/mm'): %s" % (w, ab)); continue
                if CHANGE_NO_FREQ.match(ab):
                    errors.append("%s: a regimen change restates the frequency ('<route> <freq> <dates>', e.g. 'PO BID 04/12-'): %s" % (w, ab)); continue
                errors.append("%s: abx grammar '<Drug> [route] <freq> <seg>[, [route] <freq> <seg>] [(note)]': %s" % (w, ab)); continue
            d = m.group("drug")
            if d in drugs_seen:
                errors.append("%s: %s appears twice (%s and %s); every antimicrobial appears exactly once" % (w, d, drugs_seen[d], blk))
            drugs_seen[d] = blk
            if "~" in m.group("segs"): warns.append("%s: approximate AS-list start: %s" % (w, ab))
            if "?" in m.group("segs") or m.group("freq") == "?": warns.append("%s: undocumented freq/start: %s" % (w, ab))
            fw = validator_warning(m.group("freq"))   # stage 1: accepted, but not the canonical spelling
            if fw: warns.append("%s: %s: %s" % (w, fw, ab))
            if m.group("segs") == "?-" and OFF_NOTE.search(m.group("note") or "") and drug_canon(d) not in {
                    drug_canon(x) for x in (cens.get(pid) or {}).get("as_standing") or []}:
                errors.append("%s: the note says the drug is off but '?-' prints as running: write '?-dd/mm' (stopped, start "
                              "not known) or 'OFF' (never started, or no date): %s" % (w, ab))
            if m.group("segs") == OFF and drug_canon(d) in {drug_canon(x) for x in (cens.get(pid) or {}).get("as_standing") or []}:
                errors.append("%s: OFF, but %s is standing on today's AS list, so it runs: %s" % (w, d, ab))
            segment_checks(ab, m.group("segs"), today, w, errors, warns)
            for seg in dates_only(m.group("segs")).split(", "):
                mm = re.match(r"^(?:x1 |\?-)?~?(\d{2}/\d{2})(?:-~?(\d{2}/\d{2})?)?$", seg)
                # year boundary (08.12.2026): the end is read against its own start, so 20/12-03/01 crosses the new
                # year; only an end that cannot be a new year crossing (10/12-05/12) is an error. Review 10.12.2026:
                # a date the renders cannot read (29/02 in a year without it, 31/04) is an error too, never a course
                # read as running
                if not mm:
                    continue
                s0 = seg_start(mm.group(1), dt.date.fromisoformat(today))
                if s0 is None:
                    errors.append("%s: segment date %s is not a date (29/02 in a year without it?): %s" % (w, mm.group(1), ab))
                elif mm.group(2) and seg_end(mm.group(2), s0) is None:
                    if seg_reversed(mm.group(1), mm.group(2)):
                        errors.append("%s: segment ends before it starts: %s" % (w, ab))
                    else:
                        errors.append("%s: segment end %s is not a date (29/02 in a year without it?): %s" % (w, mm.group(2), ab))
        for mi in e["micro"]:
            if not MICRO_RE.match(mi): errors.append("%s: micro grammar '<dd/mm|prior> <specimen> <result>': %s" % (w, mi))
            check_forbidden(mi, w + " micro", errors)
        for pe in e["pendings"]:
            if not PEND_RE.match(pe): errors.append("%s: pending grammar '<item> (<dd/mm>[, d<n>]) -> <gate>': %s" % (w, pe))
            check_forbidden(pe, w + " pending", errors)
        for v in e["vitals"]:
            check_forbidden(v, w + " vitals", errors)
        # Chris, 14.09.2026: vitals[0] is the status line (fever state | pressors | O2), always.
        if not e["vitals"] or not status_line_ok(e["vitals"][0]):
            errors.append("%s: vitals[0] must be the status line '<afebrile since dd/mm or Tmax> | <no pressors / norad since dd/mm> | <RA / O2 / intubated + settings>': %r"
                          % (w, e["vitals"][0] if e["vitals"] else None))
        for v in e["vitals"][1:]:
            if ROUTINE_LAB.search(v) and not IMAGING.search(v) and not v.startswith("!"):
                warns.append("%s: routine lab dropped from the handout (prefix '!' if it made the diagnosis): %s" % (w, v))
        # one fact, one place: 30-char repeats across blocks (updates and logs exempt)
        blocks = {"one_liner": [ol if isinstance(ol, str) else ""], "issues": [i["dx"] for i in e["issues"] if isinstance(i, dict) and "dx" in i],
                  "abx": [ab for _, ab in all_abx], "micro": list(e["micro"]), "vitals": list(e["vitals"]), "pendings": list(e["pendings"])}
        win = {k: set().union(*[windows(s) for s in v]) if v else set() for k, v in blocks.items()}
        keys = list(win)
        for x in range(len(keys)):
            for y in range(x + 1, len(keys)):
                rep = win[keys[x]] & win[keys[y]]
                if rep:
                    errors.append("%s: same fact in %s and %s: '...%s...'" % (w, keys[x], keys[y], sorted(rep)[0]))
        alltext = json.dumps(e, ensure_ascii=False)
        if DASH in alltext or "–" in alltext:
            errors.append(w + ": em/en dash present; use comma, colon, parentheses or a new sentence")
        for _s in _strings({k: v for k, v in e.items() if k != "name"}):  # OVERLAY_6 4a: frequencies only
            for _d in find_doses(_s):
                errors.append("%s: dose '%s' in: %s (frequencies only, never a dose)" % (w, _d, _s[:100]))
        size = sum(len(s) for s in [ol] + e["updates"] + [i.get("dx", "") for i in e["issues"] if isinstance(i, dict)] +
                   [ab for _, ab in all_abx] + e["micro"] + e["vitals"] + e["pendings"])
        if size > 1400: warns.append("%s: rendered block about %d chars, written in prose? rewrite tighter" % (w, size))
    warns += age_items(S, cens)   # 30.11.2026: run items (build writes them to out/run_items_build.txt)
    import idp9; idp9.validate_extra(S, cens, today, errors, warns, windows)  # OVERLAY_9 AD3-AD5
    # 28.09.2026 extensions: conflicts, not_applied, im_detail (UC), SIGNED_OFF.
    for pid, e in S.items():
        if not isinstance(e, dict):
            continue
        c = cens.get(pid, {})
        mr = e.get("micro_recap")
        if mr is not None and not isinstance(mr, str):
            errors.append("%s: micro_recap must be one string" % pid); mr = ""
        mr = (mr or "").strip()
        if e.get("micro") and not mr:
            errors.append("%s: micro_recap missing; write one abbreviated line (e.g. 'UCx 27/09 E. coli ESBL, S Erta/Mero; BCx 27/09 neg; RS ESBL+')" % pid)
        if mr and not e.get("micro"):
            errors.append("%s: micro_recap present but micro list empty" % pid)
        if len(mr) > 160 or "\n" in mr:
            errors.append("%s: micro_recap must be one line <= 160 chars (%d)" % (pid, len(mr)))
        if mr:
            check_forbidden(mr, pid + " micro_recap", errors)
        # BF 19.11.2026: steroids use the abx grammar; each device carries a date, 'chronic' or '?'
        for k in ("steroids", "devices"):
            if k in e and not (isinstance(e[k], list) and all(isinstance(x, str) for x in e[k])):
                errors.append("%s: %s must be a list of strings" % (pid, k))
        for x in e.get("steroids") or []:
            if isinstance(x, str) and not ABX_RE.match(x):
                errors.append("%s: steroid grammar '<Drug> [route] <freq> <seg> [(note)]', e.g. 'Methylpred IV OD 17/11- (COPD)': %s" % (pid, x))
        for x in e.get("devices") or []:
            if isinstance(x, str) and not re.search(r"\b\d\d/\d\d\b|\bchronic\b|\?", x):
                errors.append("%s: device needs an insertion date dd/mm, 'chronic' or '?', e.g. 'CVC R IJ 18/11': %s" % (pid, x))
        for k in ("conflicts", "im_detail", "updates_nonid"):
            if k in e and not (isinstance(e[k], list) and all(isinstance(x, str) for x in e[k])):
                errors.append("%s: %s must be a list of strings" % (pid, k))
        for x in (e.get("conflicts") or []) + (e.get("im_detail") or []) + (e.get("updates_nonid") or []):
            if isinstance(x, str):
                check_forbidden(x, pid + " conflicts/im_detail", errors)
        na = e.get("not_applied", {})
        if not isinstance(na, dict):
            errors.append("%s: not_applied must be {drug: reason}" % pid); na = {}
        drugs = set()
        for ab in [a for i in e.get("issues", []) if isinstance(i, dict) for a in i.get("abx", [])] + list(e.get("abx_other", [])):
            m = ABX_RE.match(ab)
            if m:
                drugs.add(m.group("drug"))
        for d in na:
            if d not in drugs:
                errors.append("%s: not_applied names %s, which has no drug line" % (pid, d))
        if any(t.startswith("uc") for t in c.get("tags", [])) and not e.get("im_detail"):
            errors.append("%s: UC patient (%s) needs im_detail, the fuller internal medicine picture" % (pid, c.get("name")))
    SO = getattr(mod, "SIGNED_OFF", {})
    for o in census.get("cs_id_offlist", []):
        if not isinstance(SO.get(o["pid"]), str) or not SO.get(o["pid"]).strip():
            errors.append("SIGNED_OFF needs a one-liner for %s (%s %s): off the ID list (ID consulted in a handoff, AS-list standing therapy, or signed off: the final ID plan only)" % (o["pid"], o["room"], o["name"]))
    for _pid, _s in (SO or {}).items():  # OVERLAY_6 4a
        for _d in find_doses(_s if isinstance(_s, str) else ""):
            errors.append("SIGNED_OFF %s: dose '%s' (frequencies only, never a dose)" % (_pid, _d))
    for f in getattr(mod, "FLAGS_EXTRA", []):
        if DASH in f: errors.append("FLAGS_EXTRA: em dash")
    for o in getattr(mod, "OBSERVATIONS", []):
        if not isinstance(o, dict) or set(o) < {"date", "text", "mine"}: errors.append("OBSERVATIONS entries need date, text, mine")
    warns += short_course_warnings(mod, cens, today, __import__("datamodel").as_list_date(census))   # 10.12.2026: advisory, never an error
    warns += mixed_result_warnings(mod)   # 28.12.2026: advisory, never an error
    warns += wa_issue_order_warnings(mod)   # PR 68 review (14.12.2026): advisory, never an error
    return errors, warns


def main():
    if len(sys.argv) < 4 or sys.argv[1] in ("-h", "--help"):  # OVERLAY_6 4g
        print(__doc__); return 2
    mod = load_synth(sys.argv[1]); census = jload(sys.argv[2]); today = sys.argv[3]
    errors, warns = validate(mod, census, today)
    if len(sys.argv) > 4 and os.path.exists(sys.argv[4]):  # OVERLAY_6 4f
        _st = jload(sys.argv[4]).get("patients", {})
        for _pid, _e in getattr(mod, "SYNTH", {}).items():
            _pv = (_st.get(_pid) or {}).get("synth") or {}
            for _k in ("not_applied", "conflicts"):
                if _e.get(_k) and _e.get(_k) == _pv.get(_k):
                    warns.append("%s: %s carried verbatim from yesterday; keep it only if a source restated it today" % (_pid, _k))
    try:   # Chris 13.12.2026: historical, unverified cultures: never in a culture row field (error); tag kept (warning)
        _ch = __import__("cultures_hist")
        errors += _ch.structured_errors(mod)
        warns += _ch.tag_warnings(mod, sys.argv[2])
    except Exception as e:   # a broken check is visible: it stops the build rather than passing silently
        errors.append("historical culture checks not run (cultures_hist: %s: %s)" % (e.__class__.__name__, str(e)[:120]))
    for x in warns: print("WARN", x)
    for x in errors: print("ERROR", x)
    print("validate: %d errors, %d warnings" % (len(errors), len(warns)))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
