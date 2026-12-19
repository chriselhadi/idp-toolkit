#!/usr/bin/env python3
"""Parse the ward handoff Google Docs (read_file_content spills) into patient rows.

Usage: parse_wards.py <floors.json|MISSING> <icu.json|MISSING> <cardio.json|MISSING> <neuro.json|MISSING> [<peds.json|MISSING>] <out.json> [--probe] [--stats=<stats.json>]
The fifth doc (the Pediatrics Handoff, 05.12.2026) is optional: the four-doc call works as before. Its rows carry
doc 'Pediatrics' and come from parse_peds_rows (a 5-column table with no headings; see the block above it).
--stats writes per slot {status: read|failed|missing, rows, table_lines} (run.py prep: run items, match.py: orphan guard).
Each input is the read_file_content result: JSON with 'fileContent', a Markdown export of the doc. The docs are
6-column pipe tables: Patient | History | Active points | Medication | Pendings | Synthesis by receiver, under
floor headings ('# 7th floor', '# New ICU', ...). Cell 0 carries the bold name, the room, DOA, UC and consults.
Output: list of rows {doc, section, room, group, name, doa, doa_noyear (only when a DOA has no year: 'dd/mm',
read only by match.same_stay), mrn (when cell 0 states one), uc, consults, cells{HDR,ACTIVE,MEDS,ABX,PENDINGS,SYNTHESIS}, text, dated_lines}.
--probe prints shape statistics only (no patient text). Prints counts only.
"""
import sys, os, re, json
sys.path.insert(0, os.path.dirname(__file__))
from common import parse_bed, jdump

DATE_RE = re.compile(r"\b(\d{1,2})[/.](\d{1,2})(?:[/.](\d{2,4}))?\b")
ROOM_PATS = [
    (re.compile(r"\b(?:old\s+icu|icu\s*b)\s*(\d{1,2})\b", re.I), lambda m: "ICU%sB" % m.group(1)),
    (re.compile(r"\b(?:new\s+icu|icu\s*d)\s*(\d{1,2})\b", re.I), lambda m: "ICU%sD" % m.group(1)),
    (re.compile(r"\b(ICU|CSU|PICU|NICU)\s*(\d{1,2})\s*([A-D])\b", re.I), lambda m: "%s%s%s" % (m.group(1).upper(), m.group(2), m.group(3).upper())),
    (re.compile(r"\b(ICU|CSU)\s*(\d{1,2})\b", re.I), lambda m: "%s%s" % (m.group(1).upper(), m.group(2))),
    (re.compile(r"\b(SCT|BMT)\s*(\d{1,2})\b", re.I), lambda m: "SCT%s" % m.group(2)),
    (re.compile(r"(?<![\d/.:])([2-7]\d{2})\s?([A-D])?(?![\d/.a-z])"), lambda m: "%s%s" % (m.group(1), m.group(2) or "")),
]
SECTION_GROUP = [
    (r"7th", "7th floor"), (r"4th", "4th floor"), (r"3rd", "3rd floor"), (r"2nd|SCT|BMT|chemo", "2nd floor"),
    (r"ER\s*IN|\bER\b", "ER IN"), (r"new\s*icu|CSU|\bD\b", "ICU#D"), (r"old\s*icu", "ICU#B"), (r"\bicu\b", "ICU#B"), (r"CCU", "Other"),
]


def unescape(s, keep_bold=False):
    s = s.replace("&#10;", "\n").replace("&amp;", "&").replace("&gt;", ">").replace("&lt;", "<")
    for _ in range(3):
        s = re.sub(r"\\([\\*#!>\-\[\]().+_`~|])", r"\1", s)
    if not keep_bold:
        s = s.replace("**", "")
    s = re.sub(r"(^|\s)#+(?=\s|$)", r"\1", s)
    s = re.sub(r"[ \t]+", " ", s)
    return s.strip()


def section_group(sec):
    for pat, grp in SECTION_GROUP:
        if re.search(pat, sec or "", re.I):
            return grp
    return "Other"


def room_from(text, sec_group):
    for pat, fn in ROOM_PATS:
        m = pat.search(text)
        if m:
            room, grp, _ = parse_bed(fn(m))
            if grp == "Other":
                continue
            return room, grp
    return "?", sec_group


def load_text(path):
    if not path or path.upper() == "MISSING" or not os.path.exists(path):
        return None
    txt = open(path, encoding="utf-8", errors="replace").read()
    try:
        obj = json.loads(txt[txt.find("{"):txt.rfind("}") + 1])
        for k in ("fileContent", "content", "text"):
            if isinstance(obj.get(k), str):
                return obj[k]
    except Exception:
        pass
    return txt


ATTENDINGS = r"(mou?g?h?nieh|moghnieh|husni|husny|barhoun|mokhbat)"


def uc_is_id(uc, head):
    """UC ID / UC <attending> / under care of an ID attending (Chris, 28.09.2026)."""
    if re.search(r"\bUC\s*(?:of\s*|by\s*)?(?:Dr\.?\s*)?(?:ID\b|infectious|" + ATTENDINGS + ")", head, re.I):
        return True
    if re.search(ATTENDINGS, uc or "", re.I):
        return True
    return bool(re.search(r"under (?:the )?care of (?:Dr\.?\s*)?(?:ID\b|" + ATTENDINGS + ")", head, re.I))


def id_consulted(head, consults):
    """Cs ID / CS ID / Cs Dr <attending> / ID consulted."""
    if re.search(r"\bC[sS]\.?\s*(?:ID\b|infectious|(?:Dr\.?\s*)?" + ATTENDINGS + ")", head, re.I):
        return True
    if re.search(r"\bID (?:was )?consulted\b", head, re.I):
        return True
    return any(re.search(r"^(?:ID\b|infectious|(?:Dr\.?\s*)?" + ATTENDINGS + ")", c, re.I) for c in consults)


SKIP_TOKEN = re.compile(r"^(DOA|UC\b|Cs\b|CS\b|Weight|Allerg|Foley|NG\b|Lines|Code|NKFDA|NKDA|Old ICU|New ICU|ICU|Icu|CSU|SCT|Patient X|DNI|DNR|Full code|N/A|Dr\.?\s|Day|Phase)", re.I)


def pick_name(raw0, head):
    kb = unescape(raw0, keep_bold=True)
    lead = kb.split("**")[0]
    lead = re.sub(r"(^|\s)#+", " ", lead).strip(" .-:#\n")
    lead1 = re.split(r"\n|(?=\d)|\s(?=DOA|UC\b|Cs\b|CS\b)", lead)[0].strip(" .-:")
    if len(re.findall(r"[A-Za-z]{2,}", lead1)) >= 2 and not SKIP_TOKEN.match(lead1):
        return lead1
    bold = [t.strip() for t in re.findall(r"\*\*(.+?)\*\*", kb, re.S)]
    for want in (2, 1):
        for t in bold:
            t1 = re.split(r"\n|(?=\d)", t.strip(" .-:#"))[0].strip(" .-:")
            if len(re.findall(r"[A-Za-z]{2,}", t1)) >= want and not SKIP_TOKEN.match(t1) and not DATE_RE.search(t1) and len(t1) < 60:
                return t1
    first = head.split("\n")[0]
    m = re.match(r"^\s*([A-Za-z][A-Za-z' .-]*?)(?=\d|\s+(?:DOA|UC|Cs|CS|ICU|Icu|CSU|SCT|Old|New|NKFDA|Weight)\b|\s*$)", first)
    return (m.group(1) if m else re.split(r"\s{2,}|\n", first)[0]).strip(" .-#:")


HDR_CELL = re.compile(r"^\**\s*(?:past\s+)?(?:medical\s+)?history\s*\**\s*$", re.I)


def is_header_cell(c):
    """True only when the cell IS the column label, not a cell that mentions the word."""
    return bool(HDR_CELL.match(c.strip()))


def is_noise(cells):
    c0 = cells[0]
    if not c0.strip() or "Patient X" in c0 or ":-:" in c0 or is_header_cell(cells[1]):
        return True
    if len(re.findall(r"\b\d{4}\b", c0 + cells[1])) >= 6 and not DATE_RE.search(c0):
        return True  # phone directory row
    if not re.search(r"[A-Za-z]{3,}", c0):
        return True
    if sum(len(c.strip()) for c in cells[1:]) < 30:
        return True  # summary or directory row, no clinical cells
    return False


def split_row(line):
    """Split a Markdown table line on its cell separators only. An escaped pipe ('\\|') is cell text: Google Docs
    exports a small table pasted inside a cell as escaped pipes, and splitting on those shifted the cells so the
    row read as noise and the patient was left with no ward row (29.11.2026). A doubled backslash before a pipe is
    an escaped backslash, so that pipe still separates cells."""
    cells, cur, i = [], [], 0
    while i < len(line):
        ch = line[i]
        if ch == "\\" and i + 1 < len(line):
            cur.append(line[i:i + 2]); i += 2; continue
        if ch == "|":
            cells.append("".join(cur)); cur = []
        else:
            cur.append(ch)
        i += 1
    cells.append("".join(cur))
    return cells


NESTED_RULE = re.compile(r"(?<!\S)(?::-+:?|:?-+:|-{3,})(?!\S)")


def flatten_cell(c):
    """A table nested in a cell: its escaped pipes become spaces and its ':-:' rule lines go."""
    if "\\|" not in c:
        return c
    return NESTED_RULE.sub(" ", c.replace("\\|", " "))


MRN_RE = re.compile(r"\bMRN\s*(?:no\.?|number|#)?\s*[:#]?\s*(\d{5,9})\b", re.I)


def parse_rows(text, doc):
    rows, cur_sec = [], ""
    for line in text.split("\n"):
        if line.startswith("#"):
            sec = unescape(re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", line.lstrip("# ")))[:60]
            if re.search(r"[A-Za-z]", sec):
                cur_sec = sec
            continue
        if not line.startswith("|"):
            continue
        raw = [flatten_cell(c) for c in split_row(line)[1:-1]]
        if len(raw) < 6:
            continue
        cells = [unescape(c) for c in raw[:6]]
        head = cells[0]
        if not any(c.strip() for c in cells[1:]) and 2 < len(head) < 40 and re.search(r"[A-Za-z]", head):
            cur_sec = head[:60]; continue
        if is_noise(cells) or re.search(r"summary", cur_sec, re.I):
            continue
        sec_group = section_group(cur_sec)
        name = pick_name(raw[0], head)
        name = re.sub(r"\s+", " ", name)[:60]
        md = re.search(r"DOA:?\s*(\d{1,2}[./-]\s?\d{1,2}[./-]?\s?\d{2,4})", head)
        doa = md.group(1) if md else None
        # a DOA without its year ('DOA: 18/12'): its own field, read only by match.same_stay (Chris 19.12.2026)
        mn = None if md else re.search(r"DOA:?\s*(\d{1,2}\s?[./-]\s?\d{1,2})(?!\s?[./-]?\s?\d)", head)
        rest = unescape(raw[0], keep_bold=True).replace("**", " ").replace(name, " ", 1)
        rest = re.sub(r"(DOA?:?\s*)?\d{1,2}[./-]\s?\d{1,2}[./-]?\s?\d{2,4}", " ", rest)
        room, grp = room_from(rest, sec_group)
        uc = re.search(r"\bUC\s*(?:of\s*)?(?:Dr\.?\s*)?([A-Za-z' .-]{2,40}?)(?=\s+(?:Cs|CS|DOA|NKFDA|Weight|\d)|\n|$)", head)
        consults = [c.strip() for c in re.findall(r"\bC[sS]\s+([A-Za-z][A-Za-z .'-]{1,30}?)(?=\s+C[sS]\b|\n|$|\s{2,})", head)]
        meds = cells[3]
        abx = ""
        ma = re.search(r"Anti-?microb\w*\s*:?\s*(.*?)(?=\n?\s*(?:Neb|Steroids|Diuretics|Anti-?coag|Other|Home|Anti-?HTN)\w*\s*:|\Z)", meds, re.S | re.I)
        if ma:
            abx = ma.group(1).strip()
        c = {"HDR": cells[1], "ACTIVE": cells[2], "MEDS": meds, "ABX": abx, "PENDINGS": cells[4], "SYNTHESIS": cells[5]}
        c = {k: re.sub(r"\s*\n\s*", " / ", v).strip(" /") for k, v in c.items() if v.strip()}
        text_all = "\n".join("%s: %s" % (k, v) for k, v in c.items())
        dated = []
        for seg in re.split(r"\n| / |(?<=[.;])\s+", (head + "\n" + text_all)):
            if DATE_RE.search(seg) and len(seg.strip()) > 8:
                dated.append(seg.strip()[:300])
        mm = MRN_RE.search(head)
        rows.append({"doc": doc, "section": cur_sec, "room": room, "group": grp, "name": name, "doa": doa,
                     "mrn": mm.group(1) if mm else None,
                     "uc": uc.group(1).strip() if uc else "", "consults": consults[:6], "id_consult": id_consulted(head, consults), "uc_id": uc_is_id(uc.group(1) if uc else "", head),
                     "cells": c, "text": text_all[:8000], "dated_lines": dated[-15:], **({"doa_noyear": mn.group(1)} if mn else {})})
    return rows


# ---------------------------------------------------------------- Pediatrics Handoff (Chris, 05.12.2026)
# A .docx read with read_file_content: one 5-column pipe table (Patient | History | Status, exam, labs, imaging,
# cultures | Lines, fluids, meds | Pendings, notes, updates, plan, ID:), an empty header row, a ':-:' rule row, a
# full-width banner row, then patient rows. No headings: the bed token in cell 0 gives the unit. The export runs
# the lines of a cell together ('...D9Pediafer...', 'SurnameDr X'), so lines are re-split at glued capitals.
# The rows ENRICH the packets of patients already on the census (match.py links them by MRN, else by name and
# age); they never change membership (05.12.2026 review: 'force for data' = enrichment).

PEDS_DOC = "Pediatrics"
# bed token: NICU n / PICU n (also 'PICU-3', 'PICU:3', 'NICU #3', 'NICU 02'), or a ward number glued to the name
# (also 'Room 352'); the token must be followed by a capital or a bracket ('350g Baby', '12 beds occupied' are no
# bed). 3 digits = a room; 2 = truncated; 4 = unreadable. A letter after the room is never taken as a wing letter
# ('352ABob', '352 A Name'): it stays in the name (no guess; the AS list gives the room).
_CAP = "A-Z\u00c0-\u00d6\u00d8-\u00de"   # capitals, accented ones too ('\u00c9lodie')
PEDS_BED = re.compile(r"^\s*(?:(?P<unit>(?i:NICU|PICU))[\s#:-]*(?:(?P<un>\d{1,3})(?P<ul>[A-Da-d](?=\s))?)?(?:\s*-\s*)?(?=\s*[" + _CAP + r"(]|\s+[^\W\d_])"
                      r"|(?:(?i:room)\s*[#:]?\s*)?(?P<ward>\d{2,4})(?:\s*-\s*)?(?=\s*[" + _CAP + r"(]))")
# cell 0 labels: the patient name runs up to the first of these (glued to the name in the export). 'Cs' needs a
# separator after it ('Cs ID', 'Cs: ID', 'Cs. Dr X'; not 'CSF') and no '/' before it ('NVD/CS' is a delivery).
PEDS_LABEL = re.compile(r"(?=(?<!/)C[sS](?:[.:]\s*|\s+)(?=\S)|(?<!/)C[sS](?=ID(?![a-z]))|(?<![A-Za-z/])cs(?:[.:]\s*|\s+)(?=[A-Z])|(?<=[a-z])cs(?=ID(?![a-z]))|DOB\s*[:.]?\s*\d|DOA\s*[:.]?\s*\d|MRN\s*[:#.]?\s*\d"
                        r"|(?<!B)W(?:t|eight)?\s*:|Wt\s*\d|Weight\s*\d|(?<![A-Za-z])(?:weight|wt)\s*:?\s*\d"
                        r"|Mom\s+BG|Dad\s+BG|BW\s*:?\s*\d)")
PEDS_CS = re.compile(r"(?:(?<!/)C[sS](?:[.:]\s*|\s+|(?=ID(?![a-z])))|(?<![A-Za-z/])cs(?:[.:]\s*|\s+)(?=[A-Z])|(?:(?<=[a-z])|^)cs(?=ID(?![a-z])))")
# ID in a consult wherever it stands ('Cs Neuro, ID', 'Cs Neuro Dr X / ID Dr Y'); not 'IDA', 'Idris'
PEDS_ID_IN_CONSULT = re.compile(r"(?<![A-Za-z])(?:ID|Infectious)(?![A-Za-z])")
PEDS_DR = re.compile(r"\(?Dr\.?\s+(?=[A-Z])")
PEDS_DATE = re.compile(r"(?<!\d)(\d{1,2})[./-](\d{1,2})[./-](\d{4}|\d{2})(?!\d)")
PEDS_WEIGHT = re.compile(r"^(?:[Ww](?:t|eight)?|BW)\s*:?\s*(\d+(?:[.,]\d+)?)\s*(kg|grams?|gr|g)\b", re.I)
# a line break lost in the export: a lowercase letter, digit or closing bracket glued to a capitalised word
# ('D9Pediafer', 'SurnameDr'); two lowercase letters, a digit and a lowercase letter, or a bracket glued to an
# all-caps word ('Q4hNSS', ')UV'; 'nCPAP' stays); a lab unit glued to a word ('mg/LBlood'); a digit
# glued to an all-caps word that is not a unit ('D3UV', 'D3PARACETAMOL'; '0.5MG', '500MGS' stay); a frequency glued
# to the next word ('BIDMotilium', 'PRNADVIL'; 'PRNQ4h' stays). Route tokens are not split ('IVIG' stays).
GLUE = [re.compile(r"(?<=[a-z0-9)\]%])(?<!\bMc)(?<!\bMac)(?=[A-Z][a-z]{2,})"),
        re.compile(r"(?<=[a-z]{2}|\d[a-z])(?=[A-Z]{2,}\b)"), re.compile(r"(?<=[)\]])(?=[A-Z]{2,}\b)"),
        re.compile(r"(?<=/L)(?=[A-Z][a-z]{2,})"), re.compile(r"(?<=/dL)(?=[A-Z][a-z]{2,})"),
        re.compile(r"(?<=\d)(?!(?:MGS?|MCGS?|UGS?|GMS?|GR?|IU|MIU|MU|MLS?|CC|MEQ|MMOL|UNITS?|KG)\b)(?=[A-Z]{2,}[a-z]*\b)"),
        re.compile(r"(?<=\b(?:BID|TID|QID|PRN))(?=[A-Z][a-z]|[A-Z]{2,})")]
DAY_COUNTER = re.compile(r"\b(?:D|Day\s?)\d{1,3}(?![\d%.])")
ORPHAN_PER = re.compile(r"(?:(?<=[\s:(])|^)(?:/\s?(?:[kK][gG]|day|d|dose|m[lL]|ML|h|hr))+(?![a-z])")

# antimicrobial names: the toolkit's DRUG_SHORT (generic keys and short names) plus the paediatric and brand
# names the ward writes (a word that is a short name, a brand, or a 5+ letter prefix of a generic name)
PEDS_ABX_EXTRA = ["CEFOTAXIME", "OFLOXACIN", "NYSTATIN", "CEFIXIME", "CEFALEXIN", "CEPHALEXIN", "CLOXACILLIN",
                  "FLUCLOXACILLIN", "CEFPODOXIME", "CEFDINIR", "CEFACLOR", "CEFPROZIL", "ERYTHROMYCIN", "TOBRAMYCIN",
                  "POLYMYXIN", "VALACYCLOVIR", "SULBACTAM", "TAZOBACTAM", "CEFTAROLINE", "MUPIROCIN", "CHLORAMPHENICOL",
                  "NEOMYCIN", "NAFCILLIN", "ISONIAZID", "RIFAMPIN", "ETHAMBUTOL", "PYRAZINAMIDE", "FOSCARNET", "FUSIDIC",
                  "MICONAZOLE"]
PEDS_ABX_ALIAS = ["ampi", "gent", "genta", "vanc", "vanco", "mero", "piptazo", "tazocin", "cefotax",
                  "claforan", "rocephin", "klacid", "dalacin", "invanz", "zinnat", "zinacef", "zithromax", "flagyl",
                  "tavanic", "bactrim", "septrin", "septra", "augmentin", "tamiflu", "zovirax", "diflucan", "targocid",
                  "fortum", "maxipime", "tienam", "meronem", "cubicin", "zyvox", "ciproxin", "unasyn", "oflox", "amik",
                  "cefe", "ceftri", "ceftriax", "cipro", "doxy", "fluco", "vori", "posa", "caspo", "mica", "teico", "tige",
                  "linez", "dapto", "fosfo", "clinda", "azithro", "clarithro", "metro", "erta", "acyclo", "ganci",
                  "suprax", "keflex", "amoxil", "clamoxyl", "orelox", "ceclor", "cefzil", "fucidin", "ambisome",
                  "mycostatin"]
# a line that names a drug after these words is history or an allergy, not a running antimicrobial
ABX_NOT_RUNNING = re.compile(r"\b(?:allerg\w*|took|previously|prior(?:ly)?|h/o|history of|at home)\b", re.I)
ABX_RESET = re.compile(r"\b(?:on|now|started?|given|currently|then|today)\b", re.I)


def abx_mention_running(ln, k):
    """True when the drug named at k is running or planned, not an allergy, a history or a negation: the sentence
    before it (back to '.', ';', '(' or the line start) has no 'Allergy', 'Took', 'previously', 'prior', 'h/o',
    'at home' (unless a comma and then 'on', 'now', 'started', 'given' follow it), no 'no'/'not' right before it, and no 'allergy'
    right after it ('Penicillin allergy')."""
    b = max(ln.rfind(c, 0, k) for c in ".;(")
    ctx = ln[b + 1:k]
    neg = list(ABX_NOT_RUNNING.finditer(ctx))
    if neg and not re.search(r",[^,]*" + ABX_RESET.pattern, ctx[neg[-1].end():], re.I):
        return False  # 'Allergy to penicillin, on Ceftriaxone' runs; 'previously on Mero' does not
    if re.search(r"\b(?:no|not|nil|without)\s+$", ctx, re.I):
        return False
    m = re.match(r"[A-Za-z][A-Za-z-]*(?:[ /-]?(?:G|tazo|SMX)\b)?", ln[k:])
    return not re.match(r"\W*allerg", ln[k + (m.end() if m else 0):], re.I)
# non-antimicrobial drugs whose dose may be written in the status column (doses are stripped only near a drug)
STATUS_DRUGS = re.compile(r"\b(?:caffeine|phenobarb\w*|insulin|heparin|enoxaparin|lovenox|dexa\w*|hydrocortisone|methylpred\w*|"
                          r"solu-?medrol|prednis\w*|furosemide|lasix|morphine|fentanyl|midazolam|dopamine|dobutamine|"
                          r"(?:nor)?adrenaline|(?:nor)?epinephrine|milrinone|ibuprofen|advil|paracetamol|panadol|"
                          r"salbutamol|ventolin|ivig|konakion|surfactant|curosurf|keppra|levetiracetam)\b", re.I)


def _abx_vocab():
    from common import DRUG_SHORT
    gen = set(w.lower() for k, _ in DRUG_SHORT for w in re.split(r"[/ ]", k) if len(w) >= 5)
    gen |= set(w.lower() for w in PEDS_ABX_EXTRA)
    short = set(s.lower() for _, s in DRUG_SHORT) | set(PEDS_ABX_ALIAS)
    return gen, short


ABX_GEN, ABX_SHORT = _abx_vocab()
ABX_WORD = re.compile(r"[A-Za-z]{3,}")


def is_abx_word(w):
    """True when a word names an antimicrobial: a short name or brand, a generic name, a generic name with a suffix
    ('Piperacillin-Tazobactam' reads as two words, each one a generic), or a 5+ letter prefix of a generic name."""
    w = w.lower()
    if w in ABX_SHORT or w in ABX_GEN:
        return True
    if len(w) >= 5 and any(g.startswith(w) or w.startswith(g) for g in ABX_GEN):
        return True
    return False


# Doses never leave the parser (frequencies only, never a dose). A mass or unit amount or a range of them ('80-90
# mg/kg/day'), per kg or per dose or per day or not; a volume per kg; then the toolkit's own strip_doses. A unit
# followed by a number is a lab label ('CO2 22 Mg 2'); a concentration (per L, per dL, per 24 h, '%') is a lab value
# and is kept, also from strip_doses.
_NUM = r"(?:\d{1,3}(?: \d{3})+|\d+(?:[.,]\d+)?)"   # '50 000' too
_RANGE = r"(?:" + _NUM + r"\s?(?:-|–|to)\s?)?"
_UNITS = r"(?:mgkg|mg/kg|milligrams?|micrograms?|mgs?|mcgs?|µg|ugs?|grams?|gms?|g|gr|IU|MIU|MU|units?|meq|mmol|(?-i:U))"
_LEAD = r"(?:(?<![\w.])|(?<=\d[xX]))"   # '2x1g': the dose after 'x' is a dose too
PEDS_DOSE = re.compile(_LEAD + _RANGE + _NUM + r"\s?" + _UNITS + r"(?:\s?/\s?(?:kg|dose|day|d|24\s?h|h|hr|m2))*\b"
                       r"(?!\s*/\s*d?[lL](?![a-z]))(?!\s*%)(?!\s*\d)", re.I)
PEDS_VOL_KG = re.compile(r"(?<![\w.])" + _RANGE + _NUM + r"\s?(?:mls?|cc)\s?/\s?kg(?:\s?/\s?(?:day|d|dose|h|hr))*\b", re.I)
PEDS_VOL = re.compile(r"(?<![\w.])" + _RANGE + _NUM + r"\s?(?:mls?|cc)\b(?!\s*/)", re.I)
LAB_CONC = re.compile(r"\d+(?:[.,]\d+)?\s?(?:mg|g|mmol|meq|mcg|ug|(?-i:U|IU))\s?(?:/\s?d?[lL](?![a-z])|%)", re.I)
# per 24 h is a lab value only after a lab name and with no drug named in the line ('Protein 1.2 g/24h' stays;
# 'Vanco 500mg/24h' and a bare '1g/24h' are doses)
LAB_24H_NAME = re.compile(r"\b(?:protein\w*|albumin\w*|creat\w*|urin\w*|calcium|sodium|potassium|cortisol|catechol\w*|uric|"
                          r"oxalate|citrate|magnesium|phosph\w*|UPCR|collection)\b", re.I)
LAB_24H = re.compile(r"\d+(?:[.,]\d+)?\s?(?:mg|g|mmol|meq|mcg|ug)\s?/\s?24\s?h(?![a-z])", re.I)
PEN_G = re.compile(r"\bPen(?:icillin)?\s?G\b|\bPip[-/ ]?tazo\b|\bTMP[-/ ]?SMX\b", re.I)   # multi-part names
# a unit glued to a route or frequency ('1gIV'): a space goes in, so the route is kept when the dose goes
UNIT_ROUTE = re.compile(r"(?<=\d)((?:mgs?|mcgs?|gms?|g|IU|units?))(?=(?:IV|IM|PO|SC|OD|BID|TID|QID|Q\d))", re.I)


# a ratio or per-kg figure right after an antimicrobial name ('Augmentin 875/125', 'Bactrim 160/800', 'Vanco 15/kg');
# a pair of 1-2 digit numbers is a date ('Ceftriaxone 03/12') and stays
ABX_RATIO = re.compile(r"\s+(?:\d{3,}(?:[.,]\d+)?\s?/\s?\d+(?:[.,]\d+)?|\d+(?:[.,]\d+)?\s?/\s?\d{3,}(?:[.,]\d+)?|\d+(?:[.,]\d+)?\s?/\s?kg(?:\s?/\s?(?:dose|day|d|hr|h))*)"
                       r"(?:\s?(?:mgs?|mcgs?|g|ml|mL))?\b")


def strip_abx_ratio(s):
    for k in reversed(abx_starts(s)):
        m = re.match(r"[A-Za-z][A-Za-z-]*(?:\s?G\b)?", s[k:])
        e = k + (m.end() if m else 0)
        r = ABX_RATIO.match(s, e)
        if r:
            s = s[:e] + s[r.end():]
    return s


def peds_strip_doses(s, volumes=True):
    from common import strip_doses
    keep = []

    def hold(m):
        keep.append(m.group(0))
        return "\x00%d\x00" % (len(keep) - 1)
    s = UNIT_ROUTE.sub(r"\1 ", s)
    s = strip_abx_ratio(s)
    s = LAB_CONC.sub(hold, s)
    if not (STATUS_DRUGS.search(s) or PEN_G.search(s) or any(is_abx_word(w) for w in ABX_WORD.findall(s))):
        s = LAB_24H.sub(lambda m: hold(m) if LAB_24H_NAME.search(s[max(0, m.start() - 40):m.start()]) else m.group(0), s)
    s = PEDS_VOL_KG.sub("", s)
    s = PEDS_DOSE.sub("", s)
    if volumes:
        s = PEDS_VOL.sub("", s)
    s = strip_doses(s)
    s = re.sub(r"\x00(\d+)\x00", lambda m: keep[int(m.group(1))], s)
    s = ORPHAN_PER.sub("", s)
    s = re.sub(r"\(\s*[+-]?\s*\)", "", s)
    s = re.sub(r"\s+\)", ")", s)
    return re.sub(r"[ \t]{2,}", " ", s).strip()


def peds_strip_status(line):
    """The status column (exam, labs, urine output, imaging, cultures): doses are stripped only from the clauses that
    name a drug; lab values, urine output and weights stay ('UOP 3 cc/kg/h', 'Albumin 30 g/L', 'Hb 10g')."""
    parts = re.split(r"(;|(?<!\d),|,(?!\d))", line)
    out = []
    for p in parts:
        if STATUS_DRUGS.search(p) or PEN_G.search(p) or any(is_abx_word(w) for w in ABX_WORD.findall(p)):
            lead = " " if p.startswith(" ") else ""
            p = lead + peds_strip_doses(p, volumes=True)
        out.append(p)
    return re.sub(r"[ \t]{2,}", " ", "".join(out)).strip()


def peds_lines(cell):
    """The lines of a cell: real line breaks, else the glued capitals the export left."""
    out = []
    for ln in cell.split("\n"):
        ln = UNIT_ROUTE.sub(r"\1 ", ln)
        for g in GLUE:
            ln = g.sub("\n", ln)
        out += [x.strip() for x in ln.split("\n") if x.strip()]
    return out


def abx_starts(ln):
    """Starts of the antimicrobial names in a line (words, or 'Pen G'); a word glued to the previous name by '-' or
    '/' ('Piperacillin-Tazobactam') is the same drug."""
    st = [m.start() for m in ABX_WORD.finditer(ln) if is_abx_word(m.group(0)) and not re.search(r"[-/]$", ln[:m.start()])]
    st += [m.start() for m in PEN_G.finditer(ln)]
    return sorted(set(st))


# a second drug name after these words belongs to the same line ('switch to Cefixime', 'from X to Y', 'X and Y')
ABX_LINK = re.compile(r"(?:\bto|\bthen|\bfrom|\binto|\bvs\.?|\bor|->|\u2192|\binstead of|\bwith|\band|\bplus|\+)\s*$", re.I)


def peds_abx(meds_lines):
    """Antimicrobial lines of the medication column (unlabelled: '<Drug> <dose> Q<n>h D<day>' among TPN, vitamins,
    caffeine). A line runs from its start (the words before the drug: 'Stopped', 'D/C', 'Hold', 'Plan to start') to
    the next antimicrobial name or the end of the line, so trailing words stay ('D5 stopped', 'D3 - D/C today', 'D7
    then switch to Cefixime PO'); two drugs on one line give two lines ('Ampicillin D3 Gentamicin D3') unless a
    linking word joins them ('to', 'then', 'from', 'and', ...). Doses stripped. A line where the first drug follows
    'Allergy', 'Took', 'previously', 'prior', 'h/o', 'at home' or 'no' is left out, mention by mention
    (abx_mention_running)."""
    out = []
    for ln in meds_lines:
        st = abx_starts(ln)
        if not st:
            continue
        run_ = [k for k in st if abx_mention_running(ln, k)]
        cuts = [0] + [k for k in run_ if k != st[0] and not ABX_LINK.search(ln[:k])]  # a history mention never cuts
        for a, b in zip(cuts, cuts[1:] + [len(ln)]):
            ks = [k for k in st if a <= k < b]
            if not ks or not any(abx_mention_running(ln, k) for k in ks):
                continue  # this part names only an allergy, a history or a negated drug
            if not abx_mention_running(ln, ks[0]):
                a = next(k for k in ks if abx_mention_running(ln, k))
            seg = peds_strip_doses(ln[a:b]).strip(" ,;/.")
            if seg:
                out.append(seg)
    return out


def norm_date(s):
    """dd/mm/yyyy (or dd.mm.yy); a date valid only month-first (US) is read month-first; a 3-digit year or an
    impossible date gives None."""
    import datetime as _dt
    m = PEDS_DATE.search(s or "")
    if not m:
        return None
    d, mo, y = (int(x) for x in m.groups())
    y = 2000 + y if y < 100 else y
    for dd, mm in ((d, mo), (mo, d)):
        try:
            _dt.date(y, mm, dd)
            return "%02d/%02d/%04d" % (dd, mm, y)
        except ValueError:
            continue
    return None


def age_years(dob, ref):
    """Whole years from dob to ref (dd/mm/yyyy strings), else None."""
    import datetime as _dt
    try:
        a = _dt.date(*reversed([int(x) for x in dob.split("/")]))
        b = _dt.date(*reversed([int(x) for x in ref.split("/")]))
    except (ValueError, AttributeError, TypeError):
        return None
    if b < a:
        return None
    return b.year - a.year - ((b.month, b.day) < (a.month, a.day))


def weight_text(kg):
    """A weight that can never read as a dd.mm date or a dose: grams spelt out below 10 kg or when not whole."""
    if kg < 10 or kg != int(kg):
        return "%d grams" % round(kg * 1000)
    return "%d kg" % kg


def peds_bed(head):
    """(room, section, rest of cell 0). NICU n / PICU n / a 3-digit ward room; a 2-digit token is a truncated room
    and a 4-digit token an unreadable one (room '?'); a unit number of 3+ digits gives the unit alone; no token: '?'."""
    m = PEDS_BED.match(head)
    if not m:
        return "?", "Pediatrics (no bed)", head
    rest = head[m.end():]
    if m.group("unit"):
        un = (m.group("un") or "").lstrip("0")  # 'NICU 02' = NICU2; 'NICU 0' and 3+ digits: the unit alone, no bed
        un = un if len(un) <= 2 else ""
        room = parse_bed("%s%s%s" % (m.group("unit").upper(), un, (m.group("ul") or "").upper() if un else ""))[0]
        return room, m.group("unit").upper(), rest
    num = m.group("ward")
    if len(num) == 3:
        return parse_bed(num)[0], "Paediatric ward", rest
    if len(num) == 2:
        return "?", "Paediatric ward (bed token truncated)", rest
    return "?", "Pediatrics (bed token unreadable)", rest


def peds_head(raw0):
    """Cell 0 -> fields. The name runs up to the first label or 'Dr'; the attending is the first 'Dr' outside a
    consult; consults are the 'Cs' segments ('Cs ID Dr X' -> 'ID Dr X', 'Cs IDDr X' -> 'ID Dr X')."""
    head = unescape(raw0).replace("\n", " ")
    room, section, rest = peds_bed(head)
    segs = PEDS_LABEL.split(rest)
    first = segs[0]
    md = PEDS_DR.search(first)
    name = first[:md.start()] if md else first
    name = re.sub(r"^[\d\s.,:;-]+(?:k?g\b|grams?\b)?", "", name.replace("(", " ").replace(")", " "))
    attending = first[md.start():].strip() if md else ""
    f = {"room": room, "section": section, "name": re.sub(r"\s+", " ", name).strip(" .-:,"),
         "attending": attending, "consults": [], "dob": None, "doa": None, "mrn": None, "weight_kg": None, "flags": []}
    for s in segs[1:]:
        s = s.strip()
        lead = ""
        mc = PEDS_CS.match(s)
        if mc:
            c = re.sub(r"(?<=[A-Za-z])(?=Dr\.?\s)", " ", s[mc.end():]).strip(" .,:")
            if c:
                f["consults"].append(c)
            continue
        m = re.match(r"(DOB|DOA)\s*[:.]?\s*(\d{1,2}[./-]\d{1,2}[./-]\d{2,4})", s)
        if m:
            f[m.group(1).lower()] = norm_date(m.group(2)); lead = s[m.end():]
        else:   # a DOA without its year: its own field, read only by match.same_stay (Chris 19.12.2026); nothing else changes
            mn = re.match(r"DOA\s*[:.]?\s*(\d{1,2}[./-]\d{1,2})(?![./-]?\d)", s)
            if mn:
                f["doa_noyear"] = mn.group(1)
        mm = re.match(r"MRN\s*[:#.]?\s*(\d{2,4}(?:[ -]\d{2,4}){1,3}(?![\d/.])|\d+)", s)
        if mm:
            dg = re.sub(r"[ -]", "", mm.group(1))
            if 5 <= len(dg) <= 9:
                f["mrn"] = dg
            else:
                f["flags"].append("MRN with %d digits not read" % len(dg))
            lead = s[mm.end():]
        mw = PEDS_WEIGHT.match(s)
        if mw:
            v = float(mw.group(1).replace(",", "."))
            if mw.group(2).lower() != "kg":
                v = v / 1000.0
            f["weight_kg"] = round(v, 3)
            lead = s[mw.end():]
        md = PEDS_DR.search(lead)
        if md and not f["attending"]:
            f["attending"] = lead[md.start():].strip()
    f["head"] = head
    return f


PEDS_ID_OFF = r"(?:aware|informed|signed\s*off|off|D/?C|d/c|stopp?ed|stop|done|cleared)\b"


def peds_id_consulted(sep_head, consults):
    """ID consult for this doc, from its cell 0 consults only (the adult docs' id_consulted is not used here, so the
    guards hold): ID or an ID attending's name anywhere in a consult ('Cs ID', 'Cs Neuro, ID', 'Cs Neuro Dr X / ID
    Dr Y', 'Cs Dr <ID attending>'), not inside brackets ('Cs Endo (ID stopped)'), not after D/C, stopped, signed
    off or no, and not followed by signed off, off, D/C, aware, stopped ('Cs ID signed off', 'Cs ID (off)', 'Cs Endo,
    ID stopped'). 'NVD/CS', 'C/S', 'CSF' make no consult; 'IDA', 'Idris' are not ID. `sep_head` is kept for callers."""
    pat = re.compile(r"(?<![A-Za-z])(?:ID|Infectious)(?![A-Za-z])|(?:Dr\.?\s*)?" + ATTENDINGS, re.I)

    def tags(c):
        for m in pat.finditer(c):
            if m.group(0).lower() in ("id",) and m.group(0) != "ID":
                continue  # 'Id', 'id' are not the ID service
            if c.count("(", 0, m.start()) > c.count(")", 0, m.start()):
                continue  # inside brackets: a note
            if re.search(r"(?:D/?C|stopp?ed|signed\s*off|\bno)\s*$", c[:m.start()], re.I):
                continue
            if re.match(r"\s*[(,:-]?\s*" + PEDS_ID_OFF, c[m.end():], re.I):
                continue
            return True
        return False
    return any(tags(c) for c in consults)


def peds_is_patient(f):
    """A patient row states an MRN, a DOB or a DOA, or sits in a NICU / PICU / 3-digit bed; a banner or a bare
    2-digit token ('12 beds occupied') does not."""
    return bool(f["mrn"] or f["dob"] or f["doa"] or f["room"] != "?" or f["section"] in ("NICU", "PICU")) \
        and len(re.findall(r"[A-Za-z]{2,}", f["name"])) >= 1


def _date_key(seg, ref):
    """Newest date written in a line as (y, m, d); a date without a year takes the year of `ref` (the DOA), the next
    year when it falls more than 6 months before the DOA month (a January line in a December admission)."""
    ry, rm = (int(ref[6:]), int(ref[3:5])) if ref else (0, 0)
    best = (0, 0, 0)
    for d, m, y in re.findall(r"(?<!\d)(\d{1,2})[./](\d{1,2})(?:[./](\d{4}|\d{2}))?(?!\d)", seg):
        d, m = int(d), int(m)
        if not (1 <= m <= 12 and 1 <= d <= 31):
            continue
        if y:
            yy = int(y) + (2000 if len(y) == 2 else 0)
        else:
            yy = ry + (1 if ry and m < rm - 6 else 0)
        best = max(best, (yy, m, d))
    return best


def parse_peds_rows(text, doc=PEDS_DOC, stats=None):
    """Rows of the Pediatrics Handoff in the shape parse_rows gives, plus dob, age_years, attending, weight_kg.
    The DOB is never in the row text or dated lines (it would read as a fresh date); the age at admission is, first,
    and the weight is written so that it cannot read as a date. A row's `group` is not authoritative: match.py takes
    the group from parse_bed(room)."""
    rows, skipped = [], 0
    for line in text.split("\n"):
        if not line.startswith("|"):
            continue
        raw = [flatten_cell(c) for c in split_row(line)[1:-1]]
        if len(raw) < 2 or ":-:" in raw[0] or not raw[0].strip():
            continue
        raw = (raw + [""] * 5)[:5]
        f = peds_head(raw[0])
        if not peds_is_patient(f) or not any(unescape(c).strip() for c in raw[1:]):
            skipped += 1
            continue  # the nursery banner and any other full-width row
        L = [peds_lines(unescape(c)) for c in raw]  # the glue split never cuts a dose from its unit
        abx = peds_abx(L[3])
        age = age_years(f["dob"], f["doa"]) if f["dob"] and f["doa"] else None
        wt = weight_text(f["weight_kg"]) if f["weight_kg"] else None
        other = []
        if age is not None:
            other.append("Age at admission: %d yo (from the DOB)" % age)
        if wt:
            other.append("Weight: %s" % wt)
        c = {"OTHER": "; ".join(other),
             "HDR": " / ".join(peds_strip_doses(x) for x in L[1]),
             "ACTIVE": " / ".join(peds_strip_status(x) for x in L[2]),
             "MEDS": " / ".join(peds_strip_doses(x) for x in L[3]),
             "ABX": " / ".join(abx),
             "PENDINGS": " / ".join(peds_strip_doses(x) for x in L[4])}
        c = {k: re.sub(r"(?: / )+", " / ", " / ".join(x for x in v.split(" / ") if x.strip())) for k, v in c.items()}
        c = {k: v.strip(" /") for k, v in c.items() if v.strip(" /")}
        text_all = "\n".join("%s: %s" % (k, v) for k, v in c.items())
        dated = ["DOA: %s" % f["doa"]] if f["doa"] else []
        cand = []
        for k in ("HDR", "ACTIVE", "MEDS", "PENDINGS"):
            for seg in (c.get(k) or "").split(" / "):
                if DATE_RE.search(seg) and len(seg.strip()) > 8:
                    cand.append(seg.strip()[:300])
        # keep the 14 lines with the newest dates (the year counted), in their order
        keep = set(sorted(range(len(cand)), key=lambda i: _date_key(cand[i], f["doa"]), reverse=True)[:14])
        dated += [s for i, s in enumerate(cand) if i in keep]
        consults = f["consults"][:6]
        att = peds_strip_doses(f["attending"])  # cell 0 text reaches the packets: no dose there either
        sep_head = PEDS_LABEL.sub(" ", f["head"])
        rows.append({"doc": doc, "section": f["section"], "room": f["room"],
                     "group": parse_bed(f["room"])[1] if f["room"] != "?" else "Paeds",  # display only, not authoritative
                     "name": f["name"][:60], "doa": f["doa"], "dob": f["dob"], "age_years": age, "mrn": f["mrn"],
                     "weight_kg": f["weight_kg"], "weight": wt, "flags": f["flags"],
                     "attending": att[:80], "uc": att[:80], "consults": [peds_strip_doses(x) for x in consults],
                     "id_consult": peds_id_consulted(sep_head, consults),
                     "uc_id": uc_is_id(re.sub(r"\(.*$", "", f["attending"]), ""),  # the first attending only, never a co-attending
                     "cells": c, "text": text_all[:8000], "dated_lines": dated, **({"doa_noyear": f["doa_noyear"]} if f.get("doa_noyear") else {})})
    if stats is not None:
        stats["skipped"] = skipped
    return rows


def read_failed(rows, table_lines):
    """A read that looks failed (05.12.2026): no patient row, or over 20 table lines with fewer patient rows than a
    quarter of them. run.py prep makes it a [note] run item; match.py leaves the doc out of the per-doc guard."""
    return not rows or (table_lines > 20 and rows * 4 < table_lines)


DOC_SLOTS = ["floors", "icu", "cardio", "neuro", "peds"]
SLOT_DOC = {"floors": "floors", "icu": "icu", "cardio": "cardio", "neuro": "neuro", "peds": PEDS_DOC}


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]; probe = "--probe" in sys.argv
    statsp = next((a.split("=", 1)[1] for a in sys.argv[1:] if a.startswith("--stats=")), None)
    if len(args) not in (5, 6):
        sys.exit(__doc__)
    ndocs = len(args) - 1  # 4 docs + out (the old call) or 5 docs + out (with the Pediatrics Handoff)
    ins = dict(zip(DOC_SLOTS, args[:ndocs])); outp = args[ndocs]
    allrows, report, stats = [], [], {}
    for doc, path in ins.items():
        text = load_text(path)
        if text is None:
            report.append("%s=missing" % doc); stats[doc] = {"status": "missing", "rows": 0, "table_lines": 0}; continue
        st = {}
        rows = parse_peds_rows(text, PEDS_DOC, st) if doc == "peds" else parse_rows(text, doc)
        allrows += rows
        report.append("%s=%d" % (doc, len(rows)))
        pipe = sum(1 for l in text.split("\n") if l.startswith("|"))
        stats[doc] = {"status": "failed" if read_failed(len(rows), pipe) else "read", "rows": len(rows), "table_lines": pipe}
        if probe:
            print("PROBE %s: %d chars, %d lines, %d table lines, %d patient rows, rooms found %d, sections %s" % (
                doc, len(text), text.count("\n"), pipe, len(rows), sum(1 for r in rows if r["room"] != "?"),
                sorted({r["group"] for r in rows})))
            if doc == "peds":
                print("PROBE peds: sections %s, with MRN %d, with DOB %d, abx lines %d, non-patient rows skipped %d, row flags %d" % (
                    {s: sum(1 for r in rows if r["section"] == s) for s in sorted({r["section"] for r in rows})},
                    sum(1 for r in rows if r["mrn"]), sum(1 for r in rows if r["dob"]),
                    sum(len(r["cells"].get("ABX", "").split(" / ")) for r in rows if r["cells"].get("ABX")), st.get("skipped", 0),
                    sum(len(r.get("flags") or []) for r in rows)))
    for s in DOC_SLOTS:
        stats.setdefault(s, {"status": "missing", "rows": 0, "table_lines": 0})
    jdump(allrows, outp)
    if statsp:
        jdump(stats, statsp)
    print("wards: %d rows (%s); with abx cell %d, with dated lines %d, ID consult tagged %d" % (
        len(allrows), ", ".join(report), sum(1 for r in allrows if r["cells"].get("ABX")),
        sum(1 for r in allrows if r["dated_lines"]), sum(1 for r in allrows if r["id_consult"])))


if __name__ == "__main__":
    main()
