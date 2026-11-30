import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "idp", "idp"))
from email_roster import parse_line


def test_room_codes_and_tag_case():
    p = parse_line("*ER In ICU* Alpha Tester (new) AB")
    assert p["room"] == "ER"
    assert p["name"] == "Alpha Tester" and p["tags"] == ["new"] and p["init"] == "AB"
    p = parse_line("BMT1 Bravo Tester CD")
    assert p["room"] == "BMT1" and p["name"] == "Bravo Tester"
    p = parse_line("*414 Charlie Tester (Uc)* EF")
    assert p["tags"] == ["UC"] and p["init"] == "EF"
    assert parse_line("ICU3D Delta Tester GH")["room"] == "ICU3D"
    assert parse_line("Updates for the day") is None


def test_block_name_spelling_variant():
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "idp", "idp"))
    from match import _in_block
    assert _in_block("Fatima Tester", "Fatme Tester")
    assert not _in_block("Fatima Tester", "Fatima Other")
    assert not _in_block("Alpha Tester", "Bravo Tester")


def test_room_code_with_space():
    p = parse_line("ICU 2 Alpha Tester (new) AB")
    assert p["room"] == "ICU2" and p["name"] == "Alpha Tester"
    p = parse_line("*ICU 2B* Bravo Tester CD")
    assert p["room"] == "ICU2B" and p["name"] == "Bravo Tester"
    p = parse_line("NICU 1 Charlie Tester EF")
    assert p["room"] == "NICU1"
    assert parse_line("ICU 2 days of fever were noted") is None
