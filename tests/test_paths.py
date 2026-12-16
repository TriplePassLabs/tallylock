"""Path rules follow Unicode 15.0.0 on every supported Python, whatever its own unicodedata holds."""
import random
import unicodedata

import pytest

from tallylock import paths, unicode15
from tallylock.errors import TallyLockError

GARAY_CAPITAL, GARAY_SMALL = "\U00010d50", "\U00010d70"  # a case pair added in Unicode 16.0
CYRILLIC_MARK = "\U0001e08f"  # added in Unicode 15.0 with combining class 230
UNICODE_15 = unicodedata.unidata_version == "15.0.0"


def test_tables_name_unicode_15():
    assert unicode15.VERSION == "15.0.0"


def test_unicode_16_case_pair_does_not_collide():
    assert unicode15.casefold(GARAY_CAPITAL) == GARAY_CAPITAL
    paths.validate_paths([f"{GARAY_CAPITAL}.log", f"{GARAY_SMALL}.log"])
    paths.validate_paths([f"{GARAY_CAPITAL}/a.log", f"{GARAY_SMALL}/b.log"])


def test_unicode_15_mark_reorders_by_its_combining_class():
    # U+0316 has class 220, so NFC puts it before the class 230 mark; Unicode 14.0 gives that mark class 0.
    assert unicode15.nfc(f"x{CYRILLIC_MARK}\u0316") == f"x\u0316{CYRILLIC_MARK}"
    with pytest.raises(TallyLockError, match="not NFC"):
        paths.validate_path(f"x{CYRILLIC_MARK}\u0316.log")
    assert paths.validate_path(f"x\u0316{CYRILLIC_MARK}.log")


def test_unassigned_code_points_block_composition_and_reordering():
    assert unicode15.nfc("e\u0378\u0301") == "e\u0378\u0301"
    assert unicode15.nfc("e\u0301") == "\u00e9"
    assert unicode15.nfc("x\u0301\u0316") == "x\u0316\u0301"
    assert unicode15.nfc("x\u0301\u0378\u0316") == "x\u0301\u0378\u0316"


@pytest.mark.parametrize("pair", [("STRASSE.log", "stra\u00dfe.log"), ("STRA\u1e9eE.log", "strasse.log"),
                                  ("\u0130.log", "i\u0307.log"), ("K.log", "k.log"),
                                  ("\u03c2.log", "\u03a3.log"), ("\u13a0.log", "\uab70.log"),
                                  ("\ufb05.log", "st.log"), ("\U00010400.log", "\U00010428.log"),
                                  ("\u00c5/a.log", "\u00e5/b.log")])
def test_full_case_folding_collisions(pair):
    with pytest.raises(TallyLockError, match="collision"):
        paths.validate_paths(list(pair))


def test_kelvin_and_angstrom_signs_are_not_nfc_and_fold_like_their_letters():
    for sign, letter in (("\u212a", "k"), ("\u212b", "\u00e5")):
        assert unicode15.fold(sign) == letter
        with pytest.raises(TallyLockError, match="not NFC"):
            paths.validate_path(f"{sign}.log")


def test_dotless_i_does_not_collide_with_capital_i():
    paths.validate_paths(["\u0131.log", "I.log"])


def test_hangul_composes_and_decomposes():
    assert unicode15.nfc("\u1100\u1161\u11a8") == "\uac01"
    assert unicode15.nfc("\uac00\u11a8") == "\uac01"
    assert unicode15.nfc("\uac01\u11a8") == "\uac01\u11a8"


@pytest.mark.skipif(not UNICODE_15, reason="compares with this Python's own Unicode 15.0.0 data")
def test_every_code_point_matches_python_312():
    for code in range(0x110000):
        if 0xD800 <= code <= 0xDFFF:
            continue
        char = chr(code)
        assert unicode15.nfc(char) == unicodedata.normalize("NFC", char), hex(code)
        assert unicode15.casefold(char) == char.casefold(), hex(code)


@pytest.mark.skipif(not UNICODE_15, reason="compares with this Python's own Unicode 15.0.0 data")
def test_random_strings_match_python_312():
    codes = [code for code in range(0x110000) if not 0xD800 <= code <= 0xDFFF]
    marks = [chr(code) for code in codes if unicodedata.combining(chr(code))]
    canonical = {chr(code): unicodedata.decomposition(chr(code)) for code in codes}
    canonical = {char: mapping for char, mapping in canonical.items() if mapping and not mapping.startswith("<")}
    parts = [chr(int(part, 16)) for mapping in canonical.values() for part in mapping.split()]
    pool = marks + list(canonical) + parts + list("aeiouAEIOU \u0378") + [chr(code) for code in range(0x1100, 0x1200)]
    pool += ["\uac00", "\uac01", "\ud7a3", "\u0130", "\u00df", "\u03a3", "\u212a"]
    rng = random.Random(2026121601)
    for _ in range(40000):
        text = "".join(rng.choice(pool) for _ in range(rng.randint(1, 8)))
        assert unicode15.nfc(text) == unicodedata.normalize("NFC", text), ascii(text)
        assert unicode15.fold(text) == unicodedata.normalize("NFC", text.casefold()), ascii(text)
