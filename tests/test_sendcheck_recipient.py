#!/usr/bin/env python3
"""run.py sendcheck enforces the recipient rule on the sent-message readback (07.12.2026). Synthetic addresses only.

Usage: test_sendcheck_recipient.py <toolkit idp/idp dir> <workdir>
Prints "CHECK <name> OK" per check; exit 1 on the first failure; "SENDCHECK RECIPIENT TESTS OK" at the end.

  S1  the parsed readback (toRecipients, ccRecipients, bccRecipients, addressDisplayNames): the right recipient passes
      with today's output; another address, a cc, a bcc, two To, an empty or malformed list, a header injected into a
      list element, a reply/resent key, another addressDisplayNames address fail with 'SENDCHECK FAIL: recipient ...'
  S2  the RAW readback ('raw' MIME) and {name, value} header lists: the same rule (via recipient.message_recipients)
  S3  fail closed: no recipient field in the readback, no recipient configured, env and file that differ
  S4  a field DIFF and a recipient failure both print; the exit code stays 1
  S5  every recipient-bearing form at any depth: cc key (list, string), 'to' key with an extra address, 'recipients',
      cc_recipients, a headers dict (top level, under payload), toRecipients nested under payload or message,
      {'message': {...}} wrappers (no false 'recipient fields missing'), a header-list element without value, header
      names with whitespace, X-Original-To / Envelope-To / Delivered-To (raw and header list), null values, flags
      (isReply: false), addressDisplayNames shapes (address/email keys, dict, string, no address) and the sender's
      own entry (a sender different from the recipient)
  S6  --recipient-only: parsed and RAW (base64url) readbacks, missing fields, unconfigured recipient, usage
  D1  against main: a passing message prints exactly what main prints; a field DIFF with the right recipient too
"""
import base64, io, json, os, re, shutil, subprocess, sys, tarfile
from email.message import EmailMessage
from email import policy

I, W = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
_W0 = sys.argv[2] if len(sys.argv) > 2 else ""
_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if not os.path.isabs(_W0) or os.path.abspath(_W0) in (_REPO, os.path.dirname(_REPO), "/") or os.path.abspath(_W0).startswith(_REPO + os.sep):
    sys.exit("refusing workdir %r: give an absolute path outside the repository (it is deleted first)" % _W0)
shutil.rmtree(W, ignore_errors=True)
RUNDIR = os.path.join(W, "run")
IN = os.path.join(RUNDIR, "in")
os.makedirs(IN)
NODEF = os.path.join(W, "nodefault")
os.makedirs(NODEF)
PY = sys.executable
ADDR, EVIL = "user@example.invalid", "evil@example.invalid"
SUBJ = os.path.join(W, "subject.txt")
BODY = os.path.join(W, "body.txt")
open(SUBJ, "w").write("ID Reconciliation 07.12.2026")
open(BODY, "w").write("line one\nline two\n")


def ok(name, cond, detail=""):
    if not cond:
        print("CHECK %s FAILED%s" % (name, (": " + str(detail)[-2500:]) if detail else ""))
        sys.exit(1)
    print("CHECK %s OK" % name)


def parsed(**over):
    m = {"id": "m1", "threadId": "t1", "subject": "ID Reconciliation 07.12.2026", "plaintextBody": "line one\nline two\n",
         "sender": ADDR, "toRecipients": [ADDR], "addressDisplayNames": [{"displayName": "Run", "emailAddress": ADDR}]}
    for k, v in over.items():
        if v is None:
            m.pop(k, None)
        else:
            m[k] = v
    return m


def raw(headers):
    e = EmailMessage()
    e["Subject"] = "ID Reconciliation 07.12.2026"
    e.set_content("line one\nline two\n")
    b = headers.encode() + b"\r\n" + e.as_bytes(policy=policy.SMTP)
    return {"id": "m2", "raw": base64.urlsafe_b64encode(b).decode(), "subject": "ID Reconciliation 07.12.2026",
            "plaintextBody": "line one\nline two\n"}


def sendcheck(tk, msg, env_extra=None, fields=("subject", "plaintextBody"), name="sent.json"):
    p = os.path.join(IN, name)
    json.dump(msg, open(p, "w"))
    e = dict(os.environ)
    e.pop("IDP_RECIPIENT", None)
    e.update(IDP_RUN_DIR=NODEF, IDP_RECIPIENT=ADDR)
    for k, v in (env_extra or {}).items():
        if v is None:
            e.pop(k, None)
        else:
            e[k] = v
    args = [{"subject": "subject=" + SUBJ, "plaintextBody": "plaintextBody=" + BODY}[f] for f in fields]
    r = subprocess.run([PY, os.path.join(tk, "run.py"), "sendcheck", p] + args, capture_output=True, text=True, env=e, cwd=W)
    return r.returncode, r.stdout + r.stderr


def passes(r):
    return r[0] == 0 and "SENDCHECK OK: 2 field(s)" in r[1] and "SENDCHECK FAIL" not in r[1]


def fails(r, frag=""):
    return r[0] == 1 and "SENDCHECK FAIL: recipient " in r[1] and frag in r[1] and "SENDCHECK OK" not in r[1]


# ======================================================================= S1 parsed readback
ok("s1_right_recipient_passes", passes(sendcheck(I, parsed())), sendcheck(I, parsed()))
ok("s1_uppercase_passes", passes(sendcheck(I, parsed(toRecipients=[ADDR.upper()], addressDisplayNames=[{"emailAddress": ADDR.upper()}]))))
ok("s1_display_name_form_passes", passes(sendcheck(I, parsed(toRecipients=["Run <%s>" % ADDR]))))
ok("s1_empty_cc_bcc_lists_pass", passes(sendcheck(I, parsed(ccRecipients=[], bccRecipients=[]))))
ok("s1_to_string_passes", passes(sendcheck(I, parsed(toRecipients=ADDR))))
S1 = {"other_address": (parsed(toRecipients=[EVIL], addressDisplayNames=[{"emailAddress": EVIL}]), "not the configured recipient"),
      "cc": (parsed(ccRecipients=[EVIL]), "ccRecipients carries a recipient"), "bcc": (parsed(bccRecipients=[EVIL]), "bccRecipients carries a recipient"),
      "cc_same_address": (parsed(ccRecipients=[ADDR]), "ccRecipients carries a recipient"),
      "two_to": (parsed(toRecipients=[ADDR, EVIL]), "2 addresses in toRecipients"), "two_to_same": (parsed(toRecipients=[ADDR, ADDR]), "2 addresses in toRecipients"),
      "empty_to": (parsed(toRecipients=[]), "toRecipients carries no address"), "to_numeric": (parsed(toRecipients=5), "recipient fields missing"),
      "injected": (parsed(toRecipients=["%s\r\nBcc: %s" % (ADDR, EVIL)]), ""), "reply_to_key": (parsed(replyTo=EVIL), "replyTo carries a recipient"),
      "resent_key": (parsed(resentToRecipients=[EVIL]), "carries a recipient"),
      "display_names_other": (parsed(addressDisplayNames=[{"emailAddress": ADDR}, {"emailAddress": EVIL}]), "addressDisplayNames"),
      "quoted_local": (parsed(toRecipients=['"x y"@evil.example.invalid']), ""), "ip_literal": (parsed(toRecipients=["u@[192.0.2.1]"]), "")}
g = {k: sendcheck(I, m) for k, (m, frag) in S1.items()}
ok("s1_parsed_failures", all(fails(g[k], S1[k][1]) for k in S1), {k: g[k] for k in S1 if not fails(g[k], S1[k][1])})

# ======================================================================= S2 raw and header lists
ok("s2_raw_right_passes", passes(sendcheck(I, raw("To: %s" % ADDR))))
S2 = {"raw_cc": raw("To: %s\r\nCc: %s" % (ADDR, EVIL)), "raw_two_to": raw("To: %s\r\nTo: %s" % (ADDR, EVIL)),
      "raw_quoted": raw('To: <%s>, "x y"@evil.example.invalid' % ADDR), "raw_reply_to": raw("To: %s\r\nReply-To: %s" % (ADDR, EVIL)),
      "raw_other": raw("To: %s" % EVIL), "raw_no_to": raw("From: %s" % ADDR)}
g = {k: sendcheck(I, m) for k, m in S2.items()}
ok("s2_raw_failures", all(fails(r, "(raw message)") for r in g.values()), {k: r for k, r in g.items() if not fails(r, "(raw message)")})
hdr = parsed(toRecipients=None, addressDisplayNames=None, payload={"headers": [{"name": "To", "value": ADDR}, {"name": "Subject", "value": "x"}]})
ok("s2_header_list_right_passes", passes(sendcheck(I, hdr)))
hdr2 = parsed(toRecipients=None, addressDisplayNames=None,
              payload={"headers": [{"name": "To", "value": ADDR}, {"name": "To", "value": EVIL}]})
hdr3 = parsed(toRecipients=None, addressDisplayNames=None, payload={"headers": [{"name": "To", "value": ADDR}, {"name": "Bcc", "value": EVIL}]})
ok("s2_header_list_failures", fails(sendcheck(I, hdr2), "2 To headers") and fails(sendcheck(I, hdr3), "Bcc header carries a recipient (payload.headers)"))
ok("s2_header_list_and_fields_disagree", fails(sendcheck(I, parsed(payload={"headers": [{"name": "To", "value": EVIL}]}))))

# ======================================================================= S3 fail closed
nof = parsed(toRecipients=None, addressDisplayNames=None, payload={"headers": [{"name": "Subject", "value": "x"}]})
ok("s3_missing_fields_fail_closed", fails(sendcheck(I, nof), "recipient fields missing"), sendcheck(I, nof))
ok("s3_unconfigured_fails_closed", fails(sendcheck(I, parsed(), {"IDP_RECIPIENT": None}), "no recipient configured"))
open(os.path.join(IN, "recipient.txt"), "w").write(ADDR)
ok("s3_configured_by_file_passes", passes(sendcheck(I, parsed(), {"IDP_RECIPIENT": None})))
ok("s3_env_and_file_differ_fail", fails(sendcheck(I, parsed(), {"IDP_RECIPIENT": EVIL}), "recipient env and file differ"))
os.remove(os.path.join(IN, "recipient.txt"))

# ======================================================================= S4 both failures print
m4 = parsed(toRecipients=[EVIL], plaintextBody="line one\nline 2 edited\n", addressDisplayNames=None)
r4 = sendcheck(I, m4)
ok("s4_field_and_recipient_failures", r4[0] == 1 and "plaintextBody: DIFF" in r4[1] and "SENDCHECK FAIL: recipient " in r4[1]
   and "SENDCHECK FAIL: 1 of 2 field(s) differ" in r4[1], r4)

# ======================================================================= S5 every form, any depth
SND = "sender@example.invalid"
bare = dict(toRecipients=None, addressDisplayNames=None)
S5P = {"to_key_plain": parsed(to=ADDR, **bare), "recipients_key": parsed(recipients=[ADDR], **bare),
       "headers_dict_top": parsed(headers={"To": ADDR, "Subject": "x"}, **bare),
       "headers_dict_payload": parsed(payload={"headers": {"To": ADDR}}, **bare),
       "wrapped_message": {"message": parsed()}, "wrapped_payload": {"message": {"payload": parsed()}},
       "null_values": parsed(ccRecipients=None, bccRecipients=None, replyTo=None, to=None) | {"ccRecipients": None, "replyTo": None},
       "flags_ignored": parsed(isReply=False, recipientCount=1, hasCc=False),
       "adn_address_key": parsed(addressDisplayNames=[{"address": ADDR}]), "adn_email_key": parsed(addressDisplayNames=[{"email": ADDR}]),
       "adn_null": parsed() | {"addressDisplayNames": None},
       "sender_other_entry_skipped": parsed(sender="Sender <%s>" % SND, addressDisplayNames=[{"emailAddress": SND.upper()}, {"emailAddress": ADDR}]),
       "raw_x_original_to_same": raw("To: %s\r\nX-Original-To: %s" % (ADDR, ADDR))}
g = {k: sendcheck(I, m) for k, m in S5P.items()}
ok("s5_forms_that_pass", all(passes(r) for r in g.values()), {k: r for k, r in g.items() if not passes(r)})
S5F = {"cc_key_list": (parsed(cc=[EVIL]), "cc carries a recipient"), "cc_key_string": (parsed(cc=EVIL), "cc carries a recipient"),
       "cc_key_same": (parsed(Cc=ADDR), "Cc carries a recipient"),
       "to_key_extra": (parsed(to="%s, %s" % (ADDR, EVIL), **bare), "2 addresses in To (exactly one is allowed) (to)"),
       "to_key_two_strings": (parsed(to=[ADDR, EVIL], **bare), "2 addresses in to"),
       "recipients_key_extra": (parsed(recipients=[ADDR, EVIL]), "2 addresses in recipients"),
       "recipients_key_other": (parsed(recipients=[{"email": EVIL}]), "not the configured recipient (recipients)"),
       "cc_recipients": (parsed(cc_recipients=[EVIL]), "cc_recipients carries a recipient"),
       "bcc_dash": (parsed(**{"Bcc-Recipients": [EVIL]}), "carries a recipient"),
       "reply_to_snake": (parsed(reply_to=EVIL), "reply_to carries a recipient"),
       "x_original_to_key": (parsed(xOriginalTo=EVIL), "not the configured recipient"),
       "delivered_to_key": (parsed(**{"Delivered-To": EVIL}), "not the configured recipient"),
       "headers_dict_top_cc": (parsed(headers={"To": ADDR, "Cc": EVIL}, **bare), "headers.Cc carries a recipient"),
       "headers_dict_payload_bcc": (parsed(payload={"headers": {"To": ADDR, "Bcc": EVIL}}, **bare), "payload.headers.Bcc carries a recipient"),
       "headers_dict_top_other": (parsed(headers={"To": EVIL}, **bare), "not the configured recipient (headers.To)"),
       "nested_payload_to": (parsed(payload={"toRecipients": [EVIL]}), "payload.toRecipients"),
       "nested_message_to": ({"message": parsed(toRecipients=[EVIL])}, "message.toRecipients"),
       "nested_message_cc": ({"message": parsed(ccRecipients=[EVIL])}, "message.ccRecipients carries a recipient"),
       "deep_payload_cc": ({"message": {"payload": {"parts": [{"headers": [{"name": "Cc", "value": EVIL}]}]}}, "toRecipients": [ADDR]}, "(message.payload.parts.headers)"),
       "list_element_no_value": (parsed(payload={"headers": [{"name": "To", "value": ADDR}, {"name": "Cc"}]}), "header Cc without a value"),
       "list_element_null_value": (parsed(payload={"headers": [{"name": "To", "value": ADDR}, {"name": "Bcc", "value": None}]}), "without a value"),
       "header_dict_no_value": (parsed(payload={"header": {"name": "To"}}), "header To without a value"),
       "list_name_ws_cc": (parsed(payload={"headers": [{"name": "To", "value": ADDR}, {"name": "Cc ", "value": EVIL}]}), "header name with whitespace"),
       "list_name_ws_to": (parsed(payload={"headers": [{"name": "To", "value": ADDR}, {"name": "To ", "value": EVIL}]}), "header name with whitespace"),
       "list_name_tab_bcc": (parsed(payload={"headers": [{"name": "To", "value": ADDR}, {"name": "Bcc\t", "value": EVIL}]}), "header name with whitespace"),
       "list_resent": (parsed(payload={"headers": [{"name": "To", "value": ADDR}, {"name": "Resent-Cc", "value": EVIL}]}), "Resent-Cc header carries"),
       "list_delivered_to": (parsed(payload={"headers": [{"name": "To", "value": ADDR}, {"name": "Delivered-To", "value": EVIL}]}), "Delivered-To header"),
       "raw_x_original_to": (raw("To: %s\r\nX-Original-To: %s" % (ADDR, EVIL)), "raw X-Original-To"),
       "raw_envelope_to": (raw("To: %s\r\nEnvelope-To: %s" % (ADDR, EVIL)), "raw Envelope-To"),
       "raw_delivered_to": (raw("To: %s\r\nDelivered-To: %s" % (ADDR, EVIL)), "raw Delivered-To"),
       "raw_ws_cc": (raw("To: %s\r\nCc : %s" % (ADDR, EVIL)), "malformed header line"),
       "raw_ws_second_to": (raw("To: %s\r\nTo : %s" % (ADDR, EVIL)), "malformed header line"),
       "adn_dict": (parsed(addressDisplayNames={"emailAddress": ADDR}), "unknown addressDisplayNames shape"),
       "adn_string": (parsed(addressDisplayNames=ADDR), "unknown addressDisplayNames shape"),
       "adn_no_address": (parsed(addressDisplayNames=[{"displayName": "Run"}]), "unknown addressDisplayNames shape"),
       "adn_other_address_key": (parsed(addressDisplayNames=[{"address": EVIL}]), "addressDisplayNames carries another address"),
       "sender_other_but_third_entry": (parsed(sender=SND, addressDisplayNames=[{"emailAddress": SND}, {"emailAddress": EVIL}]),
                                        "addressDisplayNames carries another address"),
       "sender_other_no_skip_of_evil": (parsed(sender=SND, addressDisplayNames=[{"emailAddress": EVIL}]), "addressDisplayNames carries another address")}
g = {k: sendcheck(I, m) for k, (m, frag) in S5F.items()}
ok("s5_forms_that_fail", all(fails(g[k], S5F[k][1]) for k in S5F), {k: g[k] for k in S5F if not fails(g[k], S5F[k][1])})
ok("s5_wrapped_is_not_missing", passes(sendcheck(I, {"message": raw("To: %s" % ADDR)})) and
   fails(sendcheck(I, {"message": nof}), "recipient fields missing"))


# ======================================================================= S6 --recipient-only
def rconly(tk, msg, env_extra=None, extra=()):
    p = os.path.join(IN, "sent_9.json")
    json.dump(msg, open(p, "w"))
    e = dict(os.environ)
    e.update(IDP_RUN_DIR=NODEF, IDP_RECIPIENT=ADDR)
    for k, v in (env_extra or {}).items():
        if v is None:
            e.pop(k, None)
        else:
            e[k] = v
    r = subprocess.run([PY, os.path.join(tk, "run.py"), "sendcheck", p, "--recipient-only"] + list(extra),
                       capture_output=True, text=True, env=e, cwd=W)
    return r.returncode, r.stdout + r.stderr


rawonly = {"id": "m3", "raw": raw("To: %s" % ADDR)["raw"]}     # a RAW readback: no subject or body fields
ok("s6_parsed_passes", rconly(I, parsed()) == (0, "SENDCHECK OK: recipient\n"), rconly(I, parsed()))
ok("s6_raw_passes", rconly(I, rawonly) == (0, "SENDCHECK OK: recipient\n"), rconly(I, rawonly))
ok("s6_raw_wrapped_passes", rconly(I, {"message": rawonly}) == (0, "SENDCHECK OK: recipient\n"))
r6 = rconly(I, {"id": "m4", "raw": raw("To: %s\r\nBcc: %s" % (ADDR, EVIL))["raw"]})
ok("s6_raw_bcc_fails", r6[0] == 1 and r6[1].startswith("SENDCHECK FAIL: recipient Bcc header carries a recipient (raw message)"), r6)
r6 = rconly(I, {"id": "m5", "subject": "x"})
ok("s6_missing_fields_fail", r6[0] == 1 and r6[1].startswith("SENDCHECK FAIL: recipient recipient fields missing"), r6)
r6 = rconly(I, parsed(), {"IDP_RECIPIENT": None})
ok("s6_unconfigured_fails", r6[0] == 1 and r6[1].startswith("SENDCHECK FAIL: recipient no recipient configured"), r6)
r6 = rconly(I, parsed(), extra=["subject=" + SUBJ])
ok("s6_with_field_arguments_is_usage", r6[0] == 2 and "usage" in r6[1], r6)

# ======================================================================= D1 against main
MAIN = None
for ref in ("origin/main", "main"):
    a_ = subprocess.run(["git", "-C", _REPO, "archive", ref, "idp/idp"], capture_output=True)
    if a_.returncode == 0 and a_.stdout:
        MAIN = os.path.join(W, "main_tree", "idp", "idp")
        os.makedirs(MAIN)
        with tarfile.open(fileobj=io.BytesIO(a_.stdout)) as tf:
            for m in tf.getmembers():
                if m.isfile() and m.name.startswith("idp/idp/") and m.name.endswith(".py") and "/" not in m.name[8:]:
                    t = re.sub(r"[A-Za-z0-9._%+-]+@gmail\.com", ADDR, tf.extractfile(m).read().decode("utf-8"))
                    open(os.path.join(MAIN, m.name[8:]), "w", encoding="utf-8").write(t)
        break
if MAIN:
    cases = {"pass": parsed(), "pass_raw": raw("To: %s" % ADDR),
             "field_diff": parsed(plaintextBody="line one\nline 2 edited\n"), "missing_field": parsed(subject=None)}
    diff = [(k, sendcheck(MAIN, m), sendcheck(I, m)) for k, m in cases.items()]
    bad = [d for d in diff if d[1] != d[2]]
    print("DIFF vs %s: %d sendcheck cases compared, %d differences" % (ref, len(diff), len(bad)))
    ok("d1_same_as_main_with_the_right_recipient", not bad, bad)
else:
    print("SKIP d1: no main ref")

print("SENDCHECK RECIPIENT TESTS OK")
