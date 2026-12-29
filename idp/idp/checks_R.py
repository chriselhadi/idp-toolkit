#!/usr/bin/env python3
"""Checks R (Chris, 07.10.2026). Run before ANY send or Drive write; every FAIL blocks it.
  checks_R.py text <file> [...]        no doses, no em/en dashes (handout.html, recap_email.txt, delta2.*, id_list_email.txt)
  checks_R.py idlist <id_list_email.txt>  ID list line format
  checks_R.py ams <AMS_rows_*.xlsx>    AMS rows layout of every changed (green) cell, on every rows sheet
Prints CHECKS R OK or one FAIL line per problem (exit 1)."""
import json, os, sys, re
DOSE = re.compile(r"\b\d+(?:[.,]\d+)?\s?(?:mg|g|gr|mcg|µg|ug|IU|MU|units?|mL/kg|mg/kg)\b(?!/dL)|\b\d{3,4}\s?(?:x1|once|OD|BID|TID|q\d+h)\b|\bloading dose of\s*\d|\(\s*\d{3,4}\b(?![,.]\d)(?!-\d\d-\d\d\b)(?!\s*(?:CFU|col)\b)|\b\d{3,4}\s+(?:proph|from|then|load|daily|once)\b|\bthen \d{2,4}\b(?!\s*(?:col|/))", re.I)
DASH = re.compile("[–—]")
fails = []
warns = []
ROOM = r"(?:(?:[NPR]?ICU|CSU|CCU|SCT|BMT|ER)\d{1,3}[A-Z]?|\d{3}[A-Z]?)"
ROOM_AFTER = re.compile(r"[A-Z]?\s*(?:(?:,|;|/|\+|&|and\b)\s*%s\b\s*)*(?:\)|(?:today|yesterday)\b|(?P<name>[A-Z][a-z'-]+ [A-Z][a-z'-]+))" % ROOM)
CENSUS = {"rooms": set(), "names": []}   # of the census.json beside the checked file; empty: only the word room or a lettered room counts
# a word in the clause before the bracket that makes its number a dose
DRUG_BEFORE = re.compile(r"\b(?:dos|load|bolus|given|gave|(?:IV|PO|IM|SC)\b|mero|pip|tazo|erta|zavi|zerb|cef|roceph|aztreo|amik|tige|vanco|"
                         r"teico|targo|tavanic|levo|cipro|moxi|azi|clari|flagyl|metro|bactrim|cotrim|trimeth|augment|amox|ampi|"
                         r"penic|oxa|flucl|fluco|vori|posa|isavu|caspo|mica|ecalta|anidul|ampho|ambis|valac|valgan|ganci|acyclo|"
                         r"foscar|fidaxo|colis|linez|dapto|fosfo|nitro|clinda|doxy|mino|genta|tobra|imip|rifa|isoni|ethamb|"
                         r"pyraz|oselt|remdes|iver|albend|hydrocort|methylpred|pred|dexa)", re.I)


def load_census(folder):
    """The rooms (their three digits) and names of folder/census.json, the only ones a bracketed room may be."""
    CENSUS.update(rooms=set(), names=[])
    try:
        c = json.load(open(os.path.join(folder, "census.json"), encoding="utf-8"))
        for p in (c.get("patients") or []) + (c.get("cs_id_offlist") or []):
            CENSUS["rooms"].update(re.findall(r"^\d{3}", str(p.get("room") or "")))
            CENSUS["names"].append(set(str(p.get("name") or "").lower().split()))
    except (OSError, ValueError, AttributeError):
        pass


def is_room(m):
    """True when a dose hit is a bracketed room number (28.12.2026): '(712)', '(712 and CSU2A today)', '(712 First Last'.
    Three digits, nothing after it but other rooms, a census name, 'today' or the closing bracket, no drug or dose word in
    the clause before, and one proof: the word room or bed before it, a lettered room beside it, a census name after it,
    or a census room that is no round number (a multiple of 25 or 10, a likely dose). Anything else stays a dose."""
    g = re.fullmatch(r"\(\s*(\d{3})", m.group(0))
    a = ROOM_AFTER.match(m.string, m.end()) if g else None
    before = re.split(r"[;\n]", m.string[max(0, m.start() - 60):m.start()])[-1]   # a drug word counts across "." and ":"
    if not a or DRUG_BEFORE.search(before) or DRUG_BEFORE.search(a.group(0)):
        return False
    # a capitalised word that is no census name right before the bracket or right after it ("Zyvox (457)", "(457) Zyvox"),
    # or a drug word after it: a dose. shortcut: a lower case brand name DRUG_BEFORE lacks still passes, add it there
    near = re.findall(r"([A-Za-z][\w'-]*)[.:]?\s*$", before) + re.findall(r"^\)\s*([A-Za-z][\w'-]*)", m.string[a.end() - 1:a.end() + 40])
    if any((w[0].isupper() and not re.fullmatch(r"(?i)rooms?|beds?", w) and not any(w.lower() in n for n in CENSUS["names"])) or DRUG_BEFORE.match(w)
           for w in near):
        return False
    if a.group("name"):
        return any(set(a.group("name").lower().split()) <= n for n in CENSUS["names"])
    n = int(g.group(1))
    return bool(n % 25 and n % 10 and g.group(1) in CENSUS["rooms"] or re.search(r"\b(?:[A-Z]{2,5}\d|\d{3}[A-Z]\b)", a.group(0))
                or re.search(r"\b(rooms?|beds?)\s*$", before, re.I))


def text_fails(t, where, html=False):
    """The text check of one printed text (a file's content, or one line such as a Short Points cell, 16.12.2026):
    one message per possible dose (lab values exempt by their context) and per em or en dash."""
    out = []
    t2 = re.sub(r"<[^>]+>", " ", t) if html else t
    for m in DOSE.finditer(t2):
        ctx = t2[max(0, m.start()-40):m.end()+20].replace("\n", " ")
        if re.search(r"\b(Hb|Hgb|CRP|PCT|Cr|WBC|Plt|lactate|glucose|protein|bili|Na|K|EF|HGT|ANC|col/ml|CrCl)\b", ctx[:45], re.I) or is_room(m):
            continue
        out.append("%s: possible dose '%s' in ...%s..." % (where, m.group(0), ctx))
    for m in DASH.finditer(t):
        out.append("%s: em/en dash at %d" % (where, m.start()))
    return out
def text(paths):
    for p in paths:
        load_census(os.path.dirname(os.path.abspath(p)))
        fails.extend(text_fails(open(p, encoding="utf-8").read(), p, p.endswith(".html")))
LINE = re.compile(r"^(\*[A-Z0-9]+\* [A-Z][a-z'\-]+(?: [A-Z][A-Za-z'\-]+)+ \(new\)|\*[A-Z0-9]+ .+ \(UC\)\*|[A-Z0-9]+ [A-Z][A-Za-z0-9'\-]+(?: [A-Z][A-Za-z'\-()]+)+(?: \(new\))?) (?:[A-Z]{2,3}|\?)$")
def idlist(p):
    for ln in open(p, encoding="utf-8").read().splitlines():
        if not ln.strip() or ln.endswith(":"):
            continue
        if not LINE.match(ln):
            fails.append("ID list line format: %r" % ln)
        if re.search(r"new on AS list|\(DR\.?\)|[A-Z]{3,} [A-Z]{3,}", ln):
            fails.append("ID list line not in email style (First Last, no AS-list tags): %r" % ln)
        if ln.endswith(" ?"):
            warns.append("ID list initials '?': take them from the email, else yesterday's list, else the AMS last entry; report if still unknown: %r" % ln)
def ams(p):
    """Every rows sheet of the book: "AMS rows" (Chris's blocks) and, when present, "Other residents"."""
    import openpyxl
    wb = openpyxl.load_workbook(p)
    for name in ("AMS rows", "Other residents"):
        if name in wb.sheetnames:
            n = len(fails)
            ams_sheet(wb[name])
            if name != "AMS rows":
                fails[n:] = ["%s: %s" % (name, f) for f in fails[n:]]


def ams_sheet(ws):
    G = "FFD9F2D0"
    col = lambda r, c: ws.cell(r, c)
    seen = {}
    block = 0
    for r in range(1, ws.max_row + 1):
        a = col(r, 1).value
        if isinstance(a, str) and "|" in a:
            block += 1
        for c in range(1, 35):
            x = col(r, c)
            if x.value is None or x.fill.fgColor.rgb != G or not isinstance(x.value, str):
                continue
            v = x.value
            L = x.column_letter
            if DASH.search(v): fails.append("AMS %s%d: em/en dash" % (L, r))
            if DOSE.search(v): fails.append("AMS %s%d: dose %r" % (L, r, v[:60]))
            if L in ("D", "W", "X") and v not in ("Ongoing", "-") and not re.fullmatch(r"\d{2}/\d{2}/\d{2}", v):
                fails.append("AMS %s%d: date must be dd/mm/yy (or Ongoing): %r" % (L, r, v))
            if L == "AD":
                if not re.match(r"^\d{2}/\d{2}/\d{2} \S", v):
                    fails.append("AMS AD%d: must start 'dd/mm/yy Specimen': %r" % (r, v[:60]))
                for cc, nm in ((31, "AE status"), (32, "AF organism/result"), (33, "AG antibiogram or -")):
                    if not col(r, cc).value:
                        fails.append("AMS AD%d: %s empty; split the culture across AD/AE/AF/AG" % (r, nm))
                if re.search(r"\b(UCx|BCx|cx|neg|pos)\b", v):
                    fails.append("AMS AD%d: abbreviations/result inside AD; specimen only there: %r" % (r, v[:60]))
                k = (block, v[:8], " ".join(re.sub(r"\W+", " ", v[9:].lower()).split()[:3]))
                if k in seen: fails.append("AMS AD%d: duplicate of AD%d" % (r, seen[k]))
                seen[k] = r
            if L == "AE" and v not in ("Final", "Preliminary", "Pending") and not v.startswith("Final (") and not v.startswith("Preliminary ("):
                fails.append("AMS AE%d: status must be Final/Preliminary/Pending: %r" % (r, v))
            if L == "AG" and v != "-" and not re.match(r"^(R: .+; S: .+|S: .+|R: .+|AST .+|Multisensitive.*)$", v):
                fails.append("AMS AG%d: antibiogram must read 'R: x, y; S: a, b' or '-': %r" % (r, v))
            if L == "V" and re.search(r"\b(Mero|Pip|Piptazo|Vanco|Ceft|Teico|Fluco|Fosfo|Erta|Augmentin|Amik|Cefaz|Tava|Azi|Valtrex|Valaci|Vori)\b", v):
                fails.append("AMS V%d: write the full generic name: %r" % (r, v))
            if L == "U" and re.search(r"\(\d{2}/\d{2}\)\s*$", v):
                fails.append("AMS U%d: indication is a diagnosis sentence, no trailing (dd/mm): %r" % (r, v))
            if L == "C" and (re.search(r"\b(Mero|Vanco|Fluco|Cefaz|Fosfo|Erta|Piptazo|Pip|desat|w/|o/n)\b", v) or len(v) < 25):
                fails.append("AMS C%d: plan must be a full-word ID plan like the existing rows: %r" % (r, v[:70]))
if __name__ == "__main__":   # 16.12.2026: importable (short_points.py uses text_fails); the command line is unchanged
    mode = sys.argv[1]
    if mode == "text": text(sys.argv[2:])
    elif mode == "idlist": idlist(sys.argv[2])
    elif mode == "ams": ams(sys.argv[2])
    for w in warns: print("WARN", w)
    for f in fails: print("FAIL", f)
    print("CHECKS R OK" if not fails else "CHECKS R FAILED (%d)" % len(fails))
    sys.exit(1 if fails else 0)
