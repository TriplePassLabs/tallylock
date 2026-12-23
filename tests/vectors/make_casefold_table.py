"""Write the pinned Unicode 15.0.0 tables: web/verify/casefold.js and src/tallylock/data/unicode15.json.

Protocol v1 path collisions compare the NFC of the full case folding of each path, by the data of
Unicode 15.0.0 (Python 3.12's unicodedata and str.casefold). Python 3.11 to 3.14 carry Unicode 14.0
to 16.0 and JavaScript engines carry their own version, so neither side may use its built-in data
as is. This script writes both tables from Python 3.12:

- casefold.js: the folding and the code points unassigned in 15.0.0, for the browser verifier,
  which normalizes only the runs of assigned code points with the engine's own NFC. The numbers are
  packed as steps, because this one table was an eighth of the page; the file unpacks them itself, and
  fails when their check sum is wrong.
- unicode15.json: the folding, the canonical combining classes, the canonical decompositions and
  the primary composites, for the pure Python NFC in src/tallylock/unicode15.py.

Run it in the worker: bash .planning/worker.sh script tests/vectors/make_casefold_table.py
"""
from __future__ import annotations

import json
from pathlib import Path
import sys
import unicodedata

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT/"web"/"verify"/"casefold.js"
PY_OUT = ROOT/"src"/"tallylock"/"data"/"unicode15.json"
VERSION = "15.0.0"
WIDTH = 140
CODES = [code for code in range(0x110000) if not 0xD800 <= code <= 0xDFFF]


def folds() -> list[tuple[int, str]]:
    """Every code point whose str.casefold() differs from itself, with that folding."""
    return [(code, chr(code).casefold()) for code in CODES if chr(code).casefold() != chr(code)]


def unassigned() -> list[list[int]]:
    """Inclusive [first, last] ranges of general category Cn."""
    ranges: list[list[int]] = []
    for code in range(0x110000):
        if unicodedata.category(chr(code)) != "Cn":
            continue
        if ranges and ranges[-1][1] == code - 1:
            ranges[-1][1] = code
        else:
            ranges.append([code, code])
    return ranges


def runs(items: list[tuple[int, str]]) -> list[list[int]]:
    """[first, count, step, distance] for each stretch of code points, 1 or 2 apart, that fold to one character each
    at the same distance. Everything else is a stretch of one."""
    rows: list[list[int]] = []
    for code, text in items:
        distance = ord(text) - code
        if rows:
            first, count, step, same = rows[-1]
            if distance == same and (code - first in (1, 2) if count == 1 else code == first + count*step):
                rows[-1] = [first, count + 1, code - first if count == 1 else step, same]
                continue
        rows.append([code, 1, 1, distance])
    return rows


def steps(numbers: list[int]) -> list[int]:
    """The distance of each number from the one before it, the first from 0."""
    return [number - before for before, number in zip([0, *numbers], numbers)]


def combining_classes() -> list[list[int]]:
    """Inclusive [first, last, class] ranges of nonzero canonical combining class."""
    ranges: list[list[int]] = []
    for code in CODES:
        value = unicodedata.combining(chr(code))
        if not value:
            continue
        if ranges and ranges[-1][1] == code - 1 and ranges[-1][2] == value:
            ranges[-1][1] = code
        else:
            ranges.append([code, code, value])
    return ranges


def decompositions() -> list[list[int]]:
    """[code, *mapping] for every one-level canonical decomposition (Hangul syllables are algorithmic)."""
    rows = []
    for code in CODES:
        mapping = unicodedata.decomposition(chr(code))
        if mapping and not mapping.startswith("<"):
            rows.append([code, *(int(part, 16) for part in mapping.split())])
    return rows


def compositions() -> list[list[int]]:
    """[first, second, composite] for every primary composite.

    A two-code-point canonical decomposition is a composition pair exactly when NFC keeps the
    composite, because NFC(first + second) equals NFC(composite) and excluded characters never
    appear in NFC.
    """
    return [[first, second, code] for code, *mapping in decompositions() if len(mapping) == 2
            for first, second in [mapping] if unicodedata.normalize("NFC", chr(code)) == chr(code)]


def _rows(items: list[str]) -> str:
    """Items with a comma after each, in lines of at most WIDTH characters."""
    lines = [" "]
    for item in items:
        if len(lines[-1]) + len(item) + 2 > WIDTH:
            lines.append(" ")
        lines[-1] += f" {item}," if lines[-1] == " " else f"{item},"
    return "\n".join(lines)


def check_sum(pairs: list[tuple[int, str]], ends: list[int]) -> int:
    """The number that casefold.js must get from both tables, unpacked. The modulus is the largest prime under 2**32:
    one changed number in a table always changes the sum, and every step stays exact in JavaScript."""
    total = 0
    for number in [number for code, text in pairs for number in (code, *map(ord, text))] + ends:
        total = (total*31 + number) % 4294967291
    return total


def render() -> str:
    version = unicodedata.unidata_version
    pairs = folds()
    many = [pair for pair in pairs if len(pair[1]) > 1]
    single = [pair for pair in pairs if len(pair[1]) == 1]
    stretches = runs(single)
    starts = steps([row[0] for row in stretches])
    packed = [f"{start},{count},{step},{distance}" for start, (_, count, step, distance) in zip(starts, stretches)]
    ends = [code for pair in unassigned() for code in pair]
    return (
        f"// Generated by tests/vectors/make_casefold_table.py from Python "
        f"{sys.version_info.major}.{sys.version_info.minor}, Unicode {version}. Do not edit.\n"
        "// FOLD maps a code point to Python's str.casefold() of it, only where that differs.\n"
        "// UNASSIGNED lists inclusive [first, last] ranges of general category Cn, flattened.\n\n"
        f"export const UNICODE_VERSION = '{version}';\n\n"
        "// The foldings to more than one character.\n"
        f"export const FOLD = new Map([\n{_rows([f'[{code},{json.dumps(text)}]' for code, text in many])}\n]);\n\n"
        "// The others in stretches of four numbers: steps from the start of the last stretch, how many code points,\n"
        "// how far apart they are, and how far away their foldings are.\n"
        f"const RUNS = [\n{_rows(packed)}\n];\n"
        "for (let i = 0, first = 0; i < RUNS.length; i += 4) {\n"
        "  first += RUNS[i];\n"
        "  for (let k = 0, code = first; k < RUNS[i + 1]; k++, code += RUNS[i + 2]) FOLD.set(code, String.fromCodePoint(code + RUNS[i + 3]));\n"
        "}\n\n"
        "// UNASSIGNED as the steps from each number to the next.\n"
        "let last = 0;\n"
        f"export const UNASSIGNED = [\n{_rows([str(step) for step in steps(ends)])}\n].map((step) => (last += step));\n\n"
        "// With one wrong number this page could accept a file that the rules refuse. So a damaged copy of this file\n"
        "// fails here, and then no code of the page runs.\n"
        "let sum = 0;\n"
        "const add = (number) => { sum = (sum * 31 + number) % 4294967291; };\n"
        "for (const [code, text] of FOLD) {\n"
        "  add(code);\n"
        "  for (const c of text) add(c.codePointAt(0));\n"
        "}\n"
        "UNASSIGNED.forEach(add);\n"
        f"if (sum !== {check_sum(many + single, ends)}) throw new Error(\"This page's Unicode tables are damaged.\");\n"
    )


def render_python() -> str:
    """One JSON object, one table per line, for src/tallylock/unicode15.py."""
    tables = {
        "version": unicodedata.unidata_version,
        "fold": [[code, *map(ord, text)] for code, text in folds()],
        "combining": combining_classes(),
        "decomposition": decompositions(),
        "composition": compositions(),
    }
    body = ",\n".join(f"{json.dumps(key)}:{json.dumps(value, separators=(',', ':'))}" for key, value in tables.items())
    return "{\n" + body + "\n}\n"


if __name__ == "__main__":
    if unicodedata.unidata_version != VERSION:
        raise SystemExit(f"run this with Unicode {VERSION} (Python 3.12), not {unicodedata.unidata_version}")
    OUT.write_text(render(), encoding="utf-8")
    PY_OUT.write_text(render_python(), encoding="utf-8")
    print(f"wrote {OUT} and {PY_OUT} for Unicode {unicodedata.unidata_version}")
