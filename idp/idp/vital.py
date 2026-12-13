#!/usr/bin/env python3
"""VITAL CULTURES: the vital cultures of census patients that no record holds (Chris 13.12.2026; round 2: structured
sources only, after a real-data run showed free handoff text too noisy for an email Chris reads daily).

recon.py calls vital_cultures() and prints the result as the section "VITAL CULTURES (n)" of the ID Reconciliation
email (out/recon.txt), after SETTLED BY THE RUN. The section is informational: not under NEEDS YOU, not numbered, no
change to the NEEDS YOU numbering, keys or counts, and left out of the email when it has no line.

Seen (STRUCTURED rows only; no free text is scanned, no handoff text, no Feed Micro):
  Register       the culture rows of the register blocks (--reg-sheet, in/reg_Register.json): column 30 "dd/mm/yy
                 Specimen" (its leading date is the collection date), 31 the result (Positive | Negative | Contaminant
                 | Non finalised | Pending), 32 the organism; the block is put on a patient by the pid in its Key
  Feed Cultures  the Feed Cultures tab (--feed-dir, labcx.json): Collected, Specimen, Organisms, Pattern, by pid
  Feed Micro is not read: its Result is the synthesis's free text, with no result or organism field; the same cultures
  reach the Register's structured columns.
Positive:
  Register       result "Positive", or "Non finalised" with an organism; never Negative, Contaminant or Pending; an
                 organism field that reads as a result (negative, neg, no growth, negative so far, pending, normal or
                 mixed flora, contaminant, sterile) is not an organism; "Gram-negative", "Lactose-negative",
                 "Coagulase-negative", "carbapenemase neg" and the like describe an organism and are not negatives
  Feed Cultures  the Organisms field is not empty (and does not read as above)
Vital (a positive row that is also):
  1. a sterile site, by the specimen field alone: blood (blood, BCx, BC, H/C, Bactec, hemoculture), CSF (CSF, LP,
     lumbar puncture, spinal fluid, EVD, shunt), pleural fluid,
     peritoneal or ascitic fluid, joint or synovial fluid, pericardial fluid; or
  2. carbapenem resistant or VRE, by the organism field (and the Feed's Pattern field): CRE, CPE, CRAB, CRKP, CRPA,
     KPC, NDM, VIM, VRE (any case), OXA-48, carbapenemase (not "carbapenemase neg"), carbapenem R or resistant,
     vancomycin resistant (VRE); any site, screens included.
  Never a culture: a virus in the organism or specimen field (CMV, EBV, HSV, VZV, HHV, adenovirus, influenza, SARS
  or COVID, RSV, rhinovirus, enterovirus, any "virus" or "viral"), or a specimen that names a non culture test (PCR,
  antigen or Ag, serology, galactomannan, rapid test, toxin, cytology, BioFire, multiplex) without "cx" or "culture".
  MRSA, ESBL, AmpC, yeast or MDR alone do not make a row vital.
  Only rows with their own collection date, collected in the last WINDOW_DAYS (14) days up to tomorrow.

On record (never questioned), all compared the same way:
  - every row of the Daily Cultures Archive workbook, sheet 'Finalised results' (in/cx_archive.json, read by
    cultures.read_archive; no other sheet, no Flags reader);
  - every specimen and Daily Report row of the Culture Digest the run read (in/digest.txt), whatever its date: the
    plain text EMAIL body (read_digest_email: DAILY REPORT, RESULTS BY PATIENT with "Name (MRN n)" and "- [TAG]
    <specimen> (coll. dd/mm ...)" lines of every tag, INCOMPLETE, NO UPDATE) and the WhatsApp form (cultures.parse_digest);
  - every specimen and Daily Report row of the daily Cultures files (in/cultures.txt) dated in the last WINDOW_DAYS
    (14) days (the same window as the lookback; a file whose title has no date counts).
  Matching: the same patient (record_pids: MRN equal, leading zeros ignored; when both MRNs are known and differ,
  never; without an MRN the same first and last name words (name_tokens: "Baby (X)" read as X, a small table of
  spelling variants), or a one word record name held by the patient's name; a record two census patients could be is
  nobody's); kinds that meet (kinds_of gives every kind a specimen field names, "Throat/nose" two; kinds_meet: any
  shared kind; screen sites apart; a plain screen meets any site only on the Culture Digest; on_record: an archive or
  daily-file record holds a sterile site culture only by naming that site, a multi-site screen only when the
  patient's records together name every site; record_kinds: a record's unknown site word is its own kind, which on
  the Culture Digest also holds a sterile site culture; only an unspecified wording is kind-less); a
  collection date within
  DATE_TOL_DAYS (2) days either way. A culture on a recent Culture Digest is never questioned: a dated digest record
  holds a culture without a kind, and a digest record whose site is unspecified holds any. Elsewhere a culture without a kind
  (Isolate) is held only by a dated record without one, and a record without a kind holds nothing else. A record
  without a date holds nothing: a Daily Report row or a line without "coll." is dated by its file's or digest's date
  (2 or 4 digit year; today when the header has none), an archive row without Collected by its Sign-off, else First
  reported date; a date taken from a report holds only cultures collected on or before it.

A row naming several cultures (split_parts: at &, +, ;, "," and "and" outside parentheses) gives one vital culture
per sterile culture it names, and with a carbapenem resistant or VRE organism one per other culture too (the screen
sites of the row together as one screen culture) (vital_items). A specimen in a blood culture bottle is that specimen;
a line named without a tip is blood drawn through it; a generic fluid naming a body region is its sterile fluid.
One line per culture: one patient, one specimen kind (each screen site its own kind) and collection dates within 2 days
of the culture's first date; every source that saw it listed once; the resistance word is a label, not part of the key:
  <room> <Name> | <kind> | collected dd/mm/yy | seen in the Register, the Feed [v<8 hex>]
The kind is a fixed label, with ", <word>" for a carbapenem resistant or VRE row (e.g. "Rectal screen, CRE"), so no
free text, no dose and no dash reaches the email. Names have hyphens turned into spaces. The key is "v" + the first 8
hex of sha1("vital|pid|kind|first collection date"): stable from day to day,
never a NEEDS YOU key. Chris dismisses a line
by replying "<key>: <answer>" (or writing under the quoted line); recon_reply.py turns that into an Answered Items row
and a key in the answered items is left out the next day.
Accepted misses: a row still Pending or Non finalised without an organism; a culture only in a handoff or the
synthesis; an organism or resistance named only in the antibiogram or notes ("Mero R"); a Feed Cultures row without a
Collected date; a new positive within 2 days of a record of the same patient and kind (an earlier negative masks it).
Without the archive (no in/cx_archive.json, or no 'SID' header row in it) nothing is checked: no section, and the
run log says so.
"""
import datetime as dt
import hashlib
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cultures as CX  # noqa: E402

WINDOW_DAYS = 14
DATE_TOL_DAYS = 2

STERILE = (("Blood", r"\bblood\b(?!\s+pressure)|\bb\.?cx\w*|\bbc\b|\bb/c\b|\bh/c\b|\bbactec\b|\bh[a\u00e9e]?[e\u00e9]?mocult\w*"),
           ("CSF", r"\bcsf\b|\bcerebro.?spinal\b|\blp\b|\blumbar\s+puncture\b|\bspinal\s+fluid\b|\bevd\b|\bventricular\s+(?:drain|fluid)\b|\bshunt\b(?!\s+tip)"),
           ("Pleural fluid", r"\bpleural\b|\bthoracentesis\b|\bempyema\b|\bchest\s+(?:tube|drain)\b"),
           ("Peritoneal fluid", r"\bascit\w*|\bperitone\w*|\bparacentesis\b|\bpd\s+(?:fluid|effluent)\b|\bdialysate\b"),
           ("Joint fluid", r"\bsynovi\w*|\bjoint\b|\barthrocentesis\b|\b(?:knee|hip|shoulder|ankle|elbow|wrist)\s+(?:aspirate|fluid|tap)\b|"
                           r"\b(?:fluid|aspirate)\b.*\b(?:knee|hip|shoulder|ankle|elbow|wrist)\b"),
           ("Pericardial fluid", r"\bpericardi\w*"))
SCREEN = (("Rectal screen", r"\brectal\b|\bperi.?rectal\b|\bperianal\b|\banal\b"), ("Nasal screen", r"\bnasal\b|\bnose\b|\bnares\b"),
          ("Axillary screen", r"\baxill\w*"), ("Groin screen", r"\bgroin\b|\binguinal\b"))
OTHER = (("Urine", r"\burine\b|\bucx\b|\burinary\b"), ("Mycology", r"\bmycolog\w*|\bfung(?:al|us|i)\b"),
         ("Respiratory", r"\brespirat\w*|\bsput\w*|\bspx\b|\bdta\b|\btrache\w*|\bbal\b|\bbronch\w*|\bsuction\b"),
         ("Throat", r"\bthroat\b|\bpharyn\w*|\boral\b|\bmouth\b|\btongue\b"),
         ("Genital", r"\bvagin\w*|\bcervi\w*|\bsemen\b|\burethr\w*|\bgenital\b|\bhvs\b"),
         ("Ear", r"\bears?\b|\botic\b"), ("Eye", r"\beyes?\b|\bconjunctiv\w*|\bcorneal?\b"),
         ("Bile", r"\bbile\b|\bbiliary\b|\bcholecyst\w*|\bgall\s?bladder\b"),
         ("Stool", r"\bstool\b|\bc\.?\s?diff\w*"), ("Catheter tip", r"\btip\b|\bcatheter\b|\bkt\b"),
         ("Wound", r"\bwound\b|\bpus\b|\babscess\b|\btissue\b|\bbone\b|\bulcer\b|\bfoot\b|\bheel\b|\btoes?\b|"
                   r"\bsacral\b|\bsacrum\b|\bpressure\b|\bdecubitus\b|\bstump\b|\blegs?\b|\bthigh\b|\bcalf\b|\b(?:fore)?arms?\b|"
                   r"\bhands?\b|\bfingers?\b|\bcoccyx\b|\bbuttocks?\b|\bgluteal\b|\bknee\b|\bhip\b"))
# generic words: a kind only when the specimen names no specific one ("Rectal and nose screen" is two sites, not a
# plain screen; "Throat swab" is a throat)
# a blood culture's bottle and set words: blood only when the specimen names nothing else ("Drain fluid (set 1)" is fluid)
GENERIC_BLOOD = re.compile(r"\b(?:peripheral|central)\s+sets?\b|\bsets?\s+(?:i{1,3}|iv|[1-4])\b|\b(?:an)?aerobic\b|\bp(?:a)?ediatric\s+bottles?\b")   # a bare "bottle" is not blood
GENERIC = (("Screen", r"\bscreens?\b|\bscreening\b|\bmdro\b|\bsurveillance\b"), ("Wound", r"\bswabs?\b"),
           ("Fluid", r"\bdrain\w*|\bfluid\b|\baspirate\b"))
SCREEN_KINDS = {k for k, _ in SCREEN} | {"Screen"}
STERILE_KINDS = {k for k, _ in STERILE}
STERILE_FLUIDS = {"Pleural fluid", "Peritoneal fluid", "Joint fluid", "Pericardial fluid"}
# read only on the organism and pattern fields, so any letter case
CR_CASE = re.compile(r"\b(CRE|CPE|CRAB|CRKP|CRPA|KPC|NDM|VIM|IMP|VRE)s?\b", re.I)
CR_LONG = re.compile(r"\bOXA.?(?:48|181|232)\b|\bvan\s?[AB]\b|\bcarbapenemase\b(?!\s*(?:neg\w*|-|not detected))|\bcarbapenem.?(?:R\b|resist\w*)|"
                     r"\bvanco(?:mycin)?.?resist\w*", re.I)
CR_ORDER = ("CRE", "CPE", "KPC", "NDM", "OXA 48", "OXA 181", "OXA 232", "VIM", "IMP", "CRAB", "CRKP", "CRPA", "carbapenemase",
            "carbapenem R", "VRE")
VIRUS = re.compile(r"virus|viral|\bcmv\b|\bebv\b|\bhsv\b|\bvzv\b|\bhhv|adeno|influenza|\bflu\b|\bsars\b|covid|\brsv\b|"
                   r"rhino|enterovir|parvo|norovir|rotavir|metapneumo|herpes|corona", re.I)
NONCULT = re.compile(r"\bpcr\b|antigen|\bag\b|serolog|galactomannan|\brapid\b|toxin|cytology|biofire|multiplex", re.I)
CULT_WORD = re.compile(r"\bcx\b|\bcultures?\b|\bbcx\w*|\bucx\b", re.I)
# "Gram-negative bacilli", "Lactose-negative", "Coagulase-negative Staphylococcus", "carbapenemase neg" describe an
# organism: taken out before the field is read as a negative result
DESCRIPTOR = re.compile(r"\b(?:gram|lactose|lac|coagulase|coag|oxidase|catalase|indole|carbapenemase|toxin(?:\s+a/b)?|"
                        r"urease|mannitol|esbl|ampc)[\s-]*(?:negative|neg|-|\u2296)", re.I)
POS_NEG = re.compile(r"^\s*(?:negative|neg|sterile|normal flora|mixed flora)\b|\bno growth\b|\b(?:negative|neg)\s+so\s+far\b|"
                     r"\bcontaminant\b", re.I)   # what overrules a "Positive" result; "pending identification" never does
ORG_NEG = re.compile(r"^\s*(?:negative|neg|no growth|nil|none|pending|normal flora|mixed flora|contaminant|sterile)\b|"
                     r"\bno growth\b|\b(?:negative|neg)\s+so\s+far\b", re.I)
LEAD_DATE = re.compile(r"^\s*(\d{1,2}[/.-]\d{1,2}(?:[/.-]\d{2,4})?)\b")


def load_json(p):
    if not p or not os.path.exists(p):
        return None
    t = open(p, encoding="utf-8", errors="ignore").read()
    try:
        return json.loads(t[min([i for i in (t.find("{"), t.find("[")) if i >= 0] or [0]):])
    except Exception:
        return None


def rows_of(o):
    rows = o.get("values") if isinstance(o, dict) else o
    if not isinstance(rows, list):
        return []
    return [[("" if c is None else str(c)).strip().lstrip("'").strip() for c in r] for r in rows if isinstance(r, list)]


def toks(name):
    return {t for t in re.sub(r"[^a-z ]+", " ", (name or "").lower()).split() if len(t) >= 3}


NAME_VARIANTS = {"mohamad": "mohammad", "mohammed": "mohammad", "mohamed": "mohammad", "muhammad": "mohammad",
                 "muhammed": "mohammad", "mohammad": "mohammad", "hussain": "hussein", "husain": "hussein",
                 "hussein": "hussein", "ahmed": "ahmad", "ahmad": "ahmad"}


def name_tokens(n):
    """Name words in order: lower case, "Baby (X) Surname" read as "X Surname", other parentheses and "(?)" out,
    hyphens and dots as spaces, one letter initials out, a few spelling variants made one (NAME_VARIANTS)."""
    n = (n or "").lower()
    m = re.match(r"^\s*baby\s*\(([^)]+)\)\s*(.*)$", n)
    if m:
        n = m.group(1) + " " + m.group(2)
    n = re.sub(r"\([^)]*\)", " ", n)
    return [NAME_VARIANTS.get(t, t) for t in re.sub(r"[^a-z]+", " ", n).split() if len(t) >= 2]


def name_match(record_name, census_name):
    """A record name (no usable MRN) names this census patient: the same first and last name words; a one word record
    name (the digest's INCOMPLETE lines) when the patient's name holds it. Whether only one patient matches is
    checked over the whole census (record_pids)."""
    a, b = name_tokens(census_name), name_tokens(record_name)
    if not a or not b:
        return False
    if len(b) == 1:
        return b[0] in a
    return a[0] == b[0] and a[-1] == b[-1]


def norm_mrn(m):
    return re.sub(r"\D", "", str(m or "")).lstrip("0")


def record_pids(r, pats):
    """The census patients a record can be: the one with its MRN; else every patient whose name matches and whose
    MRN does not differ from the record's. A record that two patients could be is nobody's (listing wins)."""
    rm = norm_mrn(r.get("mrn"))
    if rm:
        same = {p["pid"] for p in pats if norm_mrn(p.get("mrn")) == rm}
        if same:
            return same
    c = {p["pid"] for p in pats if not (rm and norm_mrn(p.get("mrn"))) and name_match(r.get("patient"), p.get("name"))}
    return c if len(c) == 1 else set()


def org_negative(org):
    """The organism field reads as a negative or empty result (descriptors such as Gram-negative are organisms)."""
    o = DESCRIPTOR.sub(" organism ", org or "").strip()
    return not o or bool(ORG_NEG.search(o))


# "<specimen> in BCx bottle(s)", "(blood culture bottles)": the container, not the specimen
BOTTLE_NOTE = re.compile(r"\(?\s*\b(?:in\s+)?(?:a\s+)?(?:bcx|bc|blood\s+cultures?|blood|aerobic|anaerobic|p(?:a)?ediatric)\s+bottles?\b\s*\)?", re.I)
# blood drawn through a line: a line named with no tip ("CVC", "Port-a-cath", "A-line") is a blood culture
LINE_BLOOD = re.compile(r"\bcvc\b|\bcentral\s+line\b|\bport(?:-?a-?cath)?\b|\ba-?line\b|\barterial\s+line\b|\bpicc\b")
LABEL_NOTE = re.compile(r"\([^)]*\blabel(?:l?ed)?\b[^)]*\)"                       # "(...; label: pus swab)"
                        r"|[,;]?\s*\blabel(?:l?ed)?\b\s*:?\s*(?:\"[^\"]*\"|'[^']*'|[^,;()]*)", re.I)   # ', labelled Pus Swab'
STARTS_WITH_SET = re.compile(r"^\s*(?:peripheral\s+|central\s+)?sets?\b", re.I)   # "Set 1 (L arm)": a blood set


def kinds_of(spec, keep_sites=False):
    """Every specimen kind a specimen field names (a set of fixed labels: "Throat/nose" is {Throat, Nasal screen});
    the generic words (screen, swab, drain, fluid, aspirate) only when no specific kind is named; empty when none.
    A label note ("(label: pus swab)", ", labelled Pus Swab", 'label "Pus Swab"') is not read when the rest of the
    text names a kind. A wound word drops the screen sites ("Axillary abscess pus") unless "screen" is written or
    keep_sites (Culture Digest records keep every site they name). A text starting with "set" is a blood set."""
    low = (spec or "").lower()
    if STARTS_WITH_SET.match(low):
        return frozenset({"Blood"})
    for note in (LABEL_NOTE, BOTTLE_NOTE):   # a label or a bottle is not the specimen when the rest names one
        bare = note.sub(" ", low)
        if bare != low and _kinds(bare, keep_sites):
            low = bare
    return _kinds(low, keep_sites)


def _kinds(low, keep_sites):
    found = {lab for lab, rx in STERILE + SCREEN + OTHER if re.search(rx, low)}
    if LINE_BLOOD.search(low) and not re.search(r"\btip\b|\bcatheter\b", low):
        found.add("Blood")
    if "Wound" in found and not keep_sites and not re.search(r"\bscreen", low):
        found -= {k for k, _ in SCREEN}
    if not found:   # the first generic word only: a "Screening swab" is a screen, not a wound
        found = {next((lab for lab, rx in GENERIC if re.search(rx, low)), None)} - {None}
    if not found and GENERIC_BLOOD.search(low):
        found = {"Blood"}
    return frozenset(found)


UNSPECIFIED = re.compile(r"not\s+specified|unspecified|not\s+legible|illegible|unknown|not\s+written|\bliq\b|^[\W_]*$", re.I)
SITE_STOP = {"left", "right", "prior", "cx", "culture", "cultures", "specimen", "sample", "the", "of", "and", "from", "site",
             "outpatient", "repeat", "second", "first", "new", "old"}


# a statement that the site is not known wins over any named word: "Mycology, site not on label" holds any culture
SITE_UNKNOWN = re.compile(r"\bsite\s+not\s+on\s+label\b|\bnot\s+on\s+(?:the\s+)?label\b|\bsite\s+not\s+specified\b|"
                          r"\bunspecified\s+site\b|\bsite\s+unspecified\b|\btype\s+not\s+written\b|\b(?:type|site)\s+illegible\b|"
                          r"\bsample\s+not\s+legible\b", re.I)
WOUND_SITE = re.compile(r"\b(foot|heel|toes?|sacral|sacrum|legs?|thigh|calf|arms?|forearm|hands?|fingers?|coccyx|buttocks?|"
                        r"gluteal|knee|hip|spine|stump|axill\w*|groin|inguinal|breast|neck|face|head|scalp|abdominal|back)\b")
FLUID_REGION = {"chest": "Pleural fluid", "thoracic": "Pleural fluid", "thorax": "Pleural fluid", "hemithorax": "Pleural fluid",
                "side": "Pleural fluid", "abdominal": "Peritoneal fluid", "abdomen": "Peritoneal fluid", "pelvic": "Peritoneal fluid",
                "pelvis": "Peritoneal fluid"}
FLUID_IGNORE = {"bottle", "bottles", "aerobic", "anaerobic", "set", "sets", "blood", "bcx", "sample", "repeat", "dr", "paediatric",
                "pediatric", "in"}
GENERIC_WORDS = {"drain", "drainage", "fluid", "fluids", "aspirate", "aspirates", "swab", "swabs", "screen", "screens", "screening"}


def record_kinds(spec, digest=False):
    """The kinds of a RECORD's specimen: kinds_of(); a readable site word that no kind knows ("Coccyx" before it was
    a wound word) becomes its own kind "Site:<word>" (it meets only the same word); only a truly unspecified wording
    ("Site not specified", "sample not legible", "?", empty) or a word-less one leaves the record without a kind."""
    if SITE_UNKNOWN.search(spec or ""):
        return frozenset()
    k = kinds_of(spec, keep_sites=digest)
    if k == {"Fluid"}:   # a generic fluid that names its site: a body region is its sterile fluid, else "Site:<word>"
        other = [w for w in re.findall(r"[a-z]{3,}", LABEL_NOTE.sub(" ", (spec or "").lower()))
                 if w not in SITE_STOP and w not in GENERIC_WORDS and w not in FLUID_IGNORE]
        region = {FLUID_REGION[w] for w in other if w in FLUID_REGION}
        if region:
            return frozenset(region)
        if other:
            return frozenset({"Site:" + other[0]})
    m = WOUND_SITE.search(LABEL_NOTE.sub(" ", (spec or "").lower())) if "Wound" in k else None
    if m:   # a wound of a named body site ("Wound (left knee)"): never the pus of a sterile site
        return k | {"Site:" + m.group(1)}
    if k or UNSPECIFIED.search(re.sub(r"\(\?\)", "", spec or "").strip()):
        return k
    words = [w for w in re.findall(r"[a-z]{2,}", (spec or "").lower()) if w not in SITE_STOP]
    return frozenset({"Site:" + words[0]}) if words else k


def kind_of(spec):
    """The first kind a specimen field names, in table order (the label a line shows), "" when none."""
    k = kinds_of(spec)
    for lab, _ in STERILE + SCREEN + OTHER + GENERIC:
        if lab in k:
            return lab
    return ""


def kinds_meet(seen, rec, plain_screen_any_site):
    """A seen culture's kinds and a record's overlap; a plain "Screen" (no site) on the seen side meets any screen
    site, and on the record side only when plain_screen_any_site (Culture Digest records)."""
    if seen & rec:
        return True
    if "Screen" in seen and rec & SCREEN_KINDS:
        return True
    return plain_screen_any_site and "Screen" in rec and bool(seen & (SCREEN_KINDS | {"Throat"}))   # a throat swab is a screen site too


def cr_word(t):
    """The carbapenem resistance or VRE word of an organism or pattern field ("" when none)."""
    m = CR_CASE.search(t or "")
    if m:
        return m.group(1).upper()
    m = CR_LONG.search(t or "")
    if not m:
        return ""
    w = m.group(0).lower()
    if w.startswith("van"):
        return "VRE"
    if w.startswith("oxa"):
        return "OXA " + re.search(r"(48|181|232)", w).group(1)
    return ("carbapenemase" if w.startswith("carbapenemase") else "carbapenem R")


def has_organism(org):
    return not org_negative(org)


def split_parts(spec):
    """The separate cultures a specimen field names: split at "&", "+", ";", ",", "and", outside parentheses
    ("Blood cx (x2, ...), Sacral wound cx & Pleural fluid cx" is three cultures)."""
    parts, depth, cur = [], 0, ""
    for ch in spec or "":
        depth += (ch == "(") - (ch == ")")
        if depth <= 0 and ch in "&+;,":
            parts.append(cur); cur = ""
        else:
            cur += ch
    parts.append(cur)
    out = []
    for p in parts:
        out += re.split(r"\s+and\s+(?![^(]*\))", p)
    return [p.strip() for p in out if p.strip()]


def vital_items(spec, org, positive, coll, ref, pattern=""):
    """The vital cultures of one structured row (see the module doc), each {base, kinds, cr, collected}: one per
    sterile kind of each separate culture the specimen names (so "Blood cx + Urine cx" is a blood culture whatever a
    urine record says); with a carbapenem resistant or VRE organism also one per other culture, the screen sites of
    the row together as one screen culture, or one "Isolate" when no kind is named. [] when none."""
    if not positive or VIRUS.search(org or "") or VIRUS.search(spec or ""):
        return []
    if NONCULT.search(spec or "") and not CULT_WORD.search(spec or ""):
        return []
    d = CX.day(coll, ref) if coll else None
    if not d:
        return []
    w = cr_word(org) or cr_word(pattern)
    items, screens = {}, set()
    for part in split_parts(spec):
        k = kinds_of(part)
        st = [x for x, _ in STERILE if x in k]
        for x in st:
            items.setdefault(x, {"base": x, "kinds": k, "cr": w, "collected": d})
        if w and k and not st:
            if k <= SCREEN_KINDS:
                screens |= k
            else:
                b = kind_of(part)
                items.setdefault(b, {"base": b, "kinds": k, "cr": w, "collected": d})
    if screens:
        b = next(x for x, _ in SCREEN + GENERIC if x in screens)
        items.setdefault(b, {"base": b, "kinds": frozenset(screens), "cr": w, "collected": d})
    if w and not items:
        items["Isolate"] = {"base": "Isolate", "kinds": frozenset(), "cr": w, "collected": d}
    return list(items.values())


def vital_row(spec, org, positive, coll, ref, pattern=""):
    """The first vital culture of a row (vital_items), or None (kept for callers that want one)."""
    it = vital_items(spec, org, positive, coll, ref, pattern)
    return it[0] if it else None


def register_rows(reg, pids, ref):
    """Seen rows of the register blocks' culture columns: (pid, item, "Register")."""
    out, cur = [], None
    for r in rows_of(reg)[1:]:
        r = r + [""] * 35
        if r[0]:
            m = re.search(r"\|\s*(P\d{4,})\s*\|", r[0])
            cur = m.group(1) if m else None
        if cur and r[2] == "---":
            cur = None
            continue
        if cur not in pids or not r[30]:
            continue
        m = LEAD_DATE.match(r[30])
        status, org = r[31].strip().lower(), r[32]
        positive = (status == "positive" and not POS_NEG.search(DESCRIPTOR.sub(" organism ", org))) or \
            (status == "non finalised" and has_organism(org))
        for it in vital_items(r[30][m.end():] if m else r[30], org, positive, re.sub(r"[.-]", "/", m.group(1)) if m else "", ref):
            out.append((cur, it, "Register"))
    return out


def feed_rows(feed_dir, pids, ref):
    """Seen rows of Feed Cultures (labcx.json): (pid, item, "Feed")."""
    out = []
    if not feed_dir or not os.path.isdir(feed_dir):
        return out
    rows = rows_of(load_json(os.path.join(feed_dir, "labcx.json")))
    for r in rows[1:] if rows and rows[0][:1] == ["pid"] else rows:
        r = r + [""] * 13
        if r[0] not in pids:
            continue
        for it in vital_items(r[2], r[5], has_organism(r[5]), r[1], ref, pattern=r[8]):
            out.append((r[0], it, "Feed"))
    return out


def file_date(title, text, ref=None):
    m = CX.FILE_RE.search(title or "")
    if m:
        return m.group(1)
    m = re.search(r"(?:Culture Digest|Micro Digest|Daily Report)\*?\s+(\d{1,2}/\d{1,2}(?:/\d{2,4})?)", text or "", re.I)
    d = CX.day(m.group(1), ref or dt.date.today()) if m else None
    return d.isoformat() if d else ""


EMAIL_SECTION = re.compile(r"^[A-Z][A-Z ,]+$")
EMAIL_SPEC = re.compile(r"^\s*-\s*\[(?P<tag>[^\]]+)\]\s*(?P<spec>.+?)\s*\(coll\.\s*(?P<coll>\d{1,2}/\d{1,2}(?:/\d{2,4})?)")
EMAIL_SPEC_NODATE = re.compile(r"^\s*-\s*\[(?P<tag>[^\]]+)\]\s*(?P<spec>[^:(]+)")
EMAIL_DR = re.compile(r"^\s*(?P<bench>\d[\d/]*)\s+(?P<name>[^:]+?):\s*(?P<sample>[^:]+?):")
EMAIL_INCOMPLETE = re.compile(r"^\s*-\s*(?P<name>[^:]+?):\s*(?P<spec>.+?)\s*\(coll\.\s*(?P<coll>\d{1,2}/\d{1,2}(?:/\d{2,4})?)")


def clean_name(n):
    n = re.sub(r"\(\?\)|^ditto marks under\s+", "", n or "", flags=re.I)
    return re.sub(r"\s+", " ", n).strip()


def read_digest_email(text, ref, digest=True):
    """Records of the Culture Digest EMAIL body (in/digest.txt, plain text): "Culture Digest dd/mm/yyyy", then the
    sections DAILY REPORT ("<bench> Name: Sample: result"), RESULTS BY PATIENT ("Name (MRN n)" or "(MRN not on file)",
    then "- [POS|PRELIM|NEG|SCREEN +|SCREEN -|...] <specimen> (coll. dd/mm[/yyyy], DR n) ...") and INCOMPLETE, NO UPDATE
    ("- Name: <specimen> (coll. dd/mm)"). Every specimen line is a record, whatever its tag; other sections (pending
    per recap, readings to check, culture alerts) are not records. Tolerant: unknown lines are skipped."""
    m = re.search(r"Culture Digest\s+(\d{1,2})/(\d{1,2})/(\d{4})", text or "")
    try:
        dref = dt.date(int(m.group(3)), int(m.group(2)), int(m.group(1))) if m else ref
    except ValueError:
        dref = ref
    out, sec, pat = [], None, None
    for raw in (text or "").splitlines():
        line = CX.MD_ESC.sub(r"\1", raw).rstrip()
        if not line.strip():
            continue
        if EMAIL_SECTION.match(line.strip()):
            sec, pat = line.strip(), None
            continue
        if sec == "DAILY REPORT":
            m = EMAIL_DR.match(line)
            if m:
                out.append({"mrn": "", "patient": clean_name(m.group("name")), "kind": kind_of(m.group("sample")), "kinds": record_kinds(m.group("sample"), digest), "collected": None})
        elif sec == "RESULTS BY PATIENT":
            if not line.startswith((" ", "\t", "-")):
                mm = re.search(r"\(MRN\s*([^)]*)\)", line)
                pat = {"patient": clean_name(line[:mm.start()] if mm else line),
                       "mrn": re.sub(r"\D", "", mm.group(1)) if mm else ""}
                continue
            if not pat:
                continue
            m = EMAIL_SPEC.match(line) or EMAIL_SPEC_NODATE.match(line)
            if m:
                d = CX.day(m.groupdict().get("coll"), dref) if m.groupdict().get("coll") else None
                out.append({"mrn": pat["mrn"], "patient": pat["patient"], "kind": kind_of(m.group("spec")), "kinds": record_kinds(m.group("spec"), digest),
                            "collected": d.isoformat() if d else None})
        elif sec == "INCOMPLETE, NO UPDATE":
            m = EMAIL_INCOMPLETE.match(line)
            if m:
                d = CX.day(m.group("coll"), dref)
                out.append({"mrn": "", "patient": clean_name(m.group("name")), "kind": kind_of(m.group("spec")), "kinds": record_kinds(m.group("spec"), digest),
                            "collected": d.isoformat() if d else None})
    return out


def archive_dates(path, ref):
    """{SID: date} for archive rows without a readable Collected date: their Sign-off, else First reported date."""
    rows = rows_of(load_json(path)) if path else []
    hi = next((i for i, r in enumerate(rows) if r and r[0] == "SID"), None)
    if hi is None:
        return {}
    h = {c: i for i, c in enumerate(rows[hi])}
    out = {}
    for r in rows[hi + 1:]:
        r = r + [""] * len(h)
        if not r[0] or (h.get("Collected") is not None and CX.day(r[h["Collected"]], ref)):
            continue
        for col in ("Sign-off", "First reported"):
            d = CX.day(r[h[col]], ref) if h.get(col) is not None and r[h[col]] else None
            if d:
                out[r[0]] = d.isoformat()
                break
    return out


def records(archive_rows, digest_text, cultures_text, ref, archive_path=None):
    """Every record a seen culture is compared with: {mrn, patient, kind, collected, src}. An archive row without a
    Collected date is dated by its Sign-off, else its First reported date; else it stays undated (holds nothing)."""
    alt = archive_dates(archive_path, ref)
    recs = [{"mrn": a.get("mrn") or "", "patient": a.get("patient") or "", "kind": kind_of(a.get("specimen")),
             "kinds": record_kinds(a.get("specimen")), "collected": a.get("collected") or alt.get(a.get("sid")),
             "report_date": not a.get("collected") and bool(alt.get(a.get("sid"))), "src": "archive"} for a in archive_rows]
    files = []
    if digest_text:   # a WhatsApp form digest without its *Micro Digest* title still reads as one
        dg = digest_text if re.search(r"\*Micro Digest|\*Daily Report", digest_text) else \
            "*Micro Digest %s*\n%s" % (ref.strftime("%d/%m/%Y"), digest_text)
        # dated by its own header (a 2 or 4 digit year), not by the added title; a header without a date: today
        files.append(("digest", "", dg, file_date("", digest_text, ref) or ref.isoformat()))
    if cultures_text:
        lo = (ref - dt.timedelta(days=WINDOW_DAYS)).isoformat()
        for title, text in CX.split_files(cultures_text):
            d = file_date(title, text)
            if not d or d >= lo:
                files.append(("daily file", title, text, d))
    for src, title, text, fd in files:
        new = [dict(x, src=src) for x in read_digest_email(text, ref, src == "digest")]       # the plain text email form
        sp, rep, _, _ = CX.parse_digest(title, text)                         # the WhatsApp form (and the daily files)
        new += [{"mrn": s.get("mrn") or "", "patient": s.get("patient") or "", "kind": kind_of(s.get("specimen")), "kinds": record_kinds(s.get("specimen"), src == "digest"),
                 "collected": s.get("collected"), "src": src} for s in sp]
        new += [{"mrn": "", "patient": x.get("patient") or "", "kind": kind_of((x.get("result") or "").split(":")[0]), "kinds": record_kinds((x.get("result") or "").split(":")[0], src == "digest"),
                 "collected": None, "src": src} for x in rep]
        for x in new:   # a Daily Report row or a line without "coll." is dated by its file or digest
            if not x["collected"]:
                x["collected"], x["report_date"] = fd or None, True
        recs += new
    return recs


def on_record(pid, it, recs):
    """The source of the first record that holds this culture, or None. Every record must be this patient's
    (rec["pids"]) and dated (an undated record holds nothing; a date taken from a report holds only cultures collected
    on or before it) within DATE_TOL_DAYS. Then:
      Culture Digest records (a culture on a recent digest is never questioned): an unspecified site (no kind, or a
      "site not on label" statement whatever else it names) holds any culture; any dated digest record holds a
      culture without a kind (an Isolate); a sterile site culture is held by the record naming its own sterile kind
      (the kind the line shows), or by a generic digest fluid ("Drain fluid", no site named) for a pleural,
      peritoneal, joint or pericardial fluid; other cultures on any shared kind (kinds_meet; a plain screen meets any
      screen site); a digest record keeps every screen site it names even beside a wound word ("Pus swab, axillary");
      a site word the table lacks ("Site:<word>", also "Fluid (breast)") meets only the same word.
      Archive and daily-file records: a culture naming a sterile site only by a record naming that sterile site; a
      screen of several sites only when the patient's records together (within the tolerance) name every site (the
      archive files one site per row); other cultures on any shared kind; an Isolate only by a record without a kind;
      a record without a kind holds nothing else."""
    d = it["collected"]
    seen = it["kinds"]
    sterile = seen & STERILE_KINDS
    sites = seen & {k for k, _ in SCREEN}
    union = set()
    for r in recs:
        if pid not in r["pids"] or not r["collected"]:
            continue
        try:
            rd = dt.date.fromisoformat(r["collected"])
        except ValueError:
            continue
        if abs((rd - d).days) > DATE_TOL_DAYS or (r.get("report_date") and d > rd):
            continue
        rk = r["kinds"]
        if r["src"] == "digest":
            if not seen or not rk:
                return r["src"]
            if sterile:   # a sterile site culture: by its own sterile kind, a generic digest fluid for a fluid, or a
                # pus or wound record when the culture itself is pus of that site ("Intra-op peritoneal pus")
                if it["base"] in rk or ("Fluid" in rk and it["base"] in STERILE_FLUIDS) or \
                        ("Wound" in seen and "Wound" in rk and not any(x.startswith("Site:") for x in rk) and not rk & SCREEN_KINDS):
                    return r["src"]
                continue
            if kinds_meet(seen, rk, True):
                return r["src"]
            if seen == {"Fluid"} and (rk == {"Fluid"} or all(k.startswith("Site:") for k in rk)):
                return r["src"]   # a drain fluid culture naming no site: any digest fluid of a named site holds it
            continue
        if not seen:
            if not rk:
                return r["src"]
            continue
        if not rk or not kinds_meet(seen, rk, False):
            continue
        if sterile:
            if sterile & rk:
                return r["src"]
            continue
        if sites:
            union |= rk & sites
            if sites <= union:
                return r["src"]
            continue
        return r["src"]
    return None


def display_name(n):
    n = " ".join(w.capitalize() if w.isupper() else w for w in (n or "").split())
    return re.sub(r"\s+", " ", re.sub(r"[-‐-―]", " ", n)).strip()


def vital_key(pid, kind, iso):
    return "v" + hashlib.sha1(("vital|%s|%s|%s" % (pid, kind, iso)).encode("utf-8")).hexdigest()[:8]


def vital_cultures(today, census, archive_path, digest_text=None, cultures_text=None, feed_dir=None, reg=None, resolved=()):
    """{"checked": bool, "why": str, "lines": [{key, pid, text}], "seen": n, "on_record": n} (see the module doc)."""
    ref = dt.date.fromisoformat(today)
    arch = CX.read_archive(archive_path, ref) if archive_path else []
    if not arch:
        why = "no Daily Cultures Archive read (in/cx_archive.json missing or without its 'Finalised results' header)"
        recs = records([], digest_text, cultures_text, ref)
        return {"checked": False, "why": why, "lines": [], "seen": 0, "on_record": 0,
                "records": {k: sum(1 for r in recs if r["src"] == k) for k in ("archive", "digest", "daily file")}}
    pats = [p for p in (census or {}).get("patients") or [] if p.get("pid")]
    if not pats:
        return {"checked": False, "why": "no census", "lines": [], "seen": 0, "on_record": 0}
    byp = {p["pid"]: p for p in pats}
    seen = register_rows(reg, set(byp), ref) + feed_rows(feed_dir, set(byp), ref)
    lo, hi = ref - dt.timedelta(days=WINDOW_DAYS), ref + dt.timedelta(days=1)
    # one culture = one patient, one specimen kind (each screen site its own) and collection dates within
    # DATE_TOL_DAYS of the culture's first date; the resistance word is only its label, never part of the key
    fam = lambda b: b   # one kind per culture; screen sites stay apart (a rectal and a nasal screen are two cultures)
    seen = sorted((x for x in seen if lo <= x[1]["collected"] <= hi), key=lambda x: (x[0], fam(x[1]["base"]), x[1]["collected"]))
    groups = []
    for pid, it, src in seen:
        g = groups[-1] if groups else None
        if not (g and g["pid"] == pid and g["fam"] == fam(it["base"]) and (it["collected"] - g["d"]).days <= DATE_TOL_DAYS):
            g = {"pid": pid, "fam": fam(it["base"]), "d": it["collected"], "items": [], "srcs": []}
            groups.append(g)
        g["items"].append(it)
        if src not in g["srcs"]:
            g["srcs"].append(src)
    recs = records(arch, digest_text, cultures_text, ref, archive_path)
    for r in recs:
        r["pids"] = record_pids(r, pats)
    counts = {k: sum(1 for r in recs if r["src"] == k) for k in ("archive", "digest", "daily file")}
    counts["digest sites unknown"] = sum(1 for r in recs if r["src"] == "digest" and r["kinds"]
                                         and all(k.startswith("Site:") for k in r["kinds"]))
    lines, nrec = [], 0
    order = {"Register": 0, "Feed": 1}
    for g in sorted(groups, key=lambda g: ((byp[g["pid"]].get("room") or "~"), g["pid"], g["d"], g["fam"])):
        pid, d = g["pid"], g["d"]
        if any(on_record(pid, it, recs) for it in g["items"]):
            nrec += 1
            continue
        key = vital_key(pid, g["fam"], d.isoformat())
        if key in resolved:
            continue
        base = g["items"][0]["base"]
        crs = [it["cr"] for it in g["items"] if it["cr"]]
        cr = min(crs, key=lambda w: CR_ORDER.index(w) if w in CR_ORDER else 99) if crs else ""
        p = byp[pid]
        text = "%s %s | %s | collected %s | seen in %s" % (
            p.get("room") or "?", display_name(p.get("name")), base + (", " + cr if cr else ""), d.strftime("%d/%m/%y"),
            ", ".join({"Register": "the Register", "Feed": "the Feed"}[s] for s in sorted(g["srcs"], key=lambda s: order.get(s, 9))))
        lines.append({"key": key, "pid": pid, "text": text})
    return {"checked": True, "why": "", "lines": lines, "seen": len(groups), "on_record": nrec, "records": counts}


SECTION_HEAD = "VITAL CULTURES"
SECTION_NOTE = ("For information: positive sterile site cultures and carbapenem resistant or VRE isolates seen in the "
                "Register or the Feed, on no record in the Daily Cultures Archive, the Culture Digest or the daily "
                "Cultures files of the last %d days. To dismiss a line, reply with its key, e.g. \"v0123abcd: on file\"."
                % WINDOW_DAYS)


def section(res):
    """The email lines of the section ([] when it has no line)."""
    if not res.get("lines"):
        return []
    return ["", "%s (%d)" % (SECTION_HEAD, len(res["lines"])), SECTION_NOTE] + \
        ["%s [%s]" % (x["text"], x["key"]) for x in res["lines"]]
