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
BEFORE_WA_FORMAT = "ee97b5b"                                   # before the WhatsApp Handout card format (Chris 08.12.2026)
BEFORE_PHONETIC = "ee97b5b"                                    # before phonetic name keys (Chris 08.12.2026)
BEFORE_FREQUENCY = "ccad0f9"                                   # before the frequency module (stage 1, Chris 07.12.2026)
BEFORE_CULTURE_ALERTS = "a3fd542"                               # before the culture alerts change (Chris 07.12.2026)
BEFORE_YEAR_BOUNDARY = "ee97b5b"                                # before the year boundary fix for course segments (08.12.2026)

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
    outputs = without_wa_format(outputs)   # and the later WhatsApp Handout card format (08.12.2026)
    for k, v in outputs.items():
        if os.path.basename(k) in CULTURE_FILES:
            continue
        if os.path.basename(k) in ("whatsapp.txt", "recap_email.txt", "wa_handout.txt", "recap_email.html"):
            v = b"\n".join(l for l in v.split(b"\n") if not CULTURE_CARD_LINE.match(l))
        res[k] = v
    return res


# what the WhatsApp Handout card format (PR 53) adds, and nothing else: the rendered "On:" line (courses only, as
# tools/wa_handout.py writes them: "On: none" or "Drug[ route] freq dates" joined by "; ", finished ones in tildes), the
# "Support:" label of a hand-written "On:" line made of support words alone, and a leading "Micro: "
_COURSE = r"~?[A-Z][A-Za-z0-9/]*(?: [A-Za-z0-9?/]+){0,2}? (?:x1 )?(?:\d{1,2}/\d{1,2}|\?)[-0-9/, A-Za-z?]*?~?"
_RENDERED_ON = re.compile(r"^On: (?:none|%s(?:; %s)*)$" % (_COURSE, _COURSE))
_SUPPORT_TOK = re.compile(r"^(?:ne|levophed|norepinephrine|norepi|noradrenaline|noradr|vaso|vasopressin|epinephrine|epi|"
                          r"adrenaline|dobutamine|dobut|dopamine|milrinone|pressors?|hfnc|nc|niv|bipap|cpap|vent|ventilator|"
                          r"ventilated|intubated|o2|fio2|peep|nrb|ra)$", re.I)
_SUPPORT_FILL = re.compile(r"^(?:\d+(?:[.,]\d+)?(?:/\d+)?|l|lpm|l/min|min|since|at|on|room|air|mask|face|venturi|"
                           r"\d+(?:\.\d+)?l(?:/min)?|\d+%?)$", re.I)


def _support_label(l):
    m = re.match(r"^(\s*)(on)(\s*:)(.*)$", l, re.I)
    if not m:
        return l
    words = re.findall(r"[A-Za-z0-9./]+", m.group(4))
    if words and any(_SUPPORT_TOK.match(w) for w in words) and all(_SUPPORT_TOK.match(w) or _SUPPORT_FILL.match(w) for w in words):
        return m.group(1) + "Support" + m.group(3) + m.group(4)
    return l


def wa_without_card_format(text):
    """A WhatsApp Handout text with the card format of 08.12.2026 (PR 53) taken out, for a differential against a commit
    before it, applied to both sides: the rendered "On:" line dropped, the "On:" label of a hand-written line of support
    words alone read as "Support:" (the one change PR 53 makes to a hand-written line), and a leading "Micro: "
    removed. Every other line, hand-written On:, Abx:, Support: lines and the issue numbering included, is compared as
    it stands, so a change to them is still caught."""
    t = text.decode("utf-8") if isinstance(text, bytes) else text
    out = "\n".join(l[7:] if l.startswith("Micro: ") else _support_label(l) for l in t.split("\n") if not _RENDERED_ON.match(l))
    return out.encode("utf-8") if isinstance(text, bytes) else out


def without_wa_format(outputs):
    """{relpath: bytes} with wa_without_card_format applied to every wa_handout.txt."""
    return {k: (wa_without_card_format(v) if os.path.basename(k) == "wa_handout.txt" else v) for k, v in outputs.items()}
