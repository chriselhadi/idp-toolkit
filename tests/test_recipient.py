#!/usr/bin/env python3
"""The allowed recipient comes from configuration, never from the code (Chris, 06.12.2026). Synthetic addresses only.

Usage: test_recipient.py <toolkit idp/idp dir> <workdir>
Prints "CHECK <name> OK" per check; exit 1 on the first failure; "RECIPIENT TESTS OK" at the end.

  R1  recipient.configured: from IDP_RECIPIENT, from in/recipient.txt in the run dir; env and file must agree (they
      differ: fail closed); an empty env value fails closed even with a valid file; ONLY the named run dir is read
      (a file elsewhere is not); cwd and IDP_RUN_DIR only without a run dir; a file that cannot be read fails
      closed; nothing configured or a value that is not one plain address fails closed
  R2  draft_relay.py, verify_handout.py, verify_part.py: a message to the configured address passes; to another
      address, with a cc or a bcc, it fails as before; with no recipient configured or an invalid one, it fails with
      "no recipient configured"; configured by file it passes; env and file that differ fail; a file outside the
      run dir is not read
  R3  preflight.py: configured, the INFO recipients line names it and its source and PREFLIGHT OK; not configured,
      env and file that differ, or an invalid value: a FAIL line and PREFLIGHT FAILED (exit 1)
  R4  no address at gmail.com, lau.edu or laumcrh.com anywhere in the toolkit, tests or docs
  D1  against main's code with its literal replaced by the same synthetic address: identical stdout and exit codes
"""
import base64, hashlib, json, os, re, shutil, subprocess, sys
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
ADDR, OTHER = "user@example.invalid", "other@example.invalid"

import recipient  # noqa: E402


def ok(name, cond, detail=""):
    if not cond:
        print("CHECK %s FAILED%s" % (name, (": " + str(detail)[-2500:]) if detail else ""))
        sys.exit(1)
    print("CHECK %s OK" % name)


# ======================================================================= R1 the helper
NODEF = os.path.join(W, "nodefault")     # stands in for /tmp/idp: empty, so nothing is found there
os.makedirs(NODEF)
RUN = os.path.join(W, "run")
os.makedirs(os.path.join(RUN, "in"))
os.makedirs(os.path.join(RUN, "out"))
CWD = os.path.join(W, "cwd")
os.makedirs(CWD)
saved = dict(os.environ)


def env(**kw):
    os.environ.clear(); os.environ.update(saved)
    os.environ.pop("IDP_RECIPIENT", None)
    os.environ["IDP_RUN_DIR"] = NODEF
    for k, v in kw.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v


def write_file(v):
    p = os.path.join(RUN, "in", "recipient.txt")
    if v is None:
        if os.path.exists(p):
            os.remove(p)
    else:
        open(p, "w").write(v)


os.chdir(CWD)
env(IDP_RECIPIENT=" %s \n" % ADDR); write_file(None)
ok("r1_from_env", recipient.allowed(RUN) == (ADDR, None))
env(); write_file(ADDR + "\n")
ok("r1_from_file", recipient.allowed(RUN) == (ADDR, None))
env(IDP_RECIPIENT=OTHER); write_file(ADDR)
a, why = recipient.allowed(RUN)
ok("r1_env_and_file_differ_fail_closed", a is None and "recipient env and file differ" in why, why)
env(IDP_RECIPIENT=ADDR.upper()); write_file(ADDR + "\n")
a, src, why = recipient.configured(RUN)
ok("r1_env_and_file_agree", a == ADDR.upper() and why is None and src.startswith("IDP_RECIPIENT, same as ") and src.endswith("recipient.txt"), (a, src, why))
env(IDP_RECIPIENT=""); write_file(ADDR)
a, why = recipient.allowed(RUN)
ok("r1_empty_env_with_valid_file_fails_closed", a is None and "the value in IDP_RECIPIENT is not one plain address" in why, why)
env(); write_file(None)
a, why = recipient.allowed(RUN)
ok("r1_missing_fails_closed", a is None and why.startswith("no recipient configured"), why)
bad = {}
for v in ("%s, %s" % (ADDR, OTHER), "%s %s" % (ADDR, OTHER), "<%s>" % ADDR, "user name@example.invalid", "", "user@@example.invalid",
          "Name <%s>" % ADDR, "%s;%s" % (ADDR, OTHER), "user@localhost"):
    env(IDP_RECIPIENT=v)
    bad[v] = recipient.allowed(RUN)
    env(); write_file(v)
    bad["file:" + v] = recipient.allowed(RUN)
ok("r1_invalid_fails_closed", all(x[0] is None and x[1].startswith("no recipient configured") for x in bad.values()), bad)
write_file(None)
env()
os.makedirs(os.path.join(NODEF, "in"))
open(os.path.join(NODEF, "in", "recipient.txt"), "w").write(ADDR)
os.makedirs(os.path.join(CWD, "in"))
open(os.path.join(CWD, "in", "recipient.txt"), "w").write(ADDR)
a, why = recipient.allowed(RUN)
ok("r1_named_run_dir_only", a is None and why.startswith("no recipient configured"), why)   # files elsewhere are not read
a, src, why = recipient.configured(None)
ok("r1_fallbacks_only_without_run_dir", a == ADDR and src == os.path.join(CWD, "in", "recipient.txt"), (a, src, why))
os.remove(os.path.join(CWD, "in", "recipient.txt"))
a, src, why = recipient.configured(None)
ok("r1_default_run_dir_last", a == ADDR and src == os.path.join(NODEF, "in", "recipient.txt"), (a, src, why))
os.remove(os.path.join(NODEF, "in", "recipient.txt"))
os.makedirs(os.path.join(RUN, "in", "recipient.txt"))   # exists but is a directory: cannot be read
a, why = recipient.allowed(RUN)
ok("r1_unreadable_file_fails_closed", a is None and "cannot be read" in why, why)
env(IDP_RECIPIENT=ADDR)
a, why = recipient.allowed(RUN)
ok("r1_unreadable_file_fails_even_with_env", a is None and "cannot be read" in why, why)
os.rmdir(os.path.join(RUN, "in", "recipient.txt"))
open(os.path.join(RUN, "in", "recipient.txt"), "wb").write(b"\xff\xfe user\x00@example.invalid")
a, why = recipient.allowed(RUN)
ok("r1_undecodable_file_fails_closed", a is None and why.startswith("no recipient configured"), why)
os.remove(os.path.join(RUN, "in", "recipient.txt"))
env()

# ======================================================================= R2 the three message checkers
HOME = os.path.join(W, "home")
TDIR = os.path.join(HOME, ".claude", "projects", "synthetic")
os.makedirs(TDIR)
DOCX = b"PK\x03\x04synthetic docx bytes" * 20
OUT = os.path.join(RUN, "out")
open(os.path.join(OUT, "body.txt"), "w").write("Synthetic body line one\nline two\n")
open(os.path.join(OUT, "handout.html"), "w").write("<p>Synthetic handout text</p>")
os.makedirs(os.path.join(OUT, "parts"))
json.dump({"parts": [{"n": 1, "filename": "part1.docx", "sha256": hashlib.sha256(DOCX).hexdigest(), "bytes": len(DOCX)}]},
          open(os.path.join(OUT, "parts", "manifest.json"), "w"))


def raw_message(to, cc=None, bcc=None):
    m = EmailMessage()
    m["To"] = to
    if cc:
        m["Cc"] = cc
    if bcc:
        m["Bcc"] = bcc
    m["Subject"] = "synthetic"
    m.set_content("Synthetic body line one\nline two\n")
    m.add_alternative("<p>Synthetic handout text</p>", subtype="html")
    m.add_attachment(DOCX, maintype="application", subtype="vnd.openxmlformats-officedocument.wordprocessingml.document",
                     filename="part1.docx")
    return base64.urlsafe_b64encode(m.as_bytes()).decode()


MSGS = {"synthmsg-ok-7f3a": raw_message(ADDR), "synthmsg-wrong-7f3a": raw_message(OTHER),
        "synthmsg-cc-7f3a": raw_message(ADDR, cc=OTHER), "synthmsg-bcc-7f3a": raw_message(ADDR, bcc=OTHER)}
with open(os.path.join(TDIR, "t.jsonl"), "w") as f:
    for mid, raw in MSGS.items():
        f.write(json.dumps({"message": {"content": [{"type": "tool_result", "content": json.dumps({"id": mid, "raw": raw})}]}}) + "\n")


def checker(tk, which, mid, extra_env=None):
    e = dict(saved)
    e.pop("IDP_RECIPIENT", None)
    e.update(HOME=HOME, IDP_RUN_DIR=NODEF)
    e.update(extra_env or {})
    args = {"draft_relay": ["draft_relay.py", "msg", mid, os.path.join(OUT, "body.txt"), "body"],
            "verify_handout": ["verify_handout.py", OUT, mid, "handout.html"],
            "verify_part": ["verify_part.py", OUT, "1", mid]}[which]
    r = subprocess.run([PY, os.path.join(tk, args[0])] + args[1:], capture_output=True, text=True, env=e, cwd=CWD)
    return r.returncode, r.stdout + r.stderr


PASS = {"draft_relay": "MATCH msg body", "verify_handout": "handout MATCH", "verify_part": "part1 MATCH"}
FAILW = {"draft_relay": "MISMATCH (recipients", "verify_handout": "handout MISMATCH: recipients", "verify_part": "part1 MISMATCH (recipients"}
res = {}
for w in PASS:
    E = {"IDP_RECIPIENT": ADDR}
    res[w] = {k: checker(I, w, "synthmsg-%s-7f3a" % k, E) for k in ("ok", "wrong", "cc", "bcc")}
    res[w]["missing"] = checker(I, w, "synthmsg-ok-7f3a")
    res[w]["invalid"] = checker(I, w, "synthmsg-ok-7f3a", {"IDP_RECIPIENT": "%s, %s" % (ADDR, OTHER)})
    write_file(ADDR)
    res[w]["file"] = checker(I, w, "synthmsg-ok-7f3a")
    res[w]["env_file_same"] = checker(I, w, "synthmsg-ok-7f3a", {"IDP_RECIPIENT": ADDR})
    res[w]["env_file_differ"] = checker(I, w, "synthmsg-ok-7f3a", {"IDP_RECIPIENT": OTHER})
    write_file(None)
    open(os.path.join(CWD, "in", "recipient.txt"), "w").write(ADDR)   # a file outside the named run dir is not read
    res[w]["file_elsewhere"] = checker(I, w, "synthmsg-ok-7f3a")
    os.remove(os.path.join(CWD, "in", "recipient.txt"))
for w, r in res.items():
    ok("r2_%s_right_address_passes" % w, r["ok"][0] == 0 and PASS[w] in r["ok"][1], r["ok"])
    ok("r2_%s_wrong_cc_bcc_fail" % w, all(r[k][0] == 1 and FAILW[w] in r[k][1] for k in ("wrong", "cc", "bcc")),
       {k: r[k] for k in ("wrong", "cc", "bcc")})
    ok("r2_%s_missing_and_invalid_fail_closed" % w, all(r[k][0] == 1 and "no recipient configured" in r[k][1] and PASS[w] not in r[k][1]
                                                         for k in ("missing", "invalid")), {k: r[k] for k in ("missing", "invalid")})
    ok("r2_%s_file_env_agree_differ" % w, r["file"][0] == 0 and r["env_file_same"][0] == 0 and r["env_file_differ"][0] == 1
       and "recipient env and file differ" in r["env_file_differ"][1], {k: r[k] for k in ("file", "env_file_same", "env_file_differ")})
    ok("r2_%s_file_outside_run_dir_not_read" % w, r["file_elsewhere"][0] == 1 and "no recipient configured" in r["file_elsewhere"][1],
       r["file_elsewhere"])

# ======================================================================= R3 preflight
TODAY = "2026-12-06"
PF = os.path.join(W, "pfrun", "out")
os.makedirs(os.path.join(PF, "state_parts"))
for f in ("delta2.html", "delta2.txt", "recap_email.txt"):
    open(os.path.join(PF, f), "w").write("synthetic\n")
json.dump({"date": TODAY, "n": 1, "full_sha256": "abc", "parts": [{"n": 1}]}, open(os.path.join(PF, "state_parts", "manifest.json"), "w"))
open(os.path.join(PF, "state_parts", "part1.txt"), "w").write("IDP-STATE %s part 1/1 sha256=abc\nx\n" % TODAY)


def preflight(tk, extra_env=None):
    e = dict(saved)
    e.pop("IDP_RECIPIENT", None)
    e.update(IDP_RUN_DIR=NODEF)
    e.update(extra_env or {})
    r = subprocess.run([PY, os.path.join(tk, "preflight.py"), PF, TODAY], capture_output=True, text=True, env=e, cwd=CWD)
    return r.returncode, r.stdout + r.stderr


rc, o = preflight(I, {"IDP_RECIPIENT": ADDR})
ok("r3_preflight_configured", rc == 0 and "PREFLIGHT OK" in o
   and "INFO recipients for delta, handout, recap (no archive email, P2): %s only (from IDP_RECIPIENT) (Chris" % ADDR in o, o)
os.makedirs(os.path.join(W, "pfrun", "in"))
open(os.path.join(W, "pfrun", "in", "recipient.txt"), "w").write(ADDR)
rc, o = preflight(I)
ok("r3_preflight_source_file", rc == 0 and "%s only (from %s)" % (ADDR, os.path.join(W, "pfrun", "in", "recipient.txt")) in o, o)
rc, o = preflight(I, {"IDP_RECIPIENT": OTHER})
ok("r3_preflight_env_file_differ", rc == 1 and "FAIL no recipient configured: recipient env and file differ" in o, o)
os.remove(os.path.join(W, "pfrun", "in", "recipient.txt"))
rc, o = preflight(I)
ok("r3_preflight_missing_fails", rc == 1 and "FAIL no recipient configured" in o and "PREFLIGHT FAILED: 1 check(s)" in o, o)
rc, o = preflight(I, {"IDP_RECIPIENT": "a@example.invalid b@example.invalid"})
ok("r3_preflight_invalid_fails", rc == 1 and "FAIL no recipient configured: the value in IDP_RECIPIENT is not one plain address" in o, o)

# ======================================================================= R4 no gmail.com address in the tree
hits = []
for root, dirs, files in os.walk(_REPO):
    dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")]
    for fn in files:
        p = os.path.join(root, fn)
        try:
            t = open(p, encoding="utf-8", errors="ignore").read()
        except OSError:
            continue
        if re.search(r"[A-Za-z0-9._%+-]+@(?:[A-Za-z0-9-]+\.)*(?:gmail\.com|lau\.edu|laumcrh\.com)\b", t, re.I):
            hits.append(os.path.relpath(p, _REPO))
ok("r4_no_real_domain_address_in_tree", not hits, hits)

# ======================================================================= D1 against main
import io, tarfile  # noqa: E402
MAIN, n = None, 0
for ref in ("origin/main", "main"):
    a_ = subprocess.run(["git", "-C", _REPO, "archive", ref, "idp/idp"], capture_output=True)
    if a_.returncode == 0 and a_.stdout:
        MAIN = os.path.join(W, "main_tree", "idp", "idp")
        os.makedirs(MAIN)
        with tarfile.open(fileobj=io.BytesIO(a_.stdout)) as tf:
            for m in tf.getmembers():
                if m.isfile() and m.name.startswith("idp/idp/") and m.name.endswith(".py") and "/" not in m.name[8:]:
                    t = tf.extractfile(m).read().decode("utf-8")
                    t2 = re.sub(r"[A-Za-z0-9._%+-]+@gmail\.com", ADDR, t)   # main's literal replaced in memory: never on disk
                    n += t != t2
                    open(os.path.join(MAIN, m.name[8:]), "w", encoding="utf-8").write(t2)
        break
if MAIN:
    # main before PR 48 carried a literal (replaced above by the same synthetic address); main after it reads the
    # configured recipient like this branch: either way both sides get IDP_RECIPIENT
    print("main %s: %d file(s) with a literal replaced" % (ref, n))
    same = []
    for w in PASS:
        for k in ("ok", "wrong", "cc", "bcc"):
            m = checker(MAIN, w, "synthmsg-%s-7f3a" % k, {"IDP_RECIPIENT": ADDR})
            b = checker(I, w, "synthmsg-%s-7f3a" % k, {"IDP_RECIPIENT": ADDR})
            same.append((w, k, m == b, m, b))
    pm, pb = preflight(MAIN, {"IDP_RECIPIENT": ADDR}), preflight(I, {"IDP_RECIPIENT": ADDR})
    pm = (pm[0], pm[1].replace(" only (from IDP_RECIPIENT) (Chris", " only (Chris"))   # the source note (PR 48) on either side
    pb = (pb[0], pb[1].replace(" only (from IDP_RECIPIENT) (Chris", " only (Chris"))
    same.append(("preflight", "configured", pm == pb, pm, pb))
    bad = [x for x in same if not x[2]]
    print("DIFF vs %s: %d recipient checks compared, %d differences" % (ref, len(same), len(bad)))
    ok("d1_identical_vs_main_when_configured", not bad, bad[:3])
else:
    print("SKIP d1: no main ref")

print("RECIPIENT TESTS OK")
