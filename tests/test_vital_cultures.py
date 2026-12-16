#!/usr/bin/env python3
"""VITAL CULTURES in the ID Reconciliation email, and no IDP Culture Alerts Drive file (Chris 13.12.2026).
Fictional data only.

Usage: test_vital_cultures.py [<toolkit idp/idp dir> [<workdir> [<stage dir of test_stages.py>]]]
  Without arguments: this checkout's idp/idp, a new temporary workdir, and no stage (V3 and D1 are skipped with a
  note; run_e2e.sh passes the stage). VITAL_ALL=1: every check runs and the failures are listed at the end.
Prints "CHECK <name> OK" per check; exit 1 on a failure; "VITAL CULTURES TESTS OK" at the end.

  V1  vital.vital_cultures on synthetic structured rows (Register culture columns, Feed Cultures): a positive blood
      culture seen in both is listed once with both sources; not listed when on record in the archive (by MRN or
      name), in the Culture Digest (any date), in a daily Cultures file of the last 14 days or a Daily Report row;
      listed when its only daily file is older than 14 days; not listed when collected before the 14 day window,
      Negative, Pending, Contaminant, Non finalised without an organism, a non sterile site, a viral PCR or antigen,
      MRSA or ESBL alone, undated, or of a patient not on the census; a carbapenem resistant screen or isolate is
      listed; screens of any site match each other; the date tolerance is 2 days either way; the key is stable;
      round 3: Gram-negative, Lactose-negative, Coagulase-negative and "carbapenemase neg" organisms are positive; LP,
      lumbar puncture and spinal fluid are CSF (an archived "LP fluid" matches a CSF row); one culture seen with two
      resistance words is one line with one key; differing MRNs and a surname alone never match; the Culture Digest
      EMAIL form (the real shape, invented data) is read, INCOMPLETE lines included, PENDING PER RECAP not;
      round 4: a Daily Report row or undated line is dated by its file or digest date (an old one never masks); a
      record without a kind never holds a sterile site culture, nor anything when undated; Respiratory and Mycology
      are kinds; without an MRN the first and last names must match, siblings never do, two plausible patients
      match neither; "Positive" with "Pending identification" stays positive; OXA-181, IMP, VanA;
      round 5: screen sites must match (a plain screen matches any site); a culture without a kind (Isolate) is held
      only by a dated record without a kind, and a record without a kind holds nothing else; an undated record holds
      nothing (archive rows take their Sign-off or First reported date; a digest header with a 2 digit year or none);
      round 6: a culture on a recent Culture Digest is never questioned (several sites in one specimen, gallbladder
      as bile, a kind-less culture or digest record, B/C and blood sets); a Sign-off date holds no later culture; a
      plain screen in the archive holds only plain screens; round 7: an archive or daily-file record holds a sterile
      site culture only by naming that site and a multi-site screen only by naming every site (a digest record on
      any shared kind); a digest site word the table lacks is its own kind, only an unspecified site holds any;
      round 8: sterile site synonyms (chest tube, empyema, PD fluid, dialysate, cerebrospinal, aerobic or paediatric
      bottle) on both sides; a digest site word the table lacks holds sterile site cultures, not screens; "type not
      written" and LIQ are unspecified; a multi-site screen is covered by the patient's records together; set N
      and bottle words read as blood only alone
  V2  recon.py: the section after SETTLED BY THE RUN with its [v...] keys, checks_R clean; NEEDS YOU (numbers, keys,
      text), RECON OK counts and every other section byte-identical with and without --archive; no section without
      the archive or when nothing is listed; recon_reply prev reads the same NEEDS YOU items plus the vital lines; a
      reply "v<key>: ..." (or written under the quoted line) lands in Answered Items and the line is gone the next day; a line
      starting with a v-token is a vital answer or unparsed, never a NEEDS YOU item's context; an answer under a quoted
      vital line whose key is unknown is unparsed
  V3  run.py post on the stage with an archive and a positive blood culture in Feed Cultures: STAGE OK, the section in
      out/recon.txt, no culture alerts op file and no IDP Culture Alerts line in INDEX.txt
  D1  against the code before this change (commit pinned in tests/pinned_tree.py): run.py post on the stage (no
      archive) gives the same files once the culture alerts op file, its INDEX line and the reworded run log lines are
      taken out (pinned_tree.without_vital_cultures); with an archive, recon.txt is the pinned one plus the section
"""
import hashlib, json, os, re, shutil, subprocess, sys, tempfile

_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
I = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.join(_REPO, "idp", "idp")
W = sys.argv[2] if len(sys.argv) > 2 else tempfile.mkdtemp(prefix="vital_cultures_")
STAGE = sys.argv[3] if len(sys.argv) > 3 else None
if not os.path.isabs(W) or os.path.abspath(W) in (_REPO, os.path.dirname(_REPO), "/") or os.path.abspath(W).startswith(_REPO + os.sep):
    sys.exit("refusing workdir %r: give an absolute path outside the repository (it is deleted first)" % W)
W = os.path.abspath(W)
shutil.rmtree(W, ignore_errors=True)
os.makedirs(W)
os.environ.setdefault("IDP_RECIPIENT", "user@example.invalid")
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
FEED_HDR = ["pid", "Collected", "Specimen", "SID", "Summary", "Organisms", "S", "R", "Pattern", "Status", "Source", "Notes", "Updated"]


def arch_row(sid, name, mrn, spec, coll, org=""):
    return [sid, name, "01/01/1950", mrn, "Unit", spec, coll, "POS", org, org, "", "", "", "", "", "", ""]


def archive(rows, p=None):
    p = p or os.path.join(W, "arch_%s.json" % hashlib.sha1(json.dumps(rows).encode()).hexdigest()[:8])
    J(p, {"range": "'Finalised results'!A1:Q100", "values": [CX.ARCHIVE_COLS] + rows})
    return p


EMPTY_ARCH = archive([arch_row("900000", "Somebody Else", "199999", "Urine", "01/09", "E. coli")])


def reg_sheet(rows):
    """rows: (key, "dd/mm/yy Specimen", result, organism)."""
    out = [["Key", "Status"] + ["c%d" % i for i in range(2, 35)]]
    for key, cult, status, org in rows:
        r = [""] * 35
        r[0], r[30], r[31], r[32] = key, cult, status, org
        out.append(r)
    return {"values": out}


def reg1(cult, status, org, key="Alpha Tester One | P0001 | 100001"):
    return reg_sheet([(key, cult, status, org)])


def feed_row(pid, coll, spec, org, pattern=""):
    return [pid, coll, spec, "900201", org, org, "", "", pattern, "Not final, latest 06/09/26", "Cultures 2026-09-06", ""]


def vc(reg=None, feed=None, arch=None, digest=None, cultures=None, today=TODAY, resolved=(), census=None):
    fd = None
    if feed is not None:
        fd = os.path.join(W, "feed_%d" % len(os.listdir(W)))
        os.makedirs(fd)
        J(os.path.join(fd, "labcx.json"), {"values": [FEED_HDR] + feed})
    return vital.vital_cultures(today, census or CENSUS, arch or EMPTY_ARCH, digest_text=digest, cultures_text=cultures, feed_dir=fd,
                                reg=reg, resolved=set(resolved))


def texts(res):
    return [x["text"] for x in res["lines"]]


def n(res):
    return len(res["lines"])


# ======================================================================= V1 the definition and the matching
A_REG = reg1("05/09/26 Blood cx (set 1)", "Positive", "Klebsiella pneumoniae")
A_FEED = [feed_row("P0001", "05/09/26", "Blood", "Klebsiella pneumoniae")]
r = vc(reg=A_REG, feed=A_FEED)
ok("v1_listed_once_both_sources", r["checked"] and texts(r) == [
    "708B Alpha Tester One | Blood | collected 05/09/26 | seen in the Register, the Feed"], r)
K1 = r["lines"][0]["key"]
ok("v1_key_form", re.fullmatch(r"v[0-9a-f]{8}", K1) and K1 == vital.vital_key("P0001", "Blood", "2026-09-05"), K1)
ok("v1_key_stable_next_day", [x["key"] for x in vc(reg=A_REG, today="2026-09-08")["lines"]] == [K1])
ok("v1_answered_key_left_out", vc(reg=A_REG, resolved=[K1])["lines"] == [])
ok("v1_in_archive", n(vc(reg=A_REG, arch=archive([arch_row("900101", "Alpha Tester One", "100001", "Blood I", "05/09", "K. pneumoniae")]))) == 0)
ok("v1_in_archive_by_name_without_mrn", n(vc(reg=A_REG, arch=archive([arch_row("900101", "Alpha Tester One", "", "BCx", "05/09")]))) == 0)
ok("v1_other_patient_in_archive", n(vc(reg=A_REG, arch=archive([arch_row("900101", "Charlie Tester Three", "100003", "Blood", "05/09")]))) == 1)
ok("v1_other_specimen_in_archive", n(vc(reg=A_REG, arch=archive([arch_row("900101", "Alpha Tester One", "100001", "Urine", "05/09")]))) == 1)
for coll, k in (("03/09", 0), ("07/09", 0), ("02/09", 1), ("08/09", 1)):   # tolerance: 2 days either way
    ok("v1_tolerance_%s" % coll.replace("/", ""),
       n(vc(reg=A_REG, arch=archive([arch_row("900101", "Alpha Tester One", "100001", "Blood", coll)]))) == k)


def block(name, mrn, lines, date):
    return "*Micro Digest %s*\n*%s* (DOB _01/01/1950_ | MRN _%s_ | _Unit_)\n%s\n" % (date, name, mrn, "\n".join(lines))


def daily(iso, text):
    return "### Cultures %s (f1, modified %sT09:00:00Z)\n%s" % (iso, iso, text)


BLK = block("Alpha Tester One", "100001", ["- [PRELIM] *Blood* (SID _900101_, coll. _05/09_): GNB"], "06/09/2026")
ok("v1_in_culture_digest", n(vc(reg=A_REG, digest="Culture Digest 06/09/2026\n" + BLK)) == 0)
ok("v1_in_old_culture_digest_any_date", n(vc(reg=A_REG, digest="Culture Digest 06/08/2026\n" + BLK.replace("06/09/2026", "06/08/2026"))) == 0)
ok("v1_in_daily_file_this_week", n(vc(reg=A_REG, cultures=daily("2026-09-06", BLK))) == 0)
# one window (Chris 13.12.2026, round 2): daily files of the last 14 days count, the same window as the lookback
ok("v1_in_daily_file_14_days_old", n(vc(reg=A_REG, cultures=daily("2026-08-24", BLK))) == 0)
ok("v1_daily_file_older_than_14_days_listed", n(vc(reg=A_REG, cultures=daily("2026-08-23", BLK))) == 1)
ok("v1_daily_report_row_is_a_record", n(vc(reg=A_REG, cultures=daily("2026-09-06",
   "*Daily Report 06/09/2026*\n- 5001 *Alpha Tester One* (b. _1956_ | R708B): Blood: GNB\n"))) == 0)
ok("v1_window_old_not_listed", n(vc(reg=reg1("23/08/26 Blood cx", "Positive", "Staphylococcus aureus"))) == 0)
ok("v1_window_edge_listed", n(vc(reg=reg1("24/08/26 Blood cx", "Positive", "Staphylococcus aureus"))) == 1)
for tag, cult, status, org in (("negative", "05/09/26 Blood cx", "Negative", ""), ("pending", "05/09/26 Blood cx", "Pending", ""),
                               ("contaminant", "05/09/26 Blood cx", "Contaminant", "Staphylococcus epidermidis"),
                               ("non_finalised_empty", "05/09/26 Blood cx", "Non finalised", ""),
                               ("non_finalised_negative_so_far", "05/09/26 Blood cx", "Non finalised", "Negative so far"),
                               ("cmv_pcr", "05/09/26 Blood CMV PCR", "Positive", "Cytomegalovirus"),
                               ("csf_virus", "05/09/26 CSF cytology & multiplex PCR", "Positive", "Epstein-Barr virus"),
                               ("blood_antigen", "05/09/26 Serum galactomannan", "Positive", "Aspergillus galactomannan Ag+"),
                               ("influenza", "05/09/26 Influenza test", "Positive", "Influenza A"),
                               ("urine", "05/09/26 Urine cx", "Positive", "Escherichia coli (ESBL)"),
                               ("drain", "05/09/26 Drain fluid cx", "Positive", "Escherichia coli"),
                               ("mrsa_screen", "05/09/26 Nose screen", "Positive", "Staphylococcus aureus (MRSA)"),
                               ("esbl_screen", "05/09/26 Rectal screen", "Positive", "ESBL; Yeast"),
                               ("undated", "Blood cx", "Positive", "Escherichia coli"),
                               ("final_free_text", "05/09/26 Blood", "Final", "E. coli")):
    ok("v1_not_vital_" + tag, n(vc(reg=reg1(cult, status, org))) == 0, (cult, status, org))
for tag, cult, status, org, kind in (("cre_screen", "05/09/26 Rectal screen", "Positive", "ESBL; CRE (OXA-48)", "Rectal screen, CRE"),
                                     ("oxa_urine", "05/09/26 Urine cx", "Non finalised", "Klebsiella pneumoniae (OXA-48)", "Urine, OXA 48"),
                                     ("crpa", "05/09/26 Sputum cx", "Positive", "Pseudomonas aeruginosa (CRPA)", "Respiratory, CRPA"),
                                     ("blood_kpc", "05/09/26 BCx (set 2)", "Positive", "Klebsiella pneumoniae (KPC)", "Blood, KPC"),
                                     ("blood_non_finalised_gpc", "05/09/26 Blood cx (1 set)", "Non finalised", "Gram-positive cocci", "Blood"),
                                     ("csf", "05/09/26 CSF cx", "Positive", "Escherichia coli", "CSF"),
                                     ("pleural", "05/09/26 Pleural fluid cx", "Positive", "Staphylococcus aureus (MSSA)", "Pleural fluid"),
                                     ("peritoneal", "05/09/26 Peritoneal collection drainage fluid", "Positive", "Escherichia coli",
                                      "Peritoneal fluid"),
                                     ("synovial", "05/09/26 Synovial fluid cx", "Positive", "Staphylococcus epidermidis", "Joint fluid")):
    ok("v1_vital_" + tag, texts(vc(reg=reg1(cult, status, org))) ==
       ["708B Alpha Tester One | %s | collected 05/09/26 | seen in the Register" % kind], (cult, vc(reg=reg1(cult, status, org))))
ok("v1_feed_pattern_carbapenem_r", texts(vc(feed=[feed_row("P0003", "01/09/26", "Sputum", "Pseudomonas aeruginosa", "carbapenem R")]))
   == ["425 Charlie Tester Three | Respiratory, carbapenem R | collected 01/09/26 | seen in the Feed"])
ok("v1_feed_empty_organisms_not_positive", n(vc(feed=[feed_row("P0003", "01/09/26", "Blood", "")])) == 0)
CRE = reg1("05/09/26 Rectal screen", "Positive", "Klebsiella pneumoniae (CRE)")
# round 5: screen sites must match; only a plain "Screen" (no site) matches any site
ok("v1_screen_sites_apart", n(vc(reg=CRE, cultures=daily("2026-09-06", block(
    "Alpha Tester One", "100001", ["- [SCREEN +] *Axilla screen* (SID _900111_, coll. _05/09_): *_K. pneumoniae_ (CRE)*"],
    "06/09/2026")))) == 1 and n(vc(reg=CRE, arch=archive([arch_row("900111", "Alpha Tester One", "100001", "Nasal screen", "05/09", "MRSA")]))) == 1
   and n(vc(reg=CRE, arch=archive([arch_row("900111", "Alpha Tester One", "100001", "MDRO screen", "05/09")]))) == 1   # round 6
   and n(vc(reg=CRE, digest="Culture Digest 06/09/2026\n\nRESULTS BY PATIENT\nAlpha Tester One (MRN 100001)\n"
                            "- [SCREEN -] MDRO screen (coll. 05/09): negative\n")) == 0
   and n(vc(reg=CRE, arch=archive([arch_row("900111", "Alpha Tester One", "100001", "Perianal swab", "05/09")]))) == 0)
ok("v1_screen_not_matched_by_blood", n(vc(reg=CRE, arch=archive([arch_row("900111", "Alpha Tester One", "100001", "Blood", "05/09")]))) == 1)
ok("v1_patient_not_on_census_ignored", n(vc(reg=reg1("05/09/26 Blood cx", "Positive", "E. coli", key="Zulu Nobody | P0099 | 199999"),
                                            feed=[feed_row("P0099", "05/09/26", "Blood", "E. coli")])) == 0)
ok("v1_name_hyphen_folded", texts(vc(reg=reg1("06/09/26 Blood cx", "Positive", "Staphylococcus aureus", key="Bravo | P0002 | 100002")))
   == ["ICU4B Bravo Tester Two | Blood | collected 06/09/26 | seen in the Register"])
# round 3: organism descriptors are not negatives; LP is CSF; one culture, one line; the digest EMAIL form
for tag, cult, status, org in (("gram_negative_bacilli", "05/09/26 Blood cx", "Positive", "Gram-negative bacilli"),
                               ("gram_negative_rods_non_final", "05/09/26 Blood cx", "Non finalised", "Gram negative rods"),
                               ("lactose_negative", "05/09/26 Blood cx", "Non finalised", "Lactose-negative Gram-negative bacilli"),
                               ("cons", "05/09/26 Blood cx", "Positive", "Coagulase-negative Staphylococcus"),
                               ("carbapenemase_neg", "05/09/26 Blood cx", "Positive", "K. pneumoniae, carbapenemase neg")):
    ok("v1_vital_descriptor_" + tag, texts(vc(reg=reg1(cult, status, org))) ==
       ["708B Alpha Tester One | Blood | collected 05/09/26 | seen in the Register"], (org, vc(reg=reg1(cult, status, org))))
ok("v1_feed_gram_negative_blood", n(vc(feed=[feed_row("P0001", "05/09/26", "Blood", "Gram negative bacilli")])) == 1)
for tag, cult in (("lp", "05/09/26 LP"), ("lumbar_puncture", "05/09/26 Lumbar puncture"), ("spinal_fluid", "05/09/26 Spinal fluid cx")):
    ok("v1_csf_" + tag, texts(vc(reg=reg1(cult, "Positive", "Streptococcus pneumoniae"))) ==
       ["708B Alpha Tester One | CSF | collected 05/09/26 | seen in the Register"])
ok("v1_archive_lp_fluid_is_csf", n(vc(reg=reg1("05/09/26 CSF cx", "Positive", "Neisseria meningitidis"),
                                      arch=archive([arch_row("900101", "Alpha Tester One", "100001", "LP fluid", "05/09")]))) == 0)
ok("v1_vre_written_out", texts(vc(reg=reg1("05/09/26 Rectal swab", "Positive", "E. faecium vancomycin resistant"))) ==
   ["708B Alpha Tester One | Rectal screen, VRE | collected 05/09/26 | seen in the Register"])
ok("v1_carbapenem_resistant_written_out", texts(vc(reg=reg1("05/09/26 Urine", "Positive", "K. pneumoniae carbapenem-resistant"))) ==
   ["708B Alpha Tester One | Urine, carbapenem R | collected 05/09/26 | seen in the Register"])
one = vc(reg=reg1("05/09/26 Rectal screen", "Positive", "Klebsiella pneumoniae (CRE)"),
         feed=[feed_row("P0001", "06/09/26", "Rectal swab", "Klebsiella pneumoniae", "carbapenem R")])
ok("v1_one_culture_one_line", texts(one) == ["708B Alpha Tester One | Rectal screen, CRE | collected 05/09/26 | seen in the Register, the Feed"]
   and [x["key"] for x in one["lines"]] == [vital.vital_key("P0001", "Rectal screen", "2026-09-05")], one)
one = vc(reg=reg1("05/09/26 Blood cx", "Positive", "Klebsiella pneumoniae"),
         feed=[feed_row("P0001", "05/09/26", "Blood", "Klebsiella pneumoniae", "CRE")])
ok("v1_one_blood_one_line_strongest_reason", texts(one) == ["708B Alpha Tester One | Blood, CRE | collected 05/09/26 | seen in the Register, the Feed"]
   and [x["key"] for x in one["lines"]] == [K1], one)
ok("v1_two_cultures_apart_two_lines", n(vc(reg=reg_sheet([("Alpha | P0001 | 100001", "01/09/26 Blood cx", "Positive", "E. coli"),
                                                          ("", "05/09/26 Blood cx", "Positive", "E. coli")]))) == 2)
ok("v1_mrns_differ_name_does_not_match", n(vc(reg=A_REG, arch=archive([arch_row("900101", "Alpha Tester One", "999999", "Blood", "05/09")]))) == 1)
ok("v1_surname_only_does_not_match", n(vc(reg=A_REG, arch=archive([arch_row("900101", "Tester", "", "Blood", "05/09")]))) == 1)
# the Culture Digest EMAIL body (in/digest.txt): the real shape, invented data
EMAIL = ("Culture Digest 06/09/2026\nCulture Digest 06/09/2026\n3 patients · 2 POS · 1 PRELIM · 1 new finals\n\n"
         "DAILY REPORT\n5001 Delta Example Four (?): Urine: >100,000 col/ml, lac+\n\n"
         "RESULTS BY PATIENT\nAlpha Tester One (MRN 100001)\n"
         "- [POS] Blood, set I (central) (coll. 05/09, DR 5002) [TODAY]: Gram GNB. Final 06/09.\n"
         "  Klebsiella pneumoniae [VITAL: Mero S] | S: Amik\n"
         "- [NEG] Urine (coll. 04/09, DR 5003): no growth. Final 06/09.\n"
         "Bravo Tester Two (MRN not on file)\n- [SCREEN +] Rectal (coll. 05/09): K. pneumoniae (CRE)\n\n"
         "INCOMPLETE, NO UPDATE\n- Charlie: Blood (coll. 04/09)\n\n"
         "PENDING PER RECAP, NO RECORD YET\n- Alpha Tester One: CSF culture\n")
recs = vital.read_digest_email(EMAIL, CX.day("07/09", __import__("datetime").date(2026, 9, 7)))
ok("v1_email_digest_records", [(r["patient"], r["mrn"], r["kind"], r["collected"]) for r in recs] == [
    ("Delta Example Four", "", "Urine", None), ("Alpha Tester One", "100001", "Blood", "2026-09-05"),
    ("Alpha Tester One", "100001", "Urine", "2026-09-04"), ("Bravo Tester Two", "", "Rectal screen", "2026-09-05"),
    ("Charlie", "", "Blood", "2026-09-04")], recs)
ok("v1_email_digest_is_a_record", n(vc(reg=A_REG, digest=EMAIL)) == 0
   and n(vc(reg=reg1("05/09/26 Rectal screen", "Positive", "K. pneumoniae (CRE)", key="Bravo | P0002 | 100002"), digest=EMAIL)) == 0)
ok("v1_email_incomplete_unique_first_name", n(vc(reg=reg1("04/09/26 Blood cx", "Positive", "E. coli", key="Charlie | P0003 | 100003"),
                                                digest=EMAIL)) == 0)
ok("v1_email_pending_per_recap_not_a_record", n(vc(reg=reg1("05/09/26 CSF cx", "Positive", "E. coli"), digest=EMAIL)) == 1)
ok("v1_whatsapp_digest_without_title", n(vc(reg=A_REG, digest="Culture Digest 06/09/2026\n*Alpha Tester One* (MRN _100001_)\n"
                                                              "- [POS] *Blood* (coll. _05/09_, DR 1): GNB\n")) == 0)
# round 4: undated rows are dated by their file; kind-less records; Respiratory; siblings; Positive with "pending"
BLOOD = reg1("05/09/26 Blood cx", "Positive", "E. coli")
DR_NG = "*Daily Report %s*\n- 5001 *Alpha Tester One* (b. _1956_ | R708B): Blood: no growth\n"
ok("v1_r4_old_daily_report_row_does_not_mask", n(vc(reg=BLOOD, cultures=daily("2026-08-26", DR_NG % "26/08/2026"))) == 1)
ok("v1_r4_daily_report_row_dated_by_its_file", n(vc(reg=BLOOD, cultures=daily("2026-09-06", DR_NG % "06/09/2026"))) == 0)
EM_DR = "Culture Digest %s\n\nDAILY REPORT\n5001 Alpha Tester One: Blood: no growth\n"
ok("v1_r4_old_email_daily_report_does_not_mask", n(vc(reg=BLOOD, digest=EM_DR % "08/08/2026")) == 1)
ok("v1_r4_email_daily_report_dated_by_digest", n(vc(reg=BLOOD, digest=EM_DR % "06/09/2026")) == 0)
for spec in ("Throat swab", "Ear", "Semen", "Leg", "Vaginal swab", "Site not specified"):
    ok("v1_r4_kindless_record_never_holds_blood_%s" % spec.split()[0].lower(),
       n(vc(reg=BLOOD, arch=archive([arch_row("900101", "Alpha Tester One", "100001", spec, "05/09")]))) == 1)
CRE_U = reg1("05/09/26 Urine cx", "Positive", "K. pneumoniae (CRE)")
ok("v1_r4_kindless_undated_record_never_matches", n(vc(reg=CRE_U, arch=archive([arch_row("900101", "Alpha Tester One", "100001", "Semen", "")]))) == 1)
ok("v1_r5_kindless_dated_record_never_holds_a_kind", n(vc(reg=CRE_U, arch=archive([arch_row("900101", "Alpha Tester One", "100001", "Semen", "05/09")]))) == 1)
THROAT = reg1("05/09/26 Culture", "Positive", "K. pneumoniae (KPC)")   # a specimen that reads as no kind
ok("v1_r5_isolate_not_held_by_a_kinded_record", texts(vc(reg=THROAT, arch=archive([arch_row("900101", "Alpha Tester One", "100001", "Blood", "05/09")]))) ==
   ["708B Alpha Tester One | Isolate, KPC | collected 05/09/26 | seen in the Register"])
ok("v1_r5_isolate_held_by_a_kindless_dated_record", n(vc(reg=THROAT, arch=archive([arch_row("900101", "Alpha Tester One", "100001", "Specimen", "05/09")]))) == 0
   and n(vc(reg=THROAT, arch=archive([arch_row("900101", "Alpha Tester One", "100001", "Specimen", "")]))) == 1
   and n(vc(reg=THROAT, arch=archive([arch_row("900101", "Alpha Tester One", "100001", "Vaginal swab", "05/09")]))) == 1)
ok("v1_r5_throat_is_a_kind", texts(vc(reg=reg1("05/09/26 Throat swab", "Positive", "K. pneumoniae (KPC)"),
                                      arch=archive([arch_row("900101", "Alpha Tester One", "100001", "Vaginal", "05/09")]))) ==
   ["708B Alpha Tester One | Throat, KPC | collected 05/09/26 | seen in the Register"])
def arch_signoff(coll, signoff, first=""):
    r = arch_row("900101", "Alpha Tester One", "100001", "Blood", coll)
    r[13], r[15] = signoff, first
    return archive([r])
ok("v1_r5_undated_archive_row_holds_nothing", n(vc(reg=BLOOD, arch=arch_signoff("", ""))) == 1
   and n(vc(reg=BLOOD, arch=arch_signoff("date not visible", ""))) == 1)
ok("v1_r5_undated_archive_row_dated_by_signoff", n(vc(reg=BLOOD, arch=arch_signoff("", "07/09"))) == 0
   and n(vc(reg=BLOOD, arch=arch_signoff("", "", "06/09"))) == 0 and n(vc(reg=BLOOD, arch=arch_signoff("", "20/08"))) == 1)
EM_DR2 = "%s\n\nDAILY REPORT\n5001 Alpha Tester One: Blood: no growth\n"
ok("v1_r5_report_row_never_holds_a_later_culture", n(vc(reg=reg1("07/09/26 Blood cx", "Positive", "E. coli"),
                                                     cultures=daily("2026-09-06", DR_NG % "06/09/2026"))) == 1)
ok("v1_r5_digest_two_digit_year", n(vc(reg=BLOOD, digest=EM_DR2 % "Culture Digest 06/09/26")) == 0
   and n(vc(reg=BLOOD, digest=EM_DR2 % "Culture Digest 06/08/26")) == 1)
ok("v1_r5_digest_without_date_is_today", n(vc(reg=BLOOD, digest=EM_DR2 % "Culture Digest")) == 0
   and n(vc(reg=reg1("20/08/26 Blood cx", "Positive", "E. coli"), today="2026-08-30", digest=EM_DR2 % "Culture Digest")) == 1)
ok("v1_r4_kinds", [vital.kind_of(x) for x in ("Respiratory", "Respiratory secretions", "Mycology", "Fungal culture", "Site not specified",
                                              "Thoracentesis fluid", "Knee aspirate", "Arthrocentesis", "Paracentesis", "Ventricular fluid",
                                              "Ascitic drain fluid")] ==
   ["Respiratory", "Respiratory", "Mycology", "Mycology", "", "Pleural fluid", "Joint fluid", "Joint fluid", "Peritoneal fluid", "CSF",
    "Peritoneal fluid"])
ok("v1_r4_respiratory_record_does_not_hold_blood", n(vc(reg=BLOOD, arch=archive([arch_row("900101", "Alpha Tester One", "100001", "Respiratory", "05/09")]))) == 1)
TWINS = {"patients": [{"pid": "P0011", "room": "N1", "name": "Baby (Maya) Tester Blorrick", "mrn": ""},
                      {"pid": "P0012", "room": "N2", "name": "Baby (Lina) Tester Blorrick", "mrn": ""},
                      {"pid": "P0013", "room": "301", "name": "Zorvex Hassan Vantripe", "mrn": ""},
                      {"pid": "P0014", "room": "302", "name": "Mohamad Tester Xendalo", "mrn": "0100014"},
                      {"pid": "P0015", "room": "303", "name": "Rami Tester Quillanor", "mrn": ""},
                      {"pid": "P0016", "room": "304", "name": "Rami Quillanor", "mrn": ""}]}
def tw(pid, rec_name, rec_mrn=""):
    return n(vc(census=TWINS, reg=reg1("05/09/26 Blood cx", "Positive", "E. coli", key="x | %s | " % pid),
                arch=archive([arch_row("900101", rec_name, rec_mrn, "Blood", "05/09")])))
ok("v1_r4_twin_record_does_not_mask_sibling", tw("P0011", "Baby (Lina) Tester Blorrick") == 1 and tw("P0011", "Baby (Maya) Tester Blorrick") == 0)
ok("v1_r4_patronymic_sibling_does_not_mask", tw("P0013", "Fatima Hassan Vantripe") == 1 and tw("P0013", "Zorvex Vantripe") == 0)
ok("v1_r4_spelling_variant_and_mrn_zeros", tw("P0014", "Mohammed Xendalo") == 0 and tw("P0014", "Someone Else", "100014") == 0)
ok("v1_r4_two_plausible_patients_match_neither", tw("P0015", "Rami Quillanor") == 1 and tw("P0016", "Rami Quillanor") == 1)
ok("v1_r4_positive_pending_identification", n(vc(reg=reg1("05/09/26 Blood cx", "Positive", "Pending identification"))) == 1
   and n(vc(reg=reg1("05/09/26 Blood cx", "Positive", "no growth"))) == 0)
for tag, org, word in (("oxa181", "K. pneumoniae (OXA-181)", "OXA 181"), ("imp", "P. aeruginosa (IMP)", "IMP"),
                       ("vana", "E. faecium VanA", "VRE")):
    ok("v1_r4_resistance_" + tag, texts(vc(reg=reg1("05/09/26 Urine cx", "Positive", org))) ==
       ["708B Alpha Tester One | Urine, %s | collected 05/09/26 | seen in the Register" % word])
# round 6: a culture on a recent Culture Digest is never questioned; several sites; report dates; plain screens
def dig(lines, hdr="Culture Digest 07/09/2026"):
    return "%s\n\nRESULTS BY PATIENT\nAlpha Tester One (MRN 100001)\n%s\n" % (hdr, "\n".join(lines))
for tag, cult, org, line in (("throat_nose", "05/09/26 Throat swab", "K. pneumoniae (KPC)", "- [SCREEN +] Throat/nose (coll. 05/09): KPC"),
                             ("groin_axilla", "05/09/26 Groin swab", "K. pneumoniae (CRE)", "- [SCREEN +] Axilla/inguinal (coll. 05/09): CRE"),
                             ("inguinal", "05/09/26 Inguinal screen", "K. pneumoniae (CRE)", "- [SCREEN +] Axilla/inguinal (coll. 05/09): CRE"),
                             ("nose_rectal", "05/09/26 Nose + rectal screens", "K. pneumoniae (CRE)", "- [SCREEN +] Nose (coll. 05/09): CRE"),
                             ("nose_axilla", "05/09/26 Nose + axilla screens", "E. faecium (VRE)", "- [SCREEN +] Axilla (coll. 05/09): VRE"),
                             ("bile_gallbladder", "05/09/26 Bile", "K. pneumoniae (CRE)", "- [POS] Gallbladder fluid (coll. 05/09): CRE"),
                             ("cholecystostomy", "05/09/26 Cholecystostomy drain fluid cx", "E. coli (CRE)", "- [POS] Gallbladder fluid (coll. 05/09): CRE"),
                             ("isolate_vs_rectal", "05/09/26 Culture", "K. pneumoniae (CRE)", "- [SCREEN +] Rectal (coll. 05/09): CRE"),
                             ("blood_site_not_specified", "05/09/26 Blood cx", "E. coli", "- [POS] Site not specified (coll. 05/09): E. coli"),
                             ("blood_b_c", "05/09/26 Blood cx", "E. coli", "- [POS] B/C (coll. 05/09): E. coli"),
                             ("blood_peripheral_set", "05/09/26 Blood cx", "E. coli", "- [POS] Peripheral set I (coll. 05/09): E. coli")):
    ok("v1_r6_digest_holds_" + tag, n(vc(reg=reg1(cult, "Positive", org), digest=dig([line]))) == 0, (cult, line))
ok("v1_r6_kinds_sets", vital.kinds_of("Throat/nose") == {"Throat", "Nasal screen"} and vital.kinds_of("Axilla/inguinal") ==
   {"Axillary screen", "Groin screen"} and vital.kinds_of("Throat swab") == {"Throat"} and vital.kinds_of("MDRO screen") == {"Screen"}
   and vital.kinds_of("Axillary abscess pus") == {"Wound"} and vital.kinds_of("Diabetic foot cx") == {"Wound"}
   and vital.kinds_of("Sacral pressure ulcer") == {"Wound"})
ok("v1_r6_wound_site_words_isolate_held_by_wound_record_only_on_digest",
   n(vc(reg=reg1("05/09/26 Heel", "Positive", "P. aeruginosa (CRPA)"), arch=archive([arch_row("900101", "Alpha Tester One", "100001", "Heel wound", "05/09")]))) == 0)
ok("v1_r6_signoff_dated_row_never_holds_later", n(vc(reg=reg1("07/09/26 Blood cx", "Positive", "K. pneumoniae (KPC)"), arch=arch_signoff("", "06/09"))) == 1)
ok("v1_r6_archive_plain_screen_holds_only_plain", n(vc(reg=reg1("07/09/26 Rectal screen", "Positive", "K. pneumoniae (CRE)"),
                                                       arch=archive([arch_row("900101", "Alpha Tester One", "100001", "MRSA screen", "07/09")]))) == 1)
ok("v1_r6_digest_report_row_before_collection", n(vc(reg=reg1("06/09/26 Blood cx", "Positive", "E. coli"),
   digest="Culture Digest 05/09/26\n\nDAILY REPORT\n5001 Alpha Tester One: Blood: GNB\n")) == 1)
# round 7: archive and daily-file records hold a sterile site culture only by naming that site, a multi-site screen
# only by naming every site; a digest site word the table lacks is its own kind, only "unspecified" holds any
for tag, cult, org, rec in (("blood_cvc_vs_cvc_tip", "05/09/26 Blood culture CVC", "Staphylococcus aureus", "CVC tip"),
                            ("blood_catheter_vs_tip", "05/09/26 Blood culture (catheter)", "Staphylococcus aureus", "Catheter tip"),
                            ("blood_from_catheter_vs_urine", "05/09/26 Blood from catheter", "Escherichia coli", "Urine (catheter)"),
                            ("blood_and_urine_vs_urine", "05/09/26 Blood & urine cultures", "Escherichia coli", "Urine"),
                            ("bone_joint_vs_bone", "05/09/26 Bone and joint aspirate", "Staphylococcus aureus", "Bone tissue"),
                            ("peritoneal_vs_bile", "05/09/26 Peritoneal fluid cholecystectomy", "Escherichia coli", "Bile"),
                            ("nose_rectal_vs_nasal", "05/09/26 Nose + rectal screen", "K. pneumoniae (CRE)", "Nasal swab")):
    ok("v1_r7_archive_does_not_hold_" + tag,
       n(vc(reg=reg1(cult, "Positive", org), arch=archive([arch_row("900101", "Alpha Tester One", "100001", rec, "05/09")]))) == 1, (cult, rec))
    ok("v1_r7_daily_file_does_not_hold_" + tag, n(vc(reg=reg1(cult, "Positive", org), cultures=daily("2026-09-06", block(
        "Alpha Tester One", "100001", ["- [POS] *%s* (SID _900101_, coll. _05/09_): x" % rec], "06/09/2026")))) == 1, (cult, rec))
    # round 10: a digest record holds a sterile site culture only by its own sterile kind (the screen case still holds)
    ok("v1_r7_digest_" + tag, n(vc(reg=reg1(cult, "Positive", org), digest=dig(["- [POS] %s (coll. 05/09): x" % rec])))
       == (0 if tag == "nose_rectal_vs_nasal" else 1), (cult, rec))
ok("v1_r7_feed_blood_cvc_vs_cvc_tip", n(vc(feed=[feed_row("P0001", "05/09/26", "Blood culture CVC", "Staphylococcus aureus")],
                                         arch=archive([arch_row("900101", "Alpha Tester One", "100001", "CVC tip", "05/09")]))) == 1)
ok("v1_r7_archive_with_the_sterile_site_holds", n(vc(reg=reg1("05/09/26 Blood culture CVC", "Positive", "S. aureus"),
                                                   arch=archive([arch_row("900101", "Alpha Tester One", "100001", "Blood (CVC)", "05/09")]))) == 0
   and n(vc(reg=reg1("05/09/26 Nose + rectal screen", "Positive", "K. pneumoniae (CRE)"),
            arch=archive([arch_row("900101", "Alpha Tester One", "100001", "Nose and rectal screens", "05/09")]))) == 0)
for tag, site in (("left_leg", "Left leg"), ("coccyx", "Coccyx"), ("kt", "KT (?)")):
    ok("v1_r7_digest_named_site_does_not_hold_blood_" + tag, n(vc(feed=[feed_row("P0001", "05/09/26", "Blood", "Staphylococcus aureus")],
                                                                 digest=dig(["- [POS] %s (coll. 05/09): x" % site]))) == 1, site)
    ok("v1_r7_digest_named_site_does_not_hold_rectal_" + tag, n(vc(reg=reg1("05/09/26 Rectal screen", "Positive", "K. pneumoniae (CRE)"),
                                                                  digest=dig(["- [POS] %s (coll. 05/09): x" % site]))) == 1, site)
for tag, site in (("site_not_specified", "Site not specified"), ("unspecified_site", "Unspecified site"), ("not_legible", "sample not legible")):
    ok("v1_r7_digest_unspecified_holds_" + tag, n(vc(reg=BLOOD, digest=dig(["- [POS] %s (coll. 05/09): x" % site]))) == 0, site)
ok("v1_r7_record_kinds", vital.record_kinds("Coccyx") == {"Wound", "Site:coccyx"} and vital.record_kinds("Left leg") == {"Wound", "Site:leg"}
   and vital.record_kinds("KT (?)") == {"Catheter tip"} and vital.record_kinds("Popliteal") == {"Site:popliteal"}
   and vital.record_kinds("Site not specified") == set() and vital.record_kinds("sample not legible") == set()
   and vital.kinds_of("VP shunt tip") == {"Catheter tip"} and vital.kinds_of("VP shunt fluid") >= {"CSF"}
   and vital.kinds_of("Knee aspirate") >= {"Joint fluid"} and "Blood" not in vital.kinds_of("Blood pressure cuff swab"))
# round 8: sterile site synonyms on both sides; a digest site word the table lacks holds sterile cultures (not
# screens); unspecified liquid labels; screen sites covered by the patient's records together; "set N" only alone
for seen_spec, rec_spec, kind in (("Pleural fluid", "Chest tube fluid", "Pleural fluid"), ("Pleural fluid", "Empyema fluid", "Pleural fluid"),
                                  ("Empyema fluid", "Pleural fluid", "Pleural fluid"), ("Peritoneal fluid", "PD fluid", "Peritoneal fluid"),
                                  ("PD fluid", "Peritoneal fluid", "Peritoneal fluid"), ("Ascitic fluid", "Peritoneal dialysate", "Peritoneal fluid"),
                                  ("CSF", "Cerebrospinal fluid", "CSF"), ("Cerebrospinal fluid", "CSF", "CSF"),
                                  ("Blood cx", "Aerobic bottle", "Blood"), ("Blood cx", "Paediatric bottle", "Blood")):
    tag = (seen_spec + "_vs_" + rec_spec).lower().replace(" ", "_")
    ok("v1_r8_seen_vital_" + tag, texts(vc(reg=reg1("05/09/26 " + seen_spec, "Positive", "Klebsiella pneumoniae"))) ==
       ["708B Alpha Tester One | %s | collected 05/09/26 | seen in the Register" % kind], seen_spec)
    ok("v1_r8_archive_holds_" + tag, n(vc(reg=reg1("05/09/26 " + seen_spec, "Positive", "Klebsiella pneumoniae"),
                                          arch=archive([arch_row("900101", "Alpha Tester One", "100001", rec_spec, "05/09")]))) == 0, rec_spec)
    ok("v1_r8_digest_holds_" + tag, n(vc(reg=reg1("05/09/26 " + seen_spec, "Positive", "Klebsiella pneumoniae"),
                                         digest=dig(["- [POS] %s (coll. 05/09/2026): GNB" % rec_spec]))) == 0, rec_spec)
    ok("v1_r8_daily_holds_" + tag, n(vc(reg=reg1("05/09/26 " + seen_spec, "Positive", "Klebsiella pneumoniae"), cultures=daily("2026-09-06", block(
        "Alpha Tester One", "100001", ["- [PRELIM] *%s* (SID _900101_, coll. _05/09_): GNB" % rec_spec], "06/09/2026")))) == 0, rec_spec)
ok("v1_r10_digest_unknown_word_holds_nothing_sterile",   # round 10: an unknown digest site word is a named kind
   n(vc(feed=[feed_row("P0001", "05/09/26", "Blood", "Staphylococcus aureus")], digest=dig(["- [POS] Popliteal (coll. 05/09): x"]))) == 1
   and n(vc(reg=reg1("05/09/26 Rectal screen", "Positive", "K. pneumoniae (CRE)"), digest=dig(["- [POS] Popliteal (coll. 05/09): x"]))) == 1)
ok("v1_r8_liquid_type_not_written_is_unspecified", vital.record_kinds("Liquid (type not written; label LIQ)") == set()
   and n(vc(reg=reg1("05/09/26 Rectal screen", "Positive", "K. pneumoniae (CRE)"),
            digest=dig(["- [POS] Liquid (type not written; label LIQ) (coll. 05/09): x"]))) == 0)
ok("v1_r8_screen_sites_from_several_archive_rows", n(vc(reg=reg1("05/09/26 Rectal and nasal screen", "Positive", "K. pneumoniae (KPC)"),
   arch=archive([arch_row("900101", "Alpha Tester One", "100001", "Rectal screen", "05/09"),
                 arch_row("900102", "Alpha Tester One", "100001", "Nasal screen", "05/09")]))) == 0
   and n(vc(reg=reg1("05/09/26 Rectal and nasal screen", "Positive", "K. pneumoniae (KPC)"),
            arch=archive([arch_row("900101", "Alpha Tester One", "100001", "Rectal screen", "05/09")]))) == 1)
ok("v1_r8_label_annotation_is_not_the_site", vital.kinds_of("Axilla/inguinal (label: pus swab)") == {"Axillary screen", "Groin screen"}
   and n(vc(reg=reg1("05/09/26 Rectal & axilla/inguinal screens", "Positive", "ESBL; CRE (NDM)"),
            arch=archive([arch_row("900101", "Alpha Tester One", "100001", "Rectal", "05/09"),
                          arch_row("900102", "Alpha Tester One", "100001", "Axilla/inguinal (label: pus swab)", "05/09")]))) == 0)
ok("v1_r8_set_n_is_blood_only_alone", vital.kinds_of("Drain fluid cx (set 1)") == {"Fluid"} and vital.kinds_of("Set 1") == {"Blood"}
   and vital.kinds_of("Aerobic bottle") == {"Blood"} and vital.kinds_of("Wound anaerobic culture") == {"Wound"}
   and n(vc(reg=reg1("05/09/26 Drain fluid cx (set 1)", "Positive", "Escherichia coli"))) == 0)
ok("v1_r8_digest_unknown_sites_counted", vc(reg=A_REG, digest=dig(["- [POS] Popliteal (coll. 05/09): x"]))["records"]["digest sites unknown"] == 1)
# round 9: label notes in any written form; digest records keep their screen sites; a digest drain fluid holds
# sterile fluid cultures; bottle and set words
for tag, cult, org, line in (("label_semicolon", "05/09/26 Rectal screen", "K. pneumoniae (CRE)",
                              "- [SCREEN +] Rectal, set (b) (second notebook page; label: pus swab) (coll. 05/09): CRE"),
                             ("labelled_paren", "05/09/26 Rectal screen", "K. pneumoniae (CRE)",
                              "- [SCREEN +] Rectal, Throat/Nose and Axilla/Inguinal (labelled Pus Swab) (coll. 05/09): CRE"),
                             ("label_quoted", "05/09/26 Groin swab", "E. faecium (VRE)",
                              '- [SCREEN +] Axilla/inguinal, label "Pus Swab" (coll. 05/09): VRE'),
                             ("labelled_comma", "05/09/26 Rectal screen", "K. pneumoniae (CRE)",
                              "- [SCREEN +] Screening swab, labelled Pus Swab (coll. 05/09): CRE"),
                             ("pus_swab_axillary", "05/09/26 Axillary screen", "K. pneumoniae (CRE)",
                              "- [SCREEN +] Pus swab, axillary (coll. 05/09): CRE")):
    ok("v1_r9_digest_holds_" + tag, n(vc(reg=reg1(cult, "Positive", org), digest=dig([line]))) == 0, line)
ok("v1_r9_label_note_forms", vital.kinds_of("Rectal, set (b) (second notebook page; label: pus swab)") == {"Rectal screen"}
   and vital.kinds_of("Axilla/inguinal, label \"Pus Swab\"") == {"Axillary screen", "Groin screen"}
   and vital.kinds_of("Screening swab, labelled Pus Swab") == {"Screen"}
   and vital.record_kinds("Pus swab, axillary", digest=True) >= {"Wound", "Axillary screen"}
   and vital.record_kinds("Pus swab, axillary") & {"Axillary screen"} == set())
FLUIDS = ("Chest drain fluid", "Empyema", "Chest tube fluid", "PD effluent", "Pleural fluid", "Peritoneal fluid", "Ascitic fluid", "Knee aspirate")
for seen_f in FLUIDS:
    tag = seen_f.lower().replace(" ", "_")
    ok("v1_r9_digest_drain_fluid_holds_" + tag, n(vc(reg=reg1("05/09/26 " + seen_f, "Positive", "Klebsiella pneumoniae"),
                                                   digest=dig(["- [POS] Drain fluid (coll. 05/09): GNB"]))) == 0, seen_f)
ok("v1_r9_digest_fluid_synonyms_both_ways", all(n(vc(reg=reg1("05/09/26 " + a_, "Positive", "Klebsiella pneumoniae"),
                                                   digest=dig(["- [POS] %s (coll. 05/09): GNB" % b_]))) == 0
                                             for a_, b_ in (("Empyema", "Chest tube fluid"), ("Chest tube fluid", "Empyema"),
                                                            ("PD effluent", "Ascitic fluid"), ("Ascitic fluid", "PD effluent"),
                                                            ("Pleural fluid", "Empyema"), ("Peritoneal fluid", "PD effluent"))))
ok("v1_r9_digest_drain_fluid_does_not_hold_blood_or_csf",
   n(vc(reg=reg1("05/09/26 Blood cx", "Positive", "E. coli"), digest=dig(["- [POS] Drain fluid (coll. 05/09): GNB"]))) == 1
   and n(vc(reg=reg1("05/09/26 CSF cx", "Positive", "E. coli"), digest=dig(["- [POS] Drain fluid (coll. 05/09): GNB"]))) == 1)
ok("v1_r9_archive_drain_fluid_does_not_hold_pleural",
   n(vc(reg=reg1("05/09/26 Pleural fluid", "Positive", "K. pneumoniae"), arch=archive([arch_row("900101", "Alpha Tester One", "100001", "Drain fluid", "05/09")]))) == 1)
ok("v1_r9_bottles_and_sets", vital.kinds_of("Ascitic fluid (aerobic bottle)") == {"Peritoneal fluid"}
   and vital.kinds_of("Pus in aerobic bottle") == {"Wound"} and vital.kinds_of("Paediatric bottle") == {"Blood"}
   and vital.kinds_of("Set 1 (L arm)") == {"Blood"} and vital.kinds_of("Peripheral set, hand") == {"Blood"})
# round 10: "site not on label" beats a named word; a generic fluid naming its site is that site
for tag, seen_c, org, line in (("mycology_csf", "05/09/26 CSF", "Cryptococcus neoformans", "- [POS] Mycology, site not on label (coll. 05/09, DR 1): yeast"),
                               ("mycology_blood", "05/09/26 Blood", "Candida albicans", "- [POS] Mycology, site not on label (coll. 05/09, DR 1): Sab +, yeast"),
                               ("urine_site_not_on_label", "05/09/26 Blood", "Staphylococcus aureus", "- [POS] Urine, specimen site not on label (coll. 05/09, DR 1): GPC")):
    ok("v1_r10_site_unknown_statement_holds_" + tag, n(vc(reg=reg1(seen_c, "Positive", org), digest=dig([line]))) == 0, line)
ok("v1_r10_mycology_alone_is_a_named_kind", n(vc(reg=reg1("05/09/26 Blood", "Positive", "Candida albicans"),
                                               digest=dig(["- [POS] Mycology (coll. 05/09, DR 1): yeast"]))) == 1)
for tag, seen_c, line in (("breast_pleural", "05/09/26 Pleural fluid", "- [POS] Fluid (breast) (coll. 05/09, DR 1): GPC"),
                          ("breast_synovial", "05/09/26 Synovial fluid cx", "- [POS] Fluid (breast) (coll. 05/09, DR 1): GPC"),
                          ("seroma_pleural", "05/09/26 Pleural fluid", "- [POS] Fluid (seroma) (coll. 05/09, DR 1): GPC"),
                          ("wound_fluid_pleural", "05/09/26 Pleural fluid", "- [POS] Wound fluid (coll. 05/09, DR 1): GPC")):
    ok("v1_r10_named_fluid_does_not_hold_" + tag, n(vc(reg=reg1(seen_c, "Positive", "Staphylococcus aureus"), digest=dig([line]))) == 1, line)
ok("v1_r10_drain_fluid_still_holds_pleural", n(vc(reg=reg1("05/09/26 Pleural fluid", "Positive", "Staphylococcus aureus"),
                                                digest=dig(["- [POS] Drain fluid (coll. 05/09, DR 1): GPC"]))) == 0)
ok("v1_r10_record_kinds", vital.record_kinds("Fluid (breast)", True) == {"Site:breast"} and vital.record_kinds("Drain fluid", True) == {"Fluid"}
   and vital.record_kinds("Mycology, site not on label", True) == set() and vital.record_kinds("Mycology", True) == {"Mycology"})
ok("v1_r10_digest_sterile_only_by_its_own_kind",   # round 11: one line per sterile culture of the row
   texts(vc(reg=reg1("05/09/26 Blood cx, Urine cx & CSF cx", "Positive", "E. coli"), digest=dig(["- [POS] CSF (coll. 05/09): x"]))) ==
   ["708B Alpha Tester One | Blood | collected 05/09/26 | seen in the Register"]
   and texts(vc(reg=reg1("05/09/26 Blood cx, Urine cx & CSF cx", "Positive", "E. coli"), digest=dig(["- [POS] Blood (coll. 05/09): x"]))) ==
   ["708B Alpha Tester One | CSF | collected 05/09/26 | seen in the Register"]
   and n(vc(reg=reg1("05/09/26 Blood cx, Urine cx & CSF cx", "Positive", "E. coli"),
            digest=dig(["- [POS] Blood (coll. 05/09): x", "- [POS] CSF (coll. 05/09): x"]))) == 0)
# round 11: a specimen in a blood culture bottle is that specimen; a line named without a tip is blood; a generic fluid
# naming a body region is that sterile fluid; pus of a sterile site is held by a plain pus or wound record; one line
# per sterile culture of a row, and per culture of a carbapenem resistant row
for tag, seen_c, line in (("pleural_in_bottles", "Pleural fluid in BCx bottles", "Pleural fluid"),
                          ("ascitic_in_bottles", "Ascitic fluid in blood culture bottles", "Ascitic fluid"),
                          ("ascitic_paren_bottles", "Ascitic fluid (BCx bottles)", "Peritoneal fluid"),
                          ("synovial_in_bottle", "Synovial fluid in blood culture bottle", "Knee aspirate"),
                          ("bcx_central", "BCx (central)", "Central line"), ("bcx_cvc", "BCx (central)", "CVC"),
                          ("bcx_port", "BCx (port)", "Port-a-cath"), ("bcx_aline", "BCx (A-line)", "Arterial line"),
                          ("pleural_chest", "Pleural fluid", "Fluid (chest)"), ("pleural_thoracic", "Pleural fluid", "Fluid (thoracic)"),
                          ("pleural_left_side", "Pleural fluid", "Fluid (left side)"), ("pleural_bottle", "Pleural fluid", "Fluid (bottle)"),
                          ("pleural_aerobic", "Pleural fluid", "Fluid (aerobic)"), ("pleural_in_bcx", "Pleural fluid", "Fluid (in blood culture bottle)"),
                          ("peritoneal_abdominal", "Peritoneal fluid", "Fluid (abdominal)"), ("peritoneal_abdominal_fluid", "Peritoneal fluid", "Abdominal fluid"),
                          ("peritoneal_abdominal_drain", "Peritoneal fluid", "Abdominal drain fluid"), ("peritoneal_pelvic", "Peritoneal fluid", "Fluid (pelvic)"),
                          ("joint_knee", "Joint fluid", "Fluid (left knee)"), ("peritoneal_pus", "Intra-op peritoneal pus cx", "Pus swab")):
    ok("v1_r11_digest_holds_" + tag, n(vc(reg=reg1("05/09/26 " + seen_c, "Positive", "Staphylococcus aureus"),
                                          digest=dig(["- [POS] %s (coll. 05/09, DR 1): GPC" % line]))) == 0, (seen_c, line))
ok("v1_r11_pus_in_bcx_bottle_is_pus", vital.kinds_of("Pus in BCx bottle (08/10)") == {"Wound"}
   and n(vc(reg=reg1("05/09/26 Pus in BCx bottle (08/10)", "Positive", "K. pneumoniae (KPC)"), digest=dig(["- [POS] Pus (coll. 05/09): x"]))) == 0)
ok("v1_r11_wound_of_a_named_site_does_not_hold_sterile_pus",
   n(vc(reg=reg1("05/09/26 Intra-op peritoneal pus cx", "Positive", "E. coli"), digest=dig(["- [POS] Wound (left knee) (coll. 05/09): x"]))) == 1)
for tag, seen_c, line in (("bcx_urine", "Blood cx + Urine cx", "Urine"), ("cvc_tip", "Blood culture CVC", "CVC tip"),
                          ("bare_bottle", "BCx", "Bottle"), ("shunt_tip", "Shunt", "Shunt tip"), ("pleural_breast", "Pleural fluid", "Fluid (breast)")):
    ok("v1_r11_digest_does_not_hold_" + tag, n(vc(reg=reg1("05/09/26 " + seen_c, "Positive", "Staphylococcus aureus"),
                                                  digest=dig(["- [POS] %s (coll. 05/09, DR 1): GPC" % line]))) == 1, (seen_c, line))
ok("v1_r11_drain_culture_held_by_named_digest_fluid", n(vc(reg=reg1("05/09/26 Drain fluid", "Positive", "K. pneumoniae (KPC)"),
                                                         digest=dig(["- [POS] Fluid (breast) (coll. 05/09): x"]))) == 0)
cr_multi = vc(reg=reg1("05/09/26 Blood cx (x2), Urine cx & Nasal/rectal screens", "Positive", "K. pneumoniae (KPC)"))
ok("v1_r11_cr_multi_culture_row_one_line_per_culture", sorted(x["text"].split(" | ")[1] for x in cr_multi["lines"]) ==
   ["Blood, KPC", "Rectal screen, KPC", "Urine, KPC"], cr_multi)
ok("v1_r11_cr_multi_culture_held_per_culture", texts(vc(reg=reg1("05/09/26 Blood cx (x2), Urine cx & Nasal/rectal screens", "Positive",
                                                                "K. pneumoniae (KPC)"),
                                                       digest=dig(["- [SCREEN +] Rectal (coll. 05/09): KPC", "- [POS] Urine (coll. 05/09): x"]))) ==
   ["708B Alpha Tester One | Blood, KPC | collected 05/09/26 | seen in the Register"])
ok("v1_r11_digest_plain_screen_holds_throat", n(vc(reg=reg1("05/09/26 Throat swab", "Positive", "K. pneumoniae (KPC)"),
                                                  digest=dig(["- [SCREEN +] Carbapenem-resistance screen (coll. 05/09): KPC"]))) == 0
   and n(vc(reg=reg1("05/09/26 MRSA Screen", "Positive", "K. pneumoniae (KPC)"), digest=dig(["- [POS] Throat swab (coll. 05/09): x"]))) == 1)
ok("v1_no_archive_not_checked", not vital.vital_cultures(TODAY, CENSUS, os.path.join(W, "missing.json"), reg=A_REG)["checked"])
_bad = os.path.join(W, "bad_arch.json")
J(_bad, {"values": [["not", "the", "header"], ["1", "2", "3"]]})
ok("v1_archive_without_header", not vital.vital_cultures(TODAY, CENSUS, _bad, reg=A_REG)["checked"])

# ======================================================================= V2 recon.py and the answers
R = os.path.join(W, "recon")
os.makedirs(R)
write(os.path.join(R, "items.txt"), "possibly gone: P0010 Juliet Example, not on the AS list since 06/09\nmerge P0013 into P0002\n"
      "[note] Neurology handoff: read from a markdown export\n")
J(os.path.join(R, "census.json"), CENSUS)
J(os.path.join(R, "reg.json"), reg_sheet([("Alpha Tester One | P0001 | 100001", "05/09/26 Blood cx", "Positive", "Klebsiella pneumoniae"),
                                          ("Bravo | P0002 | 100002", "06/09/26 BCx (set 1)", "Non finalised", "Gram-positive cocci"),
                                          ("", "05/09/26 Rectal screen", "Positive", "Klebsiella pneumoniae (CRE)"),
                                          ("Charlie | P0003 | 100003", "05/09/26 Blood cx", "Negative", "")]))
ARCH = archive([arch_row("900301", "Bravo Tester Two", "100002", "Rectal swab", "05/09", "K. pneumoniae (CRE)")], os.path.join(R, "cx_archive.json"))
KA, KB = vital.vital_key("P0001", "Blood", "2026-09-05"), vital.vital_key("P0002", "Blood", "2026-09-06")


def recon(tag, *extra, date=TODAY):
    out = os.path.join(R, "recon_%s.txt" % tag)
    rc, o = run(os.path.join(I, "recon.py"), "--date", date, "--out", out, "--census", os.path.join(R, "census.json"),
                "--items", os.path.join(R, "items.txt"), "--run-log", os.path.join(R, "run_log_%s.txt" % tag), *extra)
    return rc, o, (open(out, encoding="utf-8").read() if os.path.exists(out) else "")


rc0, o0, t0 = recon("none")
rc1, o1, t1 = recon("vital", "--archive", ARCH, "--reg-sheet", os.path.join(R, "reg.json"))
rc2, o2, t2 = recon("noarch", "--archive", os.path.join(R, "missing.json"))
_, _, t0r = recon("none_reg", "--reg-sheet", os.path.join(R, "reg.json"))
ok("v2_recon_ok", rc0 == rc1 == rc2 == 0 and "RECON OK" in o1, o1)
SEC = t1.split("VITAL CULTURES (", 1)[1].split("\n\n", 1)[0].split("\n") if "VITAL CULTURES (" in t1 else []
ok("v2_section_present", SEC and SEC[0] == "2)" and SEC[1] == vital.SECTION_NOTE and SEC[2:] == [
    "708B Alpha Tester One | Blood | collected 05/09/26 | seen in the Register [%s]" % KA,
    "ICU4B Bravo Tester Two | Blood | collected 06/09/26 | seen in the Register [%s]" % KB], t1)
ok("v2_section_after_settled", t1.index("SETTLED BY THE RUN") < t1.index("VITAL CULTURES (") < t1.index("CHECKED, IN AGREEMENT"), t1)
ok("v2_rest_identical", pinned_tree.recon_without_vital(t1) == t0r and t2 == t0, (t0r, t1))
ok("v2_recon_ok_counts_unchanged", [l for l in o0.splitlines() if l.startswith("RECON OK")] ==
   [l for l in o1.splitlines() if l.startswith("RECON OK")] and "VITAL CULTURES: 2 in the email (3 seen, 1 on record)" in o1, (o0, o1))
ok("v2_no_section_without_archive", "VITAL CULTURES" not in t0 and "VITAL CULTURES" not in t2
   and "VITAL CULTURES (email, Chris 13.12.2026): not checked, no Daily Cultures Archive read" in open(os.path.join(R, "run_log_noarch.txt")).read())
j0, j1 = J(os.path.join(R, "recon_none.json")), J(os.path.join(R, "recon_vital.json"))
ok("v2_need_unchanged", j0["need"] == j1["need"] and len(j1["need"]) == 2 and "vital" not in j0
   and [x["key"] for x in j1["vital"]["lines"]] == [KA, KB], (j0, j1))
rc, o = run(os.path.join(I, "checks_R.py"), "text", os.path.join(R, "recon_vital.txt"))
ok("v2_checks_R_clean", rc == 0 and "CHECKS R OK" in o and "—" not in t1, o)
ok("v2_run_log", "VITAL CULTURES (email, Chris 13.12.2026): 2 line(s) in the email; 3 vital culture(s) seen, 1 of them on record"
   in open(os.path.join(R, "run_log_vital.txt")).read() and "VITAL CULTURES records read: archive 1, digest 0, daily files 0"
   in open(os.path.join(R, "run_log_vital.txt")).read())
J(os.path.join(R, "reg_neg.json"), reg_sheet([("Charlie | P0003 | 100003", "05/09/26 Blood cx", "Negative", "")]))
rc3, o3, t3 = recon("empty", "--archive", ARCH, "--reg-sheet", os.path.join(R, "reg_neg.json"))
_, _, t3r = recon("empty_ref", "--reg-sheet", os.path.join(R, "reg_neg.json"))
ok("v2_section_absent_when_empty", rc3 == 0 and t3 == t3r and "VITAL CULTURES: 0 in the email" in o3, o3)
# recon_reply: prev keeps NEEDS YOU as it was and reads the vital lines; an answer to a v-key lands in Answered Items
p0, p1 = os.path.join(R, "prev0.json"), os.path.join(R, "prev1.json")
run(os.path.join(I, "recon_reply.py"), "prev", os.path.join(R, "recon_none.txt"), p0)
rc, o = run(os.path.join(I, "recon_reply.py"), "prev", os.path.join(R, "recon_vital.txt"), p1)
ok("v2_parse_prev_same_items_plus_vital", rc == 0 and J(p0)["need"] == J(p1)["need"] and len(J(p1)["need"]) == 2
   and [x["key"] for x in J(p1)["vital"]] == [KA, KB] and "vital" not in J(p0), (J(p0), J(p1)))
moved = t1.replace("\nSETTLED BY THE RUN", "\n" + "\n".join(["VITAL CULTURES (2)"] + SEC[1:]) + "\n\nSETTLED BY THE RUN", 1)
write(os.path.join(R, "recon_moved.txt"), moved)
run(os.path.join(I, "recon_reply.py"), "prev", os.path.join(R, "recon_moved.txt"), os.path.join(R, "prev2.json"))
ok("v2_parse_prev_section_ends_need", J(os.path.join(R, "prev2.json"))["need"] == J(p0)["need"], J(os.path.join(R, "prev2.json")))
lines_q = ["> " + l for l in t1.splitlines()]
iB = next(i for i, l in enumerate(lines_q) if l.endswith("[%s]" % KB))
lines_q.insert(iB + 1, "seen by the lab, on file under another name")   # an answer written under the quoted line
reply = ("2: same stay, merge them\n%s: on file in the archive\nv0123abcd: no such line\nvdeadbeef on file\n\n"
         "On Mon, 7 Sep 2026 at 07:10, X <user@example.invalid> wrote:\n%s\n" % (KA, "\n".join(lines_q)))
write(os.path.join(R, "reply.txt"), reply)
rc, o = run(os.path.join(I, "recon_reply.py"), os.path.join(R, "reply.txt"), p1, os.path.join(R, "reply_out"), "--date", "2026-09-08")
ans = J(os.path.join(R, "reply_out", "chris_answers.json")) if rc == 0 else {}
ok("v2_reply_answers_items_and_vital_lines", rc == 0 and [(x["n"], x["key"]) for x in ans.get("answers", [])] ==
   [(2, J(p1)["need"][1]["key"]), (KA, KA), (KB, KB)] and ans["unparsed"] == ["v0123abcd: no such line", "vdeadbeef on file"], (o, ans))
rows = J(os.path.join(R, "reply_out", "answered_rows.json")) if rc == 0 else []
# a v-token line under a quoted NEEDS YOU item, without a colon: the vital answer or unparsed, never the item's context
lq = ["> " + l for l in t1.splitlines()]
i2 = next(i for i, l in enumerate(lq) if l.startswith("> 2. "))
lq.insert(i2 + 1, "%s on file" % KA)
lq.insert(i2 + 2, "v1234abcd on file")
lq2 = lq[:]
iU = next(i for i, l in enumerate(lq2) if l.endswith("[%s]" % KB))
lq2[iU] = lq2[iU].replace(KB, "vfeedf00d")   # a quoted vital line whose key is not in yesterday's email
lq2.insert(iU + 1, "this one is on file too")
write(os.path.join(R, "reply_v.txt"), "On Mon, 7 Sep 2026 at 07:10, X <user@example.invalid> wrote:\n" + "\n".join(lq2) + "\n")
rc6, o6 = run(os.path.join(I, "recon_reply.py"), os.path.join(R, "reply_v.txt"), p1, os.path.join(R, "reply_v_out"), "--date", "2026-09-08")
av = J(os.path.join(R, "reply_v_out", "chris_answers.json")) if rc6 == 0 else {}
ok("v2_v_token_line_never_item_context", rc6 == 0 and [(x["n"], x["answer"]) for x in av.get("answers", [])] == [(KA, "on file")]
   and av["unparsed"] == ["v1234abcd on file", "vfeedf00d: this one is on file too"], (o6, av))
ok("v2_vital_answer_is_an_answered_row", [r_[0] for r_ in rows] == [J(p1)["need"][1]["key"], KA, KB]
   and rows[1][2].startswith("708B Alpha Tester One | Blood"), rows)
# the next day, with the answered rows as the Answered Items tab: both vital lines are gone
J(os.path.join(R, "answered_tab.json"), {"values": [["Key", "Date answered", "Item", "Chris answer", "Applied as", "Until"]] + rows})
rc5, o5, t5 = recon("next_day", "--archive", ARCH, "--reg-sheet", os.path.join(R, "reg.json"),
                    "--resolved", os.path.join(R, "answered_tab.json"), date="2026-09-08")
ok("v2_answered_vital_lines_gone_next_day", rc5 == 0 and "VITAL CULTURES" not in t5 and "VITAL CULTURES: 0 in the email" in o5, t5 + o5)


# ======================================================================= V3 run.py post on the stage
def stage_inputs(d):
    """An archive, and Feed Cultures rows: Alpha's blood of 05/09 (in the stage's daily file of 07/09: on record)
    and a positive blood culture of Bravo's on no record."""
    archive([arch_row("900401", "Charlie Tester Three", "100003", "Urine", "01/09", "E. coli")], os.path.join(d, "in", "cx_archive.json"))
    p = os.path.join(d, "in", "feed_before", "labcx.json")
    o = J(p)
    o["values"] = (o.get("values") or [FEED_HDR])[:1] + [feed_row("P0001", "05/09/26", "Blood I", "Klebsiella pneumoniae"),
                                                          feed_row("P0002", "06/09/26", "Blood", "Staphylococcus aureus")]
    J(p, o)


if STAGE:
    S = os.path.join(W, "stage")
    shutil.copytree(STAGE, S)
    stage_inputs(S)
    rc, o = run(os.path.join(I, "run.py"), "post", "--date", TODAY, "--work", S)
    rt = open(os.path.join(S, "out", "recon.txt"), encoding="utf-8").read()
    idx = open(os.path.join(S, "out", "post_ops", "INDEX.txt"), encoding="utf-8").read()
    names = sorted(os.listdir(os.path.join(S, "out", "post_ops")))
    ok("v3_post_ok", rc == 0 and "STAGE OK: post" in o and "checks_R recon: CHECKS R OK" in o, o[-1500:])
    ok("v3_section_in_recon", "\nVITAL CULTURES (1)\n" in rt and "ICU4B Bravo Tester Two | Blood | collected 06/09/26 | seen in the Feed [%s]"
       % vital.vital_key("P0002", "Blood", "2026-09-06") in rt and "Alpha Tester One | Blood" not in rt, rt)
    ok("v3_no_culture_alerts_drive_file", not any("culture_alerts" in x for x in names) and "Culture Alerts" not in idx
       and names[-2].endswith("_state_parts.json"), (names, idx))
else:
    print("SKIP v3 and d1: no stage dir given (run_e2e.sh passes it)")

# ======================================================================= D1 against the code before this change (pinned)
ref = pinned_tree.BEFORE_VITAL_CULTURES
MAIN = pinned_tree.extract(_REPO, ref, os.path.join(W, "main_tree"), paths=("idp/idp", "tools")) if STAGE else None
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
            res[who] = (rr.returncode, pinned_tree.without_short_points(pinned_tree.without_vital_cultures(outputs(d))),   # and the
                        rr.stdout + rr.stderr)   # later Short Points op (Chris 16.12.2026)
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
    res2 = post_all("arch", stage_inputs)
    noisy2, d2 = diff(res2)
    rb = open(os.path.join(W, "post_arch_branch", "out", "recon.txt"), encoding="utf-8").read()
    rm = open(os.path.join(W, "post_arch_main1", "out", "recon.txt"), encoding="utf-8").read()
    ok("d1_archive_recon_is_main_plus_section", "VITAL CULTURES (1)" in rb and pinned_tree.recon_without_vital(rb) == rm, (rm, rb))
    ok("d1_archive_post_identical_but_section", res2["main1"][0] == res2["branch"][0] == 0 and not d2, (d2, res2["branch"][2][-800:]))
elif STAGE:
    print(pinned_tree.skip_note(ref, "d1"))

if FAILED:
    print("VITAL CULTURES TESTS FAILED: %d check(s): %s" % (len(FAILED), ", ".join(FAILED)))
    sys.exit(1)
print("VITAL CULTURES TESTS OK")
