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
