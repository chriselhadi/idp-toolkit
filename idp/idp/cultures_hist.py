#!/usr/bin/env python3
"""Historical, unverified culture rows (Chris 13.12.2026): patient history only, always tagged.

    python3 cultures_hist.py <in/cx_historical.json> <out/census.json> <out dir> --date YYYY-MM-DD \
        [--archive in/cx_archive.json] [--cultures in/cultures.txt]

The Daily Cultures Archive workbook has a tab 'Historical (unverified)' beside 'Finalised results': older culture
rows in 19 columns A to S: SID, Patient, DOB, MRN, Unit, Specimen, Collected, Status, Result, Organism(s), AST S,
AST R, AST notes, Sign-off, Daily Report no., First reported, Last updated (as cultures.ARCHIVE_COLS; header names
matched by col_key: case, spacing, punctuation and a trailing '(s)' ignored), Stage, and Source (column S) reading
'Unverified historical: <source>'. SID is blank on the historical rows. The gather saves 'Historical (unverified)'!A1:S7000 (get_values)
as in/cx_historical.json.

Rows:
  - read by the header row when there is one (column A 'SID', or 3+ known column names), else by position (A to Q as
    ARCHIVE_COLS); column S by position (index 18), else the first cell reading 'Unverified historical: ...';
    the source is the text after the colon ('source not given' when blank). A row is kept when it names a patient
    (name or MRN) and a specimen or a result; no SID is needed (older rows often have none).
  - a CLASH is dropped: 'Finalised results' (in/cx_archive.json) or a daily Cultures file (in/cultures.txt) has a row
    for the same patient (MRN when both rows have one, else the name, case and spacing folded), the same specimen
    kind (cultures.family(); two 'other' specimens compare by their text) and a collection date within 2 days; or
    the same SID. A historical row without a collection date never clashes (it is kept). Finalised always wins.
  - the survivors for CENSUS patients (matched by MRN only, as cultures_packets.txt; a row without an MRN never
    reaches a packet) go to out/cultures_historical.txt, headed 'HISTORICAL, UNVERIFIED', every specimen line
    ending '(unverified historical: <source>)'. Dates are dd/mm/yyyy (an old culture must not read as this year's).

They never enter out/cultures.json, out/cultures_packets.txt, the Feed Cultures rows, the culture alerts, the vital
cultures, membership, age or room: this module writes only out/cultures_historical.txt and .json. The synthesis writes
a historical row only in the one_liner's history (Recap) or a WA line (WhatsApp Handout), tagged; validate_synth
stops a tagged row in micro, micro_recap or pendings (structured_errors: those fields become Feed Micro, Register and
AMS sheet culture rows) and warns on an untagged quote (tag_warnings).

Prints 'HISTORICAL cultures read: N rows, M for census patients, K dropped as clashes' (the run log line) and
'HISTORICAL OK' or 'HISTORICAL NOT READ: <why>'. Never exits non-zero on bad input: a missing, empty or unreadable
tab is reported (run.py prep turns it into a [note] run item), never a failure.
"""
import argparse
import csv
import datetime as dt
import io
import json
import os
import re

import cultures as CX

TAG_COL = 18                      # column S
CAP_ROWS = 7000                   # the gathered range A1:S7000
TAG_RE = re.compile(r"^\s*unverified historical\s*:?\s*(.*)$", re.I)
ISO_RE = re.compile(r"^\s*(\d{4})-(\d{1,2})-(\d{1,2})")
OUT_TXT, OUT_JSON = "cultures_historical.txt", "cultures_historical.json"
HEADER = "HISTORICAL, UNVERIFIED"
RULE = ("Patient history only, from the Daily Cultures Archive tab 'Historical (unverified)'. Any Recap, WhatsApp "
        "Handout or ID list text written from a line below keeps its tag '(unverified historical: <source>)' and its "
        "dd/mm/yyyy date: on the Recap in the one_liner's history, on the WhatsApp Handout in a WA line; never in micro, "
        "micro_recap or pendings (those become Feed and Register culture rows). Never a current result, never a culture "
        "alert. 'Finalised results' and the daily Cultures files win: clashing rows are already dropped.")
STRUCTURED = ("micro", "micro_recap", "pendings")   # synthesis fields that become Feed Micro / Register / AMS culture rows
LOG_FMT = "HISTORICAL cultures read: %d rows, %d for census patients, %d dropped as clashes"


def digits(s):
    return re.sub(r"\D", "", str(s or "")).lstrip("0")


def norm_name(s):
    return " ".join(re.sub(r"[^a-z]+", " ", str(s or "").casefold()).split())


def norm_spec(s):
    return " ".join(re.sub(r"[^a-z0-9]+", " ", str(s or "").casefold()).split())


def hdate(s, ref):
    """A collection date: ISO (Sheets may return one) or dd/mm[/yy[yy]] (cultures.day)."""
    m = ISO_RE.match(str(s or ""))
    if m:
        try:
            return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
    return CX.day(str(s or ""), ref)


def load_values(path):
    """(rows, why): the get_values rows, or None and why the file is not a read."""
    try:
        raw = open(path, "rb").read()
    except OSError as e:
        return None, "unreadable (%s)" % e.__class__.__name__
    txt = raw.decode("utf-8", "replace")
    if not txt.strip():
        return None, "empty file (the tab read returned nothing)"
    if "{" in txt:
        try:
            d = json.loads(txt[txt.find("{"):])
        except ValueError:
            d = None
        if isinstance(d, dict):
            v = d.get("values")
            if v is None and isinstance(d.get("valueRanges"), list) and d["valueRanges"]:
                v = (d["valueRanges"][0] or {}).get("values")
            if v is None:
                return None, "no 'values' in the read (tab missing or read failed?): %s" % " ".join(txt.split())[:120]
            if not isinstance(v, list):
                return None, "unreadable ('values' is not a list)"
            return [r if isinstance(r, list) else [r] for r in v], None
    first = txt.splitlines()[0] if txt.splitlines() else ""
    if "\t" in first:   # a TSV export
        return list(csv.reader(io.StringIO(txt), delimiter="\t")), None
    return None, "unreadable (not a get_values JSON): %s" % " ".join(txt.split())[:120]


def col_key(h):
    """A header name folded for matching: case, spacing, punctuation and a trailing '(s)' ignored
    ('Organism(s)' = 'Organism', 'AST  s' = 'AST S', 'Daily Report no' = 'Daily Report no.')."""
    t = re.sub(r"\(s\)\s*$", "", str(h or "").strip().lstrip("'").casefold())
    return re.sub(r"[^a-z0-9]+", "", t)


def _cell(r, i):
    return str(r[i]).strip().lstrip("'") if i is not None and i < len(r) and r[i] is not None else ""


def parse_rows(rows, ref):
    """The historical rows (dicts) of the tab's values."""
    known = {col_key(h): h for h in CX.ARCHIVE_COLS}
    known.update({col_key("Organisms"): "Organism"})
    head_i, idx = None, None
    for i, r in enumerate(rows[:20]):
        cells = [str(c).strip().lstrip("'") for c in r]
        if (cells and cells[0] == "SID") or sum(1 for c in cells if col_key(c) in known) >= 3:
            head_i, idx = i, {}
            for j, c in enumerate(cells):
                if col_key(c) in known and known[col_key(c)] not in idx:
                    idx[known[col_key(c)]] = j
            break
    if idx is None:
        idx = {h: j for j, h in enumerate(CX.ARCHIVE_COLS)}
    data = rows[head_i + 1:] if head_i is not None else rows
    out = []
    for n, r in enumerate(data, (head_i + 2) if head_i is not None else 1):
        rec = {h: _cell(r, j) for h, j in idx.items()}
        tag = _cell(r, TAG_COL)
        m = TAG_RE.match(tag) if tag else None
        if not m:
            for j in range(len(r)):
                m = TAG_RE.match(_cell(r, j))
                if m:
                    break
        src = " ".join((m.group(1) if m else "").split()) or "source not given"
        name, mrn = rec.get("Patient", ""), digits(rec.get("MRN", ""))
        spec, res = rec.get("Specimen", ""), rec.get("Result", "")
        if not (name or mrn) or not (spec or res) or name == "Patient":
            continue
        coll = hdate(rec.get("Collected", ""), ref)
        out.append({"row": n, "sid": rec.get("SID", ""), "patient": name, "dob": rec.get("DOB", ""), "mrn": mrn,
                    "unit": rec.get("Unit", ""), "specimen": spec, "specimen_short": CX.family(spec),
                    "collected": coll.isoformat() if coll else None, "status": rec.get("Status", ""), "result": res,
                    "organisms": [o.strip() for o in rec.get("Organism", "").split("|") if o.strip()],
                    "ast_s": rec.get("AST S", ""), "ast_r": rec.get("AST R", ""),
                    "historical": True, "verified": False, "hist_source": src})
    return out


def verified_rows(archive, cultures_txt, ref):
    """Every row of 'Finalised results' and of the daily Cultures files (the sources that win on a clash)."""
    rows = list(CX.read_archive(archive, ref)) if archive else []
    if cultures_txt and os.path.exists(cultures_txt):
        try:
            items = CX.split_files(open(cultures_txt, encoding="utf-8", errors="replace").read())
        except OSError:
            items = []
        for title, text in items:
            if CX.FILE_RE.search(title) or not title:
                rows += CX.parse_digest(title, text)[0]
    return rows


def _same_kind(a, b):
    fa, fb = a.get("specimen_short") or "", b.get("specimen_short") or ""
    if fa in ("", "other") and fb in ("", "other"):
        return norm_spec(a.get("specimen")) == norm_spec(b.get("specimen"))
    return fa == fb


def clashes(h, index):
    """True when a verified row is the same patient, specimen kind and collection date within 2 days (or same SID)."""
    if h["sid"] and h["sid"] in index["sid"]:
        return True
    if not h["collected"]:
        return False
    cands = index["mrn"].get(h["mrn"], []) if h["mrn"] else []
    cands = cands + index["name"].get(norm_name(h["patient"]), [])
    d = dt.date.fromisoformat(h["collected"])
    for v in cands:
        same = (digits(v.get("mrn")) == h["mrn"]) if (h["mrn"] and digits(v.get("mrn"))) else \
            (norm_name(v.get("patient")) == norm_name(h["patient"]) and norm_name(h["patient"]) != "")
        if not same or not v.get("collected") or not _same_kind(h, v):
            continue
        if abs((dt.date.fromisoformat(v["collected"]) - d).days) <= 2:
            return True
    return False


def build_index(verified):
    ix = {"sid": set(), "mrn": {}, "name": {}}
    for v in verified:
        if v.get("sid"):
            ix["sid"].add(str(v["sid"]).strip())
        if digits(v.get("mrn")):
            ix["mrn"].setdefault(digits(v.get("mrn")), []).append(v)
        if norm_name(v.get("patient")):
            ix["name"].setdefault(norm_name(v.get("patient")), []).append(v)
    return ix


def dedupe(rows):
    """One line per identical printed specimen of one patient (same MRN, date, specimen, organisms, result, AST):
    the sources merged into one tag ('a; b'), the sheet rows and SIDs kept. Returns (rows, number merged away)."""
    out, seen, merged = [], {}, 0
    for h in rows:
        k = (h["mrn"], h["collected"], h["specimen"], tuple(h["organisms"]), h["result"], h["ast_s"], h["ast_r"])
        if k not in seen:
            seen[k] = dict(h, rows=[h["row"]], sids=[h["sid"]] if h["sid"] else [])
            out.append(seen[k])
            continue
        g, merged = seen[k], merged + 1
        g["rows"].append(h["row"])
        if h["sid"] and h["sid"] not in g["sids"]:
            g["sids"].append(h["sid"])
        if h["hist_source"] not in g["hist_source"].split("; "):
            g["hist_source"] += "; " + h["hist_source"]
    for g in out:
        g["sid"] = ", ".join(g["sids"])
    return out, merged


def hist_line(h):
    """'<dd/mm/yyyy|undated> <specimen> <organisms or result> (R ..; S ..) (unverified historical: <source>)'."""
    d = h["collected"]
    when = "%s/%s/%s" % (d[8:10], d[5:7], d[0:4]) if d else "undated"
    what = "; ".join(h["organisms"]) if h["organisms"] else (h["result"] or "")[:120]
    if h["ast_r"] or h["ast_s"]:
        what += " (%s)" % "; ".join(x for x in ("R " + h["ast_r"] if h["ast_r"] else "", "S " + h["ast_s"] if h["ast_s"] else "") if x)
    return " ".join(x for x in (when, h["specimen"] or "specimen?", what.strip()) if x) + " (unverified historical: %s)" % h["hist_source"]


def run(src, census_path, out, date, archive="", cultures_txt=""):
    """Read, drop clashes, write the packet and the counts. Returns the counts dict (also out/cultures_historical.json)."""
    ref = dt.date.fromisoformat(date)
    res = {"date": date, "status": "ok", "why": "", "read": 0, "census": 0, "census_patients": 0, "clashes": 0,
           "no_mrn": 0, "undated": 0, "capped": False, "rows": []}
    values, why = load_values(src)
    hist = []
    if values is None:
        res.update(status="not read", why=why)
    else:
        res["capped"] = len(values) >= CAP_ROWS
        hist = parse_rows(values, ref)
        if not hist:
            res.update(status="not read", why="no culture rows in the tab (%d row(s) read, header included)" % len(values))
    census = {"patients": []}
    if census_path and os.path.exists(census_path):
        census = json.load(open(census_path, encoding="utf-8"))
    ix = build_index(verified_rows(archive, cultures_txt, ref)) if hist else build_index([])
    mrns = {}
    for c in census.get("patients") or []:
        if digits(c.get("mrn")):
            mrns.setdefault(digits(c.get("mrn")), c)
    keep = []
    for h in hist:
        if clashes(h, ix):
            res["clashes"] += 1
            continue
        res["no_mrn"] += 0 if h["mrn"] else 1
        res["undated"] += 0 if h["collected"] else 1
        if h["mrn"] in mrns:
            keep.append(h)
    keep, res["merged"] = dedupe(keep)
    res["read"], res["census"] = len(hist), len(keep) + res["merged"]
    res["census_patients"] = len({h["mrn"] for h in keep})
    res["rows"] = keep
    lines = [HEADER, RULE, ""]
    if res["status"] != "ok":
        lines.append("not read today: %s" % res["why"])
    elif not keep:
        lines.append("none for today's census patients")
    for mrn, c in mrns.items():
        mine = sorted((h for h in keep if h["mrn"] == mrn), key=lambda h: h["collected"] or "", reverse=True)
        if not mine:
            continue
        lines.append("=== %s %s (%s, MRN %s): %d historical, unverified" % (c.get("room") or "?", c.get("name") or "",
                                                                         c.get("pid") or "?", mrn, len(mine)))
        lines += ["  %s  [SID %s, row%s %s]" % (hist_line(h), h["sid"] or "-", "s" if len(h["rows"]) > 1 else "",
                                                ", ".join(str(x) for x in h["rows"])) for h in mine]
    os.makedirs(out, exist_ok=True)
    open(os.path.join(out, OUT_TXT), "w", encoding="utf-8").write("\n".join(lines) + "\n")
    json.dump(res, open(os.path.join(out, OUT_JSON), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return res


def log_line(res):
    return LOG_FMT % (res.get("read", 0), res.get("census", 0), res.get("clashes", 0))


def run_items(res):
    """The [note] run items of a read: a missing, empty or unreadable tab; a range that may be cut off."""
    items = []
    if res.get("status") != "ok":
        items.append("[note] Historical cultures (Daily Cultures Archive, tab 'Historical (unverified)') not read: %s; "
                     "patient history from it left out today" % res.get("why"))
    if res.get("capped"):
        items.append("[note] Historical cultures: the read filled the whole range (%d rows): rows past it may be "
                     "missing; widen the gathered range" % CAP_ROWS)
    return items


# ------------------------------------------------------------------ run.py hooks (never a failure)
def prep_step(work, date, log_dir=None):
    """run.py prep: (note lines, run items). in/cx_historical.json absent (not gathered): nothing is written and any
    out/cultures_historical.* of an earlier run is removed, so the run is exactly as before. Present: read it; a
    missing, empty or unreadable tab, or any error, is a [note] run item, never a stage failure."""
    src = os.path.join(work, "in", "cx_historical.json")
    outd = os.path.join(work, "out")
    if not os.path.exists(src):
        gone = [f for f in (OUT_TXT, OUT_JSON) if os.path.exists(os.path.join(outd, f))]
        for f in gone:
            os.remove(os.path.join(outd, f))
        return (["no in/cx_historical.json: historical cultures not read%s" % (
            " (stale out/%s removed)" % ", out/".join(gone) if gone else "")], [])
    opt = lambda *p: os.path.join(work, *p) if os.path.exists(os.path.join(work, *p)) else ""
    try:
        res = run(src, opt("out", "census.json"), outd, date, archive=opt("in", "cx_archive.json"),
                  cultures_txt=opt("in", "cultures.txt"))
    except Exception as e:   # never stops prep
        for f in (OUT_TXT, OUT_JSON):
            if os.path.exists(os.path.join(outd, f)):
                os.remove(os.path.join(outd, f))
        why = "error %s: %s" % (e.__class__.__name__, str(e)[:160])
        res = {"status": "not read", "why": why, "read": 0, "census": 0, "clashes": 0}
        try:
            json.dump({k: v for k, v in res.items()}, open(os.path.join(outd, OUT_JSON), "w", encoding="utf-8"), indent=1)
        except OSError:
            pass
    notes = [log_line(res) + ("" if res.get("status") == "ok" else " (not read: %s)" % res.get("why"))]
    if res.get("status") == "ok":
        notes.append("out/%s: %d line(s) for %d census patient(s) (%d identical row(s) merged), %d row(s) without an "
                     "MRN not matched" % (OUT_TXT, len(res.get("rows") or []), res.get("census_patients", 0),
                                          res.get("merged", 0), res.get("no_mrn", 0)))
    items = run_items(res)
    if log_dir:
        try:
            open(os.path.join(log_dir, "prep_historical_cultures.txt"), "w", encoding="utf-8").write(
                "\n".join(notes + items) + "\n")
        except OSError:
            pass
    return notes, items


def post_log(work):
    """run.py post, after recon wrote out/run_log.txt: append the counts line when prep read the tab today (when
    out/cultures_historical.json exists). Returns the line, or None."""
    p = os.path.join(work, "out", OUT_JSON)
    if not os.path.exists(p):
        return None
    try:
        res = json.load(open(p, encoding="utf-8"))
    except (OSError, ValueError):
        res = {}
    line = log_line(res)
    with open(os.path.join(work, "out", "run_log.txt"), "a", encoding="utf-8") as f:
        f.write("\n" + line + "\n")
    return line


# ------------------------------------------------------------------ validate_synth hook (advisory, never an error)
def _texts(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for v in x.values():
            yield from _texts(v)
    elif isinstance(x, (list, tuple)):
        for v in x:
            yield from _texts(v)


def clauses(text):
    """A synthesis string cut into its clauses (';', ' | ', new lines), each checked on its own: one tagged quote no
    longer covers an untagged one in the same string. The tag's own text (merged sources 'a; b') is not cut."""
    t = re.sub(r"\(unverified historical:[^)]*\)", "(unverified historical)", text, flags=re.I)
    return [c for c in re.split(r";|\s\|\s|\n", t) if c.strip()]


def tag_warnings(mod, census_path):
    """validate_synth: a synthesis text (any string of the patient's entry, its WA lines, its SIGNED_OFF line) that
    quotes a historical row of that patient without the literal 'unverified historical'. Quotes = carries the row's
    SID, or one of its organisms together with its collection date (dd/mm/yyyy, dd/mm/yy or dd/mm). WARN only."""
    p = os.path.join(os.path.dirname(os.path.abspath(census_path)), OUT_JSON)
    if not os.path.exists(p):
        return []
    try:
        rows = json.load(open(p, encoding="utf-8")).get("rows") or []
        census = json.load(open(census_path, encoding="utf-8"))
    except (OSError, ValueError, AttributeError):
        return []
    by_mrn = {}
    for h in rows:
        by_mrn.setdefault(h.get("mrn"), []).append(h)
    SY, WA, SO = getattr(mod, "SYNTH", {}) or {}, getattr(mod, "WA", {}) or {}, getattr(mod, "SIGNED_OFF", {}) or {}
    out = []
    for c in census.get("patients") or []:
        mine = by_mrn.get(digits(c.get("mrn")))
        pid = c.get("pid")
        if not mine or not pid:
            continue
        for t in [c for x in list(_texts(SY.get(pid))) + list(_texts(WA.get(pid))) + list(_texts(SO.get(pid)))
                  for c in clauses(x)]:
            if "unverified historical" in t.lower():
                continue
            for h in mine:
                d = h.get("collected") or ""
                dates = ["%s/%s/%s" % (d[8:10], d[5:7], d[0:4]), "%s/%s/%s" % (d[8:10], d[5:7], d[2:4]),
                         "%s/%s" % (d[8:10], d[5:7])] if d else []
                sids = [x for x in (h.get("sids") or [(h.get("sid") or "").strip()]) if len(x) >= 4]
                sid = ", ".join(sids)
                hit = any(re.search(r"(?<!\d)%s(?!\d)" % re.escape(x), t) for x in sids) or any(
                    len(o) >= 4 and o.lower() in t.lower() and any(x in t for x in dates) for o in h.get("organisms") or [])
                if hit:
                    out.append("historical tag: %s quotes a historical, unverified culture (row %s%s) without "
                               "'unverified historical': %s" % (pid, h.get("row"), ", SID " + sid if sid else "", t[:160]))
                    break
    return out


def structured_errors(mod):
    """validate_synth ERROR (Chris 13.12.2026): a tagged historical row in micro, micro_recap or pendings would become a
    Feed Micro, Register or AMS sheet culture row (idp11 feed, idp10 rows_from_state, ams_rows). The literal tag comes
    only from out/cultures_historical.txt, so this never fires on other text."""
    out = []
    for pid, e in (getattr(mod, "SYNTH", {}) or {}).items():
        for k in STRUCTURED:
            v = (e or {}).get(k) if isinstance(e, dict) else None
            for t in ([v] if isinstance(v, str) else v or []):
                if isinstance(t, str) and "unverified historical" in t.lower():
                    out.append("%s: %s carries a historical, unverified culture (it would become a Feed or Register "
                               "culture row): write it in the one_liner's history (Recap) or a WA line (Handout): %s"
                               % (pid, k, t[:160]))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source"); ap.add_argument("census"); ap.add_argument("out")
    ap.add_argument("--date", required=True); ap.add_argument("--archive", default=""); ap.add_argument("--cultures", default="")
    a = ap.parse_args()
    res = run(a.source, a.census if a.census != "MISSING" else "", a.out, a.date, archive=a.archive if a.archive != "MISSING" else "",
              cultures_txt=a.cultures if a.cultures != "MISSING" else "")
    print(log_line(res))
    for i in run_items(res):
        print(i)
    print("HISTORICAL OK" if res["status"] == "ok" else "HISTORICAL NOT READ: %s" % res["why"])


if __name__ == "__main__":
    main()
