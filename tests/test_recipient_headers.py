#!/usr/bin/env python3
"""Recipient headers checked strictly (07.12.2026): a message goes to the configured address and nobody else.
Synthetic addresses only (example.invalid).

Usage: test_recipient_headers.py <toolkit idp/idp dir> <workdir>
Prints "CHECK <name> OK" per check; exit 1 on the first failure; "RECIPIENT HEADERS TESTS OK" at the end.

  H1  recipient.message_recipients: plain, display-name, encoded-word display name, folded and commented forms of the
      one address pass; a quoted local part, an IP literal, a second To header (even identical), any Cc, Bcc,
      Resent-To/-Cc/-Bcc, Reply-To or Apparently-To, a folded second address, an address hidden in a comment or an
      encoded word, group syntax, a trailing dot, a null byte, a long list, an empty address, no To, and header names
      with whitespace or a control character before the colon ('Cc : x', 'Bcc<TAB>: x', 'Resent-To : x', a second
      'To :'), parsed or in a built header list: all fail;
      uppercase passes only where the checker folds case
  H2  draft_relay.py, verify_handout.py, verify_part.py: the same cases end to end (exit code and message)
  D1  against main: ordinary messages (right address, another address, cc, bcc, display name, uppercase) give the
      same stdout and exit code; the bypasses that main let through now fail
"""
import base64, hashlib, json, os, shutil, subprocess, sys
import email
from email import policy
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
ADDR, EVIL = "user@example.invalid", "evil@example.invalid"

import recipient  # noqa: E402


def ok(name, cond, detail=""):
    if not cond:
        print("CHECK %s FAILED%s" % (name, (": " + str(detail)[-2500:]) if detail else ""))
        sys.exit(1)
    print("CHECK %s OK" % name)


DOCX = b"PK\x03\x04synthetic docx bytes" * 20


def base_bytes():
    m = EmailMessage()
    m["Subject"] = "synthetic"
    m.set_content("Synthetic body line one\nline two\n")
    m.add_alternative("<p>Synthetic handout text</p>", subtype="html")
    m.add_attachment(DOCX, maintype="application", subtype="vnd.openxmlformats-officedocument.wordprocessingml.document",
                     filename="part1.docx")
    return m.as_bytes(policy=policy.SMTP)


BASE = base_bytes()


def raw_with(headers):
    """The synthetic message with these header lines (CRLF-separated, as written) in front."""
    return headers.encode("utf-8", "surrogateescape") + b"\r\n" + BASE


L = ", ".join("u%d@example.invalid" % k for k in range(500))
PASS = {"plain": "To: %s" % ADDR, "display": 'To: "User Name" <%s>' % ADDR, "encoded_ok": "To: =?utf-8?q?User?= <%s>" % ADDR,
        "folded_ok": 'To: "User"\r\n <%s>' % ADDR, "comment_ok": "To: %s (the run)" % ADDR, "empty_cc": "To: %s\r\nCc: " % ADDR}
FAIL = {"quoted_local": 'To: <%s>, "x y"@evil.example.invalid' % ADDR, "ip_literal": "To: %s, u@[192.0.2.1]" % ADDR,
        "second_to": "To: %s\r\nTo: %s" % (ADDR, EVIL), "second_to_same": "To: %s\r\nTo: %s" % (ADDR, ADDR),
        "two_cc": "To: %s\r\nCc: %s\r\nCc: %s" % (ADDR, ADDR, EVIL), "two_bcc": "To: %s\r\nBcc: %s\r\nBcc: %s" % (ADDR, ADDR, EVIL),
        "resent_to": "To: %s\r\nResent-To: %s" % (ADDR, EVIL), "resent_cc": "To: %s\r\nResent-Cc: %s" % (ADDR, EVIL),
        "resent_bcc": "To: %s\r\nResent-Bcc: %s" % (ADDR, EVIL), "reply_to": "To: %s\r\nReply-To: %s" % (ADDR, EVIL),
        "apparently_to": "To: %s\r\nApparently-To: %s" % (ADDR, EVIL), "folded_second": "To: %s,\r\n\t%s" % (ADDR, EVIL),
        "comment_hides": "To: %s (%s)" % (ADDR, EVIL), "encoded_hides": "To: =?utf-8?q?evil=40example=2Einvalid?= <%s>" % ADDR,
        "at_in_name": 'To: "x@" <%s>' % ADDR, "group": "To: undisclosed-recipients:;", "bcc_group": "To: %s\r\nBcc: undisclosed-recipients:;" % ADDR,
        "trailing_dot": "To: %s." % ADDR, "null_byte": "To: %s\x00%s" % (ADDR, EVIL), "long_list": "To: %s, %s" % (ADDR, L),
        "empty_address": "To: <>", "no_to": "From: sender@example.invalid", "cc_upper_same": "To: %s\r\nCC: %s" % (ADDR, ADDR.upper()),
        # header names with whitespace before the colon (the parser leaves these lines in the body; fail closed)
        "ws_cc": "To: %s\r\nCc : %s" % (ADDR, EVIL), "ws_bcc_tab": "To: %s\r\nBcc\t: %s" % (ADDR, EVIL),
        "ws_resent_to": "To: %s\r\nResent-To : %s" % (ADDR, EVIL), "ws_resent_cc": "To: %s\r\nResent-Cc\t: %s" % (ADDR, EVIL),
        "ws_resent_bcc": "To: %s\r\nResent-Bcc : %s" % (ADDR, EVIL), "ws_second_to": "To: %s\r\nTo : %s" % (ADDR, EVIL),
        "ws_second_to_same": "To: %s\r\nTo : %s" % (ADDR, ADDR), "ws_first_to": "To : %s" % ADDR,
        "ctl_name": "To: %s\r\nC\x01c: %s" % (ADDR, EVIL)}
UPPER = "To: %s" % ADDR.upper()

# ======================================================================= H1 the rule
def parsed(h):
    return email.message_from_bytes(raw_with(h), policy=policy.default)


g = {k: recipient.message_recipients(parsed(h), ADDR, True) for k, h in PASS.items()}
ok("h1_one_address_forms_pass", all(v == (True, None) for v in g.values()), g)
g = {k: recipient.message_recipients(parsed(h), ADDR, True) for k, h in FAIL.items()}
ok("h1_bypasses_and_odd_forms_fail", all(v[0] is False and v[1] for v in g.values()), {k: v for k, v in g.items() if v[0]})
ok("h1_uppercase_follows_case_handling", recipient.message_recipients(parsed(UPPER), ADDR, True) == (True, None)
   and recipient.message_recipients(parsed(UPPER), ADDR, False)[0] is False)
ok("h1_no_recipient_fails", recipient.message_recipients(parsed(PASS["plain"]), None)[0] is False)


def built(names):
    """A message whose header list holds these (name, value) pairs as given (names with whitespace or control
    characters included), as a header list rebuilt from another source could."""
    m = EmailMessage(policy=policy.default)
    m._headers.extend(names)
    return m


WS = {"cc": [("To", ADDR), ("Cc ", EVIL)], "bcc_tab": [("To", ADDR), ("Bcc\t", EVIL)], "resent_to": [("To", ADDR), (" Resent-To", EVIL)],
      "resent_cc": [("To", ADDR), ("Resent-Cc ", EVIL)], "resent_bcc": [("To", ADDR), ("Resent-Bcc\t", EVIL)],
      "second_to": [("To", ADDR), ("To ", EVIL)], "second_to_same": [("To", ADDR), ("To ", ADDR)], "only_to": [("To ", ADDR)],
      "other_name": [("To", ADDR), ("X-Note ", "x")], "ctl": [("To", ADDR), ("C\x01c", EVIL)]}
g = {k: recipient.message_recipients(built(v), ADDR, True) for k, v in WS.items()}
ok("h1_header_names_with_whitespace_fail_closed", all(v[0] is False and "header name" in v[1] for v in g.values()), g)
ok("h1_built_plain_passes", recipient.message_recipients(built([("To", ADDR), ("Subject", "s")]), ADDR, True) == (True, None))
g = {k: recipient.message_recipients(parsed(FAIL[k]), ADDR, True)[1] for k in FAIL if k.startswith(("ws_", "ctl_"))}
ok("h1_parsed_whitespace_names_fail_as_malformed", all(v and "malformed header line" in v for v in g.values()), g)

# ======================================================================= H2 end to end
HOME = os.path.join(W, "home")
TDIR = os.path.join(HOME, ".claude", "projects", "synthetic")
os.makedirs(TDIR)
RUN = os.path.join(W, "run")
OUT = os.path.join(RUN, "out")
os.makedirs(os.path.join(OUT, "parts"))
os.makedirs(os.path.join(RUN, "in"))
NODEF = os.path.join(W, "nodefault")
os.makedirs(NODEF)
open(os.path.join(OUT, "body.txt"), "w").write("Synthetic body line one\nline two\n")
open(os.path.join(OUT, "handout.html"), "w").write("<p>Synthetic handout text</p>")
json.dump({"parts": [{"n": 1, "filename": "part1.docx", "sha256": hashlib.sha256(DOCX).hexdigest(), "bytes": len(DOCX)}]},
          open(os.path.join(OUT, "parts", "manifest.json"), "w"))
ORD = {"ordinary_ok": "To: %s" % ADDR, "ordinary_wrong": "To: %s" % EVIL, "ordinary_cc": "To: %s\r\nCc: %s" % (ADDR, EVIL),
       "ordinary_bcc": "To: %s\r\nBcc: %s" % (ADDR, EVIL), "ordinary_display": 'To: "User Name" <%s>' % ADDR, "ordinary_upper": UPPER}
ALL = dict(PASS, **FAIL, **ORD)
IDS = {k: "synthhdr-%s-9c2e" % k for k in ALL}
with open(os.path.join(TDIR, "t.jsonl"), "w") as f:
    for k, h in ALL.items():
        raw = base64.urlsafe_b64encode(raw_with(h)).decode()
        f.write(json.dumps({"message": {"content": [{"type": "tool_result", "content": json.dumps({"id": IDS[k], "raw": raw})}]}}) + "\n")


def checker(tk, which, k):
    e = dict(os.environ)
    e.update(HOME=HOME, IDP_RUN_DIR=NODEF, IDP_RECIPIENT=ADDR)
    args = {"draft_relay": ["draft_relay.py", "msg", IDS[k], os.path.join(OUT, "body.txt"), "body"],
            "verify_handout": ["verify_handout.py", OUT, IDS[k], "handout.html"],
            "verify_part": ["verify_part.py", OUT, "1", IDS[k]]}[which]
    r = subprocess.run([PY, os.path.join(tk, args[0])] + args[1:], capture_output=True, text=True, env=e, cwd=W)
    return r.returncode, r.stdout + r.stderr


MATCH = {"draft_relay": "MATCH msg body", "verify_handout": "handout MATCH", "verify_part": "part1 MATCH"}
MISM = {"draft_relay": "MISMATCH (recipients", "verify_handout": "handout MISMATCH: recipients", "verify_part": "part1 MISMATCH (recipients"}
res = {w: {k: checker(I, w, k) for k in ALL} for w in MATCH}
for w, r in res.items():
    ok("h2_%s_passes" % w, all(r[k][0] == 0 and MATCH[w] in r[k][1] for k in list(PASS) + ["ordinary_ok", "ordinary_display"]),
       {k: r[k] for k in PASS if r[k][0] != 0})
    ok("h2_%s_fails_closed" % w, all(r[k][0] == 1 and MISM[w] in r[k][1] and MATCH[w] not in r[k][1] for k in FAIL),
       {k: r[k] for k in FAIL if r[k][0] != 1 or MISM[w] not in r[k][1]})
    up_ok = w != "verify_handout"   # verify_handout compares case-sensitively, as on main
    ok("h2_%s_uppercase" % w, (r["ordinary_upper"][0] == 0) == up_ok, r["ordinary_upper"])
    ok("h2_%s_ordinary_failures" % w, all(r[k][0] == 1 and MISM[w] in r[k][1] for k in ("ordinary_wrong", "ordinary_cc", "ordinary_bcc")),
       {k: r[k] for k in ("ordinary_wrong", "ordinary_cc", "ordinary_bcc")})

# ======================================================================= D1 against main
import io, re, tarfile  # noqa: E402
MAIN = None
for ref in ("origin/main", "main"):
    a_ = subprocess.run(["git", "-C", _REPO, "archive", ref, "idp/idp"], capture_output=True)
    if a_.returncode == 0 and a_.stdout:
        MAIN = os.path.join(W, "main_tree", "idp", "idp")
        os.makedirs(MAIN)
        with tarfile.open(fileobj=io.BytesIO(a_.stdout)) as tf:
            for m in tf.getmembers():
                if m.isfile() and m.name.startswith("idp/idp/") and m.name.endswith(".py") and "/" not in m.name[8:]:
                    t = tf.extractfile(m).read().decode("utf-8")
                    t = re.sub(r"[A-Za-z0-9._%+-]+@gmail\.com", ADDR, t)   # an older main's literal, replaced in memory
                    open(os.path.join(MAIN, m.name[8:]), "w", encoding="utf-8").write(t)
        break
if MAIN:
    diff, bypass = [], {}
    for w in MATCH:
        for k in ORD:
            m, b = checker(MAIN, w, k), checker(I, w, k)
            if m != b:
                diff.append((w, k, m, b))
        bypass[w] = sorted(k for k in FAIL if checker(MAIN, w, k)[0] == 0)
    print("DIFF vs %s: %d ordinary checks compared, %d differences; bypasses main let through and now fail: %s"
          % (ref, len(MATCH) * len(ORD), len(diff), {w: len(v) for w, v in bypass.items()}))
    print("main let through: %s" % sorted(set().union(*bypass.values())))
    ok("d1_ordinary_identical_vs_main", not diff, diff[:3])
    ok("d1_known_bypasses_existed_on_main", all({"quoted_local", "ip_literal", "second_to"} <= set(v) for v in bypass.values()), bypass)
else:
    print("SKIP d1: no main ref")

print("RECIPIENT HEADERS TESTS OK")
