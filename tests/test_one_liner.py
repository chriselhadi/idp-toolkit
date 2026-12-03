#!/usr/bin/env python3
"""The one-liner's shape check (validate_synth.one_liner_shape): WARN only, never an error. Invented text only.
Run: python3 tests/test_one_liner.py"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "idp", "idp"))
from validate_synth import one_liner_shape, one_liner_segments, one_liner_split_im


def check(ol):
    e, w = [], []
    one_liner_shape(ol, "P1", e, w)
    assert not e, ("the shape check raised an error", e)
    return w


assert one_liner_segments("70M, a (b; c) ; adm 01/10 ; IM: x") == ["70M, a (b; c)", "adm 01/10", "IM: x"]
assert one_liner_split_im("70M (IM: no) ; adm 01/01 ; IM: a; b") == ("70M (IM: no) ; adm 01/01", "IM: a; b")
# the preferred four segments: no warning
assert not check("65F, DM2, CKD 3 ; prior adm 01/2020 cellulitis ; adm 01/01 via ER w/ fever ; IM: AKI on IV fluids")
# unknown sex written '?' (before a comma, space, or the end of the head): no warning, age still read
assert not check("65?, DM2 ; adm 01/01 via ER w/ fever ; IM: AKI.")
assert not check("65? DM2 ; adm 01/01 via ER w/ fever ; IM: AKI.")
assert not check("65? ; adm 01/01 via ER w/ fever ; IM: AKI.")
assert len(check("65x, DM2 ; adm 01/01 via ER w/ fever ; IM: AKI.")) == 1
from match import one_liner_age
assert one_liner_age("65?, DM2 ; adm 01/01 via ER w/ fever ; IM: AKI.") == 65
assert one_liner_age("72M, HTN") == 72 and one_liner_age("80 yo F") == 80 and one_liner_age("HTN, son 45M") is None
assert not check("65?; adm 01/01 via ER ; IM: x")
assert [one_liner_age("65?" + c) for c in ";.)"] == [65, 65, 65]
assert one_liner_age("65? DM2") == 65 and one_liner_age("65 ?") == 65 and one_liner_age("65?x") is None
# the AMS skeleton row reads the age the same way
import datetime, ams_rows
sk = lambda o: ams_rows.skeleton({"synth": {"one_liner": o}, "first_seen": "2026-12-01"}, "F", datetime.date(2026, 12, 2)).cells[0][ams_rows.C_AGE - 1]
assert [sk("65?, DM2 ; adm 01/01 ; IM: x"), sk("80 yo F, CKD"), sk("72M, HTN"), sk("DM2 ; adm 01/01")] == ["65", "80", "72", ""]
# IM with a semicolon inside, or joined with a comma: no warning
assert not check("65F, DM2 ; adm 01/01 via ER w/ fever ; IM: AKI; low K")
assert not check("65F, DM2 ; adm 01/01 via ER w/ fever, IM: AKI")
# dates are not earlier stays: mm/yyyy in the background, a full date in the adm segment
assert not check("65F, HIV dx 03/2019 ; adm 01/01 w/ fever ; IM: none")
assert not check("65F ; adm 01/01/2026 via ER ; IM: none")
# an earlier stay inside the background: one advisory warning
w = check("65F, DM2, prior adm 01/2020 ; adm 01/01 via ER ; IM: none")
assert len(w) == 1 and "earlier stays" in w[0], w
# the spec's grammar (comorbidities ; Presentation ; IM: Story): 0 errors, one advisory warning
w = check("DM2, CKD 3 ; fever and dysuria ; IM: AKI")
assert len(w) == 1 and "advisory" in w[0], w
# no IM outside brackets: a warning, never an error
assert len(check("65F (IM: x) ; adm 01/01")) == 1
print("ONE-LINER TESTS OK")
