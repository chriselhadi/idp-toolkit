#!/usr/bin/env python3
"""Fellow-edited handout text from the day's service list as a source (Chris, 06.12.2026). No patient data here.

  fellow_edits.py <service_list.json> <census.json> <out dir>
  fellow_edits.py check <synth_delta.py> <out/fellow_edits.json>

The service list (the AMS app's export) carries one write-up per patient (`patients[].handoff`). When a fellow edited
it (`fellow_edited: true`), the text is the team's update or correction to what the run raised: a source for the
synthesis, read like the other day updates, and the only write-ups the clash rule below applies to. Write-ups not
edited by a fellow stay sources exactly as before (out/app_handoffs.txt, the coverage gate); this step writes no block
for them. Membership is not touched: the service list still drives it in match.py only.

For each census patient, linked to a `patients[]` entry by pid (first, for every patient), else by MRN (digits
only; only entries whose pid matches no census patient, and only when one unlinked census patient has that MRN;
each entry used once), whose entry is
fellow_edited (true, 1, "true", "1") with a non-empty handoff: the fellow's text as written, ASCII folded, with the
top-level Plan block first (the Plan heading and every line after it up to the next top-level heading or blank line),
then the other lines in their order with their indentation and blank lines. The only changes: CRLF read as LF,
bullets, dashes and typographic signs folded, accents dropped, ASCII, trailing spaces stripped; header fields the
same. Nothing is
removed from the text: numbers, doses, dates and labs stay as written. It is a source: the output rules (no dose, no
dash, no invention) and their checks (validate_synth, checks_R) apply to what the synthesis writes from it.
On a marked clash with another source the fellow's edit wins as the patient's value and a conflicts entry names what
disagrees. Not overridden: restricted and broad-spectrum antimicrobials (whether given, per the AS list; drug dates
follow section 2), the admission date, and culture results (Daily Cultures and the Culture Digest); for those the edit
only raises the conflicts entry. Age, room, identity and membership are outside the rule (no conflicts entry). A
source received after the edit's updated_at that reports a new event is a newer update, not a clash (Chris,
06.12.2026). This module only writes the block; the rule is applied by the synthesis.
`removed[]` entries are never read. Writes, only when at least one patient has such text:
  out/fellow_edits.txt   one block per patient: '=== <pid> | <room> | <name> | source: Service list, fellow edited
                         <updated_at>' and the lines (the file the synthesis reads, beside out/app_handoffs.txt)
  out/fellow_edits.json  [{pid, mrn, room, name, updated_at, lines}] (the build check reads it)
and removes both files otherwise. Prints 'FELLOW EDITS OK: ...' then a counts-only PROBE line (last).

`check`: census patients with fellow-edited text that synth_delta.py does not declare: declared means a CHANGES
entry for the pid whose source carries "Service list, fellow edited", or a WAIVED entry for the pid whose reason
contains "fellow edit" (item empty: the coverage gate ignores a waiver with an empty item). The synth_delta DELTA
and NEW dicts alone do not count. Prints one line per such pid and "FELLOW CHECK: n of m not declared"; always exits 0.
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


FRACTIONS = {"\u00bd": "1/2", "\u00bc": "1/4", "\u00be": "3/4", "\u2153": "1/3", "\u2154": "2/3", "\u215b": "1/8"}
DASHES = {"\u2212": "-", "\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2015": "-", "\u00a0": " ", "\u202f": " "}


BULLETS = "\u2022\u2023\u2043\u2219\u25aa\u25ab\u25cf\u25cb\u25e6\u25a0\u25a1\u25b8\u25ba\u2756\u27a2\u2794\u00b7"


def fold_ascii(s):
    """ASCII folded, never a '?': bullet glyphs -> '-', fractions -> '1/2' ('x\u00bd' -> 'x 1/2'), dashes and other
    typographic signs folded (idp10.FOLD, unicode minus, non-breaking spaces), micro sign -> 'u', then NFKD with the
    combining marks dropped ('Jos\u00e9' -> 'Jose'); anything still not ASCII is dropped. Nothing else is changed."""
    import unicodedata
    from idp10 import FOLD
    s = str(s or "")
    for ch in BULLETS:
        s = s.replace(ch, "-")
    for k, v in FRACTIONS.items():
        s = re.sub(r"(?<=[0-9A-Za-z])" + k, " " + v, s).replace(k, v)
    for k, v in list(DASHES.items()) + list(FOLD.items()) + [("\u03bc", "u")]:
        s = s.replace(k, v)
    s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))
    return s.encode("ascii", "ignore").decode("ascii")


def clean_line(s):
    """The line as written, ASCII folded: indentation and spacing inside the line kept, trailing spaces stripped."""
    return fold_ascii(s).rstrip()


def clean_field(s):
    """A header field (room, name, updated_at): ASCII, no en/em dash, one line."""
    return re.sub(r"\s+", " ", fold_ascii(s)).strip()


HEAD_WORDS = (r"(?:hx|history|pmh|dx|diagnosis|issues?|problems?|micro(?:biology)?|cultures?|cx|abx|antibiotics?|"
              r"antimicrobials?|meds?|medications?|labs?|imaging|radiology|pendings?|notes?|assessment|impression|"
              r"vitals?|exam|covid|isolation|lines?|devices?|allerg(?:y|ies)|background|course|summary|update|plan)")
TOP_HEADING = re.compile(r"^(?:[A-Za-z][^:]{0,40}:\s*$|%s\b\s*[:\-])" % HEAD_WORDS, re.I)


def ordered_lines(text):
    """The text's lines with the Plan blocks first. A Plan block is a top-level 'Plan' heading line (no indent, no
    bullet) and every line after it, plain or bulleted or indented, up to the next top-level heading (a line without
    indent that ends in ':' or starts with a known heading word and ':') or the first blank line; the blocks move
    together, in their order. The other lines keep their order, indentation, inner spacing and blank lines (runs of
    blank lines made one, none at the ends); only trailing spaces are stripped. CRLF is read as one line break."""
    raw = [l.rstrip() for l in str(text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    plan, rest, i = [], [], 0
    while i < len(raw):
        l = raw[i]
        if PLAN.match(l):
            plan.append(l); i += 1
            while i < len(raw) and raw[i].strip() and not (not raw[i][:1].isspace() and TOP_HEADING.match(raw[i])):
                plan.append(raw[i]); i += 1
            continue
        rest.append(l)
        i += 1
    out = []
    for l in plan + rest:
        if l.strip() or (out and out[-1].strip()):
            out.append(l)
    while out and not out[-1].strip():
        out.pop()
    return out


def extract(svc, census):
    """(blocks, counts). census: the 'patients' list of out/census.json (pid, mrn, room, name)."""
    pts = [q for q in (svc or {}).get("patients") or [] if isinstance(q, dict)]
    by_pid = {}
    for q in pts:
        if q.get("pid"):
            by_pid.setdefault(q.get("pid"), q)
    n = {"entries": len(pts), "fellow": sum(1 for q in pts if is_fellow(q.get("fellow_edited"))),
         "fellow_loose": sum(1 for q in pts if is_fellow(q.get("fellow_edited")) and q.get("fellow_edited") is not True),
         "removed": len((svc or {}).get("removed") or []), "by_pid": 0, "by_mrn": 0, "empty": 0, "plan": 0, "lines": 0}
    # two passes: every census patient by pid first; then only entries whose pid matches no census patient, by MRN
    cen_pids = {c.get("pid") for c in census or [] if c.get("pid")}
    link, taken = {}, set()
    for c in census or []:
        q = by_pid.get(c.get("pid"))
        if q is not None and id(q) not in taken:
            link[id(c)] = (q, "by_pid"); taken.add(id(q))
    by_mrn = {}
    for q in pts:
        if mrn_key(q.get("mrn")) and q.get("pid") not in cen_pids and id(q) not in taken:
            by_mrn.setdefault(mrn_key(q.get("mrn")), q)
    open_mrn = {}
    for c in census or []:
        if id(c) not in link and mrn_key(c.get("mrn")):
            open_mrn[mrn_key(c.get("mrn"))] = open_mrn.get(mrn_key(c.get("mrn")), 0) + 1
    for c in census or []:
        if id(c) in link or not mrn_key(c.get("mrn")) or open_mrn.get(mrn_key(c.get("mrn"))) != 1:
            continue  # an MRN two unlinked census patients share links no one (ambiguous)
        q = by_mrn.get(mrn_key(c.get("mrn")))
        if q is not None and id(q) not in taken:
            link[id(c)] = (q, "by_mrn"); taken.add(id(q))
    blocks, used = [], set()
    for c in census or []:
        q, how = link.get(id(c), (None, None))
        if q is None or not is_fellow(q.get("fellow_edited")):
            continue
        used.add(id(q))
        lines = [clean_line(l) for l in ordered_lines(q.get("handoff"))]
        lines = [l for l in lines if l.strip()] and lines
        if not lines:
            n["empty"] += 1
            continue
        n[how] += 1
        n["plan"] += sum(1 for l in lines if PLAN.match(l))  # Plan heading lines (top level, first in the block)
        n["lines"] += sum(1 for l in lines if l.strip())
        blocks.append({"pid": clean_field(c.get("pid")), "mrn": clean_field(c.get("mrn") or q.get("mrn")),
                       "room": clean_field(c.get("room") or q.get("room")) or "?", "name": clean_field(c.get("name") or q.get("name")),
                       "updated_at": clean_field(q.get("updated_at")) or "?", "lines": lines})
    n["linked"] = n["by_pid"] + n["by_mrn"]
    n["not_on_census"] = sum(1 for q in pts if is_fellow(q.get("fellow_edited")) and id(q) not in used)
    return blocks, n


def render(blocks):
    L = ["# Fellow-edited service list text: the team's update or correction to what the run raised. Declare what it",
         "# changes in CHANGES like any other update. On a marked clash with another source the fellow's edit wins and a",
         "# conflicts entry names what disagrees. Not overridden: restricted and broad-spectrum antimicrobials (whether",
         "# given, per the AS list; drug dates follow section 2), the admission date, and culture results (Daily Cultures",
         "# and the Culture Digest); for those the edit only raises the conflicts entry. Age, room, identity and",
         "# membership are outside the rule (no conflicts entry). A source received after the edit's updated_at that",
         "# reports a new event is a newer update, not a clash.", ""]
    for b in blocks:
        L.append("=== %s | %s | %s | source: %s %s" % (b["pid"], b["room"], b["name"], LABEL, b["updated_at"]))
        L += [("  " + l) if l.strip() else "" for l in b["lines"]]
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
    label declares it; so does a WAIVED entry whose reason contains 'fellow edit' (its item plays no part here; written
    empty, the coverage gate ignores it). The DELTA and NEW dicts alone do not."""
    ch = getattr(delta_mod, "CHANGES", None) or {}
    wv = getattr(delta_mod, "WAIVED", None) or {}
    ch = ch if isinstance(ch, dict) else {}
    wv = wv if isinstance(wv, dict) else {}

    def declared(pid):
        # a waiver declares the edit only by a reason containing 'fellow edit'; its item is not looked at
        for w in wv.get(pid) or []:
            if isinstance(w, dict) and "fellow edit" in str(w.get("reason") or "").lower():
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
