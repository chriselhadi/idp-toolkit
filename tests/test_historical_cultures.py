#!/usr/bin/env python3
"""Historical, unverified culture rows (Chris 13.12.2026). Invented names, numbers and sources only.

Usage: test_historical_cultures.py <toolkit idp/idp dir> <workdir> <stage dir of test_stages.py>
Prints "CHECK <name> OK" per check; exit 1 on the first failure (HIST_ALL=1 lists every failure);
"HISTORICAL CULTURES TESTS OK" at the end.

  U1-U11  cultures_hist.run on a synthetic tab with a header row: rows without a SID kept, a row without a patient
          left out, column S read as the source ('source not given' when blank), ISO and dd/mm/yyyy dates; clashes
          dropped (same MRN + kind + date within 2 days of a 'Finalised results' row; name-only against a daily Cultures
          file; same SID; 'other' specimens by their text), a 3-day gap and another kind kept (Finalised wins); rows of
          non-census patients and rows without an MRN never in the packet; the packet format (header, rule line,
          dd/mm/yyyy, every specimen line tagged); the counts line; cultures.json inputs untouched; the tab's real
          19-column header ('Organism(s)', 'Stage', 'Source'): organisms read from J and printed, the warning fires on
          an untagged quote by organism and date (SID blank); identical printed rows of one patient: one line, sources
          merged into one tag
  P1-P2   a tab without a header row read by position; 7000 rows read: a [note] that the range may be cut off
  A1-A7   run.py's prep hook: file absent (nothing written, a stale packet removed, no run item); an empty file, an
          empty values list, an error text, a JSON without values, a header-only tab, a broken census: a [note]
          run item each, never an exception
  V1-V4   validate_synth: a synthesis line quoting a historical row (SID, or organism + date) without the tag is a
          WARN (never an error), each clause of a string checked on its own; with the tag, none; without out/cultures_historical.json, none; a tagged line in
          micro, micro_recap or pendings (they become Feed / Register culture rows) is an ERROR
  S1-S8   run.py prep, build, post on the stage with in/cx_historical.json present: STAGE OK, the packet, the counts
          line at the end of out/run_log.txt; against the same stage with the file absent every other file is
          byte-identical (cultures.json, cultures_packets.txt, the Feed ops, culture alerts, recon, census, state,
          cards); the historical organism appears in no other file; an unreadable tab: a [note] in the run log;
          the documented route (a NEW patient's one_liner, a carried patient's one_liner with its CHANGES entry, a WA
          line, tagged) passes build and post, reaches the Recap and the WhatsApp Handout, the Feed Patients one_liner
          cells and the Evolution log with the tag, no Feed culture tab, and every copy anywhere keeps the tag; a tagged line in
          micro stops build at validate_synth
  D1      against the code before this change (commit pinned in tests/pinned_tree.py), with in/cx_historical.json
          absent: run.py prep, build and post give byte-identical files
"""
import json, os, shutil, subprocess, sys, types

I, W, STAGE = [os.path.abspath(x) for x in sys.argv[1:4]]
_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if os.path.abspath(W) in (_REPO, os.path.dirname(_REPO), "/") or os.path.abspath(W).startswith(_REPO + os.sep):
    sys.exit("refusing workdir %r: give an absolute path outside the repository (it is deleted first)" % W)
shutil.rmtree(W, ignore_errors=True)
os.makedirs(W)
PY = sys.executable
sys.path.insert(0, I)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cultures as CX  # noqa: E402
import cultures_hist as H  # noqa: E402
import pinned_tree  # noqa: E402

FAILED = []


def ok(name, cond, detail=""):
    if not cond:
        print("CHECK %s FAILED%s" % (name, (": " + str(detail)[-2500:]) if detail else ""))
        if not os.environ.get("HIST_ALL"):
            sys.exit(1)
        FAILED.append(name)
        return
    print("CHECK %s OK" % name)


def J(p, o=None):
    if o is None:
        return json.load(open(p, encoding="utf-8"))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump(o, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def write(p, t):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "w", encoding="utf-8").write(t)


HEAD = CX.ARCHIVE_COLS + ["Notes", "Historical source"]       # A..Q, R, S


def hrow(sid="", patient="", mrn="", spec="", coll="", org="", s="", r="", result="", tag="Unverified historical: Bench book 2019"):
    row = [""] * 19
    for col, v in (("SID", sid), ("Patient", patient), ("MRN", mrn), ("Specimen", spec), ("Collected", coll),
                   ("Organism", org), ("AST S", s), ("AST R", r), ("Result", result)):
        row[CX.ARCHIVE_COLS.index(col)] = v
    row[18] = tag
    return row


# ======================================================================= U parse, clashes, packet
U = os.path.join(W, "u")
CENSUS = {"patients": [{"pid": "P0001", "name": "Alpha Tester One", "mrn": "100001", "room": "708B"},
                       {"pid": "P0002", "name": "Bravo Tester Two", "mrn": "100002", "room": "ICU4B"},
                       {"pid": "P0005", "name": "Hotel Tester Eight", "mrn": "", "room": "CCU2"}]}
J(os.path.join(U, "census.json"), CENSUS)
ARCH = {"range": "'Finalised results'!A1:Q3", "values": [CX.ARCHIVE_COLS,
        ["900201", "Alpha Tester One", "", "100001", "R708B", "Blood", "05/09/2026", "POS", "GNB", "Klebsiella pneumoniae",
         "Mero", "Ceftri", "", "07/09/2026", "", "", ""],
        ["900202", "Alpha Tester One", "", "100001", "R708B", "Cornea", "02/09/2026", "NEG", "No growth", "", "", "", "", "04/09/2026", "", "", ""]]}
J(os.path.join(U, "cx_archive.json"), ARCH)
write(os.path.join(U, "cultures.txt"),
      "### Cultures 2026-09-07 (f1, modified 2026-09-07T09:00:00Z)\n*Micro Digest 07/09/2026*\n"
      "*Bravo Tester Two* (DOB _01/01/1960_ | MRN _100002_ | _ICU4B_)\n"
      "- [NEG] *Urine* (SID _900301_, coll. _06/09_): No growth\n")
ROWS = [HEAD,
        hrow(patient="Alpha Tester One", mrn="100001", spec="Urine", coll="03/02/2019", org="Escherichia coli",
             s="Mero", r="Cipro"),                                                                  # kept, no SID
        hrow(sid="700001", patient="Alpha Tester One", mrn="100001", spec="Blood culture", coll="2026-09-03",
             org="Historicus clashii"),                                                             # clash: 2 days
        hrow(sid="700002", patient="Alpha Tester One", mrn="100001", spec="Blood", coll="02/09/2026",
             org="Historicus testii", tag="Unverified historical:   Ward register  "),               # kept: 3 days
        hrow(sid="700003", patient="Alpha Tester One", mrn="100001", spec="Sputum", coll="05/09/2026",
             org="Historicus sputi", tag=""),                                                       # kept: other kind
        hrow(sid="900201", patient="Alpha Tester One", mrn="100001", spec="Wound swab", coll="01/01/2018",
             org="Historicus sidii"),                                                               # clash: same SID
        hrow(patient="Alpha Tester One", mrn="100001", spec="CORNEA ", coll="03/09/2026",
             result="Historicus corneae"),                                                          # clash: other, same text
        hrow(patient="Alpha Tester One", mrn="100001", spec="Lens", coll="03/09/2026",
             result="Historicus lentis"),                                                           # kept: other, other text
        hrow(patient="Alpha Tester One", mrn="100001", spec="Eye fluid tap", coll="03/09/2026",
             result="Historicus oculi"),                                                            # kept: fluid, not 'other'
        hrow(patient="bravo  TESTER two", spec="Urine", coll="07/09/2026", org="Historicus nominis"),  # clash by name
        hrow(patient="Bravo Tester Two", mrn="100002", spec="Urine", coll="05/06/2026", org="Historicus urinae"),  # kept
        hrow(patient="Bravo Tester Two", spec="Blood", coll="01/03/2020", org="Historicus sine mrn"),  # no MRN: no packet
        hrow(patient="Quebec Tester Zero", mrn="999999", spec="Blood", coll="01/03/2020", org="Historicus extra"),  # off census
        hrow(patient="Hotel Tester Eight", mrn="100005", spec="Blood", coll="01/03/2020", org="Historicus hotel"),  # census has no MRN
        hrow(mrn="", patient="", spec="Blood", coll="01/03/2020", org="Historicus nemo"),                # no patient: not a row
        hrow(patient="Alpha Tester One", mrn="100001", spec="", coll="", result=""),                    # nothing: not a row
        hrow(patient="Alpha Tester One", mrn="100001", spec="Stool", coll="", org="Historicus sine die")]  # undated: kept
J(os.path.join(U, "in", "cx_historical.json"), {"range": "'Historical (unverified)'!A1:S7000", "values": ROWS})
arch_before = open(os.path.join(U, "cx_archive.json"), "rb").read()
res = H.run(os.path.join(U, "in", "cx_historical.json"), os.path.join(U, "census.json"), os.path.join(U, "out"), "2026-09-07",
            archive=os.path.join(U, "cx_archive.json"), cultures_txt=os.path.join(U, "cultures.txt"))
kept = {h["organisms"][0] if h["organisms"] else h["result"] for h in res["rows"]}
ok("u1_counts", (res["status"], res["read"], res["clashes"], res["census"], res["census_patients"], res["no_mrn"], res["undated"])
   == ("ok", 14, 4, 7, 2, 1, 1), res)
ok("u2_clashes_dropped_finalised_wins", not kept & {"Historicus clashii", "Historicus sidii", "Historicus corneae", "Historicus nominis"}, kept)
ok("u3_kept_rows", kept == {"Escherichia coli", "Historicus testii", "Historicus sputi", "Historicus oculi", "Historicus urinae",
                            "Historicus sine die", "Historicus lentis"}, kept)
ok("u4_non_census_and_no_mrn_out", not kept & {"Historicus extra", "Historicus hotel", "Historicus sine mrn"}, kept)
by = {(h["organisms"] or [h["result"]])[0]: h for h in res["rows"]}
ok("u5_source_from_column_s", by["Historicus testii"]["hist_source"] == "Ward register"
   and by["Historicus sputi"]["hist_source"] == "source not given" and by["Escherichia coli"]["hist_source"] == "Bench book 2019"
   and all(h["historical"] is True and h["verified"] is False for h in res["rows"]), res["rows"])
ok("u6_dates", by["Historicus testii"]["collected"] == "2026-09-02" and by["Escherichia coli"]["collected"] == "2019-02-03"
   and by["Historicus sine die"]["collected"] is None, res["rows"])
PK = open(os.path.join(U, "out", "cultures_historical.txt"), encoding="utf-8").read()
L = PK.splitlines()
spec_lines = [l for l in L if l.startswith("  ")]
ok("u7_packet_header_and_rule", L[0] == "HISTORICAL, UNVERIFIED" and "keeps its tag '(unverified historical: <source>)'" in L[1]
   and "Finalised results" in L[1], PK)
ok("u8_every_line_tagged", len(spec_lines) == 7 and all("(unverified historical: " in l for l in spec_lines)
   and "  03/02/2019 Urine Escherichia coli (R Cipro; S Mero) (unverified historical: Bench book 2019)  [SID -, row " in PK
   and "  02/09/2026 Blood Historicus testii (unverified historical: Ward register)  [SID 700002, row " in PK
   and "undated Stool Historicus sine die (unverified historical: Bench book 2019)" in PK
   and "=== 708B Alpha Tester One (P0001, MRN 100001): 6 historical, unverified" in PK
   and "=== ICU4B Bravo Tester Two (P0002, MRN 100002): 1 historical, unverified" in PK
   and "Historicus extra" not in PK and "Hotel" not in PK, PK)
ok("u9_log_line_and_inputs_untouched", H.log_line(res) == "HISTORICAL cultures read: 14 rows, 7 for census patients, 4 dropped as clashes"
   and open(os.path.join(U, "cx_archive.json"), "rb").read() == arch_before
   and sorted(os.listdir(os.path.join(U, "out"))) == ["cultures_historical.json", "cultures_historical.txt"])

# U10: the tab's real 19-column header (J is 'Organism(s)', R 'Stage', S 'Source'), SID blank as on the real tab
REAL_HEAD = ["SID", "Patient", "DOB", "MRN", "Unit", "Specimen", "Collected", "Status", "Result", "Organism(s)", "AST S", "AST R",
             "AST notes", "Sign-off", "Daily Report no.", "First reported", "Last updated", "Stage", "Source"]
rr_ = ["", "Bravo Tester Two", "01/01/1960", "100002", "ICU4B", "Blood", "11/03/2021", "Final", "GNB seen", "Historicus realis | Historicus alter",
       "Mero", "Cipro", "", "14/03/2021", "", "", "", "final", "Unverified historical: Old ledger"]
J(os.path.join(U, "real.json"), {"values": [REAL_HEAD, rr_]})
r10 = H.run(os.path.join(U, "real.json"), os.path.join(U, "census.json"), os.path.join(U, "out_real"), "2026-09-07")
pk10 = open(os.path.join(U, "out_real", "cultures_historical.txt"), encoding="utf-8").read()
ok("u10_real_header_organisms", r10["census"] == 1 and r10["rows"][0]["organisms"] == ["Historicus realis", "Historicus alter"]
   and "  11/03/2021 Blood Historicus realis; Historicus alter (R Cipro; S Mero) (unverified historical: Old ledger)  [SID -, row 2]" in pk10
   and "GNB seen" not in pk10, (r10["rows"], pk10))
shutil.copy(os.path.join(U, "census.json"), os.path.join(U, "out_real", "census.json"))
m10 = types.SimpleNamespace(SYNTH={"P0002": {"one_liner": "60M; Hx: BCx 11/03/2021 Historicus realis; IM: none."}}, WA={}, SIGNED_OFF={})
w10 = H.tag_warnings(m10, os.path.join(U, "out_real", "census.json"))
ok("u10_warning_fires_by_organism_and_date", len(w10) == 1 and w10[0].startswith("historical tag: P0002 quotes") and "SID" not in w10[0], w10)
ok("u10_header_keys", H.col_key("Organism(s)") == H.col_key("organism") and H.col_key(" AST  s ") == H.col_key("AST S")
   and H.col_key("Daily Report no") == H.col_key("Daily Report no."))
# U11: identical printed rows of one patient: one line, the sources merged into one tag
dup = [REAL_HEAD, rr_, rr_[:18] + ["Unverified historical: Second ledger"], rr_]
J(os.path.join(U, "dup.json"), {"values": dup})
r11 = H.run(os.path.join(U, "dup.json"), os.path.join(U, "census.json"), os.path.join(U, "out_dup"), "2026-09-07")
pk11 = open(os.path.join(U, "out_dup", "cultures_historical.txt"), encoding="utf-8").read()
ok("u11_identical_rows_merged", r11["census"] == 3 and r11["merged"] == 2 and len(r11["rows"]) == 1
   and "(unverified historical: Old ledger; Second ledger)  [SID -, rows 2, 3, 4]" in pk11
   and sum(1 for l in pk11.splitlines() if l.startswith("  ")) == 1, pk11)

# ======================================================================= P positional, capped
J(os.path.join(U, "pos.json"), {"values": ROWS[1:3]})
r2 = H.run(os.path.join(U, "pos.json"), os.path.join(U, "census.json"), os.path.join(U, "out_pos"), "2026-09-07")
ok("p1_positional_without_header", r2["status"] == "ok" and r2["read"] == 2 and r2["clashes"] == 0 and r2["census"] == 2, r2)
J(os.path.join(U, "cap.json"), {"values": [HEAD] + [ROWS[1]] * (H.CAP_ROWS - 1)})
r3 = H.run(os.path.join(U, "cap.json"), os.path.join(U, "census.json"), os.path.join(U, "out_cap"), "2026-09-07")
ok("p2_capped_note", r3["capped"] and any("rows past it may be missing" in i for i in H.run_items(r3)), H.run_items(r3))

# ======================================================================= A run.py prep hook: absent, empty, unreadable
def hook(name, content=None, census=CENSUS, stale=False):
    d = os.path.join(W, "a_" + name)
    J(os.path.join(d, "out", "census.json"), census) if not isinstance(census, str) else write(os.path.join(d, "out", "census.json"), census)
    if stale:
        write(os.path.join(d, "out", "cultures_historical.txt"), "stale\n")
        write(os.path.join(d, "out", "cultures_historical.json"), "{}\n")
    if content is not None:
        write(os.path.join(d, "in", "cx_historical.json"), content)
    try:
        notes, items = H.prep_step(d, "2026-09-07")
    except Exception as e:   # a failure of the test: the hook must never raise
        return d, ["RAISED %r" % e], ["RAISED"]
    return d, notes, items


d, n, i = hook("absent", stale=True)
ok("a1_absent_nothing_written", i == [] and n[0].startswith("no in/cx_historical.json: historical cultures not read")
   and "stale" in n[0] and sorted(os.listdir(os.path.join(d, "out"))) == ["census.json"]
   and H.post_log(d) is None, (n, i, os.listdir(os.path.join(d, "out"))))
for nm, content, why in (("empty_file", "", "empty file"), ("empty_values", json.dumps({"range": "x", "values": []}), "no culture rows"),
                         ("error_text", "Error: Unable to parse range: 'Historical (unverified)'!A1:S7000", "unreadable"),
                         ("no_values", json.dumps({"error": {"code": 400, "message": "Unable to parse range"}}), "no 'values'"),
                         ("header_only", json.dumps({"values": [HEAD]}), "no culture rows")):
    d, n, i = hook(nm, content)
    ok("a2_%s_is_a_note" % nm, len(i) == 1 and i[0].startswith("[note] Historical cultures (Daily Cultures Archive, tab "
                                                                 "'Historical (unverified)') not read: ") and why in i[0]
       and "0 rows, 0 for census patients, 0 dropped as clashes" in n[0]
       and "historical" in open(os.path.join(d, "out", "cultures_historical.txt")).read().lower(), (n, i))
d, n, i = hook("broken_census", json.dumps({"values": ROWS}), census="{not json")
ok("a3_error_is_a_note", len(i) == 1 and "not read: error " in i[0] and not os.path.exists(os.path.join(d, "out", "cultures_historical.txt")), (n, i))
write(os.path.join(d, "out", "run_log.txt"), "RUN LOG\n")
ok("a4_post_log_appends_counts", H.post_log(d) == "HISTORICAL cultures read: 0 rows, 0 for census patients, 0 dropped as clashes"
   and open(os.path.join(d, "out", "run_log.txt")).read().endswith("RUN LOG\n\nHISTORICAL cultures read: 0 rows, 0 for census patients, 0 dropped as clashes\n"))

# ======================================================================= V validate_synth warning
mod = types.SimpleNamespace(SYNTH={"P0001": {"micro": ["02/09 Blood Historicus testii"], "one_liner": "x"}},
                            WA={"P0002": ["Hx: Historicus urinae in urine 05/06/2026"]}, SIGNED_OFF={})
shutil.copy(os.path.join(U, "census.json"), os.path.join(U, "out", "census.json"))   # next to out/cultures_historical.json
w = H.tag_warnings(mod, os.path.join(U, "out", "census.json"))
ok("v1_untagged_quote_warns", len(w) == 2 and w[0].startswith("historical tag: P0001 quotes a historical, unverified culture")
   and "P0002" in w[1], w)
mod.SYNTH["P0001"]["micro"] = ["02/09/2026 Blood Historicus testii (unverified historical: Ward register)", "SID 700003 sputum"]
mod.WA["P0002"] = ["Hx: Historicus urinae 05/06/2026 (unverified historical: Bench book 2019)"]
w = H.tag_warnings(mod, os.path.join(U, "out", "census.json"))
ok("v2_tagged_quote_and_sid", len(w) == 1 and "SID 700003" in w[0], w)
m2 = types.SimpleNamespace(SYNTH={"P0001": {"one_liner": "70M; Hx: Historicus testii 02/09/2026 (unverified historical: a; b); "
                                                    "Historicus sputi 05/09/2026; IM: none."}}, WA={}, SIGNED_OFF={})
w2 = H.tag_warnings(m2, os.path.join(U, "out", "census.json"))
ok("v2_every_quote_in_a_string_checked", len(w2) == 1 and "Historicus sputi" in w2[0] and "testii" not in w2[0]
   and H.clauses("a (unverified historical: x; y); b | c") == ["a (unverified historical)", " b", "c"], w2)
ok("v3_no_file_no_warning", H.tag_warnings(mod, os.path.join(U, "census.json")) == [])
mod.SYNTH["P0001"].update(micro_recap="BCx 02/09/2026 Historicus testii (Unverified historical: Ward register)",
                          pendings=["x (07/09)"], one_liner="70M; Hx: Historicus testii (unverified historical: Ward register); IM: none.")
e = H.structured_errors(mod)
ok("v4_tagged_line_in_a_culture_row_field_is_an_error", len(e) == 2 and e[0].startswith("P0001: micro carries a historical")
   and e[1].startswith("P0001: micro_recap carries") and H.structured_errors(types.SimpleNamespace(SYNTH={"P0001": {"micro": ["02/09 BCx neg"]}})) == [], e)


# ======================================================================= S stage: present vs absent, unreadable
def outputs(dd):
    res = {}
    for root, dirs, fs in os.walk(dd):
        dirs[:] = [x for x in dirs if x not in ("stage_logs", "__pycache__")]
        for f in fs:
            res[os.path.relpath(os.path.join(root, f), dd)] = open(os.path.join(root, f), "rb").read()
    return res


STAGES = (("prep", ["prep", "--date", "2026-09-07"]),
          ("build", ["build", "--date", "2026-09-07", "--long-date", "07 September 2026"]),
          ("post", ["post", "--date", "2026-09-07"]))


def run_stages(tk, dd, extra=None):
    """prep, build, post in dd (a fresh copy of the stage); {stage: (rc, outputs, stdout)}."""
    shutil.rmtree(dd, ignore_errors=True)
    shutil.copytree(STAGE, dd)
    if extra:
        extra(dd)
    res = {}
    for stage, args in STAGES:
        rr = subprocess.run([PY, os.path.join(tk, "run.py")] + args + ["--work", dd], capture_output=True, text=True)
        res[stage] = (rr.returncode, outputs(dd), rr.stdout + rr.stderr)
    return res


SROWS = [HEAD,
         hrow(sid="700101", patient="Alpha Tester One", mrn="100001", spec="Urine", coll="03/02/2019", org="Historicus stagei",
              s="Mero", r="Cipro", tag="Unverified historical: Bench book 2019"),
         hrow(sid="700102", patient="Alpha Tester One", mrn="100001", spec="Blood", coll="04/09/2026", org="Historicus clashii"),
         hrow(patient="Bravo Tester Two", mrn="100002", spec="Sputum", coll="2025-11-20", org="Historicus stagei"),
         hrow(patient="Quebec Tester Zero", mrn="999999", spec="Blood", coll="01/03/2020", org="Historicus stagei")]
put = lambda body: (lambda dd: write(os.path.join(dd, "in", "cx_historical.json"), body))
SX = os.path.join(W, "s")   # one path for every run, so no file differs by its absolute path
runs = {}
for who, extra in (("absent1", None), ("absent2", None), ("present", put(json.dumps({"values": SROWS}))),
                   ("unreadable", put("Error: Unable to parse range: 'Historical (unverified)'!A1:S7000"))):
    runs[who] = run_stages(I, SX, extra)
pr = runs["present"]
ok("s1_present_stages_ok", all(pr[s][0] == 0 and "STAGE OK: %s 2026-09-07" % s in pr[s][2] and "STAGE FAIL" not in pr[s][2] for s in pr),
   {s: pr[s][2][-800:] for s in pr})
ok("s2_prep_line", "  historical cultures: HISTORICAL cultures read: 4 rows, 2 for census patients, 1 dropped as clashes" in pr["prep"][2],
   pr["prep"][2])
pk = pr["prep"][1]["out/cultures_historical.txt"].decode()
ok("s3_packet", pk.startswith("HISTORICAL, UNVERIFIED\n") and "=== 708B Alpha Tester One (P0001, MRN 100001): 1 historical" in pk
   and "=== ICU4B Bravo Tester Two (P0002, MRN 100002): 1 historical" in pk and "20/11/2025 Sputum Historicus stagei (unverified historical: Bench book 2019)" in pk
   and "Historicus clashii" not in pk and "999999" not in pk, pk)
LINE = "HISTORICAL cultures read: 4 rows, 2 for census patients, 1 dropped as clashes"
ab1, ab2 = runs["absent1"], runs["absent2"]
leaks = {}
for s, _ in STAGES:
    noisy = {k for k in set(ab1[s][1]) | set(ab2[s][1]) if ab1[s][1].get(k) != ab2[s][1].get(k)}
    diff = sorted(k for k in set(ab1[s][1]) | set(pr[s][1]) if k not in noisy and ab1[s][1].get(k) != pr[s][1].get(k))
    print("DIFF present vs absent (%s): %d files compared, %d time-stamped files left out: %s" % (s, len(set(ab1[s][1]) - noisy), len(noisy), diff))
    leaks[s] = (diff, noisy)
key = ("out/cultures.json", "out/cultures_packets.txt", "out/culture_alerts.txt", "out/census.json", "out/recon.txt", "out/flags.txt",
       "out/recap_email.txt", "out/wa_handout.txt", "out/id_list_email.txt")
OWN = ["in/cx_historical.json", "out/cultures_historical.json", "out/cultures_historical.txt"]
ok("s4_no_leak_outside_its_files", leaks["prep"][0] == OWN and leaks["build"][0] == OWN
   and leaks["post"][0] == OWN + ["out/run_log.txt"]
   and not any(k in leaks[s][1] for s in leaks for k in key), leaks)
rl_a, rl_p = ab1["post"][1]["out/run_log.txt"].decode(), pr["post"][1]["out/run_log.txt"].decode()
ok("s5_run_log_line", rl_p == rl_a + "\n" + LINE + "\n" and ("  historical cultures: run log: " + LINE) in pr["post"][2], rl_p[-400:])
seen = [k for s in pr for k, v in pr[s][1].items() if b"Historicus" in v and k not in OWN]
ok("s5_historical_text_nowhere_else", not seen and any(k.startswith("out/feed") for k in pr["post"][1]), seen)
un = runs["unreadable"]
ok("s6_unreadable_is_a_run_note", all(un[s][0] == 0 and "STAGE FAIL" not in un[s][2] for s in un)
   and "[note] Historical cultures (Daily Cultures Archive, tab 'Historical (unverified)') not read: unreadable" in un["prep"][1]["out/run_items_prep.txt"].decode()
   and "not read: unreadable" in un["post"][1]["out/run_log.txt"].decode().split("RUN NOTES", 1)[-1]
   and "Historical cultures" not in un["post"][1]["out/recon.txt"].decode()
   and un["post"][1]["out/run_log.txt"].decode().endswith("\nHISTORICAL cultures read: 0 rows, 0 for census patients, 0 dropped as clashes\n"),
   {s: un[s][2][-600:] for s in un})

# S7: the documented route on the stage: a NEW patient's one_liner (Recap) and a WA line (Handout) carry a tagged
# historical row; build and post pass; the text reaches the cards and only free-text cells elsewhere, never a culture row
LROW = hrow(sid="700201", patient="Lima Tester Ten", mrn="100010", spec="Urine", coll="03/02/2019", org="Historicus limae",
            tag="Unverified historical: Bench book 2019")
HX = "Hx: UCx 03/02/2019 Historicus limae (unverified historical: Bench book 2019)"
AROW = hrow(patient="Alpha Tester One", mrn="100001", spec="Urine", coll="04/02/2019", org="Historicus alphae",
            tag="Unverified historical: Ward register")
HX2 = "Hx: UCx 04/02/2019 Historicus alphae (unverified historical: Ward register)"


def route(field):
    def f(dd):
        write(os.path.join(dd, "in", "cx_historical.json"), json.dumps({"values": [HEAD, LROW, AROW]}))
        p = os.path.join(dd, "synth_delta.py")
        t = open(p, encoding="utf-8").read()
        if field == "micro":
            t += "\nNEW['P0013']['micro'] = [%r]\nNEW['P0013']['micro_recap'] = 'UCx 03/02/2019 Historicus limae'\n" % HX.replace("Hx: UCx", "03/02/2019 UCx")
        else:
            t += "\nNEW['P0013']['one_liner'] = NEW['P0013']['one_liner'].replace('; IM:', '; %s; IM:')\nWA['P0013'] = WA['P0013'] + [%r]\n" % (HX, HX)
            # a carried patient's one_liner gains the history: a CHANGES entry, as any change (evolve, Evolution log)
            old = [l for l in open(os.path.join(dd, "synth_base.py"), encoding="utf-8").read().split("'P0001'", 1)[1].splitlines()
                   if "'one_liner':" in l][0].split("'one_liner': ", 1)[1].rstrip(",")
            t += ("_old = %s\n_new = _old.replace('; IM:', '; %s; IM:')\nDELTA['P0001']['one_liner'] = _new\n"
                  "CHANGES = {'P0001': [{'field': 'one_liner', 'kind': 'AMENDED', 'old': _old, 'new': _new, "
                  "'source': 'Daily Cultures Archive, Historical (unverified)'}]}\n" % (old, HX2))
        open(p, "w", encoding="utf-8").write(t)
    return f


rt = run_stages(I, SX, route("one_liner"))
ok("s7_route_stages_ok", all(rt[s][0] == 0 and "STAGE OK: %s 2026-09-07" % s in rt[s][2] for s in rt), {s: rt[s][2][-900:] for s in rt})
po = rt["post"][1]
ok("s7_on_the_cards", all(HX in po[f].decode() for f in ("out/recap_email.txt", "out/wa_handout.txt")),
   [f for f in ("out/recap_email.txt", "out/wa_handout.txt") if HX not in po[f].decode()])
fd = json.loads(po["out/feed/feed_desired.json"])
ok("s7_tag_survives_in_feed_patients_one_liner", sum(1 for r in fd.get("Feed Patients") or [] if any(isinstance(c, str) and (HX in c or HX2 in c) for c in r)) == 2,
   [r[:14] for r in fd.get("Feed Patients") or []][:3])
ev = po.get("out/evolution.json", b"").decode()
ok("s7_tag_survives_in_the_evolution_log", HX2 in ev and "Daily Cultures Archive, Historical (unverified)" in ev, ev[:600])
ok("s7_no_feed_culture_row", not any("Historicus" in json.dumps(v) for k, v in fd.items() if k != "Feed Patients"), list(fd))
bad = []
for k, v in po.items():
    if b"Historicus" in v and k not in OWN:
        for seg in v.decode("utf-8", "replace").replace("\\n", "\n").replace('"', "\n").splitlines():
            if "Historicus" in seg and "unverified historical" not in seg:
                bad.append((k, seg[:200]))
ok("s7_every_copy_tagged", not bad, bad[:5])
rm = run_stages(I, SX, route("micro"))
ok("s8_tagged_micro_stops_build", rm["build"][0] == 1 and "STAGE FAIL: validate_synth" in rm["build"][2]
   and "P0013: micro carries a historical, unverified culture" in open(os.path.join(SX, "out", "stage_logs", [
       f for f in sorted(os.listdir(os.path.join(SX, "out", "stage_logs"))) if "validate_synth" in f and f.startswith("build")][0])).read(),
   rm["build"][2][-800:])

# ======================================================================= D1 against the code before this change (pinned)
ref = pinned_tree.BEFORE_HISTORICAL_CULTURES
MAIN = pinned_tree.extract(_REPO, ref, os.path.join(W, "main_tree"), paths=())
if MAIN:
    nsp = lambda res: {s: (rc, pinned_tree.without_short_points(o), t) for s, (rc, o, t) in res.items()}   # minus the later
    m1, m2, b = nsp(run_stages(MAIN, SX)), nsp(run_stages(MAIN, SX)), nsp(runs["absent1"])   # Short Points op (16.12.2026), every side
    for s, _ in STAGES:
        noisy = {k for k in set(m1[s][1]) | set(m2[s][1]) if m1[s][1].get(k) != m2[s][1].get(k)}
        diffb = sorted(k for k in set(m1[s][1]) | set(b[s][1]) if k not in noisy and m1[s][1].get(k) != b[s][1].get(k))
        print("DIFF vs %s (%s): %d files compared, %d time-stamped files left out (%s), %d differences"
              % (ref[:7], s, len(set(m1[s][1]) - noisy), len(noisy), ", ".join(sorted(noisy)), len(diffb)))
        ok("d1_%s_byte_identical" % s, m1[s][0] == b[s][0] == 0 and not diffb and not any(k in noisy for k in key),
           (m1[s][0], b[s][0], diffb, b[s][2][-600:]))
else:
    print(pinned_tree.skip_note(ref, "d1"))

if FAILED:
    print("%d check(s) failed: %s" % (len(FAILED), ", ".join(FAILED)))
    sys.exit(1)
print("HISTORICAL CULTURES TESTS OK")
