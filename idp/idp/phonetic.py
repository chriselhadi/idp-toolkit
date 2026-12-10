#!/usr/bin/env python3
"""Phonetic name keys (Chris 08.12.2026): "Patient names are approximated phonetically, not by letters. Write the name
by phonemes, then approximate." (The owner's own example names are in the owner's request, not in this repository;
the tests use invented names that exercise the same rules.)

The sources (AS list, handoffs, emails, app edits, AMS workbook) spell one name many ways (Arabic transliteration).
phon_token() writes one name token as a rough phoneme string, then keeps its consonant skeleton:
  - letters: diacritics dropped, lower case; Arabizi digits mapped first when between two letters or leading a word
    (7 -> h, 5 -> kh, 8 -> gh, 9 -> q, 6 -> t, 2 and 3 -> nothing: A7mad / Ahmad, Fa6ima / Fatima; a trailing digit is
    dropped: Fadi9 / Fadi); abd el / abdel- / abdul + a name joined into one token when the name
    has 3 tokens or more (Abd El Rahman X / Abdel-Rahman X / Abdelrahman X; Abdel X stays two); then letters only
  - a leading ou before a vowel -> w (Oualid / Walid)
  - joined particles: a token starting with abou or abu (rest 4 letters or more) or bou or el (rest 5 or more), the
    rest starting with a consonant, loses the particle (Abou Tesrafi / Aboutesrafi, as the particle words are ignored)
  - kh, q, ck, k and c (before a, o, u or a consonant) -> k; c before e, i or y -> s; x -> ks
  - ph -> f; sh and ch -> x (one sound); th, dh, d and z -> t (Arabic emphatics: a doubled or dotted d)
  - j, dj, g and gh -> j (Jamal / Gamal, Ghassan / Gassan); a y that starts the name before a vowel -> j (Yusuf / Joseph)
  - h not followed by a vowel is dropped (Fatmeh / Fatme)
  - vowels vary freely between spellings (Fatima / Fatmeh / Fatme, Aisha / Ayesha, Marie / Mary): every vowel and
    every y after the first letter is dropped; a token that starts with a vowel keeps one "a" for it (Opsquin / Upsqueen)
  - double letters -> one
name_key() is the sorted tuple of the token keys of a name (order tolerant), particles (el, al, abou, bin ...) and
one-letter tokens left out. Two names are a phonetic match when their keys are equal and have at least 2 tokens.

A key is deliberately coarse (Rami and Rima share one, so do Omar and Amar), so it is FLAG ONLY (second review of
PR 54): match.py never links a patient by sound; it writes 'phonetic candidate: ... NOT linked, flag only (age, sex,
MRN facts)' lines into flags.txt, and the roster and synthesis agent resolves a true match through roster.txt.
"""
import functools
import re
import unicodedata

PARTICLES = {"el", "al", "abou", "bou", "abu", "abi", "bin", "ibn", "de", "mr", "mrs", "dr", "baby"}
_VOWELS = "aeiou"


def _ascii(s):
    s = unicodedata.normalize("NFKD", s or "")
    return re.sub(r"[^a-z]", "", "".join(ch for ch in s if not unicodedata.combining(ch)).lower())


_JOINED = re.compile(r"^(?:(?:abou|abu)(?=[^aeiouy][a-z]{3})|(?:bou|el)(?=[^aeiouy][a-z]{4}))")


def phon_token(tok):
    """One name token -> its phonetic key (see the module text)."""
    t = _JOINED.sub("", _ascii(tok))
    if not t:
        return ""
    t = re.sub(r"^ou(?=[aeiy])", "w", t)                     # Oualid -> Walid
    t = re.sub(r"^y(?=[aeiou])", "j", t)                     # Yusuf -> Jusuf
    t = t.replace("x", "ks")                                  # before sh and ch become x
    for a, b in (("dj", "j"), ("gh", "g"), ("kh", "k"), ("ck", "k"), ("ph", "f"), ("sh", "x"), ("ch", "x"),
                 ("th", "t"), ("dh", "t")):
        t = t.replace(a, b)
    t = re.sub(r"c(?=[eiy])", "s", t)
    t = t.replace("c", "k").replace("q", "k").replace("g", "j").replace("z", "t").replace("d", "t")
    t = re.sub(r"h(?![aeiouy])", "", t)                      # h before a consonant or at the end
    if not t:
        return ""
    t = ("a" if t[0] in "aeiouy" else t[0]) + re.sub(r"[aeiouy]", "", t[1:])
    return re.sub(r"(.)\1+", r"\1", t)


_ARABIZI = {"7": "h", "5": "kh", "8": "gh", "9": "q", "6": "t", "2": "", "3": ""}


def name_tokens(name):
    s = unicodedata.normalize("NFKD", name or "")
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    # Arabizi: a digit between two letters or leading a word; a trailing digit is dropped (Fadi9 is Fadi)
    s = re.sub(r"(?<=[A-Za-z])[2356789](?=[A-Za-z])|(?<![A-Za-z0-9])[2356789](?=[A-Za-z])", lambda m: _ARABIZI[m.group(0)], s)
    if len([t for t in re.split(r"[\s-]+", s.lower()) if len(t) > 1 and t not in PARTICLES]) >= 3:   # 'Abdel X' stays 2
        s = re.sub(r"\b(abd)(?:[\s-]*(?:el|al|ul|ol)[\s-]*|[\s-]+)(?=[a-z])", r"\1el", s, flags=re.I)   # abd el x -> abdelx
    return [t for t in re.sub(r"[^A-Za-z ]+", " ", s).lower().split() if len(t) > 1 and t not in PARTICLES]


@functools.lru_cache(maxsize=65536)
def name_key(name):
    """The sorted tuple of a name's token keys (particles and one-letter tokens left out)."""
    return tuple(sorted(k for k in (phon_token(t) for t in name_tokens(name)) if k))


def phon_match(a, b):
    """Two names sound alike: equal keys of at least 2 tokens."""
    ka = name_key(a)
    return len(ka) >= 2 and ka == name_key(b)


if __name__ == "__main__":
    import sys
    for a in sys.argv[1:]:
        print("%r -> %s" % (a, " ".join(name_key(a))))
