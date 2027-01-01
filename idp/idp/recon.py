#!/usr/bin/env python3
"""Daily reconciliation (Chris, 27.11.2026): one list of every discrepancy between the tasks that share IDP data
(culture digest, AMS app, daily run, Gemini, history audit), each either settled by the run or marked for Chris.

Usage:
  recon.py --date YYYY-MM-DD --out out/recon.txt
           [--svc in/service_list.json --roster-yday in/roster_yday.txt]
           [--recaps in/recaps_yday.txt]          lines "<ISO send time>|<subject>" of yesterday's recap emails
           [--state out/state_new.json --census out/census.json]
           [--coverage out/feed/coverage.txt] [--vqueue out/vqueue.txt]
           [--queue in/reg_queue.json] [--glog in/reg_glog.json]
           [--digest in/digest.txt --cultures in/cultures.txt]   digest plain text: first line "Culture Digest dd/mm/yyyy"
           [--missing out/missing_cultures.txt] [--fixed out/fixed.txt]
           [--reg-sheet in/reg_Register.json --feed-dir in/feed_now]   register (read this morning) vs the feed Gemini had (read before the run wrote it)
           [--evolution out/evolution.json]      idp10 evolve: counts of NEW / AMENDED / RETRACTED, unexplained (CHECKED)
           [--review in/feed_now/review.json]    Gemini Review tab: Escalated rows and rejected points (NEEDS YOU)
           [--items <file>]      run items, one per line (e.g. "possibly gone: P0123 ...", "ROOM UNRESOLVED ...",
                                 "merge P0001 into P0002"); each non-empty line is an item with its own key, routed
                                 by its tag or by run_item_route() (see Routing)
           [--run-log <file>]    the run log (default run_log.txt next to --out)
           [--archive in/cx_archive.json]   VITAL CULTURES (Chris 13.12.2026, vital.py): positive sterile site cultures
                                 and carbapenem resistant or VRE isolates of census patients in the structured culture
                                 rows of the Register (--reg-sheet) and Feed Cultures (--feed-dir), on no record in the
                                 archive's 'Finalised results', the Culture Digest (--digest) or the daily Cultures
                                 files of the last 14 days (--cultures): a section after SETTLED BY THE RUN, one line
                                 each with its own key [v<8 hex>], never under NEEDS YOU and never counted there, left
                                 out when empty; without --archive (or with no archive read) no section
           [--keep-state]        write the "recon" block (hold counters and today's log) into the --state file
           [--resolved <json>]   items Chris answered: a list of {key, until} or the 'Answered Items' tab get_values
                                 (Key | Date answered | Item | Chris answer | Applied as | Until); listed keys are skipped
                                 while until is empty or >= today, and counted under CHECKED
           [--learned <file>]    the 'Learned Rules' tab get_values (No | Date | Rule | From | Status | Notes) or a text
                                 file of "dd/mm/yyyy | rule text | from item key or RULE"; rules dated yesterday or today
                                 (active or proposed) go under RULES LEARNED FROM YOUR ANSWERS as L<No>; a proposed
                                 rule (drawn from a plain answer, 28.11.2026) says "binds tomorrow unless you reply undo"

Routing (Chris, 29.11.2026): the email carries under NEEDS YOU only membership or process decisions that need Chris
(an off-list patient followed or not, a discharged or deceased patient to remove, an ambiguous same-stay merge, the AMS
app import, a culture digest without its file). Every other item gets its key and goes one of four routes, never dropped:
  cards_clinical  conflicts, plans not applied, disputes between teams: only the "!!" lines of the Recap and WhatsApp
                  Handout cards (cards.py renders them from the synthesis at build)
  cards_culture   cultures not on file or not updated (out/missing_cultures.txt lines, and the run items this router
                  already classifies as culture: the [culture] tag, or a line starting "no record after N d", "possible
                  missing culture", "culture(s) not on file / not updated"): since Chris 07.12.2026 the run log only,
                  under CULTURE ALERTS, never on a card, never under NEEDS YOU (no fallback when no card shows it).
                  build lists them in out/culture_alerts.txt, a local run log file (no Drive file since 13.12.2026)
  gemini          register coverage and block gaps, Gemini queue and log, Gemini review rows, Verification findings, run
                  items about them: left with Gemini; one reaches NEEDS YOU, as "Unsolved with Gemini for N runs: ...",
                  only when its hold id was raised in each of the last HOLD_RUNS (3) runs (see hold counter below)
  note            technical run notes (toolkit behaviour, handoff reads, display quirks, orphans that need no decision)
The clinical cards route is kept only for what reached a card: build's out/cards_rendered.json of today must show it
(missing or of another day: every clinical item stays under NEEDS YOU, WARN); a clinical run item must find its drug
or 3 words of its conflict on its patient's card. A conflict or not applied line missing from its card and a clinical
run item whose named patients do not all carry a matching "!!" line stay under NEEDS YOU, so a typo never hides an
item. Culture items (cards_culture) are never checked against a card (Chris 07.12.2026).
All four go to the run log (--run-log, default run_log.txt next to --out) and, with --keep-state, into the state.
Run items (--items) carry an optional route tag in front: [membership] or [decision] (NEEDS YOU), [clinical],
[culture], [gemini], [note] (or [tech]); the tag is dropped before keying. Whatever the tag, a state chain item, an
item about Chris's answers or rules, and any line with a membership word (possibly gone, discharged, died, re-entered,
merge, same stay, remove, conflicting MRN, ...) stay under NEEDS YOU; then the tag, else run_item_route()'s rules; a
line no rule recognises stays under NEEDS YOU. One exception, before all of these: yesterday's late note, "(late dd/mm)
[note] ...", goes to the run log only; any other late line is read as untagged text.
Hold counter (--keep-state): the state's top-level "recon" block keeps "runs" (run dates), "read" ({source: dates the
source of that item kind was read}) and "held" ({hold id: {"dates", "key", "text", "src"}}). The hold id is specific
to one item (hold_id(): the kind alone only for the one daily count of coverage, register gaps or queue; the log's
orders and tab; the Verification row id; the review row's date, pid and point; a run item's text before its first
colon when that has 3 words or more, else its whole text with digits masked); two items sharing one are both kept. N = how many of the
latest dates its source was read, in a row, raised it. An item absent on a day its source was read is solved and
drops out; absent on a day its source was not read, its count is left as it was. A same-day re-run counts once; a
re-run of an older date keeps later dates. A surfaced item carries its hold id as its key, so Chris's answer to it
suppresses it on later days whatever its text. "recon" also keeps "log", today's routed and NEEDS YOU items, for
audit; post runs recon before the state patch so the block travels with tomorrow's state.
Auto-close of Gemini disputes (Chris 17.12.2026, go 18.12.2026): a Gemini dispute (a Gemini Review row, or a run item
left with Gemini that reads as a disputed point, R_DISPUTE) is closed by the run instead of surfacing when (1) (only with
AUTOCLOSE_OFF_ON, which ships False since 01.01.2027: Chris, a clinical dispute stays open after the patient leaves) its
patient is off the list, whenever they left (gone_state(), Chris 23.12.2026: not on today's --census, neither the pid, nor
the record it was merged into, nor a newer record of the patient, nor one with its MRN; signed off patients still followed,
cs_id_offlist, are off the list; a Watch row, or a row still Active in the feed written before the removal, keeps nothing
open) and its hold counter is at
AUTOCLOSE_OFF_RUNS (2) or more, or (2) (only with AUTOCLOSE_RULES_ON, which ships False: free text keyword matching cannot yet tell whether Gemini
or the run is right) a spec rule of AUTOCLOSE_RULES settles it in the run's favour (read from
Gemini's statement only, never the run's reply or the item header: every word group matches, a "toward" pattern shows
Gemini's own statement plainly affirming the run's choice, no "against" pattern says the run broke the rule or missed
something, no "unless" word (drug dates); the deny list, clinical words and for the format rules drug names, reads the
whole item text, the run's reply included; unclear stays open) and its counter is at AUTOCLOSE_RULE_RUNS (3) or more. A run item is a dispute only by
its own side (R_DISPUTE on the text without the run's reply). Each closure is one Answered Items row in out/autoclose_rows.json (next to --out; post appends it after
out/answered_rows.json), "Applied as" "auto-closed: patient off service|discharged|removed after N runs" or
"auto-closed: rule <name> after N runs (<cite>)", keyed by the dispute's fact (a review row's hold id: Gemini's date,
pid and statement; a run item's text without the run's reply, "row N" masked, pids and dates kept), so the same point is skipped from then on (counted under
CHECKED, never as one of Chris's answers) and a new fact from Gemini is a new key that counts from 1 (the held entry
keeps "closed_key"; with AUTOCLOSE_OFF_ON a dispute closed because its patient was gone comes back while its own pid is on the
census, the feed and the census both read; closed again, it writes no
new row and counts under CHECKED, its first reason standing). The closed item text in the rows, the run log and the
JSON summary carries no dose and no dash. Today's closures are one counted line under SETTLED BY THE RUN, a run log section and
"auto_closed" in the JSON summary; on the first day with closures the run log and stdout carry "[note] auto-close: <n>
held disputes closed on the first run" (the state's recon block then keeps "autoclose_since"). With no closure every
output is as before.
Merged records (Chris 23.12.2026): a pid in the state's "merged" map (state_merge.py) is read as the pid it ends on. A
Gemini Review row, a run item left with Gemini and a Verification finding are shown under the live pid, and auto-close
judges a dispute by the live patient. Every key is built from the pid as written, so the count, an answer and an earlier
closure hold; a run item left with Gemini or tagged [gemini] and rewritten with the live pid keeps the key it had under
the old one, and one point (date, field, view, statement) in rows of both pids is one item. A dispute closed under the old pid
stays closed: a merge moves open disputes only.

Every NEEDS YOU line ends with a stable key, e.g. "3. ... [k3f9a21c0]": "k" + the first 8 hex of
sha1(scope | kind | text without dates and times). The body ends with the HOW TO ANSWER footer; recon_reply.py
reads Chris's reply to it the next morning.

Every input is optional: a missing one is reported as "not checked". Writes the text body to --out and a JSON
summary next to it. Exit 0 always; prints RECON OK with counts.
"""
import argparse, datetime as dt, hashlib, itertools, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from state_merge import live_pid


def load(p):
    if not p or not os.path.exists(p):
        return None
    t = open(p, encoding="utf-8", errors="ignore").read()
    if p.endswith(".json"):
        try:
            return json.loads(t[t.find("{") if t.lstrip()[:1] != "[" else t.find("["):])
        except Exception:
            return None
    return t


def toks(name):
    return {t for t in re.sub(r"[^a-z ]+", " ", (name or "").lower()).split() if len(t) >= 3}


def same_person(a, b):
    ta, tb = toks(a), toks(b)
    return bool(ta and tb) and len(ta & tb) >= min(2, len(ta), len(tb))


def sheet_rows(o):
    if isinstance(o, dict):
        return o.get("values") or []
    return o or []


DATE_RE = re.compile(r"\b\d{4}-\d{2}-\d{2}(?:T[\d:.]+Z?)?\b|\b\d{1,2}[/.]\d{1,2}(?:[/.]\d{2,4})?\b|\b\d{1,2}:\d{2}Z?\b")
FOOTER = ("HOW TO ANSWER: reply to this email. Under any item, or anywhere, write its number and your answer, "
          "e.g. \"3: discharged, take her off the list\". Start a line with RULE: to teach a general rule, e.g. "
          "\"RULE: BioFire Staph in 1 of several sets is a contaminant unless repeated\". Write \"undo\" after a "
          "learned rule's number to drop it. The next morning run applies every answer and lists what it learned.")


def item_key(scope, kind, text):
    """Stable key of a NEEDS YOU item (28.11.2026): the same issue on another day keeps its key, so Chris's answer
    sticks. Dates and times in the text are dropped before hashing; counts and names are kept."""
    norm = re.sub(r"\s+", " ", DATE_RE.sub("", text)).strip().lower()
    return "k" + hashlib.sha1(("%s|%s|%s" % ((scope or "").strip().lower(), kind, norm)).encode("utf-8")).hexdigest()[:8]


HOLD_RUNS = 3
ROUTE_OF_KIND = {"conflict": "cards_clinical", "not_applied": "cards_clinical", "missing_culture": "cards_culture",
                 "coverage": "gemini", "register_gap": "gemini", "queue_held": "gemini", "glog_backup": "gemini",
                 "glog_frozen": "gemini", "verification": "gemini", "review": "gemini"}
HOLD_BY_KIND = {"coverage", "register_gap", "queue_held", "glog_backup", "glog_frozen"}   # counts change daily
TAGS = {"membership": "need", "decision": "need", "clinical": "cards_clinical", "culture": "cards_culture",
        "gemini": "gemini", "note": "note", "tech": "note"}
R_CULTURE = re.compile(r"^(no record after \d+ ?d|possible missing culture|cultures? not (on file|updated))", re.I)
R_CHAIN = re.compile(r"(state chain|\bchain\b|sha mismatch|accept.chain|fallback to (the older )?base)", re.I)
R_ANSWER = re.compile(r"(chris('s)? answers?|answered items?|\bk[0-9a-f]{8}\b|unparsed|learned rules?|\bundo\b|\bRULE:)", re.I)
R_GEMINI = re.compile(r"^(gemini|verification|register (block|blocks|coverage)|register:)", re.I)
R_TECH = re.compile(r"\b(toolkit|tool|container|restarted|build note|export|truncated|markdown|read by hand|matcher|"
                    r"display|headers?|falls under the group|coverage gate|state chain|sendcheck|stage log|off.schedule|"
                    r"found by surname|ward.doc row|no current \w+ row)\b", re.I)
R_MEMBER = re.compile(r"(possibly gone|discharged|passed away|deceased|\bdied\b|re.?entered|re.?entry|\bmerge\b|same stay|"
                      r"new by standing|off the census|off.list|left the AS list|no ID consult|still listed|room unresolved|"
                      r"\bfollowed\b|\bremove\b|(conflicting|different|two|wrong|duplicate) MRNs?|MRNs? (differ|conflict|mismatch)|"
                      r"duplicate (pid|patient|record|admission)|same (person|patient)|still on (the )?(ID )?list)", re.I)
# a missing MRN is never asked for nor mentioned in the email (Chris 28.12.2026). The mention is taken out only where it
# stands on its own (strip_mrn); an item that says nothing else goes to the run log (mrn_only). Two MRNs that differ
# stay a question (R_MEMBER)
_NO_MRN = (r"(?:MRNs?:? ?(?:\?|(?:is |are |was |were )?(?:missing|unknown|blank|empty|not (?:known|given|stated|recorded|on file|found|available)))"
           r"|(?:no|missing|unknown|blank|without (?:an? )?)\s?MRNs?(?! (?:conflict|match|clash|change))"
           r"|asks? (?:for )?(?:the|an?|his|her|their) MRNs?)")
_MRN = r"(?:(?:and|but|also|the)\s+)*(?<!\w)" + _NO_MRN + r"(?!\w)"
R_NO_MRN = re.compile(r"(?<!\w)" + _NO_MRN + r"(?!\w)", re.I)
# the mention on its own: in brackets; opening a sentence ("MRN blank. X", "MRN missing: X", "The MRN is missing and X");
# closing a clause ("X, no MRN, Y", "X but no MRN, Y", "X, MRN missing too")
MRN_ASIDE = re.compile(r"\s*\(" + _NO_MRN + r"\)"
                       r"|(?:^|(?<=[.;:!?\]]\s))" + _MRN + r"(?:\s*[.,;:]\s*|\s+(?:and|but)\s+|\s*$)"
                       r"|(?:,\s*|\s+(?=(?:and|but)\s))" + _MRN + r"(?:\s+(?:too|also))?(?=\s*(?:[.,;:?!)]|$))", re.I)
# words that say nothing beyond "the MRN is missing"; any other word keeps the item, unless it names the patient
MRN_FILLER = set("""a an and are as at be both but by for from has have in is it its no not of on the their there this to two was were with
missing unknown blank empty patient patients register row rows block blocks cell sheet feed record records verification review""".split())


def strip_mrn(t):
    """t without the mentions of a missing MRN that stand on their own (MRN_ASIDE). A mention inside a sentence
    ("the census has no MRN for P0001, so ...") is left as written: taking it out would garble the item."""
    return MRN_ASIDE.sub("", t).strip() if R_NO_MRN.search(t or "") else t


def patient_words(*sources):
    """Per patient of a census or a state: the words that name them (name words, room, pid), lower case."""
    out = []
    for src in sources:
        ps = (src or {}).get("patients") if isinstance(src, dict) else None
        for pid, p in (ps.items() if isinstance(ps, dict) else [(q.get("pid"), q) for q in ps or [] if isinstance(q, dict)]):
            if isinstance(p, dict):
                out.append(set(re.findall(r"[\w'/-]+", " ".join(str(x or "") for x in (pid, p.get("name"), p.get("room"))).lower())))
    return out


def mrn_only(t, who=()):
    """True when t mentions a missing MRN and says nothing else (the run's own reply is not read): no "?", and every
    other word is filler or names one patient of `who` (patient_words). A drug, an organism, a bed, a name `who` does
    not hold: the item stays."""
    b = re.sub(r"^\[\w+\]\s*", "", without_reply(t))
    rest = R_NO_MRN.sub(" ", b)
    left = {w.lower() for w in re.findall(r"[\w'/-]+", rest)} - MRN_FILLER
    return bool(R_NO_MRN.search(b)) and "?" not in rest and (not left or any(left <= p for p in who))


R_ORPHAN = re.compile(r"\borphan\b", re.I)
R_CLINICAL = re.compile(r"(conflict|\bvs\.?\b|not applied|refused|disagree|dispute|to verify|we don't agree)", re.I)
ROUTE_TITLES = [("cards_clinical", "ON THE ROUND CARDS ONLY, CLINICAL (\"!!\" lines of the Recap and WhatsApp Handout)"),
                ("cards_culture", "CULTURE ALERTS (Chris 07.12.2026: never in the email or on the cards; every alert is in "
                                  "out/culture_alerts.txt, a local run log file; the email has VITAL CULTURES, 13.12.2026)"),
                ("gemini", "HELD WITH GEMINI (in the email only once unsolved for %d runs)" % HOLD_RUNS),
                ("note", "RUN NOTES (technical, no decision needed)")]


def run_item_route(t, who=()):
    """(route, text) of one run item line. A "(late dd/mm) [note]" line is a run note. Then, whatever the tag: a
    state chain item (a lost patch can lose membership changes), an item about Chris's answers or rules, or any membership word stays under NEEDS YOU. Then a
    leading [tag] gives the route; else the first rule that matches, in this order: culture, Gemini, clinical (also
    when technical words are there too: the card check decides), technical, orphan (technical); else NEEDS YOU. A cards route is only kept when the item is on a card (recon main)."""
    if re.match(r"\(late \d{1,2}/\d{1,2}\)\s*\[note\]", t, re.I):
        return "note", t   # history, whatever words it holds; text left as written, so its key is unchanged
    raw, only = t, mrn_only(t, who)
    m = re.match(r"^\[(\w+)\]\s*", t)
    tag = m.group(1).lower() if m and m.group(1).lower() in TAGS else None
    if tag:
        t = t[m.end():].strip()
    t = strip_mrn(t)
    if R_CHAIN.search(t) or R_ANSWER.search(t) or R_MEMBER.search(t):
        return "need", t
    log = re.sub(r"^\[\w+\]\s*", "", raw) if tag else raw   # the run log keeps the text as written
    if only:
        return "note", log
    if tag:
        return TAGS[tag], log if TAGS[tag] == "note" else t
    for rx, route in ((R_CULTURE, "cards_culture"), (R_GEMINI, "gemini"), (R_CLINICAL, "cards_clinical"),
                      (R_TECH, "note"), (R_ORPHAN, "note")):
        if rx.search(t):
            return route, t
    return "need", t


SRC_OF_KIND = {"coverage": "coverage", "register_gap": "register", "queue_held": "queue", "glog_backup": "glog",
               "glog_frozen": "glog", "verification": "vqueue", "review": "review", "run_item": "items"}

# Auto-close of Gemini disputes (Chris 17.12.2026, go 18.12.2026): see the module docstring.
AUTOCLOSE_OFF_RUNS = 2
# Chris 01.01.2027: a dispute stays open after its patient leaves the list, and one closed that way before never comes back
AUTOCLOSE_OFF_ON = False
AUTOCLOSE_RULE_RUNS = 3
# Rule closures (updates_nonid, abx_line_grammar, as_list_wins) ship switched off (fourth review, 18.12.2026): free text
# keyword matching cannot yet tell whether Gemini or the run is right.
AUTOCLOSE_RULES_ON = False
# the class labels of the SETTLED BY THE RUN line, as the spec writes them (a rule class: "rule <name>")
AUTOCLOSE_LABELS = {"off service": "patient off service (signed off patients still followed included)",
                    "discharged": "patient discharged", "removed": "patient removed"}
AUTOCLOSE_APPLIED = "auto-closed: "   # the 'Applied as' prefix that marks an auto-closed row of Answered Items
R_DISPUTE = re.compile(r"\bgemini('s)? (review|point|dispute)|\b(rejected|partly|disagrees?|disputed?)\b", re.I)
R_PID = re.compile(r"\bP\d{4,6}\b")   # a pid-shaped token: P followed by digits
# clinical words: a dispute that carries one is clinical, never settled by a format rule
DENY_CLINICAL = [r"\bdos(e|es|ed|ing)\b", r"\bmg\b", r"\bq\d+h\b", r"\brenal\b", r"\blevels?\b", r"\ballerg",
                 r"\bresist", r"\bMIC\b", r"\bwrong drug\b", r"\bC\.? ?diff", r"\bcultures?\b", r"\bsensitiv",
                 r"\bsusceptib", r"\btoxic", r"\bCrCl\b", r"\bdialys", r"\bduration\b", r"\bindication\b",
                 r"\binteraction", r"\bcontraindicat", r"\bside effect", r"\badverse\b", r"\bdosag", r"\btroughs?\b",
                 r"\bCDI\b", r"\bAKI\b", r"\bswitch(ed|es|ing)?\b", r"\b\d+ ?(g|gm|mcg|ug|units?|IU|MIU)\b",
                 r"\bcreatinine\b", r"\beGFR\b", r"\bHD\b", r"\bescalat", r"\bESBL\b", r"\bMRSA\b", r"\bVRE\b",
                 r"\bCRE\b", r"\banaphyla", r"\b\d+(\.\d+)? ?(mg|g|gm|mcg|ug|units?|IU|MIU)(/kg)?\b", r"\bmcg\b",
                 r"\bunits?\b", r"\bper kg\b", r"\bq ?\d+ ?h\b", r"\bhourly\b", r"\bBID\b", r"\bTDS\b", r"\bTID\b",
                 r"\bkidney", r"\bCKD\b", r"\bCr\b", r"\bKPC\b", r"\bCRAB\b", r"\bcarbapenemase", r"\bNDM\b",
                 r"\bIV to PO\b", r"\bstep.?down\b"]
# negation, contrast or clinical words: Gemini may be right, never a rule closure (every rule's "against")
NEG_CONTRAST = [r"\bnot\b", r"\bno\b", r"\bnever\b", r"\bno longer\b", r"\bbut\b", r"\byet\b", r"\bhowever\b",
                r"\bthough\b", r"\bexcept", r"\brather than\b", r"\bmistake", r"\boutdated\b", r"\bstale\b", r"\btypo",
                r"\bprevious", r"\banother\b", r"\bdifferent\b", r"\bis ID\b", r"\binfection", r"\bfever", r"\bsepsis\b",
                r"\bseptic", r"\bbacter[ae]mi"]
try:   # the toolkit's own drug list (common._DRUGS) for drug names, with DENY_DRUGS
    from common import _DRUGS as _TOOLKIT_DRUGS
except Exception:
    _TOOLKIT_DRUGS = r"mero\w*|vanco\w*"
# a bare antimicrobial name keeps an updates_nonid or abx_line_grammar dispute open (as_list_wins has its own guard)
DENY_DRUGS = [r"\bcef\w+", r"\bmero\w*", r"\bvanco\w*", r"\bpip\w*", r"\btazo\w*", r"\bcolisti\w*", r"\blinezolid\b",
              r"\bamikacin\b", r"\bgentamicin\b", r"\bgenta\w*", r"\bcipro\w*", r"\blevo\w*", r"\bfluconazole\b",
              r"\bcaspofungin\b", r"\bampho\w*", r"\bclinda\w*", r"\bmetronidazole\b", r"\bazithro\w*", r"\bdoxy\w*",
              r"\btige\w*", r"\bcotrim\w*", r"\b(?:%s)\b" % _TOOLKIT_DRUGS]
_FIELD = r"(?:the )?updates"
_ASK = r"(?:should be|should go|should move|belongs?|go(?:es)?|move) (?:in|to|under|into)"   # Gemini asks: never describes
_PUT = r"(?:should be|belongs?|go(?:es)?|move[sd]?|moving|put|placed?|kept|keep|listed) (?:in|to|under|into)"
_DOC = r"(?:\w+ )?(?:hand.?offs?|handovers?|ward docs?|floors docs?|ICU docs?)"
R_ANY_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2}[/.]\d{1,2}(?:[/.]\d{2,4})?\b")
# name: the spec rule that settles the dispute; "cite" goes into "Applied as". "groups", "toward", "against" and
# "unless" read GEMINI'S STATEMENT only (dispute_statement(): a review row's Statement, a run item's point without its
# header and without the run's reply): every group must match (any pattern of a group); "toward": at least one must
# match: Gemini's own statement plainly affirms the run's choice while asking for what the rule forbids (Gemini asks
# for the event in updates; says the line follows the grammar; says the run used the AS list); "against": none may
# match: Gemini says the run broke the rule or missed something (Gemini may be right), which stays open; "unless": none
# may match (drug dates). "deny" reads the WHOLE item text (header, statement and the run's reply): a clinical word
# or, for the format rules, a drug name keeps it open. Unclear stays open; fewer closures is fine.
AUTOCLOSE_RULES = {
    "updates_nonid": {
        "cite": "spec 6.4: IM and non-ID events go in updates_nonid, not updates",
        "groups": [[r"\bupdates(_nonid)?\b"],
                   [r"\bupdates_nonid\b", r"\bnon.?ID\b", r"\bIM (events?|issues?|updates?)\b", r"\binternal medicine\b"],
                   [r"\bbelongs?\b", r"\bnot (in )?updates\b", r"\binstead of updates\b", r"\bwrong field\b", r"\bplaced?\b",
                    r"\bgo(es)? (in|to|under)\b", r"\bshould be (in|under)\b"]],
        "toward": [r"\b%s %s\b(?!_)" % (_ASK, _FIELD)],
        "against": NEG_CONTRAST + [r"\b%s (the )?updates_nonid\b" % _PUT, r"\bmissing (from|in) (the )?updates_nonid\b",
                    r"\bnot (in )?updates\b(?!_)", r"\binstead of %s\b(?!_)" % _FIELD, r"\bwrong", r"\bdisagree",
                    r"\bincorrect", r"\bmisplaced\b"],
        "deny": DENY_CLINICAL + DENY_DRUGS},
    "abx_line_grammar": {
        "cite": "spec 6.2: the antimicrobial line grammar",
        "groups": [[r"\bantimicrobials?\b", r"\babx\b", r"\bantibiotics?\b", r"\bcourses?\b"],
                   [r"\bgrammar\b", r"\bsyntax\b", r"\bnotation\b"]],
        "toward": [r"\b(follows?|meets?|matches|fits?|in line with) the (antimicrobial |abx )?(line )?(grammar|syntax|notation)\b"],
        "against": NEG_CONTRAST + [r"\b(breaks?|violates?|ignores?|outside|against|wrong|incorrect|invalid|not (in|per)|does ?n.t|"
                    r"not following|fails?|omit|missing|lacks?|absent|without|not shown|requires?|needs?|should|must|"
                    r"printed|misses|no route|no day)"],
        "deny": DENY_CLINICAL + DENY_DRUGS},
    "as_list_wins": {
        "cite": "spec 2: the pharmacy AS list wins over a handoff for restricted and broad spectrum drugs and admission dates",
        "groups": [[r"\bAS list\b", r"\bpharmacy (AS )?list\b", r"\bAS sheet\b"],
                   [r"\bhand.?offs?\b", r"\bhandovers?\b", r"\bward docs?\b", r"\bfloors docs?\b", r"\bICU docs?\b"],
                   [r"\brestricted\b", r"\bbroad.?spectrum\b", r"\badmission dates?\b", r"\badm(itted)? dates?\b",
                    r"\bdate of admission\b"]],
        # Gemini says the run took the AS list's value (and argues for the handoff's): the run's choice, affirmed
        "toward": [r"\b(run|we|claude|recap|notes?|synthesis|line|card)\b[^.;]*\b(used|uses|took|takes|kept|keeps|followed|"
                   r"follows|chose|has|shows?) the (pharmacy )?AS list\b"],
        "against": NEG_CONTRAST + [r"\bAS list (wins|is right|is dogma|rules|should win|prevails|takes precedence)\b",
                    r"\b(should|must) (use|follow|take|have used) the (pharmacy )?AS list\b",
                    r"\b(used|took|followed|taken|take|use|uses|takes|follows)\b[^.;]*\bfrom the %s" % _DOC,
                    r"\b(used|took|followed|taken) the %s" % _DOC, r"\b(per|from|according to|as per|by) the %s" % _DOC,
                    r"\binstead of the (pharmacy )?AS list\b", r"\bignor(ed|es|ing) the (pharmacy )?AS list\b",
                    r"\bnot given\b", r"\bwrong", r"\bincorrect"],
        "deny": DENY_CLINICAL,
        # drug dates are not the AS list's (spec 2: an AS date never beats a ward doc or email date): never closed here;
        # any date in a statement that does not speak of the admission keeps it open
        "unless": [r"start", r"stop", r"discontinu", r"\bbe(gun|gan)\b", r"\bceas", r"\bresum", r"\bheld\b",
                   r"\b(from|since) \d{1,2}[/.]\d", r"\bdrug dates?\b", r"\bcourse dates?\b"],
        "date_needs": r"\badmi(ssion|tted)\b"},
}


R_REPLY = re.compile(r"\s*[;.,\-\u2013\u2014]?\s*\bClaude\b\s*(?::|reply|replied|rejected|accepted|partly|says)|"
                     r"\s*[;.\-\u2013\u2014]\s*Claude\b|\s*\bClaude's\b|\s*\(?\s*\bour (?:reply|reason)\b|"
                     r"\s*;\s*(?:our|run|we)\b|\s*[.;]\s*(?:we|reply|reason)\b", re.I)


def without_reply(text):
    """A run item's text without "Run: " and without the run's reply: cut at the first of "; Claude", ". Claude:",
    " Claude:", a dash before Claude, any "Claude:" token, "Claude's", "our reply", "our reason", "; our", "; run",
    "; we", ". we", ". reply", ". reason"."""
    t = re.sub(r"^Run:\s*", "", text or "")
    m = R_REPLY.search(t)
    return (t[:m.start()] if m else t).strip()


def run_item_close_key(text):
    """The closure key of a run item: its text without the run's reply, "row N" counts masked; pids and dates kept
    (a readmission "Active since 22/12" is a new fact after "Active since 10/12")."""
    t = re.sub(r"\s+", " ", re.sub(r"\brow \d+", "row #", without_reply(text), flags=re.I)).strip().lower()
    return "k" + hashlib.sha1(("run_item@close|" + t).encode("utf-8")).hexdigest()[:8]


def dispute_statement(kind, text, statement=None):
    """Gemini's own point of a dispute: a review row's Statement (column F); a run item's text without "Run: ", without
    the run's reply (from " ; Claude", " ; our", " ; run" on) and without its header (the text before the first colon
    when that has 3 words or more, as hold_id() reads it)."""
    if kind == "review":
        return statement or ""
    t = without_reply(text)
    if ":" in t and len(t.split(":", 1)[0].split()) >= 3:
        t = t.split(":", 1)[1]
    return t.strip()


def autoclose_rule(text, whole=None):
    """The name of the first AUTOCLOSE_RULES entry that settles a dispute in the run's favour, else None. `text` is
    Gemini's statement; `whole` the whole item text (header, statement, the run's reply) for the deny list (the
    statement itself when not given)."""
    for name, r in AUTOCLOSE_RULES.items():
        t = text or ""
        w = re.sub(r"\s*\[escalated\]", "", whole) if whole is not None else t   # recon's own marker is no clinical word
        if any(re.search(p, w + " " + t, re.I) for p in r.get("deny", [])):
            continue
        if all(any(re.search(p, t, re.I) for p in g) for g in r["groups"]) \
                and any(re.search(p, t, re.I) for p in r["toward"]) \
                and not any(re.search(p, t, re.I) for p in r["against"] + r.get("unless", [])) \
                and not (r.get("date_needs") and R_ANY_DATE.search(t) and not re.search(r["date_needs"], t, re.I)):
            return name
    return None


def gone_state(feed_patients, census, state=None):
    """A function live pid (state_merge.live_pid) -> "off service" | "discharged" | "removed" | None (not gone, or
    the feed or the census was not read). Today's census decides, whatever the date of the removal and whatever the
    feed says (Chris 23.12.2026): not gone when the pid, a newer record of the patient (match.newer_record) or
    another one with its MRN is on the list. cs_id_offlist (signed off patients still followed included) is not the
    list. The Feed Patients rows only name the reason: "off service" every row Off service, "discharged" every row
    Off service, Discharged or Watch (a final block), "removed" no row, or a row still Active in the feed written
    before the removal."""
    if not feed_patients or not isinstance(census, dict) or not census.get("patients"):
        return lambda pid: None
    from match import mrn_norm, newer_record
    recs = (state or {}).get("patients") or {}
    listed = {p.get("pid") for p in census["patients"]} | {k for k, r in recs.items() if r.get("active")}
    mrns = ({mrn_norm(p.get("mrn")) for p in census["patients"]} | {mrn_norm((recs.get(k) or {}).get("mrn")) for k in listed}) - {""}
    st = {}
    for r in feed_patients:
        if len(r) > 3 and r[0]:
            st.setdefault(r[0].strip(), []).append((mrn_norm(r[1]), (r[3] or "").strip()))

    def one(pid):
        if not pid:
            return None
        rows = st.get(pid) or []
        if {pid, pid in recs and newer_record(recs, pid)} & listed or mrns & ({m for m, _ in rows} | {mrn_norm((recs.get(pid) or {}).get("mrn"))}):
            return None
        if rows and all(x.startswith("Off service") for _, x in rows):
            return "off service"
        if rows and all(x.startswith(("Off service", "Discharged", "Watch")) for _, x in rows):
            return "discharged"
        return "removed"
    return one


def load_autoclosed(p):
    """{key: 'Applied as'} of the Answered Items rows the run auto-closed ('Applied as' starting AUTOCLOSE_APPLIED).
    --resolved is the 'Answered Items' tab (post passes out/answered_merged.json, {"values": ...}) or a list of
    {key, until}, optionally with "applied" (or "applied_as"); a list entry without it is one of Chris's answers."""
    o, out = load_any(p), {}
    if isinstance(o, list) and all(isinstance(x, dict) for x in o):
        rows = [[x.get("key", ""), "", "", "", x.get("applied") or x.get("applied_as") or "", x.get("until", "")] for x in o]
    else:
        rows = tab_rows(o, "Key") or []
    for r in rows:
        r = [("" if c is None else str(c)) for c in r] + [""] * 6
        if r[0] and r[4].strip().lower().startswith(AUTOCLOSE_APPLIED):
            out[r[0].strip().strip("[]")] = r[4].strip().lower()
    return out


def hold_id(scope, kind, part):
    """The hold id of a Gemini item, keyed like an item: kind alone for the one daily count of its kind (coverage,
    register gaps, queue), else the item's own stable part (log orders and tab, Verification row id, review row date,
    pid and point, a run item's text before its first colon when that has 3 words or more, else its whole text with digits masked)."""
    if kind in HOLD_BY_KIND:
        part = ""
    elif kind == "run_item":
        head = part.split(":", 1)[0].strip()
        part = head if ":" in part and len(head.split()) >= 3 else re.sub(r"\d+", "#", part)   # a daily count does not reset it
    return item_key(scope, kind + "@hold", part)


STOP = set("the and for with our was were from that this not are but has have had his her she him all any one two per via "
           "also still list doc docs email update updates floors handoff service note sheet ams row conflict since".split())


def content_words(t):
    return {w for w in re.findall(r"[a-z][a-z0-9]{2,}", (t or "").lower()) if w not in STOP}


def named_in(t, c):
    """A run item names this card's patient: two name words (or all, for a one word name), or its room and one."""
    nt, tt = toks(c.get("name")), toks(t)
    hit = len(nt & tt)
    if nt and hit >= min(2, len(nt)):
        return True
    try:
        from idp9 import _room_eq
    except Exception:
        _room_eq = lambda x, y: (x or "").upper() == (y or "").upper()
    return hit >= 1 and any(_room_eq(w, c.get("room")) for w in re.findall(r"[A-Za-z]*\d+[A-Za-z]*", t))


def hashlib_sha1(t):
    return hashlib.sha1(t.encode("utf-8")).hexdigest()


def parse_day(v):
    """ISO, dd/mm/yy or dd/mm/yyyy (leading apostrophe allowed) -> ISO date string, or "" when empty or unreadable."""
    v = ("" if v is None else str(v)).strip().lstrip("'").strip()
    if not v:
        return ""
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", v)
    if m:
        return v
    m = re.fullmatch(r"(\d{1,2})[/.](\d{1,2})[/.](\d{2}|\d{4})", v)
    if not m:
        return ""
    y = int(m.group(3)); y += 2000 if y < 100 else 0
    try:
        return dt.date(y, int(m.group(2)), int(m.group(1))).isoformat()
    except ValueError:
        return ""


def load_any(p):
    """A JSON file (any extension) or None."""
    if not p or not os.path.exists(p):
        return None
    t = open(p, encoding="utf-8", errors="ignore").read().strip()
    try:
        return json.loads(t)
    except Exception:
        return None


def tab_rows(o, first):
    """Rows of a get_values result (dict with 'values', or a list of lists) without the header row whose first cell
    is `first`; every cell as a stripped string without a leading apostrophe. None when `o` is not a tab."""
    rows = o.get("values") if isinstance(o, dict) else o
    if not isinstance(rows, list) or not all(isinstance(r, list) for r in rows):
        return None
    rows = [[("" if c is None else str(c)).strip().lstrip("'").strip() for c in r] for r in rows]
    if rows and rows[0] and rows[0][0].lower() == first.lower():
        rows = rows[1:]
    return rows


def load_resolved(p, today):
    """Keys Chris already answered that still hold today. --resolved is a list of {key, until} or the 'Answered Items'
    tab (Key | Date answered | Item | Chris answer | Applied as | Until)."""
    o = load_any(p)
    pairs = []
    if isinstance(o, list) and all(isinstance(x, dict) for x in o):
        pairs = [(x.get("key", ""), x.get("until", "")) for x in o]
    else:
        for r in tab_rows(o, "Key") or []:
            r = r + [""] * 6
            pairs.append((r[0], r[5]))
    out = set()
    for k, until in pairs:
        k = (k or "").strip().strip("[]")
        u = parse_day(until)
        if k and (not (until or "").strip() or (u and u >= today)):
            out.add(k)
    return out


def load_learned(p, today, yday):
    """Rules added since the last email (dated yesterday or today). --learned is the 'Learned Rules' tab
    (No | Date | Rule | From | Status | Notes; active and proposed rules, L-number = No) or a text file of lines
    "dd/mm/yyyy | rule text | from item key or RULE" (L-number = line order)."""
    o = load_any(p)
    rules = []
    rows = tab_rows(o, "No") if o is not None else None
    if rows is not None:
        for r in rows:
            r = r + [""] * 6
            if not r[2] or r[4].lower() not in ("", "active", "proposed"):
                continue
            rules.append({"n": "L" + r[0].upper().lstrip("L"), "date": parse_day(r[1]), "text": r[2], "from": r[3],
                          "status": r[4].lower() or "active"})
    elif p and os.path.exists(p):
        i = 0
        for ln in open(p, encoding="utf-8", errors="ignore").read().splitlines():
            f = [x.strip() for x in ln.split("|")]
            if len(f) < 2 or not f[1]:
                continue
            i += 1
            rules.append({"n": "L%d" % i, "date": parse_day(f[0]), "text": f[1], "from": f[2] if len(f) > 2 else ""})
    return [r for r in rules if r["date"] in (today, yday)]


def roster_names(text):
    out = []
    for ln in (text or "").splitlines():
        ln = ln.strip().strip("*")
        if not ln or ln.endswith(":"):
            continue
        ln = re.sub(r"\*", "", ln)
        parts = ln.split()
        if len(parts) < 2:
            continue
        name = re.sub(r"\((new|UC[^)]*)\)", "", " ".join(parts[1:]))
        name = re.sub(r"\s+[A-Z?]{1,3}$", "", name.strip())
        out.append(name.strip())
    return out


def main():
    ap = argparse.ArgumentParser()
    for k in ("date", "out", "svc", "roster_yday", "recaps", "state", "census", "coverage", "vqueue", "queue", "glog",
              "digest", "cultures", "missing", "fixed", "reg_sheet", "feed_dir", "evolution", "review", "resolved", "learned", "items",
              "run_log", "archive"):
        ap.add_argument("--" + k.replace("_", "-"), dest=k, required=k in ("date", "out"))
    ap.add_argument("--keep-state", dest="keep_state", action="store_true")
    a = ap.parse_args()
    today = a.date
    yday = (dt.date.fromisoformat(today) - dt.timedelta(days=1)).isoformat()
    need, ok, fixed, notchk = [], [], [], []
    resolved = load_resolved(a.resolved, today) if a.resolved else set()
    autoclosed = load_autoclosed(a.resolved) if a.resolved else {}
    stt, cen = load(a.state), load(a.census)
    prev_held = ((stt.get("recon") if isinstance(stt, dict) else None) or {}).get("held") or {}
    seen, skipped, closed_before = set(), [0], [0]
    routed, gem = [], []

    def close_key(kind, h, text):
        """The key of a dispute's fact: a review row's hold id (Gemini's date, pid and statement); a run item's text
        without the run's reply, only "row N" counts masked, pids and dates kept (a count only change is no new fact)."""
        return h if kind == "review" else run_item_close_key(text)

    # merged records (Chris 23.12.2026): a Gemini item is shown and judged under the live pid; its keys keep the pid as
    # written, so its count and an earlier answer or closure hold
    live = lambda p: live_pid(stt, p)

    merged = stt.get("merged") if isinstance(stt, dict) and isinstance(stt.get("merged"), dict) else {}

    def others(p):
        """The other pids of the merges that end on p's live pid."""
        return sorted({q for q in [*merged, live(p)] if live(q) == live(p)} - {p})

    def as_known(scope, kind, text):
        """A run item under the spelling of its pids (any pid of the same merge) that an answer or a held count
        already has; else as it is."""
        pids = [p for p in sorted(set(R_PID.findall(text))) if others(p)]
        # shortcut: 4096 spellings at most, raise it if one item ever names 12 merged patients
        forms = [R_PID.sub(lambda m: dict(zip(pids, c)).get(m.group(), m.group()), text)
                 for c in itertools.islice(itertools.product(*([p] + others(p) for p in pids)), 4096)]
        for known in (resolved, prev_held) if pids else ():
            for t in forms:
                if {item_key(scope, kind, t), hold_id(scope, kind, t[len("Run: "):]), run_item_close_key(t)} & set(known):
                    return t
        return text

    def row_pid(date, pid, point):
        """The pid a review row is keyed by: of its merge, the one whose row Chris answered, else the longest held (not
        auto-closed), else its own."""
        def rank(p):
            h = hold_id("Gemini review", "review", "%s|%s|%s" % (date, p, point))
            return h in resolved and h not in autoclosed, 0 if h in autoclosed else len((prev_held.get(h) or {}).get("dates") or [])
        return max([pid] + others(pid), key=rank)

    who = patient_words(cen, stt)

    def add(kind, scope, text, route=None, hold=None, pid=None, statement=None, show=None, tagged=False):
        if kind == "run_item" and (route == "gemini" or tagged):   # tagged [gemini]: a membership word sends it to NEEDS YOU
            show, text = text, as_known(scope, kind, text)
            hold = text[len("Run: "):]
        if kind in ("run_item", "verification") and (route or ROUTE_OF_KIND.get(kind)) == "gemini":
            pids = set(R_PID.findall(text))
            if len({live(p) for p in pids}) == len(pids):   # both pids of one merge named: left as written
                show = R_PID.sub(lambda m: live(m.group()), text)
        k = item_key(scope, kind, text)
        while k in seen:  # two identical items on one day: the second gets its own key
            k = item_key(scope, kind + "#", text + k)
        seen.add(k)
        route = route or ROUTE_OF_KIND.get(kind, "need")
        if route == "gemini" and mrn_only(text if statement is None else statement, who):
            route = "note"
        elif route in ("need", "gemini"):
            show = strip_mrn(show or text)
        h = hold_id(scope, kind, hold if hold is not None else text) if route == "gemini" else None
        # a dispute by Gemini's side only: the run's reply ("; Claude: Gemini partly right") never makes one
        dispute = route == "gemini" and (kind == "review" or (kind == "run_item" and R_DISPUTE.search(without_reply(text))))
        ck = close_key(kind, h, text) if dispute else None
        dpid = None
        if dispute:
            pids = sorted(set([pid] if pid is not None else R_PID.findall(without_reply(text))))
            dpid = pids[0] if len(pids) == 1 and R_PID.fullmatch(pids[0]) else None
            lpids = sorted({live(p) for p in pids})
            lpid = lpids[0] if len(lpids) == 1 and R_PID.fullmatch(lpids[0]) else None
        # the census check before the resolved check: a dispute closed because its patient was gone comes back while
        # the patient is back on today's census (the pid as written: a merge or a new record moves no closed dispute)
        back = False
        if AUTOCLOSE_OFF_ON and ck and dpid and (autoclosed.get(ck) or "").startswith(AUTOCLOSE_APPLIED + "patient "):   # disputes only: after step 7
            fpr = (fd or {}).get("Feed Patients")   # the feed and the census both read, else it stays closed
            back = bool(fpr and isinstance(cen, dict) and cen.get("patients") and dpid in {p.get("pid") for p in cen["patients"]})
        if not back and (k in resolved or (h and h in resolved) or (ck and ck in resolved)):   # an answer holds by its hold id too
            if (k in autoclosed or (h and h in autoclosed) or (ck and ck in autoclosed)):
                closed_before[0] += 1   # auto-closed on an earlier run, no new fact since (not one of Chris's answers)
            else:
                skipped[0] += 1
            return
        if route == "need":
            need.append({"n": len(need) + 1, "key": k, "text": show or text})
        elif route == "gemini":
            g = {"key": k, "text": show or text, "hold": h, "src": SRC_OF_KIND.get(kind, kind)}
            if dispute:   # a Gemini dispute (auto-close)
                g["dispute"] = {"kind": kind, "pid": lpid, "ck": ck, "statement": dispute_statement(kind, text, statement),
                                "back": back}
            gem.append(g)
        else:
            routed.append({"route": route, "key": k, "text": text})
    read_today = set()

    # 1. AMS app took yesterday's list and yesterday's recap
    svc, ry = load(a.svc), load(a.roster_yday)
    if svc is None or ry is None:
        notchk.append("AMS app import (service list or yesterday's roster missing)")
    else:
        held = [q.get("name", "") for q in (svc.get("patients") or [])] + [q.get("name", "") for q in (svc.get("removed") or [])]
        miss = [n for n in roster_names(ry) if not any(same_person(n, h) for h in held)]
        if miss:
            add("ams_missing", "AMS app", "AMS app: %d patient(s) of yesterday's ID list missing from the app's list with no removal record: %s"
                        % (len(miss), ", ".join(miss)))
        else:
            ok.append("AMS app holds every patient of yesterday's ID list (%d on its list, %d removed)"
                      % (len(svc.get("patients") or []), len(svc.get("removed") or [])))
        rec = load(a.recaps)
        if rec:
            corr = [l.split("|", 1) for l in rec.splitlines() if "|" in l and "corrected" in l.lower()]
            last = max([q.get("updated_at") or "" for q in (svc.get("patients") or [])] + [svc.get("last_edit_at") or ""])
            for t, subj in corr:
                if last and last < t:
                    add("ams_recap", "AMS app", "AMS app: no change in the app after the corrected recap (%s, sent %s); it may still show the first version"
                                % (subj.strip(), t[11:16] + "Z"))

    # 2. Gemini applied yesterday's feed
    cov = load(a.coverage)
    if cov:
        read_today.add("coverage")
        m = re.search(r"register: (\d+) admissions, (\d+) without a block", cov)
        if m and int(m.group(2)):
            add("coverage", "Gemini", "Gemini: " + cov.strip().splitlines()[-1])
        elif m:
            ok.append("Gemini: every feed admission has a register block (%s admissions)" % m.group(1))
    else:
        notchk.append("Gemini register coverage")

    # 3. Gemini queue and log
    q = sheet_rows(load(a.queue))
    if q:
        read_today.add("queue")
        hdr = [h.strip().lower() for h in q[0]]
        ix = {h: i for i, h in enumerate(hdr)}
        st = ix.get("status", 7)
        cnt = {}
        held_rows = []
        for r in q[1:]:
            s = (r[st] if len(r) > st else "").strip().lower()
            if s and s not in ("open", "done", "confirmed", "reviewed", "held", "conflict", "skipped"):
                s = "other"
            if s:
                cnt[s] = cnt.get(s, 0) + 1
            if s in ("held", "conflict"):
                held_rows.append((r[0] if r else "").lstrip("'"))
        if held_rows:
            add("queue_held", "Gemini queue", "Gemini queue: %d order(s) held or in conflict: %s" % (len(held_rows), ", ".join(held_rows[:12])
                                                                          + (" ..." if len(held_rows) > 12 else "")))
        ok.append("Gemini queue: " + ", ".join("%s %d" % (k, v) for k, v in sorted(cnt.items())))
    else:
        notchk.append("Gemini queue")
    lg = sheet_rows(load(a.glog))
    if lg:
        read_today.add("glog")
        dd = dt.date.fromisoformat(yday).strftime("%d/%m/%Y")
        td = dt.date.fromisoformat(today).strftime("%d/%m/%Y")
        recent = [r for r in lg[1:] if r and r[0].lstrip("'") in (dd, td)]
        for r in recent:
            tab = r[2] if len(r) > 2 else ""
            orders = r[1] if len(r) > 1 else ""
            if re.search(r"(^|,\s*)History(\s*,|$)", tab):
                add("glog_backup", "Gemini log", "Gemini edited the old History backup tab (log %s, orders %s); it is read only" % (r[0].lstrip("'"), orders),
                    hold="%s|%s" % (orders, tab))
            elif "History" in tab and not re.search(r"\b13\.", orders):
                add("glog_frozen", "Gemini log", "Gemini edited frozen History outside the full-audit orders (log %s, orders %s, tab %s)"
                            % (r[0].lstrip("'"), orders, tab), hold="%s|%s" % (orders, tab))
        ok.append("Gemini log: %d entr(ies) since yesterday checked" % len(recent))
    else:
        notchk.append("Gemini log")

    # 4. Verification items for Chris
    vq = load(a.vqueue)
    if vq:
        read_today.add("vqueue")
        part = vq.split("== For Chris", 1)[1] if "== For Chris" in vq else ""
        rows = [l for l in part.splitlines()[1:] if l.startswith("row ")]
        for l in rows:
            m = re.match(r"row (\d+) (\S+) (\S+) (.*)", l)
            add("verification", "Verification", "Verification %s (row %s): %s" % (m.group(2), m.group(1), m.group(4)[:160]) if m else l[:180],
                hold=m.group(2) if m else l[:180])
        if not rows:
            ok.append("Verification: nothing waiting for Chris")

    # 5. Culture digest vs Daily Cultures file
    dg, cx = load(a.digest), load(a.cultures)
    if dg and cx:
        m = re.search(r"Culture Digest (\d\d)/(\d\d)/(\d{4})", dg)
        benches = sorted(set(re.findall(r"(?<!\d)(\d{4,5})(?!\d)", dg.split("Daily Report", 1)[-1])))
        sec = ""
        if m:
            title = "Cultures %s-%s-%s" % (m.group(3), m.group(2), m.group(1))
            s0 = cx.find("### " + title)
            sec = cx[s0:cx.find("\n### ", s0 + 5)] if s0 >= 0 else ""
            if not sec:
                add("digest_nofile", "Culture digest", "Culture digest %s/%s has no matching Daily Cultures file (%s)" % (m.group(1), m.group(2), title))
        if sec:
            years = {str(y) for y in range(2020, 2031)}
            lost = [b for b in benches if b not in sec and b not in years]
            if lost:
                add("digest_bench", "Culture digest", "Culture digest %s/%s: %d bench number(s) not in the Daily Cultures file: %s"
                            % (m.group(1), m.group(2), len(lost), ", ".join(lost[:15])))
            else:
                ok.append("Culture digest %s/%s matches its Daily Cultures file (%d bench numbers)" % (m.group(1), m.group(2), len(benches)))
    else:
        notchk.append("culture digest vs Daily Cultures")

    # 6. Clinical discrepancies held in today's records (ID list patients)
    # what reached a card (29.11.2026): build's out/cards_rendered.json of today, nothing else; without it every item
    # meant for a card stays under NEEDS YOU (WARN), and a routed item that is not on its card stays there too
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import cards
    cr = load_any(os.path.join(os.path.dirname(os.path.abspath(a.out)), "cards_rendered.json"))
    cr = cr if isinstance(cr, dict) and cr.get("date") == today else None
    late = []
    if cr is None:
        late.append("out/cards_rendered.json missing or not from today (build not run?): no clinical item is routed "
                    "to the cards, every one is under NEEDS YOU")
        print("WARN " + late[-1])
    if cr and a.missing and os.path.exists(a.missing):
        import hashlib
        if hashlib.sha1(open(a.missing, "rb").read()).hexdigest() != cr.get("missing_sha"):
            late.append("out/missing_cultures.txt changed after build: post rebuilds out/culture_alerts.txt from it")
            print("WARN " + late[-1])

    def on_card(t, kind):
        """The clinical item itself is on its patient's card: the drug of a not applied line, or 3 content words of a
        conflict line, appear in the item (culture items are never checked against a card, 07.12.2026)."""
        if not cr:
            return False
        allc = list((cr.get("cards") or {}).values())
        named = [c for c in allc if named_in(t, c)]
        if not named:
            return False
        for c in named:
            drugs = [f[len("!! ID rec not applied, "):].split(":")[0].strip() for f in c["flags"]
                     if f.startswith("!! ID rec not applied, ")]
            conf = [f for f in c["flags"] if f.startswith("!! Conflict: ")]
            if not (any(dr and re.search(r"\b%s\b" % re.escape(dr), t, re.I) for dr in drugs)
                    or any(len(content_words(t) & content_words(f[len("!! Conflict: "):])) >= 3 for f in conf)):
                return False
        return True

    if stt and cen:
        for p in cen.get("patients") or []:
            sy = (stt.get("patients", {}).get(p["pid"]) or {}).get("synth") or {}
            nm = " ".join(w.capitalize() if w.isupper() else w for w in (p.get("name", "") or "").split())
            fl = ((cr or {}).get("cards") or {}).get(p["pid"], {}).get("flags") or []
            for c in sy.get("conflicts") or []:
                add("conflict", nm, "%s: conflict: %s" % (nm, c),
                    route=None if "!! Conflict: " + cards.clean(c) in fl else "need")
            for d, why in ({} if cards.under_our_care(p) else sy.get("not_applied") or {}).items():  # UC: ours to apply
                add("not_applied", nm, "%s: plan not applied: %s, %s" % (nm, d, why),
                    route=None if any(f.startswith("!! ID rec not applied, %s:" % cards.clean(d)) for f in fl) else "need")
    mc = load(a.missing)
    for l in (mc or "").splitlines():
        if l.strip():
            add("missing_culture", "Cultures", "Possible missing culture: " + l.strip().lstrip("- "))   # run log only (07.12.2026)
    for l in (load(a.fixed) or "").splitlines():
        if l.strip():
            fixed.append(l.strip().lstrip("- "))


    # 7. Register blocks hold every course and culture the feed holds (catches rows written over, 27.11.2026)
    rs = sheet_rows(load(a.reg_sheet))
    fd = None
    if a.feed_dir and os.path.isdir(a.feed_dir):
        un = lambda rows: [[(c[1:] if isinstance(c, str) and c.startswith("'") else c) for c in r] for r in rows[1:]]
        fd = {"Feed Patients": un(sheet_rows(load(os.path.join(a.feed_dir, "patients.json")))),
              "Feed Antimicrobials": un(sheet_rows(load(os.path.join(a.feed_dir, "antimicrobials.json")))),
              "Feed Cultures": un(sheet_rows(load(os.path.join(a.feed_dir, "labcx.json"))))}
    if rs and fd and fd["Feed Patients"]:
        read_today.add("register")
        ALIAS = {"piptazo": "pip", "zavi": "avibac|zavi", "bactrim": "trimeth|bactrim|tmp|smx", "tavanic": "levo|tavanic",
                 "flagyl": "metro|flagyl", "augmentin": "clav|augment", "amphob": "ampho", "ecalta": "anidul|ecalta",
                 "ceftriax": "ceftriax|rocephin", "cefe": "cefep", "zerb": "tolozan|zerb", "tige": "tige", "valganci": "valgan",
                 "colistin": "colis", "hydrocort": "hydrocort"}
        blocks, cur = {}, None
        for r in rs[1:]:
            k = (r[0] if r else "").strip()
            if k:
                m = re.search(r"\|\s*(P\d{4})\s*\|", k)
                cur = m.group(1) if m else None
                if cur:
                    blocks.setdefault(cur, [])
            if cur and len(r) > 2 and r[2].strip() == "---":
                cur = None; continue
            if cur:
                blocks[cur].append(r)
        active = {r[0] for r in fd.get("Feed Patients", []) if len(r) > 3 and r[3] == "Active"}
        gaps = []
        for r in fd.get("Feed Antimicrobials", []):
            if len(r) < 2:
                continue
            pid, drug = r[0], (r[1] or "").split(" #")[0]
            if pid not in active or pid not in blocks or not drug or "OFF" in r[5:6]:   # never started: no register course
                continue
            txt = " ".join((x[22] if len(x) > 22 else "") + " " + (x[18] if len(x) > 18 else "") for x in blocks[pid]).lower()
            pat = ALIAS.get(drug.lower(), re.escape(drug.lower()[:4]))
            if not re.search(pat, txt):
                gaps.append("%s %s" % (pid, drug))
        for r in fd.get("Feed Cultures", []):
            if len(r) < 3:
                continue
            pid, col = r[0], (r[1] or "")
            if pid not in active or pid not in blocks or not col or not (len(r) > 9 and r[9].startswith("Final")):
                continue
            txt = " ".join(x[30] if len(x) > 30 else "" for x in blocks[pid])
            if col[:5] not in txt:
                gaps.append("%s culture %s %s" % (pid, col, r[2] if len(r) > 2 else ""))
        if gaps:
            add("register_gap", "Register", "Register blocks missing %d item(s) the feed holds (course or final culture written over or never added): %s"
                        % (len(gaps), "; ".join(gaps[:20]) + (" ..." if len(gaps) > 20 else "")))
        else:
            ok.append("Register blocks of today's list hold every course and final culture in the feed")
    else:
        notchk.append("Register blocks vs feed")
    # 8. Notes evolve, never rewritten (28.11.2026): what changed against yesterday's synthesis, and Gemini's review
    ev = load(a.evolution)
    if isinstance(ev, dict) and "counts" in ev:
        c = ev.get("counts") or {}
        ok.append("Evolution: %d change(s) to yesterday's synthesis explained (NEW %d, AMENDED %d, RETRACTED %d), %d unexplained"
                  % (ev.get("explained", 0), c.get("NEW", 0), c.get("AMENDED", 0), c.get("RETRACTED", 0), ev.get("unexplained", 0)))
    else:
        notchk.append("Evolution (no evolution.json)")
    rv = sheet_rows(load(a.review))
    if rv:
        read_today.add("review")
        hdr = [x.strip() for x in rv[0][:2]] == ["Date", "pid"]
        npts = nesc = nrej = 0
        points = {}   # one point under two pids of a merge is one item
        for n, r in enumerate(rv[1:] if hdr else rv, 2 if hdr else 1):
            r = [("" if x is None else str(x)).lstrip("'") for x in r] + [""] * 11
            if not (r[5].strip() or r[4].strip()):
                continue
            npts += 1
            esc, rej = r[10].strip().upper() == "Y", r[7].strip().lower() == "rejected"
            if esc or (rej and not r[9].strip()):   # closed in the tab: Resolved filled and Escalated empty (Chris 01.01.2027)
                nesc += esc; nrej += rej
                line = lambda p: "Gemini review row %d (%s %s, %s, %s): %s%s%s" % (
                    n, p, r[2], r[3], r[4], r[5][:160], " ; Claude %s: %s" % (r[7], r[8][:160]) if r[7] else " ; no reply yet",
                    " [escalated]" if esc else "")
                date, own, point = r[0].strip(), r[1].strip(), r[5].strip()[:160]
                kp = row_pid(date, own, point)
                hold = "%s|%s|%s" % (date, kp, point)
                if hold_id("Gemini review", "review", hold) not in autoclosed and points.setdefault((date, live(own), *r[3:6]), own) != own:
                    continue
                add("review", "Gemini review", line(r[1] if kp == own else kp), show=line(live(own)), hold=hold, pid=kp, statement=r[5].strip())
        ok.append("Gemini review: %d point(s), %d escalated, %d rejected" % (npts, nesc, nrej))
    else:
        notchk.append("Gemini review")
    # 9. Items the run itself raised for Chris (out/run_items.txt, 28.11.2026): one per non-empty line
    if a.items:
        if os.path.exists(a.items):
            read_today.add("items")
            nit = 0
            for l in open(a.items, encoding="utf-8", errors="ignore").read().splitlines():
                t = re.sub(r"^\s*[-*\u2022]\s*", "", l).strip()
                if t:
                    nit += 1
                    tagged = t.lower().startswith("[gemini]")
                    route, t = run_item_route(t, who)
                    if route == "cards_clinical" and not on_card(t, "clinical"):
                        route = "need"   # not on any card: Chris must still see it (culture items: run log, 07.12.2026)
                    add("run_item", "Run", "Run: " + t, route=route, hold=t, tagged=tagged)
            if not nit:
                ok.append("Run: no item raised for Chris")
        else:
            notchk.append("run items (%s missing)" % os.path.basename(a.items))
    # Gemini items: the hold counter (see Routing); the state's "recon" block as the morning's chain carried it
    blk = (stt.get("recon") if isinstance(stt, dict) else None) or {}
    runs = sorted(set((blk.get("runs") or []) + [today]))[-15:]
    read = {k: list(v) for k, v in (blk.get("read") or {}).items()}
    for src in read_today:
        read[src] = sorted(set(read.get(src, []) + [today]))[-15:]
    new_held = {}
    gone = gone_state((fd or {}).get("Feed Patients"), cen, stt)
    closed = []   # Gemini disputes the run closed today (auto-close, Chris 18.12.2026)
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from common import strip_doses as _sdx
    except Exception:
        _sdx = lambda t: t
    _clean = lambda t: _sdx(t or "").replace("\u2014", ",").replace("\u2013", ",")   # no dose, no dash (log, json, rows)
    for h in gem:
        base = h["hold"]
        if base in new_held:   # two items share a hold id today: both are kept
            h["hold"] = "k" + hashlib_sha1(base + h["key"])[:8]
            if h["hold"] in resolved:
                if h["hold"] in autoclosed:
                    closed_before[0] += 1
                else:
                    skipped[0] += 1
                continue
        dsp, why = h.get("dispute"), None
        pv = prev_held.get(h["hold"]) or {}
        if dsp and pv.get("closed_key") and pv["closed_key"] != dsp["ck"]:
            pv = {}   # its hold closed on another fact: a new fact counts from 1
        dates = sorted(set((pv.get("dates") or []) + [today]))[-15:]
        n = 0
        for r in reversed([x for x in read.get(h["src"], [today]) if x <= today]):
            if r not in dates:
                break
            n += 1
        h["runs"] = n
        new_held[h["hold"]] = {"dates": dates, "key": h["key"], "text": h["text"][:300], "src": h["src"]}
        gs = gone(dsp["pid"]) if dsp else None
        if AUTOCLOSE_OFF_ON and gs and n >= AUTOCLOSE_OFF_RUNS:
            why = ("patient %s after %d runs" % (gs, n), gs)
        elif AUTOCLOSE_RULES_ON and dsp and n >= AUTOCLOSE_RULE_RUNS and autoclose_rule(dsp["statement"], h["text"]):
            rn = autoclose_rule(dsp["statement"], h["text"])
            why = ("rule %s after %d runs (%s)" % (rn, n, AUTOCLOSE_RULES[rn]["cite"]), "rule " + rn)
        if why:
            ck = dsp["ck"] if h["hold"] == base else h["hold"]   # a shared hold id: its own rehashed id
            new_held[h["hold"]]["closed_key"] = ck
            if ck in autoclosed:   # closed again (a patient who came back): no new row, its first reason stands
                closed_before[0] += 1
                continue
            closed.append({"key": ck, "text": _clean(h["text"]), "runs": n, "applied": AUTOCLOSE_APPLIED + why[0], "class": why[1]})
            continue
        if n >= HOLD_RUNS:
            need.append({"n": len(need) + 1, "key": h["hold"], "text": "Unsolved with Gemini for %d runs: %s" % (n, h["text"]),
                         "held_runs": n, "item_key": h["key"]})
        else:
            routed.append({"route": "gemini", "key": h["key"], "text": h["text"], "runs": n})
    for hid, v in prev_held.items():   # not raised today: solved only when its source was read today
        if hid in new_held:
            continue
        if v.get("src") not in read_today or max(v.get("dates") or [""]) > today:
            new_held[hid] = v
    if skipped[0]:
        ok.append("%d item(s) already answered by Chris, not repeated" % skipped[0])
    if closed_before[0]:
        ok.append("%d Gemini dispute(s) auto-closed on an earlier run, not repeated (no new fact since)" % closed_before[0])
    if closed:   # one counted line under SETTLED BY THE RUN, no patient names; each closure is an Answered Items row
        by = {}
        for c in closed:
            lab = AUTOCLOSE_LABELS.get(c["class"], c["class"])   # the spec's labels, word for word
            by[lab] = by.get(lab, 0) + 1
        fixed.append("Gemini disputes auto-closed today: %d (%s); each written to Answered Items, back only on a new fact from Gemini"
                     % (len(closed), ", ".join("%s %d" % (k, v) for k, v in sorted(by.items()))))
    ac_path = os.path.join(os.path.dirname(os.path.abspath(a.out)), "autoclose_rows.json")
    if closed:   # Answered Items rows (Key | Date answered | Item | Chris answer | Applied as | Until), appended by post
        try:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            from common import strip_doses as _sd
        except Exception:
            _sd = lambda t: t
        dmy = "'" + dt.date.fromisoformat(today).strftime("%d/%m/%y")
        json.dump([[c["key"], dmy, _sd(c["text"]).replace("\u2014", ",").replace("\u2013", ",")[:300], "",
                    c["applied"].replace("\u2014", ",").replace("\u2013", ","), ""] for c in closed],
                  open(ac_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    elif os.path.exists(ac_path):
        os.remove(ac_path)   # a stale file of an earlier recon run is never appended
    learned = load_learned(a.learned, today, yday) if a.learned else None
    # VITAL CULTURES (Chris 13.12.2026): informational, never under NEEDS YOU, own keys (vital.py); only with --archive
    vit = None
    if a.archive:
        import vital
        try:
            vit = vital.vital_cultures(today, cen, a.archive, digest_text=dg, cultures_text=cx, feed_dir=a.feed_dir,
                                       reg=load(a.reg_sheet), resolved=resolved)
        except Exception as e:   # never stops recon: the run log says so
            vit = {"checked": False, "why": "vital cultures check failed (%s: %s)" % (e.__class__.__name__, str(e)[:120]),
                   "lines": [], "seen": 0, "on_record": 0}
            print("WARN " + vit["why"])
    d = dt.date.fromisoformat(today).strftime("%d.%m.%Y")
    lines = ["ID Reconciliation %s" % d, "", "NEEDS YOU (%d)" % len(need)]
    lines += ["%d. %s [%s]" % (x["n"], x["text"], x["key"]) for x in need] or ["none"]
    lines += ["", "SETTLED BY THE RUN (%d)" % len(fixed)] + (["- " + x for x in fixed] or ["none"])
    if vit:
        lines += vital.section(vit)   # after SETTLED: recon_reply.parse_prev reads no NEEDS YOU item from it
    lines += ["", "CHECKED, IN AGREEMENT"] + (["- " + x for x in ok] or ["none"])
    if notchk:
        lines += ["", "NOT CHECKED TODAY"] + ["- " + x for x in notchk]
    if learned is not None:
        try:  # a rule Chris typed may carry a dose; the email never does
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            from common import strip_doses
        except Exception:
            strip_doses = lambda t: t
        for r in learned:
            r["text"] = strip_doses(r["text"])
        lines += ["", "RULES LEARNED FROM YOUR ANSWERS (%d)" % len(learned)]
        lines += ["%s. %s (%s%s)" % (r["n"], r["text"], "general rule" if r["from"].upper() in ("", "RULE")
                                    else "from item " + r["from"],
                                    "; proposed, binds tomorrow unless you reply undo" if r.get("status") == "proposed" else "")
                  for r in learned] or ["none new since the last email"]
    lines += ["", FOOTER]
    body = "\n".join(lines).replace("\u2014", ",").replace("\u2013", ",") + "\n"
    open(a.out, "w", encoding="utf-8").write(body)
    # the run log: every item routed out of the email, by route, with its key (nothing dropped silently)
    log = ["ID Run Log %s" % d, "", "Items routed out of the ID Reconciliation email (Chris, 29.11.2026), each with its key. "
           "NEEDS YOU of the email: %d item(s)." % len(need)]
    for route, title in ROUTE_TITLES:
        xs = [x for x in routed if x["route"] == route]
        log += ["", "%s (%d)" % (title, len(xs))]
        log += ["- %s [%s]%s" % (x["text"], x["key"], " (raised %d of the last %d runs)" % (x["runs"], HOLD_RUNS)
                                 if "runs" in x else "") for x in xs] or ["none"]
    first_note = ("[note] auto-close: %d held disputes closed on the first run" % len(closed)
                  if closed and blk.get("autoclose_since", today) == today else "")
    if closed:
        log += ["", "AUTO-CLOSED WITH GEMINI (Chris 18.12.2026: written to Answered Items) (%d)" % len(closed)]
        if first_note:   # the first run with auto-close: the run carries this line as a late run item
            log += ["FIRST RUN: " + first_note]
        log += ["- %s [%s] (%s)" % (x["text"], x["key"], x["applied"]) for x in closed]
    if late:
        log += ["", "WARNING"] + ["- " + x for x in late]
    if vit:
        log += ["", "VITAL CULTURES (email, Chris 13.12.2026): " + (
            "%d line(s) in the email; %d vital culture(s) seen, %d of them on record" % (len(vit["lines"]), vit["seen"], vit["on_record"])
            if vit["checked"] else "not checked, " + vit["why"])]
        rc_ = vit.get("records") or {}
        log += ["VITAL CULTURES records read: archive %d, digest %d, daily files %d (a digest that was read but gives 0 "
                "records means its format was not understood)" % (rc_.get("archive", 0), rc_.get("digest", 0), rc_.get("daily file", 0))]
        if rc_.get("digest sites unknown"):
            log += ["VITAL CULTURES digest sites unknown: %d (digest specimen words the kind table lacks: extend vital.py)"
                    % rc_["digest sites unknown"]]
    al = os.path.join(os.path.dirname(os.path.abspath(a.out)), "culture_alerts.txt")
    if os.path.isfile(al):
        try:
            n_al = sum(1 for l in open(al, encoding="utf-8", errors="replace").read().splitlines() if l.strip())
            log += ["", "out/culture_alerts.txt: %d culture alert(s) (build; a local run log file, no Drive file since 13.12.2026)" % n_al]
        except OSError as e:
            print("WARN out/culture_alerts.txt not readable (%s): not counted in the run log" % e.__class__.__name__)
    elif os.path.exists(al):
        print("WARN out/culture_alerts.txt is not a file: not counted in the run log")
    open(a.run_log or os.path.join(os.path.dirname(os.path.abspath(a.out)), "run_log.txt"), "w", encoding="utf-8").write(
        "\n".join(log).replace("\u2014", ",").replace("\u2013", ",") + "\n")
    by_route = {r: sum(1 for x in routed if x["route"] == r) for r, _ in ROUTE_TITLES}
    json.dump({"date": today, "need": need, "fixed": fixed, "ok": ok, "not_checked": notchk,
               "already_answered": skipped[0], "learned": learned or [], "routed": routed,
               **({"vital": vit} if vit else {}),
               **({"auto_closed": [{"key": x["key"], "text": x["text"], "runs": x["runs"], "applied": x["applied"]}
                                   for x in closed]} if closed else {})},
              open(os.path.splitext(a.out)[0] + ".json", "w"), ensure_ascii=False, indent=1)
    if a.keep_state and isinstance(stt, dict) and a.state:
        stt["recon"] = {"date": today, "runs": runs, "read": read, "held": new_held, "log": routed + [
            {"route": "need", "key": x["key"], "text": x["text"]} for x in need]}
        if blk.get("autoclose_since") or closed:   # the first day the run auto-closed (absent until then: state as before)
            stt["recon"]["autoclose_since"] = blk.get("autoclose_since") or today
        json.dump(stt, open(a.state, "w", encoding="utf-8"), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    print("RECON OK: %d need Chris, %d settled, %d checks in agreement, %d not checked, %d already answered; "
          "routed out: %d cards clinical, %d culture alerts (run log), %d held with Gemini, %d run notes"
          % (len(need), len(fixed), len(ok), len(notchk), skipped[0], by_route["cards_clinical"], by_route["cards_culture"],
             by_route["gemini"], by_route["note"]) + ("; %d Gemini dispute(s) auto-closed" % len(closed) if closed else ""))
    if first_note:
        print("AUTOCLOSE FIRST RUN: " + first_note)
    if vit:
        print("VITAL CULTURES: " + ("%d in the email (%d seen, %d on record)" % (len(vit["lines"]), vit["seen"], vit["on_record"])
                                    if vit["checked"] else "not checked, " + vit["why"]))
        if a.digest and os.path.exists(a.digest) and not (vit.get("records") or {}).get("digest"):
            print("WARN VITAL CULTURES: in/digest.txt read but no record understood in it (format?)")

if __name__ == "__main__":
    main()
