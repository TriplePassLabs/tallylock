"""The pure import function shared by every profile: strict reading, the ordered checks of 1.10 and case results."""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_HALF_EVEN, Context, Decimal
from fractions import Fraction
import hashlib
import io

from .. import __version__, canonical
from ..adapters import _json
from ..errors import TallyLockError
from . import lock as locks


CASE_RESULTS_FORMAT = "tallylock.case-results.v1"
MAX_FILE_BYTES = 64 * 1024 * 1024
MAX_ITEMS = 1_000_000
MAX_SEPARATORS = 10_000_000
MAX_STRING_BYTES = 1024 * 1024
MAX_INTERVENTIONS = 1_000_000
MAX_IGNORED_KEYS = 64
COST_LIMIT = Decimal(10) ** 9
_EIGHTEEN = Decimal(1).scaleb(-18)
ERROR_CODES = ("task_error", "score_missing", "score_ambiguous", "metric_error", "score_not_numeric", "label_missing")
REASONS = ("import_unreadable", "import_too_large", "import_duplicate_export", "import_malformed_json",
           "import_wrong_shape", "import_unknown_version", "import_bad_case_id", "import_duplicate_case",
           "import_bad_value", "import_bad_cost", "import_no_rows")


# The names of the tests or the version of the tool, so always what the next run would give again.
_LASTING = ("import_unknown_version", "import_bad_case_id", "import_duplicate_case")


class ImportFailure(Exception):
    """One of the reason codes of 1.10; the first failing check in table order is the import's reason. lasting: the cause is the
    command or the tests and not this one run, so the next run would most likely fail in the same way."""

    def __init__(self, reason: str, message: str, lasting: bool = False):
        super().__init__(message)
        self.reason, self.message, self.lasting = reason, message, lasting or reason in _LASTING


def fail(reason: str, message: str, lasting: bool = False):
    raise ImportFailure(reason, message, lasting)


def shape(condition, message: str, lasting: bool = False) -> None:
    if not condition:
        fail("import_wrong_shape", message, lasting)


def kind(condition, message: str) -> None:
    """The file as a whole. One that fails here is of another tool or in another form, and the next run writes it again."""
    shape(condition, message, lasting=True)


@dataclass
class Item:
    """One score item: its value (None when null or absent), whether its scorer failed, whether it is human."""
    value: object
    error: bool = False
    human: bool = False


@dataclass
class Model:
    """A parsed export: all rows (case_id None counts as an extra row), counts, used strings and declared values."""
    rows: list
    count: int
    strings: list = field(default_factory=list)
    value_errors: list = field(default_factory=list)
    lasting: bool = False  # The value errors come from the command, not from this one run.
    declared: dict = field(default_factory=lambda: {"tool_version": None, "run_ref": None, "dataset_ref": None})
    known_keys: frozenset = frozenset()
    own_text: frozenset = frozenset()  # promptfoo: labels in the case names that hold the text of a prompt, for advice only.


def is_number(value) -> bool:
    return isinstance(value, (int, Decimal)) and not isinstance(value, bool)


def value_text(value, *, exact: bool = False) -> str | None:
    """Matcher value text (1.5): a string is itself, a number its canonical decimal, a boolean true or false."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return value
    if is_number(value):
        return _json.decimal_text(value, exact=exact)
    return None


def cost_value(raw, *, strings: bool = False, rounded: bool = False) -> Decimal:
    """One exact cost value, or import_bad_cost: negative, 10^9 or more, over 18 fractional digits, not a number.
    With rounded (the 0.3 profiles, whose tools write floats) digits after the 18th are rounded half to even."""
    if strings and isinstance(raw, str):
        try:
            raw = _json.loads(raw.encode("utf-8"))
        except TallyLockError:
            fail("import_bad_cost", "a cost string is not a decimal number")
    if not is_number(raw):
        fail("import_bad_cost", "a cost is not a number")
    value = Decimal(raw)
    if value < 0 or value >= COST_LIMIT:
        fail("import_bad_cost", "a cost is negative or 10^9 or more")
    if rounded:
        return value.quantize(_EIGHTEEN, ROUND_HALF_EVEN, context=Context(prec=28))
    if len(_json.decimal_text(value).partition(".")[2]) > 18:
        fail("import_bad_cost", "a cost has more than 18 fractional digits")
    return value


def cost_sum(values) -> Decimal | None:
    """The exact sum of known costs; None when any is unknown."""
    total = Decimal(0)
    for value in values:
        if value is None:
            return None
        total += value
    if total >= COST_LIMIT:
        fail("import_bad_cost", "a case's cost is 10^9 or more")
    return total


def not_json(error: TallyLockError, above: int = 0, lasting: bool = False):
    """What check 4 found. In a file with lines it names the line, and above is how many lines stand before the first one
    that was read."""
    if error.line is None:
        fail("import_malformed_json", f"not strict JSON: {error.message}", lasting)
    what = "valid JSON" if error.message == "invalid JSON" else f"strict JSON: {error.message}"
    fail("import_malformed_json", f"line {error.line + above} is not {what}")


def parse_file(data: bytes, *, lines: bool, constants: bool = False) -> tuple[list, bool]:
    """Check 4: one strict JSON value, or for profiles that take JSON Lines, one value per nonempty line.
    Returns the values and whether the input was JSON Lines. With constants (Inspect AI), NaN and the infinities are
    read too."""
    if not data.strip(b" \t\r\n"):
        fail("import_malformed_json", "the file is empty")
    try:
        if not lines:
            return [_json.loads(data, constants=constants)], False
        if sum(1 for line in io.BytesIO(data) if line.strip(b" \t\r\n")) > 1:
            return _json.loads_whole_or_lines(data)
        return _json.loads_lines(data), False
    except TallyLockError as error:
        # A zip archive, such as a .eval log, is another form and no broken file.
        not_json(error, lasting=data.startswith(b"PK"))


def rules_03(profile) -> bool:
    """Whether a profile is one of 0.3: they write numbers exactly and limit how many values a file holds. The five
    profiles of 0.2 keep what 0.2.0 did."""
    return getattr(profile, "RULES_03", False)


def read_file(profile, data: bytes) -> tuple[list, bool]:
    """One export file as its profile reads it. A cases file has its own reader (lines and a header)."""
    if rules_03(profile) and _json.separators_over(data, MAX_SEPARATORS):
        fail("import_too_large", "the file holds too many values: more than 10,000,000 commas and opening brackets "
             "outside its strings")
    if hasattr(profile, "read"):
        return profile.read(data)
    return parse_file(data, lines=profile.JSON_LINES, constants=getattr(profile, "CONSTANTS", False))


def _decide(row, conditions, booleans: bool) -> tuple[str, str | None, bool]:
    """The verdict rule of 1.5 for one present row: (verdict, error code, human)."""
    if row.task_error:
        return "error", "task_error", False
    human, holds = False, True
    for condition in conditions:
        label = "label_in" in condition
        if condition["source"] == "human":
            human = True
        items = row.items(condition["name"], condition["source"], "label" if label else "score")
        if not items:
            return "error", "score_missing", human
        if any(item.error for item in items):
            return "error", "metric_error", human
        items = [item for item in items if item.value is not None]
        if not items:
            return "error", "score_missing", human
        if len(items) > 1:
            return "error", "score_ambiguous", human
        item = items[0]
        if condition["source"] == "any" and item.human:
            human = True
        if label:
            if not isinstance(item.value, str):
                return "error", "label_missing", human
            holds = holds and item.value in condition["label_in"]
            continue
        value = item.value
        if isinstance(value, bool) and booleans:
            value = int(value)
        if not is_number(value):
            return "error", "score_not_numeric", human
        left, right = Fraction(value), Fraction(Decimal(condition["value"]))
        test = condition["test"]
        holds = holds and {">=": left >= right, ">": left > right, "<=": left <= right, "<": left < right,
                           "==": left == right}[test]
    return ("pass" if holds else "fail"), None, human


@dataclass
class Analysis:
    """The pure result for one lock and one set of export bytes; replay checks 3 and 12 and check 13 come after."""
    case_results: bytes | None
    no_rows: bool
    names: list  # The case ID of every row, None for a row without one.
    normalized_sha256: str
    run_ref: str | None
    json_lines: list


def analyze(profile, lock: dict, files: list[bytes]) -> Analysis:
    """Checks 2 and 4 to 11 of 1.10 in order, then the case-results artifact. Raises ImportFailure."""
    for data in files:
        if len(data) > MAX_FILE_BYTES:
            fail("import_too_large", "an export file is over 64 MiB")
    parsed = [read_file(profile, data) for data in files]
    normalized_sha256 = _json.normalized_sha256(parsed[0][0], exact=rules_03(profile))
    model = profile.parse([values for values, _ in parsed], lock)
    if model.count > MAX_ITEMS:
        fail("import_too_large", "the export holds more than 1,000,000 rows and spans")
    if any(len(text.encode("utf-8")) > MAX_STRING_BYTES for text in model.strings if isinstance(text, str)):
        fail("import_too_large", "a used string is over 1 MiB")
    problem = locks.case_id_problem(row.case_id for row in model.rows)
    if problem is not None:
        fail("import_bad_case_id", problem)
    seen = set()
    for row in model.rows:
        if row.case_id is not None:
            if row.case_id in seen:
                fail("import_duplicate_case", "two rows share a case ID; run repeated cases as separate attempts")
            seen.add(row.case_id)
    if model.value_errors:
        fail("import_bad_value", model.value_errors[0], model.lasting)
    for name, value in model.declared.items():
        if value is not None and not locks._text(value, 256):
            fail("import_bad_value", f"the export's {name} is not text of 1 to 256 characters")
    case_ids = lock["set"]["case_ids"]
    by_case = {row.case_id: row for row in model.rows if row.case_id is not None}
    present = [by_case.get(case_id) for case_id in case_ids]
    costs = None
    if lock["cost"] is not None:
        costs = [None if row is None else row.cost(lock["cost"]["scope"]) for row in present]
    counts = None
    if lock["interventions"] is not None:
        matchers = lock["interventions"]["matchers"]
        counts = [None if row is None else row.interventions(matchers) for row in present]
        if any(count is not None and count > MAX_INTERVENTIONS for count in counts):
            fail("import_too_large", "a case has more than 1,000,000 interventions")
    verdicts, errors, human = [], [], []
    disagreements = 0
    for row in present:
        if row is None:
            verdicts.append("missing")
            errors.append(None)
            human.append(False)
            continue
        verdict, code, by_human = _decide(row, lock["pass_rule"]["conditions"], profile.BOOLEANS)
        verdicts.append(verdict)
        errors.append(code)
        human.append(by_human)
        if row.success is not None and row.success != (verdict == "pass"):
            disagreements += 1
    keys = sorted({key for row in model.rows for key in row.keys if key not in model.known_keys},
                  key=lambda key: key.encode("utf-8"))[:MAX_IGNORED_KEYS]
    locked = set(case_ids)
    results = {
        "format": CASE_RESULTS_FORMAT, "lock_sha256": locks.digest(lock), "profile": lock["profile"],
        "importer": __version__,
        "source": {"files": [{"path": path, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
                             for path, data in zip(paths(lock["profile"], len(files)), files)],
                   "declared": dict(model.declared), "ignored_keys": keys},
        "verdict": verdicts, "error": errors, "human": human,
        "cost": None if costs is None else [None if value is None else _json.decimal_text(value) for value in costs],
        "interventions": counts,
        "extra_rows": sum(1 for row in model.rows if row.case_id is None or row.case_id not in locked),
        "tool_disagreements": disagreements,
        "aggregate": {"numerator": verdicts.count("pass"), "denominator": len(case_ids)}}
    if hasattr(profile, "tool"):
        results["tool"] = profile.tool(present)
    return Analysis(canonical.dumps(results), not any(row is not None for row in present),
                    [row.case_id for row in model.rows], normalized_sha256, model.declared.get("run_ref") if profile.RUN_REF else None,
                    [json_lines for _, json_lines in parsed])


def paths(profile_id: str, count: int) -> list[str]:
    """The fixed inventory paths of 1.8, so case results depend only on the lock and the export bytes."""
    return [locks.FIRST_PATH, locks.PROFILES[profile_id]["second"]][:count]
