"""The toolkit as it was at a pinned commit, for the differential tests (07.12.2026).

Each differential compares this branch with the code from before its own change, pinned by commit id, so the test
gives the same answer before and after the change merges (comparing with 'main' stops proving anything, or fails,
once main holds the change). Older commits carried a literal recipient address in the code: every address at the
real domains is replaced, in memory, by the synthetic test address before a file is written, so it never lands on
disk. When the commit is not in the checkout (a shallow clone), `extract` returns None and the caller prints a SKIP
note: never a failure.
"""
import io, json, os, re, subprocess, tarfile

# Pinned references: the main commit just before each change.
BEFORE_PEDS = "73413b2"                                          # before PR 43 (Pediatrics Handoff)
BEFORE_FELLOW = "b549088"                                        # before PR 45 (fellow-edited text)
BEFORE_RECIPIENT_CONFIG = "14eb08f"                              # before PR 48 (recipient from configuration)
BEFORE_RECIPIENT_HEADERS = "0d2a4a7ff01f2e9c1f7b9b420eed723b3f7ae1b6"   # before PR 49 (strict recipient headers)
BEFORE_SENDCHECK_RECIPIENT = "8d53b121e0b2c05cd751f9268ffe4a1b19be95fc"  # before PR 50 (sendcheck recipient rule)
BEFORE_PHONETIC = "ee97b5b"                                    # before phonetic name keys (Chris 08.12.2026)
BEFORE_FREQUENCY = "ccad0f9"                                   # before the frequency module (stage 1, Chris 07.12.2026)
BEFORE_CULTURE_ALERTS = "a3fd542"                               # before the culture alerts change (Chris 07.12.2026)
BEFORE_SEGMENTS = "09042c5"                                     # before segments with a frequency (stage 2, Chris 10.12.2026): main after PRs 54, 55, 59, 60
BEFORE_YEAR_BOUNDARY = "ee97b5b"                                # before the year boundary fix for course segments (08.12.2026)
BEFORE_SHORT_COURSES = "ba50e4b"                                # before antimicrobials under 24 hours (Chris 10.12.2026)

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


def _drop_key(x, key):
    if isinstance(x, dict):
        return {k: _drop_key(v, key) for k, v in x.items() if k != key}
    if isinstance(x, list):
        return [_drop_key(v, key) for v in x]
    return x


def without_listed_since(outputs):
    """{relpath: bytes} with the listed_since change (10.12.2026) taken out, for a differential against a commit before
    it: match.py writes listed_since on every census patient (and on a re-entered registry record) and the census
    as_rows count; a JSON file that carries either key is read, the keys dropped everywhere, and the file written back as common.jdump writes it (sorted
    keys, compact separators, UTF-8). Files without the key are left as they are."""
    res = {}
    for k, v in outputs.items():
        if k.endswith(".json") and (b'"listed_since"' in v or b'"as_rows"' in v):
            try:
                v = json.dumps(_drop_key(_drop_key(json.loads(v.decode("utf-8")), "listed_since"), "as_rows"), ensure_ascii=False,
                               separators=(",", ":"), sort_keys=True).encode("utf-8")
            except ValueError:
                pass
        res[k] = v
    return res


APP_REMOVAL_KEYS = ("removed_at", "run_prev")   # and every asked_* question memo


def without_app_removal_keys(outputs):
    """{relpath: bytes} with the record fields the app removals change (10.12.2026) adds taken out of the state files
    (removed_at, run_prev, the asked_* question memos), for a differential against a commit before it: membership
    itself must stay byte-identical."""
    import json
    res = {}
    for k, v in outputs.items():
        if os.path.basename(k) in ("state_matched.json", "state_new.json"):
            try:
                o = json.loads(v)
                for r in (o.get("patients") or {}).values():
                    for f in [f for f in r if f in APP_REMOVAL_KEYS or f.startswith("asked_")]:
                        r.pop(f)
                v = json.dumps(o, sort_keys=True).encode()
            except Exception:
                pass
        res[k] = v
    return res
