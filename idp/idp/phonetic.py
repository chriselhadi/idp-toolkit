#!/usr/bin/env python3
"""Phonetic name keys (Chris 08.12.2026): "Patient names are approximated phonetically, not by letters. Write the name
by phonemes, then approximate." (Marie / Mary, Kudsi / Cudsi / Codsi.)

The sources (AS list, handoffs, emails, app edits, AMS workbook) spell one name many ways (Arabic transliteration).
phon_token() writes one name token as a rough phoneme string, then folds the spellings that sound alike:
  - letters: diacritics dropped, lower case, letters only
  - kh, q, ck, k and c (before a, o, u or a consonant) -> k; c before e, i or y -> s; x -> ks
  - ph -> f; sh and ch -> x (one sound); th, dh, d and z -> t (Arabic emphatics: Haddad / Hadad, Itani / Eteni)
  - j, dj and g -> j (Jamal / Gamal); a y that starts the name before a vowel -> j (Yusuf / Joseph)
  - h not followed by a vowel is dropped (Fatmeh / Fatme), a final e after a consonant is dropped (Jamale / Jamal)
  - every run of vowels (a e i o u, and y between consonants or at the end: ou, oo, u, ei, ai, ay, ie, ee, y ...)
    becomes one "a": vowels vary freely between spellings (Melhem / Melhim, Marie / Mary, Kudsi / Codsi)
  - double letters -> one
name_key() is the sorted tuple of the token keys of a name (order tolerant), particles (el, al, abou, bin ...) and
one-letter tokens left out. Two names are a phonetic match when their keys are equal and have at least 2 tokens.

A key is deliberately coarse (Rami and Rima share one): callers never link on it alone; see match.Registry.find
and match.ward_lookup for the safeguards (exact and close matches first, one candidate only, age agreement).
"""
import re
import unicodedata

PARTICLES = {"el", "al", "abou", "bou", "abu", "abi", "bin", "ibn", "de", "mr", "mrs", "dr", "baby"}
_VOWELS = "aeiou"


def _ascii(s):
    s = unicodedata.normalize("NFKD", s or "")
    return re.sub(r"[^a-z]", "", "".join(ch for ch in s if not unicodedata.combining(ch)).lower())


def phon_token(tok):
    """One name token -> its phonetic key (see the module text)."""
    t = _ascii(tok)
    if not t:
        return ""
    t = re.sub(r"^y(?=[aeiou])", "j", t)                     # Yusuf -> Jusuf
    t = re.sub(r"(?<=[^aeiou])e$", "", t) if len(t) > 3 else t   # Jamale -> Jamal, Rayane -> Rayan
    t = t.replace("x", "ks")                                  # before sh and ch become x
    for a, b in (("dj", "j"), ("kh", "k"), ("ck", "k"), ("ph", "f"), ("sh", "x"), ("ch", "x"), ("th", "t"), ("dh", "t")):
        t = t.replace(a, b)
    t = re.sub(r"c(?=[eiy])", "s", t)
    t = t.replace("c", "k").replace("q", "k").replace("g", "j").replace("z", "t").replace("d", "t")
    t = re.sub(r"h(?![aeiouy])", "", t)                      # h before a consonant or at the end
    t = re.sub(r"(?<=[aeiou])y(?=[aeiou])", "Y", t)          # y between vowels is a consonant (Rayan)
    t = re.sub(r"y", "i", t).replace("Y", "y")               # any other y is a vowel (Mary, Haymari)
    t = re.sub(r"[aeiou]+", "a", t)
    t = re.sub(r"(.)\1+", r"\1", t)
    return t


def name_tokens(name):
    s = unicodedata.normalize("NFKD", name or "")
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return [t for t in re.sub(r"[^A-Za-z ]+", " ", s).lower().split() if len(t) > 1 and t not in PARTICLES]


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
