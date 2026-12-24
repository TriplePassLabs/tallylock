"""Imports from trace and eval tools (0.2 step 2): profiles, the pure importer and the replay checks around it."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
from importlib import import_module

from .. import canonical
from ..adapters import _json
from ..errors import TallyLockError
from ..terminal import example
from . import lock as locks
from .engine import Analysis, ImportFailure, analyze  # noqa: F401


_MODULES = {"phoenix-experiment-v1": "phoenix", "langsmith-runs-v1": "langsmith",
            "braintrust-events-v1": "braintrust", "deepeval-test-run-v1": "deepeval", "otlp-json-v1": "otlp",
            "cases-jsonl-v1": "cases_jsonl", "inspect-log-v1": "inspect_log", "promptfoo-results-v1": "promptfoo",
            "deepeval-test-run-v2": "deepeval_v2"}


def profile(profile_id: str):
    """The importer module of one profile ID."""
    if profile_id not in _MODULES:
        raise TallyLockError(f"unknown import profile {profile_id!r}", code=2)
    return import_module(f".{_MODULES[profile_id]}", __name__)


@dataclass
class Prior:
    """One earlier completed attempt of the plan, for the replay checks of R-11. record is set when it is in another record of the
    same code and command."""
    seq: int
    sha256: str
    normalized_sha256: str | None
    run_ref: str | None
    record: str | None = None

    @property
    def place(self) -> str:
        """What stands behind the word attempt."""
        return f"{self.seq}" if self.record is None else f"{self.seq} of record {self.record}"


@dataclass
class Outcome:
    """What one import gives: case-results bytes, or a reason code and message for a failed attempt."""
    case_results: bytes | None
    reason: str | None
    message: str | None
    json_lines: list
    normalized_sha256: str | None = None
    lasting: bool = False  # The next run would most likely fail in the same way.


def check_files(lock: dict, count: int) -> None:
    """Files per attempt, before any command runs: one, or two where the profile takes a second file."""
    second = locks.PROFILES[lock["profile"]]["second"]
    if not 1 <= count <= (2 if second else 1):
        raise TallyLockError(f"{lock['profile']} takes {'one or two files' if second else 'one file'}", code=2)


def ended(profile_id: str, exit_code: int, wrote: bool) -> bool:
    """Whether a command that writes exports of this profile came to its end, so that its next run would do the same. Some tools
    end with a code of their own when a test failed. DeepEval's is also that of a Python program that crashed, and only a new
    file tells the two apart."""
    failed_test = getattr(profile(profile_id), "FAILED_TEST", 0)
    return exit_code == 0 or exit_code == failed_test and (wrote or failed_test != 1)


def _message(module, failure: ImportFailure, data: bytes) -> str:
    """The failure's message, with the profile's own way out where it has one."""
    found = getattr(module, "hint", lambda reason, data: "")(failure.reason, data)
    return f"{failure.message}{'' if failure.message.endswith(('.', '?')) else '.'} {found}" if found else failure.message


def _nothing_locked(lock: dict, names: list) -> ImportFailure:
    """Check 13, with one name of each side: people see at once that a description or a second prompt renamed the cases."""
    found = [name for name in names if name is not None]
    if not found:
        return ImportFailure("import_no_rows", "no row in this export names a case. Is it the right file?" if names else
                             "this export has no results at all, so no case has one", lasting=bool(names))

    def one_of(these):
        return example(these) + (f" and {len(these) - 1} more" if len(these) > 1 else "")
    return ImportFailure("import_no_rows", f"no row in this export names a locked case. It has {one_of(found)}, and the lock has "
                         f"{one_of(lock['set']['case_ids'])}. Is it the right file? If it is, write a new lock for its names with: "
                         "tallylock lock new", lasting=True)


def run(lock: dict, files: list[bytes], prior: list[Prior] = ()) -> Outcome:
    """The ordered checks of 1.10 with the plan's earlier completed attempts: 3, then the pure importer, then 12
    and 13. Check 1 (reading the files) belongs to the caller."""
    check_files(lock, len(files))
    module = profile(lock["profile"])
    try:
        if any(len(data) > 64 * 1024 * 1024 for data in files):
            raise ImportFailure("import_too_large", "an export file is over 64 MiB")
        first = hashlib.sha256(files[0]).hexdigest()
        for item in prior:
            if item.sha256 == first:
                raise ImportFailure("import_duplicate_export",
                                    f"this export has the same bytes as attempt {item.place}. Every attempt needs its own run.")
        analysis = analyze(module, lock, files)
        for item in prior:
            if item.normalized_sha256 == analysis.normalized_sha256:
                raise ImportFailure("import_duplicate_export",
                                    f"this export holds the same data as attempt {item.place}, written differently. "
                                    "Every attempt needs its own run.")
            if analysis.run_ref is not None and item.run_ref == analysis.run_ref:
                raise ImportFailure("import_duplicate_export", module.replay_message(item.place))
        if analysis.no_rows:
            raise _nothing_locked(lock, analysis.names)
    except ImportFailure as failure:
        return Outcome(None, failure.reason, _message(module, failure, files[0]), [], lasting=failure.lasting)
    return Outcome(analysis.case_results, None, None, analysis.json_lines, analysis.normalized_sha256)


def name_run(lock: dict, data: bytes, run: str) -> bytes:
    """The bytes `run --import` commits for the first file: a cases file that names no run gets a header line that does
    (0.3 import profiles, 2.4). Every other file is committed as it is."""
    from .engine import read_file
    module = profile(lock["profile"])
    if not hasattr(module, "names_run"):
        return data
    try:
        values, _ = read_file(module, data)
    except ImportFailure:
        return data
    return data if module.names_run(values) else canonical.dumps({"run": run}) + b"\n" + data


def normalized_sha256(lock: dict, data: bytes) -> str | None:
    """The normalized-form digest of an earlier attempt's primary export, read again from its receipt."""
    from .engine import read_file, rules_03
    module = profile(lock["profile"])
    try:
        return _json.normalized_sha256(read_file(module, data)[0], exact=rules_03(module))
    except ImportFailure:
        return None


def _rows(lock: dict, files: list[bytes]) -> list | None:
    """The results in an export, one for each case that the eval ran, or None when it cannot be read."""
    from .engine import read_file
    module = profile(lock["profile"])
    try:
        return module.parse([read_file(module, data)[0] for data in files], lock).rows
    except ImportFailure:
        return None


def own_verdicts(lock: dict, files: list[bytes]) -> list | None:
    """What the tool itself says of each locked case in an export: true, false, or None where it says nothing."""
    if (rows := _rows(lock, files)) is None:
        return None
    found = {row.case_id: row.success for row in rows}
    return [found.get(case) for case in lock["set"]["case_ids"]]


def not_locked(lock: dict, files: list[bytes]) -> list[str]:
    """The names of the cases in an export that the lock does not have. A result can be without a name, and then it is not here."""
    locked = {None, *lock["set"]["case_ids"]}
    return [row.case_id for row in _rows(lock, files) or () if row.case_id not in locked]


def started(lock: dict, data: bytes) -> datetime | None:
    """When the eval of a good export began, as the export says itself. DeepEval's files and cases files do not say it, and a
    time without a time zone says nothing."""
    from .engine import read_file
    module, found = profile(lock["profile"]), []
    for value in module.started(read_file(module, data)[0]) if hasattr(module, "started") else ():
        try:
            when = datetime.fromtimestamp(value, timezone.utc) if type(value) is int else datetime.fromisoformat(value)
            if when.tzinfo is not None and when.year > 2000:
                found.append(when.astimezone(timezone.utc))
        except (TypeError, ValueError, OverflowError, OSError):
            continue
    return min(found, default=None)


def reference(profile_id: str, data: bytes, options=None):
    """The parsed model of a reference export under a profile's row rules; never the network."""
    from .engine import read_file
    module = profile(profile_id)
    stub = {"options": options if options is not None else {}, "profile": profile_id}
    if profile_id == "otlp-json-v1" and not isinstance(stub["options"].get("case_id_attribute"), str):
        raise TallyLockError("--cases-from with otlp-json-v1 needs --options with case_id_attribute", code=2)
    try:
        values, _ = read_file(module, data)
        return module.parse([values], stub)
    except ImportFailure as failure:
        raise TallyLockError(f"the reference export cannot be read: {failure.reason}: {_message(module, failure, data)}",
                             code=2) from None


def case_ids_from(profile_id: str, data: bytes, options=None) -> list[str]:
    """The case IDs of a reference export (`lock new --cases-from`)."""
    return case_ids(profile_id, reference(profile_id, data, options))


def case_ids(profile_id: str, model) -> list[str]:
    """The case IDs of a parsed reference export, each once and each a valid case ID."""
    module = profile(profile_id)

    def refuse(reason, message):
        raise TallyLockError(_message(module, ImportFailure(reason, message), b""), code=2)
    found = [row.case_id for row in model.rows if row.case_id is not None]
    problem = locks.case_id_problem(row.case_id for row in model.rows)
    if problem is not None:
        refuse("import_bad_case_id", problem)
    if len(set(found)) != len(found):
        refuse("import_duplicate_case", "the reference export names a case twice; run repeated cases as separate attempts")
    if not found:
        refuse("import_no_rows", "the reference export names no case")
    return found


def default_pass_rule(profile_id: str, model=None) -> dict:
    """The pass rule `lock new` writes when none is given (0.3 import profiles, 1.8), or an error that shows one."""
    from ._common import shown
    names = None if model is None else {name for row in model.rows for name in row.names()}
    default = locks.DEFAULT_PASS_SCORE.get(profile_id)
    if default is not None and (names is None or default in names):
        return {"conditions": [{"name": default, "source": "any", "test": "==", "value": "1"}]}
    example = '{"conditions": [{"name": "SCORE", "source": "any", "test": ">=", "value": "1"}]}'
    why = (f"{profile_id} has no default pass rule" if default is None else
           getattr(profile(profile_id), "NO_VERDICT", f'no row has "{default}"'))
    raise TallyLockError(f"{why}. Say what a pass is: write rule.json with {example} and give --pass-rule rule.json."
                         + (f" Scores in this file: {shown(names)}." if names is not None else "")
                         + (f" {_NO_RULE}" if profile_id == "deepeval-test-run-v1" else ""), code=2)


_NO_RULE = "With --profile deepeval-test-run-v2 no rule is needed: a case passes when DeepEval says so, whatever metrics it has."


def advice(lock: dict, model) -> list[str]:
    """Warnings of `lock new` about the reference file: what would go wrong on the first import."""
    from ._common import shown
    module = profile(lock["profile"])
    rows = [(row, set(row.names())) for row in model.rows if row.case_id is not None]
    names, found = set().union(*(own for _, own in rows)), []
    for name in dict.fromkeys(condition["name"] for condition in lock["pass_rule"]["conditions"]):
        lacking = [row.case_id for row, own in rows if name not in own and not row.task_error]
        if name not in names:
            # LangSmith and OpenTelemetry can have their scores in a second file, which --cases-from does not take.
            if names or lock["profile"] not in ("langsmith-runs-v1", "otlp-json-v1"):
                found.append(f"No row of the reference file has a score named {shown([name])}. Scores in it: {shown(names)}.")
        elif lacking and name != getattr(module, "VERDICT", None):
            one = len(lacking) == 1
            found.append(f"{len(lacking)} of {len(rows)} cases of the reference file {'has' if one else 'have'} no score named {shown([name])}{':' if one else ', such as'} "
                         f"{example(lacking)}. A case without it counts as an error, and that is no pass."
                         + (f" {_NO_RULE}" if lock["profile"] == "deepeval-test-run-v1" else ""))
    return [*found, *(f"An import of the reference file would fail: {text}." for text in model.value_errors),
            *(module.advice(model) if hasattr(module, "advice") else ())]
