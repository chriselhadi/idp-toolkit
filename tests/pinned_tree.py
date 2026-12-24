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
BEFORE_WA_FORMAT = "4d6d546"                                   # before the WhatsApp Handout card format (Chris 08.12.2026): main after PRs 54 to 60
BEFORE_PHONETIC = "ee97b5b"                                    # before phonetic name keys (Chris 08.12.2026)
BEFORE_FREQUENCY = "ccad0f9"                                   # before the frequency module (stage 1, Chris 07.12.2026)
BEFORE_CULTURE_ALERTS = "a3fd542"                               # before the culture alerts change (Chris 07.12.2026)
BEFORE_SEGMENTS = "09042c5"                                     # before segments with a frequency (stage 2, Chris 10.12.2026): main after PRs 54, 55, 59, 60
BEFORE_YEAR_BOUNDARY = "ee97b5b"                                # before the year boundary fix for course segments (08.12.2026)
BEFORE_SHORT_COURSES = "ba50e4b"                                # before antimicrobials under 24 hours (Chris 10.12.2026)
BEFORE_TOOLKIT_FIXES_1212 = "f4c684e"                           # before the toolkit fixes of 12.12.2026 (AS age unit, room '?', recover, memos, sendcheck)
BEFORE_VITAL_CULTURES = "704b5a0"                               # before VITAL CULTURES and no IDP Culture Alerts Drive file (Chris 13.12.2026)
BEFORE_AS_GATE_QUOTED = "704b5a0"                               # before the AS gate on quoted lists and replies (13.12.2026)
BEFORE_HISTORICAL_CULTURES = "5b7c8cc"                          # before historical, unverified cultures (Chris 13.12.2026)
BEFORE_NO_EMAIL_REMOVALS = "4e3d353"                            # before 'an update email never removes' (Chris 14.12.2026)
BEFORE_WA_ON_PER_ISSUE = "6cbd276"                              # before each numbered issue's own On: line (Chris 14.12.2026)
BEFORE_SHORT_POINTS = "839e02a"                                 # before the IDP Feed tab Short Points (Chris 16.12.2026)
BEFORE_FEED_TABS = "4979002"                                    # before IDP Feed schema 8: Feed WA, Off List, AS List, AC, AD (17.12.2026)
BEFORE_GEMINI_AUTOCLOSE = "94a1fde"                             # before the auto-close of Gemini disputes (Chris 18.12.2026)
BEFORE_REMOVED_CSID = "94a1fde09d18679516d6ec15844962c10eea00fd"  # before removed patients with a Cs ID tag are settled (Chris 19.12.2026)
BEFORE_AS_READD = "decd05e725bf02238ecab3fe950ce076541ce1dd"   # before a removed patient new on the AS list returns without a question (Chris 20.12.2026)
BEFORE_FEED_AS_FACTS = "d489b3021bc75764a9d739c65b421a642d2718d8"   # before Feed CrCl and Weight from the AS list only (Chris 22.12.2026)
BEFORE_NEWER_RECORD = "d489b3021bc75764a9d739c65b421a642d2718d8"   # before an update email never reopens an old record when the patient has a newer one, the end of the chain of records (Chris 22.12.2026)
BEFORE_FIND_NEWER = "b17df440fcea96cd54462a8676b33da93dbb5fa1"   # before Registry.find returns the newer record of a patient (Chris 22.12.2026)
BEFORE_PATCH_BASE = "5b38545fbc7481bf844a4d2371a794287c031f64"   # before the state patch is built on the unmerged chain state (23.12.2026)
BEFORE_AUTOCLOSE_OFF_LIST = "4102db480ea03d0fda3d2eb3b5e333959015c96e"   # before the auto-close reads the list, not the feed status (Chris 23.12.2026)
BEFORE_EARLIER_PIDS = "a8071041746c749a789190ce2f3250f275bf4bab"   # before IDP Feed schema 9: Feed Patients Earlier pid(s), AE (Chris 24.12.2026)
BEFORE_MERGED_DISPUTES = "4102db480ea03d0fda3d2eb3b5e333959015c96e"   # before Gemini disputes follow a merged record to its live pid (Chris 23.12.2026)

# Chris 14.12.2026: an update email never removes a patient (match.removal_cause rules (2) sign off line and (3) roster
# block omission are gone). Every pinned commit above predates that change; each older differential compares its OWN
# change, so `extract` takes rules (2) and (3) out of the old match.py (the two lines below, each exactly once, or the
# extract fails loudly). Only the differential of that change itself (BEFORE_NO_EMAIL_REMOVALS) keeps them.
EMAIL_RULE_2 = '            if SIGNOFF.search(ln) and names_line(ln, rec.get("name") or "", rec.get("mrn")):\n'
EMAIL_RULE_3 = '    if block and not any(_in_block(l["name"], a) for l in block["lines"] for a in [rec.get("name", "")] + rec.get("aliases", [])):\n'


OLD_REMOVAL_CAUSE = "def removal_cause(rec, pid, svc, emails, block"   # the signature that carried the email rules


def without_email_removals(src):
    """The source of an old match.py with removal_cause rules (2) and (3) switched off (`if False:`). A match.py without
    the old removal_cause signature (this change or later) comes back unchanged; one with it raises when either line is
    not there exactly once."""
    if OLD_REMOVAL_CAUSE not in src:
        return src
    for line in (EMAIL_RULE_2, EMAIL_RULE_3):
        if src.count(line) != 1:
            raise RuntimeError("pinned_tree: the email removal line is in the old match.py %d times, not once: %r"
                               % (src.count(line), line.strip()[:60]))
        src = src.replace(line, line[:len(line) - len(line.lstrip())] + "if False:   # pinned_tree: no email removals (14.12.2026)\n")
    return src

# Chris 16.12.2026 (membership rules): the AS snapshot keeps each order's drug, once, start and number, for the repeat
# test of the AS newcomer. An old state_io.py gets the same snapshot line, so the state an old commit writes is the
# state this code writes (the same bytes, the same state parts) and each older differential still compares its own change.
OLD_SNAPSHOT = '{k: p.get(k) for k in ("mrn", "name", "room", "group", "drugs", "standing_drugs", "once_only")} for p in as_today["patients"]]}'
NEW_SNAPSHOT = ('dict({k: p.get(k) for k in ("mrn", "name", "room", "group", "drugs", "standing_drugs", "once_only")}, '
                'orders=[{k: o.get(k) for k in ("drug", "once", "valid_from", "order_no")} for o in (p.get("orders") or []) if isinstance(o, dict) and o.get("once")]) '
                'for p in as_today["patients"]]}')


def with_snapshot_orders(src):
    """An old state_io.py with the AS snapshot line of 16.12.2026 (orders kept); unchanged when the old line is not
    there exactly once (this change or later)."""
    return src.replace(OLD_SNAPSHOT, NEW_SNAPSHOT) if src.count(OLD_SNAPSHOT) == 1 else src


REAL = re.compile(r"[A-Za-z0-9._%+-]+@(?:[A-Za-z0-9-]+\.)*(?:gmail\.com|lau\.edu|laumcrh\.com)\b", re.I)


def available(repo, commit):
    return subprocess.run(["git", "-C", repo, "cat-file", "-e", "%s^{commit}" % commit],
                          capture_output=True).returncode == 0


def extract(repo, commit, dest, paths=("idp/idp",), synthetic="user@example.invalid", only_py_top=False, email_removals=False):
    """Write the commit's files under `paths` into `dest` (keeping their repo-relative layout) and return the
    toolkit dir dest/idp/idp, or None when the commit is not available. Text files get every real-domain address
    replaced by `synthetic` before they are written. `only_py_top`: only the .py files directly in idp/idp.
    idp/idp/match.py loses the update email removals (without_email_removals) unless `email_removals`."""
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
            if m.name == "idp/idp/match.py" and not email_removals:
                b = without_email_removals(b.decode("utf-8")).encode("utf-8")
            if m.name == "idp/idp/state_io.py":
                b = with_snapshot_orders(b.decode("utf-8")).encode("utf-8")
            p = os.path.join(dest, m.name)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            open(p, "wb").write(b)
            os.chmod(p, m.mode & 0o777)
    return os.path.join(dest, "idp", "idp")


def skip_note(commit, what):
    return "SKIP %s: pinned commit %s is not in this checkout (shallow clone?); comparison not made" % (what, commit[:12])


_SP_OPS = re.compile(r"^(\d{2})_short_points\.json$")
_NN_FILE = re.compile(r"\b(\d{2})(?=_[a-z_]+\.json\b)")
_READS_HDR = re.compile(r"^READS \((\d+) get_values for (\d+) op\(s\)\): ")


def without_short_points(outputs):
    """{relpath: bytes} with the Short Points op (Chris 16.12.2026) taken out, for a differential against a commit before
    it: out/feed/short_points_ops.json and out/post_ops/NN_short_points.json left out, its INDEX.txt lines (its row, its
    READS rows, the SHORT POINTS GUARD and SHORT POINTS lines) dropped, the READS counts lowered by them, and every later op file renumbered back
    (NN_state_parts.json and the INDEX lines that name it). Outputs without the op come back unchanged."""
    res = {k: v for k, v in outputs.items() if os.path.basename(k) != "short_points_ops.json"}
    for k in [k for k in res if "post_ops" in k and _SP_OPS.match(os.path.basename(k))]:
        d, nn = os.path.dirname(k), int(_SP_OPS.match(os.path.basename(k)).group(1))
        try:
            nops = len(json.loads(res[k].decode("utf-8")))
        except ValueError:
            nops = 0
        del res[k]
        back = lambda m: "%02d" % (int(m.group(1)) - 1) if int(m.group(1)) > nn else m.group(1)
        for k2 in [k2 for k2 in res if os.path.dirname(k2) == d]:
            b = os.path.basename(k2)
            m = re.match(r"^(\d{2})_(.+)$", b)
            if m and int(m.group(1)) > nn:
                res[os.path.join(d, "%02d_%s" % (int(m.group(1)) - 1, m.group(2)))] = res.pop(k2)
        ik = os.path.join(d, "INDEX.txt")
        if ik not in res:
            continue
        L, out, dropped_reads = res[ik].decode("utf-8").split("\n"), [], 0
        for l in L:
            if "%02d_short_points.json" % nn in l:
                if l.startswith("SHORT POINTS"):   # the GUARD line and the steps line (when the tab was not read)
                    if out and out[-1] == "":
                        out.pop()
                elif re.match(r"^\d{2} \| \S+ \| ops ", l):
                    dropped_reads += 1
                continue
            l = re.sub(r"^(\d{2})(?= \| )", back, l)
            l = re.sub(r"(?<=in/readback/)(\d{2})(?=_)", back, l)
            out.append(_NN_FILE.sub(back, l))
        for i, l in enumerate(out):
            m = _READS_HDR.match(l)
            if m:
                g, o = int(m.group(1)) - dropped_reads, int(m.group(2)) - nops
                if g <= 0:
                    del out[i - 1:i + 1]   # the READS section had only the Short Points rows: gone, with its blank line
                else:
                    out[i] = "READS (%d get_values for %d op(s)): " % (g, o) + l[m.end():]
                break
        if out and "NN | file | target | calls | verify" in out and not any(re.match(r"^\d{2} \| \d{2}_", l) for l in out):
            j = out.index("NN | file | target | calls | verify")
            out.insert(j + 1, "(nothing to write)")
        res[ik] = "\n".join(out).encode("utf-8")
    return without_absence_keys(res)   # and the absence keys and the membership rules of 16.12.2026 (every differential)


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
# tools/wa_handout.py writes them: "On: none" or "Drug[ route] freq dates" joined by "; ", finished ones in tildes) at
# its own place, the "Support:" label of a hand-written "On:" line made of support words alone, and the Micro: prefixes
_COURSE = r"~?[A-Z][A-Za-z0-9/]*(?: [A-Za-z0-9?/]+){0,2}? (?:x1 )?(?:\d{1,2}/\d{1,2}|\?)[-0-9/, A-Za-z?]*?~?"
_RENDERED_ON = re.compile(r"^(?:On|Also on|All abx): (?:none|%s(?:; %s)*)$" % (_COURSE, _COURSE))   # Also on, All abx: 14.12.2026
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


# the Micro: rule of tools/wa_handout.py (card_body), applied forward to both sides
_CULT_WORDS = r"(?:cultures?|cx|bcx|ucx|spx|csf|pcr|mrsa(?:\s+(?:screen|nares))?|(?:rectal|nasal|nares|mdro)\s+(?:screen|swab)s?)"
_CULT = re.compile(r"\b%s\b" % _CULT_WORDS, re.I)
_CX_TEAM = re.compile(r"\bcx\s+team\b", re.I)
_MICRO_NEXT = (r"(?:%s|swabs?|blood|urine|sputum|wound|stool|bal|tip|fluid|tissue|ett|tracheal|nasal|rectal|\d{1,2}/\d{1,2})"
               % _CULT_WORDS)
_MICRO = re.compile(r"^\s*micro(?:\s*:\s*|\s*-\s*(?=%s\b)|\s+(?=%s\b))(?=\S)" % (_MICRO_NEXT, _MICRO_NEXT), re.I)
_MICRO_ANY = re.compile(r"\bmicro(?:biology)?\s*:", re.I)
_ISSUE = re.compile(r"^\d+(?:\)|\.(?!\d)|-(?!\d))")
_LABEL = re.compile(r"^\s*(?:on\s*abx\b\s*:?|on\s*:|also\s+on\s*:|all\s+abx\s*:|abx\s*:|antibiotics\s*:|support\s*:)", re.I)


def _card(body, rendered):
    """One card's WA lines (header and "!!" lines left out) with the format taken out: the rendered On: lines dropped
    at the places the renderer puts them when they have the rendered form, on the rendered side (this tree), which is
    otherwise compared as it stands: one right under each numbered issue (its own courses, Chris 14.12.2026), then one
    more at the place of the single On: line (after the last numbered issue; with none, after the second line or before
    a Plan: line there; the "Also on:" courses of no issue, or every course, "On:" or "All abx:"); on the side before the format, an On: line of
    support words alone read as Support: and the Micro: rule applied forward (what the renderer would do to it). So a label the branch loses is never put back."""
    def where(lines):   # tools/wa_handout.py card_body: the place the rendered On: line is inserted into lines
        n = [j for j, x in enumerate(lines) if _ISSUE.match(x)]
        if n:
            return n[-1] + 1
        q = min(2, len(lines))
        return q - 1 if q > 0 and lines[q - 1].lower().startswith("plan:") else q
    if rendered:
        kept = []
        for j, x in enumerate(body):                      # an issue's own On: line, right under it
            if not (j > 0 and _ISSUE.match(body[j - 1]) and _RENDERED_ON.match(x)):
                kept.append(x)
        body = kept
        for p in range(len(body)):
            if _RENDERED_ON.match(body[p]) and where(body[:p] + body[p + 1:]) == p:
                body = body[:p] + body[p + 1:]
                break
    nums = [j for j, b in enumerate(body) if _ISSUE.match(b)]
    numbered = bool(nums)
    out = []
    if rendered:
        return body                                       # this tree: compared as it stands
    for i, b in enumerate(body):                          # the commit before the format: what the renderer would do
        if _LABEL.match(b):
            out.append(_support_label(b))
            continue
        issue = _ISSUE.match(b) or (not numbered and i == 1)
        mm = _MICRO.match(b)
        if _MICRO_ANY.search(b) and not (mm and "-" in mm.group(0)):
            pass
        elif mm:
            b = "Micro: " + b[mm.end():]
        elif i > 0 and not issue and not b.lower().startswith("plan:") and _CULT.search(_CX_TEAM.sub(" ", b)):
            b = "Micro: " + b
        out.append(b)
    return out


def wa_without_card_format(text, rendered=True):
    """A WhatsApp Handout text with the card format of 08.12.2026 (PR 53) taken out, for a differential against a commit
    before it, card by card (_card): rendered=True for the side with the format (this tree), False for the commit before
    it; only the rendered On: line at its own place is dropped (rendered side, otherwise as it stands), and the Support:
    relabel and the Micro: prefixes are applied forward to the side before the format only. Every other line, hand-written On:, Abx:,
    Support: and Micro: lines and the issue numbering included, is compared as it stands, so a hand-written line
    removed or changed is still caught."""
    t = text.decode("utf-8") if isinstance(text, bytes) else text
    blocks = []
    for blk in t.split("\n\n"):
        L = blk.split("\n")
        i = 1 if L and L[0].endswith(":") and not L[0].startswith("*") and len(L) > 1 else 0   # a group header
        if not L or L[0].startswith("ID Handout") or i >= len(L):
            blocks.append(blk)
            continue
        rest = L[i + 1:]
        k = len(rest)
        while k > 0 and rest[k - 1].startswith("!!"):
            k -= 1
        blocks.append("\n".join(L[:i + 1] + _card(rest[:k], rendered) + rest[k:]))
    out = "\n\n".join(blocks)
    return out.encode("utf-8") if isinstance(text, bytes) else out


def without_wa_format(outputs, rendered=True):
    """{relpath: bytes} with wa_without_card_format applied to every wa_handout.txt (rendered: see there)."""
    return {k: (wa_without_card_format(v, rendered) if os.path.basename(k) == "wa_handout.txt" else v) for k, v in outputs.items()}


def without_wa_format_res(res):
    """res {who: (rc, {relpath: bytes}, log)} of a main1 / main2 / branch differential with the card format taken out of
    every wa_handout.txt that differs between the sides: the main sides as the commit before the format
    (rendered=False), the branch as this tree. A wa_handout.txt the same on every side (one the stage already held) is
    left as it is."""
    keys = {k for _rc, o, _l in res.values() for k in o if os.path.basename(k) == "wa_handout.txt"}
    out = {}
    for who, (rc, o, log) in res.items():
        o = dict(o)
        for k in keys:
            if len({r[1].get(k) for r in res.values()}) > 1 and k in o:
                o[k] = wa_without_card_format(o[k], who == "branch")
        out[who] = (rc, o, log)
    return out

def _drop_key(x, key):
    if isinstance(x, dict):
        return {k: _drop_key(v, key) for k, v in x.items() if k != key}
    if isinstance(x, list):
        return [_drop_key(v, key) for v in x]
    return x


MEMBERSHIP_RULE_KEYS = ("signed_off", "so_gone", "superseded_by", "readmitted_from")   # record fields of 16.12.2026
MEMBERSHIP_RULE_FLAGS = ("signed off: ", "signed off, absent: ", "gone: ", "signed off in the app plan ",
                         "AS once-only orders repeated within 48h: ")


_SNAP_ORDERS = re.compile(r',"orders":(?:null|\[(?:\{[^{}]*\}(?:,\{[^{}]*\})*)?\])')


def _jd(o):
    return json.dumps(o, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")


def without_membership_rules(outputs):
    """{relpath: bytes} with what Chris's membership rules of 16.12.2026 add taken out, for a differential against a
    commit before them: the signed-off entries of census cs_id_offlist (doc 'signed off') and their OFFLIST packet
    blocks, the flags signed off:, signed off, absent:, gone:, signed off in the app plan, AS once-only orders repeated,
    the 'gone' membership items, the record fields signed_off, so_gone, superseded_by, readmitted_from (state files and
    census patients) and the NEW ADMISSION packet line. A file without any of them comes back unchanged."""
    res = {}
    for k, v in outputs.items():
        b = os.path.basename(k)
        try:
            if b == "census.json" and (b'"signed off"' in v or b'"readmitted_from"' in v):
                o = json.loads(v.decode("utf-8"))
                o["cs_id_offlist"] = [x for x in o.get("cs_id_offlist") or [] if x.get("doc") != "signed off"]
                for r in o.get("patients") or []:
                    r.pop("readmitted_from", None)
                v = _jd(o)
            elif b == "membership_q.json" and b'"gone"' in v:
                v = _jd([x for x in json.loads(v.decode("utf-8")) if x.get("kind") != "gone"])
            elif re.search(r"(^|/)state_parts/part\d+\.txt$", k) and b'"orders":[' in v:
                # the packed state: the AS snapshot's orders (16.12.2026) out of the as_history and as_snapshot lines
                t = v.decode("utf-8").split("\n")
                t = [_SNAP_ORDERS.sub("", l) if l.startswith(('{"list_date"', '"as_snapshot":')) else l for l in t]
                v = re.sub(r"sha256=[0-9a-f]{64}", "sha256=-", "\n".join(t)).encode("utf-8")
            elif b in ("state_matched.json", "state_new.json") and (any(('"%s"' % f).encode() in v for f in MEMBERSHIP_RULE_KEYS)
                                                                    or b'"orders"' in v):
                o = json.loads(v.decode("utf-8"))
                for h in ([o.get("as_snapshot")] + list(o.get("as_history") or [])):   # the snapshot's orders (16.12.2026)
                    for q in ((h or {}).get("patients") or []) if isinstance(h, dict) else []:
                        if isinstance(q, dict):
                            q.pop("orders", None)
                so = {p for p, r in (o.get("patients") or {}).items() if isinstance(r, dict) and r.get("signed_off")}
                sl = o.get("absent_slots") if isinstance(o.get("absent_slots"), dict) else {}
                for m in (sl, (sl.get("_was") or {}).get("sl") if isinstance(sl.get("_was"), dict) else None):
                    if isinstance(m, dict) and isinstance(m.get("_docs"), dict):   # a signed-off record's doc memory
                        for p in so:
                            m["_docs"].pop(p, None)
                        if not m["_docs"]:
                            m.pop("_docs")
                for ar in (o.get("absent_runs"), ((sl.get("_was") or {}).get("runs") if isinstance(sl.get("_was"), dict) else None)):
                    if isinstance(ar, dict):   # and its absence count
                        for p in so:
                            ar.pop(p, None)
                if isinstance(o.get("absent_runs"), dict) and not o["absent_runs"]:
                    o.pop("absent_runs")
                for r in (o.get("patients") or {}).values():
                    for f in MEMBERSHIP_RULE_KEYS:
                        r.pop(f, None)
                    if isinstance(r.get("run_prev"), dict):
                        for f in MEMBERSHIP_RULE_KEYS:
                            r["run_prev"].pop(f, None)
                v = _jd(o)
            elif b == "flags.txt":
                t = v.decode("utf-8").split("\n")
                v = "\n".join(l for l in t if not l.startswith(MEMBERSHIP_RULE_FLAGS)).encode("utf-8")
            elif b == "packets.txt" and (b"| signed off in the app " in v or b"--- NEW ADMISSION after sign-off" in v):
                t, keep, skip = v.decode("utf-8").split("\n"), [], False
                for l in t:
                    if l.startswith("=== OFFLIST ") and " | signed off in the app " in l:
                        skip = True
                    if skip:
                        skip = l != ""
                        continue
                    if not l.startswith("--- NEW ADMISSION after sign-off"):
                        keep.append(l)
                v = "\n".join(keep).encode("utf-8")
        except (ValueError, AttributeError):
            pass
        res[k] = v
    return res


def without_absence_keys(outputs):
    """{relpath: bytes} with the absence count's top-level state keys (absent_runs, absent_slots; Chris 10.12.2026)
    taken out of state_matched.json and state_new.json, which are re-dumped (sorted keys, compact) on every side, and of
    the packed state parts (their lines out, the sha256 values masked, the manifest's sizes and sha256 values left out
    on every side), for a differential against a commit before them; every other file unchanged. It also takes out
    what the membership rules of 16.12.2026 add (without_membership_rules): every differential passes here."""
    res = {}
    for k, v in without_membership_rules(without_feed_tabs(outputs)).items():
        if os.path.basename(k) in ("state_matched.json", "state_new.json"):
            try:
                o = json.loads(v.decode("utf-8"))
                for f in ABSENCE_KEYS:
                    o.pop(f, None)
                v = json.dumps(o, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")
            except (ValueError, AttributeError):
                pass
        elif re.search(r"(^|/)state_parts/part\d+\.txt$", k) and b'"absent_' in v:
            # the packed state (state_io pack: one top-level key per line): the two keys' lines out, the sha left out
            t = v.decode("utf-8").split("\n")
            t = [l for l in t if not l.startswith(('"absent_runs":', '"absent_slots":'))]
            v = re.sub(r"sha256=[0-9a-f]{64}", "sha256=-", "\n".join(t)).encode("utf-8")
        elif re.search(r"(^|/)state_parts/manifest\.json$", k):
            try:
                o = json.loads(v.decode("utf-8"))
                o.pop("full_sha256", None)
                for x in o.get("parts") or []:
                    x.pop("chars", None); x.pop("sha256", None)
                v = json.dumps(o, sort_keys=True).encode("utf-8")
            except (ValueError, AttributeError):
                pass
        res[k] = v
    return res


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
    return without_absence_keys(res)   # and the absence count's state keys (every differential takes this filter)


APP_REMOVAL_KEYS = ("removed_at", "run_prev")   # and every asked_* question memo
ABSENCE_KEYS = ("absent_runs", "absent_slots")   # top-level state keys of the absence count (Chris 10.12.2026)


def without_app_removal_keys(outputs):
    """{relpath: bytes} with the record fields the app removals change (10.12.2026) adds taken out of the state files
    (removed_at, run_prev, the asked_* question memos), and the absence count's top-level keys (absent_runs,
    absent_slots), for a differential against a commit before them: membership itself must stay byte-identical."""
    import json
    res = {}
    for k, v in outputs.items():
        if os.path.basename(k) in ("state_matched.json", "state_new.json"):
            try:
                o = json.loads(v)
                for f in ABSENCE_KEYS:
                    o.pop(f, None)
                for r in (o.get("patients") or {}).values():
                    for f in [f for f in r if f in APP_REMOVAL_KEYS or f.startswith("asked_")]:
                        r.pop(f)
                v = json.dumps(o, sort_keys=True).encode()
            except Exception:
                pass
        res[k] = v
    return res


_VITAL_SECTION = re.compile(r"\nVITAL CULTURES \(\d+\)\n.*?\n(?=\n)", re.S)
_RUN_LOG_REWORDED = (re.compile(r"^CULTURE ALERTS \(Chris 07\.12\.2026: .*\((\d+)\)$"),
                     re.compile(r"^out/culture_alerts\.txt: (\d+) culture alert\(s\) \(build; .*\)$"))


def recon_without_vital(text):
    """recon.txt with the VITAL CULTURES section (Chris 13.12.2026) taken out: from its heading to the blank line."""
    return _VITAL_SECTION.sub("", text)


def without_vital_cultures(outputs):
    """{relpath: bytes} with the change of 13.12.2026 taken out, for a differential against a commit before it: the
    IDP Culture Alerts Drive file (out/post_ops/NN_culture_alerts.json, culture_alerts_none.txt, culture_alerts_part*.txt
    and its INDEX.txt line) left out on every side; recon.txt without its VITAL CULTURES section; recon.json without its
    "vital" key; the run log's VITAL CULTURES lines out and its two reworded culture alerts lines kept to their counts;
    "the rebuilt file is filed" / "kept" of the post rebuild note read alike. Every other file unchanged."""
    res = {}
    for k, v in outputs.items():
        b = os.path.basename(k)
        if "post_ops" in k and re.match(r"^(\d\d_culture_alerts\.json|culture_alerts_none\.txt|culture_alerts_part\d+\.txt)$", b):
            continue
        if "post_ops" in k and b == "INDEX.txt":
            v = b"\n".join(l for l in v.split(b"\n") if b"_culture_alerts.json" not in l)
        elif b == "recon.txt":
            v = recon_without_vital(v.decode("utf-8")).encode("utf-8")
        elif b == "recon.json":
            try:
                o = json.loads(v.decode("utf-8"))
                o.pop("vital", None)
                v = json.dumps(o, sort_keys=True).encode("utf-8")
            except ValueError:
                pass
        elif b == "run_log.txt":
            out = []
            for l in v.decode("utf-8").split("\n"):
                if l.startswith("VITAL CULTURES (email"):
                    if out and out[-1] == "":
                        out.pop()
                    continue
                if l.startswith("VITAL CULTURES "):   # the records read and digest sites unknown lines
                    continue
                for i, rx in enumerate(_RUN_LOG_REWORDED):
                    m = rx.match(l)
                    if m:
                        l = ("CULTURE ALERTS (%s)" if i == 0 else "out/culture_alerts.txt: %s culture alert(s)") % m.group(1)
                out.append(l)
            v = "\n".join(out).encode("utf-8")
        if b in ("run_items_post.txt", "run_items_all.txt", "run_log.txt", "recon.txt", "recon.json") or b.startswith("state_"):
            v = v.replace(b"the rebuilt file is filed", b"the rebuilt file is kept")
        res[k] = v
    return res


# ------------------------------------------------------------------ IDP Feed schema 8 (Chris 17.12.2026)
FEED_TAB_OPS = ("feed_wa", "feed_off_list", "feed_as_list")


def _strip_state(o):
    """A state object without the schema 8 keys: synth '_wa' of every record, the top-level 'off_list'."""
    if isinstance(o, dict):
        o.pop("off_list", None)
        for r in (o.get("patients") or {}).values() if isinstance(o.get("patients"), dict) else []:
            if isinstance(r, dict) and isinstance(r.get("synth"), dict):
                r["synth"].pop("_wa", None)
    return o


def _no_as_facts(r):
    """A Feed Patients row with CrCl and Weight (L, M) blank: from the AS list since 22.12.2026, the AMS block before."""
    return r[:11] + ["", ""] + r[13:] if isinstance(r, list) and len(r) > 12 else r


def _fp_ops(ops, width=28, last="AB", facts=_no_as_facts):
    """Feed Patients ops cut back to A..AB (schema 7; or `width` columns, to `last`): the range end and every row (null rows stay null); and the header
    row taken out of every Feed Patients op on every side (a stage read written by this code carries the schema 8
    header, so the code before rewrites it as a migration: that row is the one expected difference)."""
    out = []
    for op in ops if isinstance(ops, list) else []:
        m = re.match(r"^('Feed Patients'!A)(\d+):(A[BDE])(\d+)$", op.get("range") or "") if isinstance(op, dict) else None
        if m:
            vals = [facts(r[:width]) if isinstance(r, list) and r[:1] != ["pid"] else r[:width] if isinstance(r, list) else r for r in op.get("values") or []]
            r1 = int(m.group(2))
            if r1 == 1 and vals and isinstance(vals[0], list) and vals[0][:1] == ["pid"] and "Updated" in vals[0]:
                vals, r1 = vals[1:], 2
            if not vals:
                continue
            op = dict(op, range="%s%d:%s%s" % (m.group(1), r1, last, m.group(4)), values=vals)
            op.pop("parts", None)   # coalesce bookkeeping: the header op merged with the rows on the migrating side
        out.append(op)
    return out


def _state_line(l):
    m = re.match(r'^("P\d+":)(\{.*\})(,?)$', l)
    if m and '"_wa":' in l:
        r = json.loads(m.group(2))
        if isinstance(r.get("synth"), dict):
            r["synth"].pop("_wa", None)
        return m.group(1) + json.dumps(r, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + m.group(3)
    return l


# 23.12.2026: a run without in/chain.txt writes a full base for that reason; before, the fixture's patch was tried and too large
FULL_WHY = re.compile(r"PATCH LARGE \(the patch is over 60% of the full state\)|no CHAIN OK line with a sha256 in in/chain\.txt")


def without_feed_tabs(outputs):
    """{relpath: bytes} with IDP Feed schema 8 (Chris 17.12.2026) taken out, for a differential against a commit before
    it: the state's synth '_wa' and top-level 'off_list' (state json files; the packed parts joined into one part1.txt
    on every side, since the longer lines move the part boundaries, headers and manifest sizes masked), the Feed
    Patients columns AC to AE (AE: schema 9), and the text of CrCl and Weight on every side (_no_as_facts) (feed ops, coalesced post ops, feed_desired.json, the read ranges in INDEX.txt), the
    three tab op files (out/feed/tab_*_ops.json, feed_tabs_desired.json, post_ops NN_feed_wa|off_list|as_list.json with
    their INDEX lines, READS rows and FEED TABS block; later files renumbered), the full base reason (FULL_WHY), the Schema text masked on every side,
    the FEED TABS and FEED NOTE note lines. Outputs without them come back with only the masks applied."""
    res = {}
    parts = {}
    for k, v in outputs.items():
        b = os.path.basename(k)
        if b in ("feed_tabs_desired.json",) or re.match(r"^tab_[a-z_]+_ops\.json$", b):
            continue
        m = re.search(r"(^|.*/)state_parts/part(\d+)\.txt$", k)
        if m:
            parts.setdefault(m.group(1), []).append((int(m.group(2)), v)); continue
        try:
            if b in ("state_matched.json", "state_new.json", "state.json") and (b'"_wa"' in v or b'"off_list"' in v):
                v = json.dumps(_strip_state(json.loads(v.decode("utf-8"))), ensure_ascii=False, separators=(",", ":"),
                               sort_keys=True).encode("utf-8")
            elif re.search(r"(^|/)state_parts/manifest\.json$", k):
                o = json.loads(v.decode("utf-8"))
                v = json.dumps({"date": o.get("date")}, sort_keys=True).encode("utf-8")
            elif b == "feed_desired.json":
                o = json.loads(v.decode("utf-8"))
                o["Feed Patients"] = [_no_as_facts(r[:27]) for r in o.get("Feed Patients") or []]
                v = json.dumps(o, ensure_ascii=True).encode("utf-8")
            elif b == "ops.json" or re.match(r"^\d{2}_feed_ops\.json$", b):
                v = json.dumps(_fp_ops(json.loads(v.decode("utf-8"))), ensure_ascii=True).encode("utf-8")
            elif b == "schema_feed_ops.json" or re.match(r"^\d{2}_feed_schema\.json$", b):
                v = b"(schema masked)"
            elif b == "schema_reg_ops.json" or re.match(r"^\d{2}_register_schema\.json$", b):
                v = re.sub(rb"schema_version [89];", b"schema_version 7;", v)   # the shared version; the register itself is unchanged
            elif re.match(r"^\d{2}_state_parts\.json$", b):   # the state files: their titles without the part count
                o = json.loads(v.decode("utf-8"))
                v = json.dumps(sorted({re.sub(r" \(part \d+ of \d+\)$", "", x.get("title", "")) for x in o})).encode("utf-8")
        except (ValueError, AttributeError, TypeError):
            pass
        res[k] = v
    for d, ps in parts.items():   # one joined part per state_parts dir, the header and sha masked
        lines = []
        for _, v in sorted(ps):
            lines += v.decode("utf-8").rstrip("\n").split("\n")[1:]
        lines = [_state_line(l) for l in lines if not l.startswith('"off_list":')]
        res[d + "state_parts/part1.txt"] = ("IDP-STATE - part -/- sha256=-\n" + "\n".join(lines) + "\n").encode("utf-8")
    for d in {os.path.dirname(k) for k in res if os.path.basename(os.path.dirname(k)) == "post_ops"}:
        drop = sorted(int(os.path.basename(k)[:2]) for k in res if os.path.dirname(k) == d
                      and re.match(r"^\d{2}_(%s)\.json$" % "|".join(FEED_TAB_OPS), os.path.basename(k)))
        nops = 0
        for k in [k for k in res if os.path.dirname(k) == d and re.match(r"^\d{2}_(%s)\.json$" % "|".join(FEED_TAB_OPS), os.path.basename(k))]:
            try:
                nops += len(json.loads(res[k].decode("utf-8")))
            except ValueError:
                pass
            del res[k]
        back = lambda m: "%02d" % (int(m.group(1)) - sum(1 for x in drop if x < int(m.group(1))))
        for k2 in sorted([k2 for k2 in res if os.path.dirname(k2) == d]):
            m = re.match(r"^(\d{2})_(.+)$", os.path.basename(k2))
            if m and drop and int(m.group(1)) > drop[0] and not re.match(r"^\d{2}_(%s)\.json$" % "|".join(FEED_TAB_OPS), m.group(0)):
                res[os.path.join(d, "%s_%s" % (back(m), m.group(2)))] = res.pop(k2)
        ik = os.path.join(d, "INDEX.txt")
        if ik not in res:
            continue
        out, dropped_reads, skip = [], 0, False
        names = ["%02d_%s.json" % (n, w) for n in drop for w in FEED_TAB_OPS]
        for l in res[ik].decode("utf-8").split("\n"):
            if l.startswith("FEED TABS ("):
                if out and out[-1] == "":
                    out.pop()
                skip = True; continue
            if skip:
                if l.startswith(tuple("%02d | " % n for n in drop)):
                    continue
                skip = False
            if any(n in l for n in names):
                if re.match(r"^\d{2} \| \S+ \| ops ", l):
                    dropped_reads += 1
                continue
            if drop:
                l = re.sub(r"^(\d{2})(?= \| )", back, l)
                l = re.sub(r"(?<=in/readback/)(\d{2})(?=_)", back, l)
                l = _NN_FILE.sub(back, l)
                l = re.sub(r"(?<=its Meta op is replaced by )(\d{2})", back, l)
            l = re.sub(r"('Feed Patients'!A\d+:)A[DE](\d+)", r"\1AB\2", l)
            l = re.sub(r"(get_values 'Feed Patients'!A)1:", r"\g<1>2:", l)   # the header row (see _fp_ops)
            l = re.sub(r"'Schema'!A1:D\d+", "'Schema'!A1:D-", l)
            l = re.sub(r"\| \d+ file\(s\) \|", "| - file(s) |", l)
            l = FULL_WHY.sub("(full base reason)", l)
            out.append(l)
        for i, l in enumerate(out):
            m = _READS_HDR.match(l)
            if m and (dropped_reads or nops):
                out[i] = "READS (%d get_values for %d op(s)): " % (int(m.group(1)) - dropped_reads, int(m.group(2)) - nops) + l[m.end():]
                break
        res[ik] = "\n".join(out).encode("utf-8")
    return res


# ------------------------------------------------------------------ IDP Feed schema 9 (Chris 24.12.2026)
def without_earlier_pids(outputs):
    """{relpath: bytes} with Feed Patients 'Earlier pid(s)' (AE) taken out and nothing else, for a differential against a
    commit that already has schema 8 (older ones: without_feed_tabs): the feed ops cut to A..AD without their header row
    (_fp_ops), feed_desired.json, the ranges in INDEX.txt; the Feed Schema and Meta ops masked, the register's version."""
    res = {}
    for k, v in outputs.items():
        b = os.path.basename(k)
        if b == "feed_desired.json":
            o = json.loads(v.decode("utf-8"))
            o["Feed Patients"] = [r[:29] for r in o.get("Feed Patients") or []]
            v = json.dumps(o, ensure_ascii=True).encode("utf-8")
        elif b == "ops.json" or re.match(r"^\d{2}_feed_ops\.json$", b):
            v = json.dumps(_fp_ops(json.loads(v.decode("utf-8")), 30, "AD", lambda r: r), ensure_ascii=True).encode("utf-8")
        elif b == "schema_feed_ops.json" or re.match(r"^\d{2}_feed_schema\.json$", b):
            v = b'"(schema masked)"'
        elif b == "schema_reg_ops.json" or re.match(r"^\d{2}_register_schema\.json$", b):
            v = v.replace(b"schema_version 9;", b"schema_version 8;")
        elif k.endswith("post_ops/INDEX.txt"):
            t = re.sub(r"('Feed Patients'!A\d+:)AE(\d+)", r"\1AD\2", v.decode("utf-8"))
            t = re.sub(r"(get_values 'Feed Patients'!A)1:", r"\g<1>2:", t)   # the header row (see _fp_ops)
            v = re.sub(r"'Schema'!A1:D\d+", "'Schema'!A1:D-", t).encode("utf-8")
        res[k] = v
    return res
