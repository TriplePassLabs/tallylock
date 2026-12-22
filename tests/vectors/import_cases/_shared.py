"""Helpers shared by the per-profile importer case modules."""
from __future__ import annotations

import copy
import hashlib
import json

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


def reorder(value):
    if isinstance(value, dict):
        return {key: reorder(value[key]) for key in sorted(value, reverse=True)}
    if isinstance(value, list):
        return [reorder(item) for item in value]
    return value


def many_keys(row: dict, count: int = 70) -> dict:
    return {**row, **{f"zz-extra-{index:03d}": index for index in range(count)}}


__all__ = ["Case", "cost", "dumps", "json_negatives", "label", "lock", "many_keys", "mark", "matchers", "normalized_sha",
           "raw_lock", "reorder", "replay", "score", "text"]
