"""Which synth issue does each numbered WhatsApp Handout issue line describe? (PR 68, third review, Chris 14.12.2026)

The synthesis writer declares it: a numbered WA issue line ends with a tag `{iK}`, K the 1-based index of the synth
issue it describes ("2. Line infection {i2}"). tools/wa_handout.py strips every tag from the printed card and maps
courses by tag only: no position or word logic decides where a drug goes. validate_synth.py prints the same verdict as
an advisory WARN, plus a word cross-check (advisory only, never changes the render). Pure functions, no I/O.

plan(): a numbered card is mapped only when every numbered line carries exactly one tag, the tags are unique, each K
is within the synth issue count, and every issue with a course is tagged by some line. Otherwise the card keeps the
single line of every course: "On: " only when it has one numbered line, one synth issue and no course of no issue
(abx_other), so that "On:" under a numbered line always means that issue's own courses; else "All abx: ", with a reason
for the aggregated WARN.
"""
import re

ISSUE = re.compile(r"^\d+(?:\)|\.(?!\d)|-(?!\d))")         # "1. x", "1.x", "1) x", "1- x"; not "2.5 L", "2-3 d"
TAG = re.compile(r"[ \t]*\{\s*i\s*(\d{1,3})\s*\}", re.I)   # "{i2}", "{ i2 }", "{i 2}"; the blanks before it go with it;
# at most 3 digits (fifth review): a longer number is no tag but a malformed one (never a huge int)
# tag-like text a valid tag did not take (sixth review, the reviewer's rule): an opening brace (ASCII or fullwidth),
# blanks, an i (ASCII or fullwidth, any case) not followed by a letter, and then, before any letter, a digit, a closing
# brace or the end of the line: '{i1', '{i-1}', '{i1.0}', '{\uff491}', '{i{i1}}', '{ I2', '{i\u00b9}', '{i 1 2}', '{i}',
# '{I}', a tag of more than 3 digits. An ERROR when printed. Free text in braces is not: '{IgG pending}', '{I think
# resolved}', '{I/O balance}', '{I:E 1:2}', '{i.e. no abx}', '{i.v. to p.o.}', '{i-STAT K 3.1}' are a brace WARN only.
LEFTOVER = re.compile(r"[{\uff5b]\s*[iI\uff49\uff29](?![A-Za-z])(?=[^A-Za-z]*?(?:\d|[}\uff5d]|$))")
# any brace left on a printed line, a WA WARN: every character whose Unicode name holds CURLY BRACKET or BRACE
BRACE = re.compile("[{}\u23a7-\u23ad\u23b0\u23b1\u23de\u23df\u2774\u2775\u2983\u2984\ufe37\ufe38\ufe5b\ufe5c\uff5b\uff5d"
                   "\U0001d114\U000e007b\U000e007d]")
STOP = {"and", "the", "with", "for", "of", "on", "in", "to", "no", "not", "new", "from", "at", "by", "or", "vs", "due",
        "per", "day", "days", "issue", "w", "s", "p", "r", "o", "x"}


def tags(text):
    """The issue numbers K of every {iK} tag in a line, in order."""
    return [int(k) for k in TAG.findall(text or "")]


def strip_tags(text):
    """The line as printed: every tag (and the blanks before it) taken out, trailing blanks dropped."""
    return TAG.sub("", text or "").rstrip()


def malformed(text):
    """True when the line, its valid tags taken out, still holds tag-like text (LEFTOVER: an opening brace, blanks, an
    i not followed by a letter, then a digit, a closing brace or the line end before any letter)."""
    return bool(LEFTOVER.search(strip_tags(text)))


def numbered_texts(lines):
    """The numbered lines of a WA entry, as written (tags kept), in order."""
    return [x for x in lines if isinstance(x, str) and ISSUE.match(strip_tags(x))]


def plan(issues, has_other, texts):
    """(mapping, label, reason) for a card with numbered lines `texts` (as written, tags kept). mapping: for each
    numbered line the 0-based synth issue it describes, when the card is mapped (label "On: ", reason None); else None,
    label "On: " (one numbered line, one synth issue, no abx_other) or "All abx: ", and reason the first fault
    ('line 2 untagged', 'line 2 has a malformed tag', 'line 1 has 2 tags', 'line 2: tag i3 out of range (2 synth
    issues)', 'duplicate tag i1', 'issue 2 has courses but no line tags it'). The one-line, one-issue card is quiet
    (reason None) only when its line is plainly untagged; a bad tag there is still named (never silent)."""
    issues = [i for i in issues or [] if isinstance(i, dict)]
    mapping, reason = [], None
    for j, t in enumerate(texts):
        ts = tags(t)
        if malformed(t):
            reason = reason or "line %d has a malformed tag" % (j + 1)
            mapping.append(None)
        elif not ts:
            reason = reason or "line %d untagged" % (j + 1)
            mapping.append(None)
        elif len(ts) > 1:
            reason = reason or "line %d has %d tags" % (j + 1, len(ts))
            mapping.append(None)
        elif not 1 <= ts[0] <= len(issues):
            reason = reason or "line %d: tag i%d out of range (%d synth issue%s)" % (j + 1, ts[0], len(issues),
                                                                                    "" if len(issues) == 1 else "s")
            mapping.append(None)
        else:
            mapping.append(ts[0] - 1)
    if not reason:
        dup = sorted({k for k in mapping if mapping.count(k) > 1})
        if dup:
            reason = "duplicate tag i%d" % (dup[0] + 1)
    if not reason:
        miss = [k for k, i in enumerate(issues) if i.get("abx") and k not in mapping]
        if miss:
            reason = "issue %d has courses but no line tags it" % (miss[0] + 1)
    if not reason:
        return mapping, "On: ", None
    if len(texts) == 1 and len(issues) == 1 and not has_other:
        return None, "On: ", (None if reason == "line 1 untagged" else reason)
    return None, "All abx: ", reason


# ---------------------------------------------------------------- advisory word cross-check (validate_synth only)
def words(s):
    return {w for w in re.findall(r"[a-z]{2,}", (s or "").lower()) if w not in STOP}


def issue_words(iss):
    """The dx name before the first '|' and the stems (first 4 letters) of the issue's drug names."""
    dx = str(iss.get("dx") or "").split("|")[0]
    drugs = {ab.split()[0].lower()[:4] for ab in iss.get("abx") or [] if isinstance(ab, str) and ab.split()}
    return words(dx) | {d for d in drugs if re.fullmatch(r"[a-z]{2,}", d)}


def shares_word(iss, text):
    """Advisory only: does the line share a word with the issue (equal, or alike in the first 4 letters)?"""
    lw = words(ISSUE.sub("", strip_tags(text), count=1))
    return any(a == b or (len(a) >= 4 and len(b) >= 4 and a[:4] == b[:4]) for a in issue_words(iss) for b in lw)
