#!/usr/bin/env python3
"""Fellow-edited handout text from the day's service list as a source (Chris, 06.12.2026). No patient data here.

  fellow_edits.py <service_list.json> <census.json> <out dir>
  fellow_edits.py check <synth_delta.py> <out/fellow_edits.json>

The service list (the AMS app's export) carries one write-up per patient (`patients[].handoff`). When a fellow edited
it (`fellow_edited: true`), the text is the team's update or correction to what the run raised: a source for the
synthesis, read like the other day updates. Text not edited by a fellow is the app's own copy of the run's output and
is not a source. Membership is not touched: the service list still drives it in match.py only.

For each census patient, linked to a `patients[]` entry by pid, else by MRN (digits only), whose entry is
fellow_edited (true, 1, "true", "1") with a non-empty handoff: the lines of the text, the Plan block first (a line
starting 'Plan' with the bullet or indented lines under it, up to the next heading or blank line), then the others in
their order; doses stripped (strip_fellow: an allowlist, every number goes but dates, day counters, clock times
and lab or vital values) and the
text, header fields included, made ASCII with no en/em dash (idp10.FOLD). `removed[]` entries are never read. Writes, only when at least one patient has such text:
  out/fellow_edits.txt   one block per patient: '=== <pid> | <room> | <name> | source: Service list, fellow edited
                         <updated_at>' and the lines (the file the synthesis reads, beside out/app_handoffs.txt)
  out/fellow_edits.json  [{pid, mrn, room, name, updated_at, lines}] (the build check reads it)
and removes both files otherwise. Prints 'FELLOW EDITS OK: ...' then a counts-only PROBE line (last).

`check`: census patients with fellow-edited text that synth_delta.py does not declare: declared means a CHANGES
entry for the pid whose source carries "Service list, fellow edited", or a WAIVED entry for the pid whose item is
found in the patient's fellow text (letters only, case-insensitive) or whose reason names the fellow edit (the
synth_delta DELTA and NEW dicts alone do not count). Prints one line per such pid and "FELLOW CHECK: n of m not declared"; always exits 0.
"""
import json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

LABEL = "Service list, fellow edited"
PLAN = re.compile(r"^(?:\*\*|#+\s*)?plan\b", re.I)   # a Plan heading at top level: no indent, no bullet


def mrn_key(v):
    return re.sub(r"\D", "", str(v or "")).lstrip("0")


def is_fellow(v):
    """fellow_edited as the app writes it: true, 1, "true", "True", "1"."""
    if v is True:
        return True
    if isinstance(v, bool):
        return False
    if isinstance(v, (int, float)):
        return v == 1
    return str(v).strip().lower() in ("true", "1")


# Doses never leave this step (06.12.2026 review: an ALLOWLIST, not a list of dose shapes). Every numeric expression
# (digits, written-out numbers, decimals, fractions, ranges, ratios, 'x2') goes, whole, with the unit and frequency
# words attached after it, a leading 'x', a 'then' or 'of' joining it, EXCEPT a number that is
#   (a) part of a date dd/mm or dd/mm/yy(yy) (day 1-31, month 1-12);
#   (b) a day counter: D3, d3, day 3, 'D7 of 14', 'day 3 of 7', 'D3/7';
#   (c) a clock time: 06:00, 6am, 6 pm;
#   (d) right after a lab or vital keyword below (never an antimicrobial name), with its natural unit.
# Lossy on purpose: the processed block is intermediate; the raw text stays in out/app_handoffs.txt.
_W = (r"(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|"
      r"seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|million|"
      r"half|quarter)")
NUMW = r"(?:%s(?:[\s-]+(?:and\s+|a\s+)?%s)*)" % (_W, _W)
NUMD = r"(?:\d+(?:[.,]\d+)*|[.,]\d+|½|¼|¾)"
NUM1 = r"(?:%s|%s)" % (NUMD, NUMW)
# the numeric expression: x2 / 2x / ranges / ratios / '24 million' / '50 000'
NUMX = (r"(?:x\s*)?%s(?:\s*x(?:\s*%s)?)?(?:\s*(?:-|to|/|\\)\s*(?:x\s*)?%s(?:\s*x(?:\s*%s)?)?)*(?:\s+(?:million|thousand|mega))?"
        % (NUM1, NUM1, NUM1, NUM1))
UNITW = (r"(?:milligrams?|micrograms?|grams?|grammes?|kilograms?|mgs?|mcgs?|ugs?|µg|gms?|g|gr|"
         r"international\s+units?|IU|MIU|MU|units?|U|meq|mmol|milli(?:liters?|litres?)|mls?|mL|cc|"
         r"tabs?|tablets?|caps?|capsules?|vials?|amps?|ampoules?|sachets?|puffs?|drops?|doses?|DS|SS|"
         r"kg|kilos?|kilograms?|m2|"
         r"bid|b\.i\.d|tid|t\.i\.d|tds|qid|q\.i\.d|qds|od|o\.d|bd|daily|nocte|mane|stat|once|twice|prn|"
         r"q\s*\d+\s*h(?:rs?|ours?)?|every\s+\d+\s*h(?:rs?|ours?)?|hourly|weekly|"
         r"IV|PO|IM|SC|neb|inh|of|a|days?|d|h|hr|hrs|hours?|weeks?|wks?|months?)")
ATTACH = r"(?:\s*(?:/|\bper\b|\ba\b)?\s*%s\b(?!\s*\d))*" % UNITW   # words after the number, glued by '/', 'per' or a space
LABKW = (r"(?:CRP|WBC|Hb|Hgb|HB|PCT|procalcitonin|creatinine|creat|Cr|CrCl|eGFR|GFR|platelets?|plt|PLT|lactate|"
         r"(?-i:K)|(?-i:Na)|bili(?:rubin)?|temp(?:erature)?|Tmax|(?-i:T)|BP|HR|RR|SpO2|sats?|FiO2|UOP|U/O|urine\s+output|"
         r"trough|AUC|INR|glucose|albumin|ANC|neut(?:rophils?)?|ESR|ferritin|ALT|AST|urea|BUN|pH|MAP)")
LABUNIT = (r"(?:\s*(?:mg/L|mmol/L|g/dL|mg/dL|g/L|umol/L|ml/min(?:/1\.73\s*m2)?|mL/min|mL/h|ml/h|cc/kg/h(?:r)?|ml/kg/h(?:r)?|"
           r"bpm|/min|%|C|deg\s*C|x\s*10\^?9(?:/L)?|K/uL|mmHg|ng/mL|ug/mL|mg\.h/L))?")
LAB = re.compile(r"(?i)(?<![A-Za-z])%s\s*(?:[:=]|\bof\b|\bis\b|\bwas\b|\blevel\b)?\s*[<>~]?\s*%s%s"
                 r"(?:\s*(?:->|>|\bto\b|\bthen\b|,)\s*%s%s)*" % (LABKW, NUMX, LABUNIT, NUMX, LABUNIT))
DATE_F = re.compile(r"(?<![\d/.])(?:0?[1-9]|[12]\d|3[01])/(?:0?[1-9]|1[0-2])(?:/(?:\d{4}|\d{2}))?(?![\d/])")
DAYC_F = re.compile(r"(?i)(?<![A-Za-z])(?:day|D)\s?(?:\d{1,3}|%s)(?:\s*(?:of|/)\s*\d{1,3})?(?![\d.])" % _W)
CLOCK = re.compile(r"(?i)(?<!\d)(?:[01]?\d|2[0-3])[:h][0-5]\d(?:\s?[ap]m)?(?!\d)|(?<![\d.])(?:1[0-2]|0?[1-9])\s?[ap]\.?m\b\.?")
NUMBER = re.compile(r"(?i)(?<![A-Za-z0-9])(?<![A-Za-z]-)(?:\bthen\s+|\band\s+then\s+)?%s%s" % (NUMX, ATTACH))
NUMW_LONE = re.compile(r"(?i)\b%s\b" % NUMW)
NOT_ABX_KW = None
EXTRA_ABX = re.compile(r"\b(?:co-?trimoxazole|trimoxazole|cotrim)\b", re.I)   # kept for callers; the allowlist needs no names


def strip_fellow(s):
    """Doses out of a fellow-edited line by the allowlist above: a number survives only inside a date, a day counter,
    a clock time or a lab/vital value; every other numeric expression goes whole with its attached words."""
    s = s or ""
    keep = []

    def hold(m):
        keep.append(m.group(0))
        return "\x01%s\x01" % chr(0xE000 + len(keep) - 1)  # no digit in a placeholder: NUMBER would take it
    for rx in (CLOCK, DAYC_F, DATE_F, LAB):
        s = rx.sub(hold, s)
    s = NUMBER.sub(" ", s)
    s = re.sub(r"(?i)(?<![A-Za-z])x\s*(?=[\s,;.)]|$)", " ", s)        # a lone 'x' left by 'x2' forms
    s = re.sub(r"(?i)\s*\b(?:then|and then)\s*(?=$|[,;.)])", "", s)  # 'then' whose number went
    s = re.sub(r"(?i)\b(?:of|per)\s*(?=$|[,;.)])", "", s)
    s = re.sub(r"\(\s*[,;/]*\s*\)", "", s)
    s = re.sub(r"\s+([,;.)])", r"\1", s)
    s = re.sub(r"([,;])(?:\s*[,;])+", r"\1", s)
    s = re.sub("\x01(.)\x01", lambda m: keep[ord(m.group(1)) - 0xE000], s)
    return re.sub(r"\s{2,}", " ", s).strip(" ,;/")


def fold_ascii(s):
    """en/em dash and the other typographic signs folded (idp10.FOLD), then ASCII only; no dose rule here."""
    from idp10 import FOLD
    s = str(s or "")
    for k, v in (("\u00bd", " 0.5 "), ("\u00bc", " 0.25 "), ("\u00be", " 0.75 "), ("\u2153", " 0.33 "), ("\u2154", " 0.67 ")):
        s = s.replace(k, v)  # a fraction sign becomes a number the dose rules see (never '?')
    for k, v in FOLD.items():
        s = s.replace(k, v)
    return s.encode("ascii", "replace").decode("ascii")


def clean_line(s):
    """No dose, no en/em dash, ASCII only."""
    s = fold_ascii(strip_fellow(fold_ascii(s)))
    return re.sub(r"\s{2,}", " ", s).strip(" ,;")


def clean_field(s):
    """A header field (room, name, updated_at): ASCII, no en/em dash, one line."""
    return re.sub(r"\s+", " ", fold_ascii(s)).strip()


HEADING = re.compile(r"^\s*[A-Za-z][A-Za-z /&()-]{0,30}:")
BULLET = re.compile(r"^(?:\s+\S|\s*(?:[-*\u2022\u2013\u2014>]|\d{1,2}[.)])\s*\S)")


def ordered_lines(text):
    """The text's lines (blank ones dropped), Plan blocks first: a 'Plan' line with the bullet or indented lines
    under it, up to the next heading or blank line, moved as a unit; the other lines after, in their order."""
    raw = str(text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")  # CRLF first: no false blank line
    plan, rest, i = [], [], 0
    while i < len(raw):
        l = raw[i]
        if PLAN.match(l):  # the raw line: an indented or bulleted 'Plan' inside another list stays where it is
            plan.append(l.strip()); i += 1
            while i < len(raw) and raw[i].strip() and BULLET.match(raw[i]) and not (HEADING.match(raw[i]) and not raw[i][:1].isspace()):
                plan.append(raw[i].strip()); i += 1
            continue
        if l.strip():
            rest.append(l.strip())
        i += 1
    return plan + rest


def extract(svc, census):
    """(blocks, counts). census: the 'patients' list of out/census.json (pid, mrn, room, name)."""
    pts = [q for q in (svc or {}).get("patients") or [] if isinstance(q, dict)]
    by_pid = {q.get("pid"): q for q in pts if q.get("pid")}
    by_mrn = {}
    for q in pts:
        if mrn_key(q.get("mrn")):
            by_mrn.setdefault(mrn_key(q.get("mrn")), q)
    n = {"entries": len(pts), "fellow": sum(1 for q in pts if is_fellow(q.get("fellow_edited"))),
         "fellow_loose": sum(1 for q in pts if is_fellow(q.get("fellow_edited")) and q.get("fellow_edited") is not True),
         "removed": len((svc or {}).get("removed") or []), "by_pid": 0, "by_mrn": 0, "empty": 0, "plan": 0, "lines": 0}
    blocks, used = [], set()
    for c in census or []:
        q, how = by_pid.get(c.get("pid")), "by_pid"
        if q is None and mrn_key(c.get("mrn")):
            q, how = by_mrn.get(mrn_key(c.get("mrn"))), "by_mrn"
        if q is None or not is_fellow(q.get("fellow_edited")) or id(q) in used:
            continue
        used.add(id(q))
        lines = [x for x in (clean_line(l) for l in ordered_lines(q.get("handoff"))) if x]
        if not lines:
            n["empty"] += 1
            continue
        n[how] += 1
        n["plan"] += sum(1 for l in lines if PLAN.match(l))  # Plan heading lines (top level, first in the block)
        n["lines"] += len(lines)
        blocks.append({"pid": clean_field(c.get("pid")), "mrn": clean_field(c.get("mrn") or q.get("mrn")),
                       "room": clean_field(c.get("room") or q.get("room")) or "?", "name": clean_field(c.get("name") or q.get("name")),
                       "updated_at": clean_field(q.get("updated_at")) or "?", "lines": lines})
    n["linked"] = n["by_pid"] + n["by_mrn"]
    n["not_on_census"] = sum(1 for q in pts if is_fellow(q.get("fellow_edited")) and id(q) not in used)
    return blocks, n


def render(blocks):
    L = ["# Fellow-edited service list text: the team's update or correction to what the run raised. Declare what it",
         "# changes in CHANGES like any other update; a marked clash with another source is a conflicts entry.", ""]
    for b in blocks:
        L.append("=== %s | %s | %s | source: %s %s" % (b["pid"], b["room"], b["name"], LABEL, b["updated_at"]))
        L += ["  " + l for l in b["lines"]]
        L.append("")
    return "\n".join(L)


def write(svc_p, census_p, out):
    svc = json.load(open(svc_p, encoding="utf-8")) if svc_p and os.path.exists(svc_p) else {}
    cen = json.load(open(census_p, encoding="utf-8")) if os.path.exists(census_p) else {}
    blocks, n = extract(svc if isinstance(svc, dict) else {}, (cen or {}).get("patients") or [])
    tp, jp = os.path.join(out, "fellow_edits.txt"), os.path.join(out, "fellow_edits.json")
    if blocks:
        open(tp, "w", encoding="utf-8").write(render(blocks))
        json.dump(blocks, open(jp, "w", encoding="utf-8"), ensure_ascii=True, indent=1)
    else:
        for p in (tp, jp):
            if os.path.exists(p):
                os.remove(p)
    print("FELLOW EDITS OK: %s" % ("out/fellow_edits.txt, %d patient(s)" % len(blocks) if blocks else "no fellow-edited text for a census patient"))
    print("PROBE fellow_edits: %d service list entries, %d fellow edited (%d marked as text or number), %d linked to census "
          "(%d by pid, %d by MRN), %d fellow edited not on census, %d with empty text, %d removed entries not read; %d lines, "
          "%d Plan lines" % (n["entries"], n["fellow"], n["fellow_loose"], n["linked"], n["by_pid"], n["by_mrn"], n["not_on_census"],
                             n["empty"], n["removed"], n["lines"], n["plan"]))
    return blocks


def undeclared(delta_mod, blocks):
    """pids with fellow-edited text that synth_delta.py does not declare: a CHANGES entry whose source carries the
    label, or a WAIVED entry, declares it; DELTA and NEW alone do not."""
    ch = getattr(delta_mod, "CHANGES", None) or {}
    wv = getattr(delta_mod, "WAIVED", None) or {}
    ch = ch if isinstance(ch, dict) else {}
    wv = wv if isinstance(wv, dict) else {}

    def norm(t):
        return re.sub(r"\s+", " ", re.sub(r"[^a-z]+", " ", str(t or "").lower())).strip()

    texts = {b.get("pid"): norm(" ".join(b.get("lines") or [])) for b in blocks}

    def declared(pid):
        # a waiver declares the edit only when its item is in the patient's fellow text, or its reason names the edit
        for w in wv.get(pid) or []:
            if not isinstance(w, dict):
                continue
            it = norm(w.get("item"))
            if (it and it in texts.get(pid, "")) or "fellow" in str(w.get("reason") or "").lower():
                return True
        es = ch.get(pid) or []
        return any(isinstance(e, dict) and LABEL.lower() in str(e.get("source") or "").lower() for e in es)
    return [b for b in blocks if not declared(b.get("pid"))]


def main():
    a = sys.argv[1:]
    if a[:1] == ["check"] and len(a) == 3:
        import importlib.util
        spec = importlib.util.spec_from_file_location("synth_delta", a[1])
        mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
        blocks = json.load(open(a[2], encoding="utf-8")) if os.path.exists(a[2]) else []
        miss = undeclared(mod, blocks)
        for b in miss:
            print("FELLOW UNDECLARED %s %s: fellow-edited service list text (%s %s) has no CHANGES entry with that source "
                  "and no WAIVED entry" % (b["pid"], b.get("room", "?"), LABEL, b.get("updated_at", "?")))
        print("FELLOW CHECK: %d of %d not declared" % (len(miss), len(blocks)))
        return 0
    if len(a) != 3:
        sys.exit(__doc__)
    write(a[0], a[1], a[2])
    return 0


if __name__ == "__main__":
    sys.exit(main())
