"""Bounded strict JSON reading for foreign files that may carry decimals."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import io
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
    """Depth at most 128 (the root is 0) and no lone surrogate in any string or key, without recursion."""
    stack = [(value, 0)]
    while stack:
        item, depth = stack.pop()
        if depth > MAX_DEPTH:
            _fail(f"JSON nesting exceeds {MAX_DEPTH} levels")
        if isinstance(item, str):
            if _SURROGATE.search(item):
                _fail("JSON strings must not hold lone surrogates")
        elif isinstance(item, dict):
            for key, child in item.items():
                if _SURROGATE.search(key):
                    _fail("JSON strings must not hold lone surrogates")
                stack.append((child, depth + 1))
        elif isinstance(item, list):
            stack.extend((child, depth + 1) for child in item)


def loads(data: bytes, *, constants: bool = False):
    """Strict JSON: UTF-8 without BOM, no duplicate keys, no lone surrogates, no NaN or Infinity, depth at most 128,
    numbers finite with at most 400 characters and an adjusted exponent of at most 60. Decimals stay exact.
    With constants, the tokens NaN, Infinity and -Infinity are read as Constant values."""
    if data.startswith(_BOM):
        _fail("JSON must not start with a byte order mark")
    try:
        text = data.decode("utf-8")
        value = json.loads(text, parse_float=_decimal, parse_int=_integer,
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
    """JSON Lines: each nonempty line is one strict JSON value; lines holding only whitespace are skipped."""
    if data.startswith(_BOM):
        _fail("JSON must not start with a byte order mark")
    values = []
    for line in io.BytesIO(data):
        if line.strip(b" \t\r\n"):
            values.append(loads(line))
    return values


def decimal_text(value) -> str:
    """The canonical decimal spelling of an exact number: no exponent, no trailing fractional zeros, 0 for zero."""
    if isinstance(value, int) and not isinstance(value, bool):
        return str(value)
    if value.is_zero():
        return "0"
    sign, digits, exponent = value.as_tuple()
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


def normalized(value) -> bytes:
    """RFC 8785 strings, key order and whitespace, but every number written as the canonical decimal of its exact
    value, so two different decimals never collide and two spellings of one value always do."""
    out = []
    stack = [value]
    while stack:
        item = stack.pop()
        if isinstance(item, bytes):
            out.append(item)
        elif item is None:
            out.append(b"null")
        elif item is True:
            out.append(b"true")
        elif item is False:
            out.append(b"false")
        elif isinstance(item, Constant):
            out.append(item.name.encode("ascii"))
        elif isinstance(item, (int, Decimal)):
            out.append(decimal_text(item).encode("ascii"))
        elif isinstance(item, str):
            out.append(rfc8785.dumps(item))
        elif isinstance(item, list):
            parts = [b"["]
            for index, child in enumerate(item):
                if index:
                    parts.append(b",")
                parts.append(child)
            parts.append(b"]")
            stack.extend(reversed(parts))
        else:
            keys = sorted(item, key=lambda key: key.encode("utf-16-be"))
            parts = [b"{"]
            for index, key in enumerate(keys):
                if index:
                    parts.append(b",")
                parts.extend((rfc8785.dumps(key), b":", item[key]))
            parts.append(b"}")
            stack.extend(reversed(parts))
    return b"".join(out)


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
