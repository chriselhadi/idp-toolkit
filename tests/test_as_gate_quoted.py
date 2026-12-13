#!/usr/bin/env python3
"""AS gate on a list that is only in the quoted part of a reply or forward (13.12.2026). Synthetic mails only: invented
names, numbers and addresses (example.invalid), built here at run time.

Usage: test_as_gate_quoted.py <toolkit idp/idp dir> <workdir>
Prints "CHECK <name> OK" per check; exit 1 on the first failure; "AS GATE QUOTED TESTS OK" at the end.

  Q1  the pharmacist's own list sent today (inline table, no quote): AS GATE OK; identical to yesterday's still passes
  Q2  a reply sent today ('Re: AS List <today>', 'kindly find below') whose table is only in the quoted original sent
      yesterday: list_date is yesterday, AS GATE WAIT (exit 3) 'list quoted from <yesterday>, not today'; also when the
      quoted list is identical to yesterday's
  Q3  a reply quoting a list sent today (Sent: today, Subject: AS List <today>): AS GATE OK
  Q4  a forward (Gmail style '---------- Forwarded message ---------', Date: ...) of today's list: AS GATE OK; of
      yesterday's: WAIT
  Q5  quoted Sent: today, quoted subject dated yesterday (a stale thread subject): OK, the subject noted; quoted Sent:
      yesterday, subject today: WAIT, both dates named
  Q6  quoted part with no Sent:/Date: and no dated subject: WAIT with 'no readable Sent:/Date: date'
  Q7  a reply with its own fresh table above a quoted stale one: the fresh table is used (source 'inline html'), OK
  Q8  year end: a reply on 01.01.2027 quoting 'Thursday, December 31, 2026 11:50 PM': WAIT; quoting 'Friday, January 1,
      2027' with subject 'AS List 01.01.2027': OK
  Q9  nested thread: the table sits under the inner (older) header block, the outer quoted header is today's: WAIT
  Q10 header_date reads Outlook, Gmail, day-first, RFC 2822 and unambiguous numeric dates; an ambiguous numeric date
      (05/12/2026) is unreadable (None)
  Q12 mixed clients and languages: a Gmail 'On <date> ... wrote:' quote of today passes, of yesterday WAITs; a Gmail
      quote of yesterday's table inside an Outlook quote sent today WAITs (outer subject undated or dated today); an
      Outlook header of yesterday inside a Gmail quote of today WAITs; French (De/Envoye/Objet) and German
      (Von/Gesendet/Betreff) inner headers, whose dates are not read, WAIT undated; a <blockquote> without a header of
      its own inside today's Outlook quote WAITs; a US-style numeric Sent: 12/13/2026 WAITs as unreadable
  Q11 an as_today.json written before this fix (quoted source, no 'quoted' key): WAIT, asks to re-run parse_as
"""
import json, os, shutil, subprocess, sys
from email.message import EmailMessage

I, W = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
_W0 = sys.argv[2] if len(sys.argv) > 2 else ""
_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if not os.path.isabs(_W0) or os.path.abspath(_W0) in (_REPO, os.path.dirname(_REPO), "/") or os.path.abspath(_W0).startswith(_REPO + os.sep):
    sys.exit("refusing workdir %r: give an absolute path outside the repository (it is deleted first)" % _W0)
shutil.rmtree(W, ignore_errors=True)
os.makedirs(W)
sys.path.insert(0, I)
PY = sys.executable
import parse_as  # noqa: E402


def ok(name, cond, detail=""):
    if not cond:
        print("CHECK %s FAILED%s" % (name, (": " + str(detail)[-2500:]) if detail else ""))
        sys.exit(1)
    print("CHECK %s OK" % name)


HDR = ["MRN", "Patient Name", "Age", "Bed", "Description of Order", "Valid From", "Valid To"]
ROWS_A = [["900401", "QUOTE TESTER ONE", "61", "401-1", "MERONEM 1G INJ (MEROPENEM), Q8H", "10/12/2026", "20/12/2026"],
          ["900402", "QUOTE TESTER TWO", "47", "402-1", "TAZOCIN 4.5G INJ (PIPERACILLIN), Q8H", "11/12/2026", "18/12/2026"]]
ROWS_B = ROWS_A + [["900403", "QUOTE TESTER THREE", "70", "403-1", "VANCOMYCIN 1G INJ (VANCOMYCIN), Q12H", "12/12/2026", "19/12/2026"]]


def table(rows):
    tr = lambda r, t: "<tr>" + "".join("<%s>%s</%s>" % (t, c, t) for c in r) + "</tr>"
    return "<table border=1>" + tr(HDR, "th") + "".join(tr(r, "td") for r in rows) + "</table>"


def outlook_hdr(sent, subject):
    return ('<div id="divRplyFwdMsg" dir="ltr"><font face="Calibri, sans-serif" style="font-size:11pt">'
            '<b>From:</b> Pharmacy Tester<br>\n<b>Sent:</b> %s<br>\n<b>To:</b> Ward Tester; Other Tester<br>\n'
            '<b>Subject:</b> %s</font><div>&nbsp;</div></div>' % (sent, subject))


def gmail_fwd_hdr(date, subject):
    return ('<div class="gmail_quote"><div dir="ltr" class="gmail_attr">---------- Forwarded message ---------<br>'
            'From: <strong>Pharmacy Tester</strong> &lt;pharmacy@example.invalid&gt;<br>Date: %s<br>Subject: %s<br>'
            'To: &lt;user@example.invalid&gt;<br></div><br><br>' % (date, subject))


def eml(name, date_hdr, subject, html):
    m = EmailMessage()
    m["From"] = "Pharmacy Tester <pharmacy@example.invalid>"
    m["To"] = "user@example.invalid"
    m["Subject"] = subject
    m["Date"] = date_hdr
    m.set_content("see the html part")
    m.add_alternative("<html><body>%s</body></html>" % html, subtype="html")
    p = os.path.join(W, name + ".eml")
    open(p, "wb").write(bytes(m))
    return p


def parse(path):
    out = path[:-4] + ".json"
    r = subprocess.run([PY, os.path.join(I, "parse_as.py"), path, out], capture_output=True, text=True)
    return json.load(open(out, encoding="utf-8")), r.stdout


def gate(js, yday, day):
    r = subprocess.run([PY, os.path.join(I, "as_gate.py"), js, yday, day], capture_output=True, text=True)
    return r.returncode, r.stdout.strip()


def case(name, date_hdr, subject, html, day, yday="MISSING"):
    p = eml(name, date_hdr, subject, html)
    a, out = parse(p)
    rc, msg = gate(p[:-4] + ".json", yday, day)
    return a, rc, msg, out


KINDLY = "<p>Dear all,</p><p>Kindly find below the AS list.</p>"

# Q1 own fresh list today; yesterday's list (the same rows) saved as as_yday
a, rc, msg, _ = case("q1_own", "Sun, 13 Dec 2026 05:16:14 +0000", "AS List 13.12.2026", KINDLY + table(ROWS_A), "2026-12-13")
ok("q1_own_list_ok", rc == 0 and msg.startswith("AS GATE OK") and a["source_used"] == "inline html"
   and a["list_date"] == "2026-12-13" and "quoted" not in a, (rc, msg, a.get("source_used")))
yday12, _, _, _ = case("yday12", "Sat, 12 Dec 2026 05:54:06 +0000", "AS List 12.12.2026", table(ROWS_A), "2026-12-12")
YJ = os.path.join(W, "yday12.json")
rc, msg = gate(os.path.join(W, "q1_own.json"), YJ, "2026-12-13")
ok("q1_own_identical_to_yday_ok", rc == 0 and "identical to yesterday's list (noted)" in msg, msg)

# Q2 reply today quoting yesterday's original (the defect of 13.12.2026)
a, rc, msg, out = case("q2_reply_stale", "Sun, 13 Dec 2026 05:16:14 +0000", "Re: AS List 13.12.2026",
                       KINDLY + outlook_hdr("Saturday, December 12, 2026 7:54 AM", "AS List 12.12.2026") + table(ROWS_A),
                       "2026-12-13")
ok("q2_reply_stale_parsed_quoted", a["source_used"] == "inline html (quoted part)" and a["list_date"] == "2026-12-12"
   and a["received_date"] == "2026-12-13" and a["quoted"]["sent_date"] == "2026-12-12"
   and a["quoted"]["subject_date"] == "2026-12-12" and "dated 2026-12-12 by its own header" in out, (a.get("quoted"), out))
ok("q2_reply_stale_wait", rc == 3 and msg.startswith("AS GATE WAIT") and "list quoted from 2026-12-12, not today" in msg, (rc, msg))
rc, msg = gate(os.path.join(W, "q2_reply_stale.json"), YJ, "2026-12-13")
ok("q2_reply_stale_identical_to_yday_wait", rc == 3 and "list quoted from 2026-12-12, not today" in msg, (rc, msg))

# Q3 reply today quoting a list sent today
a, rc, msg, _ = case("q3_reply_today", "Sun, 13 Dec 2026 07:16:14 +0000", "Re: AS List 13.12.2026",
                     KINDLY + outlook_hdr("Sunday, December 13, 2026 7:54 AM", "AS List 13.12.2026") + table(ROWS_B),
                     "2026-12-13", YJ)
ok("q3_reply_quoting_today_ok", rc == 0 and msg.startswith("AS GATE OK") and a["list_date"] == "2026-12-13"
   and "differs from yesterday" in msg, (rc, msg))

# Q4 forwards (Gmail style Date:)
a, rc, msg, _ = case("q4_fwd_today", "Sun, 13 Dec 2026 06:00:00 +0000", "Fwd: AS List 13.12.2026",
                     "<div>FYI</div>" + gmail_fwd_hdr("Sun, Dec 13, 2026 at 7:54 AM", "AS List 13.12.2026") + table(ROWS_B) + "</div>",
                     "2026-12-13")
ok("q4_forward_today_ok", rc == 0 and a["source_used"] == "inline html (quoted part)" and a["list_date"] == "2026-12-13", (rc, msg))
a, rc, msg, _ = case("q4_fwd_stale", "Sun, 13 Dec 2026 06:00:00 +0000", "Fwd: AS List 13.12.2026",
                     "<div>FYI</div>" + gmail_fwd_hdr("Sat, Dec 12, 2026 at 7:54 AM", "AS List 12.12.2026") + table(ROWS_A) + "</div>",
                     "2026-12-13")
ok("q4_forward_stale_wait", rc == 3 and "list quoted from 2026-12-12, not today" in msg, (rc, msg))

# Q5 Sent:/Date: and the quoted subject disagree: the machine-written Sent: decides, the subject is noted
a, rc, msg, _ = case("q5_sent_today_subj_stale", "Sun, 13 Dec 2026 05:16:14 +0000", "Re: AS List 12.12.2026",
                     KINDLY + outlook_hdr("Sunday, December 13, 2026 7:54 AM", "AS List 12.12.2026") + table(ROWS_A),
                     "2026-12-13")
ok("q5_sent_today_stale_subject_ok", rc == 0 and a["list_date"] == "2026-12-13"
   and "its subject is dated 2026-12-12; the Sent:/Date: date is used" in msg, (rc, msg, a.get("list_date")))
a, rc, msg, _ = case("q5_sent_stale_subj_today", "Sun, 13 Dec 2026 05:16:14 +0000", "Re: AS List 13.12.2026",
                     KINDLY + outlook_hdr("Saturday, December 12, 2026 7:54 AM", "AS List 13.12.2026") + table(ROWS_A),
                     "2026-12-13")
ok("q5_sent_stale_subject_today_wait", rc == 3 and a["list_date"] == "2026-12-12"
   and "list quoted from 2026-12-12, not today" in msg and "its subject is dated 2026-12-13" in msg, (rc, msg))

# Q6 quoted part without any date
a, rc, msg, _ = case("q6_nodate", "Sun, 13 Dec 2026 05:16:14 +0000", "Re: AS List 13.12.2026",
                     KINDLY + "<blockquote>" + table(ROWS_A) + "</blockquote>", "2026-12-13")
ok("q6_no_date_wait", rc == 3 and a["list_date"] is None and "no readable Sent:/Date: date" in msg, (rc, msg))

# Q7 reply with its own fresh table above a stale quote
a, rc, msg, _ = case("q7_fresh_above", "Sun, 13 Dec 2026 05:16:14 +0000", "Re: AS List 13.12.2026",
                     KINDLY + table(ROWS_B) + outlook_hdr("Saturday, December 12, 2026 7:54 AM", "AS List 12.12.2026") + table(ROWS_A),
                     "2026-12-13")
ok("q7_fresh_table_in_reply_ok", rc == 0 and a["source_used"] == "inline html" and a["n_rows"] == 3 and "quoted" not in a, (rc, msg))

# Q8 year end
a, rc, msg, _ = case("q8_newyear_stale", "Fri, 01 Jan 2027 05:10:00 +0000", "Re: AS List 01.01.2027",
                     KINDLY + outlook_hdr("Thursday, December 31, 2026 11:50 PM", "AS List 31.12.2026") + table(ROWS_A),
                     "2027-01-01")
ok("q8_year_end_stale_wait", rc == 3 and "list quoted from 2026-12-31, not today" in msg, (rc, msg))
a, rc, msg, _ = case("q8_newyear_today", "Fri, 01 Jan 2027 06:10:00 +0000", "Re: AS List 01.01.2027",
                     KINDLY + outlook_hdr("Friday, January 1, 2027 7:30 AM", "AS List 01.01.2027") + table(ROWS_A),
                     "2027-01-01")
ok("q8_year_end_today_ok", rc == 0 and a["list_date"] == "2027-01-01", (rc, msg))

# Q9 nested: outer quoted header today (a short note), the table under the inner header from yesterday
a, rc, msg, _ = case("q9_nested", "Sun, 13 Dec 2026 07:16:14 +0000", "Re: AS List 13.12.2026",
                     KINDLY + outlook_hdr("Sunday, December 13, 2026 6:40 AM", "RE: AS List 13.12.2026") + "<p>Noted.</p>"
                     + outlook_hdr("Saturday, December 12, 2026 7:54 AM", "AS List 12.12.2026") + table(ROWS_A),
                     "2026-12-13")
ok("q9_nested_inner_stale_wait", rc == 3 and a["list_date"] == "2026-12-12" and "list quoted from 2026-12-12" in msg, (rc, msg))

# Q12 mixed clients and other languages
def gwrote(d):
    return ('<div class="gmail_quote"><div dir="ltr" class="gmail_attr">On %s Pharmacy Tester &lt;pharmacy@example.invalid&gt; '
            'wrote:<br></div><blockquote class="gmail_quote" style="margin:0px 0px 0px 0.8ex">' % d)


def desk_hdr(sent, subject, labels=("From", "Sent", "To", "Subject")):
    return ('<div style="border:none;border-top:solid #E1E1E1 1.0pt;padding:3.0pt 0in 0in 0in"><p class="MsoNormal"><b>'
            '<span style="font-size:11.0pt">%s:</span></b><span style="font-size:11.0pt"> Pharmacy Tester<br><b>%s:</b> %s<br>'
            '<b>%s:</b> Ward Tester<br><b>%s:</b> %s<o:p></o:p></span></p></div>'
            % (labels[0], labels[1], sent, labels[2], labels[3], subject))


SUN, SAT = "Sunday, December 13, 2026 7:10 AM", "Saturday, December 12, 2026 7:54 AM"
T13 = "Sun, 13 Dec 2026 07:16:14 +0000"
a, rc, msg, _ = case("q12_gmail_wrote_today", T13, "Re: AS List 13.12.2026",
                     KINDLY + gwrote("Sun, Dec 13, 2026 at 7:10 AM") + table(ROWS_A) + "</blockquote></div>", "2026-12-13")
ok("q12_gmail_reply_quoting_today_ok", rc == 0 and a["list_date"] == "2026-12-13", (rc, msg))
a, rc, msg, _ = case("q12_gmail_wrote_stale", T13, "Re: AS List 13.12.2026",
                     KINDLY + gwrote("Sat, Dec 12, 2026 at 7:54 AM") + table(ROWS_A) + "</blockquote></div>", "2026-12-13")
ok("q12_gmail_reply_quoting_yday_wait", rc == 3 and "list quoted from 2026-12-12" in msg, (rc, msg))
for nm, subj in (("q12_gm_in_ol", "RE: AS List"), ("q12_gm_in_ol_subjdated", "RE: AS List 13.12.2026")):
    a, rc, msg, _ = case(nm, T13, "RE: AS List 13.12.2026", KINDLY + desk_hdr(SUN, subj) + "<p>Is the list coming?</p>"
                         + gwrote("Sat, Dec 12, 2026 at 7:54 AM") + table(ROWS_A) + "</blockquote></div>", "2026-12-13")
    ok(nm + "_inner_gmail_stale_wait", rc == 3 and a["list_date"] == "2026-12-12" and "list quoted from 2026-12-12" in msg, (rc, msg))
a, rc, msg, _ = case("q12_ol_in_gm", T13, "Re: AS List 13.12.2026", KINDLY + gwrote("Sun, Dec 13, 2026 at 7:10 AM")
                     + "<div>Forwarding below.</div>" + desk_hdr(SAT, "AS List 12.12.2026") + table(ROWS_A) + "</blockquote></div>",
                     "2026-12-13")
ok("q12_outlook_in_gmail_stale_wait", rc == 3 and "list quoted from 2026-12-12" in msg, (rc, msg))
FR = ("De ", "Envoy&eacute; ", "&Agrave; ", "Objet ")
a, rc, msg, _ = case("q12_french_inner", T13, "RE: AS List", KINDLY + desk_hdr(SUN, "RE: AS List") + "<p>ok</p>"
                     + desk_hdr("samedi 12 d&eacute;cembre 2026 07:54", "AS List 12.12.2026", FR) + table(ROWS_A), "2026-12-13")
ok("q12_french_inner_header_wait", rc == 3 and a["list_date"] is None and "no readable Sent:/Date: date" in msg, (rc, msg))
a, rc, msg, _ = case("q12_german_inner", T13, "AW: AS List 13.12.2026", KINDLY + desk_hdr(SUN, "AW: AS List 13.12.2026")
                     + "<p>ok</p>" + desk_hdr("Samstag, 12. Dezember 2026 07:54", "AS List 12.12.2026", ("Von", "Gesendet", "An", "Betreff"))
                     + table(ROWS_A), "2026-12-13")
ok("q12_german_inner_header_wait", rc == 3 and a["list_date"] is None and "no readable Sent:/Date: date" in msg, (rc, msg))
a, rc, msg, _ = case("q12_unknown_inner_quote", T13, "RE: AS List 13.12.2026", KINDLY + desk_hdr(SUN, "RE: AS List 13.12.2026")
                     + "<p>see the old one</p><blockquote>" + table(ROWS_A) + "</blockquote>", "2026-12-13")
ok("q12_undated_nested_quote_wait", rc == 3 and a["list_date"] is None and "nested quote of unknown form" in msg, (rc, msg))
a, rc, msg, _ = case("q12_us_numeric", T13, "RE: AS List 13.12.2026",
                     KINDLY + desk_hdr("12/13/2026 7:10 AM", "AS List 13.12.2026") + table(ROWS_A), "2026-12-13")
ok("q12_us_numeric_sent_wait", rc == 3 and "no readable Sent:/Date: date (subject dated 2026-12-13)" in msg, (rc, msg))

# Q10 header_date
HD = parse_as.header_date
ok("q10_header_dates", HD("Saturday, December 12, 2026 7:54 AM") == "2026-12-12"
   and HD("Sat, Dec 12, 2026 at 7:54 AM") == "2026-12-12" and HD("12 December 2026 07:54") == "2026-12-12"
   and HD("Sat, 12 Dec 2026 23:54:06 -0500") == "2026-12-12" and HD("Thursday, December 31, 2026 11:50 PM") == "2026-12-31"
   and HD("13/12/2026 07:54") == "2026-12-13" and HD("05/12/2026 07:54") is None and HD("yesterday") is None
   and HD("February 30, 2026") is None,
   [HD(x) for x in ("Saturday, December 12, 2026 7:54 AM", "Sat, Dec 12, 2026 at 7:54 AM", "05/12/2026")])

# Q11 a json from before the fix
old = json.load(open(os.path.join(W, "q2_reply_stale.json"), encoding="utf-8"))
old.pop("quoted"); old["list_date"] = old["received_date"]
json.dump(old, open(os.path.join(W, "q11_old.json"), "w", encoding="utf-8"))
rc, msg = gate(os.path.join(W, "q11_old.json"), "MISSING", "2026-12-13")
ok("q11_old_format_quoted_wait", rc == 3 and "re-run parse_as" in msg, (rc, msg))

print("AS GATE QUOTED TESTS OK")
