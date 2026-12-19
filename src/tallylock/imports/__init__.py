"""Imports from trace and eval tools (0.2 step 2): profiles, the pure importer and the replay checks around it."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
from importlib import import_module

from ..errors import TallyLockError
from . import lock as locks
from .engine import Analysis, ImportFailure, analyze  # noqa: F401


_MODULES = {"phoenix-experiment-v1": "phoenix", "langsmith-runs-v1": "langsmith",
            "braintrust-events-v1": "braintrust", "deepeval-test-run-v1": "deepeval", "otlp-json-v1": "otlp"}


def profile(profile_id: str):
    """The importer module of one profile ID."""
    if profile_id not in _MODULES:
        raise TallyLockError(f"unknown import profile {profile_id!r}", code=2)
    return import_module(f".{_MODULES[profile_id]}", __name__)


@dataclass
class Prior:
    """One earlier completed attempt of the plan, for the replay checks of R-11."""
    seq: int
    sha256: str
    normalized_sha256: str | None
    run_ref: str | None


@dataclass
class Outcome:
    """What one import gives: case-results bytes, or a reason code and message for a failed attempt."""
    case_results: bytes | None
    reason: str | None
    message: str | None
    json_lines: list
    normalized_sha256: str | None = None


def check_files(lock: dict, count: int) -> None:
    """Files per attempt, before any command runs: one, or two where the profile takes a second file."""
    second = locks.PROFILES[lock["profile"]]["second"]
    if not 1 <= count <= (2 if second else 1):
        raise TallyLockError(f"{lock['profile']} takes {'one or two files' if second else 'one file'}", code=2)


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
                                    f"this export has the same bytes as attempt {item.seq}. Every attempt needs its own run.")
        analysis = analyze(module, lock, files)
        for item in prior:
            if item.normalized_sha256 == analysis.normalized_sha256:
                raise ImportFailure("import_duplicate_export",
                                    f"this export holds the same data as attempt {item.seq}, written differently. "
                                    "Every attempt needs its own run.")
            if analysis.run_ref is not None and item.run_ref == analysis.run_ref:
                raise ImportFailure("import_duplicate_export", module.replay_message(item.seq))
        if analysis.no_rows:
            raise ImportFailure("import_no_rows", "no row in this export names a locked case. Is it the right file?")
    except ImportFailure as failure:
        return Outcome(None, failure.reason, failure.message, [])
    return Outcome(analysis.case_results, None, None, analysis.json_lines, analysis.normalized_sha256)


def normalized_sha256(lock: dict, data: bytes) -> str | None:
    """The normalized-form digest of an earlier attempt's primary export, read again from its receipt."""
    from .engine import parse_file
    try:
        return hashlib.sha256(parse_file(data, lines=profile(lock["profile"]).JSON_LINES)[2]).hexdigest()
    except ImportFailure:
        return None


def case_ids_from(profile_id: str, data: bytes, options=None) -> list[str]:
    """The case IDs of a reference export under a profile's row rules (`lock new --cases-from`); never the network."""
    from .engine import parse_file
    module = profile(profile_id)
    stub = {"options": options if options is not None else {}, "profile": profile_id}
    if profile_id == "otlp-json-v1" and not isinstance(stub["options"].get("case_id_attribute"), str):
        raise TallyLockError("--cases-from with otlp-json-v1 needs --options with case_id_attribute", code=2)
    try:
        values, _, _ = parse_file(data, lines=module.JSON_LINES)
        model = module.parse([values], stub)
    except ImportFailure as failure:
        raise TallyLockError(f"the reference export cannot be read: {failure.reason}: {failure.message}", code=2) from None
    found = [row.case_id for row in model.rows if row.case_id is not None]
    if not all(locks.case_id_ok(value) for value in found):
        raise TallyLockError("the reference export has a case ID that fails the case ID rule", code=2)
    if len(set(found)) != len(found):
        raise TallyLockError("the reference export names a case twice; run repeated cases as separate attempts", code=2)
    return found
