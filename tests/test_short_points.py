#!/usr/bin/env python3
"""Short Points (Chris 16.12.2026): the IDP Feed tab "Short Points" (pid | Kind | Original | Short | Suggested answer),
rewritten whole each run from the synthesis's judgment file out/short_points.json. Synthetic data only.

Usage: test_short_points.py <toolkit idp/idp dir> <workdir> <stage dir of test_stages.py>
Prints "CHECK <name> OK" per check; exit 1 on the first failure; "SHORT POINTS TESTS OK" at the end.

  U1  short_points.py check on a fictional day: every source kind accepted byte exact in its printed form (a conflicts
      item, a not_applied line in the Feed form, a Recap "!!" line with and without its "!!", a Gemini Review Statement
      whose pid cell has blanks, an updates item, one printed item of a two line update); exactly 10 characters with
      blanks not counted; 12 words; 30 words (a WARN, not an error); one original for two pids; an update of a patient
      active in the state only; a warning of a patient who is not Active
  U2  mutants, each an ERROR that stops: a wrong original, another pid's original (named), 9 characters with blanks not
      counted, a dose in short, an en dash in short, an em dash in suggested, a suggested on an update, a two line
      suggested, a duplicate (also with "!!" and case folded), an original inside another of the same pid, a bad kind,
      short and suggested both empty, a short of blanks only, short over 30 words, a bad pid, a pid with no entry, an
      unknown key, a non-ASCII original, a blank at the end, a leading apostrophe, a dose in the original, the raw text
      of an update the Feed prints without its dose, " ; " or a newline in an original, an update of a patient who is
      not Active, the not_applied line of a patient under our care, a file that is not a list or does not parse, a
      card that is not an object (an ERROR line, no traceback); a UTF-8 BOM is read
  U3  advisory WARNs, never a stop: short over 12 words, kind not matching its source, a suggested naming a drug or an
      action the original does not name (none for a plain source choice), no census (update status unchecked); a
      missing file is a WARN, exit 0
  U4  the helpers: norm_match and compact, the action suffix and drug heuristics (a positive and a negative case each),
      text_cell on a formula or sign, review_rows stripping the pid
  (third review) Active exactly as idp11.build (a duplicate record, a pid missing from the state, an empty census);
      a census or state of the wrong shape or missing: "update check skipped", a WARN; a malformed card or flags as a
      string: a WARN (no entry edit could clear an ERROR); a number before a route or frequency word: its own ERROR,
      after a lab name let through; reads {"isError": true, "range": ...} and {"error": ..., "values": []}: not read
  O1  ops: header row, then one row per entry, "" (never null) for an empty Suggested answer, "" rows over every row the
      read shows beyond them; no read: the SHORT POINTS TAB line (get_spreadsheet, addSheet with a 5000 row grid,
      batch_clear_values); an error read, as text or as JSON ({"error": ...} or {"isError": true, ...}): "absent"; a
      values field that is not a list: "unreadable"; 41 entries: two ops of 40 and 2 rows; a missing file: the header only
  O2  chkw-range on the op: MATCH on a read-back where get_values dropped the blanked rows and the empty last cell of an
      update row, MISMATCH when a stale row survived
  S1  run.py build on the stage: STAGE OK with the file, its WARN in the run note; STAGE FAIL short points on a mutant;
      STAGE OK with a WARN when the file is missing
  S2  run.py post: NN_short_points.json just before NN_state_parts.json, its INDEX row and READS line, the SHORT POINTS
      GUARD line (the row count after the write) always, the SHORT POINTS line only without a usable read, the tab body blanked to the read's length; a file broken after build stops post
  S3  the first live run: prep, build and post with the tab read saved as an error text (the tab does not exist yet:
      the SHORT POINTS line says absent) and with a valid read (no line); feedcheck runs with the extra file there
  D1  against the code before this change (pinned_tree.BEFORE_SHORT_POINTS), file absent and present: run.py build gives
      byte identical files; run.py post the same files once pinned_tree.without_short_points takes the op out
"""
import json, os, shutil, subprocess, sys

I, W, STAGE = os.path.abspath(sys.argv[1]), sys.argv[2], os.path.abspath(sys.argv[3])
_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if not os.path.isabs(W) or os.path.abspath(W) in (_REPO, os.path.dirname(_REPO), "/") or os.path.abspath(W).startswith(_REPO + os.sep):
    sys.exit("refusing workdir %r: give an absolute path outside the repository (it is deleted first)" % W)
W = os.path.abspath(W)
shutil.rmtree(W, ignore_errors=True)
os.makedirs(W)
PY = sys.executable
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pinned_tree  # noqa: E402

os.environ.setdefault("IDP_RECIPIENT", "user@example.invalid")


def ok(name, cond, detail=""):
    if not cond:
        print("CHECK %s FAILED%s" % (name, (": " + str(detail)[-2500:]) if detail else ""))
        sys.exit(1)
    print("CHECK %s OK" % name)


def P(*n):
    return os.path.join(W, *n)


def J(p, o):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump(o, open(p, "w", encoding="utf-8"), ensure_ascii=False)


# ======================================================================= a fictional day
U = P("u")
SYNTH = {
    "P0101": {"conflicts": ["Cefe start: ward doc 03/12, AMS sheet 02/12", "Shared: ward doc vs email date"],
              "not_applied": {"Vanco": "ID asked to stop 05/12, still on the drug list 07/12"},
              "updates": ["07/12: afebrile since 05/12", "07/12: BCx 04/12 no growth so far", "07/12: Vanco then 1500 per level",
                          "07/12: Mero 2 g q8h since 05/12", "07/12: first line here\nsecond line here"]},
    "P0102": {"conflicts": ["Fluco end: email 06/12, ward doc running", "Shared: ward doc vs email date"], "not_applied": {},
              "updates": ["no change since 06/12 handout"]},
    "P0103": {"conflicts": [], "not_applied": {}, "updates": ["07/12: point %02d noted ok" % i for i in range(1, 46)]},
    "P0104": {"conflicts": ["Off list: email vs ward doc"], "not_applied": {}, "updates": ["07/12: seen on the floor today"]},
    "P0105": {"conflicts": [], "not_applied": {"Piptazo": "ID asked to stop 05/12, still running"}, "updates": ["no change since 06/12 handout"]},
    "P0106": {"conflicts": [], "not_applied": {}, "updates": ["07/12: active in the state only"]},
    "P0107": {"conflicts": [], "not_applied": {}, "updates": ["07/12: a duplicate record here"]},
    "P0108": {"conflicts": [], "not_applied": {}, "updates": ["07/12: on the census, not in the state"]},
}
os.makedirs(U)
open(os.path.join(U, "synth.py"), "w").write("SYNTH = %r\n" % SYNTH)
J(os.path.join(U, "census.json"), {"patients": [{"pid": "P0101", "tags": []}, {"pid": "P0102"}, {"pid": "P0103"},
                                                {"pid": "P0105", "tags": ["uc"]}, {"pid": "P0107"}, {"pid": "P0108"}]})
# Active as idp11.build: in the state, no dup_of, not registered, and on the census or active
J(os.path.join(U, "state.json"), {"patients": dict({p: {"active": False} for p in ("P0101", "P0102", "P0103", "P0104", "P0105")},
                                                   P0106={"active": True}, P0107={"active": True, "dup_of": "P0101"})})
J(os.path.join(U, "census_empty.json"), {"patients": []})
J(os.path.join(U, "census_list.json"), [{"pid": "P0101"}])
J(os.path.join(U, "state_list.json"), {"patients": [{"pid": "P0101"}]})
CARDS = {"cards": {"P0101": {"room": "401", "name": "Alpha Example", "flags": [
    "!! ID rec not applied, Vanco: ID asked to stop 05/12, still on the drug list 07/12",
    "!! Conflict: Cefe start: ward doc 03/12, AMS sheet 02/12"]},
    "P0102": {"room": "402", "name": "Bravo Example", "flags": ["!! Conflict: Fluco end: email 06/12, ward doc running"]},
    "P0105": {"room": "405", "name": "Echo Example", "flags": []}}}
J(os.path.join(U, "cards.json"), CARDS)
J(os.path.join(U, "cards_bad.json"), {"cards": dict(CARDS["cards"], P0102=["!! Conflict: Fluco end: email 06/12, ward doc running"])})
J(os.path.join(U, "cards_str.json"), {"cards": dict(CARDS["cards"], P0102={"room": "402", "name": "B", "flags": "!! Conflict: Fluco end: email 06/12"})})
J(os.path.join(U, "review.json"), {"values": [
    ["Date", "pid", "Patient", "Field", "View", "Statement", "Evidence", "Claude reply", "Claude reason", "Resolved", "Escalated"],
    ["06/12/26", "P0101", "Alpha Example", "abx", "disagree", "Cefe start date is 02/12 in the AMS sheet", "AMS row 12"],
    ["06/12/26", " P0102 ", "Bravo Example", "micro", "missing", "Spaced pid review statement here", "Cultures"]]})
SP = os.path.join(U, "short_points.json")

GOOD = [
    {"pid": "P0101", "kind": "warning", "original": "Cefe start: ward doc 03/12, AMS sheet 02/12", "short": "Cefe start date differs",
     "suggested": "Keep the ward doc date 03/12"},
    {"pid": "P0101", "kind": "warning", "original": "Vanco: ID asked to stop 05/12, still on the drug list 07/12",
     "short": "Vanco past its stop", "suggested": "Confirm the stop wording of the email"},
    {"pid": "P0102", "kind": "warning", "original": "!! Conflict: Fluco end: email 06/12, ward doc running", "short": "Fluco end unclear",
     "suggested": "Keep the email end date"},
    {"pid": "P0101", "kind": "warning", "original": "ID rec not applied, Vanco: ID asked to stop 05/12", "short": "rec not applied",
     "suggested": ""},
    {"pid": "P0101", "kind": "warning", "original": "Cefe start date is 02/12 in the AMS sheet", "short": "Gemini: start 02/12",
     "suggested": "Keep the AMS sheet date"},
    {"pid": "P0101", "kind": "update", "original": "07/12: afebrile since 05/12", "short": "afebrile since 05/12", "suggested": ""},
    {"pid": "P0101", "kind": "update", "original": "BCx 04/12 no growth so far", "short": "BCx no growth"},
]


def check(entries, raw=None, cards="cards.json", review="review.json", census="census.json", state="state.json"):
    if os.path.exists(SP):
        os.remove(SP)
    if raw is not None:
        open(SP, "w").write(raw)
    elif entries is not None:
        J(SP, entries)
    f = lambda x: os.path.join(U, x) if x != "MISSING" else x
    r = subprocess.run([PY, os.path.join(I, "short_points.py"), "check", os.path.join(U, "synth.py"), f(cards), f(review),
                        SP, "--date", "2026-12-07", "--census", f(census), "--state", f(state)], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


rc, o = check(GOOD)
ok("u1_every_source_kind_accepted", rc == 0 and "SHORT POINTS OK: 7 row(s) (5 warning, 2 update), 0 warning line(s)" in o, o)


def one(**kw):
    x = dict(GOOD[0]); x.update(kw)
    return x


def upd(pid, original, **kw):
    x = {"pid": pid, "kind": "update", "original": original, "short": "a short form", "suggested": ""}; x.update(kw)
    return x


ACC = [   # each accepted alone, no ERROR
    ("exactly_10_characters_blanks_not_counted", [one(original="afebrile si", kind="update", suggested="")]),
    ("short_12_words_no_warn", [one(short=" ".join(["word"] * 12))]),
    ("short_30_words_not_an_error", [one(short=" ".join(["word"] * 30))]),
    ("same_original_two_pids_not_collapsed", [one(original="Shared: ward doc vs email date"),
                                              dict(one(original="Shared: ward doc vs email date"), pid="P0102")]),
    ("review_pid_blanks_stripped", [dict(one(original="Spaced pid review statement here"), pid="P0102")]),
    ("one_printed_item_of_a_two_line_update", [upd("P0101", "second line here")]),
    ("update_of_a_patient_active_in_the_state", [upd("P0106", "active in the state only")]),
    ("warning_of_a_patient_not_active", [{"pid": "P0104", "kind": "warning", "original": "Off list: email vs ward doc", "short": "x y"}]),
]
for name, entries in ACC:
    rc, o = check(entries)
    ok("u1_accepted_%s" % name, rc == 0 and "ERROR" not in o and ("short has" not in o or "30_words" in name), o)   # 12 words: no WARN
rc, o = check([one(short="CRP 2 IV per the email")])
ok("u1_number_after_a_lab_name_let_through", rc == 0 and "ERROR" not in o, o)
rc, o = check([one(short=" ".join(["word"] * 30))])
ok("u1_short_30_words_warns", "WARN row 1 (P0101): short has 30 words" in o, o)

MUTANTS = [
    ("wrong_original", [one(original="Cefe start: ward doc 04/12, AMS sheet 02/12")], "not found byte exact"),
    ("other_pids_original", [one(original="Fluco end: email 06/12, ward doc running")], "it is P0102's text"),
    ("under_10_characters", [one(original="!! Cefe st")], "under 10 characters"),
    ("exactly_9_characters_blanks_not_counted", [one(original="afebrile s", kind="update", suggested="")], "under 10 characters"),
    ("dose_in_short", [one(short="Cefe 2 g q8h start differs")], "possible dose '2 g'"),
    ("en_dash_in_short", [one(short="Cefe start – differs")], "em/en dash"),
    ("em_dash_in_suggested", [one(suggested="Keep the ward doc — 03/12")], "em/en dash"),
    ("suggested_on_update", [dict(GOOD[5], suggested="Keep it")], "suggested on an update"),
    ("two_line_suggested", [one(suggested="Keep the ward doc\ndate 03/12")], "suggested is more than one line"),
    ("duplicate", [GOOD[0], one(short="other")], "duplicate row"),
    ("duplicate_bang_and_case_folded", [one(original="Conflict: Cefe start: ward doc 03/12, AMS sheet 02/12"),
                                        one(original="!! Conflict: Cefe start: ward doc 03/12, AMS sheet 02/12")], "duplicate row"),
    ("nested_original_same_pid", [GOOD[0], one(original="ward doc 03/12, AMS sheet 02/12", short="x")], "is a part of, or holds, row 1"),
    ("bad_kind", [one(kind="alert")], "kind must be warning or update"),
    ("both_empty", [one(short="", suggested="")], "short and suggested both empty"),
    ("whitespace_only_short", [one(short="   ")], "short has only blanks"),
    ("short_over_30_words", [one(short=" ".join(["word"] * 31))], "short has 31 words"),
    ("bad_pid", [one(pid="P101")], "pid must be P####"),
    ("pid_without_entry", [one(pid="P0999")], "no synthesis entry"),
    ("unknown_key", [dict(GOOD[0], suggestion="x")], "unknown key(s) suggestion"),
    ("non_ascii_original", [one(original="Cefe start: ward doc 03/12, AMS sheet 02/12".replace("AMS", "ÄMS"))], "changes when written"),
    ("blank_at_end", [one(original="Cefe start: ward doc 03/12 ")], "blank at its start or end"),
    ("leading_apostrophe", [one(original="'Cefe start: ward doc 03/12")], "starts with an apostrophe"),
    ("dose_in_original", [upd("P0101", "Vanco then 1500 per level")], "row 1 (P0101) original: possible dose 'then 1500'"),
    ("raw_text_the_feed_prints_without_the_dose", [upd("P0101", "Mero 2 g q8h since 05/12")], "not found byte exact"),
    ("semicolon_item_join", [upd("P0101", "first line here ; second line here")], "original holds ' ; '"),
    ("newline_in_original", [upd("P0101", "first line here\nsecond line here")], "original is more than one line"),
    ("update_of_a_patient_not_active", [upd("P0104", "seen on the floor today")], "not Active"),
    ("update_of_a_duplicate_record", [upd("P0107", "a duplicate record here")], "not Active"),
    ("update_of_a_pid_missing_from_the_state", [upd("P0108", "on the census, not in the state")], "not Active"),
    ("not_applied_of_a_patient_under_our_care", [{"pid": "P0105", "kind": "warning", "original": "ID asked to stop 05/12, still running",
                                                  "short": "x y"}], "not found byte exact"),
]
for i, bad in enumerate(("give 2 IV", "vanco 1 QID", "x 3 SC", "cef 2 IM", "2 PO daily")):
    MUTANTS.append(("number_before_route_or_frequency_%d" % i, [one(short=bad)], "a number before a route or frequency word"))
for name, entries, want in MUTANTS:
    rc, o = check(entries)
    ok("u2_mutant_%s" % name, rc == 1 and want in o and "SHORT POINTS FAILED" in o, o)
rc, o = check(None, raw='{"pid": "P0101"}')
ok("u2_mutant_not_a_list", rc == 1 and "is not a JSON list" in o, o)
rc, o = check(None, raw="[{")
ok("u2_mutant_does_not_parse", rc == 1 and "does not parse" in o, o)
rc, o = check(GOOD[:1], cards="cards_bad.json")
ok("u3_non_dict_card_is_a_warn_not_a_traceback", rc == 0 and "WARN out/cards_rendered.json: the card of P0102 is not" in o
   and "Traceback" not in o, o)
rc, o = check(GOOD[:1] + [GOOD[2]], cards="cards_str.json")
ok("u3_flags_as_a_string_is_a_warn_never_characters", rc == 1 and "WARN out/cards_rendered.json: the card of P0102 is not" in o
   and "row 2 (P0102): original not found" in o and o.count("ERROR") == 1, o)
rc, o = check([upd("P0101", "afebrile since 05/12")], census="census_empty.json")
ok("u2_empty_census_is_a_census", rc == 1 and "not Active" in o and "update check skipped" not in o, o)
for cn, sn in (("census_list.json", "state.json"), ("census.json", "state_list.json"), ("census.json", "MISSING")):
    rc, o = check([upd("P0104", "seen on the floor today")], census=cn, state=sn)
    ok("u3_bad_shape_%s_%s_update_check_skipped" % (cn[:-5], sn.replace(".json", "")), rc == 0 and "update check skipped" in o
       and "Traceback" not in o, o)
open(SP + ".bom", "wb").write(b"\xef\xbb\xbf" + json.dumps(GOOD[:1]).encode())
os.replace(SP + ".bom", SP)
r = subprocess.run([PY, os.path.join(I, "short_points.py"), "check", os.path.join(U, "synth.py"), os.path.join(U, "cards.json"),
                    os.path.join(U, "review.json"), SP, "--date", "2026-12-07", "--census", os.path.join(U, "census.json")],
                   capture_output=True, text=True)
ok("u2_utf8_bom_read", r.returncode == 0 and "SHORT POINTS OK: 1 row(s)" in r.stdout, r.stdout + r.stderr)

rc, o = check([one(short=" ".join(["word"] * 13))])
ok("u3_short_over_12_words_warn", rc == 0 and "WARN row 1 (P0101): short has 13 words" in o, o)
rc, o = check([dict(GOOD[5], kind="warning", suggested="Keep it")])
ok("u3_kind_not_its_source_warn", rc == 0 and "kind warning but the original is from updates" in o, o)
rc, o = check([one(suggested="Start Mero and stop Cefe")])
ok("u3_new_drug_or_action_warn", rc == 0 and "suggested names drug mero, action stop not in the original" in o, o)
rc, o = check([one(suggested="Keep the ward doc date 03/12; confirm the Cefe start with the AMS sheet")])
ok("u3_source_choice_no_warn", rc == 0 and "WARN" not in o, o)
rc, o = check(None)
ok("u3_missing_file_warn_exit_0", rc == 0 and "SHORT POINTS WARN: %s missing" % SP in o, o)
rc, o = check(GOOD[:4], cards="MISSING")
ok("u3_no_cards_file_warns_and_bang_lines_are_no_source", rc == 1 and "cards_rendered.json missing or unreadable" in o
   and "not found byte exact" in o and o.count("ERROR") == 2, o)   # rows 3 and 4 came from "!!" lines only
rc, o = check([upd("P0104", "seen on the floor today")], census="MISSING")
ok("u3_no_census_warns_update_status_unchecked", rc == 0 and "WARN census not read" in o and "update check skipped" in o, o)

# the helpers, one positive and one negative case each
sys.path.insert(0, I)
import short_points as SPM  # noqa: E402
from common import DRUG_SHORT  # noqa: E402
from datamodel import drug_canon  # noqa: E402
_dm, _st = {"short": DRUG_SHORT, "canon": drug_canon}, tuple(s for s in SPM._load("coverage_gate").DRUGS if len(s) >= 4)
ok("u4_norm_match_folds", SPM.norm_match("!!  Conflict:   A \t b ") == "conflict: a b" and SPM.compact("!! a b c") == "abc")
ok("u4_action_suffix_positive", SPM.action_roots("it was stopped and restarted") == {"stop", "restart"})
ok("u4_action_suffix_negative", SPM.action_roots("a stopwatch on the startup screen") == set())
ok("u4_drug_short_positive", SPM.drug_keys("keep Mero, not meropenem", _dm, _st) == {"mero"})
ok("u4_drug_short_negative", SPM.drug_keys("Line drawn, keep the email", _dm, _st) == set())
ok("u4_text_cell_formula_and_sign", SPM.text_cell("=SUM(A1)") == "'=SUM(A1)" and SPM.text_cell("+x y") == "'+x y"
   and SPM.text_cell("-x y") == "'-x y" and SPM.text_cell("plain text") == "plain text")
ok("u4_review_rows_strip_pid", ("P0102", "Spaced pid review statement here") in SPM.review_rows(os.path.join(U, "review.json")))


# ======================================================================= O: the ops
def ops(entries, tab=None, tab_raw=None):
    if os.path.exists(SP):
        os.remove(SP)
    if entries is not None:
        J(SP, entries)
    tp = os.path.join(U, "tab.json")
    if os.path.exists(tp):
        os.remove(tp)
    if tab is not None:
        J(tp, tab)
    if tab_raw is not None:
        open(tp, "w").write(tab_raw)
    out = os.path.join(U, "ops.json")
    r = subprocess.run([PY, os.path.join(I, "short_points.py"), "ops", os.path.join(U, "synth.py"), os.path.join(U, "cards.json"),
                        os.path.join(U, "review.json"), SP, tp if os.path.exists(tp) else "MISSING", out, "--date", "2026-12-07",
                        "--census", os.path.join(U, "census.json"), "--state", os.path.join(U, "state.json")],
                       capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr, (json.load(open(out)) if os.path.exists(out) and r.returncode == 0 else None)


HDR = ["pid", "Kind", "Original", "Short", "Suggested answer"]
old = [HDR] + [["P0009", "warning", "an old original of yesterday", "old", "old answer"]] * 6
rc, o, op = ops(GOOD[:2] + GOOD[5:6], tab={"range": "'Short Points'!A1:E5000", "values": old})
vals = [v for x in op or [] for v in x["values"]]
ok("o1_header_rows_and_blanks", rc == 0 and len(op) == 1 and op[0]["range"] == "'Short Points'!A1:E7" and vals[0] == HDR
   and vals[1] == ["P0101", "warning", GOOD[0]["original"], "Cefe start date differs", "Keep the ward doc date 03/12"]
   and vals[3] == ["P0101", "update", "07/12: afebrile since 05/12", "afebrile since 05/12", ""]
   and vals[4:] == [[""] * 5] * 3, op)
ok("o1_no_null_anywhere", "null" not in json.dumps(op) and "SHORT POINTS TAB" not in o, (o, op))
rc, o, op = ops(GOOD[:1])
ok("o1_no_read_tab_line", rc == 0 and "SHORT POINTS TAB: not read (no in/feed_now/short_points.json)" in o and "addSheet" in o
   and "batch_clear_values 'Short Points'!A2:E5000" in o and "the one named exception to 'never write a cell no op names'" in o
   and op[0]["range"] == "'Short Points'!A1:E2", o)
rc, o, op = ops(GOOD[:1], tab_raw="Error: Unable to parse range: 'Short Points'!A1:E5000")
ok("o1_error_read_is_absent", rc == 0 and "SHORT POINTS TAB: absent (the read says: Error: Unable to parse range" in o, o)
rc, o, op = ops(None, tab={"range": "'Short Points'!A1:E5000"})
ok("o1_missing_file_header_only", rc == 0 and "SHORT POINTS WARN" in o and op == [{"range": "'Short Points'!A1:E1", "values": [HDR]}]
   and "SHORT POINTS TAB" not in o, (o, op))
for shape, body in (("error_object", {"error": {"code": 400, "message": "Unable to parse range: 'Short Points'!A1:E5000"}}),
                    ("is_error", {"isError": True, "content": [{"type": "text", "text": "Unable to parse range: 'Short Points'!A1:E5000"}]})):
    rc, o, op = ops(GOOD[:1], tab=body)
    ok("o1_json_%s_read_is_absent" % shape, rc == 0 and "SHORT POINTS TAB: absent (the read says:" in o and op[0]["range"] == "'Short Points'!A1:E2", o)
for shape, body in (("is_error_with_range", {"isError": True, "range": "x"}), ("error_with_values", {"error": {"code": 400}, "values": []})):
    rc, o, op = ops(GOOD[:1], tab=body)
    ok("o1_%s_is_not_read" % shape, rc == 0 and "SHORT POINTS TAB: " in o and op[0]["range"] == "'Short Points'!A1:E2", o)
rc, o, op = ops(GOOD[:1], tab={"values": "not a list"})
ok("o1_values_not_a_list_unreadable", rc == 0 and "SHORT POINTS TAB: unreadable" in o, o)
ok("o1_tab_line_names_the_grid", '"gridProperties":{"rowCount":5000,"columnCount":5}' in ops(GOOD[:1])[1])
many = [upd("P0103", "07/12: point %02d noted ok" % i) for i in range(1, 42)]
rc, o, op = ops(many, tab={"values": [HDR]})
ok("o1_more_than_40_rows_chunked", rc == 0 and [x["range"] for x in op] == ["'Short Points'!A1:E40", "'Short Points'!A41:E42"]
   and op[1]["values"][-1][2] == "07/12: point 41 noted ok" and op[0]["values"][39][2] == "07/12: point 39 noted ok", [x["range"] for x in op or []])
rc, o, op = ops([one(short="Cefe 2 g")], tab={"values": [HDR]})
ok("o1_errors_stop_the_ops", rc == 1 and op is None and "SHORT POINTS FAILED" in o, o)

# O2: the read-back of the op (get_values leaves the blanked rows out)
rc, o, op = ops(GOOD[:2] + GOOD[5:6], tab={"values": old})
rb = os.path.join(U, "rb.json")
back = [(r[:-1] if r and r[-1] == "" else r) for r in op[0]["values"] if any(r)]   # get_values drops trailing empty cells and rows
ok("o2_read_back_has_a_short_row", any(len(r) == 4 for r in back), back)
J(rb, {"range": "'Short Points'!A1:E7", "values": back})
r = subprocess.run([PY, os.path.join(I, "run.py"), "chkw-range", os.path.join(U, "ops.json"), "1", "1", rb], capture_output=True, text=True)
ok("o2_chkw_range_match", r.returncode == 0 and "CHKW RANGE MATCH" in r.stdout, r.stdout + r.stderr)
J(rb, {"range": "'Short Points'!A1:E7", "values": back + [old[4]]})
r = subprocess.run([PY, os.path.join(I, "run.py"), "chkw-range", os.path.join(U, "ops.json"), "1", "1", rb], capture_output=True, text=True)
ok("o2_chkw_range_stale_row_mismatch", r.returncode != 0 and "MISMATCH" in r.stdout, r.stdout + r.stderr)


# ======================================================================= S: the stage
STAGE_SP = [
    {"pid": "P0001", "kind": "warning", "original": "Mero start: ward doc 03/09, AMS sheet 02/09", "short": "Mero start date differs",
     "suggested": "Keep the ward doc date 03/09"},
    {"pid": "P0002", "kind": "warning", "original": "!! ID rec not applied, Piptazo: ID asked to stop D7 04/09",
     "short": "Piptazo past D7 stop", "suggested": "Confirm the stop with the team, start Mero"},
    {"pid": "P0001", "kind": "update", "original": "07/09: afebrile, BCx no growth so far", "short": "afebrile; BCx no growth", "suggested": ""},
]
SX = P("s")


def outputs(dd):
    res = {}
    for root, dirs, fs in os.walk(dd):
        dirs[:] = [x for x in dirs if x not in ("stage_logs", "__pycache__")]
        for f in fs:
            res[os.path.relpath(os.path.join(root, f), dd)] = open(os.path.join(root, f), "rb").read()
    return res


def stage(tk, dd, sp=None, tab=None, between=None, tab_raw=None, prep=False):
    """(prep,) build and post on a fresh copy of the stage; {stage: (rc, outputs, stdout)}."""
    shutil.rmtree(dd, ignore_errors=True)
    shutil.copytree(STAGE, dd)
    if sp is not None:
        J(os.path.join(dd, "out", "short_points.json"), sp)
    if tab is not None:
        J(os.path.join(dd, "in", "feed_now", "short_points.json"), tab)
    if tab_raw is not None:
        open(os.path.join(dd, "in", "feed_now", "short_points.json"), "w").write(tab_raw)
    res = {}
    for st, args in ((("prep", ["prep", "--date", "2026-09-07"]),) if prep else ()) + (
            ("build", ["build", "--date", "2026-09-07", "--long-date", "07 September 2026"]), ("post", ["post", "--date", "2026-09-07"])):
        if st == "post" and between:
            between(dd)
        r = subprocess.run([PY, os.path.join(tk, "run.py")] + args + ["--work", dd], capture_output=True, text=True)
        res[st] = (r.returncode, outputs(dd), r.stdout + r.stderr)
        if r.returncode:
            break
    return res


b = stage(I, SX, STAGE_SP)
ok("s1_build_ok_with_file", b["build"][0] == 0 and "  short points: SHORT POINTS OK: 3 row(s) (2 warning, 1 update), 1 warning line(s)" in b["build"][2]
   and "  short points: WARN row 2 (P0002): suggested names drug mero, action start not in the original" in b["build"][2], b["build"][2][-1500:])
idx = b["post"][1]["out/post_ops/INDEX.txt"].decode()
names = sorted(k for k in b["post"][1] if k.startswith("out/post_ops/") and k.endswith(".json"))
# 17.12.2026: the three IDP Feed schema 8 tab files (Feed WA, Off List, AS List) come right after 01_feed_ops: 08 is 11
ok("s2_op_file_before_state_parts", b["post"][0] == 0 and names[-2:] == ["out/post_ops/11_short_points.json", "out/post_ops/12_state_parts.json"], names)
ok("s2_index_row_reads_and_tab_line", "\n11 | 11_short_points.json | IDP Feed <id: spec section 2> | 1 call(s) | FIRST see SHORT POINTS below (its clear is the one named exception to 'never write a cell no op names'); then chkw" in idx
   and "11 | 11_short_points.json | ops 1..1 | get_values 'Short Points'!A1:E4 | chkw-range out/post_ops/11_short_points.json 1 1 in/readback/11_1-1.json" in idx
   and "\nSHORT POINTS GUARD (11_short_points.json): after its READS check" in idx
   and "\nSHORT POINTS (11_short_points.json): not read (no in/feed_now/short_points.json): before op 1" in idx, idx)
sp_op = json.loads(b["post"][1]["out/post_ops/11_short_points.json"])
ok("s2_op_content", sp_op == [{"range": "'Short Points'!A1:E4", "values": [HDR] + [[x[k] for k in ("pid", "kind", "original", "short", "suggested")] for x in STAGE_SP]}], sp_op)

b2 = stage(I, SX, STAGE_SP, tab={"values": [HDR] + [["P0009", "update", "an old original of yesterday", "old", ""]] * 5})
idx2 = b2["post"][1]["out/post_ops/INDEX.txt"].decode()
op2 = json.loads(b2["post"][1]["out/post_ops/11_short_points.json"])
ok("s2_read_tab_blanked_to_its_length_no_tab_line", b2["post"][0] == 0 and "SHORT POINTS (" not in idx2 and "FIRST see" not in idx2
   and "\nSHORT POINTS GUARD (11_short_points.json): after its READS check, one get_values of 'Short Points'!A1:E5000 must return "
       "exactly 4 row(s) (the header and 3 entries)" in idx2
   and op2[0]["range"] == "'Short Points'!A1:E6" and op2[0]["values"][4:] == [[""] * 5] * 2, (idx2, op2))

bad = [dict(STAGE_SP[0], short="Mero 1 g – differs")]
b3 = stage(I, SX, bad)
ok("s1_build_fails_on_a_mutant", b3["build"][0] == 1 and "STAGE FAIL: short points: exit 1: SHORT POINTS FAILED: 3 error(s)" in b3["build"][2]
   and "post" not in b3, b3["build"][2][-800:])
b4 = stage(I, SX, STAGE_SP, between=lambda dd: J(os.path.join(dd, "out", "short_points.json"), bad))
ok("s2_file_broken_after_build_stops_post", b4["build"][0] == 0 and b4["post"][0] == 1 and "STAGE FAIL: short points" in b4["post"][2], b4["post"][2][-800:])
def off_census(dd):
    c = os.path.join(dd, "out", "census.json")
    o = json.load(open(c))
    o["patients"] = [p for p in o["patients"] if p["pid"] != "P0001"]
    J(c, o)
b6 = stage(I, SX, STAGE_SP, between=off_census)   # P0001 stays active in out/state_new.json: run.py passes --state
ok("s2_active_in_the_state_off_the_census", b6["post"][0] == 0 and "update check skipped" not in b6["post"][2]
   and "SHORT POINTS OPS: 1 op(s), header + 3 row(s)" in b6["post"][2], b6["post"][2][-1200:])
b5 = stage(I, SX)
ok("s1_missing_file_build_ok_warn", b5["build"][0] == 0 and "  short points: SHORT POINTS WARN: " in b5["build"][2]
   and "out/short_points.json missing" in b5["build"][2], b5["build"][2][-800:])
op5 = json.loads(b5["post"][1]["out/post_ops/11_short_points.json"])
ok("s2_missing_file_header_only", b5["post"][0] == 0 and op5 == [{"range": "'Short Points'!A1:E1", "values": [HDR]}]
   and "exactly 1 row(s) (the header and 0 entries)" in b5["post"][1]["out/post_ops/INDEX.txt"].decode(), op5)

# S3: the first live run reads the tab before it exists (an error text, saved as it came back) or reads it: prep, build
# and post pass; the SHORT POINTS line only in the first case; feedcheck is not disturbed by the extra file in in/feed_now
ERR = "Error: Unable to parse range: 'Short Points'!A1:E5000"
for who, kw in (("error_text", {"tab_raw": ERR}), ("valid_read", {"tab": {"values": [HDR]}})):
    r3 = stage(I, SX, STAGE_SP, prep=True, **kw)
    ix = r3.get("post", (1, {}, ""))[1].get("out/post_ops/INDEX.txt", b"").decode()
    ok("s3_%s_prep_build_post_ok" % who, all(r3[s][0] == 0 and "STAGE OK: %s 2026-09-07" % s in r3[s][2] for s in ("prep", "build", "post"))
       and os.path.exists(os.path.join(SX, "in", "feed_before", "short_points.json")), {s: r3[s][2][-600:] for s in r3})
    ok("s3_%s_tab_line" % who, ("\nSHORT POINTS (11_short_points.json): absent (the read says: " + ERR) in ix if who == "error_text"
       else "SHORT POINTS (" not in ix and "SHORT POINTS GUARD" in ix, ix)
    fc = subprocess.run([PY, os.path.join(I, "idp11.py"), "feedcheck", os.path.join(SX, "out", "feed", "feed_desired.json"),
                         os.path.join(SX, "in", "feed_now"), "--date", "2026-09-07"], capture_output=True, text=True)
    fc0 = subprocess.run([PY, os.path.join(I, "idp11.py"), "feedcheck", os.path.join(SX, "out", "feed", "feed_desired.json"),
                          os.path.join(SX, "in", "feed_before"), "--date", "2026-09-07"], capture_output=True, text=True)
    ok("s3_%s_feedcheck_runs" % who, "Traceback" not in fc.stdout + fc.stderr and fc.stdout.strip() and fc.returncode in (0, 1)
       and "Traceback" not in fc0.stdout + fc0.stderr, (fc.stdout[-400:], fc.stderr[-400:]))

# the filter itself: outputs without the op come back unchanged
ok("s2_filter_leaves_other_outputs", pinned_tree.without_short_points({"out/post_ops/INDEX.txt": b"x", "out/a.json": b"1"})
   == {"out/post_ops/INDEX.txt": b"x", "out/a.json": b"1"})

# ======================================================================= D1 against the code before this change (pinned)
ref = pinned_tree.BEFORE_SHORT_POINTS
MAIN = pinned_tree.extract(_REPO, ref, P("main_tree"), paths=())
if MAIN:
    for who, sp in (("absent", None), ("present", STAGE_SP)):
        m1, m2, br = stage(MAIN, SX, sp), stage(MAIN, SX, sp), (b5 if sp is None else b)
        for st in ("build", "post"):
            # every side: a stage dir made by this code already holds a Short Points op from test_stages' post
            mo, m2o, bo = (pinned_tree.without_short_points(x[st][1]) for x in (m1, m2, br))
            noisy = {k for k in set(mo) | set(m2o) if mo.get(k) != m2o.get(k)}
            diff = sorted(k for k in set(mo) | set(bo) if k not in noisy and mo.get(k) != bo.get(k))
            print("DIFF vs %s (%s, file %s): %d files compared, %d time-stamped files left out (%s), %d differences"
                  % (ref[:7], st, who, len(set(mo) - noisy), len(noisy), ", ".join(sorted(noisy)), len(diff)))
            ok("d1_%s_%s_identical" % (st, who), m1[st][0] == br[st][0] == 0 and not diff, (diff[:10], m1[st][2][-400:], br[st][2][-400:]))
else:
    print(pinned_tree.skip_note(ref, "d1"))

print("SHORT POINTS TESTS OK")
