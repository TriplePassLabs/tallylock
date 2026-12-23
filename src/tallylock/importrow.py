"""The import row (0.2 step 2, spec 5.1): checks I1 to I8 that bind each case-results artifact to its lock and ledger."""
from __future__ import annotations

import re

import rfc8785

from . import canonical
from .errors import TallyLockError
from .imports import lock as locks


CASE_RESULTS = "tallylock.case-results.v1"
MAX_BYTES = 1024 * 1024
_HEX = re.compile(r"[0-9a-f]{64}\Z")
_FIELDS = {"format", "lock_sha256", "profile", "importer", "source", "verdict", "error", "human", "cost",
           "interventions", "extra_rows", "tool_disagreements", "aggregate"}
_THRESHOLD = re.compile(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]*[1-9])?\Z")
_VERDICTS = ("pass", "fail", "error", "missing")
_ERRORS = ("task_error", "score_missing", "score_ambiguous", "metric_error", "score_not_numeric", "label_missing")
_SAFE = 2**53 - 1


class _Inconsistent(Exception):
    def __init__(self, reason: str, seq: int | None, field: str | None):
        super().__init__(reason)
        self.reason, self.seq, self.field = reason, seq, field


def _int(value, low=0, high=_SAFE) -> bool:
    return type(value) is int and low <= value <= high


def _text(value, limit: int) -> bool:
    from .receipt import text_ok
    return text_ok(value, limit)


def shape_problem(value, lock: dict) -> str | None:
    """I3: the closed shape of spec 1.4, as the name of the first failing field, or None."""
    k, own = lock["set"]["case_count"], lock["profile"] == "deepeval-test-run-v2"
    if not isinstance(value, dict) or set(value) != (_FIELDS | {"tool"} if own else _FIELDS):
        return "case_results"
    if value["format"] != CASE_RESULTS:
        return "format"
    if not (isinstance(value["lock_sha256"], str) and _HEX.match(value["lock_sha256"])):
        return "lock_sha256"
    if value["profile"] not in locks.PROFILES:
        return "profile"
    if not _text(value["importer"], 200):
        return "importer"
    source = value["source"]
    if not isinstance(source, dict) or set(source) != {"files", "declared", "ignored_keys"}:
        return "source"
    files = source["files"]
    if not (isinstance(files, list) and 1 <= len(files) <= 2 and all(
            isinstance(item, dict) and set(item) == {"path", "sha256", "bytes"} and isinstance(item["path"], str)
            and item["path"] != "" and isinstance(item["sha256"], str) and _HEX.match(item["sha256"])
            and _int(item["bytes"]) for item in files)):
        return "source.files"
    declared = source["declared"]
    if not (isinstance(declared, dict) and set(declared) == {"tool_version", "run_ref", "dataset_ref"}
            and all(item is None or _text(item, 256) for item in declared.values())):
        return "source.declared"
    keys = source["ignored_keys"]
    if not (isinstance(keys, list) and len(keys) <= 64 and all(isinstance(item, str) for item in keys)
            and all(a.encode("utf-8") < b.encode("utf-8") for a, b in zip(keys, keys[1:]))):
        return "source.ignored_keys"
    verdict = value["verdict"]
    if not (isinstance(verdict, list) and len(verdict) == k and all(item in _VERDICTS for item in verdict)):
        return "verdict"
    errors = value["error"]
    if not (isinstance(errors, list) and len(errors) == k
            and all((item in _ERRORS) if v == "error" else item is None for item, v in zip(errors, verdict))):
        return "error"
    if not (isinstance(value["human"], list) and len(value["human"]) == k
            and all(isinstance(item, bool) for item in value["human"])):
        return "human"
    cost = value["cost"]
    if (cost is None) != (lock["cost"] is None) or cost is not None and not (
            isinstance(cost, list) and len(cost) == k and all(item is None or isinstance(item, str) for item in cost)):
        return "cost"
    counts = value["interventions"]
    if (counts is None) != (lock["interventions"] is None) or counts is not None and not (
            isinstance(counts, list) and len(counts) == k and all(item is None or _int(item, 0, 1000000)
                                                                   for item in counts)):
        return "interventions"
    for name in ("extra_rows", "tool_disagreements"):
        if not _int(value[name]):
            return name
    aggregate = value["aggregate"]
    if not (isinstance(aggregate, dict) and set(aggregate) == {"numerator", "denominator"}
            and _int(aggregate["numerator"]) and _int(aggregate["denominator"])):
        return "aggregate"
    return _tool_problem(value) if own else None


def _tool_problem(value: dict) -> str | None:
    """The part that only deepeval-test-run-v2 has: DeepEval's own verdict on each case and its metrics."""
    from .imports.deepeval_v2 import MAX_LIMIT, MAX_METRICS, MAX_NAME
    tool, verdict = value["tool"], value["verdict"]
    if not isinstance(tool, dict) or set(tool) != {"success", "metrics", "case_metrics"}:
        return "tool"
    said, metrics, used = tool["success"], tool["metrics"], tool["case_metrics"]
    if not (isinstance(said, list) and len(said) == len(verdict)
            and all(item is None or isinstance(item, bool) and word != "missing" for item, word in zip(said, verdict))):
        return "tool.success"
    if value["tool_disagreements"] != sum(item is not None and item != (word == "pass") for item, word in zip(said, verdict)):
        return "tool_disagreements"
    if metrics is None and used is None:
        return None
    if not (isinstance(metrics, list) and len(metrics) <= MAX_METRICS and all(
            isinstance(item, dict) and set(item) == {"name", "threshold", "flaky"} and isinstance(item["name"], str)
            and len(item["name"]) <= MAX_NAME and isinstance(item["flaky"], bool) and (item["threshold"] is None or isinstance(
                item["threshold"], str) and len(item["threshold"]) <= MAX_LIMIT and _THRESHOLD.match(item["threshold"])) for item in metrics)):
        return "tool.metrics"
    order = [(item["name"].encode("utf-8", "surrogatepass"), item["threshold"] or "", item["flaky"]) for item in metrics]
    if any(left >= right for left, right in zip(order, order[1:])):
        return "tool.metrics"
    if not (isinstance(used, list) and len(used) == len(verdict) and all(
            own is None if word == "missing" else isinstance(own, list) and all(_int(place, 0, len(metrics) - 1) for place in own)
            and all(left < right for left, right in zip(own, own[1:])) for own, word in zip(used, verdict))):
        return "tool.case_metrics"
    return None


def cost_ok(text) -> bool:
    """I6: an unsigned decimal below 10^9 with at most 18 fractional digits."""
    return locks.unsigned(text) and int(text.partition(".")[0]) < 10**9


def _parse(data: bytes):
    if len(data) > MAX_BYTES:
        return None
    try:
        value = canonical.loads(data, limit=MAX_BYTES)
        return value if rfc8785.dumps(value) == data else None
    except (TallyLockError, TypeError, ValueError, OverflowError):
        return None


def _sources(result: dict) -> list[dict]:
    inventory = result["inventory"]
    paths = sorted((path for path, entry in inventory.items() if entry["role"] == "import-source"),
                   key=lambda path: path.encode("utf-8"))
    return [{"path": path, "sha256": inventory[path]["sha256"], "bytes": inventory[path]["bytes"]} for path in paths]


def check(manifest: dict, entries: list, results: list, artifacts: list) -> dict:
    """The import row for one plan: results are the attempts' result objects and artifacts their score artifact
    bytes (None when absent), both in seq order. Returns the row and, when consistent, each completed attempt's
    parsed case results by seq."""
    info = manifest["metadata"]["tallylock_plan"]
    row = {"state": "not_an_import_plan", "reason": None, "seq": None, "field": None}
    if "lock" not in info:
        return {**row, "case_results": {}, "identical": []}
    lock = info["lock"]
    try:
        problem = locks.lock_problem(lock)
        if problem is not None:
            # Build note 17: a path stops at the first array, so an array member is named by its array.
            raise _Inconsistent("lock_invalid", None, re.sub(r"\[\d+\].*", "", problem))
        digest = locks.digest(lock)
        k = lock["set"]["case_count"]
        found, seen_files, seen_refs = {}, [], []
        for seq, (entry, result, data) in enumerate(zip(entries, results, artifacts), 1):
            completed = entry["outcome"] == "completed"
            if completed:
                if data is None:
                    raise _Inconsistent("case_results_missing", seq, "score_artifact")
                value = _parse(data)
                problem = "case_results" if value is None else shape_problem(value, lock)
                if problem is not None:
                    raise _Inconsistent("case_results_malformed", seq, problem)
                if value["lock_sha256"] != digest:
                    raise _Inconsistent("case_results_lock", seq, "lock_sha256")
                if value["profile"] != lock["profile"]:
                    raise _Inconsistent("case_results_lock", seq, "profile")
                if value["aggregate"] != {"numerator": value["verdict"].count("pass"), "denominator": k}:
                    raise _Inconsistent("case_results_aggregate", seq, "aggregate")
                if value["cost"] is not None and not all(item is None or cost_ok(item) for item in value["cost"]):
                    raise _Inconsistent("case_results_malformed", seq, "cost")
                if value["interventions"] is not None and any(
                        (count is None) != (verdict == "missing")
                        for count, verdict in zip(value["interventions"], value["verdict"])):
                    raise _Inconsistent("case_results_malformed", seq, "interventions")
            elif data is not None:
                raise _Inconsistent("case_results_unexpected", seq, "score_artifact")
            if completed:
                if value["source"]["files"] != _sources(result):
                    raise _Inconsistent("case_results_source", seq, "source.files")
                first = value["source"]["files"][0]["sha256"]
                run_ref = value["source"]["declared"]["run_ref"]
                if first in seen_files:
                    raise _Inconsistent("case_results_duplicate_source", seq, "source.files")
                if lock["profile"] in locks.RUN_REF_PROFILES and run_ref is not None and run_ref in seen_refs:
                    raise _Inconsistent("case_results_duplicate_source", seq, "source.declared.run_ref")
                seen_files.append(first)
                if run_ref is not None:
                    seen_refs.append(run_ref)
                found[seq] = value
    except _Inconsistent as error:
        return {"state": "inconsistent", "reason": error.reason, "seq": error.seq, "field": error.field,
                "case_results": {}, "identical": []}
    return {**row, "state": "consistent", "case_results": found, "identical": identical(found)}


def identical(found: dict) -> list[dict]:
    """identical_case_results (5.3): completed attempts whose verdict, cost and interventions columns all equal an
    earlier completed attempt's, with the earliest such seq. A disclosure, never a failure."""
    out, earlier = [], []
    for seq in sorted(found):
        columns = (found[seq]["verdict"], found[seq]["cost"], found[seq]["interventions"])
        same = next((other for other, value in earlier if value == columns), None)
        if same is not None:
            out.append({"seq": seq, "same_as": same})
        earlier.append((seq, columns))
    return out


FAILED = "The import row failed its check, so TallyLock did not check the claims built on these exports."


def trust(lock: dict, consistent: bool) -> list[str]:
    """Trust sentences 1 to 3 of the spec; the caller adds the completeness sentence. Sentence 1 says what was
    checked, so a row that is not consistent gets FAILED in its place (build note 16)."""
    first = FAILED if not consistent else (
        f"These numbers come from exports in the format of {locks.PROFILES[lock['profile']]['tool']}. TallyLock "
        "checked that each export was committed with its attempt and that the claim math is right.")
    return [first,
            "It did not check that the tool's scores, costs or human-intervention records are true.",
            "Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost "
            "and needing a human."]


def committed_lock(lock: dict) -> dict:
    digest = locks.digest(lock)
    return {"name": lock["set"]["name"], "case_count": lock["set"]["case_count"], "tool_ref": lock["set"]["tool_ref"],
            "content_sha256": lock["set"]["content_sha256"], "lock8": digest[:8], "profile": lock["profile"],
            "note": "Committed in the plan (consistent with this file's hashes; not proof they are true)."}
