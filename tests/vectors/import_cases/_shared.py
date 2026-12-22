"""Helpers shared by the per-profile importer case modules."""
from __future__ import annotations

import copy
import hashlib
import json
import re

from make_import_vectors import Case, dumps, normalized_sha
from tallylock.imports import lock as locks


def lock(profile, case_ids, conditions, *, cost=None, interventions=None, options=None, name="arith regression set"):
    return locks.build(profile, list(case_ids), name, {"conditions": conditions}, cost=cost,
                       interventions=interventions, options=options)


def score(name, test=">=", value="1", source="any"):
    return {"name": name, "source": source, "test": test, "value": value}


def label(name, *values, source="any"):
    return {"name": name, "source": source, "label_in": list(values)}


def cost(basis, scope="task"):
    return {"currency": "USD", "basis": basis, "scope": scope}


def matchers(*items):
    return {"matchers": [dict(item) for item in items]}


def raw_lock(value: dict) -> bytes:
    """A lock written without validation, for the lock-refusal cases."""
    from tallylock import canonical
    return canonical.dumps(value)


def first_object(value, depth: int):
    """The first object at the given depth (the root is 0), walking arrays and objects in order."""
    stack = [(value, 0)]
    while stack:
        item, level = stack.pop(0)
        if isinstance(item, dict) and level == depth:
            return item
        children = item.values() if isinstance(item, dict) else item if isinstance(item, list) else ()
        stack.extend((child, level + 1) for child in children)
    raise ValueError("no object at that depth")


def mark(value, depth: int, payload):
    """A copy of value with key "@@" set to payload on the first object at depth."""
    value = copy.deepcopy(value)
    first_object(value, depth)["@@"] = payload
    return value


def text(value) -> bytes:
    return json.dumps(value, indent=1, ensure_ascii=True).encode("ascii") + b"\n"


def json_negatives(base_lock, value, name_of, other=None, *, row_depth=1):
    """The strict-JSON refusals of check 4 for one base export (value), as the first file.
    name_of is the first file's case-folder name; other holds any second file."""
    other = other or {}
    files = lambda data: {name_of: data, **other}  # noqa: E731
    dup = text(mark(value, row_depth, "@@DUP@@")).replace(b'"@@": "@@DUP@@"', b'"twin": 1,\n "twin": 2')
    nested = {"k": "@@DUP@@"}
    for _ in range(40 - (row_depth + 1)):
        nested = {"k": nested}
    deep_dup = text(mark(value, row_depth, nested)).replace(b'"k": "@@DUP@@"', b'"twin": 1, "twin": 2')
    too_deep = "@@VALUE@@"
    for _ in range(129 - row_depth - 1):
        too_deep = [too_deep]
    deep = text(mark(value, row_depth, too_deep)).replace(b'"@@VALUE@@"', b"1")
    at_limit = "@@VALUE@@"
    for _ in range(128 - row_depth - 1):
        at_limit = [at_limit]
    limit = text(mark(value, row_depth, at_limit)).replace(b'"@@VALUE@@"', b"1")
    lone = text(mark(value, row_depth, "@@SURR@@")).replace(b'"@@SURR@@"', b'"\\ud800"')
    nan = text(mark(value, row_depth, "@@NAN@@")).replace(b'"@@NAN@@"', b"NaN")
    big = text(mark(value, row_depth, "@@BIG@@")).replace(b'"@@BIG@@"', b"1e61")
    yield Case(f"neg-duplicate-key-depth-{row_depth}", base_lock, files(dup), "failed", "import_malformed_json")
    yield Case("neg-duplicate-key-depth-40", base_lock, files(deep_dup), "failed", "import_malformed_json")
    yield Case("neg-depth-129", base_lock, files(deep), "failed", "import_malformed_json")
    yield Case("pos-depth-128-unknown-key", base_lock, files(limit), "completed")
    yield Case("neg-lone-surrogate", base_lock, files(lone), "failed", "import_malformed_json")
    yield Case("neg-nan", base_lock, files(nan), "failed", "import_malformed_json")
    yield Case("neg-number-out-of-range", base_lock, files(big), "failed", "import_malformed_json")
    yield Case("neg-bom", base_lock, files(b"\xef\xbb\xbf" + text(value)), "failed", "import_malformed_json")
    yield Case("neg-not-json", base_lock, files(text(value)[:-3]), "failed", "import_malformed_json")
    yield Case("neg-not-utf8", base_lock, files(text(value).replace(b"[", b"[\xff", 1)), "failed",
               "import_malformed_json")


def replay(base_lock, value, name_of, other=None):
    """Replay cases of R-11 that every profile shares: bytes (check 3) and normalized form (check 12)."""
    other = other or {}
    data = text(value)
    prior_files = {"files": [hashlib.sha256(data).hexdigest()]}
    prior_norm = {"files": ["0" * 64], "normalized": [normalized_sha(base_lock, data)]}
    yield Case("replay-same-bytes", base_lock, {name_of: data, **other}, "failed", "import_duplicate_export",
               prior=prior_files)
    pretty = json.dumps(value, indent=4, ensure_ascii=False).encode() + b"\n"
    yield Case("replay-pretty-printed", base_lock, {name_of: pretty, **other}, "failed", "import_duplicate_export",
               prior=prior_norm)
    reordered = json.dumps(reorder(value), separators=(",", ":"), ensure_ascii=True).encode()
    yield Case("replay-keys-reordered", base_lock, {name_of: reordered, **other}, "failed", "import_duplicate_export",
               prior=prior_norm)
    if other:
        second_name, second = next(iter(other.items()))
        yield Case("replay-second-file-equal-imports", base_lock, {name_of: data, second_name: second}, "completed",
                   prior={"files": [hashlib.sha256(second).hexdigest()]})


# This number stands for the long decimal of a case, because a Python float cannot hold one.
LONG = 0.987654


def _long(case: tuple, digits: str) -> tuple:
    case_lock, files = case
    return case_lock, {name: data.replace(b"0.987654", digits.encode()) for name, data in files.items()}


def long_decimals(costed: tuple, counted: tuple, plain: tuple, *, exact: bool = False):
    """How a profile writes a decimal of more than 28 digits. The five profiles of 0.2 round it to 28 significant
    digits, half to even, before they look at it again, as 0.2.0 did; the three of 0.3 (exact) keep every digit. Each
    argument is (lock, files) with LONG in it: as the cost of a locked case, as the value of a matcher that asks for
    0.1, and anywhere."""
    tenth = "0.1" + "0" * 29
    yield Case("pos-cost-31-digits", *_long(costed, tenth + "1"), "completed", notes=["the cost is 0.1"])
    yield Case("pos-cost-31-digits-near-18-places", *_long(costed, "0.1234567890123456779999999999999"), "completed",
               notes=["the cost is 0.123456789012345678 either way"])
    if exact:
        yield Case("pos-cost-31-digits-over-18-places", *_long(costed, "0.1234567890123456785000000000001"), "completed",
                   notes=["rounded once, from the exact value: 0.123456789012345679"])
    else:
        yield Case("neg-cost-28-digits-over-18-places", *_long(costed, "0.1234567890123456785000000000001"), "failed",
                   "import_bad_cost", notes=["28 digits leave 0.1234567890123456785, which has 19 places"])
    yield Case("pos-matcher-31-digits", *_long(counted, tenth + "1"), "completed",
               notes=["the value is not 0.1, so nothing matches" if exact else "the value reads as 0.1, so the matcher counts it"])
    yield Case("pos-matcher-31-digits-zeros", *_long(counted, tenth + "0"), "completed", notes=["the value is 0.1"])
    (case_lock, first), (_, second) = _long(plain, tenth + "1"), _long(plain, tenth + "2")
    prior = {"files": ["0" * 64], "normalized": [normalized_sha(case_lock, first["1-export.json"])]}
    yield Case("replay-31st-digit-differs", case_lock, second, *(
        ("completed",) if exact else ("failed", "import_duplicate_export")), prior=prior)
    _, third = _long(plain, "0.1" + "0" * 26 + "1")
    yield Case("replay-28th-digit-differs", case_lock, third, "completed", prior=prior)


LIMIT = 10_000_000


def separators(data: bytes) -> int:
    """The commas and opening brackets outside strings, counted the plain way."""
    return len(re.findall(rb"[,\[{]", re.sub(rb'"(?:[^"\\]|\\.)*"', b"", data)))


def many_separators(base_lock, name_of, data: bytes, *, at_limit: bool = False):
    """The limit on values of the 0.3 profiles (1.4.5 there), for a file that holds "@@MANY@@" where any value may be."""
    def fill(value: bytes, char: str, count: int):
        return {name_of: data.replace(b'"@@MANY@@"', value)}, {"file": name_of, "expand": ["@@MANY@@", char, count]}
    fixed = separators(data) + 1
    files, recipe = fill(b"[@@MANY@@0]", "0,", LIMIT - fixed + 1)
    yield Case("neg-over-10-million-separators", base_lock, files, "failed", "import_too_large", recipe=recipe)
    yield Case("neg-over-10-million-separators-not-json", base_lock, {name_of: b"@@MANY@@"}, "failed",
               "import_too_large", recipe={"file": name_of, "expand": ["@@MANY@@", "[", LIMIT + 1]},
               notes=["the count comes before the file is read as JSON"])
    yield Case("neg-10-million-separators-not-json", base_lock, {name_of: b"@@MANY@@"}, "failed",
               "import_malformed_json", recipe={"file": name_of, "expand": ["@@MANY@@", "[", LIMIT]})
    files, recipe = fill(rb'"\\\"@@MANY@@\\"', ",[{", LIMIT // 3 + 1)
    yield Case("pos-separators-in-a-string", base_lock, files, "completed", recipe=recipe)
    if at_limit:
        # An empty array is one bracket, and one comma more for each but the last.
        files, recipe = fill(b"[@@MANY@@[]]" if fixed % 2 else b"[0,@@MANY@@[]]", "[],", (LIMIT - fixed - 1) // 2)
        assert separators(files[name_of]) + 2 * recipe["expand"][2] == LIMIT
        yield Case("pos-10-million-separators", base_lock, files, "completed", recipe=recipe)


def reorder(value):
    if isinstance(value, dict):
        return {key: reorder(value[key]) for key in sorted(value, reverse=True)}
    if isinstance(value, list):
        return [reorder(item) for item in value]
    return value


def many_keys(row: dict, count: int = 70) -> dict:
    return {**row, **{f"zz-extra-{index:03d}": index for index in range(count)}}


__all__ = ["Case", "LONG", "cost", "dumps", "json_negatives", "label", "lock", "long_decimals", "many_keys",
           "many_separators", "mark", "matchers", "normalized_sha", "raw_lock", "reorder", "replay", "score", "text"]
