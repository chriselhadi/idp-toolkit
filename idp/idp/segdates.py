#!/usr/bin/env python3
"""Course segment dates across the new year (08.12.2026): a segment's start is read against today, its end against
its own start. Used by validate_synth, datamodel.parse_abx, render and render_wa. No patient data in this file."""
import re
import datetime as dt


def seg_start(ddmm_s, ref):
    """A course segment's start dd/mm as a date (Chris 08.12.2026, year boundary): the year that puts it no more than
    31 days after ref and less than 330 days before it (the rule of datamodel.parse_day); None when not a date."""
    m = re.match(r"^~?(\d{1,2})/(\d{1,2})$", (ddmm_s or "").strip())
    if not m:
        return None
    for y in (ref.year, ref.year - 1, ref.year + 1):
        try:
            d = dt.date(y, int(m.group(2)), int(m.group(1)))
        except ValueError:
            continue
        if ref - dt.timedelta(days=330) < d <= ref + dt.timedelta(days=31):
            return d
    return None


def seg_end(ddmm_s, start):
    """A segment's end dd/mm read against its OWN start: the first such date on or after the start (the same year,
    else the next: 20/12-03/01 ends in January of the next year). None when not a date or start is None."""
    m = re.match(r"^~?(\d{1,2})/(\d{1,2})$", (ddmm_s or "").strip())
    if not m or start is None:
        return None
    for y in (start.year, start.year + 1, start.year + 2):
        try:
            d = dt.date(y, int(m.group(2)), int(m.group(1)))
        except ValueError:
            continue
        if d >= start:
            return d
    return None


def seg_reversed(a_ddmm, b_ddmm):
    """True when a dd/mm-dd/mm segment cannot be read as crossing the new year: its end falls before its start in the
    calendar and the start is not in July to December with the end in January to June (10/12-05/12 is a typo;
    20/12-03/01 crosses the new year)."""
    ma, mb = (re.match(r"^~?(\d{1,2})/(\d{1,2})$", (x or "").strip()) for x in (a_ddmm, b_ddmm))
    if not ma or not mb:
        return False
    (da, mo_a), (db, mo_b) = (int(ma.group(1)), int(ma.group(2))), (int(mb.group(1)), int(mb.group(2)))
    if (mo_b, db) >= (mo_a, da):
        return False
    return not (mo_a >= 7 and mo_b <= 6)
