#!/usr/bin/env python3
"""VITAL CULTURES: the vital cultures of census patients that no record holds (Chris 13.12.2026; round 2: structured
sources only, after a real-data run showed free handoff text too noisy for an email Chris reads daily).

recon.py calls vital_cultures() and prints the result as the section "VITAL CULTURES (n)" of the ID Reconciliation
email (out/recon.txt), after SETTLED BY THE RUN. The section is informational: not under NEEDS YOU, not numbered, no
change to the NEEDS YOU numbering, keys or counts, and left out of the email when it has no line.

Seen (STRUCTURED rows only; no free text is scanned, no handoff text, no Feed Micro):
  Register       the culture rows of the register blocks (--reg-sheet, in/reg_Register.json): column 30 "dd/mm/yy
                 Specimen" (its leading date is the collection date), 31 the result (Positive | Negative | Contaminant
                 | Non finalised | Pending), 32 the organism; the block is put on a patient by the pid in its Key
  Feed Cultures  the Feed Cultures tab (--feed-dir, labcx.json): Collected, Specimen, Organisms, Pattern, by pid
  Feed Micro is not read: its Result is the synthesis's free text, with no result or organism field; the same cultures
  reach the Register's structured columns.
Positive:
  Register       result "Positive", or "Non finalised" with an organism; never Negative, Contaminant or Pending; an
                 organism field that reads as a result (negative, neg, no growth, negative so far, pending, normal or
                 mixed flora, contaminant, sterile) is not an organism; "Gram-negative", "Lactose-negative",
                 "Coagulase-negative", "carbapenemase neg" and the like describe an organism and are not negatives
  Feed Cultures  the Organisms field is not empty (and does not read as above)
Vital (a positive row that is also):
  1. a sterile site, by the specimen field alone: blood (blood, BCx, BC, H/C, Bactec, hemoculture), CSF (CSF, LP,
     lumbar puncture, spinal fluid, EVD, shunt), pleural fluid,
     peritoneal or ascitic fluid, joint or synovial fluid, pericardial fluid; or
  2. carbapenem resistant or VRE, by the organism field (and the Feed's Pattern field): CRE, CPE, CRAB, CRKP, CRPA,
     KPC, NDM, VIM, VRE (any case), OXA-48, carbapenemase (not "carbapenemase neg"), carbapenem R or resistant,
     vancomycin resistant (VRE); any site, screens included.
  Never a culture: a virus in the organism or specimen field (CMV, EBV, HSV, VZV, HHV, adenovirus, influenza, SARS
  or COVID, RSV, rhinovirus, enterovirus, any "virus" or "viral"), or a specimen that names a non culture test (PCR,
  antigen or Ag, serology, galactomannan, rapid test, toxin, cytology, BioFire, multiplex) without "cx" or "culture".
  MRSA, ESBL, AmpC, yeast or MDR alone do not make a row vital.
  Only rows with their own collection date, collected in the last WINDOW_DAYS (14) days up to tomorrow.

On record (never questioned), all compared the same way:
  - every row of the Daily Cultures Archive workbook, sheet 'Finalised results' (in/cx_archive.json, read by
    cultures.read_archive; no other sheet, no Flags reader);
  - every specimen and Daily Report row of the Culture Digest the run read (in/digest.txt), whatever its date: the
    plain text EMAIL body (read_digest_email: DAILY REPORT, RESULTS BY PATIENT with "Name (MRN n)" and "- [TAG]
    <specimen> (coll. dd/mm ...)" lines of every tag, INCOMPLETE, NO UPDATE) and the WhatsApp form (cultures.parse_digest);
  - every specimen and Daily Report row of the daily Cultures files (in/cultures.txt) dated in the last WINDOW_DAYS
    (14) days (the same window as the lookback; a file whose title has no date counts).
  Matching: the same patient (MRN equal; when both MRNs are known and differ, never; else two name words in common,
  or a one word record name, such as an INCOMPLETE line, that names exactly one census patient; a surname shared by
  two patients never matches) and the same specimen word (kind_of() on the
  specimen field: Blood, CSF, ..., Urine, Respiratory, Stool, Catheter tip, Wound, Fluid; every screen site matches
  every other screen and a plain "screen"; a record whose specimen reads as no kind matches any kind) and a
  collection date within DATE_TOL_DAYS (2) days either way; a record with no collection date (a Daily Report row, an
  undated digest line) matches on patient and kind alone.

One line per culture: one patient, one specimen kind (every screen site one kind) and collection dates within 2 days
of the culture's first date; every source that saw it listed once; the resistance word is a label, not part of the key:
  <room> <Name> | <kind> | collected dd/mm/yy | seen in the Register, the Feed [v<8 hex>]
The kind is a fixed label, with ", <word>" for a carbapenem resistant or VRE row (e.g. "Rectal screen, CRE"), so no
free text, no dose and no dash reaches the email. Names have hyphens turned into spaces. The key is "v" + the first 8
hex of sha1("vital|pid|kind|first collection date") (kind "Screen" for every screen site): stable from day to day,
never a NEEDS YOU key. Chris dismisses a line
by replying "<key>: <answer>" (or writing under the quoted line); recon_reply.py turns that into an Answered Items row
and a key in the answered items is left out the next day.
Accepted misses: a row still Pending or Non finalised without an organism; a culture only in a handoff or the
synthesis; an organism or resistance named only in the antibiogram or notes ("Mero R"); a Feed Cultures row without a
Collected date; a new positive within 2 days of a record of the same patient and kind (an earlier negative masks it).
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

WINDOW_DAYS = 14
DATE_TOL_DAYS = 2

STERILE = (("Blood", r"\bblood\b|\bb\.?cx\w*|\bbc\b|\bh/c\b|\bbactec\b|\bh[a\u00e9e]?[e\u00e9]?mocult\w*"),
           ("CSF", r"\bcsf\b|\blp\b|\blumbar\s+puncture\b|\bspinal\s+fluid\b|\bevd\b|\bventricular\s+drain\b|\bshunt\b"),
           ("Pleural fluid", r"\bpleural\b"), ("Peritoneal fluid", r"\bascit\w*|\bperitone\w*"),
           ("Joint fluid", r"\bsynovi\w*|\bjoint\b"), ("Pericardial fluid", r"\bpericardi\w*"))
SCREEN = (("Rectal screen", r"\brectal\b|\bperi.?rectal\b|\bperianal\b|\banal\b"), ("Nasal screen", r"\bnasal\b|\bnose\b|\bnares\b"),
          ("Axillary screen", r"\baxill\w*"), ("Groin screen", r"\bgroin\b|\binguinal\b"), ("Screen", r"\bscreens?\b"))
OTHER = (("Urine", r"\burine\b|\bucx\b|\burinary\b"), ("Respiratory", r"\bsput\w*|\bspx\b|\bdta\b|\btrache\w*|\bbal\b|"
                                                                  r"\bbronch\w*|\baspirate\b|\bsuction\b"),
         ("Stool", r"\bstool\b|\bc\.?\s?diff\w*"), ("Catheter tip", r"\btip\b|\bcatheter\b|\bcvc\b"),
         ("Wound", r"\bwound\b|\bpus\b|\bswabs?\b|\babscess\b|\btissue\b|\bbone\b|\bulcer\b"), ("Fluid", r"\bdrain\w*|\bfluid\b"))
STERILE_KINDS = {k for k, _ in STERILE}
# read only on the organism and pattern fields, so any letter case
CR_CASE = re.compile(r"\b(CRE|CPE|CRAB|CRKP|CRPA|KPC|NDM|VIM|VRE)s?\b", re.I)
CR_LONG = re.compile(r"\bOXA.?48\b|\bcarbapenemase\b(?!\s*(?:neg\w*|-|not detected))|\bcarbapenem.?(?:R\b|resist\w*)|"
                     r"\bvanco(?:mycin)?.?resist\w*", re.I)
CR_ORDER = ("CRE", "CPE", "KPC", "NDM", "OXA 48", "VIM", "CRAB", "CRKP", "CRPA", "carbapenemase", "carbapenem R", "VRE")
VIRUS = re.compile(r"virus|viral|\bcmv\b|\bebv\b|\bhsv\b|\bvzv\b|\bhhv|adeno|influenza|\bflu\b|\bsars\b|covid|\brsv\b|"
                   r"rhino|enterovir|parvo|norovir|rotavir|metapneumo|herpes|corona", re.I)
NONCULT = re.compile(r"\bpcr\b|antigen|\bag\b|serolog|galactomannan|\brapid\b|toxin|cytology|biofire|multiplex", re.I)
CULT_WORD = re.compile(r"\bcx\b|\bcultures?\b|\bbcx\w*|\bucx\b", re.I)
# "Gram-negative bacilli", "Lactose-negative", "Coagulase-negative Staphylococcus", "carbapenemase neg" describe an
# organism: taken out before the field is read as a negative result
DESCRIPTOR = re.compile(r"\b(?:gram|lactose|lac|coagulase|coag|oxidase|catalase|indole|carbapenemase|toxin(?:\s+a/b)?|"
                        r"urease|mannitol|esbl|ampc)[\s-]*(?:negative|neg|-|\u2296)", re.I)
ORG_NEG = re.compile(r"^\s*(?:negative|neg|no growth|nil|none|pending|normal flora|mixed flora|contaminant|sterile)\b|"
                     r"\bno growth\b|\b(?:negative|neg)\s+so\s+far\b", re.I)
LEAD_DATE = re.compile(r"^\s*(\d{1,2}[/.-]\d{1,2}(?:[/.-]\d{2,4})?)\b")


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


def same_person(record_name, census_name, unique=()):
    """Two name words in common (one only when the census name has one word). A record of one name word (the digest's
    INCOMPLETE lines) matches only when that word names exactly one census patient (`unique`); a surname shared by
    two census patients never matches."""
    ta, tb = toks(record_name), toks(census_name)
    if len(ta) == 1 and ta <= tb and next(iter(ta)) in unique:
        return True
    return bool(ta and tb) and len(ta & tb) >= min(2, len(tb))


def org_negative(org):
    """The organism field reads as a negative or empty result (descriptors such as Gram-negative are organisms)."""
    o = DESCRIPTOR.sub(" organism ", org or "").strip()
    return not o or bool(ORG_NEG.search(o))


def kind_of(spec):
    """The normalised specimen word of a specimen field (a fixed label), "" when none is recognised."""
    low = (spec or "").lower()
    for lab, rx in STERILE + SCREEN + OTHER:
        if re.search(rx, low):
            return lab
    return ""


def same_kind(a, b):
    """Kinds match when equal, when either is unknown, or when both are screens (any site, or a plain screen)."""
    if not a or not b or a == b:
        return True
    return a.endswith("creen") and b.endswith("creen")


def cr_word(t):
    """The carbapenem resistance or VRE word of an organism or pattern field ("" when none)."""
    m = CR_CASE.search(t or "")
    if m:
        return m.group(1).upper()
    m = CR_LONG.search(t or "")
    if not m:
        return ""
    w = m.group(0).lower()
    if w.startswith("vanco"):
        return "VRE"
    return "OXA 48" if w.startswith("oxa") else ("carbapenemase" if w.startswith("carbapenemase") else "carbapenem R")


def has_organism(org):
    return not org_negative(org)


def vital_row(spec, org, positive, coll, ref, pattern=""):
    """{kind, collected} of one structured row when it is a vital culture by the definition above, else None."""
    if not positive or VIRUS.search(org or "") or VIRUS.search(spec or ""):
        return None
    if NONCULT.search(spec or "") and not CULT_WORD.search(spec or ""):
        return None
    d = CX.day(coll, ref) if coll else None
    if not d:
        return None
    kind = kind_of(spec)
    w = cr_word(org) or cr_word(pattern)
    if w or kind in STERILE_KINDS:
        return {"base": kind or "Isolate", "cr": w, "collected": d}
    return None


def register_rows(reg, pids, ref):
    """Seen rows of the register blocks' culture columns: (pid, item, "Register")."""
    out, cur = [], None
    for r in rows_of(reg)[1:]:
        r = r + [""] * 35
        if r[0]:
            m = re.search(r"\|\s*(P\d{4,})\s*\|", r[0])
            cur = m.group(1) if m else None
        if cur and r[2] == "---":
            cur = None
            continue
        if cur not in pids or not r[30]:
            continue
        m = LEAD_DATE.match(r[30])
        status, org = r[31].strip().lower(), r[32]
        positive = (status == "positive" and not (org.strip() and org_negative(org))) or (status == "non finalised" and has_organism(org))
        it = vital_row(r[30][m.end():] if m else r[30], org, positive, re.sub(r"[.-]", "/", m.group(1)) if m else "", ref)
        if it:
            out.append((cur, it, "Register"))
    return out


def feed_rows(feed_dir, pids, ref):
    """Seen rows of Feed Cultures (labcx.json): (pid, item, "Feed")."""
    out = []
    if not feed_dir or not os.path.isdir(feed_dir):
        return out
    rows = rows_of(load_json(os.path.join(feed_dir, "labcx.json")))
    for r in rows[1:] if rows and rows[0][:1] == ["pid"] else rows:
        r = r + [""] * 13
        if r[0] not in pids:
            continue
        it = vital_row(r[2], r[5], has_organism(r[5]), r[1], ref, pattern=r[8])
        if it:
            out.append((r[0], it, "Feed"))
    return out


def file_date(title, text):
    m = CX.FILE_RE.search(title or "")
    if m:
        return m.group(1)
    m = re.search(r"(?:Culture Digest|Micro Digest|Daily Report)\*?\s+(\d{2})/(\d{2})/(\d{4})", text or "")
    return "%s-%s-%s" % (m.group(3), m.group(2), m.group(1)) if m else ""


EMAIL_SECTION = re.compile(r"^[A-Z][A-Z ,]+$")
EMAIL_SPEC = re.compile(r"^\s*-\s*\[(?P<tag>[^\]]+)\]\s*(?P<spec>.+?)\s*\(coll\.\s*(?P<coll>\d{1,2}/\d{1,2}(?:/\d{2,4})?)")
EMAIL_SPEC_NODATE = re.compile(r"^\s*-\s*\[(?P<tag>[^\]]+)\]\s*(?P<spec>[^:(]+)")
EMAIL_DR = re.compile(r"^\s*(?P<bench>\d[\d/]*)\s+(?P<name>[^:]+?):\s*(?P<sample>[^:]+?):")
EMAIL_INCOMPLETE = re.compile(r"^\s*-\s*(?P<name>[^:]+?):\s*(?P<spec>.+?)\s*\(coll\.\s*(?P<coll>\d{1,2}/\d{1,2}(?:/\d{2,4})?)")


def clean_name(n):
    n = re.sub(r"\(\?\)|^ditto marks under\s+", "", n or "", flags=re.I)
    return re.sub(r"\s+", " ", n).strip()


def read_digest_email(text, ref):
    """Records of the Culture Digest EMAIL body (in/digest.txt, plain text): "Culture Digest dd/mm/yyyy", then the
    sections DAILY REPORT ("<bench> Name: Sample: result"), RESULTS BY PATIENT ("Name (MRN n)" or "(MRN not on file)",
    then "- [POS|PRELIM|NEG|SCREEN +|SCREEN -|...] <specimen> (coll. dd/mm[/yyyy], DR n) ...") and INCOMPLETE, NO UPDATE
    ("- Name: <specimen> (coll. dd/mm)"). Every specimen line is a record, whatever its tag; other sections (pending
    per recap, readings to check, culture alerts) are not records. Tolerant: unknown lines are skipped."""
    m = re.search(r"Culture Digest\s+(\d{1,2})/(\d{1,2})/(\d{4})", text or "")
    try:
        dref = dt.date(int(m.group(3)), int(m.group(2)), int(m.group(1))) if m else ref
    except ValueError:
        dref = ref
    out, sec, pat = [], None, None
    for raw in (text or "").splitlines():
        line = CX.MD_ESC.sub(r"\1", raw).rstrip()
        if not line.strip():
            continue
        if EMAIL_SECTION.match(line.strip()):
            sec, pat = line.strip(), None
            continue
        if sec == "DAILY REPORT":
            m = EMAIL_DR.match(line)
            if m:
                out.append({"mrn": "", "patient": clean_name(m.group("name")), "kind": kind_of(m.group("sample")), "collected": None})
        elif sec == "RESULTS BY PATIENT":
            if not line.startswith((" ", "\t", "-")):
                mm = re.search(r"\(MRN\s*([^)]*)\)", line)
                pat = {"patient": clean_name(line[:mm.start()] if mm else line),
                       "mrn": re.sub(r"\D", "", mm.group(1)) if mm else ""}
                continue
            if not pat:
                continue
            m = EMAIL_SPEC.match(line) or EMAIL_SPEC_NODATE.match(line)
            if m:
                d = CX.day(m.groupdict().get("coll"), dref) if m.groupdict().get("coll") else None
                out.append({"mrn": pat["mrn"], "patient": pat["patient"], "kind": kind_of(m.group("spec")),
                            "collected": d.isoformat() if d else None})
        elif sec == "INCOMPLETE, NO UPDATE":
            m = EMAIL_INCOMPLETE.match(line)
            if m:
                d = CX.day(m.group("coll"), dref)
                out.append({"mrn": "", "patient": clean_name(m.group("name")), "kind": kind_of(m.group("spec")),
                            "collected": d.isoformat() if d else None})
    return out


def records(archive_rows, digest_text, cultures_text, ref):
    """Every record a seen culture is compared with: {mrn, patient, kind, collected, src}."""
    recs = [{"mrn": a.get("mrn") or "", "patient": a.get("patient") or "", "kind": kind_of(a.get("specimen")),
             "collected": a.get("collected"), "src": "archive"} for a in archive_rows]
    files = []
    if digest_text:   # a WhatsApp form digest without its *Micro Digest* title still reads as one
        dg = digest_text if re.search(r"\*Micro Digest|\*Daily Report", digest_text) else \
            "*Micro Digest %s*\n%s" % (ref.strftime("%d/%m/%Y"), digest_text)
        files.append(("digest", "", dg))
    if cultures_text:
        lo = (ref - dt.timedelta(days=WINDOW_DAYS)).isoformat()
        for title, text in CX.split_files(cultures_text):
            d = file_date(title, text)
            if not d or d >= lo:
                files.append(("daily file", title, text))
    for src, title, text in files:
        recs += [dict(x, src=src) for x in read_digest_email(text, ref)]   # the plain text email form
        sp, rep, _, _ = CX.parse_digest(title, text)                         # the WhatsApp form (and the daily files)
        recs += [{"mrn": s.get("mrn") or "", "patient": s.get("patient") or "", "kind": kind_of(s.get("specimen")),
                  "collected": s.get("collected"), "src": src} for s in sp]
        recs += [{"mrn": "", "patient": x.get("patient") or "", "kind": kind_of((x.get("result") or "").split(":")[0]),
                  "collected": None, "src": src} for x in rep]
    return recs


def on_record(p, it, recs, unique=()):
    mrn = re.sub(r"\D", "", str(p.get("mrn") or ""))
    d = it["collected"]
    for r in recs:
        if mrn and r["mrn"]:
            if r["mrn"] != mrn:   # both MRNs known and different: never the same patient, whatever the name
                continue
        elif not same_person(r["patient"], p.get("name"), unique):
            continue
        if it["base"] != "Isolate" and not same_kind(r["kind"], it["base"]):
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


def vital_cultures(today, census, archive_path, digest_text=None, cultures_text=None, feed_dir=None, reg=None, resolved=()):
    """{"checked": bool, "why": str, "lines": [{key, pid, text}], "seen": n, "on_record": n} (see the module doc)."""
    ref = dt.date.fromisoformat(today)
    arch = CX.read_archive(archive_path, ref) if archive_path else []
    if not arch:
        why = "no Daily Cultures Archive read (in/cx_archive.json missing or without its 'Finalised results' header)"
        return {"checked": False, "why": why, "lines": [], "seen": 0, "on_record": 0}
    pats = [p for p in (census or {}).get("patients") or [] if p.get("pid")]
    if not pats:
        return {"checked": False, "why": "no census", "lines": [], "seen": 0, "on_record": 0}
    byp = {p["pid"]: p for p in pats}
    seen = register_rows(reg, set(byp), ref) + feed_rows(feed_dir, set(byp), ref)
    lo, hi = ref - dt.timedelta(days=WINDOW_DAYS), ref + dt.timedelta(days=1)
    # one culture = one patient, one specimen kind (every screen site one kind) and collection dates within
    # DATE_TOL_DAYS of the culture's first date; the resistance word is only its label, never part of the key
    fam = lambda b: "Screen" if b.endswith("creen") else b
    seen = sorted((x for x in seen if lo <= x[1]["collected"] <= hi), key=lambda x: (x[0], fam(x[1]["base"]), x[1]["collected"]))
    groups = []
    for pid, it, src in seen:
        g = groups[-1] if groups else None
        if not (g and g["pid"] == pid and g["fam"] == fam(it["base"]) and (it["collected"] - g["d"]).days <= DATE_TOL_DAYS):
            g = {"pid": pid, "fam": fam(it["base"]), "d": it["collected"], "items": [], "srcs": []}
            groups.append(g)
        g["items"].append(it)
        if src not in g["srcs"]:
            g["srcs"].append(src)
    recs = records(arch, digest_text, cultures_text, ref)
    cnt = {}
    for p in pats:
        for t in toks(p.get("name")):
            cnt[t] = cnt.get(t, 0) + 1
    unique = {t for t, c in cnt.items() if c == 1}
    lines, nrec = [], 0
    order = {"Register": 0, "Feed": 1}
    for g in sorted(groups, key=lambda g: ((byp[g["pid"]].get("room") or "~"), g["pid"], g["d"], g["fam"])):
        pid, d = g["pid"], g["d"]
        if any(on_record(byp[pid], it, recs, unique) for it in g["items"]):
            nrec += 1
            continue
        key = vital_key(pid, g["fam"], d.isoformat())
        if key in resolved:
            continue
        base = g["items"][0]["base"]
        crs = [it["cr"] for it in g["items"] if it["cr"]]
        cr = min(crs, key=lambda w: CR_ORDER.index(w) if w in CR_ORDER else 99) if crs else ""
        p = byp[pid]
        text = "%s %s | %s | collected %s | seen in %s" % (
            p.get("room") or "?", display_name(p.get("name")), base + (", " + cr if cr else ""), d.strftime("%d/%m/%y"),
            ", ".join({"Register": "the Register", "Feed": "the Feed"}[s] for s in sorted(g["srcs"], key=lambda s: order.get(s, 9))))
        lines.append({"key": key, "pid": pid, "text": text})
    return {"checked": True, "why": "", "lines": lines, "seen": len(groups), "on_record": nrec}


SECTION_HEAD = "VITAL CULTURES"
SECTION_NOTE = ("For information: positive sterile site cultures and carbapenem resistant or VRE isolates seen in the "
                "Register or the Feed, on no record in the Daily Cultures Archive, the Culture Digest or the daily "
                "Cultures files of the last %d days. To dismiss a line, reply with its key, e.g. \"v0123abcd: on file\"."
                % WINDOW_DAYS)


def section(res):
    """The email lines of the section ([] when it has no line)."""
    if not res.get("lines"):
        return []
    return ["", "%s (%d)" % (SECTION_HEAD, len(res["lines"])), SECTION_NOTE] + \
        ["%s [%s]" % (x["text"], x["key"]) for x in res["lines"]]
