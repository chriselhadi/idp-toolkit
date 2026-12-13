#!/usr/bin/env python3
"""VITAL CULTURES in the ID Reconciliation email, and no IDP Culture Alerts Drive file (Chris 13.12.2026).
Fictional data only.

Usage: test_vital_cultures.py <toolkit idp/idp dir> <workdir> <stage dir of test_stages.py>
Prints "CHECK <name> OK" per check; exit 1 on the first failure (VITAL_ALL=1: every check runs, failures listed at the
end); "VITAL CULTURES TESTS OK" at the end.

  V1  vital.vital_cultures on synthetic sources: a positive blood culture seen in the handoffs, the Feed and the
      Register is listed once with every source; not listed when it is in the archive ('Finalised results'), in the
      Culture Digest, in a daily Cultures file of the last 7 days or in a Daily Report row; listed when its only daily
      file is older than 7 days; not listed when collected before the 14 day window, negative, pending, a negative CRE
      screen, a non sterile site, undated, or of a patient not on the census; a positive CRE screen is listed; the
      date tolerance is 2 days either way; the key is stable from day to day and a key in the answered items is left out
  V2  recon.py: the section after SETTLED BY THE RUN, one line per culture with its [v...] key, no dose, no dash
      (checks_R text OK); NEEDS YOU (numbers, keys, text), RECON OK counts and every other section byte-identical with
      and without --archive; no section without the archive or when nothing is listed; recon_reply prev reads the
      same NEEDS YOU items with and without the section, and a reply quoting it answers the right item
  V3  run.py post on the stage with an archive and a positive blood culture in a handoff: STAGE OK, the section in
      out/recon.txt, no culture alerts op file and no IDP Culture Alerts line in INDEX.txt
  D1  against the code before this change (commit pinned in tests/pinned_tree.py): run.py post on the stage (no
      archive) gives the same files once the culture alerts op file, its INDEX line and the reworded run log lines are
      taken out (pinned_tree.without_vital_cultures); with an archive, recon.txt is the pinned one plus the section
"""
import datetime as dt, hashlib, json, os, re, shutil, subprocess, sys

I, W, STAGE = os.path.abspath(sys.argv[1]), sys.argv[2], sys.argv[3]
_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if not os.path.isabs(W) or os.path.abspath(W) in (_REPO, os.path.dirname(_REPO), "/") or os.path.abspath(W).startswith(_REPO + os.sep):
    sys.exit("refusing workdir %r: give an absolute path outside the repository (it is deleted first)" % W)
W = os.path.abspath(W)
shutil.rmtree(W, ignore_errors=True)
os.makedirs(W)
PY = sys.executable
sys.path.insert(0, I)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pinned_tree  # noqa: E402
import vital  # noqa: E402
import cultures as CX  # noqa: E402

ALL = os.environ.get("VITAL_ALL") == "1"
FAILED = []


def ok(name, cond, detail=""):
    if not cond:
        print("CHECK %s FAILED%s" % (name, (": " + str(detail)[-2500:]) if detail else ""))
        FAILED.append(name)
        if not ALL:
            sys.exit(1)
        return
    print("CHECK %s OK" % name)


def run(*args, cwd=None):
    r = subprocess.run([PY] + [str(a) for a in args], capture_output=True, text=True, cwd=cwd)
    return r.returncode, r.stdout + r.stderr


def J(p, o=None):
    if o is None:
        return json.load(open(p, encoding="utf-8"))
    json.dump(o, open(p, "w", encoding="utf-8"), ensure_ascii=False)


def write(p, t):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "w", encoding="utf-8").write(t)


TODAY = "2026-09-07"
CENSUS = {"date": TODAY, "patients": [
    {"pid": "P0001", "room": "708B", "name": "Alpha Tester One", "mrn": "100001"},
    {"pid": "P0002", "room": "ICU4B", "name": "BRAVO Tester-Two", "mrn": "100002"},
    {"pid": "P0003", "room": "425", "name": "Charlie Tester Three", "mrn": "100003"}]}
ARCH_HDR = CX.ARCHIVE_COLS


def arch_row(sid, name, mrn, spec, coll, org=""):
    r = [sid, name, "01/01/1950", mrn, "Unit", spec, coll, "POS", org, org, "", "", "", "", "", "", ""]
    return r


def archive(rows, p=None):
    p = p or os.path.join(W, "arch_%s.json" % hashlib.sha1(json.dumps(rows).encode()).hexdigest()[:8])
    J(p, {"range": "'Finalised results'!A1:Q100", "values": [ARCH_HDR] + rows})
    return p


EMPTY_ARCH = archive([arch_row("900000", "Somebody Else", "199999", "Urine", "01/09", "E. coli")])


def ward(room, name, text, mrn=None):
    r = {"doc": "floors", "section": "", "room": room, "name": name, "cells": {"SYNTHESIS": text}, "text": "", "dated_lines": []}
    if mrn:
        r["mrn"] = mrn
    return r


def digest_block(name, mrn, lines, date="07/09/2026"):
    return "*Micro Digest %s*\n*%s* (DOB _01/01/1950_ | MRN _%s_ | _Unit_)\n%s\n" % (date, name, mrn, "\n".join(lines))


def vc(wards=(), arch=None, digest=None, cultures=None, feed=None, reg=None, today=TODAY, resolved=()):
    fd = None
    if feed is not None:
        fd = os.path.join(W, "feed_%d" % len(os.listdir(W)))
        os.makedirs(fd)
        J(os.path.join(fd, "micro.json"), {"values": [["pid", "Collected", "Specimen", "Result", "Status", "Late", "Updated"]] + feed.get("micro", [])})
        J(os.path.join(fd, "labcx.json"), {"values": [["pid", "Collected", "Specimen", "SID", "Summary", "Organisms", "S", "R", "Pattern",
                                                        "Status", "Source", "Notes", "Updated"]] + feed.get("labcx", [])})
    return vital.vital_cultures(today, CENSUS, arch or EMPTY_ARCH, digest_text=digest, cultures_text=cultures, feed_dir=fd,
                                reg=reg, wards=list(wards), resolved=set(resolved))


def texts(res):
    return [x["text"] for x in res["lines"]]


def reg_sheet(rows):
    hdr = ["Key", "Status"] + ["c%d" % i for i in range(2, 35)]
    out = [hdr]
    for key, cult, status, res in rows:
        r = [""] * 35
        r[0], r[30], r[31], r[32] = key, cult, status, res
        out.append(r)
    return {"values": out}


# ======================================================================= V1 the definition and the matching
A_BCX = ward("708B", "Alpha Tester One", "Adm 27/08. BCx 05/09: GNB, ID pending.")
r = vc([A_BCX], feed={"micro": [["P0001", "05/09/26", "BCx", "GNB", "Preliminary", "N"]]},
       reg=reg_sheet([("Alpha Tester One | P0001 | 100001", "05/09/26 Blood", "Preliminary", "GNB")]))
ok("v1_listed_once_every_source", r["checked"] and texts(r) == [
    "708B Alpha Tester One | Blood | collected 05/09/26 | seen in the handoffs, the Feed, the Register"], r)
K1 = r["lines"][0]["key"]
ok("v1_key_form", re.fullmatch(r"v[0-9a-f]{8}", K1) and K1 == vital.vital_key("P0001", "Blood", "2026-09-05"), K1)
r2 = vc([A_BCX], today="2026-09-08")
ok("v1_key_stable_next_day", [x["key"] for x in r2["lines"]] == [K1], r2)
ok("v1_answered_key_left_out", vc([A_BCX], resolved=[K1])["lines"] == [])
ok("v1_in_archive", vc([A_BCX], arch=archive([arch_row("900101", "Alpha Tester One", "100001", "Blood I", "05/09", "K. pneumoniae")]))["lines"] == [])
ok("v1_in_archive_by_name_without_mrn", vc([A_BCX], arch=archive([arch_row("900101", "Alpha Tester One", "", "Blood", "05/09")]))["lines"] == [])
ok("v1_other_patient_in_archive_not_a_record", len(vc([A_BCX], arch=archive([arch_row("900101", "Charlie Tester Three", "100003", "Blood", "05/09")]))["lines"]) == 1)
ok("v1_other_kind_in_archive_not_a_record", len(vc([A_BCX], arch=archive([arch_row("900101", "Alpha Tester One", "100001", "Urine", "05/09")]))["lines"]) == 1)
# date tolerance: 2 days either way
for coll, n in (("03/09", 0), ("07/09", 0), ("02/09", 1), ("08/09", 1)):
    ok("v1_tolerance_%s" % coll.replace("/", ""), len(vc([A_BCX], arch=archive([arch_row("900101", "Alpha Tester One", "100001", "Blood", coll)]))["lines"]) == n)
DIG = "Culture Digest 07/09/2026\n" + digest_block("Alpha Tester One", "100001", ["- [PRELIM] *Blood* (SID _900101_, coll. _05/09_): GNB"])
ok("v1_in_culture_digest", vc([A_BCX], digest=DIG)["lines"] == [])


def daily(date_iso, block):
    return "### Cultures %s (f1, modified %sT09:00:00Z)\n%s" % (date_iso, date_iso, block)


BLK = digest_block("Alpha Tester One", "100001", ["- [PRELIM] *Blood* (SID _900101_, coll. _05/09_): GNB"], "06/09/2026")
ok("v1_in_daily_file_within_7_days", vc([A_BCX], cultures=daily("2026-09-06", BLK))["lines"] == [])
ok("v1_in_daily_file_7_days_old", vc([A_BCX], cultures=daily("2026-08-31", BLK))["lines"] == [])
ok("v1_daily_file_older_than_7_days_listed", len(vc([A_BCX], cultures=daily("2026-08-30", BLK))["lines"]) == 1)
DR = "*Daily Report 06/09/2026*\n- 5001 *Alpha Tester One* (b. _1956_ | R708B): Blood: GNB\n"
ok("v1_daily_report_row_is_a_record", vc([A_BCX], cultures=daily("2026-09-06", DR))["lines"] == [])
ok("v1_old_collection_not_listed", vc([ward("708B", "Alpha Tester One", "BCx 20/08: S. aureus")])["lines"] == [])
ok("v1_window_edge_listed", len(vc([ward("708B", "Alpha Tester One", "BCx 24/08: S. aureus")])["lines"]) == 1)
for tag, t in (("negative", "BCx 05/09 negative"), ("no_growth", "BCx 05/09: no growth so far"), ("pending", "BCx 06/09 pending"),
               ("sent", "Line infection suspected 05/09, BCx sent."), ("cre_screen_negative", "Rectal screen 05/09: CRE not detected"),
               ("cre_screen_pending", "CRE screen 05/09 pending"), ("urine", "UCx 04/09 ESBL E. coli"),
               ("drain", "Drain fluid 04/09 E. coli"), ("mrsa_nasal", "Nasal screen 04/09: MRSA"), ("undated", "BCx: GNB"),
               ("pos_then_neg", "BCx 03/09 K. pneumoniae, repeat negative")):
    ok("v1_not_vital_" + tag, vc([ward("708B", "Alpha Tester One", t)])["lines"] == [], t)
for tag, t, kind in (("cre_screen", "Rectal screen 05/09: CRE", "Rectal screen, CRE"),
                     ("screen_plus", "rectal screen + 05/09", "Rectal screen, MDRO"),
                     ("kpc_blood", "BCx 05/09 KPC Klebsiella", "Blood, KPC"),
                     ("urine_cre", "UCx 05/09 grew CRE", "Urine, CRE"),
                     ("csf", "CSF 05/09 GPC", "CSF"), ("pleural", "Pleural fluid 05/09 grew S. aureus", "Pleural fluid"),
                     ("ascites", "Ascitic fluid 05/09 E. coli", "Peritoneal fluid")):
    rr = vc([ward("708B", "Alpha Tester One", t)])
    ok("v1_vital_" + tag, texts(rr) == ["708B Alpha Tester One | %s | collected 05/09/26 | seen in the handoffs" % kind], (t, rr))
ok("v1_cre_screen_in_daily_file", vc([ward("708B", "Alpha Tester One", "Rectal screen 05/09: CRE")], cultures=daily("2026-09-06", digest_block(
    "Alpha Tester One", "100001", ["- [SCREEN +] *Rectal* (SID _900111_, coll. _05/09_): *_K. pneumoniae_ (CRE)*"], "06/09/2026")))["lines"] == [])
ok("v1_patient_not_on_census_ignored", vc([ward("999", "Zulu Nobody", "BCx 05/09: GNB")],
                                          feed={"micro": [["P0099", "05/09/26", "BCx", "GNB", "Preliminary", "N"]]},
                                          reg=reg_sheet([("Zulu Nobody | P0099 | 199999", "05/09/26 Blood", "Final", "E. coli")]))["lines"] == [])
ok("v1_handoff_row_by_mrn", len(vc([ward("?", "Someone", "BCx 05/09: GNB", mrn="100003")])["lines"]) == 1)
ok("v1_feed_cultures_row", texts(vc(feed={"labcx": [["P0003", "01/09/26", "Blood", "900201", "E. coli S Mero", "E. coli", "Mero", "", "",
                                                      "Not final, latest 03/09/26", "Cultures 2026-08-25", ""]]})) ==
   ["425 Charlie Tester Three | Blood | collected 01/09/26 | seen in the Feed"])
rn = vc([ward("ICU4B", "Bravo Tester Two", "BCx 06/09: GPC in clusters")])
ok("v1_name_hyphen_folded", texts(rn) == ["ICU4B Bravo Tester Two | Blood | collected 06/09/26 | seen in the handoffs"], rn)
ok("v1_no_archive_not_checked", not vital.vital_cultures(TODAY, CENSUS, os.path.join(W, "missing.json"), wards=[A_BCX])["checked"])
_bad_arch = os.path.join(W, "bad_arch.json")
J(_bad_arch, {"values": [["not", "the", "header"], ["1", "2", "3"]]})
ok("v1_archive_without_header", not vital.vital_cultures(TODAY, CENSUS, _bad_arch, wards=[A_BCX])["checked"])

# ======================================================================= V2 recon.py
R = os.path.join(W, "recon")
os.makedirs(R)
write(os.path.join(R, "items.txt"), "possibly gone: P0010 Juliet Example, not on the AS list since 06/09\nmerge P0013 into P0002\n"
      "[note] Neurology handoff: read from a markdown export\n")
J(os.path.join(R, "census.json"), CENSUS)
DOSE = "Vanco %d %s" % (1, "g")     # built at run time so no dose is written in the repository
J(os.path.join(R, "wards.json"), [ward("708B", "Alpha Tester One", "BCx 05/09: GNB after %s — ID pending" % DOSE),
                                  ward("ICU4B", "Bravo Tester Two", "BCx 06/09: GPC in clusters; Rectal screen 05/09: CRE"),
                                  ward("425", "Charlie Tester Three", "BCx 05/09 negative")])
ARCH = archive([arch_row("900301", "Bravo Tester Two", "100002", "Rectal swab", "05/09", "K. pneumoniae (CRE)")], os.path.join(R, "cx_archive.json"))


def recon(tag, *extra):
    out = os.path.join(R, "recon_%s.txt" % tag)
    rc, o = run(os.path.join(I, "recon.py"), "--date", TODAY, "--out", out, "--census", os.path.join(R, "census.json"),
                "--items", os.path.join(R, "items.txt"), "--run-log", os.path.join(R, "run_log_%s.txt" % tag), *extra)
    return rc, o, (open(out, encoding="utf-8").read() if os.path.exists(out) else "")


rc0, o0, t0 = recon("none")
rc1, o1, t1 = recon("vital", "--archive", ARCH, "--wards", os.path.join(R, "wards.json"))
rc2, o2, t2 = recon("noarch", "--archive", os.path.join(R, "missing.json"), "--wards", os.path.join(R, "wards.json"))
ok("v2_recon_ok", rc0 == rc1 == rc2 == 0 and "RECON OK" in o1, o1)
SEC = t1.split("VITAL CULTURES (", 1)[1].split("\n\n", 1)[0].split("\n") if "VITAL CULTURES (" in t1 else []
ok("v2_section_present", SEC and SEC[0] == "2)" and SEC[1] == vital.SECTION_NOTE and SEC[2:] == [
    "708B Alpha Tester One | Blood | collected 05/09/26 | seen in the handoffs [%s]" % vital.vital_key("P0001", "Blood", "2026-09-05"),
    "ICU4B Bravo Tester Two | Blood | collected 06/09/26 | seen in the handoffs [%s]" % vital.vital_key("P0002", "Blood", "2026-09-06")], t1)
ok("v2_section_after_settled", t1.index("SETTLED BY THE RUN") < t1.index("VITAL CULTURES (") < t1.index("CHECKED, IN AGREEMENT"), t1)
ok("v2_rest_identical", re.sub(r"\nVITAL CULTURES \(\d+\)\n.*?\n\n", "\n", t1, flags=re.S) == t0 and t2 == t0, (t0, t1))
ok("v2_recon_ok_counts_unchanged", [l for l in o0.splitlines() if l.startswith("RECON OK")] ==
   [l for l in o1.splitlines() if l.startswith("RECON OK")] and "VITAL CULTURES: 2 in the email (3 seen, 1 on record)" in o1, (o0, o1))
ok("v2_no_section_without_archive", "VITAL CULTURES" not in t0 and "VITAL CULTURES" not in t2
   and "VITAL CULTURES (email, Chris 13.12.2026): not checked, no Daily Cultures Archive read" in open(os.path.join(R, "run_log_noarch.txt")).read())
j0, j1 = J(os.path.join(R, "recon_none.json")), J(os.path.join(R, "recon_vital.json"))
ok("v2_need_unchanged", j0["need"] == j1["need"] and len(j1["need"]) == 2 and "vital" not in j0
   and [x["key"] for x in j1["vital"]["lines"]] == [vital.vital_key("P0001", "Blood", "2026-09-05"), vital.vital_key("P0002", "Blood", "2026-09-06")], (j0, j1))
rc, o = run(os.path.join(I, "checks_R.py"), "text", os.path.join(R, "recon_vital.txt"))
ok("v2_checks_R_clean", rc == 0 and "CHECKS R OK" in o and DOSE not in t1 and "—" not in t1, o)
ok("v2_run_log", "VITAL CULTURES (email, Chris 13.12.2026): 2 line(s) in the email; 3 vital culture(s) seen, 1 of them on record"
   in open(os.path.join(R, "run_log_vital.txt")).read())
# nothing to list: no section, the email as without the archive
J(os.path.join(R, "wards_neg.json"), [ward("425", "Charlie Tester Three", "BCx 05/09 negative")])
rc3, o3, t3 = recon("empty", "--archive", ARCH, "--wards", os.path.join(R, "wards_neg.json"))
ok("v2_section_absent_when_empty", rc3 == 0 and t3 == t0 and "VITAL CULTURES: 0 in the email" in o3, o3)
# an answered key (Answered Items) leaves its line out
J(os.path.join(R, "resolved.json"), [{"key": vital.vital_key("P0001", "Blood", "2026-09-05"), "until": ""}])
rc4, o4, t4 = recon("resolved", "--archive", ARCH, "--wards", os.path.join(R, "wards.json"), "--resolved", os.path.join(R, "resolved.json"))
ok("v2_resolved_vital_key_left_out", "VITAL CULTURES (1)" in t4 and "Alpha Tester One | Blood" not in t4 and "Bravo Tester Two | Blood" in t4, t4)
# recon_reply: the section never adds to, or glues onto, a NEEDS YOU item
p0, p1 = os.path.join(R, "prev0.json"), os.path.join(R, "prev1.json")
run(os.path.join(I, "recon_reply.py"), "prev", os.path.join(R, "recon_none.txt"), p0)
run(os.path.join(I, "recon_reply.py"), "prev", os.path.join(R, "recon_vital.txt"), p1)
ok("v2_parse_prev_same_items", J(p0)["need"] == J(p1)["need"] and len(J(p1)["need"]) == 2, (J(p0), J(p1)))
# the section placed right after NEEDS YOU (an older or hand-edited body) still ends the last item
moved = t1.replace("\nSETTLED BY THE RUN", "\n" + "\n".join(["VITAL CULTURES (2)"] + SEC[1:]) + "\n\nSETTLED BY THE RUN", 1)
write(os.path.join(R, "recon_moved.txt"), moved)
run(os.path.join(I, "recon_reply.py"), "prev", os.path.join(R, "recon_moved.txt"), os.path.join(R, "prev2.json"))
ok("v2_parse_prev_section_ends_need", J(os.path.join(R, "prev2.json"))["need"] == J(p0)["need"], J(os.path.join(R, "prev2.json")))
quoted = "\n".join("> " + l for l in t1.splitlines())
write(os.path.join(R, "reply.txt"), "2: same stay, merge them\n\nOn Mon, 7 Sep 2026 at 07:10, X <user@example.invalid> wrote:\n" + quoted + "\n")
rc, o = run(os.path.join(I, "recon_reply.py"), os.path.join(R, "reply.txt"), p1, os.path.join(R, "reply_out"), "--date", "2026-09-08")
ans = J(os.path.join(R, "reply_out", "chris_answers.json")) if rc == 0 else {}
ok("v2_reply_answers_the_item", rc == 0 and [(x["n"], x["key"]) for x in ans.get("answers", [])] == [(2, J(p1)["need"][1]["key"])]
   and not ans.get("unparsed"), (o, ans))

# ======================================================================= V3 run.py post on the stage
S = os.path.join(W, "stage")
shutil.copytree(STAGE, S)
wj = J(os.path.join(S, "in", "wards.json"))
for row in wj:
    if row["name"] == "Alpha Tester One":
        row["cells"]["SYNTHESIS"] += " BCx 05/09: Klebsiella pneumoniae."       # in the daily file of 07/09: on record
    if row["name"] == "Bravo Tester Two":
        row["cells"]["SYNTHESIS"] += " BCx 06/09: GPC in clusters."             # on no record: listed
J(os.path.join(S, "in", "wards.json"), wj)
archive([arch_row("900401", "Charlie Tester Three", "100003", "Urine", "01/09", "E. coli")], os.path.join(S, "in", "cx_archive.json"))
rc, o = run(os.path.join(I, "run.py"), "post", "--date", TODAY, "--work", S)
rt = open(os.path.join(S, "out", "recon.txt"), encoding="utf-8").read()
idx = open(os.path.join(S, "out", "post_ops", "INDEX.txt"), encoding="utf-8").read()
names = sorted(os.listdir(os.path.join(S, "out", "post_ops")))
ok("v3_post_ok", rc == 0 and "STAGE OK: post" in o and "checks_R recon: CHECKS R OK" in o, o[-1500:])
ok("v3_section_in_recon", "\nVITAL CULTURES (1)\n" in rt and "ICU4B Bravo Tester Two | Blood | collected 06/09/26 | seen in the handoffs [%s]"
   % vital.vital_key("P0002", "Blood", "2026-09-06") in rt and "Alpha Tester One | Blood" not in rt, rt)
ok("v3_no_culture_alerts_drive_file", not any("culture_alerts" in n for n in names) and "Culture Alerts" not in idx
   and names[-2].endswith("_state_parts.json"), (names, idx))

# ======================================================================= D1 against the code before this change (pinned)
ref = pinned_tree.BEFORE_VITAL_CULTURES
MAIN = pinned_tree.extract(_REPO, ref, os.path.join(W, "main_tree"), paths=("idp/idp", "tools"))
if MAIN:
    def outputs(d):
        res = {}
        for root, dirs, fs in os.walk(d):
            dirs[:] = [x for x in dirs if x not in ("stage_logs", "__pycache__")]
            for f in fs:
                res[os.path.relpath(os.path.join(root, f), d)] = open(os.path.join(root, f), "rb").read()
        return res

    def post_all(tag, prep=None):
        res = {}
        for who, tk in (("main1", MAIN), ("main2", MAIN), ("branch", I)):
            d = os.path.join(W, "post_%s_%s" % (tag, who))
            shutil.copytree(STAGE, d)
            if prep:
                prep(d)
            rr = subprocess.run([PY, os.path.join(tk, "run.py"), "post", "--date", TODAY, "--work", d], capture_output=True, text=True)
            res[who] = (rr.returncode, pinned_tree.without_vital_cultures(outputs(d)), rr.stdout + rr.stderr)
        return res

    def diff(res):
        m1, m2, b = res["main1"], res["main2"], res["branch"]
        noisy = {k for k in set(m1[1]) | set(m2[1]) if m1[1].get(k) != m2[1].get(k)}
        return noisy, sorted(k for k in set(m1[1]) | set(b[1]) if k not in noisy and m1[1].get(k) != b[1].get(k))

    res = post_all("plain")
    noisy, d1 = diff(res)
    print("DIFF vs %s (post, no archive): %d files compared, %d time-stamped files left out, %d differences"
          % (ref[:7], len(set(res["main1"][1]) - noisy), len(noisy), len(d1)))
    ok("d1_post_identical_but_culture_alerts_file", res["main1"][0] == res["branch"][0] == 0 and not d1
       and "out/recon.txt" not in noisy and "out/recon.txt" in res["branch"][1], (d1, res["branch"][2][-800:]))
    ok("d1_main_filed_culture_alerts", any(k.endswith("_culture_alerts.json") for k in outputs(os.path.join(W, "post_plain_main1"))))

    def with_archive(d):
        archive([arch_row("900401", "Charlie Tester Three", "100003", "Urine", "01/09", "E. coli")], os.path.join(d, "in", "cx_archive.json"))
        J(os.path.join(d, "in", "wards.json"), wj)
    res2 = post_all("arch", with_archive)
    noisy2, d2 = diff(res2)
    rb = open(os.path.join(W, "post_arch_branch", "out", "recon.txt"), encoding="utf-8").read()
    rm = open(os.path.join(W, "post_arch_main1", "out", "recon.txt"), encoding="utf-8").read()
    ok("d1_archive_recon_is_main_plus_section", "VITAL CULTURES (1)" in rb and pinned_tree.recon_without_vital(rb) == rm, (rm, rb))
    ok("d1_archive_post_identical_but_section", res2["main1"][0] == res2["branch"][0] == 0 and not d2, (d2, res2["branch"][2][-800:]))
else:
    print(pinned_tree.skip_note(ref, "d1"))

if FAILED:
    print("VITAL CULTURES TESTS FAILED: %d check(s): %s" % (len(FAILED), ", ".join(FAILED)))
    sys.exit(1)
print("VITAL CULTURES TESTS OK")
