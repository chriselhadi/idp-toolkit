#!/usr/bin/env python3
"""Run speedups (29.11.2026): ward rows link to their patient, and fewer Sheets calls at post. Fictional data only.

Usage: test_speedups.py <toolkit idp/idp dir> <workdir>
Prints "CHECK <name> OK" per check; exit 1 on the first failure; "SPEEDUPS TESTS OK" at the end.

  W1  parse_wards: a table nested in the patient cell (escaped pipes) no longer drops the row; an MRN in cell 0 is kept
  W2  ward_lookup: long registry name vs short ward name, hyphenated middle names, room plus surname, MRN
  W3  siblings with one surname never take each other's row; age and MRN still rule a row out
  W4  assign_ward_rows: one row serves one patient (strongest link wins; an exact tie links none and is flagged)
  P1  coalesce_ops: fewer ops, same cells written, order kept, never across tabs or columns, size cap
  P2  chkw-range: one read-back over several ops, per op lines and a summary; mismatch, cover and tab errors
  P3  run.py op prints range and values only; chkw per op skips null cells; run.py coalesce
  P4  review: an op overlapping an earlier op starts a new read block and INDEX lists it under OVERLAPS; a non plain
      range gets a chkw line; READS cover ops 1..n of every file once; null and "" stay distinct; idp11 op as run.py op
"""
import json, os, random, shutil, subprocess, sys

I, W = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
shutil.rmtree(W, ignore_errors=True)
os.makedirs(W)
sys.path.insert(0, I)
PY = sys.executable
RUN = os.path.join(I, "run.py")

import parse_wards  # noqa: E402
import match  # noqa: E402
import run as R  # noqa: E402


def ok(name, cond, detail=""):
    if not cond:
        print("CHECK %s FAILED%s" % (name, (": " + str(detail)[-2500:]) if detail else ""))
        sys.exit(1)
    print("CHECK %s OK" % name)


def J(p, o=None):
    if o is None:
        return json.load(open(p, encoding="utf-8"))
    json.dump(o, open(p, "w", encoding="utf-8"), ensure_ascii=False)


def run(*args):
    r = subprocess.run([PY] + [str(x) for x in args], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


# ======================================================================= W1 parser
CLIN = "| 70 yo KTH: HTN, DM. CC: fever three days | 1) Fever: cultures sent 27/11 | Anti-microb: Cefepime q8h (27/11-) | F/U cultures 28/11 | stable overnight |"
DOC = "\n".join([
    "# **4th Floor (D): 1234**",
    "| \\*\\*Patient\\*\\* | \\*\\*History\\*\\* | \\*\\*Active points\\*\\* | \\*\\*Medication\\*\\* | \\*\\*Pendings\\*\\*  | \\*\\*Synthesis by receiver\\*\\* |",
    "| :-: | :-: | :-: | :-: | :-: | :-: |",
    "| \\# \\*\\*Zora Testfamily\\*\\*  \\# Room 418B \\# \\*\\*UC Dr. Example\\*\\* \\*\\*Cs ID\\*\\* \\# \\*\\*DOA: 23/10/26\\*\\* MRN: 9900123 "
    "\\# Allergies: NKDFA  &#10;  \\# \\*\\*Full Code\\*\\* \\|  \\|&#10;\\| :-: \\|&#10;\\|   \\|&#10;   " + CLIN,
    "| \\# \\*\\*Omar Placeholder\\*\\* Room 419 \\*\\*UC Dr Example\\*\\* \\# \\*\\*DOA: 25/11/26\\*\\* path C:\\\\ " + CLIN,
])
rows = parse_wards.parse_rows(DOC, "floors")
names = [r["name"] for r in rows]
ok("w1_nested_table_row_kept", "Zora Testfamily" in names, names)
z = next(r for r in rows if r["name"] == "Zora Testfamily")
ok("w1_nested_row_fields", z["room"] == "418B" and z["doa"] == "23/10/26" and z["id_consult"] and z["mrn"] == "9900123"
   and "Cefepime" in z["cells"].get("ABX", "") and "stable overnight" in z["cells"].get("SYNTHESIS", ""), z)
ok("w1_escaped_backslash_still_splits", "Omar Placeholder" in names and len(parse_wards.split_row("| a \\\\| b |")) == 4
   and len(parse_wards.split_row("| a \\| b |")) == 3, names)

# ======================================================================= W2 links
def row(name, room="?", doc="floors", text="", mrn=None, doa=None):
    return {"doc": doc, "name": name, "room": room, "text": text, "mrn": mrn, "doa": doa}


WARDS = [row("Zora Testfamily", "418B"), row("Kamal Exampleson", "511A"), row("Rima Sample-Name", "602"),
         row("Testmann", "703B"), row("Lina Fakeworth", "704A", mrn="8800555")]
ok("w2_long_registry_vs_short", match.ward_lookup(WARDS, "ZORA MIDDLE-MIDDLE TESTFAMILY") == [WARDS[0]])
ok("w2_five_given_names", match.ward_lookup(WARDS, "KAMAL ALPHA BETA-GAMMA DELTA EXAMPLESON") == [WARDS[1]])
ok("w2_hyphenated_surname_part", match.ward_lookup(WARDS, "RIMA FATHERNAME SAMPLE-NAME") == [WARDS[2]])
ok("w2_room_plus_surname", match.ward_lookup(WARDS, "HANA GIVEN TESTMANN", room="703B") == [WARDS[3]]
   and match.ward_lookup(WARDS, "HANA GIVEN TESTMANN", room="703A") == [] and match.ward_lookup(WARDS, "HANA GIVEN TESTMANN") == [])
ok("w2_room_bare_number", match.ward_lookup([row("Testmann", "703")], "HANA TESTMANN", room="703B") != [])
ok("w2_room_alone_never", match.ward_lookup(WARDS, "Nobody Else", room="418B") == [])
ok("w2_mrn_link", match.ward_lookup(WARDS, "L. F.", mrn="880055") == [WARDS[4]] and match.ward_lookup(WARDS, "Totally Different", mrn="8800555") == [WARDS[4]])
ok("w2_mrn_differs_rules_out", match.ward_lookup(WARDS, "LINA FAKEWORTH", mrn="1234567") == [])
ok("w2_translit_given", match.ward_lookup([row("Mohammad Exampleson")], "MOHAMAD JOSEPH EXAMPLESON") != [])

# ======================================================================= W3 siblings, age
SIB = [row("Rana Siblingly", "301"), row("Samir Siblingly", "302"), row("Rami Siblingly", "303")]
ok("w3_sibling_not_linked", match.ward_lookup(SIB[:1], "RAMI KHALIL SIBLINGLY") == [] and match.ward_lookup(SIB[:1], "Rami Siblingly") == [])
ok("w3_sibling_shared_father_name", match.ward_lookup([row("Rana Khalil Siblingly")], "RAMI KHALIL SIBLINGLY") == [])
ok("w3_samira_not_samir", match.ward_lookup(SIB[1:2], "SAMIRA SIBLINGLY") == [] and match.ward_lookup([row("Ramzi Siblingly")], "RAMI SIBLINGLY") == [])
ok("w3_sibling_even_in_room", match.ward_lookup(SIB[:1], "RAMI SIBLINGLY", room="301") == [])
ok("w3_own_row_among_siblings", match.ward_lookup(SIB, "RAMI KHALIL SIBLINGLY") == [SIB[2]])
ok("w3_age_rules_out", match.ward_lookup([row("Zora Testfamily", text="HDR: 40 yo lady")], "ZORA TESTFAMILY", age=71) == []
   and match.ward_lookup([row("Zora Testfamily", text="HDR: 71 yo lady")], "ZORA TESTFAMILY", age=71) != [])

# ======================================================================= W4 one to one
WR = [row("Zora Testfamily", "418B"), row("Zora Testfamily", "418B", doc="cardio")]
got, fl = match.assign_ward_rows(WR, [("P1", "ZORA MIDDLE TESTFAMILY", "418B", None, None), ("P2", "ZORA TESTFAMILY", "520", None, None)])
ok("w4_strongest_link_wins", got["P1"] == WR and got["P2"] == [] and not fl, (got, fl))
got, fl = match.assign_ward_rows(WR[:1], [("P1", "ZORA TESTFAMILY", None, None, None), ("P2", "ZORA TESTFAMILY", None, None, None)])
ok("w4_tie_links_none", got == {"P1": [], "P2": []} and len(fl) == 1 and "P1, P2" in fl[0], (got, fl))
got, fl = match.assign_ward_rows(SIB, [("P1", "RANA SIBLINGLY", "301", None, None), ("P2", "SAMIR SIBLINGLY", "302", None, None),
                                       ("P3", "RAMI SIBLINGLY", "303", None, None)])
ok("w4_siblings_each_own_row", got == {"P1": [SIB[0]], "P2": [SIB[1]], "P3": [SIB[2]]}, got)

# ======================================================================= P1 coalesce
random.seed(7)


def mkrow(w, tag):
    return ["%s%d" % (tag, c) for c in range(w)]


def synth_ops():
    """A run shaped like a real feed write: scattered changed rows on four tabs, an appended log in 60 row chunks."""
    ops = []
    for tab, w, n, cl in (("Feed Patients", 28, 26, "AB"), ("Feed Antimicrobials", 8, 65, "H"), ("Feed Micro", 7, 95, "G"),
                          ("Feed Cultures", 13, 79, "M")):
        r = 20
        for _ in range(n):
            r += random.randint(2, 30)
            k = random.choice((1, 1, 1, 2, 3, 5))
            ops.append({"range": "'%s'!A%d:%s%d" % (tab, r, cl, r + k - 1), "values": [mkrow(w, "x%d_" % (r + i)) for i in range(k)]})
            r += k
    r = 5001
    for _ in range(17):
        ops.append({"range": "'Feed Changes'!A%d:G%d" % (r, r + 59), "values": [["2026-11-29", "P%04d" % i, "field", "old " * 6, "new " * 6, "why " * 5, "x"] for i in range(60)]})
        r += 60
    ops.append({"range": "'Evolution'!A2:H3", "values": [mkrow(8, "e"), mkrow(8, "f")]})
    return ops


def cells(ops):
    out = {}
    for o in ops:
        t, r1, c1, _, _ = R.parse_range(o["range"])
        for i, rw in enumerate(o["values"]):
            for j, v in enumerate(rw):
                if v is not None:
                    out[(t, r1 + i, c1 + j)] = v
    return out


OPS = synth_ops()
CO = R.coalesce_ops(OPS)
STRICT = R.coalesce_ops(OPS, max_gap=0)
print("  synthetic: %d ops -> %d coalesced (gap %d), %d touching ranges only; %d read blocks" % (
    len(OPS), len(CO), R.OP_MAX_GAP, len(STRICT), len(R.read_blocks(CO))))
ok("p1_fewer_ops", len(CO) < len(OPS) / 3 and len(STRICT) < len(OPS), (len(OPS), len(CO), len(STRICT)))
ok("p1_same_cells", cells(CO) == cells(OPS) and cells(STRICT) == cells(OPS))
ok("p1_size_cap", all(len(json.dumps({"range": o["range"], "values": o["values"]}, ensure_ascii=True)) <= R.OP_MAX_CHARS for o in CO))
order = [p for o in CO for p in (o.get("parts") or [o["range"]])]
ok("p1_order_kept", order == [o["range"] for o in OPS])
ok("p1_one_tab_per_op", all(len({R.parse_range(p)[0] for p in o.get("parts", [o["range"]])}) == 1 for o in CO))
mix = [{"range": "'A'!A1:B1", "values": [["1", "2"]]}, {"range": "'B'!A2:B2", "values": [["3", "4"]]},
       {"range": "'B'!A3:C3", "values": [["5", "6", "7"]]}, {"range": "'B'!A4:C4", "values": [["8", "9", "0"]]},
       {"range": "'B'!A5:C6", "values": [["short"]]}, {"range": "'B'!A7:C7", "values": [["a", "b", "c"]]},
       {"range": "'B'!A40:C40", "values": [["far"]]}]
cm = R.coalesce_ops(mix)
ok("p1_never_across_tabs_or_columns", [o["range"] for o in cm] == ["'A'!A1:B1", "'B'!A2:B2", "'B'!A3:C4", "'B'!A5:C6", "'B'!A7:C7", "'B'!A40:C40"], cm)
gap = R.coalesce_ops([{"range": "'B'!A3:C3", "values": [["1"]]}, {"range": "'B'!A6:C6", "values": [["2"]]}])
ok("p1_gap_rows_are_null", gap == [{"range": "'B'!A3:C6", "values": [["1"], [None] * 3, [None] * 3, ["2"]],
                                    "parts": ["'B'!A3:C3", "'B'!A6:C6"]}], gap)
ok("p1_quoted_tab", R.parse_range("'It''s'!B2:C3") == ("It's", 2, 2, 3, 3) and R.fmt_range("It's", 2, 2, 3, 3) == "'It''s'!B2:C3"
   and R.parse_range("Verification!K5:N9") == ("Verification", 5, 11, 9, 14))

# ======================================================================= P2 chkw-range
of = os.path.join(W, "01_feed_ops.json")
J(of, CO)
tabs = {}
for (t, r, c), v in cells(OPS).items():
    tabs.setdefault(t, {})[(r, c)] = R.norm_cell(v)


def readback(tab, r1, c1, r2, c2, edit=None):
    vals = []
    for r in range(r1, r2 + 1):
        vals.append([tabs[tab].get((r, c), "untouched %d" % r) for c in range(c1, c2 + 1)])  # rows between ops keep their data
    if edit:
        vals[edit[0]][edit[1]] = "changed"
    return {"range": R.fmt_range(tab, r1, c1, r2, c2), "values": vals}


blocks = R.read_blocks(CO)
allok = True
for k1, k2, rng, _plain in blocks:
    t, r1, c1, r2, c2 = R.parse_range(rng)
    p = os.path.join(W, "rb_%d_%d.json" % (k1, k2))
    J(p, readback(t, r1, c1, r2, c2))
    rc, o = run(RUN, "chkw-range", of, k1, k2, p)
    allok = allok and rc == 0 and o.strip().splitlines()[-1].startswith("CHKW RANGE MATCH") and o.count("CHKW MATCH") == k2 - k1 + 1
    if not allok:
        break
ok("p2_every_block_matches", allok, o)
multi = next((b for b in blocks if b[1] > b[0]), None)
ok("p2_a_block_spans_several_ops", multi is not None, blocks)
k1, k2, rng, _plain = multi
t, r1, c1, r2, c2 = R.parse_range(rng)
b2 = R.parse_range(CO[k2 - 1]["range"])
J(os.path.join(W, "rb_bad.json"), readback(t, r1, c1, r2, c2, edit=(b2[1] - r1, 0)))
rc, o = run(RUN, "chkw-range", of, k1, k2, os.path.join(W, "rb_bad.json"))
ok("p2_mismatch_named_per_op", rc == 1 and "CHKW MISMATCH 01_feed_ops.json op %d: row 1 col 1" % k2 in o
   and "CHKW MATCH 01_feed_ops.json op %d" % k1 in o and "1 of %d op(s) differ" % (k2 - k1 + 1) in o, o)
nr = readback(t, r1, c1, r2, c2); nr.pop("range")
J(os.path.join(W, "rb_norange.json"), nr)
rc, o = run(RUN, "chkw-range", of, k1, k2, os.path.join(W, "rb_norange.json"))
ok("p2_no_range_starts_at_union_box", rc == 0 and "CHKW RANGE MATCH" in o, o)
J(os.path.join(W, "rb_short.json"), readback(t, r1, c1, r1, c2))
rc, o = run(RUN, "chkw-range", of, k1, k2, os.path.join(W, "rb_short.json"))
ok("p2_not_covered", rc == 1 and "not inside the read-back" in o, o)
J(os.path.join(W, "rb_tab.json"), {"range": "'Other'!A1:B2", "values": []})
rc, o = run(RUN, "chkw-range", of, k1, k2, os.path.join(W, "rb_tab.json"))
ok("p2_wrong_tab", rc == 1 and "read-back is tab 'Other'" in o, o)
ap = os.path.join(W, "ap.json")
J(ap, [{"range": "'T'!A1:B1", "values": [["'05/09/26", "x"]]}, {"range": "'T'!A2:B2", "values": [["y", ""]]}])
J(os.path.join(W, "rb_ap.json"), {"range": "'T'!A1:B2", "values": [["05/09/26", "x"], ["y"]]})
J(os.path.join(W, "rb_ap_raw.json"), {"range": "'T'!A1:B2", "values": [["'05/09/26", "x"], ["y"]]})
rc1, o1 = run(RUN, "chkw-range", ap, 1, 2, os.path.join(W, "rb_ap.json"))
rc2, o2 = run(RUN, "chkw-range", ap, 1, 2, os.path.join(W, "rb_ap_raw.json"))
ok("p2_user_entered_apostrophe", rc1 == 0 and rc2 == 1 and "row 1 col 1" in o2, o1 + o2)

# ======================================================================= P4 review fixes (M2 overlaps, nits)
gz = R.coalesce_ops([{"range": "'B'!A3:C3", "values": [["1", None, ""]]}, {"range": "'B'!A5:C5", "values": [[None, "", "2"]]}])
ok("p4_null_and_empty_kept_distinct", gz[0]["values"] == [["1", None, ""], [None, None, None], [None, "", "2"]], gz)
OV = [{"range": "'T'!A1:C2", "values": [["a", "b", "c"], ["d", "e", "f"]]},
      {"range": "'T'!A3:C3", "values": [["g", "h", "i"]]},
      {"range": "'T'!B2:B2", "values": [["later"]]},
      {"range": "'T'!A4:C4", "values": [["j", "k", "l"]]},
      {"range": "NamedRangeOnly", "values": [["m"]]}]
ok("p4_overlaps_found", R.overlaps(OV) == [(1, 3)], R.overlaps(OV))
bl = R.read_blocks(OV)
ok("p4_overlapping_op_starts_new_block", all(not (a <= 1 <= b and a <= 3 <= b) for a, b, _, _ in bl)
   and any(a == 3 for a, _, _, _ in bl), bl)
ok("p4_not_plain_range_own_block", bl[-1] == (5, 5, "NamedRangeOnly", False), bl)


def reads_cover(blocks, n):
    seen = [k for a, b, _, _ in blocks for k in range(a, b + 1)]
    return seen == list(range(1, n + 1))


ok("p4_blocks_cover_each_op_once", reads_cover(bl, len(OV)) and reads_cover(R.read_blocks(CO), len(CO))
   and reads_cover(R.read_blocks(OPS), len(OPS)))


class _A:
    date = "2026-11-29"


class _S:
    def __init__(self, root):
        self.work = root

    def p(self, *x):
        return os.path.join(self.work, *x)

    def has(self, *x):
        return os.path.exists(self.p(*x))

    def fail(self, step, why):
        raise SystemExit("fail %s %s" % (step, why))


PW = os.path.join(W, "postwork")
for d in ("in/feed_now", "out/feed"):
    os.makedirs(os.path.join(PW, d), exist_ok=True)
for t in ("answered", "rules"):
    J(os.path.join(PW, "in", "feed_now", t + ".json"), {"range": "x", "values": [["Key"]]})
J(os.path.join(PW, "out", "feed", "ops.json"), OPS + OV)
J(os.path.join(PW, "out", "feed", "review_ops.json"), [])
R.write_post_ops(_A(), _S(PW))
idx = open(os.path.join(PW, "out", "post_ops", "INDEX.txt"), encoding="utf-8").read()
cover = True
for f in sorted(os.listdir(os.path.join(PW, "out", "post_ops"))):
    if not f.endswith(".json") or f.endswith("state_parts.json"):
        continue
    n = len(J(os.path.join(PW, "out", "post_ops", f)))
    seen = []
    for line in idx.splitlines():
        parts = line.split(" | ")
        if len(parts) == 5 and parts[1] == f and parts[2].startswith("ops "):
            a, b = map(int, parts[2][4:].split(".."))
            seen += range(a, b + 1)
    cover = cover and seen == list(range(1, n + 1))
ok("p4_index_reads_cover_every_file_once", cover, idx[-3000:])
ok("p4_index_overlap_and_null_text", "OVERLAPS (1)" in idx and "do not rewrite it" in idx and "only if no later op" in idx
   and "JSON null, never as \"\" and never omitted" in idx and "verified live on 29.11.2026" in idx
   and "| chkw out/post_ops/01_feed_ops.json" in idx, idx[:3000])
uop = os.path.join(W, "u.json")
J(uop, [{"range": "'T'!A1:A1", "values": [["Zo\u00eb"]], "parts": ["x", "y"]}])
rc1, o1 = run(os.path.join(I, "idp11.py"), "op", uop, 1)
rc2, o2 = run(RUN, "op", uop, 1)
ok("p4_idp11_op_same_as_run_op", rc1 == 0 and o1 == o2 and "Zo\u00eb" in o1, o1 + o2)

# ======================================================================= P3 op, chkw, coalesce command
gk = next(k for k, o in enumerate(CO, 1) if any(all(c is None for c in r) for r in o["values"]))
rc, o = run(RUN, "op", of, gk)
pr = json.loads(o)
ok("p3_op_range_values_only", rc == 0 and set(pr) == {"range", "values"} and pr["values"] == CO[gk - 1]["values"], o[:300])
t, r1, c1, r2, c2 = R.parse_range(CO[gk - 1]["range"])
J(os.path.join(W, "rb_one.json"), readback(t, r1, c1, r2, c2))
rc, o = run(RUN, "chkw", of, gk, os.path.join(W, "rb_one.json"))
ok("p3_chkw_skips_null_cells", rc == 0 and o.startswith("CHKW MATCH"), o)
J(os.path.join(W, "raw_ops.json"), OPS)
rc, o = run(RUN, "coalesce", os.path.join(W, "raw_ops.json"), os.path.join(W, "co.json"))
ok("p3_coalesce_command", rc == 0 and ("COALESCE OK: %d op(s) -> %d op(s)" % (len(OPS), len(CO))) in o and J(os.path.join(W, "co.json")) == CO, o)

print("SPEEDUPS TESTS OK")
