#!/usr/bin/env python3
"""VITAL CULTURES: the vital cultures of census patients that no record holds (Chris 13.12.2026).

recon.py calls vital_cultures() and prints the result as the section "VITAL CULTURES (n)" of the ID Reconciliation
email (out/recon.txt). The section is informational: it is not under NEEDS YOU, it is not numbered, it does not
change the NEEDS YOU numbering, keys or counts, and it is left out of the email when it has no line.

Vital (a conservative definition, from the specimen words cultures.py and the synthesis micro lines use):
  1. a POSITIVE culture of a sterile site: blood (blood, BCx, Bactec, hemoculture), CSF, pleural fluid, peritoneal or
     ascitic fluid, joint or synovial fluid, pericardial fluid. Drain fluid, catheter tips, urine, sputum, wounds and
     swabs are not sterile sites here;
  2. a POSITIVE CRE or MDRO screen or isolate, any site: the line names CRE, CPE, CRAB, CRKP, CRPA, KPC, NDM, OXA-48,
     VIM, VRE, MDRO (these short words in capitals only), a carbapenemase or carbapenem resistance, or a screen site (rectal, perianal, nasal,
     axillary, groin) reads "screen +" or "screen positive". MRSA and ESBL alone do not make a line vital.
  POSITIVE: the line (one clause of handoff text, one row of the Feed or the Register) names an organism or a positive
  marker (positive, pos, grew, growing, isolated, detected, GPC, GNB, GNR, yeast, a genus; or an MDRO word written as
  the result, not as the test's name like "CRE screen", on a line with no pending, sent, awaited or drawn) and no
  negative marker (negative, neg, no growth, NG, sterile, not detected, not isolated, nil). A line with both is not
  listed (a repeat that came back negative is read as negative: fewer false alarms). "BCx 06/09 pending" is not vital.
  The line must carry its collection date (dd/mm or dd/mm/yy); an undated line is not listed. Only cultures collected
  in the last LOOKBACK_DAYS (14) days, up to tomorrow, are listed.

Where a culture is seen (the "seen in" field):
  handoffs     in/wards.json rows (every cell of the row, cut into clauses at ";", line ends and sentence ends);
               the row is put on a census patient by its MRN, else by room and name (cards.assign rules)
  Feed         Feed Micro and Feed Cultures as read this morning (--feed-dir: micro.json, labcx.json), by pid
  Register     the culture columns of the register blocks (in/reg_Register.json: column 30 "dd/mm[/yy] Specimen",
               31 status, 32 organism or result, 33 antibiogram), the block put on a patient by the pid in its Key
Only census patients (out/census.json) are checked; anything else is ignored.

On record (never questioned):
  - a row of the Daily Cultures Archive workbook, sheet 'Finalised results' (in/cx_archive.json, read by
    cultures.read_archive; no other sheet is read: no Flags reader);
  - a specimen or a Daily Report row of a Culture Digest the run read (in/digest.txt), or of a daily Cultures file
    (in/cultures.txt) dated within the last DIGEST_DAYS (7) days (file date today-7 to today; a file whose title has no
    date counts as recent).
  Matching tolerance: the same patient (MRN equal, or the same name: two name words in common, as recon.same_person)
  and the same specimen kind (the labels below; a record whose specimen reads as no kind matches any kind) and a
  collection date within DATE_TOL_DAYS (2) days either way. A record with no collection date (a Daily Report row, an
  undated digest line) matches on patient and kind alone.

One line per culture (patient, kind and collection date; every source that saw it listed once):
  <room> <Name> | <kind> | collected dd/mm/yy | seen in <sources> [v<8 hex>]
The kind is a fixed label (Blood, CSF, Pleural fluid, Peritoneal fluid, Joint fluid, Pericardial fluid, Rectal screen,
Nasal screen, Axillary screen, Groin screen, or the cultures.family word, capitalised), with ", <MDRO word>" for an
MDRO line, so no free text, no dose and no dash reaches the email. Names have hyphens turned into spaces. The key is
"v" + the first 8 hex of sha1("vital|pid|kind|collection date"): stable from day to day and never a NEEDS YOU key
(those start with "k"); a key listed in the answered items is left out.
Without the archive (no in/cx_archive.json, or no 'SID' header row in it) nothing is checked: no section, and the
run log says so.
"""
import datetime as dt
import hashlib
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cultures as CX  # noqa: E402

LOOKBACK_DAYS = 14
DATE_TOL_DAYS = 2
DIGEST_DAYS = 7

STERILE = (("Blood", r"\bblood\b|\bb\.?cx\d*\b|\bbactec\b|\bha?emocultures?\b"), ("CSF", r"\bcsf\b"),
           ("Pleural fluid", r"\bpleural\b"), ("Peritoneal fluid", r"\bascit\w*|\bperitone\w*"),
           ("Joint fluid", r"\bsynovi\w*|\bjoint\b"), ("Pericardial fluid", r"\bpericardi\w*"))
SCREEN = (("Rectal screen", r"\brectal\b|\bperianal\b"), ("Nasal screen", r"\bnasal\b|\bnose\b|\bnares\b"),
          ("Axillary screen", r"\baxill\w*"), ("Groin screen", r"\bgroin\b|\binguinal\b"))
MDRO_LONG = re.compile(r"\bOXA.?48\b|\bcarbapenemase\b|\bcarbapenem.?(?:R\b|resist\w*)", re.I)
MDRO_CASE = re.compile(r"\b(CRE|CPE|CRAB|CRKP|CRPA|KPC|NDM|VIM|VRE|MDRO)s?\b")   # short words: capitals only
# an MDRO word naming the test, not its result ("CRE screen 05/09", "MDRO swab sent"): not read as a result
MDRO_TEST = re.compile(r"\b(?:CRE|CPE|CRAB|CRKP|CRPA|KPC|NDM|VIM|VRE|MDRO)s?\s+(?:screens?|swabs?|cx|cultures?|panels?)\b")
PENDING = re.compile(r"\bpending\b|\bsent\b|\bawait\w*|\bordered\b|\bto\s+(?:send|follow)\b|\bf/u\b|\bin\s+process\b|"
                     r"\bdrawn\b|\btaken\b", re.I)
SCREEN_POS = re.compile(r"\bscreen\s*(?:\+|pos\w*)|\bpositive\s+screen", re.I)
NEG = re.compile(r"\bno\s+growth\b|\bng\b|\bngtd\b|\bnegative\b|\bneg\b|\bsterile\b|\bnot\s+(?:detected|isolated|grown)\b|"
                 r"\bno\s+(?:organisms?|bacteria|isolates?)\b|\bnil\b|\bscreen\s*-(?!\w)|\bruled\s+out\b", re.I)
POS = re.compile(r"\bpos(?:itive)?\b|\bgr[eo]w\w*\b|\bgrowth\s+of\b|\bisolated\b|\bdetected\b|\b(?:GPC|GNB|GNR|GPB|GPR)s?\b|"
                 r"\bgram\s*(?:positive|negative|\+|-)|\bcocci\b|\bbacilli\b|\brods\b|\byeasts?\b|\bcandida\b|\bstaph\w*|"
                 r"\bstrep\w*|\benterococ\w*|\be\.?\s?coli\b|\bklebs\w*|\bk\.\s?pneumoniae\b|\bpseudomonas\b|\bp\.\s?aeruginosa\b|"
                 r"\bacinetobacter\b|\ba\.\s?baumannii\b|\benterobacter\b|\bserratia\b|\bproteus\b|\bcitrobacter\b|"
                 r"\bmorganella\b|\bsalmonella\b|\blisteria\b|\bneisseria\b|\bhaemophilus\b|\bbacteroides\b|\bclostridi\w*|"
                 r"\baspergill\w*|\bcryptococ\w*|\bs\.\s?aureus\b|\bmrsa\b|\bmssa\b|\bcons\b|\besbl\b", re.I)
DATE = re.compile(r"(?<![\d/])(\d{1,2}/\d{1,2}(?:/\d{2,4})?)(?![\d/])")
CLAUSE = re.compile(r"[;\n|]|(?<!\b[A-Za-z])\.(?=\s|$)")


def load_json(p):
    if not p or not os.path.exists(p):
        return None
    t = open(p, encoding="utf-8", errors="ignore").read()
    try:
        return json.loads(t[min([i for i in (t.find("{"), t.find("[")) if i >= 0] or [0]):])
    except Exception:
        return None


def rows_of(o):
    rows = o.get("values") if isinstance(o, dict) else o
    if not isinstance(rows, list):
        return []
    return [[("" if c is None else str(c)).strip().lstrip("'").strip() for c in r] for r in rows if isinstance(r, list)]


def toks(name):
    return {t for t in re.sub(r"[^a-z ]+", " ", (name or "").lower()).split() if len(t) >= 3}


def same_person(a, b):
    ta, tb = toks(a), toks(b)
    return bool(ta and tb) and len(ta & tb) >= min(2, len(ta), len(tb))


def mdro_word(t):
    """The MDRO word of a text, as written in capitals ("" when none)."""
    m = MDRO_CASE.search(t or "")
    if m:
        return m.group(1).upper()
    m = MDRO_LONG.search(t or "")
    if not m:
        return ""
    w = m.group(0)
    if re.match(r"oxa", w, re.I):
        return "OXA 48"
    if re.match(r"carbapenemase", w, re.I):
        return "carbapenemase"
    return "carbapenem R"


def kind_of(spec):
    """The fixed specimen label of a specimen text: a sterile site, a screen site, else the cultures.family word."""
    low = (spec or "").lower()
    for lab, rx in STERILE + SCREEN:
        if re.search(rx, low):
            return lab
    f = CX.family(spec)
    return "" if f in ("", "other") else f.capitalize()


def vital_kind(text):
    """(kind label, MDRO word) when the text is a vital culture line by the definition above, else None."""
    t = text or ""
    if NEG.search(t):
        return None
    mw = mdro_word(t)
    kind = kind_of(t)
    if not (POS.search(t) or SCREEN_POS.search(t) or (mdro_word(MDRO_TEST.sub(" ", t)) and not PENDING.search(t))):
        return None
    if mw:
        return (kind or "Isolate"), mw
    if kind in [k for k, _ in STERILE]:
        return kind, ""
    if kind in [k for k, _ in SCREEN] and SCREEN_POS.search(t):
        return kind, "MDRO"
    return None


def clauses(text):
    return [c.strip() for c in CLAUSE.split(text or "") if c and c.strip()]


def seen_item(text, date_text, ref):
    """{kind, mdro, collected} of one line seen in a source, or None (not vital, or no date)."""
    v = vital_kind(text)
    if not v:
        return None
    m = DATE.search(date_text if date_text is not None else text)
    d = CX.day(m.group(1), ref) if m else None
    if not d:
        return None
    return {"kind": v[0], "mdro": v[1], "collected": d}


def census_patients(census):
    return [p for p in (census or {}).get("patients") or [] if p.get("pid")]


def handoff_rows(wards, pats, ref):
    """Seen items of the ward handoff rows: (pid, item, "handoffs")."""
    import cards
    out = []
    rows = wards if isinstance(wards, list) else (wards or {}).get("rows") or []
    by_mrn = {re.sub(r"\D", "", str(p.get("mrn") or "")): p["pid"] for p in pats if p.get("mrn")}
    for r in rows:
        if not isinstance(r, dict):
            continue
        pid = by_mrn.get(re.sub(r"\D", "", str(r.get("mrn") or ""))) if r.get("mrn") else None
        if not pid:
            ent = [{"head": ("%s %s" % (r.get("room") or "", r.get("name") or "")).strip(), "line": ""}]
            by, _ = cards.assign(pats, ent)
            pid = next(iter(by), None)
        if not pid:
            continue
        cells = r.get("cells") or {}
        text = "\n".join([str(v) for v in (cells.values() if isinstance(cells, dict) else cells)] +
                         [str(r.get("text") or "")] + [str(x) for x in r.get("dated_lines") or []])
        for c in clauses(text):
            it = seen_item(c, None, ref)
            if it:
                out.append((pid, it, "handoffs"))
    return out


def feed_rows(feed_dir, pids, ref):
    """Seen items of Feed Micro (micro.json) and Feed Cultures (labcx.json): (pid, item, "Feed")."""
    out = []
    if not feed_dir or not os.path.isdir(feed_dir):
        return out
    for f, cols in (("micro.json", (2, 3)), ("labcx.json", (2, 4, 5, 8, 11))):
        rows = rows_of(load_json(os.path.join(feed_dir, f)))
        for r in rows[1:] if rows and rows[0][:1] == ["pid"] else rows:
            r = r + [""] * 13
            if r[0] not in pids or r[2].lower().startswith("pending"):
                continue
            it = seen_item(" ".join(r[c] for c in cols), r[1], ref)
            if it:
                out.append((r[0], it, "Feed"))
    return out


def register_rows(reg, pids, ref):
    """Seen items of the register blocks' culture columns: (pid, item, "Register")."""
    out, cur = [], None
    for r in rows_of(reg)[1:]:
        r = r + [""] * 35
        k = r[0]
        if k:
            m = re.search(r"\|\s*(P\d{4,})\s*\|", k)
            cur = m.group(1) if m else None
        if cur and r[2] == "---":
            cur = None
            continue
        if cur not in pids or not r[30]:
            continue
        dm = DATE.match(r[30].strip())
        it = seen_item(" ".join((r[30][dm.end():] if dm else r[30], r[31], r[32], r[33])), dm.group(1) if dm else "", ref)
        if it:
            out.append((cur, it, "Register"))
    return out


def file_date(title, text):
    m = CX.FILE_RE.search(title or "")
    if m:
        return m.group(1)
    m = re.search(r"(?:Culture Digest|Micro Digest|Daily Report)\*?\s+(\d{2})/(\d{2})/(\d{4})", text or "")
    return "%s-%s-%s" % (m.group(3), m.group(2), m.group(1)) if m else ""


def records(archive_rows, digest_text, cultures_text, ref):
    """Every record a seen culture is compared with: {mrn, patient, kind, collected, src}."""
    recs = [{"mrn": a.get("mrn") or "", "patient": a.get("patient") or "", "kind": kind_of(a.get("specimen")),
             "collected": a.get("collected"), "src": "archive"} for a in archive_rows]
    files = []
    if digest_text:
        files.append(("digest", "", digest_text))
    if cultures_text:
        lo = (ref - dt.timedelta(days=DIGEST_DAYS)).isoformat()
        for title, text in CX.split_files(cultures_text):
            d = file_date(title, text)
            if not d or lo <= d <= ref.isoformat():
                files.append(("daily file", title, text))
    for src, title, text in files:
        sp, rep, _, _ = CX.parse_digest(title, text)
        recs += [{"mrn": s.get("mrn") or "", "patient": s.get("patient") or "", "kind": kind_of(s.get("specimen")),
                  "collected": s.get("collected"), "src": src} for s in sp]
        recs += [{"mrn": "", "patient": x.get("patient") or "", "kind": kind_of((x.get("result") or "").split(":")[0]),
                  "collected": None, "src": src} for x in rep]
    return recs


def on_record(p, it, recs):
    mrn = re.sub(r"\D", "", str(p.get("mrn") or ""))
    base = it["kind"]
    d = dt.date.fromisoformat(it["collected"]) if isinstance(it["collected"], str) else it["collected"]
    for r in recs:
        if not ((mrn and r["mrn"] and r["mrn"] == mrn) or same_person(r["patient"], p.get("name"))):
            continue
        if r["kind"] and base != "Isolate" and r["kind"] != base:
            continue
        if r["collected"]:
            try:
                rd = dt.date.fromisoformat(r["collected"])
            except ValueError:
                rd = None
            if rd and abs((rd - d).days) > DATE_TOL_DAYS:
                continue
        return r["src"]
    return None


def display_name(n):
    n = " ".join(w.capitalize() if w.isupper() else w for w in (n or "").split())
    return re.sub(r"\s+", " ", re.sub(r"[-‐-―]", " ", n)).strip()


def vital_key(pid, kind, iso):
    return "v" + hashlib.sha1(("vital|%s|%s|%s" % (pid, kind, iso)).encode("utf-8")).hexdigest()[:8]


def vital_cultures(today, census, archive_path, digest_text=None, cultures_text=None, feed_dir=None, reg=None,
                   wards=None, resolved=()):
    """{"checked": bool, "why": str, "lines": [{key, pid, text}], "seen": n, "on_record": n} (see the module doc)."""
    ref = dt.date.fromisoformat(today)
    arch = CX.read_archive(archive_path, ref) if archive_path else []
    if not arch:
        why = "no Daily Cultures Archive read (in/cx_archive.json missing or without its 'Finalised results' header)"
        return {"checked": False, "why": why, "lines": [], "seen": 0, "on_record": 0}
    pats = census_patients(census)
    if not pats:
        return {"checked": False, "why": "no census", "lines": [], "seen": 0, "on_record": 0}
    byp = {p["pid"]: p for p in pats}
    pids = set(byp)
    seen = handoff_rows(wards, pats, ref) + feed_rows(feed_dir, pids, ref) + register_rows(reg, pids, ref)
    lo, hi = ref - dt.timedelta(days=LOOKBACK_DAYS), ref + dt.timedelta(days=1)
    groups = {}
    for pid, it, src in seen:
        if not (lo <= it["collected"] <= hi):
            continue
        kind = it["kind"] + (", " + it["mdro"] if it["mdro"] else "")
        g = groups.setdefault((pid, kind, it["collected"]), {"item": it, "srcs": []})
        if src not in g["srcs"]:
            g["srcs"].append(src)
    recs = records(arch, digest_text, cultures_text, ref)
    lines, nrec = [], 0
    order = {"handoffs": 0, "Feed": 1, "Register": 2}
    for (pid, kind, d), g in sorted(groups.items(), key=lambda x: ((byp[x[0][0]].get("room") or "~"), x[0][0], x[0][2], x[0][1])):
        if on_record(byp[pid], g["item"], recs):
            nrec += 1
            continue
        key = vital_key(pid, kind, d.isoformat())
        if key in resolved:
            continue
        p = byp[pid]
        srcs = sorted(g["srcs"], key=lambda s: order.get(s, 9))
        text = "%s %s | %s | collected %s | seen in %s" % (
            p.get("room") or "?", display_name(p.get("name")), kind, d.strftime("%d/%m/%y"),
            ", ".join({"handoffs": "the handoffs", "Feed": "the Feed", "Register": "the Register"}[s] for s in srcs))
        lines.append({"key": key, "pid": pid, "text": text})
    return {"checked": True, "why": "", "lines": lines, "seen": len(groups), "on_record": nrec}


SECTION_HEAD = "VITAL CULTURES"
SECTION_NOTE = ("For information, no answer needed: positive sterile site cultures and CRE or MDRO lines seen in the "
                "handoffs, the Feed or the Register, on no record in the Daily Cultures Archive and in no Culture "
                "Digest or daily Cultures file of the last %d days." % DIGEST_DAYS)


def section(res):
    """The email lines of the section ([] when it has no line)."""
    if not res.get("lines"):
        return []
    return ["", "%s (%d)" % (SECTION_HEAD, len(res["lines"])), SECTION_NOTE] + \
        ["%s [%s]" % (x["text"], x["key"]) for x in res["lines"]]
