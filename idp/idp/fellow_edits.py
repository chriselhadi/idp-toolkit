#!/usr/bin/env python3
"""Fellow-edited handout text from the day's service list as a source (Chris, 06.12.2026). No patient data here.

  fellow_edits.py <service_list.json> <census.json> <out dir>
  fellow_edits.py check <synth_delta.py> <out/fellow_edits.json>

The service list (the AMS app's export) carries one write-up per patient (`patients[].handoff`). When a fellow edited
it (`fellow_edited: true`), the text is the team's update or correction to what the run raised: a source for the
synthesis, read like the other day updates. Text not edited by a fellow is the app's own copy of the run's output and
is not a source. Membership is not touched: the service list still drives it in match.py only.

For each census patient, linked to a `patients[]` entry by pid, else by MRN (digits only), whose entry is
fellow_edited with a non-empty handoff: the lines of the text, Plan lines first (a line starting 'Plan'), then the
others in their order; doses stripped (parse_wards.peds_strip_doses) and the text made ASCII with no en/em dash
(idp10.clean). `removed[]` entries are never read. Writes, only when at least one patient has such text:
  out/fellow_edits.txt   one block per patient: '=== <pid> | <room> | <name> | source: Service list, fellow edited
                         <updated_at>' and the lines (the file the synthesis reads, beside out/app_handoffs.txt)
  out/fellow_edits.json  [{pid, mrn, room, name, updated_at, lines}] (the build check reads it)
and removes both files otherwise. Prints 'FELLOW EDITS OK: ...' then a counts-only PROBE line (last).

`check`: census patients with fellow-edited text whose pid is in none of DELTA, NEW, CHANGES, WAIVED of
synth_delta.py. Prints one line per such pid and "FELLOW CHECK: n of m not declared"; always exits 0 (a warning).
"""
import json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

LABEL = "Service list, fellow edited"
PLAN = re.compile(r"^\W*plan\b", re.I)


def mrn_key(v):
    return re.sub(r"\D", "", str(v or "")).lstrip("0")


def clean_line(s):
    """No dose, no en/em dash, ASCII only."""
    from parse_wards import peds_strip_doses
    from idp10 import clean
    s = clean(peds_strip_doses(s or ""))
    return re.sub(r"\s{2,}", " ", s).strip(" ,;")


def ordered_lines(text):
    """The text's non-empty lines, Plan lines first, the others after in their order."""
    lines = [l.strip() for l in str(text or "").replace("\r", "\n").split("\n") if l.strip()]
    plan = [l for l in lines if PLAN.match(l)]
    return plan + [l for l in lines if not PLAN.match(l)]


def extract(svc, census):
    """(blocks, counts). census: the 'patients' list of out/census.json (pid, mrn, room, name)."""
    pts = [q for q in (svc or {}).get("patients") or [] if isinstance(q, dict)]
    by_pid = {q.get("pid"): q for q in pts if q.get("pid")}
    by_mrn = {}
    for q in pts:
        if mrn_key(q.get("mrn")):
            by_mrn.setdefault(mrn_key(q.get("mrn")), q)
    n = {"entries": len(pts), "fellow": sum(1 for q in pts if q.get("fellow_edited") is True),
         "removed": len((svc or {}).get("removed") or []), "by_pid": 0, "by_mrn": 0, "empty": 0, "plan": 0, "lines": 0}
    blocks, used = [], set()
    for c in census or []:
        q, how = by_pid.get(c.get("pid")), "by_pid"
        if q is None and mrn_key(c.get("mrn")):
            q, how = by_mrn.get(mrn_key(c.get("mrn"))), "by_mrn"
        if q is None or q.get("fellow_edited") is not True or id(q) in used:
            continue
        used.add(id(q))
        lines = [x for x in (clean_line(l) for l in ordered_lines(q.get("handoff"))) if x]
        if not lines:
            n["empty"] += 1
            continue
        n[how] += 1
        n["plan"] += sum(1 for l in lines if PLAN.match(l))
        n["lines"] += len(lines)
        blocks.append({"pid": c.get("pid"), "mrn": c.get("mrn") or q.get("mrn") or "", "room": c.get("room") or q.get("room") or "?",
                       "name": c.get("name") or q.get("name") or "", "updated_at": q.get("updated_at") or "?", "lines": lines})
    n["linked"] = n["by_pid"] + n["by_mrn"]
    n["not_on_census"] = sum(1 for q in pts if q.get("fellow_edited") is True and id(q) not in used)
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
        json.dump(blocks, open(jp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    else:
        for p in (tp, jp):
            if os.path.exists(p):
                os.remove(p)
    print("FELLOW EDITS OK: %s" % ("out/fellow_edits.txt, %d patient(s)" % len(blocks) if blocks else "no fellow-edited text for a census patient"))
    print("PROBE fellow_edits: %d service list entries, %d fellow edited, %d linked to census (%d by pid, %d by MRN), "
          "%d fellow edited not on census, %d with empty text, %d removed entries not read; %d lines, %d Plan lines"
          % (n["entries"], n["fellow"], n["linked"], n["by_pid"], n["by_mrn"], n["not_on_census"], n["empty"], n["removed"],
             n["lines"], n["plan"]))
    return blocks


def undeclared(delta_mod, blocks):
    """pids with fellow-edited text that synth_delta.py names in none of DELTA, NEW, CHANGES, WAIVED."""
    seen = set()
    for k in ("DELTA", "NEW", "CHANGES", "WAIVED"):
        v = getattr(delta_mod, k, None) or {}
        if isinstance(v, dict):
            seen |= set(v)
    return [b for b in blocks if b.get("pid") not in seen]


def main():
    a = sys.argv[1:]
    if a[:1] == ["check"] and len(a) == 3:
        import importlib.util
        spec = importlib.util.spec_from_file_location("synth_delta", a[1])
        mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
        blocks = json.load(open(a[2], encoding="utf-8")) if os.path.exists(a[2]) else []
        miss = undeclared(mod, blocks)
        for b in miss:
            print("FELLOW UNDECLARED %s %s: fellow-edited service list text (%s %s) is in none of DELTA, NEW, CHANGES, WAIVED"
                  % (b["pid"], b.get("room", "?"), LABEL, b.get("updated_at", "?")))
        print("FELLOW CHECK: %d of %d not declared" % (len(miss), len(blocks)))
        return 0
    if len(a) != 3:
        sys.exit(__doc__)
    write(a[0], a[1], a[2])
    return 0


if __name__ == "__main__":
    sys.exit(main())
