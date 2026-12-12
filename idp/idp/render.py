#!/usr/bin/env python3
"""Render column 1 for every census patient (DOCX text with Update:, recap text without), in ward order.

Usage: render.py <synth.py> <census.json> <today ISO> <outdir>
Writes outdir/render.json and outdir/recap_concise.txt. Prints counts only.
"""
import sys, os, re, datetime as dt
sys.path.insert(0, os.path.dirname(__file__))
from common import WARD_ORDER, jload, jdump, iso_from_ddmm, ddmm, handout_vitals
from segdates import seg_start, seg_end  # year boundary (08.12.2026)
from validate_synth import load_synth, ABX_RE, PEND_RE
from datamodel import parse_abx, has_change  # stage 2 (Chris 10.12.2026): segments with a regimen change
import idp9  # OVERLAY_9
from datamodel import hide_short_courses, as_list_date  # Chris 10.12.2026: antimicrobials under 24 hours (render_wa.py logs them)


def seg_days(segs, today):
    """Days inside segments, each end minus start (open segment ends today; started today = D0). None if any date unknown."""
    ref = dt.date.fromisoformat(today); total = 0
    for seg in segs.split(", "):
        m = re.match(r"^~?(\d{2}/\d{2})-~?(\d{2}/\d{2})?$", seg)
        if m:
            # year boundary (08.12.2026): the start against today, the end against its own start
            a = seg_start(m.group(1), ref)
            b = seg_end(m.group(2), a) if m.group(2) else ref
            if not a or not b:
                return None
            total += max(0, (b - a).days)  # today - start (started today = D0), as the app counts; a start after today adds 0
        elif seg.startswith("x1 "):
            total += 0  # a single dose adds no day
        else:
            return None
    return total


def changed_days(ab, today):
    """(course D, ' (<freq> D<n>)' or '') for a line with a regimen change, from datamodel.parse_abx (stage 2, Chris
    10.12.2026: the day count is the course D plus the regimen D when the frequency class changed, e.g. 'D67 (TID D22)').
    parse_abx reads each start against today and each end against its own start (segdates, PR 55), so a course that
    crossed New Year counts right (05/01: 01/10-15/11, 15/11- is D96). None for a line that does not read. A line with no regimen
    change never comes here: it keeps seg_days, byte for byte."""
    rec = parse_abx(ab, dt.date.fromisoformat(today))
    if not rec["parse_ok"] or not rec["segments"]:
        return None
    # the regimen D only when it differs from the course D (an undocumented first start '?-' adds no day)
    show = rec["n_phases"] > 1 and rec["phase_days"] != rec["days"]
    return rec["days"], (" (%s D%d)" % (rec["phase_freq"], rec["phase_days"]) if show else "")


def abx_line(ab, today):
    m = ABX_RE.match(ab)
    if not m:
        return ab
    core = ab if not m.group("note") else ab[:ab.rfind(" (")]
    note = " (%s)" % m.group("note") if m.group("note") else ""
    if has_change(m.group("segs")):
        cd = changed_days(ab, today)
        return core + note if cd is None else "%s D%d%s%s" % (core, cd[0], cd[1], note)
    d = seg_days(m.group("segs"), today)
    if d is None:
        return core + note
    return "%s D%d%s" % (core, d, note)


def pend_line(pe, today):
    m = PEND_RE.match(pe)
    if not m:
        return pe
    iso = iso_from_ddmm(m.group("date"), int(today[:4]))
    age = (dt.date.fromisoformat(today) - dt.date.fromisoformat(iso)).days if iso else None
    tail = " -> " + m.group("gate") if m.group("gate") else ""
    if age is not None and age > 3:
        return "%s (%s, d%d)%s" % (m.group("item"), m.group("date"), age, tail)
    return "%s (%s)%s" % (m.group("item"), m.group("date"), tail)


def render_patient(c, e, today, with_update):
    L = []
    head = "%s %s" % (c["room"], c["name"])
    if "re-cs" in c.get("tags", []):  # OVERLAY_6 4l
        head += " (re-cs)"
    elif c.get("new") or "new" in c.get("tags", []):
        head += " (new)"
    if any(t.startswith("uc") for t in c.get("tags", [])):
        head += " (UC)"
    head += " [%s]" % (c.get("fellow") or c.get("ams_fellow") or "?")  # OVERLAY_6 4w: same fallback as the recap
    L.append(head)
    L.append(e["one_liner"])
    if e.get("im_detail"):
        L.append("IM detail: " + "; ".join(e["im_detail"]))
    na = e.get("not_applied") or {}

    def abx_line2(ab):
        t = abx_line(ab, today)
        m2 = ABX_RE.match(ab)
        if m2 and m2.group("drug") in na:
            t += " [ID rec not applied: %s]" % na[m2.group("drug")]
        return t
    if with_update:
        L.append("Update: " + "; ".join(e["updates"]))
    for i, iss in enumerate(e["issues"]):
        L.append("%d. %s" % (i + 1, iss["dx"]))
        for ab in iss["abx"]:
            L.append("   " + abx_line2(ab))
    if e["abx_other"]:
        L.append("Abx (unlinked): " + "; ".join(abx_line2(ab) for ab in e["abx_other"]))
    if e["micro"]:
        L.append("Micro: " + "; ".join(e["micro"]))
    status, rest = handout_vitals(e["vitals"])
    if status:
        L.append("Status: " + status)
    if rest:
        L.append("Imaging/key labs: " + "; ".join(rest))
    L.append("Steroids: " + ("; ".join(e.get("steroids") or []) or "none documented"))  # BF 19.11.2026
    L.append("Lines: " + ("; ".join(e.get("devices") or []) or "none documented"))
    if e["pendings"]:
        L.append("Pending: " + "; ".join(pend_line(p, today) for p in e["pendings"]))
    L.append(idp9.plan_line(e))  # OVERLAY_9 AD3
    for x in e.get("conflicts") or []:
        L.append("Conflict: " + x)
    return L


def main():
    synth, census_p, today, out = sys.argv[1:5]
    mod = load_synth(synth); census = jload(census_p); S = mod.SYNTH
    census = idp9.apply_id_list(census, out)  # OVERLAY_9 AD1
    pats = []
    for c in census["patients"]:
        e = hide_short_courses(S[c["pid"]], c, today, as_list_date(census))[0]
        pats.append({"pid": c["pid"], "room": c["room"], "group": c["group"] if c["group"] in WARD_ORDER else "Other",
                     "name": c["name"], "fellow": c.get("fellow") or c.get("ams_fellow", ""), "new": bool(c.get("new") or "new" in c.get("tags", [])),
                     "lines_docx": render_patient(c, e, today, False), "lines_recap": render_patient(c, e, today, False),
                     "uc": any(t.startswith("uc") for t in c.get("tags", []))})
    SO = getattr(mod, "SIGNED_OFF", {})
    signed_off = [{"pid": o["pid"], "room": o["room"], "name": o["name"], "line": SO.get(o["pid"], "")}
                  for o in census.get("cs_id_offlist", [])]
    # recap text grouped by ward, ward order, no Update block
    R = ["ID Daily Handout, %s" % ("%s.%s.%s" % (today[8:10], today[5:7], today[:4]))]
    sp = os.path.join(out, "run_status.txt")
    if os.path.exists(sp):
        R.append(open(sp, encoding="utf-8").read().strip())
    R.append("")
    for g in WARD_ORDER:
        grp = [p for p in pats if p["group"] == g]
        if not grp:
            continue
        R.append("*%s*" % g)
        for p in grp:
            R.extend(p["lines_recap"]); R.append("")
    recap = "\n".join(R).rstrip() + "\n"
    jdump({"date": today, "patients": pats, "signed_off": signed_off, "group_order": list(WARD_ORDER)}, os.path.join(out, "render.json"))  # OVERLAY_9
    open(os.path.join(out, "recap_concise.txt"), "w", encoding="utf-8").write(recap)
    sizes = [sum(len(l) for l in p["lines_docx"]) for p in pats]
    print("rendered %d patients; docx chars/patient min %d max %d; recap %d chars" % (
        len(pats), min(sizes) if sizes else 0, max(sizes) if sizes else 0, len(recap)))
    for p, s in zip(pats, sizes):
        if s > 1400:
            print("WARN long entry: %s %s (%d chars)" % (p["room"], p["pid"], s))


if __name__ == "__main__":
    main()
