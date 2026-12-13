#!/usr/bin/env python3
"""AS list gate (overlay 8, 07.10.2026; amendment Y1, Chris 11.10.2026).

  as_gate.py <as_today.json> <as_yday.json|MISSING> <YYYY-MM-DD>

Today's AS List email always carries today's updated list, inline in the body or attached. So the list passes
(AS GATE OK, exit 0) when it was received today (received_date) and the email subject, the attachment name or the
source carries today's date (dd.mm.yyyy), whatever the source (attachment or body). A list identical to
yesterday's passes too, with a note. AS GATE WAIT (exit 3) only when no AS list received today exists yet: fetch
again at once, then every 10 minutes.

13.12.2026: a list whose rows come only from the quoted part of a reply or forward (source '... (quoted part)') is
dated by the quoted message's own header (parse_as: Sent:/Date: and its subject's dd.mm.yyyy), never by the reply's
Date or subject. The quoted Sent:/Date: (or 'On ... wrote:') date decides: today passes (a quoted subject dated
otherwise is noted, since replies into old threads keep stale subjects); another day, no readable date, or a table in
a nested quote without its own header: AS GATE WAIT with the reason, and at the deadline the run goes to
--as-missing. A quoted list identical to yesterday's therefore never passes unless the quoted message is today's.

Reply guard (13.12.2026): a reply or forward (In-Reply-To/References, a Re:/Fw:/AW:/TR:... subject, or a quote in the
body) whose list is an inline or plain-text table outside the quote is not today's list: AS GATE WAIT ("reply or
forward without an attachment dated today or a readable quoted date"). A pharmacist's own list e-mail is an original
message or carries an attachment; attachments keep their ranking and acceptance.
"""
import sys, json, os, re

# a reply or forward subject (parse_as.REPLY_SUBJ_RE); kept here for an as_today.json written before the reply guard
REPLY_SUBJ = re.compile(r"^\s*(?:\[[^\]]*\]\s*)?(?:re|fw|fwd|tr|wg|aw|rv|sv|vs|r)\s*(?:\[\d+\])?\s*:", re.I)


def key(a):
    return sorted((p.get("mrn") or "", p.get("room") or "", o.get("drug") or "", o.get("freq") or "")
                  for p in a.get("patients", []) for o in p.get("orders", []))


def main():
    if len(sys.argv) < 4 or sys.argv[1] in ("-h", "--help"):
        print(__doc__); return 2
    t, y, day = sys.argv[1], sys.argv[2], sys.argv[3]
    if not os.path.exists(t):
        print("AS GATE WAIT: no parsed AS list yet"); return 3
    a = json.load(open(t, encoding="utf-8"))
    src = a.get("source_used") or ""
    dmy = "%s.%s.%s" % (day[8:10], day[5:7], day[:4])
    received = a.get("received_date")
    note = ""
    if src.endswith("(quoted part)"):
        q = a.get("quoted")
        qd = a.get("list_date") if q else None
        pre = "AS GATE WAIT: the AS list is only in the quoted part of the email (%s): " % src
        if not q:
            print(pre + "the quoted part carries no date (parsed before 13.12.2026: re-run parse_as); not received today")
            return 3
        if q.get("reason") or not qd:
            print(pre + "%s; not received today (%s)" % (q.get("reason") or "no date", dmy)); return 3
        if qd != day:
            subj = q.get("subject_date")
            print(pre + "list quoted from %s, not today (%s; the quoted Sent:/Date: date)%s; not received today"
                  % (qd, dmy, "; its subject is dated %s" % subj if subj and subj != qd else "")); return 3
        note = "; quoted, sent %s" % qd + ("; note: %s" % q["note"] if q.get("note") else "")
    if src in ("inline html", "plain text") and (a.get("reply") or REPLY_SUBJ.match(a.get("subject") or "")):
        print("AS GATE WAIT: reply or forward without an attachment dated today or a readable quoted date: fetch the "
              "attachment or wait (%s; source %s)" % (a.get("reply") or "subject " + (a.get("subject") or "").split(":")[0] + ":", src))
        return 3
    dated = any(dmy in str(x or "") for x in (a.get("subject"), src, a.get("filename_date")))
    if received and received != day:
        print("AS GATE WAIT: the newest AS list was received %s, not today (%s)" % (received, day)); return 3
    if not (received == day or dated):
        print("AS GATE WAIT: no AS list received today (%s); source %r" % (dmy, src)); return 3
    if not a.get("patients"):
        print("AS GATE WAIT: today's AS list parsed to no patients (%s)" % src); return 3
    same = y != "MISSING" and os.path.exists(y) and key(a) == key(json.load(open(y, encoding="utf-8")))
    print("AS GATE OK: %s, %d patients, %s%s" % (src, len(a.get("patients", [])),
                                                  "identical to yesterday's list (noted)" if same else "differs from yesterday", note))
    return 0


if __name__ == "__main__":
    sys.exit(main())
