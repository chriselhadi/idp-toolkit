"""Do the numbered WhatsApp Handout issue lines line up with the synth issues? (PR 68 review, Chris 14.12.2026)

tools/wa_handout.py puts each numbered issue's own "On:" line under it only when this check passes; validate_synth.py
prints the same check as an advisory WARN, so the writer fixes the order before the build. Pure functions, no I/O.

The k-th numbered WA line is taken as the synth's k-th issue only when ALL hold:
  - as many numbered lines as synth issues;
  - every issue that has an abx line shares at least one word with its own numbered line, and is strictly dominant
    there: its own line scores strictly higher for it than every other line does, and its own line scores strictly
    higher for it than for every other issue (second review of PR 68);
  - the written order scores strictly higher than every other order of the lines (at most 7 lines: brute force; more
    lines fail closed).
An issue's words are its dx name (the text before the first '|'; the date and stopwords left out) and the stems of
its drug names; a line's words are its text after the number. Two words match when equal, or when both have at least
4 letters and the same first 4 (so 'Candida' matches 'candidemia', 'Mero' matches 'meropenem').
"""
import itertools
import re

ISSUE = re.compile(r"^\d+(?:\)|\.(?!\d)|-(?!\d))")         # "1. x", "1.x", "1) x", "1- x"; not "2.5 L", "2-3 d"
STOP = {"and", "the", "with", "for", "of", "on", "in", "to", "no", "not", "new", "from", "at", "by", "or", "vs", "due",
        "per", "day", "days", "issue", "w", "s", "p", "r", "o", "x"}
MAX_PERM = 7


def words(s):
    return {w for w in re.findall(r"[a-z]{2,}", (s or "").lower()) if w not in STOP}


def issue_words(iss):
    """The dx name before the first '|' and the stems (first 4 letters) of the issue's drug names."""
    dx = str(iss.get("dx") or "").split("|")[0]
    drugs = {ab.split()[0].lower()[:4] for ab in iss.get("abx") or [] if isinstance(ab, str) and ab.split()}
    return words(dx) | {d for d in drugs if re.fullmatch(r"[a-z]{2,}", d)}


def _hit(a, b):
    return a == b or (len(a) >= 4 and len(b) >= 4 and a[:4] == b[:4])


def score(iw, lw):
    """How many of an issue's words the line holds."""
    return sum(1 for a in iw if any(_hit(a, b) for b in lw))


def numbered_texts(lines):
    """The text after the number of each numbered line, in order."""
    return [ISSUE.sub("", x, count=1).strip() for x in lines if isinstance(x, str) and ISSUE.match(x)]


def alignment(issues, texts):
    """(True, None) when the k-th numbered line text is the synth's k-th issue by the rules above, else (False, reason):
    'N numbered lines, M synth issues', 'numbered line k shares no word with synth issue k', 'numbered line j reads
    as synth issue k' (another line or issue scores as high, or another order places it as well or better), or 'more
    than 7 numbered lines'."""
    issues = [i for i in issues or [] if isinstance(i, dict)]
    n = len(texts)
    if n != len(issues):
        return False, "%d numbered line%s, %d synth issue%s" % (n, "" if n == 1 else "s", len(issues), "" if len(issues) == 1 else "s")
    IW, LW = [issue_words(i) for i in issues], [words(t) for t in texts]
    M = [[score(IW[k], LW[j]) for j in range(n)] for k in range(n)]
    for k in range(n):
        if issues[k].get("abx") and M[k][k] == 0:
            return False, "numbered line %d shares no word with synth issue %d" % (k + 1, k + 1)
    for k in range(n):                                      # strict dominance of each issue with courses
        if not issues[k].get("abx"):
            continue
        for j in range(n):
            if j != k and M[k][j] >= M[k][k]:
                return False, "numbered line %d reads as synth issue %d" % (j + 1, k + 1)
            if j != k and M[j][k] >= M[k][k]:
                return False, "numbered line %d reads as synth issue %d" % (k + 1, j + 1)
    if n > MAX_PERM:
        return False, "more than %d numbered lines" % MAX_PERM   # fail closed (a card has 6 lines at most)
    ident = sum(M[k][k] for k in range(n))
    for p in itertools.permutations(range(n)):
        if list(p) != list(range(n)) and sum(M[k][p[k]] for k in range(n)) >= ident:
            k = next(k for k in range(n) if p[k] != k)
            return False, "numbered line %d reads as synth issue %d" % (p[k] + 1, k + 1)
    return True, None
