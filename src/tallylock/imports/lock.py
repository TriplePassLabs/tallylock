"""The tallylock.lock.v1 object: the locked regression set, pass rule, cost rule and intervention rule of a plan."""
from __future__ import annotations

import hashlib
import re

from .. import canonical
from ..errors import TallyLockError


FORMAT = "tallylock.lock.v1"
MAX_CASES = 10000
_HEX = re.compile(r"[0-9a-f]{64}\Z")
UNSIGNED = r"(?:0|[1-9][0-9]{0,15})(?:\.[0-9]{0,17}[1-9])?"
_UNSIGNED = re.compile(UNSIGNED + r"\Z")
_SIGNED = re.compile(r"-?" + UNSIGNED + r"\Z")
_FIELDS = ("format", "profile", "set", "pass_rule", "cost", "interventions", "options", "tolerance")
_SET = ("name", "tool_ref", "content_sha256", "case_count", "case_ids")
_TESTS = (">=", ">", "<=", "<", "==")
MAX_CASE_ID_BYTES = 128
_MATCHERS = {"span_name": ("equals",), "attribute": ("key", "equals"), "event_name": ("equals",),
             "span_type": ("equals",), "tag": ("equals",), "metadata": ("key", "equals")}


def _profile(tool, sources, labels, matchers, basis, scope, second=None):
    return {"tool": tool, "sources": sources, "labels": labels, "matchers": matchers, "basis": basis,
            "scope": scope, "second": second}


# The "Supports" line of each profile (spec Part 2, summary table in 1.3), plus its optional second input file.
PROFILES = {
    "phoenix-experiment-v1": _profile("Phoenix", ("any", "human", "automated"), True,
                                      ("span_name", "attribute", "event_name"), ("tool_docs", "lock_declared"),
                                      ("task", "task_and_eval"), "import/2-spans.json"),
    "langsmith-runs-v1": _profile("LangSmith", ("any", "human", "automated"), True, ("span_name", "tag", "metadata"),
                                  ("tool_docs", "lock_declared"), ("task",), "import/2-feedback.json"),
    "braintrust-events-v1": _profile("Braintrust", ("any", "human", "automated"), False,
                                     ("span_name", "span_type", "tag", "metadata"), ("tool_docs", "lock_declared"),
                                     ("task", "task_and_eval")),
    "deepeval-test-run-v1": _profile("DeepEval", ("any", "automated"), False, ("tag", "metadata"), ("lock_declared",),
                                     ("task", "task_and_eval")),
    "otlp-json-v1": _profile("OpenTelemetry", ("any",), True, ("span_name", "attribute", "event_name"),
                             ("lock_declared",), ("task",), "import/2-logs.json"),
    # The three profiles of 0.3 (V0.3_IMPORT_PROFILES.md, 1.1).
    "cases-jsonl-v1": _profile("cases JSONL", ("any",), False, ("event_name", "tag", "metadata"),
                               ("tool_docs", "lock_declared"), ("task", "task_and_eval")),
    "inspect-log-v1": _profile("Inspect AI", ("any", "human", "automated"), True, ("event_name", "attribute", "metadata"),
                               ("tool_docs", "lock_declared"), ("task_and_eval",)),
    "promptfoo-results-v1": _profile("promptfoo", ("any", "human", "automated"), False, ("metadata",),
                                     ("tool_docs", "lock_declared"), ("task",)),
    # 0.3.6 (docs/PROTOCOL.md, "The profile deepeval-test-run-v2").
    "deepeval-test-run-v2": _profile("DeepEval", ("any", "automated"), False, ("tag", "metadata"), ("lock_declared",),
                                     ("task", "task_and_eval")),
}
# Profiles whose tool gives each run its own ID, so a repeated run_ref is a replay (R-11, I8).
RUN_REF_PROFILES = ("langsmith-runs-v1", "braintrust-events-v1", "inspect-log-v1", "promptfoo-results-v1")
# The score that is 1 on a pass when `lock new` is given no pass rule.
DEFAULT_PASS_SCORE = {"cases-jsonl-v1": "pass", "promptfoo-results-v1": "success", "deepeval-test-run-v2": "success"}
FIRST_PATH = "import/1-export.json"
DEFAULT_TOLERANCE = {"pass_rate": "0", "cost_per_finished_task": "0", "intervention_rate": "0"}


def _text(value, limit: int) -> bool:
    from ..receipt import text_ok
    return text_ok(value, limit)


def _scalars(value, limit: int) -> bool:
    """A string of 1 to limit scalar values (no lone surrogates); used where the spec says string, not text."""
    return isinstance(value, str) and 1 <= len(value) <= limit and not re.search("[\ud800-\udfff]", value)


def case_id_ok(value) -> bool:
    """1 to 128 bytes as UTF-8, the 1A text rule, no leading or trailing space; compared byte for byte."""
    return _text(value, MAX_CASE_ID_BYTES) and len(value.encode("utf-8")) <= MAX_CASE_ID_BYTES


def case_id_problem(values) -> str | None:
    """The first row whose case ID breaks that rule, and how, in words; None when all are fine."""
    for row, value in enumerate(values, 1):
        if value is None or case_id_ok(value):
            continue
        if not isinstance(value, str) or not value:
            problem = "is empty"
        elif len(value.encode("utf-8", "surrogatepass")) > MAX_CASE_ID_BYTES:
            problem = f"is longer than {MAX_CASE_ID_BYTES} bytes"
        elif value != value.strip():
            problem = "starts or ends with a space"
        else:
            problem = "has a line break or another character that does not print"
        return f"row {row}: the case ID {problem}. Give each case a short name or a number"
    return None


def unsigned(value) -> bool:
    return isinstance(value, str) and _UNSIGNED.match(value) is not None


def signed(value) -> bool:
    return isinstance(value, str) and _SIGNED.match(value) is not None and value != "-0"


def _bytes_between(value, low: int, high: int) -> bool:
    return isinstance(value, str) and low <= len(value.encode("utf-8", "surrogatepass")) <= high and _scalars(value, high)


def _condition_problem(item, support) -> str | None:
    if not isinstance(item, dict):
        return ""
    if set(item) == {"name", "source", "test", "value"}:
        label = False
    elif set(item) == {"name", "source", "label_in"}:
        label = True
    else:
        return ""
    if not _text(item["name"], 200):
        return ".name"
    if item["source"] not in support["sources"]:
        return ".source"
    if label:
        if not support["labels"]:
            return ".label_in"
        values = item["label_in"]
        if not (isinstance(values, list) and 1 <= len(values) <= 32 and all(_scalars(v, 200) for v in values)
                and len(set(values)) == len(values)):
            return ".label_in"
        return None
    if item["test"] not in _TESTS:
        return ".test"
    if not signed(item["value"]):
        return ".value"
    return None


def _matcher_problem(item, support) -> str | None:
    if not isinstance(item, dict) or item.get("field") not in _MATCHERS:
        return ".field"
    if item["field"] not in support["matchers"]:
        return ".field"
    if set(item) != {"field", *_MATCHERS[item["field"]]}:
        return ""
    for name in _MATCHERS[item["field"]]:
        if not _scalars(item[name], 200):
            return f".{name}"
    return None


def lock_problem(lock) -> str | None:
    """The path of the first field that fails the lock table (1.3) or its profile's Supports line, or None."""
    if not isinstance(lock, dict) or set(lock) != set(_FIELDS):
        return "lock"
    if lock["format"] != FORMAT:
        return "lock.format"
    if lock["profile"] not in PROFILES:
        return "lock.profile"
    support = PROFILES[lock["profile"]]
    item = lock["set"]
    if not isinstance(item, dict) or set(item) != set(_SET):
        return "lock.set"
    if not _text(item["name"], 200):
        return "lock.set.name"
    if item["tool_ref"] is not None and not _text(item["tool_ref"], 256):
        return "lock.set.tool_ref"
    if item["content_sha256"] is not None and not (isinstance(item["content_sha256"], str)
                                                   and _HEX.match(item["content_sha256"])):
        return "lock.set.content_sha256"
    ids = item["case_ids"]
    if not (type(item["case_count"]) is int and 1 <= item["case_count"] <= MAX_CASES):
        return "lock.set.case_count"
    if not isinstance(ids, list) or len(ids) != item["case_count"]:
        return "lock.set.case_ids"
    if not all(case_id_ok(value) for value in ids):
        return "lock.set.case_ids"
    encoded = [value.encode("utf-8") for value in ids]
    if any(left >= right for left, right in zip(encoded, encoded[1:])):
        return "lock.set.case_ids"
    rule = lock["pass_rule"]
    if not isinstance(rule, dict) or set(rule) != {"conditions"}:
        return "lock.pass_rule"
    conditions = rule["conditions"]
    if not isinstance(conditions, list) or not 1 <= len(conditions) <= 16:
        return "lock.pass_rule.conditions"
    for index, condition in enumerate(conditions):
        problem = _condition_problem(condition, support)
        if problem is not None:
            return f"lock.pass_rule.conditions[{index}]{problem}"
    cost = lock["cost"]
    if cost is not None:
        if not isinstance(cost, dict) or set(cost) != {"currency", "basis", "scope"}:
            return "lock.cost"
        if cost["currency"] != "USD":
            return "lock.cost.currency"
        if cost["basis"] not in support["basis"]:
            return "lock.cost.basis"
        if cost["scope"] not in support["scope"]:
            return "lock.cost.scope"
    interventions = lock["interventions"]
    if interventions is not None:
        if not isinstance(interventions, dict) or set(interventions) != {"matchers"}:
            return "lock.interventions"
        matchers = interventions["matchers"]
        if not isinstance(matchers, list) or not 1 <= len(matchers) <= 16:
            return "lock.interventions.matchers"
        for index, matcher in enumerate(matchers):
            problem = _matcher_problem(matcher, support)
            if problem is not None:
                return f"lock.interventions.matchers[{index}]{problem}"
    options = lock["options"]
    if lock["profile"] == "otlp-json-v1":
        if not isinstance(options, dict) or set(options) != {"case_id_attribute", "cost_attribute"}:
            return "lock.options"
        if not _bytes_between(options["case_id_attribute"], 1, 255):
            return "lock.options.case_id_attribute"
        if options["cost_attribute"] is not None and not _bytes_between(options["cost_attribute"], 1, 255):
            return "lock.options.cost_attribute"
    elif options != {}:
        return "lock.options"
    tolerance = lock["tolerance"]
    if not isinstance(tolerance, dict) or set(tolerance) != set(DEFAULT_TOLERANCE):
        return "lock.tolerance"
    for name, high in (("pass_rate", 1), ("cost_per_finished_task", 1000), ("intervention_rate", 1)):
        value = tolerance[name]
        if not unsigned(value) or _greater(value, high):
            return f"lock.tolerance.{name}"
    return None


def _greater(text: str, high: int) -> bool:
    whole, _, fraction = text.partition(".")
    return int(whole) > high or (int(whole) == high and fraction != "")


def validate(lock) -> dict:
    problem = lock_problem(lock)
    if problem is not None:
        raise TallyLockError(f"the lock is not valid at {problem}", code=2)
    return lock


def digest(lock) -> str:
    """lock_sha256: the SHA-256 of the canonical lock."""
    return canonical.digest(lock)


def comparison_key(lock) -> str:
    """Part 4: the lock without its tolerance, so only a tolerance change keeps two plans comparable."""
    return canonical.digest({key: value for key, value in lock.items() if key != "tolerance"})


def added_cases(old, new) -> list[str] | None:
    """Spec r3.6: the cases that new has on top of old's. [] when the two are comparable as they stand; None when they are not:
    something else differs than the set, or a case of old is gone, which could hide a drop."""
    if comparison_key(old) == comparison_key(new):
        return []
    known = set(old["set"]["case_ids"])
    added = [case for case in new["set"]["case_ids"] if case not in known]
    rest = [canonical.digest({key: value for key, value in lock.items() if key not in ("tolerance", "set")})
            for lock in (old, new)]
    return added if added and rest[0] == rest[1] and len(added) + len(known) == len(new["set"]["case_ids"]) else None


def rule(lock) -> str | None:
    """The intervention rule digest shown as `rule` in the intervention claim, or None without interventions."""
    return None if lock["interventions"] is None else canonical.digest(lock["interventions"])


def build(profile: str, case_ids, name: str, pass_rule, *, cost=None, interventions=None, options=None,
          tolerance=None, tool_ref=None, content_sha256=None) -> dict:
    """A lock from its parts; case IDs are sorted by UTF-8 bytes and duplicates are refused."""
    if not isinstance(case_ids, list) or not all(isinstance(value, str) for value in case_ids):
        raise TallyLockError("the cases file must hold a JSON array of case ID strings", code=2)
    if len(set(case_ids)) != len(case_ids):
        raise TallyLockError("the cases file names a case ID twice", code=2)
    if len(case_ids) > MAX_CASES:
        raise TallyLockError(f"a lock holds at most {MAX_CASES} cases", code=2)
    lock = {"format": FORMAT, "profile": profile,
            "set": {"name": name, "tool_ref": tool_ref, "content_sha256": content_sha256, "case_count": len(case_ids),
                    "case_ids": sorted(case_ids, key=lambda value: value.encode("utf-8", "surrogatepass"))},
            "pass_rule": pass_rule, "cost": cost, "interventions": interventions,
            "options": {} if options is None else options,
            "tolerance": dict(DEFAULT_TOLERANCE) if tolerance is None else tolerance}
    return validate(lock)


def own_verdict_rule(lock) -> bool:
    """Whether the pass rule is the one that `lock new` writes when none is given."""
    name = DEFAULT_PASS_SCORE.get(lock["profile"])
    return name is not None and lock["pass_rule"]["conditions"] == [{"name": name, "source": "any", "test": "==", "value": "1"}]


def needs(lock) -> str | None:
    """What has to be new enough to read this lock: an older version calls it not valid, because it does not know the profile."""
    return ("This lock needs TallyLock 0.3.6 or later everywhere, and version 2.1.4 or later of the GitHub Action."
            if lock["profile"] == "deepeval-test-run-v2" else None)


def warnings(lock) -> list[str]:
    """Advice that does not make a lock invalid."""
    found = []
    if lock["profile"] in ("deepeval-test-run-v1", "deepeval-test-run-v2"):
        unstable = [value for value in lock["set"]["case_ids"] if re.fullmatch(r"test_case_[0-9]+", value)]
        if unstable:
            found.append(f"{len(unstable)} case {'ID looks' if len(unstable) == 1 else 'IDs look'} like DeepEval's automatic "
                         "names (test_case_N), which depend "
                         "on test order. Set name on each test case or golden so a case keeps its ID.")
    if lock["profile"] == "inspect-log-v1" and set(lock["set"]["case_ids"]) == {
            str(number + 1) for number in range(lock["set"]["case_count"])}:
        found.append("The case IDs look like Inspect's automatic numbers (1, 2, 3), which depend on the order of the "
                     "dataset. Give each sample an id so a case keeps its ID.")
    if lock["profile"] == "promptfoo-results-v1":
        digests = [value for value in lock["set"]["case_ids"] if re.fullmatch(r"sha256-[0-9a-f]{32}", value)]
        if digests:
            found.append(f"{len(digests)} case {'ID is a digest' if len(digests) == 1 else 'IDs are digests'}, because the "
                         "description, variables or labels behind it are too long for a case ID. Give each test a short "
                         "description, and each provider and prompt a short label, to be able to read them.")
    return found


def loads(data: bytes) -> dict:
    """Read a lock file: strict JSON (write decimals as strings), then the lock table."""
    try:
        value = canonical.loads(data)
    except TallyLockError as error:
        raise TallyLockError(f"the lock file is not valid JSON: {error.message}. Write decimals as strings.",
                             code=2) from None
    return validate(value)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
