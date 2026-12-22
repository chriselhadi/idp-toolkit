#!/usr/bin/env python3
"""Parse the pharmacy AS list email into patients + restricted-antimicrobial orders.

Usage: parse_as.py <raw.json|spill.json|file.eml> <out.json>
Input is the Gmail get_message RAW result (JSON with a base64url 'raw' field), spilled or recovered, or an .eml.
Reads every attachment (xlsx/xls/csv/html) and every inline HTML table, keeps whichever yields the most rows.
Prints counts and 'sources tried:' only; never prints patient data.
"""
import sys, re, json, base64, io, email, datetime as dt
from email import policy
from html.parser import HTMLParser
sys.path.insert(0, __import__("os").path.dirname(__file__))
from common import drug_short, freq_short, parse_bed, norm_name, parse_date, jdump

HDR_ALIASES = {
    "mrn": ["mrn", "medical record"], "physician": ["ordering physician"], "name": ["patient name"],
    "age": ["age"], "weight": ["patient weight"], "weight_unit": ["weight unit"], "bed": ["bed", "room"],
    "desc": ["description of order", "order description", "medication"], "duration": ["order duration"],
    "duration_unit": ["duration unit"], "valid_from": ["valid from"], "valid_to": ["valid to"],
    "crcl": ["creatinine"], "admission": ["admission date"], "order_no": ["order number"],
    "age_unit": ["day/month/year", "age unit"],   # 12.12.2026: the unit of the Age cell (D, W, M or Y)
}
# 12.12.2026: an age in days, weeks or months is written with its unit the way a one_liner writes it ('28d', '3w',
# '5mo'), so it never reads as years (match.age_int: no year count); an age in years (Y or no unit) stays as given.
AGE_UNITS = {"D": "d", "W": "w", "M": "mo"}


def age_with_unit(age, unit):
    """The AS Age cell with its unit column: '28' and 'D' give '28d', '3' and 'W' '3w', '5' and 'M' '5mo'; Y, an empty
    or unknown unit, or an age that is not a plain number leave the age as given."""
    u = AGE_UNITS.get((unit or "").strip().upper()[:1])
    a = (age or "").strip()
    return "%s%s" % (int(float(a)), u) if u and re.fullmatch(r"\d{1,3}(?:\.0+)?", a) else age


def weight_in_kg(weight, unit):
    """The AS Patient Weight cell in kg (Chris 22.12.2026: it fills the Feed Weight): KG or no unit as given; grams
    converted ('1450' or '1,450' and 'G' give '1.45'), pounds x 0.4536 to one decimal ('150' and 'LB' give '68'); a
    weight of 0 or less, any other unit, or grams or pounds that do not read, give ''."""
    w, u = (weight or "").strip(), (unit or "").strip().upper()
    if re.match(r"-|0+(?:[.,]0*)?(?![\d.,])", w):
        return ""
    if not w or not u or u.startswith("K"):
        return weight
    if not re.fullmatch(r"(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?", w):
        return ""
    n = float(w.replace(",", ""))
    return "%g" % (n / 1000) if u.startswith("G") else "%g" % round(n * 0.4536, 1) if u.startswith(("LB", "POUND")) else ""


def newest_date(text):
    """The newest dd.mm.yyyy date written in a cell ('80 mL/min ( 21.12.2026 08:15 )') with its 24 h time when there is
    one, as a sortable 'yyyy-mm-dd hh:mm:ss' ('yyyy-mm-dd ' without a time); '' when there is no date."""
    return max(("%s %s" % (parse_date(d), t.zfill(len(t) + (t.find(":") == 1))) for d, t in
                re.findall(r"(\d{1,2}[./-]\d{1,2}[./-]\d{4})(?:\W{1,3}(\d{1,2}:\d{2}(?::\d{2})?))?", text) if parse_date(d)), default="")


LOOSE_ALIASES = {
    "mrn": ["file no", "file number", "patient id", "pt id", "hospital no", "record no", "mrn#", "pid"],
    "name": ["name", "patient"], "bed": ["location", "ward", "unit", "floor"],
    "desc": ["drug", "antibiotic", "antimicrobial", "order", "item", "product", "generic"],
    "valid_from": ["start"], "valid_to": ["stop", "end date"], "admission": ["admission", "admit"],
}
QUOTE_RE = re.compile(r'<blockquote|class="gmail_quote|id="divRplyFwdMsg|id="appendonsend|-----Original Message-----|<div[^>]*border-top:\s*solid\s*#E1E1E1'
                      r'|mail-editor-reference-message-container|moz-forward-container', re.I)   # the last two: 13.12.2026


class TableParser(HTMLParser):
    def __init__(self):
        super().__init__(); self.tables = []; self.row = None; self.cell = None; self.depth = 0
    def handle_starttag(self, tag, attrs):
        if tag == "table": self.depth += 1; self.tables.append([])
        elif tag == "tr" and self.depth: self.row = []
        elif tag in ("td", "th") and self.depth: self.cell = []
        elif tag == "br" and self.cell is not None: self.cell.append(" ")
    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cell is not None:
            self.row.append(re.sub(r"\s+", " ", "".join(self.cell)).strip()); self.cell = None
        elif tag == "tr" and self.row is not None:
            self.tables[-1].append(self.row); self.row = None
        elif tag == "table" and self.depth: self.depth -= 1
    def handle_data(self, data):
        if self.cell is not None: self.cell.append(data)


def html_tables(html):
    p = TableParser(); p.feed(html); return p.tables


def map_header(hdr):
    cols = {}
    for i, h in enumerate(hdr):
        hl = (h or "").strip().lower()
        for key, als in HDR_ALIASES.items():
            if key not in cols and any(a in hl for a in als):
                if key == "weight" and "unit" in hl: continue
                if key == "duration" and "unit" in hl: continue
                cols[key] = i
    used = set(cols.values())
    for i, h in enumerate(hdr):
        if i in used: continue
        hl = (h or "").strip().lower()
        if not hl: continue
        for key, als in LOOSE_ALIASES.items():
            if key in cols: continue
            if key == "name" and re.search(r"physician|doctor|\bdr\b|nurse|ward|unit|drug|user", hl): continue
            if any(a in hl for a in als):
                cols[key] = i; used.add(i); break
    return cols


def table_rows(tab):
    """Return list of dict rows if the table looks like an AS list, else []."""
    if not tab or len(tab) < 2: return []
    for hi in range(min(8, len(tab))):
        cols = map_header(tab[hi])
        if "mrn" in cols and "name" in cols and "desc" in cols:
            out = []
            for r in tab[hi + 1:]:
                if len(r) <= max(cols.values()): continue
                d = {k: (r[i] or "").strip() for k, i in cols.items()}
                if not d.get("mrn") or not re.search(r"\d", d["mrn"]): continue
                out.append(d)
            return out
    return []


def rows_from_xlsx(data):
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    best = []
    for ws in wb.worksheets:
        tab = []
        for row in ws.iter_rows(values_only=True):
            tab.append(["" if v is None else (v.strftime("%d/%m/%Y") if hasattr(v, "strftime") else str(v)) for v in row])
        rows = table_rows(tab)
        if len(rows) > len(best): best = rows
    return best


def rows_from_csv(data):
    import csv
    txt = data.decode("utf-8-sig", "replace")
    tab = list(csv.reader(io.StringIO(txt)))
    return table_rows(tab)


def load_message(path):
    if path.lower().endswith(".eml"):
        return email.message_from_bytes(open(path, "rb").read(), policy=policy.default)
    txt = open(path, encoding="utf-8").read()
    obj = json.loads(txt[txt.find("{"):txt.rfind("}") + 1])
    raw = obj["raw"]
    b = base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4))
    return email.message_from_bytes(b, policy=policy.default)


def _date_in(s):
    m = re.search(r"(\d{1,2})[./-](\d{1,2})[./-](\d{2,4})", s or "")
    if not m:
        return None
    y = int(m.group(3)); y = y + 2000 if y < 100 else y
    try:
        return dt.date(y, int(m.group(2)), int(m.group(1))).isoformat()
    except ValueError:
        return None


def _received_date(msg_date):
    """Beirut calendar date the mail arrived. Uses the real zone: Lebanon is +3
    only in summer, so a hardcoded +3 mis-dates every list from late October."""
    try:
        d = email.utils.parsedate_to_datetime(msg_date)
        if d.tzinfo is None:
            d = d.replace(tzinfo=dt.timezone.utc)
        try:
            from zoneinfo import ZoneInfo
            return d.astimezone(ZoneInfo("Asia/Beirut")).date().isoformat()
        except Exception:
            return (d.astimezone(dt.timezone.utc) + dt.timedelta(hours=3)).date().isoformat()
    except Exception:
        return None


def list_date_from(subject, msg_date, filenames=()):
    """The date of the list itself.

    Priority: attachment filename, then subject, then arrival date. Pharmacy
    often replies into an old thread, so the subject can carry a stale date
    ("Re: AS List 05.09.2026" on the 06.09 list). A subject date is therefore
    trusted only when it agrees with the Beirut date the mail arrived.
    """
    for fn in filenames:
        d = _date_in(fn)
        if d:
            return d
    recv = _received_date(msg_date)
    subj = _date_in(subject)
    if subj and (recv is None or subj == recv):
        return subj
    return recv or subj


# 13.12.2026: a list whose table is only in the quoted (replied-to or forwarded) part is dated by that quoted
# message's own header (Sent: / Date: and Subject: AS List dd.mm.yyyy), never by the reply's Date header.
# The quoted html is cut at every quoted header (From: and its De/Von/Van forms at a line start, a forwarded-message
# line, an 'On <date> ... wrote:' line and its Le/Am forms) and at every quote marker (QUOTE_RE, <blockquote>); the
# table is dated by the header its own piece starts with, or by the header-only piece just before a marker (Gmail's
# 'On ... wrote:' then <blockquote>). Anything else (an inner quote of unknown form) leaves the list undated: WAIT.
_TAGS = r"(?:<(?:b|strong|span|font|o:p)\b[^>]*>\s*)*"
FROM_LABELS = ("from", "de", "von", "van", "da", "mittente", "remitente", "expéditeur", "من", "المرسل")
SENT_LABELS = ("sent", "date", "envoyé", "gesendet", "datum", "verzonden", "verstuurd", "inviato", "data", "enviado",
               "enviado el", "fecha", "تم الإرسال", "التاريخ", "تاريخ الإرسال")
SUBJ_LABELS = ("subject", "objet", "betreff", "onderwerp", "oggetto", "asunto", "الموضوع")
_WROTE = r"(?:\bwrote|a\s+(?:é|&eacute;|&#233;)crit|\bschrieb|escribi(?:ó|&oacute;|&#243;)|ha\s+scritto|\bschreef|كتب)"
_FWD = (r"-{2,}\s*(?:original message|forwarded message|message transf(?:é|&eacute;)r(?:é|&eacute;)|message d'origine"
        r"|weitergeleitete nachricht|urspr(?:ü|&uuml;)ngliche nachricht|messaggio inoltrato|messaggio originale"
        r"|mensaje reenviado|mensaje original|رسالة محولة|الرسالة الأصلية)\s*-{2,}")
QHDR_RE = re.compile(r"(?:(?<=>)|^)\s*" + _TAGS + r"(?:" + "|".join(FROM_LABELS) + r")\s*:|" + _FWD
                     + r"|(?:(?<=>)|^)\s*" + _TAGS + r"(?:On|Le|Am|El|Il|Op|في)\s(?:(?!</?(?:div|p|table|blockquote|tr|td)\b)[^\n]){5,400}?"
                     + _WROTE + r"[^:<]{0,120}:", re.I)
QMARK_RE = re.compile(QUOTE_RE.pattern + r"|<blockquote", re.I)
WROTE_RE = re.compile(r"^(?:On|Le|Am|El|Il|Op|في)\s.*" + _WROTE + r"[^:]{0,120}:\s*$", re.I)
FWD_LINE_RE = re.compile(_FWD, re.I)
LABEL_RE = re.compile(r"^([^\s:]{1,14}(?: [^\s:]{1,14})?)\s*:\s*(.*)$")
MONTHS = {m: i + 1 for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"))}


def _header_lines(html):
    """Html as text lines: <br>, </p>, </div> and </tr> end a line (a raw newline does not: a long To: wraps);
    tags dropped, entities read."""
    from html import unescape
    t = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</tr>", "\n", re.sub(r"\s*[\r\n]+\s*", " ", html))   # a raw newline is no line break
    t = unescape(re.sub(r"<[^>]+>", " ", t)).replace("\xa0", " ")
    return [re.sub(r"[ \t]+", " ", l).strip() for l in t.splitlines() if l.strip()]


def header_date(v):
    """A quoted Sent:/Date: value (or an 'On ... wrote:' line) to an ISO date, as written (no zone change: Outlook's
    Sent: is the sender's local time). English month names: 'Saturday, December 12, 2026 7:54 AM', 'Sat, Dec 12, 2026
    at 7:54 AM', '12 December 2026', RFC 2822. A numeric date is read day-first and only when it cannot be read the
    other way round: 13/12/2026 is 13 December; 05/12/2026 and a US-style 12/13/2026 are unreadable. Other languages'
    month names are unreadable. None when unreadable."""
    v = v or ""
    m = re.search(r"\b([A-Za-z]{3,9})\.?\s+(\d{1,2}),?\s+(\d{4})\b", v)       # December 12, 2026
    order = (2, 1, 3)
    if not m or m.group(1)[:3].lower() not in MONTHS:
        m = re.search(r"\b(\d{1,2})\s+([A-Za-z]{3,9})\.?,?\s+(\d{4})\b", v)    # 12 December 2026 / 12 Dec 2026
        order = (1, 2, 3)
    if m and m.group(order[1])[:3].lower() in MONTHS:
        try:
            return dt.date(int(m.group(order[2])), MONTHS[m.group(order[1])[:3].lower()], int(m.group(order[0]))).isoformat()
        except ValueError:
            return None
    m = re.search(r"\b(\d{1,2})[./-](\d{1,2})[./-](\d{4})\b", v)
    if m and (int(m.group(1)) > 12 or m.group(1) == m.group(2)):
        return _date_in(m.group(0))
    return None


def _table_at(seg, n):
    """Offset in seg of the table that yields the n chosen rows (the first <table when none matches)."""
    first = None
    for m in re.finditer(r"(?i)<table\b", seg):
        first = m.start() if first is None else first
        tabs = html_tables(seg[m.start():])
        if tabs and len(table_rows(tabs[0])) == n:
            return m.start()
    return len(seg) if first is None else first


def quoted_header(block_html, pre_html=None):
    """(sent_date, subject_date, header_only, suspect) of a piece that starts with a quoted header.
    sent_date is None when unreadable, or when a From-style block is not a full header (fewer than 3 label lines:
    a signature 'From: ... / Date: ...' is no header). header_only: nothing but header lines (no table, no other text).
    suspect: between the header block and the chosen table (pre_html: the piece up to that table) a line carries a
    year and reads like another header or attribution ('Inviato: sabato 12 dicembre 2026', '... 2026 ... escribio:',
    a header written as a table): a nested quote of unknown form."""
    lines = _header_lines(block_html)
    sent = subj = None
    w = next((n for n in (1, 2) if WROTE_RE.match(" ".join(lines[:n]))), 0)   # Gmail may break the line before 'wrote:'
    if w:
        sent = header_date(" ".join(lines[:w])) or "?"
    block = 0
    for l in lines[w:w + 15]:
        if not (LABEL_RE.match(l) or re.fullmatch(r"-{3,}.*-{3,}", l)):
            break
        block += 1
    for l in lines[w:w + block]:
        k = LABEL_RE.match(l)
        if not k:
            continue
        lab = k.group(1).lower()
        if lab in SENT_LABELS and sent is None:
            sent = header_date(k.group(2)) or "?"
        elif lab in SUBJ_LABELS and subj is None:
            subj = _date_in(k.group(2)) or ""
    if not w and block < 3:
        sent = "?"
    only = "<table" not in block_html.lower() and block == len(lines) - w
    yr = re.compile(r"\b(?:19|20)\d\d\b")
    dated_labels = [l for l in lines[w:w + block] if yr.search(l) and LABEL_RE.match(l).group(1).lower() not in SUBJ_LABELS]
    suspect = len(dated_labels) > (0 if w else 1) or any(yr.search(l) and (LABEL_RE.match(l) or l.endswith(":"))
                                                          for l in _header_lines(block_html if pre_html is None else pre_html)[w + block:]
                                                          if not (LABEL_RE.match(l) and LABEL_RE.match(l).group(1).lower() in SUBJ_LABELS))
    return (None if sent in (None, "?") else sent), (subj or None), only, suspect


def _snap(html, i):
    """A cut inside a tag moves to that tag's '<'."""
    lt = html.rfind("<", 0, i)
    return lt if lt >= 0 and html.rfind(">", 0, i) < lt else i


def quoted_rows(quoted):
    """The quoted html cut at every quoted header and quote marker; the piece whose table gives the most rows (ties:
    the outermost) wins. Returns (rows, sent_date, subject_date, why_undated)."""
    cuts = {0: "marker"}
    for m in QMARK_RE.finditer(quoted):
        cuts.setdefault(_snap(quoted, m.start()), "marker")
    for m in QHDR_RE.finditer(quoted):
        cuts[_snap(quoted, m.start() + len(m.group(0)) - len(m.group(0).lstrip()))] = "header"
    pos = sorted(cuts) + [len(quoted)]
    pieces = [(cuts[a], quoted[a:b]) for a, b in zip(pos, pos[1:])]
    best, bi = [], None
    for i, (_, seg) in enumerate(pieces):
        rows = rows_from_html(seg)
        if len(rows) > len(best):
            best, bi = rows, i
    if bi is None:
        return [], None, None, ""
    i = bi
    nested = "the quoted table sits in a quote without a header of its own (a nested quote of unknown form)"
    pre = pieces[bi][1][:_table_at(pieces[bi][1], len(best))]
    while i >= 0:
        kind, seg = pieces[i]
        if kind == "header":
            sent, subj, only, suspect = quoted_header(seg, pre if i == bi else None)
            if i == bi and suspect:
                return best, None, None, nested
            if i == bi or only:
                return best, sent, subj, ""
            break
        if _header_lines(pre if i == bi else seg):   # a marker piece with text of its own (above the table): unknown
            break
        i -= 1
    if i < 0:   # no quoted header at all before the table
        return best, None, None, ""
    return best, None, None, nested


def quoted_list_date(sent, subj, why=""):
    """(list_date, reason, note). The machine-written Sent:/Date: (or 'On ... wrote:') date is the list's date; a
    quoted subject dated otherwise is noted, not trusted (replies into old threads keep stale subjects). No readable
    Sent:/Date: date: list_date None and the reason."""
    if why:
        return None, why, ""
    if not sent:
        return None, "the quoted part has no readable Sent:/Date: date%s" % (" (subject dated %s)" % subj if subj else ""), ""
    if subj and subj != sent:
        return sent, "", "the quoted Sent:/Date: date is %s, its subject is dated %s; the Sent:/Date: date is used" % (sent, subj)
    return sent, "", ""


# 13.12.2026 reply guard: a reply or forward with only an inline or plain-text table is not taken as today's list
# unless the table's own quoted header dates it today (quoted part rule). Mail clients quote in too many ways to know
# them all; a pharmacist's own list e-mail is an original message or carries an attachment. Evidence of a reply or
# forward: In-Reply-To or References, a reply/forward subject prefix, a forwarded message attached (message/rfc822),
# or in the body an 'On ... wrote:' line, an original/forwarded-message line, or a header block (consecutive label
# lines with a From, a Sent/Date and a Subject label), or a mail client's reply/forward marker around the
# quoted part (any QUOTE_RE marker but a bare <blockquote>, which Gmail also uses to indent). A bare <blockquote>, a lone 'From:' line, a rule of underscores or
# '--- x ---' are not evidence: an original message with them is read exactly as before.
REPLY_SUBJ_RE = re.compile(r"^\s*(?:\[[^\]]*\]\s*)*(?:re|res|rif|r|fw|fwd|tr|wg|aw|rv|sv|vs|i|enc|vb|doorst|pd|رد|إعادة توجيه|تحويل)"
                           r"\s*(?:\[\d+\]|\(\d+\))?\s*[:：]", re.I)


def _body_evidence(lines):
    """'' or why these text lines hold a quoted message: a wrote-line, a forwarded/original line, a header block."""
    run = []
    for l in lines + [""]:
        if WROTE_RE.match(l):
            return "an 'On ... wrote:' line"
        if FWD_LINE_RE.search(l):
            return "a forwarded or original message line"
        k = LABEL_RE.match(l)
        if k and len(run) < 10:
            run.append(k.group(1).lower())
            continue
        if any(x in FROM_LABELS for x in run) and any(x in SENT_LABELS for x in run) \
                and any(x in SUBJ_LABELS for x in run):   # a quoted header names its subject; a letterhead need not
            return "a quoted header block"
        run = [k.group(1).lower()] if k else []
    return ""


def reply_evidence(msg, subject, htmls, plains, forwarded=False):
    """Why the message is a reply or forward ('' when it is not)."""
    why = [h for h in ("In-Reply-To", "References", "Resent-Date", "Resent-From") if msg.get(h)]   # Resent-*: a re-send
    if REPLY_SUBJ_RE.match(subject or ""):
        why.append("subject %s" % (subject or "").strip().split(":")[0] + ":")
    if forwarded:
        why.append("a forwarded message attached")
    body = next((e for e in [_body_evidence(_header_lines(h)) for h in htmls]
                 + [_body_evidence([l.strip() for l in t.splitlines()]) for t in plains] if e), "")
    if body:
        why.append(body)
    return ", ".join(why)


def client_quote_marker(html):
    """True when the html holds a mail client's reply/forward marker: any QUOTE_RE match but a bare <blockquote> (a
    <blockquote> with type="cite" or class gmail_quote counts)."""
    for m in QUOTE_RE.finditer(html):
        if not m.group(0).lower().startswith("<blockquote"):
            return True
        tag = html[m.start():html.find(">", m.start()) + 1].lower()
        if 'type="cite"' in tag or "gmail_quote" in tag:
            return True
    return False


def _walk(part, inner=None):
    """msg.walk() order, with each part's enclosing forwarded message's Date header (None at the top level)."""
    yield part, inner
    if part.is_multipart():
        for sub in part.get_payload():
            yield from _walk(sub, (sub.get("date") or "?") if part.get_content_type() == "message/rfc822" else inner)


ONCE_REGIMEN = re.compile(r"\bONCE\s+(?:DAILY|A\s+DAY|WEEKLY|A\s+WEEK)\b")


def order_is_once(desc, duration, unit):
    """True for a one-dose order (10.12.2026): the description reads ONCE (not ONCE DAILY / ONCE WEEKLY, which are
    regimens), or the order is counted in doses (unit DOS) for one dose or an unreadable count. A course counted in
    doses over 1 (duration 20, unit DOS: a daily IM course) is standing; the duration is read as a number ("1.0" from
    an xls cell is one dose)."""
    u = (desc or "").upper()
    if re.search(r"\bONCE\b", u) and not ONCE_REGIMEN.search(u):
        return True
    if not (unit or "").upper().startswith("DOS"):
        return False
    try:
        return float(str(duration or "").strip() or 0) <= 1
    except ValueError:
        return True   # a count that does not read: one dose, as before


def build_patients(rows):
    pats, mine = {}, {}
    for r in rows:
        mrn = re.sub(r"\D", "", r.get("mrn", ""))
        mine.setdefault(mrn, []).append(r)
        p = pats.setdefault(mrn, {"mrn": mrn, "name": r.get("name", ""), "name_norm": norm_name(r.get("name", "")),
                                  "age": age_with_unit(r.get("age", ""), r.get("age_unit")), "bed": r.get("bed", ""),
                                  "admission_date": parse_date(r.get("admission", "")),
                                  "physicians": [], "orders": []})
        room, grp, flags = parse_bed(r.get("bed", ""))
        p["room"], p["group"], p["flags"] = room, grp, flags
        if p["age"] != r.get("age", ""):
            p["age_unit"] = (r.get("age_unit") or "").strip().upper()[:1]   # only on an age under a year (D, W, M)
        if r.get("physician") and r["physician"] not in p["physicians"]: p["physicians"].append(r["physician"])
        desc = r.get("desc", "")
        unit = (r.get("duration_unit") or "").upper()
        once = order_is_once(desc, r.get("duration", ""), unit)
        p["orders"].append({
            "desc": desc, "drug": drug_short(desc), "freq": "x1" if once else freq_short(desc), "once": once,
            "valid_from": parse_date(r.get("valid_from", "")), "valid_to": parse_date(r.get("valid_to", "")),
            "duration": r.get("duration", ""), "duration_unit": unit, "order_no": r.get("order_no", ""),
        })
    out = []
    for p in pats.values():
        # 22.12.2026: over the patient's rows, the CrCl with the newest date (and time) in its text and the weight of the newest
        # order (Valid From); no date or a tie: the first non-empty one
        rs = mine[p["mrn"]]
        p["crcl"] = max((r["crcl"] for r in rs if r.get("crcl")), key=newest_date, default="")
        ws = [(parse_date(r.get("valid_from", "")) or "", weight_in_kg(r.get("weight", ""), r.get("weight_unit"))) for r in rs]
        p["weight_kg"] = max((x for x in ws if x[1]), key=lambda x: x[0], default=("", ""))[1]
        p["once_only"] = all(o["once"] for o in p["orders"])
        p["drugs"] = sorted(set(o["drug"] for o in p["orders"]))
        p["standing_drugs"] = sorted(set(o["drug"] for o in p["orders"] if not o["once"]))
        try:
            if (p.get("age_unit") or int(re.sub(r"\D", "", p["age"]) or 99) < 18) and "paeds" not in p["flags"]: p["flags"].append("paeds age")
        except ValueError: pass
        out.append(p)
    out.sort(key=lambda p: (p["group"], p["room"]))
    return out


def rows_from_xls(data):
    import xlrd  # pip install xlrd --break-system-packages
    wb = xlrd.open_workbook(file_contents=data); best = []
    for ws in wb.sheets():
        tab = [[str(c.value) if c.value is not None else "" for c in ws.row(r)] for r in range(ws.nrows)]
        rows = table_rows(tab)
        if len(rows) > len(best): best = rows
    return best


def rows_from_text(txt):
    tab = [re.split(r"\t|\s{2,}|\s*\|\s*", l.strip()) for l in txt.splitlines() if l.strip()]
    return table_rows(tab)


def rows_from_html(html):
    best = []
    for t in html_tables(html):
        r2 = table_rows(t)
        if len(r2) > len(best): best = r2
    return best


def main(inp, outp):
    """Overlay 4 (05.10.2026): every source is tried; ranking, best first:
    0 spreadsheet whose filename date is the arrival date, 1 undated spreadsheet/csv,
    2 inline HTML table above any quoted reply, 3 plain-text table, 4 spreadsheet with another date,
    5 table inside quoted (replied-to) text. Ties: more rows."""
    msg = load_message(inp)
    subject = msg.get("subject", ""); sender = msg.get("from", ""); date = msg.get("date", "")
    recv = _received_date(date)
    tried = []; cands = []; quoted_dates = {}; htmls = []; plains = []; fwd_dates = {}; has_fwd = False; marked = set()
    for part, inner in _walk(msg):
        ct = part.get_content_type(); fn = part.get_filename() or ""; fl = fn.lower()
        if part.is_multipart(): continue
        try:
            payload = part.get_payload(decode=True)
        except Exception:
            payload = None
        if payload is None: continue
        fdate = _date_in(fn) if fn else None
        sheet_prio = 0 if (fdate and fdate == recv) else (1 if not fdate else 4)
        n0, t0 = len(cands), len(tried)
        if inner is not None:   # 13.12.2026: a part of a forwarded message (message/rfc822) is dated by that message
            has_fwd = True
            idate = fdate or _received_date(inner)
            sheet_prio = 0 if idate and idate == recv else 4
        try:
            if fl.endswith((".xlsx", ".xlsm")) or "spreadsheetml" in ct:
                label = "attachment:%s" % fn; tried.append(label)
                cands.append((sheet_prio, rows_from_xlsx(payload), label, fdate))
            elif fl.endswith(".xls") or ct == "application/vnd.ms-excel":
                label = "attachment:%s" % fn
                try:
                    cands.append((sheet_prio, rows_from_xls(payload), label, fdate)); tried.append(label)
                except ImportError:
                    tried.append(label + " (xls: run pip install xlrd --break-system-packages, then re-run)")
            elif fl.endswith(".csv") or ct == "text/csv":
                label = "attachment:%s" % fn; tried.append(label)
                cands.append((sheet_prio, rows_from_csv(payload), label, fdate))
            elif fl.endswith((".htm", ".html")) or ct == "text/html":
                html = payload.decode(part.get_content_charset() or "utf-8", "replace")
                if not fn:
                    htmls.append(html)
                m = QUOTE_RE.search(html)
                fresh, quoted = (html[:m.start()], html[m.start():]) if m else (html, "")
                label = "attachment:%s" % fn if fn else "inline html"
                tried.append(label)
                cands.append((2 if not fn else sheet_prio, rows_from_html(fresh), label, fdate))
                if quoted:
                    if client_quote_marker(html):
                        marked.add(label + " (quoted part)")
                    tried.append(label + " (quoted part)")
                    qrows, qsent, qsubj, qwhy = quoted_rows(quoted)
                    quoted_dates[label + " (quoted part)"] = (qsent, qsubj, qwhy)
                    cands.append((5, qrows, label + " (quoted part)", None))
            elif ct == "text/plain" and not fn:
                txt = payload.decode(part.get_content_charset() or "utf-8", "replace")
                plains.append(txt)
                cut = re.search(r"^(>|-----Original Message-----|On .{5,80} wrote:|From: )", txt, re.M)
                tried.append("plain text")
                cands.append((3, rows_from_text(txt[:cut.start()] if cut else txt), "plain text", None))
        except Exception as e:
            tried.append("%s (error %s)" % (fn or ct, e.__class__.__name__))
        if inner is not None:   # relabel this part's candidates; inline text ranks with the quoted part
            for k in range(n0, len(cands)):
                pr, rws, lab, fd = cands[k]
                nlab = "forwarded message " + lab
                q = quoted_dates.pop(lab, None)
                fwd_dates[nlab] = (quoted_list_date(*q)[:2] if q else ((idate, "") if idate else
                                   (None, "the forwarded message has no readable Date header")))
                cands[k] = (pr if lab.startswith("attachment:") else 5, rws, nlab, fd)
            tried[t0:] = ["forwarded message " + t for t in tried[t0:]]
    good = [c for c in cands if c[1]]
    good.sort(key=lambda c: (c[0], -len(c[1])))
    rows, src, fdate = (good[0][1], good[0][2], good[0][3]) if good else ([], "none", None)
    patients = build_patients(rows)
    list_date = fdate if (fdate and fdate == recv) else list_date_from(subject, date, ())
    out = {"subject": subject, "from": sender, "date": date, "list_date": list_date, "received_date": recv,
           "filename_date": fdate, "source_used": src, "sources_tried": tried, "n_rows": len(rows), "patients": patients}
    rep = reply_evidence(msg, subject, htmls, plains, has_fwd)
    if src in ("inline html", "plain text") and rep:
        out["reply"] = rep
    if src in fwd_dates:   # 13.12.2026: the list is in a forwarded message: that message's date
        out["list_date"], why = fwd_dates[src]
        out["forwarded"] = {"date": out["list_date"], "reason": why}
    if src in quoted_dates and (rep or src in marked):   # 13.12.2026: rows only in the quoted part: its own header's date
        qsent, qsubj, qwhy = quoted_dates[src]
        out["list_date"], why, note = quoted_list_date(qsent, qsubj, qwhy)
        out["quoted"] = {"sent_date": qsent, "subject_date": qsubj, "reason": why, "note": note}
    elif src in quoted_dates:   # only a bare <blockquote> (Gmail indent) in an original message: its own list, as before
        out["quoted"] = {"original": True, "reason": "", "note": "a bare <blockquote> in an original message (no reply "
                         "evidence, no mail client quote marker): read as the message's own list"}
    jdump(out, outp)
    print("AS list %s: %d order rows, %d patients (%d standing, %d once-only), source=%s" % (
        out["list_date"], len(rows), len(patients), sum(1 for p in patients if not p["once_only"]),
        sum(1 for p in patients if p["once_only"]), src))
    if "reply" in out:
        print("note: a reply or forward (%s) with only an inline table: not today's list without an attachment dated today "
              "or a readable quoted date" % out["reply"])
    if "forwarded" in out:
        print("note: rows from a forwarded message, dated %s%s" % (out["list_date"], "; " + out["forwarded"]["reason"] if out["forwarded"]["reason"] else ""))
    if "quoted" in out:
        print("note: rows from the quoted part, dated %s by its own header%s" % (out["list_date"], "".join("; " + x for x in (out["quoted"]["reason"], out["quoted"]["note"]) if x)))
    if fdate and fdate != recv:
        print("note: chosen file is dated %s but the email arrived %s" % (fdate, recv))
    print("sources tried:", ", ".join(tried) or "none")
    return 0 if rows else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
