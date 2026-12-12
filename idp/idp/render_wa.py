#!/usr/bin/env python3
"""Render the WhatsApp handoff: bite-sized, fellow to fellow, ID content only.

Usage: render_wa.py <synth.py> <census.json> <state_matched.json|MISSING> <today ISO> <outdir> [--alerts-only <file>]
Writes outdir/whatsapp.txt, outdir/wa_dropped.txt, outdir/wa_diff.txt, outdir/cards_rendered.json and
outdir/culture_alerts.txt (07.12.2026). --alerts-only (post): only the culture alerts, to <file>, nothing else.

Compact format (set by Chris, 14.09.2026, "at least half the size"): the recap is the
handout's short form. Per patient: room + name, ID one-liner, then ONE line per issue
"n. dx (date); drug segs; drug segs. status", pending item names only. No Findings
line, no Labs line, no Micro line, no D-day counters, no drug notes, no gates: all of
that is on the handout. Inherit, do not rewrite: same text as yesterday unless the
synth entry changed. whatsapp.txt is this compact form; the verbose form is gone.

Content rules (set by Chris, 08.09.2026):
- ID only: diagnosis, findings, treatments (with switch arrows and start/stop dates), rationale, pendings.
- No dose, no frequency. Route printed only when it is not the default IV.
  Stage 2 of the dose and frequency design (Chris 10.12.2026): a drug whose line records a regimen change (a segment
  with its own route and frequency) prints its frequencies, and the course D plus the regimen D when the frequency
  class changed: 'Bactrim PO TIW 01/10-15/11, TID 15/11- D67 (TID D22)'. Every other drug renders as before, byte
  for byte. Doses stay out (stage 3).
- No length cap: a complex case is allowed to run long.
- No commentary about the run, the sources, the toolkit or what should be edited.
- Inherit, do not rewrite: the block is a pure function of the synth entry, so an
  unchanged entry renders byte-identical to yesterday. wa_diff.txt lists every line
  that moved, so any change that is not backed by a source change is visible.
"""
import sys, os, re, difflib, datetime as dt
sys.path.insert(0, os.path.dirname(__file__))
from common import WARD_ORDER, jload, jdump, iso_from_ddmm
from segdates import seg_start, seg_end  # year boundary (08.12.2026)
from validate_synth import load_synth, ABX_RE, DX_RE, PEND_RE
from datamodel import dates_only, has_change  # stage 2 (Chris 10.12.2026): segments with a regimen change
from render import changed_days  # noqa: E402  course D and regimen D of a changed line (datamodel.parse_abx)
import idp9  # OVERLAY_9
import cards  # 29.11.2026: the "!!" lines of a card
from datamodel import hide_short_courses, as_list_date  # Chris 10.12.2026: antimicrobials under 24 hours left out of the Recap

# Vitals/imaging lines worth carrying into an ID handoff. Anything else is dropped
# to wa_dropped.txt rather than deleted silently.
ID_KEEP = re.compile(
    r"tmax|febrile|fever|afebrile|temp\b|wbc|anc\b|neutroph|crp|procal|lactate|"
    r"trough|peak|level|galactomannan|antigen|toxin|pcr|cx\b|culture|screen|"
    r"consolidat|infiltrat|cavit|abscess|empyema|effusion|collection|pneumon|"
    r"pyelo|cholecyst|cholangit|drain|nodul|ground glass|gg[ o]|hydropneumo|"
    r"stranding|thicken|candida|mrsa|esbl|ampc|cre\b|colonis", re.I)


def dmy(iso):
    return "%s/%s" % (iso[8:10], iso[5:7]) if iso else None


def _iso(d):
    return d.isoformat() if d else None


def seg_bounds(segs, today):
    """(first start ISO, last stop ISO or None) for a segment list; None start if unparseable. Year boundary
    (08.12.2026): each start against today (seg_start), each end against its own start (seg_end)."""
    ref = dt.date.fromisoformat(today)
    first, last, open_end = None, None, False
    for seg in segs.split(", "):
        m = re.match(r"^~?(\d{2}/\d{2})-~?(\d{2}/\d{2})?$", seg.strip())
        if m:
            s0 = seg_start(m.group(1), ref)
            a = _iso(s0)
            b = _iso(seg_end(m.group(2), s0)) if m.group(2) else None
        else:
            m2 = re.match(r"^x1 ~?(\d{2}/\d{2})$", seg.strip())
            if not m2:
                continue
            a = b = _iso(seg_start(m2.group(1), ref))
        if a and (first is None or a < first):
            first = a
        if b is None:
            open_end = True
        elif last is None or b > last:
            last = b
    return first, (None if open_end else last)


def days(segs, today):
    ref = dt.date.fromisoformat(today); total = 0
    for seg in segs.split(", "):
        m = re.match(r"^~?(\d{2}/\d{2})-~?(\d{2}/\d{2})?$", seg.strip())
        if m:
            a = seg_start(m.group(1), ref)   # year boundary (08.12.2026): the end against its own start
            b = seg_end(m.group(2), a) if m.group(2) else ref
            if not a or not b:
                return None
            total += max(0, (b - a).days)  # today - start (started today = D0), as the app counts; a start after today adds 0
        elif seg.strip().startswith("x1 "):
            total += 0  # a single dose adds no day
        else:
            return None
    return total


def drug_text(ab, today):
    """'Mero IV q8h 06/09- (note)' -> ('Mero 06/09- D3 (note)', first_start, last_stop)."""
    m = ABX_RE.match(ab)
    if not m:
        return ab, None, None
    route = m.group("route") or ""
    head = m.group("drug") + ("" if route in ("", "IV") else " " + route)
    segs = m.group("segs")
    if has_change(segs):
        head += " " + m.group("freq")
        cd = changed_days(ab, today)
        tail = "" if cd is None else " D%d%s" % cd
    else:
        d = days(segs, today)
        tail = " D%d" % d if d is not None else ""
    txt = "%s %s%s" % (head, segs, tail)
    if m.group("note"):
        txt += " (%s)" % m.group("note")
    a, b = seg_bounds(dates_only(segs), today)
    return txt, a, b


def rx_line(abx, today):
    """Drugs in start-date order, separated by '; '.

    An earlier version chained non-overlapping drugs with '>' to show switches. It was
    wrong: two unrelated agents that merely fail to overlap (an aminoglycoside stopping
    the day a nitroimidazole starts) rendered as a switch that never happened. Sequence
    is already visible from the dates; the real switches are stated in the Why line,
    where they are written deliberately rather than inferred.
    """
    parsed = []
    for ab in abx:
        txt, a, _b = drug_text(ab, today)
        parsed.append((a or "9999", txt))
    parsed.sort()
    return "; ".join(t for _a, t in parsed)


def pend_text(pe, today):
    m = PEND_RE.match(pe)
    if not m:
        return pe
    iso = iso_from_ddmm(m.group("date"), int(today[:4]))
    age = (dt.date.fromisoformat(today) - dt.date.fromisoformat(iso)).days if iso else None
    tail = " -> " + m.group("gate") if m.group("gate") else ""
    stamp = "%s, d%d" % (m.group("date"), age) if age is not None and age > 3 else m.group("date")
    return "%s (%s)%s" % (m.group("item"), stamp, tail)


def covered(micro, said):
    """True when the issue text above already carries this micro result.

    Word overlap, not substring: the issue prose says the same thing in its own words
    ('CMV PCR borderline positive at Ct 34 on 18/08' vs '18/08 CMV PCR borderline
    positive, Ct 34'). Threshold is deliberately high so nothing unique is dropped.
    """
    w = [x for x in re.findall(r"[a-z0-9]{3,}", micro.lower()) if x not in ("the", "and", "for", "with", "prior")]
    if len(w) < 4:
        return False
    return sum(1 for x in w if x in said) / len(w) >= 0.85


def id_line(one_liner):
    """Keep the identity and the ID-relevant background; drop the internal-medicine course."""
    s = one_liner
    for cut in ("; IM:", ", IM:", "; FM:", " IM:"):
        i = s.find(cut)
        if i > 0:
            s = s[:i]
    return s.rstrip(" ;.,") + "."


def rx_short(abx, today):
    """Drugs in start-date order, 'Drug [route] segs' only, no day counter and no note. A line with a regimen change
    (stage 2) prints 'Drug [route] <freq> segs' with each change's frequency, plus 'D<course> (<freq> D<regimen>)'
    when the frequency class changed."""
    parsed = []
    for ab in abx:
        m = ABX_RE.match(ab)
        if not m:
            parsed.append(("9999", ab)); continue
        route = m.group("route") or ""
        head = m.group("drug") + ("" if route in ("", "IV") else " " + route)
        segs = m.group("segs")
        a, _b = seg_bounds(dates_only(segs), today)
        if has_change(segs):          # stage 2: the regimen changed, so the frequencies and the day counts print
            cd = changed_days(ab, today)
            tail = " D%d%s" % cd if cd and cd[1] else ""
            parsed.append((a or "9999", "%s %s %s%s" % (head, m.group("freq"), segs, tail)))
            continue
        parsed.append((a or "9999", "%s %s" % (head, segs)))
    parsed.sort()
    return "; ".join(t for _a, t in parsed)


def pend_short(pe):
    m = PEND_RE.match(pe)
    return m.group("item") if m else pe


CRIT_RE = re.compile(r"^(ICU|CSU|CCU|NICU|PICU)", re.I)
PRESS_RE = re.compile(r"pressor|levo|norepi|noradr|\bNE\b|dobut|inotrop|vasopress|adrenal|dopamin|milrin|vasopressin", re.I)


def status_ward(c, s):
    """Outside ICU/CSU/CCU the recap Status line drops the pressor clause (Chris, 29.09.2026)."""
    if CRIT_RE.match(c.get("room") or "") or "ICU" in (c.get("group") or ""):
        return s
    parts = [x.strip() for x in s.split("|")]
    keep = [x for x in parts if not PRESS_RE.search(x)]
    return " | ".join(keep) if keep else s


def block(c, e, today, dropped, flag_lines=None):
    """Compact block, 14.09.2026 onwards. flag_lines: the card's "!!" lines from cards.card_set (29.11.2026);
    None prints the clinical ones only."""
    L = []
    head = "%s %s" % (c["room"], c["name"])
    if "re-cs" in c.get("tags", []):  # OVERLAY_6 4l
        head += " (re-cs)"
    elif c.get("new") or "new" in c.get("tags", []):
        head += " (new)"
    if any(t.startswith("uc") for t in c.get("tags", [])):
        head += " (UC)"
    head += " [%s]" % (c.get("fellow") or c.get("ams_fellow") or "?")
    L.append(head)
    L.append(id_line(e["one_liner"]))
    if e.get("updates"):
        L.append("Update (ID): " + "; ".join(e["updates"]))
    if e.get("updates_nonid"):
        L.append("Update (other): " + "; ".join(e["updates_nonid"]))
    if e.get("im_detail"):
        L.append("IM: " + "; ".join(e["im_detail"]))
    for i, iss in enumerate(e["issues"], 1):
        m = DX_RE.match(iss["dx"])
        rx = ("; " + rx_short(iss["abx"], today)) if iss["abx"] else ""
        if m:
            L.append(("%d. %s (%s)%s. %s" % (i, m.group("dx"), m.group("date"), rx, m.group("status"))) if m.group("status").strip() != "-" else "%d. %s (%s)%s" % (i, m.group("dx"), m.group("date"), rx))  # OVERLAY_9
        else:
            L.append("%d. %s%s" % (i, iss["dx"], rx))
    if e["abx_other"]:
        L.append("Rx (unlinked): " + rx_short(e["abx_other"], today))
    if e.get("micro_recap"):
        L.append("Micro: " + e["micro_recap"])
    if e["vitals"]:
        L.append("Status: " + status_ward(c, e["vitals"][0]))
    # BF 19.11.2026: fixed-label lines the AMS app reads; always printed, "none documented" when empty
    L.append("Steroids: " + ("; ".join(e.get("steroids") or []) or "none documented"))
    L.append("Lines: " + ("; ".join(e.get("devices") or []) or "none documented"))
    if e["pendings"]:
        L.append("Pending: " + "; ".join(pend_short(p) for p in e["pendings"]))
    L.append(idp9.plan_line(e))  # OVERLAY_9 AD3
    # Under our care (UC) the recs are ours to apply: cards.py leaves out the "rec not applied" line (Chris, 30.11.2026).
    L += cards.clinical_flags(e, c) if flag_lines is None else flag_lines  # not applied, conflicts (no culture line, 07.12.2026)
    for v in e["vitals"][1:] + e["micro"]:
        dropped.append("%s %s: [handout only] %s" % (c["room"], c["name"], v))
    return L


def block_verbose(c, e, today, dropped):
    """The pre-14.09 verbose block, kept for reference and diffing old state."""
    L = []
    head = "%s %s" % (c["room"], c["name"])
    if "re-cs" in c.get("tags", []):  # OVERLAY_6 4l
        head += " (re-cs)"
    elif c.get("new") or "new" in c.get("tags", []):
        head += " (new)"
    if "uc" in c.get("tags", []):
        head += " (UC)"
    L.append(head)
    L.append(id_line(e["one_liner"]))
    for i, iss in enumerate(e["issues"], 1):
        m = DX_RE.match(iss["dx"])
        if m:
            L.append("%d. %s (%s)" % (i, m.group("dx"), m.group("date")))
            L.append("   Findings: " + m.group("facts"))
            if iss["abx"]:
                L.append("   Rx: " + rx_line(iss["abx"], today))
            L.append("   Why: " + m.group("status"))
        else:
            L.append("%d. %s" % (i, iss["dx"]))
            if iss["abx"]:
                L.append("   Rx: " + rx_line(iss["abx"], today))
    if e["abx_other"]:
        L.append("Rx (unlinked): " + rx_line(e["abx_other"], today))
    # A micro result already spelled out inside an issue's Findings is not repeated here.
    said = " ".join(L).lower()
    micro = [m for m in e["micro"] if not covered(m, said)]
    for m in e["micro"]:
        if m not in micro:
            dropped.append("%s %s: [micro, already in an issue] %s" % (c["room"], c["name"], m))
    if micro:
        L.append("Micro: " + "; ".join(micro))
    keep = [v for v in e["vitals"] if ID_KEEP.search(v)]
    for v in e["vitals"]:
        if v not in keep:
            dropped.append("%s %s: %s" % (c["room"], c["name"], v))
    if keep:
        L.append("Labs: " + "; ".join(keep))
    if e["pendings"]:
        L.append("Pending: " + "; ".join(pend_text(p, today) for p in e["pendings"]))
    return L


def card_inputs(synth_p, census_p, state_p, today, out, id_dir=None):
    """(census, prev, pooled, cs, alerts text): the ID-list census, yesterday's synth, today's pooled entries and
    cards.card_set with the culture alerts (from out/missing_cultures.txt, the synth pendings and the culture run
    items of out). id_dir: where the ID list is read (default out; it also gets idp9's idlist_order.txt)."""
    S = load_synth(synth_p).SYNTH
    census = idp9.apply_id_list(jload(census_p), id_dir or out, keep_offlist=True)  # OVERLAY_9 AD1
    prev = {}
    if state_p.upper() != "MISSING" and os.path.exists(state_p):
        for pid, rec in (jload(state_p).get("patients") or {}).items():
            # A patient first seen today has only the placeholder keys, nothing to inherit.
            if (rec.get("synth") or {}).get("one_liner"):
                prev[pid] = rec["synth"]
    # 29.11.2026: the "!!" lines of every card, computed once; tools/wa_handout.py reuses out/cards_rendered.json.
    # 07.12.2026: the culture alerts go to out/culture_alerts.txt (every one, no cap), never on a card
    pooled = {c["pid"]: idp9.pooled_entry(S[c["pid"]], prev.get(c["pid"]), today) for c in census["patients"]}
    try:
        items = cards.culture_run_items(out)
    except Exception as e:   # a bad run item file never stops build: no run item alerts, a WARN
        print("WARN culture run items not read (%s: %s): no run item lines in out/culture_alerts.txt" % (e.__class__.__name__, str(e)[:120]))
        items = []
    cs = cards.card_set(census["patients"], pooled.get, today, os.path.join(out, "missing_cultures.txt"), items)
    al = cs["alerts"]
    return census, prev, pooled, cs, "\n".join(al) + ("\n" if al else "")


def alerts_only(synth_p, census_p, state_p, today, out, dest):
    """post (07.12.2026): the culture alerts alone, rebuilt from the same inputs as build, written to dest; no other
    file is touched (the ID list is read from a copy, so idp9 writes its order file there)."""
    import shutil, tempfile
    tmp = tempfile.mkdtemp()
    try:
        src = os.path.join(out, idp9.ID_LIST_FILE)
        if os.path.exists(src):
            shutil.copy(src, os.path.join(tmp, idp9.ID_LIST_FILE))
        _, _, _, cs, al_text = card_inputs(synth_p, census_p, state_p, today, out, id_dir=tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    open(dest, "w", encoding="utf-8").write(al_text)
    print("CULTURE ALERTS OK: %d line(s) -> %s" % (len(cs["alerts"]), dest))


def main():
    if "--alerts-only" in sys.argv:
        i = sys.argv.index("--alerts-only")
        return alerts_only(*sys.argv[1:6], sys.argv[i + 1])
    synth_p, census_p, state_p, today, out = sys.argv[1:6]
    census, prev, pooled, cs, al_text = card_inputs(synth_p, census_p, state_p, today, out)
    dropped, diffs, out_lines = [], [], []
    cs["date"] = today
    al = cs["alerts"]
    jdump(cs, os.path.join(out, "cards_rendered.json"))
    open(os.path.join(out, "culture_alerts.txt"), "w", encoding="utf-8").write(al_text)
    stamp = "%s.%s.%s" % (today[8:10], today[5:7], today[:4])
    out_lines.append("ID handoff %s" % stamp)
    out_lines.append("")
    for g in WARD_ORDER:
        grp = [c for c in census["patients"] if (c["group"] if c["group"] in WARD_ORDER else "Other") == g]
        if not grp:
            continue
        out_lines.append("*%s*" % g)
        for c in grp:
            e, hid = hide_short_courses(pooled[c["pid"]], c, today, as_list_date(census))  # OVERLAY_9 AD2; 10.12.2026
            dropped += ["%s %s: [under 24 h] %s" % (c["room"], c["name"], h) for h in hid]
            fl = cs["cards"][c["pid"]]["flags"]
            new = block(c, e, today, dropped, fl)
            out_lines.extend(new); out_lines.append("")
            pe = prev.get(c["pid"])
            if pe and not all(k in pe for k in ("one_liner", "issues", "abx_other", "vitals", "pendings")):  # OVERLAY_6 4v
                diffs.append("%s %s: previous record was slimmed off-list, no diff" % (c["room"], c["name"]))
                diffs.append("")
                continue
            if pe:
                old = block(c, hide_short_courses(pe, c, today, as_list_date(census))[0], today, [], fl)
                d = [l for l in difflib.unified_diff(old, new, lineterm="", n=0)
                     if l and l[0] in "+-" and not l.startswith(("+++", "---"))]
                if d:
                    diffs.append("%s %s" % (c["room"], c["name"]))
                    diffs += ["  " + x for x in d]
                    diffs.append("")
            else:
                diffs.append("%s %s: new block, nothing to inherit" % (c["room"], c["name"]))
                diffs.append("")

    SO = getattr(load_synth(synth_p), "SIGNED_OFF", {})
    off = census.get("cs_id_offlist", [])
    if off:
        out_lines.append("*Not on the ID list (ID consulted in handoffs, or restricted abx on the AS list)*")  # OVERLAY_9
        for o in off:
            out_lines.append("%s %s: %s" % (o["room"], o["name"], SO.get(o["pid"], "")))
        out_lines.append("")
    un = len(cs["unmatched"]) + len(cs["unparsed"])
    if un:
        print("WARN %d line(s) of out/missing_cultures.txt match no patient (listed in out/culture_alerts.txt as on no card)" % un)
    txt = "\n".join(out_lines).rstrip() + "\n"
    assert "—" not in txt and "–" not in txt, "dash in whatsapp text"
    open(os.path.join(out, "whatsapp.txt"), "w", encoding="utf-8").write(txt)
    open(os.path.join(out, "wa_dropped.txt"), "w", encoding="utf-8").write("\n".join(dropped) + ("\n" if dropped else ""))
    open(os.path.join(out, "wa_diff.txt"), "w", encoding="utf-8").write("\n".join(diffs) + ("\n" if diffs else ""))
    changed = sum(1 for l in diffs if l and not l.startswith("  "))
    print("whatsapp: %d chars, %d patients, %d with changes vs yesterday, %d non-ID lines dropped"
          % (len(txt), len(census["patients"]), changed, len(dropped)))
    print("culture alerts: %d line(s) in out/culture_alerts.txt" % len(al))


if __name__ == "__main__":
    main()
