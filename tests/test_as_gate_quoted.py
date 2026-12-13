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
  Q3b the same with a To: list wrapped over raw newlines (one header line): OK; quoting yesterday: WAIT
  Q4  a forward (Gmail style '---------- Forwarded message ---------', Date: ...) of today's list: AS GATE OK; of
      yesterday's: WAIT
  Q5  quoted Sent: today, quoted subject dated yesterday (a stale thread subject): OK, the subject noted; quoted Sent:
      yesterday, subject today: WAIT, both dates named
  Q6  quoted part with no Sent:/Date: and no dated subject: WAIT with 'no readable Sent:/Date: date'
  Q7  reply guard: a reply with its own fresh table above a quoted stale one and no attachment: WAIT ('reply or forward
      without an attachment dated today or a readable quoted date'), an accepted fail-safe cost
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
  Q13 reply guard and nested quotes of unknown form (review round 3), all WAIT: an Outlook header-only quote of today
      over an Italian or Arabic inner header with yesterday's table (border-top and divRplyFwdMsg forms); a Gmail forward
      of today over a Spanish forward of yesterday; quotes QUOTE_RE does not know (Outlook 2010 #B5C4DF, Outlook for
      Mac, Thunderbird forward); a French or German reply whose plain-text part carries the table; a signature
      'From:/Date:' above the table. A reply carrying an xlsx dated today passes despite a stale quote; an original
      message (no Re:, no In-Reply-To) with its own table passes; a reply with no Re: subject but an In-Reply-To
      header and its own table WAITs
  Q14 review round 4. Original messages read exactly as before (OK): a Gmail indent <blockquote> around the table, a
      'From: Pharmacy Department' or 'De: la pharmacie' line above it, a plain-text list under a rule of underscores
      or a '--- AS list ---' line. Forward as attachment (message/rfc822) dated by the forwarded message: yesterday's
      inline table or undated xlsx inside it WAITs (fresh subject, no subject date, FW: subject); a today xlsx next to
      it passes. A header written as a table (Arabic labels) between a Gmail quote of today and yesterday's table
      WAITs, also inside a further blockquote. Forward detection: an Arabic Outlook for Mac forward
      ('إعادة توجيه:'), an Italian 'I:' forward, a Thunderbird Italian forward on its own: WAIT
  Q15 review round 5. A list only inside a mail client's reply/forward marker (divRplyFwdMsg with appendonsend,
      gmail_quote, Apple 'Begin forwarded message:' blockquote type=cite) is dated by its quoted header even with no
      other reply evidence (unknown subject prefix, no In-Reply-To, header in Swedish, Polish, Russian, Turkish,
      Czech, Greek or Chinese): WAIT. Original messages whose body carries From/Date-style lines without a Subject
      (a list footer, html or plain; Arabic letterhead lines; a From/Date report table; Italian 'Da:/Data:' lines):
      OK, as on main
  Q16 a gateway re-send of yesterday's original (Resent-Date and Resent-From headers, inline table): WAIT (reply
      guard); the same original without Resent headers: OK
  D1  against the code before this change (pinned): every fixture whose list is not from a quoted part, not a reply and
      not a forward (no message/rfc822 part)
      gives a byte-identical as_today.json and the same gate result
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

# Q3b a long To: list that wraps over raw newlines in the html is one header line (the 13.12.2026 mail had one)
WRAP = outlook_hdr("Sunday, December 13, 2026 7:54 AM", "AS List 13.12.2026").replace(
    "Ward Tester; Other Tester", "Ward Tester; Other Tester;\n Third Tester; Fourth Tester;\n Fifth Tester")
a, rc, msg, _ = case("q3b_wrapped_to", "Sun, 13 Dec 2026 07:16:14 +0000", "Re: AS List 13.12.2026", KINDLY + WRAP + table(ROWS_B), "2026-12-13")
ok("q3b_wrapped_to_line_today_ok", rc == 0 and a["list_date"] == "2026-12-13", (rc, msg))
a, rc, msg, _ = case("q3b_wrapped_to_stale", "Sun, 13 Dec 2026 07:16:14 +0000", "Re: AS List 13.12.2026",
                     KINDLY + WRAP.replace("Sunday, December 13", "Saturday, December 12").replace("13.12.2026", "12.12.2026") + table(ROWS_B), "2026-12-13")
ok("q3b_wrapped_to_line_stale_wait", rc == 3 and "list quoted from 2026-12-12, not today" in msg, (rc, msg))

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

# Q7 reply guard: a reply's own fresh table without an attachment is not taken as today's list
a, rc, msg, _ = case("q7_fresh_above", "Sun, 13 Dec 2026 05:16:14 +0000", "Re: AS List 13.12.2026",
                     KINDLY + table(ROWS_B) + outlook_hdr("Saturday, December 12, 2026 7:54 AM", "AS List 12.12.2026") + table(ROWS_A),
                     "2026-12-13")
ok("q7_fresh_table_in_reply_wait", rc == 3 and a["source_used"] == "inline html" and a["n_rows"] == 3 and "quoted" not in a
   and "reply or forward without an attachment dated today or a readable quoted date" in msg, (rc, msg))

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

# Q13 reply guard and nested quotes of unknown form
import io  # noqa: E402


def xlsx(rows):
    import openpyxl
    wb = openpyxl.Workbook(); ws = wb.active
    for r in [HDR] + rows:
        ws.append(r)
    b = io.BytesIO(); wb.save(b); return b.getvalue()


def eml2(name, subject, html=None, plain=None, att=None, extra=None, date_hdr=T13):
    m = EmailMessage()
    m["From"] = "Pharmacy Tester <pharmacy@example.invalid>"; m["To"] = "user@example.invalid"
    m["Subject"] = subject; m["Date"] = date_hdr
    for k, v in (extra or {}).items():
        m[k] = v
    if plain is not None and html is not None:
        m.set_content(plain); m.add_alternative(html, subtype="html")
    elif html is not None:
        m.set_content(html, subtype="html")
    else:
        m.set_content(plain or "")
    if att:
        m.add_attachment(att[1], maintype="application", subtype="vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                         filename=att[0])
    p = os.path.join(W, name + ".eml"); open(p, "wb").write(bytes(m))
    a, out = parse(p)
    rc, msg = gate(p[:-4] + ".json", "MISSING", "2026-12-13")
    return a, rc, msg


def bt(c="E1E1E1"):
    return '<div style="border:none;border-top:solid #%s 1.0pt;padding:3.0pt 0in 0in 0in">' % c


def mso(sent, subj, labels=("From", "Sent", "To", "Subject")):
    return ('<p class="MsoNormal"><b>%s:</b> Pharmacy Tester<br><b>%s:</b> %s<br><b>%s:</b> Ward Tester<br><b>%s:</b> %s</p></div>'
            % (labels[0], labels[1], sent, labels[2], labels[3], subj))


IT = mso("sabato 12 dicembre 2026 07:54", "AS List 12.12.2026", ("Da", "Inviato", "A", "Oggetto"))
AR = mso("السبت، 12 ديسمبر 2026 07:54", "AS List 12.12.2026",
         ("من", "تم الإرسال", "إلى", "الموضوع"))
FRESH = "<div>Kindly find below</div>"
WAIT_CASES = []
for tag, inner in (("it", IT), ("ar", AR)):
    WAIT_CASES.append(("q13_nest_emptyfwd_" + tag, "RE: AS List 13.12.2026",
                       dict(html=FRESH + "<div>" + bt() + mso(SUN, "FW: AS List") + "<p>&nbsp;</p>" + bt() + inner + table(ROWS_A) + "</div>")))
    WAIT_CASES.append(("q13_nest_divrply_" + tag, "RE: AS List 13.12.2026",
                       dict(html=FRESH + '<hr><div id="divRplyFwdMsg">' + mso(SUN, "FW: AS List") + '</div><hr><div id="divRplyFwdMsg">'
                            + inner + table(ROWS_A) + "</div>")))
WAIT_CASES += [
    ("q13_gm_fwd_es", "Fwd: AS List 13.12.2026", dict(html=FRESH + '<div class="gmail_quote"><div class="gmail_attr">---------- Forwarded '
     'message ---------<br>From: Ward &lt;w@example.invalid&gt;<br>Date: Sun, Dec 13, 2026 at 7:10 AM<br>Subject: Fwd: AS List<br></div>'
     '<br><div class="gmail_quote"><div class="gmail_attr">---------- Mensaje reenviado ---------<br>Remitente: Pharmacy<br>'
     'Fecha: sáb, 12 dic 2026<br>Asunto: AS List 12.12.2026<br></div><br>' + table(ROWS_A) + "</div></div>")),
    ("q13_ol2010", "RE: AS List 13.12.2026", dict(html=FRESH + "<div>" + bt("B5C4DF") + mso(SAT, "AS List 12.12.2026") + table(ROWS_A) + "</div>")),
    ("q13_olmac", "RE: AS List 13.12.2026", dict(html=FRESH + '<div id="mail-editor-reference-message-container"><div><b>From: </b>'
     'Pharmacy Tester<br><b>Date: </b>Saturday, 12 December 2026 at 07:54<br><b>To: </b>Ward Tester<br><b>Subject: </b>AS List '
     '12.12.2026<br><br></div>' + table(ROWS_A) + "</div>")),
    ("q13_tb_fwd", "Fwd: AS List 12.12.2026", dict(html=FRESH + '<div class="moz-forward-container"><br><br>-------- Forwarded Message '
     '--------<table class="moz-email-headers-table"><tbody><tr><th>Subject: </th><td>AS List 12.12.2026</td></tr><tr><th>Date: </th>'
     '<td>Sat, 12 Dec 2026 07:54:00 +0200</td></tr><tr><th>From: </th><td>Pharmacy Tester</td></tr></tbody></table><br>' + table(ROWS_A) + "</div>")),
    ("q13_sig_from", "RE: AS List 13.12.2026", dict(html=FRESH + "<div>" + bt() + mso(SAT, "AS List 12.12.2026")
     + "<p>Regards,<br>From: Pharmacy<br>Date: Sunday, December 13, 2026</p>" + table(ROWS_A) + "</div>")),
]
PT = "\n".join("\t".join(r) for r in [HDR] + ROWS_A)
FRP = ("Kindly find below\n\n________________________________\nDe : Pharmacy Tester\nEnvoyé : samedi 12 décembre 2026 07:54\n"
       "À : Ward Tester\nObjet : AS List 12.12.2026\n\n" + PT)
FRH = FRESH + "<div>" + bt() + mso("samedi 12 décembre 2026 07:54", "AS List 12.12.2026", ("De", "Envoyé", "À", "Objet")) + table(ROWS_A) + "</div>"
WAIT_CASES += [("q13_plain_fr", "RE: AS List 13.12.2026", dict(html=FRH, plain=FRP)),
               ("q13_plain_de", "AW: AS List 13.12.2026", dict(html=FRH, plain=FRP.replace("De :", "Von:").replace("Envoyé :", "Gesendet:")))]
for nm, subj, kw in WAIT_CASES:
    a, rc, msg = eml2(nm, subj, **kw)
    ok(nm + "_wait", rc == 3 and msg.startswith("AS GATE WAIT"), (a.get("source_used"), a.get("list_date"), msg))
a, rc, msg = eml2("q13_plain_fr_reason", "RE: AS List 13.12.2026", html=FRH, plain=FRP)
ok("q13_plain_reply_guard_reason", a["source_used"] == "plain text" and "reply or forward without an attachment dated today" in msg, msg)
a, rc, msg = eml2("q13_xlsx_reply", "RE: AS List 13.12.2026", html=FRESH + "<div>" + bt() + mso(SAT, "AS List 12.12.2026") + table(ROWS_A) + "</div>",
                  att=("AS list 13.12.2026.xlsx", xlsx(ROWS_B)), extra={"In-Reply-To": "<prev@example.invalid>"})
ok("q13_reply_with_xlsx_today_ok", rc == 0 and a["source_used"] == "attachment:AS list 13.12.2026.xlsx" and "reply" not in a, (rc, msg))
a, rc, msg = eml2("q13_original_own_table", "AS List 13.12.2026", html="<div>Dear all, the AS list of today.</div>" + table(ROWS_B))
ok("q13_original_message_own_table_ok", rc == 0 and a["source_used"] == "inline html" and "reply" not in a, (rc, msg))
a, rc, msg = eml2("q13_inreplyto_own_table", "AS List 13.12.2026", html="<div>the list</div>" + table(ROWS_B),
                  extra={"In-Reply-To": "<prev@example.invalid>"})
ok("q13_in_reply_to_own_table_wait", rc == 3 and a.get("reply") == "In-Reply-To" and "reply or forward" in msg, (rc, msg, a.get("reply")))

# Q14 review round 4
def mk(name, subject, html=None, plain=None, atts=(), date_hdr=T13, hdrs=None, inner_only=False):
    m = EmailMessage()
    m["From"] = "Pharmacy Tester <pharmacy@example.invalid>"; m["To"] = "user@example.invalid"
    m["Subject"] = subject; m["Date"] = date_hdr
    for k, v in (hdrs or {}).items():
        m[k] = v
    if plain is not None and html is not None:
        m.set_content(plain); m.add_alternative(html, subtype="html")
    elif html is not None:
        m.set_content(html, subtype="html")
    else:
        m.set_content(plain or "")
    for at in atts:
        if isinstance(at, EmailMessage):
            m.add_attachment(at)
        else:
            m.add_attachment(at[1], maintype="application", subtype="vnd.openxmlformats-officedocument.spreadsheetml.sheet", filename=at[0])
    if inner_only:
        return m
    p = os.path.join(W, name + ".eml"); open(p, "wb").write(bytes(m))
    a, out = parse(p)
    rc, msg = gate(p[:-4] + ".json", "MISSING", "2026-12-13")
    return a, rc, msg


ORIG = "AS List 13.12.2026"
for nm, kw in (("q14_orig_gmail_indent_bq", dict(html='<div>List:</div><blockquote style="margin:0 0 0 40px;border:none;padding:0px">' + table(ROWS_A) + "</blockquote>")),
               ("q14_orig_from_line", dict(html="<div>From: Pharmacy Department</div>" + table(ROWS_A))),
               ("q14_orig_de_line", dict(html="<p>De: la pharmacie</p>" + table(ROWS_A))),
               ("q14_orig_plain_underscore", dict(plain="AS list\n" + "_" * 20 + "\n" + PT)),
               ("q14_orig_plain_dashes", dict(plain="--- AS list ---\n" + PT))):
    a, rc, msg = mk(nm, ORIG, **kw)
    ok(nm + "_ok", rc == 0 and "reply" not in a and ("quoted" not in a or a["quoted"].get("original") is True), (rc, msg, a.get("source_used")))
Y12 = "Sat, 12 Dec 2026 07:54:00 +0200"
inner = mk("", "AS List 12.12.2026", html=KINDLY + table(ROWS_A), date_hdr=Y12, inner_only=True)
inner_x = mk("", "AS List 12.12.2026", html=KINDLY, atts=[("AS list.xlsx", xlsx(ROWS_A))], date_hdr=Y12, inner_only=True)
for nm, subj, att in (("q14_rfc822_fresh_subject", ORIG, inner), ("q14_rfc822_nosubject", "AS List", inner),
                      ("q14_rfc822_fw_subject", "FW: AS List 12.12.2026", inner), ("q14_rfc822_inner_undated_xlsx", ORIG, inner_x)):
    a, rc, msg = mk(nm, subj, html="<div>see attached</div>", atts=[att])
    ok(nm + "_wait", rc == 3 and a["source_used"].startswith("forwarded message ") and a["list_date"] == "2026-12-12"
       and "list forwarded from 2026-12-12, not today" in msg, (rc, msg, a.get("source_used")))
a, rc, msg = mk("q14_xlsx_today_plus_rfc822", ORIG, html="<div>see attached</div>", atts=[("AS list 13.12.2026.xlsx", xlsx(ROWS_B)), inner])
ok("q14_xlsx_today_beside_forwarded_ok", rc == 0 and a["source_used"] == "attachment:AS list 13.12.2026.xlsx", (rc, msg))
GWT = ('<div class="gmail_quote"><div class="gmail_attr">On Sun, Dec 13, 2026 at 7:10 AM Ward &lt;w@example.invalid&gt; wrote:<br></div>'
       '<blockquote class="gmail_quote">')
ARTBL = ('<table><tr><td>من:</td><td>Pharmacy</td></tr><tr><td>تاريخ الإرسال:</td>'
         '<td>السبت، 12 ديسمبر 2026 07:54</td></tr>'
         '<tr><td>الموضوع:</td><td>AS List 12.12.2026</td></tr></table>')
for nm, html in (("q14_gm_today_inner_hdr_table", KINDLY + GWT + ARTBL + table(ROWS_A) + "</blockquote></div>"),
                 ("q14_gm_today_bq_inner_hdr_table", KINDLY + GWT + '<blockquote type="cite">' + ARTBL + table(ROWS_A) + "</blockquote></blockquote></div>")):
    a, rc, msg = mk(nm, "Re: AS List", html=html)
    ok(nm + "_wait", rc == 3 and a["list_date"] is None and ("nested quote of unknown form" in msg or "no readable Sent:/Date:" in msg), (rc, msg))
ARMAC = ('<div id="mail-editor-reference-message-container"><b>من: </b>Pharmacy<br><b>التاريخ: </b>'
         'السبت، 12 ديسمبر 2026 07:54<br><b>إلى: </b>Ward<br>'
         '<b>الموضوع: </b>AS List 12.12.2026<br><br></div>')
ITMAC = ARMAC.replace("من", "Da").replace("التاريخ", "Data").replace(
    "السبت، 12 ديسمبر", "sabato 12 dicembre")
TBIT = ('<div class="moz-forward-container">-------- Messaggio Inoltrato --------<table class="moz-email-headers-table"><tbody>'
        '<tr><th>Oggetto: </th><td>AS List 12.12.2026</td></tr><tr><th>Data: </th><td>Sat, 12 Dec 2026 07:54:00 +0200</td></tr>'
        '<tr><th>Mittente: </th><td>Pharmacy</td></tr></tbody></table><br>' + table(ROWS_A) + "</div>")
for nm, subj, html in (("q14_ar_mac_fwd", "إعادة توجيه: AS List 12.12.2026", KINDLY + ARMAC + table(ROWS_A)),
                       ("q14_it_fwd_I", "I: AS List 12.12.2026", KINDLY + ITMAC + table(ROWS_A)),
                       ("q14_tb_it_fwd_alone", "I: AS List 12.12.2026", KINDLY + TBIT),
                       ("q14_ext_tag_enc", "[EXTERNAL] ENC: AS List", KINDLY + table(ROWS_A))):
    a, rc, msg = mk(nm, subj, html=html)
    ok(nm + "_wait", rc == 3 and msg.startswith("AS GATE WAIT"), (rc, msg, a.get("source_used")))

# Q15 review round 5
def olhdr(L, sentval, subj="AS List 12.12.2026", hr=True):
    f, sl, t, su = L
    return (('<div id="appendonsend"></div><hr style="display:inline-block;width:98%" tabindex="-1">' if hr else "")
            + '<div id="divRplyFwdMsg" dir="ltr"><font face="Calibri" style="font-size:11pt" color="#000000">'
            '<b>%s</b> Pharmacy &lt;pharmacy@example.invalid&gt;<br><b>%s</b> %s<br><b>%s</b> Ward<br><b>%s</b> %s</font>'
            '<div>&nbsp;</div></div>' % (f, sl, sentval, t, su, subj))


LANGS = {"sv": ("Från:", "Skickat:", "Till:", "Ämne:"), "pl": ("Od:", "Wysłano:", "Do:", "Temat:"),
         "ru": ("От:", "Отправлено:", "Кому:", "Тема:"),
         "tr": ("Kimden:", "Gönderildi:", "Kime:", "Konu:"), "cs": ("Od:", "Odesláno:", "Komu:", "Předmět:"),
         "el": ("Από:", "Στάλθηκε:", "Προς:", "Θέμα:"),
         "zh": ("发件人:", "发送时间:", "收件人:", "主题:")}
Q15 = []
for lg in ("sv", "pl", "ru", "tr"):
    for hr in (False, True):
        Q15.append(("q15_fwd_%s_subjtoday%s" % (lg, "_hr" if hr else ""), ORIG, KINDLY + olhdr(LANGS[lg], "Saturday, December 12, 2026 7:54 AM", hr=hr) + table(ROWS_A)))
Q15 += [("q15_tr_outlook_fwd_ILT", "İLT: AS List 12.12.2026", KINDLY + olhdr(LANGS["tr"], "12 Aralık 2026 Cumartesi 07:54") + table(ROWS_A)),
        ("q15_cs_outlook_fwd_PR", "PŘ: AS List 12.12.2026", KINDLY + olhdr(LANGS["cs"], "sobota 12. prosince 2026 7:54") + table(ROWS_A)),
        ("q15_el_outlook_fwd", "ΠΡΘ: AS List 12.12.2026", KINDLY + olhdr(LANGS["el"], "Σάββατο, 12 Δεκεμβρίου 2026 7:54 πμ") + table(ROWS_A)),
        ("q15_zh_outlook_fwd", "转发: AS List 12.12.2026", KINDLY + olhdr(LANGS["zh"], "2026年12月12日 7:54") + table(ROWS_A)),
        ("q15_tr_outlook_fwd_subj_undated", "İLT: AS List", KINDLY + olhdr(LANGS["tr"], "12 Aralık 2026 Cumartesi 07:54") + table(ROWS_A)),
        ("q15_gmailquote_noattr_subjtoday", ORIG, KINDLY + '<div class="gmail_quote"><blockquote class="gmail_quote">' + table(ROWS_A) + "</blockquote></div>"),
        ("q15_apple_fwd_noheaders", ORIG, KINDLY + '<div>Begin forwarded message:</div><blockquote type="cite">' + table(ROWS_A) + "</blockquote>")]
for nm, subj, html in Q15:
    a, rc, msg = mk(nm, subj, html=html)
    ok(nm + "_wait", rc == 3 and a["source_used"] == "inline html (quoted part)" and "quoted" in a and not a["quoted"].get("original"), (rc, msg))
for nm, kw in (("q15_orig_listfooter", dict(html=KINDLY + table(ROWS_A) + "<div>--<br>From: AS distribution list<br>Date: 13.12.2026<br>Unsubscribe: list@example.invalid</div>")),
               ("q15_orig_listfooter_plain", dict(plain="AS list\n" + PT + "\n--\nFrom: AS distribution list\nDate: 13.12.2026\nTo unsubscribe: x\n")),
               ("q15_orig_ar_header_lines", dict(html="<div>من: الصيدلية</div><div>التاريخ: 13.12.2026</div>"
                                                 "<div>إلى: العناية المركزة</div>" + table(ROWS_A))),
               ("q15_orig_report_header_table", dict(html="<table><tr><td>From:</td><td>Pharmacy Department</td></tr><tr><td>Date:</td><td>13.12.2026</td></tr></table>" + table(ROWS_A))),
               ("q15_orig_it_lines", dict(plain="Da: Farmacia\nData: 13/12/2026\n\n" + PT))):
    a, rc, msg = mk(nm, ORIG, **kw)
    ok(nm + "_ok", rc == 0 and "reply" not in a and "quoted" not in a, (rc, msg, a.get("reply")))
a, rc, msg = mk("q15_orig_gmail_indent_bq_marked", ORIG, html='<div>List:</div><blockquote style="margin:0 0 0 40px;border:none;padding:0px">' + table(ROWS_A) + "</blockquote>")
ok("q15_bare_blockquote_original_ok", rc == 0 and a["quoted"].get("original") is True and a["list_date"] == "2026-12-13", (rc, msg))

# Q16 Resent-* headers are forward evidence
a, rc, msg = mk("q16_resent_yday_orig", "AS List 12.12.2026", html=KINDLY + table(ROWS_A),
                hdrs={"Resent-Date": T13, "Resent-From": "gw@example.invalid"})
ok("q16_resent_original_wait", rc == 3 and "Resent-Date" in (a.get("reply") or "") and "reply or forward" in msg, (rc, msg))
a, rc, msg = mk("q16_original_no_resent", ORIG, html=KINDLY + table(ROWS_A))
ok("q16_original_without_resent_ok", rc == 0 and "reply" not in a and "quoted" not in a, (rc, msg))

# D1 against the code before this change: non-quoted, non-reply fixtures are byte-identical
import pinned_tree  # noqa: E402
ref = pinned_tree.BEFORE_AS_GATE_QUOTED
OLD = pinned_tree.extract(_REPO, ref, os.path.join(W, "before_tree"), paths=("idp/idp",))
if OLD is None:
    print(pinned_tree.skip_note(ref, "d1"))
else:
    n = diff = 0
    for f in sorted(os.listdir(W)):
        if not f.endswith(".eml"):
            continue
        new = json.load(open(os.path.join(W, f[:-4] + ".json"), encoding="utf-8"))
        if "quoted" in new or "reply" in new or "forwarded" in new or any(t.startswith("forwarded message ") for t in new["sources_tried"]):
            continue
        o = os.path.join(W, f[:-4] + ".before.json")
        subprocess.run([PY, os.path.join(OLD, "parse_as.py"), os.path.join(W, f), o], capture_output=True)
        same = open(o, "rb").read() == open(os.path.join(W, f[:-4] + ".json"), "rb").read()
        g_new = gate(os.path.join(W, f[:-4] + ".json"), "MISSING", "2026-12-13")[0]
        r = subprocess.run([PY, os.path.join(OLD, "as_gate.py"), o, "MISSING", "2026-12-13"], capture_output=True)
        n += 1
        if not same or g_new != r.returncode:
            diff += 1; print("  differs: %s (json %s, gate %s vs %s)" % (f, "same" if same else "differs", g_new, r.returncode))
    print("DIFF vs %s (before the AS gate change): %d non-quoted non-reply fixtures compared, %d differences" % (ref, n, diff))
    ok("d1_non_reply_fixtures_identical", n >= 3 and diff == 0, (n, diff))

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
