"""The toolkit as it was at a pinned commit, for the differential tests (07.12.2026).

Each differential compares this branch with the code from before its own change, pinned by commit id, so the test
gives the same answer before and after the change merges (comparing with 'main' stops proving anything, or fails,
once main holds the change). Older commits carried a literal recipient address in the code: every address at the
real domains is replaced, in memory, by the synthetic test address before a file is written, so it never lands on
disk. When the commit is not in the checkout (a shallow clone), `extract` returns None and the caller prints a SKIP
note: never a failure.
"""
import io, os, re, subprocess, tarfile

# Pinned references: the main commit just before each change.
BEFORE_PEDS = "73413b2"                                          # before PR 43 (Pediatrics Handoff)
BEFORE_FELLOW = "b549088"                                        # before PR 45 (fellow-edited text)
BEFORE_RECIPIENT_CONFIG = "14eb08f"                              # before PR 48 (recipient from configuration)
BEFORE_RECIPIENT_HEADERS = "0d2a4a7ff01f2e9c1f7b9b420eed723b3f7ae1b6"   # before PR 49 (strict recipient headers)
BEFORE_SENDCHECK_RECIPIENT = "8d53b121e0b2c05cd751f9268ffe4a1b19be95fc"  # before PR 50 (sendcheck recipient rule)
BEFORE_PHONETIC = "ee97b5b"                                    # before phonetic name keys (Chris 08.12.2026)
BEFORE_FREQUENCY = "ccad0f9"                                   # before the frequency module (stage 1, Chris 07.12.2026)
BEFORE_CULTURE_ALERTS = "a3fd542"                               # before the culture alerts change (Chris 07.12.2026)
BEFORE_YEAR_BOUNDARY = "ee97b5b"                                # before the year boundary fix for course segments (08.12.2026)
BEFORE_MEMBERSHIP = "0a2eb08"                                   # before leaving the ID list for good (Chris 10.12.2026)

REAL = re.compile(r"[A-Za-z0-9._%+-]+@(?:[A-Za-z0-9-]+\.)*(?:gmail\.com|lau\.edu|laumcrh\.com)\b", re.I)


def available(repo, commit):
    return subprocess.run(["git", "-C", repo, "cat-file", "-e", "%s^{commit}" % commit],
                          capture_output=True).returncode == 0


def extract(repo, commit, dest, paths=("idp/idp",), synthetic="user@example.invalid", only_py_top=False):
    """Write the commit's files under `paths` into `dest` (keeping their repo-relative layout) and return the
    toolkit dir dest/idp/idp, or None when the commit is not available. Text files get every real-domain address
    replaced by `synthetic` before they are written. `only_py_top`: only the .py files directly in idp/idp."""
    if not available(repo, commit):
        return None
    a = subprocess.run(["git", "-C", repo, "archive", commit] + list(paths), capture_output=True)
    if a.returncode != 0 or not a.stdout:
        return None
    with tarfile.open(fileobj=io.BytesIO(a.stdout)) as tf:
        for m in tf.getmembers():
            if not m.isfile():
                continue
            if only_py_top and not (m.name.startswith("idp/idp/") and m.name.endswith(".py") and "/" not in m.name[8:]):
                continue
            b = tf.extractfile(m).read()
            try:
                b = REAL.sub(synthetic, b.decode("utf-8")).encode("utf-8")
            except UnicodeDecodeError:
                if REAL.search(b.decode("latin-1")):
                    continue                     # a binary file that names an address: left out
            p = os.path.join(dest, m.name)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            open(p, "wb").write(b)
            os.chmod(p, m.mode & 0o777)
    return os.path.join(dest, "idp", "idp")


def skip_note(commit, what):
    return "SKIP %s: pinned commit %s is not in this checkout (shallow clone?); comparison not made" % (what, commit[:12])


CULTURE_CARD_LINE = re.compile(rb'^(?:<div style="color:#c00000">)?!! (?:Culture|Test) not')
CULTURE_FILES = ("cards_rendered.json", "cards_unmatched.txt", "culture_alerts.txt", "culture_alerts_build.txt",
                 "culture_alerts_post.txt", "run_items_post.txt")   # cards_unmatched.txt: written
# before the change only (its lines are culture alerts since), culture_alerts.txt: after it only


def without_culture_alerts(outputs):
    """{relpath: bytes} with the culture alerts change (07.12.2026) taken out, for a differential against a commit
    before it: the culture "!!" lines of the cards (Recap text and html, WhatsApp Handout) dropped, and the files that
    change with it left out: cards_rendered.json (changes shape), cards_unmatched.txt (no longer written) and
    culture_alerts.txt (new)."""
    res = {}
    for k, v in outputs.items():
        if os.path.basename(k) in CULTURE_FILES:
            continue
        if os.path.basename(k) in ("whatsapp.txt", "recap_email.txt", "wa_handout.txt", "recap_email.html"):
            v = b"\n".join(l for l in v.split(b"\n") if not CULTURE_CARD_LINE.match(l))
        res[k] = v
    return res


LISTED_SINCE_KEYS = ("listed_since", "as_unread", "as_rows")   # census keys PR 57 adds


def carries_listed_since(b, keys=LISTED_SINCE_KEYS):
    """True when a file's bytes hold one of the keys PR 57 adds, as a JSON key."""
    return any(('"%s"' % k).encode() in b for k in keys)


def drop_listed_since(b, keys=LISTED_SINCE_KEYS):
    """A JSON file's bytes with the keys PR 57 adds dropped at any depth, re-dumped compact (sorted keys); bytes that
    do not carry them, or are not JSON, come back unchanged."""
    import json
    if not carries_listed_since(b, keys):
        return b

    def drop(o):
        if isinstance(o, dict):
            return {k: drop(v) for k, v in o.items() if k not in keys}
        if isinstance(o, list):
            return [drop(v) for v in o]
        return o
    try:
        return json.dumps(drop(json.loads(b.decode("utf-8"))), ensure_ascii=False, sort_keys=True,
                          separators=(",", ":")).encode("utf-8")
    except ValueError:
        return b


def without_listed_since(outputs, keys=LISTED_SINCE_KEYS):
    """{relpath: bytes} with PR 57's census keys (listed_since, as_unread, as_rows) dropped from the JSON files that carry
    them (drop_listed_since), re-dumped as common.jdump writes (sorted keys, compact separators, UTF-8); every other file
    unchanged, byte for byte. Takes PR 57's one-argument call as it is (PR 58 and PR 57 define it alike; keep this
    one, which covers every key, when the second of the two merges)."""
    return {k: (drop_listed_since(v, keys) if k.endswith(".json") else v) for k, v in outputs.items()}


def same_but_listed_since(a, b, keys=LISTED_SINCE_KEYS):
    """Two output trees {relpath: bytes} are the same: byte for byte for every file that carries none of PR 57's keys
    on either side; for a JSON file that carries them on one side or both, the same content once they are dropped."""
    import json
    if set(a) != set(b):
        return False
    for k in a:
        x, y = a[k], b[k]
        if x == y:
            continue
        if not (k.endswith(".json") and (carries_listed_since(x, keys) or carries_listed_since(y, keys))):
            return False
        try:
            if json.loads(drop_listed_since(x, keys) if carries_listed_since(x, keys) else x) != \
                    json.loads(drop_listed_since(y, keys) if carries_listed_since(y, keys) else y):
                return False
        except ValueError:
            return False
    return True
