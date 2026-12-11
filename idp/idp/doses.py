"""The dose pattern checks_R.py text applies before every send, in one place: checks_R imports it, and match.py masks run
item text with it (Chris 10.12.2026). It is checks_R's own pattern, with one fix: "loading dose of" takes the whole
number ("loading dose of 1000 q12h" is one hit, never "1" and a stray "000 q12h")."""
import re

CHECKS_DOSE = re.compile(r"\b\d+(?:[.,]\d+)?\s?(?:mg|g|gr|mcg|\u00b5g|ug|IU|MU|units?|mL/kg|mg/kg)\b(?!/dL)|\b\d{3,4}\s?(?:x1|once|OD|BID|TID|q\d+h)\b|"
                         r"\bloading dose of\s*\d+(?:[.,]\d+)*|\(\s*\d{3,4}\b(?![,.]\d)(?!\s*(?:CFU|col)\b)|\b\d{3,4}\s+(?:proph|from|then|load|daily|once)\b|"
                         r"\bthen \d{2,4}\b(?!\s*(?:col|/))", re.I)
