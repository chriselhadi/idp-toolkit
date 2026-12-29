#!/usr/bin/env python3
"""AMS row-block refresh for Chris's own patients (agreed 30.09.2026).

  ams_rows.py <ams_spill.json|ams.xlsx> <state_new.json> <outdir> --date YYYY-MM-DD [--fellow CH]
              [--census out/census.json] [--edits in/edits.json]

With --census and/or --edits the blocks are built by ams_blocks.build_block (the same builder the app's daily file
uses): empty age, CrCl and admission cells are filled from the AS list, and the edits made in the app are applied,
so the book holds every update made in the app since the last run.

For every patient on today's census whose fellow is --fellow, find their CURRENT entry in the AMS
workbook (latest sheet, last entry of the matching block; an entry already shaded orange is still
used, with a note to check whether a new entry is needed; no entry at all gives a drafted new one),
copy it cell for cell over columns A:AH, and fill in what the
run learnt since: room, new antibiotic rows (drug, route, frequency, start, end; never a dose),
stop dates on open antibiotic rows, new culture results, new issues, and dated plan lines from
`updates`. Existing cells are reproduced as displayed and never rewritten except an empty or
"Ongoing" stop date. Added or changed cells are shaded pale green; other cells keep the sheet's own
fill. Output: <outdir>/AMS_rows_<YYYY-MM-DD>.xlsx (sheet "AMS rows": per patient a title line, the
AMS header row, then the block, columns aligned with the AMS sheet so rows paste straight across;
sheet "Summary": where each block sits and what changed). Delivered to Chris in the run session,
never by email. Prints counts and the file path only.
"""
import sys, os, io, re, json, base64, datetime, colorsys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import current_doa, before_doa  # noqa: E402
from match import one_liner_age  # noqa: E402
import datamodel as _dm  # noqa: E402  stage 2 (10.12.2026): the current regimen of a line with a regimen change
_dt = datetime

COLS = 34  # A..AH
C_PLAN, C_PDATE, C_FELLOW, C_NAME, C_MRN, C_AGE, C_ROOM = 3, 4, 2, 5, 6, 7, 8
C_ADM, C_CONS, C_ISSUES, C_IND, C_ABX, C_START, C_END, C_CX = 12, 13, 16, 21, 22, 23, 24, 30
C_LASTHOSP, C_ABXHIST = 17, 18  # earlier stays (< this admission's DOA) go only here (02.11.2026)
GREEN = "#d9f2d0"
HDR = "#d9d9d9"
MONTHS = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6, "jul": 7, "aug": 8,
          "sep": 9, "oct": 10, "nov": 11, "dec": 12}

DRUGS = [  # canonical, display name, regex on lower-case AMS text
    ("pip", "Piperacillin-tazobactam", r"pip|tazo"),
    ("mero", "Meropenem", r"mero"),
    ("imi", "Imipenem", r"imip|tienam"),
    ("erta", "Ertapenem", r"erta|invanz"),
    ("vanco", "Vancomycin", r"vanc"),
    ("teico", "Teicoplanin", r"teic|targo"),
    ("linez", "Linezolid", r"linez|zyvox"),
    ("dapto", "Daptomycin", r"dapto"),
    ("amik", "Amikacin", r"amik"),
    ("genta", "Gentamicin", r"genta"),
    ("tige", "Tigecycline", r"tige"),
    ("cipro", "Ciprofloxacin", r"cipro"),
    ("levo", "Levofloxacin", r"levo|tava"),
    ("moxi", "Moxifloxacin", r"moxi|avalox"),
    ("zavi", "Ceftazidime-avibactam", r"zavi|avibac"),
    ("zerbaxa", "Ceftolozane-tazobactam", r"zerbax|ceftoloz"),
    ("ceftaz", "Ceftazidime", r"ceftaz(?!.*avib)|fortum|\bcefta\b"),
    ("ceft", "Ceftriaxone", r"ceftriax|rocephin"),
    ("cefep", "Cefepime", r"cefep|maxipim"),
    ("cefaz", "Cefazolin", r"cefaz|kefzol"),
    ("cefurox", "Cefuroxime", r"cefurox|zinnat"),
    ("augmentin", "Amoxicillin-clavulanate", r"augment|clav"),
    ("ampi", "Ampicillin", r"ampic|\bampi\b"),
    ("amoxi", "Amoxicillin", r"amoxi(?!.*clav)"),
    ("clinda", "Clindamycin", r"clinda|dalacin"),
    ("flagyl", "Metronidazole", r"flagyl|metro"),
    ("azithro", "Azithromycin", r"azith|zithro|\bazi\b"),
    ("clarithro", "Clarithromycin", r"clarith"),
    ("doxy", "Doxycycline", r"doxy"),
    ("bactrim", "Trimethoprim-sulfamethoxazole", r"bactrim|cotrim|tmp.?smx"),
    ("colistin", "Colistin", r"colist"),
    ("fosfo", "Fosfomycin", r"fosfo"),
    ("aztreo", "Aztreonam", r"aztreo|azactam"),
    ("fluco", "Fluconazole", r"fluco|diflucan"),
    ("vori", "Voriconazole", r"vori|vfend"),
    ("posa", "Posaconazole", r"posa"),
    ("isavu", "Isavuconazole", r"isavu|cresemba"),
    ("caspo", "Caspofungin", r"caspo|cancidas"),
    ("ecalta", "Anidulafungin", r"ecalta|anidul"),
    ("mica", "Micafungin", r"micaf|mycamine"),
    ("ampho", "Amphotericin B", r"ampho|ambisome"),
    ("valtrex", "Valaciclovir", r"valac|valtrex"),
    ("acyclo", "Aciclovir", r"acyc|acic|zovirax"),
    ("ganci", "Ganciclovir", r"ganc|cymeven"),
    ("valganci", "Valganciclovir", r"valgan|valcyte"),
    ("remdes", "Remdesivir", r"remde"),
    ("fucid", "Fusidic acid", r"fucid|fusid"),
    ("nysta", "Nystatin", r"nysta|mycostat"),
    ("itra", "Itraconazole", r"itra|sporanox"),
    ("oselta", "Oseltamivir", r"oselt|tamiflu|flumivir"),
    ("rifa", "Rifampicin", r"rifam"),
    ("nitrofur", "Nitrofurantoin", r"nitrof|macrob|furadant"),
]
DISPLAY = {k: d for k, d, _ in DRUGS}
RX = [(k, re.compile(r)) for k, _, r in DRUGS]


def canon(text):
    t = (text or "").lower()
    for k, rx in RX:
        if rx.search(t):
            return k
    w = re.sub(r"[^a-z]", "", t)
    return w[:5] or None


# ---------------------------------------------------------------- workbook
def load(p):
    import openpyxl
    if p.endswith(".json"):
        d = json.load(open(p))
        return openpyxl.load_workbook(io.BytesIO(base64.b64decode(d["content"])))
    return openpyxl.load_workbook(p)


def rgb(c):
    f = c.fill
    if not f or not f.fill_type or f.fgColor is None or f.fgColor.type != "rgb":
        return None
    v = f.fgColor.rgb or ""
    return v[-6:].upper() if len(v) >= 6 else None


def is_orange(h):
    if not h:
        return False
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    hh, ss, vv = colorsys.rgb_to_hsv(r, g, b)
    return 15 / 360 <= hh <= 45 / 360 and ss >= 0.45 and vv >= 0.6


def sheet_rank(title):
    t = title.lower()
    y = int(re.search(r"(20\d\d)", t).group(1)) if re.search(r"20\d\d", t) else 2026
    m = max([v for k, v in MONTHS.items() if k in t] or [0])
    return (y, m)


def norm(s):
    return " ".join(re.sub(r"[^a-z ]", " ", (s or "").lower()).split())


def shown(c):
    """The cell as Excel displays it (dates through the cell's own number format)."""
    v = c.value
    if v is None:
        return ""
    if isinstance(v, (datetime.datetime, datetime.date)):
        f = (c.number_format or "").lower().replace("\\", "").replace('"', "")
        if "general" in f or not re.search(r"[dmy]", f):
            f = "mm/dd/yy"
        py = ""
        for tok in re.findall(r"y+|m+|d+|[^ymd]+", f.split(";")[0]):
            if tok[0] == "y":
                py += "%Y" if len(tok) >= 4 else "%y"
            elif tok[0] == "m":
                py += "%b" if len(tok) == 3 else ("%B" if len(tok) > 3 else "%m")
            elif tok[0] == "d":
                py += "%d" if len(tok) <= 2 else "%a"
            else:
                py += re.sub(r"[^/.\- ]", "", tok)
        try:
            return v.strftime(py or "%m/%d/%y")
        except Exception:
            return v.strftime("%m/%d/%y")
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def name_match(a, b):
    """Same patient by name: surname equal and first names alike (Suzane/Suzanne, Mohammad/Mohamad)."""
    ta, tb = norm(a).split(), norm(b).split()
    if not ta or not tb:
        return False
    if norm(a) == norm(b):
        return True
    def sim(x, y):
        x, y = re.sub(r"(.)\1", r"\1", x), re.sub(r"(.)\1", r"\1", y)
        x, y = x.replace("ou", "u").replace("ey", "i"), y.replace("ou", "u").replace("ey", "i")
        return x == y or (len(x) > 3 and len(y) > 3 and (x.startswith(y) or y.startswith(x)))
    return sim(ta[0], tb[0]) and sim(ta[-1], tb[-1])


def index_entries(wb):
    """(rank, sheet, first_row, last_row, rows) for every patient entry, latest sheet first."""
    sheets = sorted([ws for ws in wb.worksheets if "main sheet" in ws.title.lower()],
                    key=lambda w: sheet_rank(w.title), reverse=True)
    out = []
    for ws in sheets:
        rows = list(ws.iter_rows(min_row=1, max_row=ws.max_row, max_col=COLS))
        reds = [i + 1 for i, row in enumerate(rows) if sum(rgb(c) == "FF0000" for c in row[:14]) >= 6]
        edges = [1] + reds + [len(rows) + 1]
        for a, b in zip(edges, edges[1:]):
            starts = [r for r in range(a + 1, b) if (rows[r - 1][C_NAME - 1].value or rows[r - 1][C_MRN - 1].value)
                      and not is_header_row(rows[r - 1])]
            for i, s in enumerate(starts):
                limit = (starts[i + 1] - 1) if i + 1 < len(starts) else b - 1
                out.append((ws, s, entry_end(rows, s, limit), rows))
    return out


BLANK_RUN = 3  # this many fully empty rows in a row end an entry


def is_blank_row(row):
    return not any(c.value not in (None, "") for c in row[:COLS])


def is_header_row(row):
    v = str(row[C_NAME - 1].value or "").lower()
    return "pt name" in v or "patient name" in v


def entry_end(rows, s, limit):
    """Last row of the entry starting at row s (1-based), at most limit: it ends before BLANK_RUN consecutive fully
    empty rows or a repeated header row, and never ends on an empty row (26.10: an entry followed by ~780 empty rows
    was read as rows 1378-2165)."""
    e, run = s, 0
    for r in range(s + 1, limit + 1):
        row = rows[r - 1]
        if is_blank_row(row):
            run += 1
            if run >= BLANK_RUN:
                break
            continue
        if is_header_row(row):
            break
        e, run = r, 0
    return e


def find_entry(entries, mrn, names):
    best = None
    for ws, s, e, rows in entries:
        r0 = rows[s - 1]
        m = str(r0[C_MRN - 1].value or "").split(".")[0].strip()
        n = str(r0[C_NAME - 1].value or "")
        hit = (mrn and m == mrn) or (any(name_match(n, x) for x in names) and (not mrn or not m.isdigit() or m == mrn))
        if hit:
            if best is None or (best[0] is ws and s > best[1]):
                best = (ws, s, e, rows)
            elif best[0] is not ws:
                break
    return best


# ---------------------------------------------------------------- state side
DATE = re.compile(r"(\d{1,2})[/.](\d{1,2})")


def ddmm(s):
    m = DATE.search(s or "")
    return (int(m.group(1)), int(m.group(2))) if m else None


def date_variants(d):
    a, b = d
    return {"%02d/%02d" % (a, b), "%d/%d" % (a, b), "%02d.%02d" % (a, b), "%d.%d" % (a, b),
            "%d/%02d" % (a, b), "%02d/%d" % (a, b), "%d.%02d" % (a, b)}


def parse_abx(line):
    """'Pip IV q6h 18/09-25/09' -> dict(drug, route, freq, start, end, open)."""
    head = line.split("(")[0]
    toks = head.split()
    if not toks:
        return None
    # review round 4 (10.12.2026): the one route set (datamodel), so a changed and an unchanged line read the same routes
    route = next((t for t in toks[1:4] if _dm.route_code(t)), "")
    route = "topical" if _dm.route_code(route) == "TOP" else route
    freq = next((t for t in toks[1:5] if re.fullmatch(r"(q\d+h|OD|BID|TID|QID|x\d|once|weekly)", t, re.I)), "")
    ranges = re.findall(r"~?(\d{1,2}/\d{1,2})(?:\s*-\s*(\d{1,2}/\d{1,2})?|\b)", head)
    if not ranges:
        return None
    if re.match(r"\S+(?: \S+){0,2} \?-~?\d", head):   # '?-22/12': stopped, start not known; the date is the end
        ranges[0] = ("", ranges[0][0])
    start = next((r[0] for r in ranges if r[0]), "")   # '?-20/12, 24/12-' (restarted): the start that is known
    dash_open = bool(re.search(r"\d{1,2}/\d{1,2}\s*-\s*$", head.strip())) or bool(re.search(r"\d/\d{1,2}-\s*(\(|$)", line))
    end = ranges[-1][1] or ("" if dash_open else (ranges[-1][0] if re.search(r"x1|once", head, re.I) else ""))
    if _dm.dates_only_line(line) != line:
        # stage 2 (10.12.2026): a line with a regimen change gives the current regimen's frequency (datamodel), not
        # whichever token this regex meets first; the frequency does not depend on the dates, so any reference day does
        rec = _dm.parse_abx(line, _dt.date.today())
        freq = rec["freq"] or freq
        cur = [sg for sg in rec["segments"] if not sg["single"]]
        if cur and cur[-1]["route"]:       # review round 3: the route of the current regimen too (TOP is written topical)
            route = "topical" if cur[-1]["route"] == "TOP" else cur[-1]["route"]
    return dict(drug=toks[0], route=route.upper() if route.lower() != "topical" else "topical",
                freq=freq, start=start, end=end, open=not end)


def near(x, y):
    try:
        return abs((datetime.date(2026, x[1], x[0]) - datetime.date(2026, y[1], y[0])).days) <= 3
    except Exception:
        return False


def issue_head(dx):
    h = (dx or "").split("|")[0].strip()
    return h[:120]


def indication(dx):
    """Column U: the diagnosis sentence without its trailing (dd/mm), (prior) or (undated) (S5)."""
    return re.sub(r"\s*\((\d{1,2}/\d{1,2}|prior|chronic|undated)\)\s*$", "", issue_head(dx))[:80]


def full_date(s, today):
    """'01/09' -> '01/09/26': the sheet writes dd/mm/yy (S5). The year puts the date at most 31 days ahead of today."""
    d = ddmm(s or "")
    if not d:
        return s or ""
    for y in (today.year, today.year - 1):
        try:
            v = datetime.date(y, d[1], d[0])
        except ValueError:
            return s
        if v <= today + datetime.timedelta(days=31):
            return v.strftime("%d/%m/%y")
    return s


SPECIMEN = [(r"\bucx\b|urine", "Urine"), (r"\bbcx\b|blood", "Blood"), (r"\bspx\b|sputum", "Sputum"),
            (r"\bdta\b", "Deep tracheal aspirate"), (r"\bbal\b", "Bronchoalveolar lavage"),
            (r"\bpf\b|pleural", "Pleural fluid"), (r"\brs\b|rectal", "Rectal swab"), (r"\bns\b|nasal", "Nasal swab"),
            (r"\baxs\b|axill", "Axillary swab"), (r"\bss\b|stool", "Stool"), (r"\bcsf\b", "CSF"),
            (r"\bkt\b|\btip\b|catheter", "Catheter tip"), (r"wound", "Wound"), (r"\bpus\b", "Pus"),
            (r"drain", "Drain fluid"), (r"ascit", "Ascitic fluid"), (r"tissue|bone", "Tissue")]


def split_micro(m, today):
    """A micro line ('04/09 UCx E.coli ESBL') -> the sheet's four culture cells AD/AE/AF/AG (S5)."""
    toks = (m or "").split(None, 2)
    when = full_date(toks[0], today) if toks and ddmm(toks[0]) else ""
    spec_tok = toks[1] if len(toks) > 1 else ""
    rest = toks[2] if len(toks) > 2 else ""
    spec = next((name for rx, name in SPECIMEN if re.search(rx, spec_tok.lower())), spec_tok)
    low = rest.lower()
    status = "Pending" if re.search(r"\bpend", low) else "Preliminary" if _dm.UNSIGNED.search(low) or re.search(r"gram|flagged", low) else "Final"
    result = re.sub(r"\b(pending|pend|prelim(inary)?|final)\b[:,]?", "", rest, flags=re.I).strip(" ,;:") or \
        ("Pending" if status == "Pending" else "-")
    result = re.sub(r"\bneg\b", "No growth", result, flags=re.I)
    groups = {"R": [], "S": []}
    pat = re.compile(r"\b([SR]) ((?:[A-Z][\w-]+)(?:\s*[/,]\s*[A-Z][\w-]+)*)")
    for sr, drugs in pat.findall(rest):
        groups[sr] += [d.strip() for d in re.split(r"[/,]", drugs) if d.strip()]
    first = pat.search(rest)
    if first:
        result = rest[:first.start()].strip(" ,;:") or result
    parts = ["%s: %s" % (k, ", ".join(groups[k])) for k in ("R", "S") if groups[k]]
    ast = "; ".join(parts) if parts else "-"
    return ("%s %s" % (when, spec)).strip(), status, result, ast


ABBR = [(r"\bbcx\b", "blood culture"), (r"\bucx\b", "urine culture"), (r"\bcx\b", "culture"),
        (r"\bbal\b", "bronchoalveolar"), (r"\bcsf\b", "cerebrospinal"), (r"\bua\b", "urinalysis"),
        (r"\bsa\b", "stool analysis"), (r"\bpcr\b", "pcrx")]


def words(s):
    s = (s or "").lower()
    for a, b in ABBR:
        s = re.sub(a, b, s)
    return {w for w in re.findall(r"[a-z]{4,}", s)
            if w not in ("with", "from", "negative", "positive", "pending", "sets", "since", "none", "done")}


# ---------------------------------------------------------------- build one block
class Block:
    def __init__(self, cells, fills, origin):
        self.cells = cells      # list of rows, each a list of 34 strings
        self.fills = fills      # original fills (hex or None)
        self.changed = set()    # (r, c) 0-based
        self.orig_len = len(cells)
        self.origin = origin
        self.log = []

    def ensure(self, r):
        while len(self.cells) <= r:
            self.cells.append([""] * COLS)
            self.fills.append([None] * COLS)

    def set(self, r, c, v):
        self.ensure(r)
        self.cells[r][c - 1] = v
        self.changed.add((r, c - 1))

    def col_text(self, *cs):
        return "\n".join(row[c - 1] for row in self.cells for c in cs)

    def next_free(self, group):
        last = -1
        for i, row in enumerate(self.cells):
            if any(row[c - 1].strip() for c in group):
                last = i
        return last + 1

    def add_rows(self, group, values_list):
        r = self.next_free(group)
        for vals in values_list:
            for c, v in zip(group, vals):
                if v:
                    self.set(r, c, v)
            r += 1


def fmt_date(d, year):
    return "%02d/%02d/%s" % (d[0], d[1], str(year)[2:])


def block_doa(block, sy, today):
    """This admission's DOA as dd/mm: the block's own cell, else the one-liner."""
    m = re.search(r"(\d{1,2})[/.](\d{1,2})", str(block.cells[0][C_ADM - 1] or ""))
    if m:
        return "%02d/%02d" % (int(m.group(1)), int(m.group(2)))
    return current_doa(sy.get("one_liner") or "", today.isoformat())


def issue_date(dx):
    m = re.search(r"\((\d{1,2}/\d{1,2})\)\s*(?:\||$)", dx or "")
    return m.group(1) if m else None


def refresh(block, p, today, new_entry):
    sy = p.get("synth") or {}
    year = today.year
    doa = block_doa(block, sy, today)
    iso = today.isoformat()
    hist_abx, hist_iss = [], []
    # room
    room = str(sy.get("_room") or "").strip()
    if room and norm(room.replace(" ", "")) != norm(block.cells[0][C_ROOM - 1].replace(" ", "").replace(".0", "")):
        block.set(0, C_ROOM, room)
        block.log.append("room")
    # antibiotics
    have = []
    for i, row in enumerate(block.cells):
        if row[C_ABX - 1].strip():
            have.append((i, canon(row[C_ABX - 1]), ddmm(row[C_START - 1]), row[C_END - 1].strip()))
    new_rows, stops = [], 0
    for iss in sy.get("issues") or []:
        for line in iss.get("abx") or []:
            a = parse_abx(line)
            if not a:
                continue
            if doa and a.get("end") and before_doa(a["start"], doa, iso) and before_doa(a["end"], doa, iso):
                hist_abx.append(line)  # a course of an earlier stay: Abx history only, never Actual antibiotics
                continue
            k = canon(a["drug"])
            st = ddmm(a["start"])
            cands = [h for h in have if h[1] == k]
            same = [h for h in cands if h[2] == st] or [h for h in cands if near(h[2], st)] or [h for h in cands if h[2] is None]
            if not same:
                # a still-open row of the same drug started earlier counts as this course
                same = [h for h in cands if h[3].lower() in ("", "ongoing", "_", "-", "–")]
            if same:
                i, _, hst, hend = same[-1]
                if a["end"] and hend.lower() in ("", "ongoing"):
                    block.set(i, C_END, full_date(a["end"], today))
                    stops += 1
                if hst is None and a["start"] and not block.cells[i][C_START - 1].strip():
                    block.set(i, C_START, full_date(a["start"], today))
                continue
            if not a["start"]:
                continue  # start not known: closes a row the sheet has, never adds one
            label = " ".join(x for x in (DISPLAY.get(k, a["drug"]), a["route"], a["freq"]) if x)
            new_rows.append((indication(iss.get("dx")), label, full_date(a["start"], today),
                             full_date(a["end"], today) if a["end"] else "Ongoing"))
            have.append((-1, k, st, a["end"]))
    if new_rows:
        block.add_rows((C_IND, C_ABX, C_START, C_END), new_rows)
    if new_rows or stops:
        block.log.append("abx +%d rows, %d stop dates" % (len(new_rows), stops))
    # culture results
    known = block.col_text(C_CX, C_CX + 1, C_CX + 2, 20, 34).lower()
    add = []
    for m in sy.get("micro") or []:
        d = ddmm(m)
        if not d:
            continue  # undated ("prior ...") belongs to an earlier admission: not added to this entry
        w = words(m)
        if d:
            present = any(v in known for v in date_variants(d)) and any(x in known for x in w)
        else:
            present = not w or len(w & words(known)) / len(w) >= 0.5
        if not present:
            row = split_micro(m, today)
            twin = next((x for x in add if x[0] == row[0]), None)
            if twin:  # same day and site (two blood sets, say): one row, results side by side
                i = add.index(twin)
                status = "Pending" if "Pending" in (twin[1], row[1]) else "Preliminary" if "Preliminary" in (twin[1], row[1]) else "Final"
                ast = "; ".join(x for x in (twin[3], row[3]) if x != "-") or "-"
                add[i] = (twin[0], status, "%s | %s" % (twin[2], row[2]), ast)
            else:
                add.append(row)
    if add:
        block.add_rows((C_CX, C_CX + 1, C_CX + 2, C_CX + 3), add)
        block.log.append("cultures +%d" % len(add))
    # issues
    ptxt = block.col_text(C_ISSUES)
    add = []
    for iss in sy.get("issues") or []:
        h = issue_head(iss.get("dx"))
        ends = [parse_abx(l) for l in iss.get("abx") or []]
        if doa and before_doa(issue_date(iss.get("dx")), doa, iso) and ends \
                and all(x and x.get("end") and before_doa(x["end"], doa, iso) for x in ends):
            hist_iss.append(h)  # an earlier stay's issue: last hospitalization only, never Active Issues
            continue
        w = words(h)
        if h and (not w or len(w & words(ptxt)) / len(w) < 0.4):
            add.append((h,))
            ptxt += "\n" + h
    if add:
        block.add_rows((C_ISSUES,), add)
        block.log.append("issues +%d" % len(add))
    for col, items, tag in ((C_LASTHOSP, hist_iss, "last hospitalization"), (C_ABXHIST, hist_abx, "abx history")):
        known_h = block.col_text(col).lower()
        new = [(x,) for x in items if x and x.lower()[:40] not in known_h]
        if new:
            block.add_rows((col,), new)
            block.log.append("%s +%d" % (tag, len(new)))
    # dated plan lines (C/D) newer than the last plan date on the sheet
    last = None
    for row in block.cells:
        d = ddmm(row[C_PDATE - 1])
        if d and d[1] <= 12 and d[0] <= 31:
            key = (d[1], d[0])
            last = key if last is None or key > last else last
    if new_entry:
        last = None
    add = []
    for u in sy.get("updates") or []:
        mm = re.match(r"^(\d{2})/(\d{2}): (.+)$", u)
        if mm:
            d = (int(mm.group(1)), int(mm.group(2)))
            txt = mm.group(3)
        elif u.startswith("o/n: "):
            d, txt = (today.day, today.month), u[5:]
        else:
            continue
        if last is None or (d[1], d[0]) > last:
            add.append((txt, fmt_date(d, year)))
    if add:
        block.add_rows((C_PLAN, C_PDATE), add)
        block.log.append("plan +%d" % len(add))


def skeleton(p, fellow, today):
    sy = p.get("synth") or {}
    ol = sy.get("one_liner") or ""
    age = one_liner_age(ol)
    age = "" if age is None else str(age)
    fs = p.get("first_seen") or today.isoformat()
    adm = current_doa(ol, fs)  # never a prior stay or an 'adm MM/YYYY' in the PMH clause (02.11.2026)
    fsd = datetime.date.fromisoformat(fs)
    row = [""] * COLS
    row[C_FELLOW - 1] = fellow
    row[C_NAME - 1] = p.get("name") or sy.get("name") or ""
    row[C_MRN - 1] = p.get("mrn") or ""
    row[C_AGE - 1] = age
    row[C_ADM - 1] = adm or ""
    row[C_CONS - 1] = "UC" if "uc" in [t.lower() for t in sy.get("_tags") or []] else fsd.strftime("%d/%m/%y")
    b = Block([row], [[None] * COLS], None)
    for c, v in enumerate(row):
        if v:
            b.changed.add((0, c))
    return b


# ---------------------------------------------------------------- html
HEAD = ["", "FELLOW", "Plan", "Plan Date", "Pt name", "MRN", "Age", "Room", "weight", "Creatinine",
        "CrCl", "Date of Admission", "Date of ID Consultation", "Chief complaint", "PMH", "Active Issues",
        "last hospitalization", "Abx history", "Imaging", "Pertinent labs", "Indication/ID Diagnosis",
        "Actual antibiotics", "Date started", "Date ended", "Released by ID", "Duration advice",
        "Attending", "Lines", "Discharge Abx", "Culture results/Notes", "Preliminary Results", "Organism",
        "Antibiogram", "notes"]


def letters(i):
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def write_xlsx(path, items, widths, today):
    import openpyxl
    wb = openpyxl.Workbook()
    rows_sheet(wb.active, "AMS rows", items, widths)
    summary_sheet(wb, [("", items)])
    clean_and_save(wb, path)


def rows_sheet(ws, title, items, widths, groups=None):
    """One sheet of row blocks: per patient a title line, the AMS header row, then the block. With groups
    ([(label, items)]) each group starts with a bold label line (e.g. "Fellow: MJ")."""
    from openpyxl.styles import PatternFill, Font, Alignment
    ws.title = title
    fill = lambda h: PatternFill("solid", fgColor="FF" + h)
    grey, green = fill(HDR[1:].upper()), fill(GREEN[1:].upper())
    body_font, bold = Font(name="Arial", size=9), Font(name="Arial", size=9, bold=True)
    wrap = Alignment(wrap_text=True, vertical="top")
    r = 1
    for label, group in (groups or [(None, items)]):
        if label:
            ws.cell(r, 1, label).font = Font(name="Arial", size=12, bold=True)
            r += 2
        for title_, sub, b in group:
            ws.cell(r, 1, title_).font = Font(name="Arial", size=11, bold=True)
            ws.cell(r + 1, 1, sub).font = Font(name="Arial", size=9, italic=True)
            r += 2
            for c, h in enumerate(HEAD, 1):
                x = ws.cell(r, c, h)
                x.fill, x.font, x.alignment = grey, bold, wrap
            r += 1
            for i, row in enumerate(b.cells):
                for c, v in enumerate(row):
                    x = ws.cell(r, c + 1, v if v != "" else None)
                    x.font, x.alignment = body_font, wrap
                    if (i, c) in b.changed:
                        x.fill = green
                    elif b.fills[i][c]:
                        x.fill = fill(b.fills[i][c])
                r += 1
            r += 2
    for c in range(1, COLS + 1):
        ws.column_dimensions[letters(c - 1)].width = widths.get(c) or 14


def summary_sheet(wb, groups, notes=()):
    """Where each block sits and what changed; with several groups, which fellow it belongs to."""
    sm = wb.create_sheet("Summary")
    many = len(groups) > 1 or any(g for g, _ in groups)
    sm.append((["Fellow"] if many else []) + ["Patient", "Where in the AMS sheet", "Changes"])
    for label, items in groups:
        for title, sub, b in items:
            sm.append(([label] if many else []) + [title, sub, ", ".join(b.log) or "none"])
    for n in notes:
        sm.append([])
        sm.append([n])
    for col, w in ((("A", 14), ("B", 45), ("C", 90), ("D", 60)) if many else (("A", 45), ("B", 90), ("C", 60))):
        sm.column_dimensions[col].width = w


def clean_and_save(wb, path):
    for _ws in wb.worksheets:  # OVERLAY_6 4b: no en/em dash leaves in the AMS rows file
        for _row in _ws.iter_rows():
            for _c in _row:
                if isinstance(_c.value, str) and ("\u2013" in _c.value or "\u2014" in _c.value):
                    _c.value = _c.value.replace("\u2013", "-").replace("\u2014", "-")
    wb.save(path)


def open_book(ams):
    """The AMS workbook, its entries and its column widths (read once, shared by every fellow's blocks)."""
    wb = load(ams) if ams != "MISSING" else None
    entries = index_entries(wb) if wb else []
    widths = {}
    if wb:
        top = sorted([w for w in wb.worksheets if "main sheet" in w.title.lower()],
                     key=lambda w: sheet_rank(w.title), reverse=True)
        if top:
            for c in range(1, COLS + 1):
                d = top[0].column_dimensions.get(letters(c - 1))
                widths[c] = min(d.width, 60) if d is not None and d.width else None
    return wb, entries, widths


def selected(state, today, fellow):
    """The state patients whose blocks belong in a fellow's book: on today's list, or off it (archived)."""
    return [p for p in state["patients"].values()
            if (p.get("synth") or {}).get("_fellow") == fellow
            and ((p.get("active") and (p.get("synth") or {}).get("_date") == today.isoformat())
                 or (not p.get("active") and p.get("archived")))]


def main():
    args = sys.argv[1:]
    ams, st, outdir = args[0], args[1], args[2]
    opt = dict(zip(args[3::2], args[4::2]))
    today = datetime.date.fromisoformat(opt["--date"])
    fellow = opt.get("--fellow", "CH")
    state = json.load(open(st))
    wb, entries, widths = open_book(ams)
    items, c = build_items(state, entries, today, fellow, opt)
    path = os.path.join(outdir, "AMS_rows_%s.xlsx" % today.isoformat())
    if items:
        write_xlsx(path, items, widths, today)
    print("AMS ROWS OK: %d patients (%d with changes in place, %d new entries, %d unchanged; %d off-list still open, %d off-list finalised and dropped, %d off-list with no block for >14d dropped)%s"
          % (len(items), c["changed"], c["new"], c["same"], c["off"], c["fin"], c["drop"], (", file " + path) if items else ", no file (no patients)"))


def build_items(state, entries, today, fellow, opt):
    """[(title, sub, Block)] for one fellow's patients, and the counts. opt: --census / --edits as on the command line."""
    shared = "--census" in opt or "--edits" in opt
    if shared:
        import ams_blocks as B
        cp_by = {c["pid"]: c for c in json.load(open(opt["--census"])).get("patients", [])} if "--census" in opt else {}
        edits_by = B.load_edits(opt.get("--edits", ""))
        pid_of = {id(v): k for k, v in state["patients"].items()}
    pats = selected(state, today, fellow)
    items, n_changed, n_new, n_same = [], 0, 0, 0
    n_fin, n_off, n_drop = 0, 0, 0
    for p in sorted(pats, key=lambda x: (not x.get("active"), str((x.get("synth") or {}).get("_room") or ""))):
        names = [p.get("name") or ""] + list(p.get("aliases") or [])
        hit = find_entry(entries, str(p.get("mrn") or "").strip(), names) if entries else None
        off = not p.get("active")
        if off:
            if hit:
                _ws, _s, _e, _rows = hit
                _f = [rgb(c) for r in range(_s, _e + 1) for c in _rows[r - 1][:14]]
                if sum(is_orange(h) for h in _f) / max(1, len(_f)) >= 0.7:
                    n_fin += 1
                    continue
            else:
                try:
                    age = (today - datetime.date.fromisoformat(str(p.get("archived"))[:10])).days
                except Exception:
                    age = 0
                if age > 14:
                    n_drop += 1
                    continue
            n_off += 1
        if shared:
            pid = pid_of.get(id(p))
            b, meta = B.build_block(p, entries, today, fellow, cp_by.get(pid), edits_by.get(pid))
            if meta["location"]:
                loc = meta["location"]
                sub = "%s, rows %d to %d" % (loc["sheet"], loc["first_row"], loc["last_row"])
                if meta["finalised"]:
                    sub += "; NOTE this entry is shaded orange (closed) on the sheet: check whether a new entry is needed"
                sub += (" (insert %d row%s below row %d before pasting)" % (meta["grow"], "s" if meta["grow"] > 1 else "", loc["last_row"])
                        if meta["grow"] > 0 else " (same size, paste over it)")
            else:
                sub = "no entry found in the AMS sheet: new entry, paste where it belongs"
                n_new += 1
            if meta["applied"]:
                sub += "; %d edit%s from the app applied" % (len(meta["applied"]), "s" if len(meta["applied"]) > 1 else "")
            if meta["refused"]:
                sub += "; %d app edit%s refused (%s)" % (len(meta["refused"]), "s" if len(meta["refused"]) > 1 else "", meta["refused"][0]["why"])
            if meta["ready_to_finalise"]:
                sub += "; READY TO FINALISE (marked in the app): paste, then shade the entry orange"
            hit = meta["location"]
        elif hit:
            ws, s, e, rows = hit
            fills = [[rgb(c) for c in rows[r - 1][:COLS]] + [None] * (COLS - len(rows[r - 1][:COLS]))
                     for r in range(s, e + 1)]
            share = sum(is_orange(h) for fr in fills for h in fr[:14]) / max(1, 14 * len(fills))
            cells = [[shown(c) for c in rows[r - 1][:COLS]] + [""] * (COLS - len(rows[r - 1][:COLS]))
                     for r in range(s, e + 1)]
            b = Block(cells, fills, (ws.title, s, e))
            refresh(b, p, today, False)
            grow = len(b.cells) - b.orig_len
            sub = "%s, rows %d to %d" % (ws.title, s, e)
            if share >= 0.7:
                sub += "; NOTE this entry is shaded orange (closed) on the sheet: check whether a new entry is needed"
            sub += (" (insert %d row%s below row %d before pasting)" % (grow, "s" if grow > 1 else "", e)
                    if grow > 0 else " (same size, paste over it)")
        else:
            b = skeleton(p, fellow, today)
            refresh(b, p, today, True)
            sub = "no entry found in the AMS sheet: new entry, paste where it belongs"
            n_new += 1
        if not b.changed:
            n_same += 1
            sub += "; no change since the sheet"
        elif hit:
            n_changed += 1
        title = "%s  |  %s%s" % ((p.get("synth") or {}).get("_room") or "?", p.get("name"), "  |  MRN %s" % p["mrn"] if p.get("mrn") else "")
        if off:
            title += "  |  OFF LIST since %s, AMS block not finalised" % str(p.get("archived"))[:10]
        items.append((title, sub, b))
    return items, {"changed": n_changed, "new": n_new, "same": n_same, "off": n_off, "fin": n_fin, "drop": n_drop}


if __name__ == "__main__":
    main()
