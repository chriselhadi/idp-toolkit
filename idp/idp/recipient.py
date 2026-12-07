#!/usr/bin/env python3
"""The one allowed recipient of the run's emails, from configuration, never from the code (no address in this repo).

  recipient.py [<run dir>]     prints the configured recipient, or "no recipient configured: ..." and exits 1

Sources: the environment variable IDP_RECIPIENT and the file in/recipient.txt in the run dir (the run writes it after
the spec step). When both are set they must agree. The file is looked for ONLY in the run dir the caller names
(draft_relay: the parent of the local file's folder; preflight, verify_handout, verify_part: the parent of <outdir>);
the current folder and IDP_RUN_DIR (default /tmp/idp) are tried only when no run dir can be derived. Each value is
stripped and must be one plain address (no comma, space, angle bracket or second '@'). FAIL CLOSED, never a default:
nothing configured, a value that is not one plain address (an empty env value too), a file that exists but cannot
be read, or env and file that differ. The callers then fail their recipient check with "no recipient configured".
"""
import os, re, sys

ENV = "IDP_RECIPIENT"
FILE = os.path.join("in", "recipient.txt")
DEFAULT_RUN_DIR = "/tmp/idp"   # IDP_RUN_DIR overrides it (tests point it at an empty folder)
PLAIN = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+$")
HINT = "set IDP_RECIPIENT or write the one recipient address to in/recipient.txt in the run dir"


def run_dirs(run_dir=None):
    """Where in/recipient.txt is looked for: ONLY the named run dir when the caller names one; the current folder,
    then IDP_RUN_DIR (default /tmp/idp), only when no run dir can be derived at all."""
    if run_dir:
        return [os.path.abspath(run_dir)]
    out = [os.getcwd(), os.environ.get("IDP_RUN_DIR") or DEFAULT_RUN_DIR]
    return list(dict.fromkeys(os.path.abspath(d) for d in out))


def configured(run_dir=None):
    """(address, source, None) when one plain address is configured, else (None, None, why). Fail closed: no default.
    The env value and the file value must agree when both are set; a file that exists but cannot be read, a value
    that is not one plain address (an empty env value included) or two values that differ all fail closed."""
    env = os.environ.get(ENV)
    path = next((os.path.join(d, FILE) for d in run_dirs(run_dir) if os.path.lexists(os.path.join(d, FILE))), None)
    fval = None
    if path is not None:
        try:
            fval = open(path, encoding="utf-8").read()
        except (OSError, UnicodeDecodeError) as e:
            return None, None, "no recipient configured: %s cannot be read (%s)" % (path, e.__class__.__name__)
    if env is None and fval is None:
        return None, None, "no recipient configured (%s)" % HINT
    for v, src in ((env, ENV), (fval, path)):
        if v is not None and not PLAIN.match(v.strip()):
            return None, None, "no recipient configured: the value in %s is not one plain address (%s)" % (src, HINT)
    if env is not None and fval is not None:
        if env.strip().lower() != fval.strip().lower():
            return None, None, "no recipient configured: recipient env and file differ (%s, %s)" % (ENV, path)
        return env.strip(), "%s, same as %s" % (ENV, path), None
    return (env.strip(), ENV, None) if env is not None else (fval.strip(), path, None)


def allowed(run_dir=None):
    """(address, None) when one plain address is configured, else (None, why)."""
    a, _, why = configured(run_dir)
    return a, why


# Every header that can carry a recipient of the message (07.12.2026). Only To may name one, and only the configured one.
RECIPIENT_HEADERS = ("To", "Cc", "Bcc", "Resent-To", "Resent-Cc", "Resent-Bcc", "Reply-To", "Apparently-To")
TOKEN = re.compile(r"[\w.+-]+@[\w.-]+")            # the checkers' old token regex: any such token must be the recipient
CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
NAME_BAD = re.compile(r"[\s\x00-\x1f\x7f]")   # a header name has no whitespace and no control character


def message_recipients(msg, want, fold_case=True):
    """(True, None) when the message goes to `want` and nobody else, else (False, why). Fail closed:
    exactly one To header (a second one, even identical, fails); Cc, Bcc, Resent-To/-Cc/-Bcc, Reply-To and
    Apparently-To carry nothing; the To header parses (email.utils.getaddresses, strict) to exactly one address,
    a plain one (a quoted local part, an IP literal, an empty address, a group such as 'undisclosed-recipients:;'
    or a control character fail); header names are matched after stripping, and any header name with whitespace
    or a control character ('Cc : x', 'Bcc\t: x', a second 'To :') fails, also where the parser left the line in
    the body; and every address-like token anywhere in those headers (display names and
    comments included) is that one address. A display name ('Name <addr>') is accepted when it yields the one
    address. `fold_case` keeps each checker's own case handling."""
    from email.utils import getaddresses
    if not want:
        return False, "no recipient configured"

    def same(a):
        return a.lower() == want.lower() if fold_case else a == want
    if any(type(d).__name__ == "MissingHeaderBodySeparatorDefect" for d in getattr(msg, "defects", [])):
        # the parser ends the header block at the first line that is not a header ('Cc : x', 'Bcc\t: x', 'To :'
        # with whitespace before the colon, or a name with a control character) and reads the rest as body: a
        # mail server may still read such a line as a header, so fail closed
        return False, "malformed header line (a header name with whitespace or a control character, or no colon)"
    try:
        lower = {h.lower(): h for h in RECIPIENT_HEADERS}
        raw = {h: [] for h in RECIPIENT_HEADERS}       # as written: comments, encoded words and control bytes kept
        for k, v in msg.raw_items():
            if NAME_BAD.search(k):
                return False, "header name with whitespace or a control character (%r)" % k.strip()[:40]
            if k.strip().lower() in lower:
                raw[lower[k.strip().lower()]].append(str(v))
        dec = {h: [str(v) for v in (msg.get_all(h) or [])] for h in RECIPIENT_HEADERS}   # encoded words decoded
    except Exception as e:  # a header the parser cannot read
        return False, "unreadable recipient header (%s)" % e.__class__.__name__
    for h in RECIPIENT_HEADERS:
        for v in raw[h] + dec[h]:
            if CONTROL.search(v.replace("\r\n", "").replace("\n", "").replace("\t", " ")):
                return False, "control character in %s" % h
    if len(raw["To"]) != 1:
        return False, "%d To headers (exactly one is allowed)" % len(raw["To"])
    for h in RECIPIENT_HEADERS:
        if h != "To" and any(v.strip() for v in raw[h] + dec[h]):
            return False, "%s header carries a recipient" % h
    to_raw = re.sub(r"\r?\n[ \t]", " ", raw["To"][0])
    try:
        pairs = getaddresses([to_raw])
    except Exception as e:
        return False, "To header does not parse (%s)" % e.__class__.__name__
    addrs = [a for _, a in pairs]
    if len(addrs) != 1:
        return False, "%d addresses in To (exactly one is allowed)" % len(addrs)
    a = addrs[0]
    if not a or not PLAIN.match(a):
        return False, "To address is not one plain address"
    if not same(a):
        return False, "To address is not the configured recipient"
    for h in RECIPIENT_HEADERS:
        for v in raw[h] + dec[h]:
            if any(not same(t) for t in TOKEN.findall(v)):
                return False, "another address-like token in %s" % h
    for v in (to_raw,) + tuple(dec["To"]):
        i = v.lower().find(a.lower())
        if i < 0 or "@" in v[:i] + v[i + len(a):]:
            return False, "To header carries another '@' besides the one address"
    return True, None


def run_dir_of_outdir(outdir):
    """The run dir of an <outdir> argument (its parent folder)."""
    return os.path.dirname(os.path.abspath(outdir))


def run_dir_of_file(path):
    """The run dir of a local artefact such as out/delta2.html (the parent of its folder)."""
    return os.path.dirname(os.path.dirname(os.path.abspath(path)))


if __name__ == "__main__":
    addr, src, why = configured(sys.argv[1] if len(sys.argv) > 1 else None)
    if why:
        print(why)
        sys.exit(1)
    print("%s (from %s)" % (addr, src))
