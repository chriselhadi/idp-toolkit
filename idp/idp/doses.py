"""Dose masking for run item text (Chris 10.12.2026). CHECKS_DOSE is a verbatim copy of checks_R.py's DOSE pattern (the
send gate; checks_R.py itself is left as it is, and a test asserts the two sources are identical). LOADING is an extra
pass for the masking only: a loading dose's whole number ('loading dose of 2.5'), so no stray digits are left behind."""
import re

CHECKS_DOSE = re.compile(r"\b\d+(?:[.,]\d+)?\s?(?:mg|g|gr|mcg|µg|ug|IU|MU|units?|mL/kg|mg/kg)\b(?!/dL)|\b\d{3,4}\s?(?:x1|once|OD|BID|TID|q\d+h)\b|\bloading dose of\s*\d|\(\s*\d{3,4}\b(?![,.]\d)(?!-\d\d-\d\d\b)(?!\s*(?:CFU|col)\b)|\b\d{3,4}\s+(?:proph|from|then|load|daily|once)\b|\bthen \d{2,4}\b(?!\s*(?:col|/))", re.I)
LOADING = re.compile(r"\bloading dose of\s*\d+(?:[.,]\d+)*", re.I)
