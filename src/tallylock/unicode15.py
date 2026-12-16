"""Unicode 15.0.0 NFC and full case folding, identical on every supported Python.

Python 3.11 to 3.14 carry Unicode 14.0 to 16.0, so unicodedata and str.casefold differ between them
for characters added in those versions. Protocol v1 paths follow Unicode 15.0.0 everywhere, so this
module applies the tables in data/unicode15.json, written from Python 3.12 by
tests/vectors/make_casefold_table.py. A code point unassigned in 15.0.0 has no entry and so is left
unchanged, a starter that never composes.
"""
from __future__ import annotations

from importlib import resources
import json

_DATA = json.loads(resources.files("tallylock").joinpath("data/unicode15.json").read_bytes())
VERSION = _DATA["version"]
_FOLD = {code: "".join(map(chr, mapping)) for code, *mapping in _DATA["fold"]}
_CLASS = {code: value for first, last, value in _DATA["combining"] for code in range(first, last + 1)}
_ONE_LEVEL = {code: mapping for code, *mapping in _DATA["decomposition"]}
_COMPOSE = {(first, second): code for first, second, code in _DATA["composition"]}
_S_BASE, _L_BASE, _V_BASE, _T_BASE = 0xAC00, 0x1100, 0x1161, 0x11A7
_L_COUNT, _V_COUNT, _T_COUNT = 19, 21, 28
_N_COUNT = _V_COUNT * _T_COUNT
_S_COUNT = _L_COUNT * _N_COUNT


def _full(code: int) -> list[int]:
    return [part for item in _ONE_LEVEL[code] for part in (_full(item) if item in _ONE_LEVEL else [item])]


_DECOMPOSE = {code: _full(code) for code in _ONE_LEVEL}


def _decompose(text: str) -> list[int]:
    """Canonical decomposition followed by the canonical ordering of each run of nonstarters."""
    out: list[int] = []
    for char in text:
        code = ord(char)
        index = code - _S_BASE
        if 0 <= index < _S_COUNT:
            out.append(_L_BASE + index // _N_COUNT)
            out.append(_V_BASE + index % _N_COUNT // _T_COUNT)
            if index % _T_COUNT:
                out.append(_T_BASE + index % _T_COUNT)
        else:
            out.extend(_DECOMPOSE.get(code, (code,)))
    start = 0
    while start < len(out):
        if not _CLASS.get(out[start], 0):
            start += 1
            continue
        end = start
        while end < len(out) and _CLASS.get(out[end], 0):
            end += 1
        out[start:end] = sorted(out[start:end], key=lambda item: _CLASS[item])
        start = end
    return out


def _pair(first: int, second: int) -> int | None:
    if 0 <= first - _L_BASE < _L_COUNT and 0 <= second - _V_BASE < _V_COUNT:
        return _S_BASE + ((first - _L_BASE) * _V_COUNT + second - _V_BASE) * _T_COUNT
    if 0 <= first - _S_BASE < _S_COUNT and not (first - _S_BASE) % _T_COUNT and 0 < second - _T_BASE < _T_COUNT:
        return first + second - _T_BASE
    return _COMPOSE.get((first, second))


def nfc(text: str) -> str:
    """Unicode 15.0.0 Normalization Form C."""
    if text.isascii():
        return text
    out: list[int] = []
    starter = None
    last_class = 0
    for code in _decompose(text):
        value = _CLASS.get(code, 0)
        # A character composes with the last starter unless a character between them has class 0
        # or a class at least its own; after canonical ordering the last one between decides.
        if starter is not None and (len(out) - 1 == starter or 0 < last_class < value):
            composite = _pair(out[starter], code)
            if composite is not None:
                out[starter] = composite
                continue
        if value:
            last_class = value
        else:
            starter, last_class = len(out), 0
        out.append(code)
    return "".join(map(chr, out))


def casefold(text: str) -> str:
    """Unicode 15.0.0 full case folding, one code point at a time, as Python 3.12's str.casefold."""
    if text.isascii():
        return text.lower()
    return "".join(_FOLD.get(ord(char), char) for char in text)


def fold(text: str) -> str:
    """The protocol v1 collision key: NFC of the full case folding."""
    return nfc(casefold(text))
