#!/usr/bin/env python3
"""The one allowed recipient of the run's emails, from configuration, never from the code (no address in this repo).

  recipient.py [<run dir>]     prints the configured recipient, or "no recipient configured: ..." and exits 1

Order: the environment variable IDP_RECIPIENT; else the file in/recipient.txt in the run dir (the run writes it
after the spec step). The run dir is the one the caller names (draft_relay: the parent of the local file's folder;
preflight, verify_handout, verify_part: the parent of <outdir>), else the current folder, else IDP_RUN_DIR or
/tmp/idp. The value
is stripped and must be one plain address (no comma, space, angle bracket or second '@'). Nothing configured, or a
value that is not one plain address: FAIL CLOSED. The callers then fail their recipient check with "no recipient
configured", never fall back to a default.
"""
import os, re, sys

ENV = "IDP_RECIPIENT"
FILE = os.path.join("in", "recipient.txt")
DEFAULT_RUN_DIR = "/tmp/idp"   # IDP_RUN_DIR overrides it (tests point it at an empty folder)
PLAIN = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+$")
HINT = "set IDP_RECIPIENT or write the one recipient address to in/recipient.txt in the run dir"


def run_dirs(run_dir=None):
    out = [d for d in (run_dir, os.getcwd(), os.environ.get("IDP_RUN_DIR") or DEFAULT_RUN_DIR) if d]
    return list(dict.fromkeys(os.path.abspath(d) for d in out))


def allowed(run_dir=None):
    """(address, None) when one plain address is configured, else (None, why). Fail closed: no default."""
    v, src = os.environ.get(ENV), ENV
    if v is None:
        for d in run_dirs(run_dir):
            p = os.path.join(d, FILE)
            if os.path.exists(p):
                try:
                    v, src = open(p, encoding="utf-8").read(), p
                except OSError:
                    continue
                break
    if v is None:
        return None, "no recipient configured (%s)" % HINT
    v = v.strip()
    if not PLAIN.match(v):
        return None, "no recipient configured: the value in %s is not one plain address (%s)" % (src, HINT)
    return v, None


def run_dir_of_outdir(outdir):
    """The run dir of an <outdir> argument (its parent folder)."""
    return os.path.dirname(os.path.abspath(outdir))


def run_dir_of_file(path):
    """The run dir of a local artefact such as out/delta2.html (the parent of its folder)."""
    return os.path.dirname(os.path.dirname(os.path.abspath(path)))


if __name__ == "__main__":
    addr, why = allowed(sys.argv[1] if len(sys.argv) > 1 else None)
    if why:
        print(why)
        sys.exit(1)
    print(addr)
