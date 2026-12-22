"""Strict foreign JSON (build step 2 of 0.2 step 2): BOM, lone surrogates, depth, number bounds and normal form."""
from decimal import Decimal
import hashlib
import random

import pytest
import rfc8785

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


def plain(value, exact: bool) -> str:
    """The normalized form written the obvious way, whole and recursive: the reference for the version in pieces."""
    if isinstance(value, _json.Constant):
        return value.name
    if value is None or isinstance(value, (bool, str)):
        return rfc8785.dumps(value).decode()
    if isinstance(value, (int, Decimal)):
        return _json.decimal_text(value, exact=exact)
    if isinstance(value, list):
        return "[" + ",".join(plain(item, exact) for item in value) + "]"
    keys = sorted(value, key=lambda key: key.encode("utf-16-be"))
    return "{" + ",".join(f"{plain(key, exact)}:{plain(value[key], exact)}" for key in keys) + "}"


def anything(rng, depth=0):
    """A random JSON value, empty and wide containers and hostile keys included."""
    kind = rng.randrange(10 if depth < 6 else 7)
    if kind < 7:
        return rng.choice([None, True, False, 0, -7, 10**40, Decimal("-0.0"), Decimal("1e60"), Decimal("0.10"), Decimal("0.1" + "0" * 29 + "1"), "", "é\n",
                           "\ufb01", "\U0001F600", '"\\\u0001', _json.Constant("NaN"), _json.Constant("-Infinity")])
    size = rng.choice([0, 1, 2, 3, 40])
    if kind == 7:
        return [anything(rng, depth + 1) for _ in range(size)]
    return {rng.choice(["", "a", "é", "\ufb01", "\U0001F600", "\n"]) + str(rng.randrange(99)): anything(rng, depth + 1)
            for _ in range(size)}


@pytest.mark.parametrize("exact", [False, True])
def test_normalized_form_in_pieces_equals_the_form_written_whole(exact):
    rng = random.Random(20261222)
    values = [anything(rng) for _ in range(3000)] + [[[]], {"": {}}, [{}, []], list(range(10000)), "x" * 10000]
    values.append(_json.loads(nested(128)))
    whole = [plain(value, exact).encode() for value in values]
    assert max(map(len, whole)) > 30000
    for value, form in zip(values, whole):
        assert _json.normalized(value, exact=exact) == form
        assert _json.normalized_sha256([value], exact=exact) == hashlib.sha256(form).hexdigest()
        for limit in (0, len(form) - 1, len(form)):
            assert _json.normalized(value, exact=exact, limit=limit) == (form if limit == len(form) else None)
    assert _json.normalized_sha256(values, exact=exact) == hashlib.sha256(b"\n".join(whole)).hexdigest()
    assert _json.normalized_sha256([]) == hashlib.sha256(b"").hexdigest()


def test_a_file_with_two_faults_still_names_the_last_one():
    """0.2 looked at the last member of an array or object first, and the message says which fault it met."""
    deep, broken = nested(129), b'"\\ud800"'
    for text, words in ((b"[" + deep + b"," + broken + b"]", "surrogate"), (b"[" + broken + b"," + deep + b"]", "nesting"),
                        (b'{"a":' + deep + b',"b":' + broken + b"}", "surrogate"),
                        (b'{"a":' + deep + b',"\\ud800":1}', "surrogate"),
                        (b'{"a":' + broken + b',"b":[' + deep + b"]}", "nesting")):
        with pytest.raises(TallyLockError, match=words):
            _json.loads(text)


def separators(data: bytes) -> int:
    """The commas and opening brackets outside strings, one byte at a time."""
    found, inside, escaped = 0, False, False
    for byte in data:
        if inside:
            inside, escaped = escaped or byte != ord('"'), not escaped and byte == ord("\\")
        elif byte == ord('"'):
            inside = True
        else:
            found += byte in b",[{"
    return found


def test_separators_are_counted_outside_strings_in_any_bytes():
    rng = random.Random(20261222)
    samples = [bytes(rng.choices(b'",[{\\a\n\xff', k=rng.randrange(40))) for _ in range(20000)]
    samples += [b"", b'"', b'"\\', b'"\\"', b"[" * 9, b'"' + b'\\"' * 100000 + b",", b'"' * 100001 + b"," * 9, b'"a,b"' * 9]
    assert len({separators(data) for data in samples}) > 9
    for data in samples:
        found = separators(data)
        assert not _json.separators_over(data, found)
        assert found == 0 or _json.separators_over(data, found - 1)
