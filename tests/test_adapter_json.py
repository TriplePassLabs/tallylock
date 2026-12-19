"""Strict foreign JSON (build step 2 of 0.2 step 2): BOM, lone surrogates, depth, number bounds and normal form."""
from decimal import Decimal

import pytest

from tallylock.adapters import _json
from tallylock.errors import TallyLockError


def nested(depth: int) -> bytes:
    """A value whose innermost scalar sits at the given depth (the root is depth 0)."""
    return b"[" * depth + b"1" + b"]" * depth


def test_depth_128_is_accepted_and_129_is_refused():
    assert _json.loads(nested(128)) is not None
    with pytest.raises(TallyLockError, match="nesting"):
        _json.loads(nested(129))
    with pytest.raises(TallyLockError):
        _json.loads(nested(100000))


def test_lone_surrogates_are_refused_in_values_and_keys_but_pairs_pass():
    for text in (b'["\\ud800"]', b'{"\\udc00":1}', b'"a\\udfffb"', b'[{"k":["\\ud83d"]}]'):
        with pytest.raises(TallyLockError, match="surrogate"):
            _json.loads(text)
    assert _json.loads(b'"\\ud83d\\ude00"') == "\U0001F600"


def test_a_byte_order_mark_is_refused():
    with pytest.raises(TallyLockError, match="byte order mark"):
        _json.loads(b"\xef\xbb\xbf[1]")
    with pytest.raises(TallyLockError, match="byte order mark"):
        _json.loads_lines(b"\xef\xbb\xbf[1]\n[2]\n")


def test_number_tokens_are_bounded_and_exact():
    assert _json.loads(b"0.1") == Decimal("0.1") and _json.loads(b"[1e60]") == [Decimal("1e60")]
    assert _json.loads(b"1" + b"0" * 60) == 10 ** 60
    for text in (b"1e61", b"1e-61", b"1" + b"0" * 61, b"-1" + b"0" * 61, b"0." + b"0" * 399 + b"1",
                 b"NaN", b"Infinity", b"-Infinity", b"[1e999]"):
        with pytest.raises(TallyLockError):
            _json.loads(text)


def test_duplicate_keys_are_refused_at_any_depth():
    with pytest.raises(TallyLockError, match="duplicate"):
        _json.loads(b'{"a":1,"a":2}')
    deep = b'{"x":' * 40 + b'{"a":1,"a":1}' + b"}" * 40
    with pytest.raises(TallyLockError, match="duplicate"):
        _json.loads(deep)


def test_json_lines_skip_blank_lines_and_check_each_line():
    assert _json.loads_lines(b'{"a":1}\n\n  \r\n{"b":2}') == [{"a": 1}, {"b": 2}]
    with pytest.raises(TallyLockError):
        _json.loads_lines(b'{"a":1}\n{"b":\n')


def test_normalized_form_writes_exact_decimals_and_sorts_keys():
    left = _json.normalized(_json.loads(b'{"b": [0.50, 1E2, -0.0], "a": "\\u00e9"}'))
    right = _json.normalized(_json.loads(b'{"a":"\xc3\xa9","b":[0.5,100,0]}'))
    assert left == right == '{"a":"é","b":[0.5,100,0]}'.encode()
    assert _json.normalized(_json.loads(b"[0.51]")) != _json.normalized(_json.loads(b"[0.5]"))
    assert _json.decimal_text(Decimal("1.000")) == "1" and _json.decimal_text(Decimal("1E-5")) == "0.00001"
    assert _json.normalized(_json.loads(nested(128)))[:3] == b"[[["
