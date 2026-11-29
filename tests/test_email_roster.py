import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "idp", "idp"))
from email_roster import parse_line


def test_room_codes_and_tag_case():
    p = parse_line("*ER In ICU* Alpha Tester (new) AB")
    assert p["name"] == "Alpha Tester" and p["tags"] == ["new"] and p["init"] == "AB"
    p = parse_line("BMT1 Bravo Tester CD")
    assert p["room"] == "BMT1" and p["name"] == "Bravo Tester"
    p = parse_line("*414 Charlie Tester (Uc)* EF")
    assert p["tags"] == ["UC"] and p["init"] == "EF"
    assert parse_line("ICU3D Delta Tester GH")["room"] == "ICU3D"
    assert parse_line("Updates for the day") is None
