"""Bounded strict JSON reading for foreign files that may carry decimals."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Context, Decimal, InvalidOperation
import hashlib
import io
from itertools import islice
import json
from pathlib import Path
import re

import rfc8785

from ..errors import TallyLockError


MAX_DEPTH = 128
MAX_NUMBER_TEXT = 400
MAX_EXPONENT = 60
_BOM = b"\xef\xbb\xbf"
_SURROGATE = re.compile("[\ud800-\udfff]")
# A string of any bytes: from a quote to the next one that no backslash escapes, or to the end of the file.
_STRING = re.compile(rb'"[^"\\]*+(?:\\.[^"\\]*+)*+(?:"|\\?\Z)', re.DOTALL)
_TWENTY_EIGHT = Context(prec=28)


@dataclass(frozen=True)
class Constant:
    """NaN, Infinity or -Infinity: not JSON, but some tools write them. Read only where a caller asks for it."""
    name: str


def _fail(message: str):
    raise TallyLockError(message)


def _decimal(text: str) -> Decimal:
    if len(text) > MAX_NUMBER_TEXT:
        _fail("JSON number is out of range")
    try:
        value = Decimal(text)
    except InvalidOperation:
        _fail("invalid JSON number")
    if not value.is_finite() or abs(value.adjusted()) > MAX_EXPONENT:
        _fail("JSON number is out of range")
    return value


def _integer(text: str) -> int:
    # Integer tokens get the same bounds as decimals: at most 400 characters, adjusted exponent at most 60.
    digits = text.lstrip("-")
    if len(text) > MAX_NUMBER_TEXT or len(digits) - 1 > MAX_EXPONENT:
        _fail("JSON number is out of range")
    return int(text)


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            _fail(f"duplicate JSON key: {key!r}")
        result[key] = value
    return result


def _check_tree(value) -> None:
    """Depth at most 128 (the root is 0) and no lone surrogate in any string or key, without recursion. One iterator
    is held for each open level, never a list of a level's values. The last member comes first, as in 0.2, so a file
    with two faults still names the same one."""
    levels = [iter((value,))]
    while levels:
        for item in levels[-1]:
            if len(levels) > MAX_DEPTH + 1:
                _fail(f"JSON nesting exceeds {MAX_DEPTH} levels")
            if isinstance(item, str):
                if _SURROGATE.search(item):
                    _fail("JSON strings must not hold lone surrogates")
            elif isinstance(item, dict):
                if any(_SURROGATE.search(key) for key in item):
                    _fail("JSON strings must not hold lone surrogates")
                levels.append(reversed(item.values()))
                break
            elif isinstance(item, list):
                levels.append(reversed(item))
                break
        else:
            levels.pop()


def separators_over(data: bytes, limit: int) -> bool:
    """Whether data holds more than limit commas and opening brackets outside strings. It needs no memory, so a file can
    be refused before it is parsed: every value but the first has a separator of its own."""
    found = sum(map(data.count, (b",", b"[", b"{")))
    for string in _STRING.finditer(data) if found > limit else ():
        found -= sum(map(string[0].count, (b",", b"[", b"{")))
        if found <= limit:
            break
    return found > limit


def loads(data: bytes, *, constants: bool = False):
    """Strict JSON: UTF-8 without BOM, no duplicate keys, no lone surrogates, no NaN or Infinity, depth at most 128,
    numbers finite with at most 400 characters and an adjusted exponent of at most 60. Decimals stay exact.
    With constants, the tokens NaN, Infinity and -Infinity are read as Constant values."""
    if data.startswith(_BOM):
        _fail("JSON must not start with a byte order mark")
    try:
        value = json.loads(data.decode("utf-8"), parse_float=_decimal, parse_int=_integer,
                           parse_constant=Constant if constants else (
                               lambda name: _fail(f"JSON constant {name} is not permitted")),
                           object_pairs_hook=_object)
    except TallyLockError:
        raise
    except (UnicodeDecodeError, RecursionError, ValueError) as error:
        raise TallyLockError("invalid JSON") from error
    _check_tree(value)
    return value


def loads_lines(data: bytes) -> list:
    """JSON Lines: each nonempty line is one strict JSON value; lines holding only whitespace are skipped. The error of a
    line has its number."""
    if data.startswith(_BOM):
        _fail("JSON must not start with a byte order mark")
    values = []
    for number, line in enumerate(io.BytesIO(data), 1):
        if line.strip(b" \t\r\n"):
            try:
                values.append(loads(line))
            except TallyLockError as error:
                error.line = number
                raise
    return values


def loads_whole_or_lines(data: bytes) -> tuple[list, bool]:
    """One value over several lines, or one value per line; and whether it was one per line. When both fail, the first two
    lines say what the file was meant to be, and the error is the one of that reading."""
    try:
        return [loads(data)], False
    except TallyLockError as error:
        whole = TallyLockError(error.message)  # The error itself holds the whole text.
        if isinstance(error.__cause__, json.JSONDecodeError):
            whole.line = min(error.__cause__.lineno, data.rstrip().count(b"\n") + 1)
    try:
        return loads_lines(data), True
    except TallyLockError as error:
        raise error if _has_lines(data) else whole


def _has_lines(data: bytes) -> bool:
    """Whether one of the first two lines that are not blank stands for itself, and is no piece of a longer value."""
    for line in islice((line for line in io.BytesIO(data) if line.strip(b" \t\r\n")), 2):
        try:
            loads(line)
        except TallyLockError as error:
            if error.message == "invalid JSON":
                continue
        return True
    return False


def decimal_text(value, *, exact: bool = False) -> str:
    """The canonical decimal spelling of a number: no exponent, no trailing fractional zeros, 0 for zero. The profiles of
    0.3 write a number exactly. Those of 0.2 round a decimal to 28 significant digits first, half to even, and always
    will: a published profile never changes its results."""
    if isinstance(value, int) and not isinstance(value, bool):
        return str(value)
    if value.is_zero():
        return "0"
    sign, digits, exponent = (value if exact else value.normalize(_TWENTY_EIGHT)).as_tuple()
    text = "".join(map(str, digits))
    kept = text.rstrip("0")
    text, exponent = kept, exponent + len(text) - len(kept)
    if exponent >= 0:
        text = text + "0" * exponent
    else:
        places = -exponent
        text = text.rjust(places + 1, "0")
        text = f"{text[:-places]}.{text[-places:]}"
    return ("-" if sign else "") + text


def _start(value, levels: list, exact: bool) -> bytes:
    """The normalized form of a value that holds no others, or the opening bracket of one that does. The rest of an
    array or object is left on levels: its members, each with the bytes that go before it, and its closing bracket."""
    if value is None:
        return b"null"
    if value is True:
        return b"true"
    if value is False:
        return b"false"
    if isinstance(value, Constant):
        return value.name.encode("ascii")
    if isinstance(value, (int, Decimal)):
        return decimal_text(value, exact=exact).encode("ascii")
    if isinstance(value, str):
        return rfc8785.dumps(value)
    if isinstance(value, list):
        levels.append((((b"," if index else b"", child) for index, child in enumerate(value)), b"]"))
        return b"["
    keys = sorted(value, key=lambda key: key.encode("utf-16-be"))
    levels.append((((b"," * (index > 0) + rfc8785.dumps(key) + b":", value[key]) for index, key in enumerate(keys)), b"}"))
    return b"{"


def _pieces(value, exact: bool):
    """The normalized form of a value in small pieces, in order, holding only the open levels."""
    levels = []
    yield _start(value, levels, exact)
    while levels:
        members, end = level = levels[-1]
        for before, child in members:
            yield before + _start(child, levels, exact)
            if levels[-1] is not level:
                break
        else:
            levels.pop()
            yield end


def _chunks(value, exact: bool):
    """The same bytes in chunks of up to 4096 pieces, so that hashing them is not one call for each piece."""
    pieces = _pieces(value, exact)
    while chunk := b"".join(islice(pieces, 4096)):
        yield chunk


def normalized(value, *, exact: bool = False, limit: int | None = None) -> bytes | None:
    """RFC 8785 strings, key order and whitespace, but every number written as its canonical decimal text, so two
    spellings of one value are equal. None when a limit is given and the form is longer."""
    found = []
    for chunk in _chunks(value, exact):
        found.append(chunk)
        if limit is not None and sum(map(len, found)) > limit:
            return None
    return b"".join(found)


def normalized_sha256(values: list, *, exact: bool = False) -> str:
    """The SHA-256 of the normalized forms of a file's values, joined by line feeds. The form itself can be many times
    the size of the file (1e60 is 61 digits), so it is hashed as it is written and never held."""
    digest = hashlib.sha256()
    for index, value in enumerate(values):
        if index:
            digest.update(b"\n")
        for chunk in _chunks(value, exact):
            digest.update(chunk)
    return digest.hexdigest()


def read_bounded(path, limit: int, what: str) -> bytes:
    path = Path(path)
    try:
        with path.open("rb") as handle:
            data = handle.read(limit + 1)
    except OSError as error:
        raise TallyLockError(f"{what} could not be read: {path.name}") from error
    if len(data) > limit:
        _fail(f"{what} exceeds {limit} bytes")
    return data
