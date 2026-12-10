#!/usr/bin/env python3
"""Course segment dates across the new year (08.12.2026): a segment's start is read against today, its end against
its own start. Used by validate_synth, datamodel.parse_abx, render and render_wa. No patient data in this file."""
import re
import datetime as dt


AHEAD = 7      # days a segment start may lie after today (a dose planned for the next days)
BACK = 358     # days it may lie before today: with AHEAD a window of 365 days, so every dd/mm has one reading
WRAP = 183     # days at most from a start to an end read in the next year (a new year crossing, 20/12-03/01)


def _ddmm(x):
    m = re.match(r"^~?(\d{1,2})/(\d{1,2})$", (x or "").strip())
    return (int(m.group(1)), int(m.group(2))) if m else None


def seg_start(ddmm_s, ref):
    """A course segment's start dd/mm as a date (Chris 08.12.2026, year boundary; review 10.12.2026): the year that
    puts it no more than AHEAD (7) days after ref and less than BACK (358) days before it, so a start 11 months ago is
    in the past, never a date ahead; None when it is not a date in that window (29/02 when no year in it has one)."""
    dm = _ddmm(ddmm_s)
    if not dm:
        return None
    for y in (ref.year, ref.year - 1, ref.year + 1):
        try:
            d = dt.date(y, dm[1], dm[0])
        except ValueError:
            continue
        if ref - dt.timedelta(days=BACK) < d <= ref + dt.timedelta(days=AHEAD):
            return d
    return None


def seg_end(ddmm_s, start):
    """A segment's end dd/mm read against its OWN start: on or after the start in the same year, else in the next
    year when that is at most WRAP (183) days after the start (20/12-03/01 ends in January of the next year). None when
    it is not a date, start is None, 29/02 has no such day in either year, or the end would come more than WRAP days
    after the start in the next year (a reversed segment)."""
    dm = _ddmm(ddmm_s)
    if not dm or start is None:
        return None
    for y in (start.year, start.year + 1):
        try:
            d = dt.date(y, dm[1], dm[0])
        except ValueError:
            continue
        if d >= start:
            return d if y == start.year or (d - start).days <= WRAP else None
    return None


def seg_reversed(a_ddmm, b_ddmm):
    """True when a dd/mm-dd/mm segment cannot be read as crossing the new year: its end falls before its start in the
    calendar and reading it in the next year puts it more than WRAP (183) days after the start (10/12-05/12 is a typo;
    20/12-03/01 crosses the new year), the rule of seg_end."""
    a, b = _ddmm(a_ddmm), _ddmm(b_ddmm)
    if not a or not b or (b[1], b[0]) >= (a[1], a[0]):
        return False
    try:   # a leap year for the start, the next year for the end; 29/02 as an end is seg_end's to refuse
        return (dt.date(2001, b[1], b[0]) - dt.date(2000, a[1], a[0])).days > WRAP
    except ValueError:
        return False
