"""merge-ledger (0.2 step 3, S-3 and S-7): the append-only merge of ledger directories and the redacted store."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import re
import secrets
import shutil
import stat

from . import canonical, ledger, local, started
from .errors import TallyLockError
from .filesystem import FINDER_FILE
from .stamps import PENDING_FILE
from .terminal import named


FORMAT = "tallylock.merge-ledger.v1"
GATE_FORMATS = ("tallylock.release-gate.v1", "tallylock.release-gate.v2")
GATE_NAME = re.compile(r"([0-9]{1,20})-([0-9]{1,10})-([a-z0-9][a-z0-9-]{0,31})\.json\Z")
_HEX = re.compile(r"[0-9a-f]{64}\Z")
_RUN = re.compile(r"run-[1-9][0-9]{0,15}\Z")
_GATE_LIMIT = 1024 * 1024
_FILE_LIMIT = 64 * 1024 * 1024
# Local state that never travels: the plan's run lock and its list of stamps still to come, each attempt's .prove
# checkpoint folder and Finder files.
_IGNORED_PLAN = {"run.lock", PENDING_FILE, started.FILE}
_IGNORED_ATTEMPT = {".prove"}
_ATTEMPT_FILES = {"manifest.json", "result.json", "records.jsonl", "redacted.json"}
_ATTEMPT_DIRS = {"artifacts", "proofs"}


class Conflict(TallyLockError):
    """A merge that would lose, change or reorder stored bytes: exit 3, reason ledger_conflict."""

    def __init__(self, kind: str, plan_id: str | None, path: str | None, message: str) -> None:
        super().__init__(message, code=3)
        self.kind, self.plan_id, self.path = kind, plan_id, path


def _plans_dir(root: Path) -> Path:
    return Path(root)/".tallylock"/"plans"


def _no_links(root: Path, *parts: str) -> None:
    """Refuse a link on the way to the plans folder, so a merge never reads or writes through one."""
    path = Path(root)
    for part in parts:
        path = path/part
        if path.is_symlink():
            raise Conflict("unexpected_entry", None, str(Path(*parts)), f"{Path(*parts)} is a link")


def _plan_ids(root: Path, side: str) -> list[str]:
    _no_links(root, ".tallylock", "plans")
    directory = _plans_dir(root)
    if not directory.is_dir():
        return []
    found = []
    for path in sorted(directory.iterdir()):
        if path.name == FINDER_FILE:
            continue
        if not _HEX.fullmatch(path.name) or path.is_symlink() or not path.is_dir():
            raise Conflict("unexpected_entry", None, path.name, f"{side} holds an entry under .tallylock/plans that is "
                                                                "not a plan folder")
        found.append(path.name)
    return found


def _tree(plan: Path, plan_id: str) -> dict[str, Path]:
    """Every file of one plan folder by its path relative to the plan, without the local state that never travels.
    Links and other special files are refused."""
    files = {}
    for current, dirs, names in os.walk(plan, followlinks=False):
        relative = Path(current).relative_to(plan)
        parts = relative.parts
        if len(parts) == 2 and parts[0] == "attempts":
            dirs[:] = [name for name in dirs if name not in _IGNORED_ATTEMPT]
        for name in sorted(dirs):
            if (Path(current)/name).is_symlink():
                raise Conflict("unexpected_entry", plan_id, (relative/name).as_posix(), "a link in a plan folder")
        for name in names:
            path = Path(current)/name
            key = (relative/name).as_posix()
            if not parts and name in _IGNORED_PLAN or name == FINDER_FILE and "artifacts" not in parts:
                continue
            info = os.lstat(path)
            if not stat.S_ISREG(info.st_mode):
                raise Conflict("unexpected_entry", plan_id, key, "a link or special file in a plan folder")
            files[key] = path
    return files


def _allowed(key: str) -> bool:
    """The entries a stored plan may hold: its manifest, ledger, head proofs, gate reports and attempt files."""
    parts = key.split("/")
    if len(parts) == 1:
        return (parts[0] in ("manifest.json", "ledger.jsonl") or ledger._PROOF.fullmatch(parts[0]) is not None
                or ledger._TOKEN.fullmatch(parts[0]) is not None)
    if parts[0] == "gates":
        return len(parts) == 2 and GATE_NAME.fullmatch(parts[1]) is not None
    if parts[0] == "attempts" and len(parts) >= 3 and _RUN.fullmatch(parts[1]):
        return parts[2] in _ATTEMPT_FILES if len(parts) == 3 else parts[2] in _ATTEMPT_DIRS
    return False


def _read(path: Path) -> bytes:
    if path.stat().st_size > _FILE_LIMIT:
        raise TallyLockError("a stored file is over 64 MiB", code=5)
    return path.read_bytes()


def gate_report(data: bytes) -> dict | None:
    """A stored gate report: a JSON object of tallylock.release-gate.v1 or v2 with a known verdict, or None."""
    if len(data) > _GATE_LIMIT:
        return None
    try:
        value = canonical.loads(data)
    except TallyLockError:
        return None
    if not isinstance(value, dict) or value.get("format") not in GATE_FORMATS or value.get(
            "verdict") not in ("pass", "blocked", "recorded"):
        return None
    return value


def _verify(root: Path, plan_id: str, side: str) -> None:
    try:
        ledger.verify_ledger(root, plan_id)
    except TallyLockError as error:
        kind = getattr(error, "kind", None) or "unreadable"
        raise Conflict(f"{side}_invalid", plan_id, None,
                       f"plan {plan_id[:8]} in {side.upper()} failed its ledger check ({kind})") from None


def _redacted_attempts(files: dict[str, Path]) -> set[str]:
    return {key.split("/")[1] for key in files if key.startswith("attempts/") and key.endswith("/redacted.json")
            and key.count("/") == 2}


def _redacted_listing(files: dict[str, Path], attempt: str) -> set[str]:
    path = files.get(f"attempts/{attempt}/redacted.json")
    if path is None:
        return set()
    return {f"attempts/{attempt}/artifacts/{item}" for item in canonical.loads(path.read_bytes())["paths"]}


def _redact(files: dict[str, Path], attempt: str) -> tuple[list[str], bytes]:
    """The kept files of one attempt and its redacted.json, written once when the attempt is first stored."""
    prefix = f"attempts/{attempt}/"
    result = canonical.loads(files[prefix + "result.json"].read_bytes())
    left_out = ledger.redacted_paths(result)
    omitted = {prefix + "artifacts/" + item for item in left_out}
    kept = sorted(key for key in files if key.startswith(prefix) and key not in omitted
                  and key != prefix + "redacted.json")
    note = canonical.dumps({"format": ledger.REDACTED_FORMAT, "attempt_id": attempt, "paths": left_out})
    return kept, note


def _plan(plan_id: str, source: dict[str, Path], target: dict[str, Path] | None, *, check: bool,
          redact: bool) -> dict:
    """Compare one plan of FROM with INTO under S-3 and return what a merge would write; nothing is written."""
    for key in source:
        if not _allowed(key):
            raise Conflict("unexpected_entry", plan_id, key, f"plan {plan_id[:8]} in FROM holds an unexpected file")
    for key in sorted(source):
        if key.startswith("gates/") and gate_report(_read(source[key])) is None:
            raise Conflict("unexpected_entry", plan_id, key, f"plan {plan_id[:8]} holds a gate file that is not a "
                                                             "release gate report")
    attempts = sorted({key.split("/")[1] for key in source if key.startswith("attempts/")},
                      key=lambda name: int(name[4:]))
    writes: dict[str, bytes | Path] = {}
    added = []
    if target is None:
        # A new plan is copied whole; with --redact every attempt is stored redacted.
        for key, path in source.items():
            if not key.startswith("attempts/"):
                writes[key] = path
        for attempt in attempts:
            prefix = f"attempts/{attempt}/"
            if redact:
                kept, note = _redact(source, attempt)
                writes.update({key: source[key] for key in kept})
                writes[prefix + "redacted.json"] = note
            else:
                writes.update({key: path for key, path in source.items() if key.startswith(prefix)})
            added.append(attempt)
        return {"plan_id": plan_id, "state": "added", "attempts_added": added, "writes": writes,
                "redacted": redact or bool(_redacted_attempts(source))}
    if _read(source["manifest.json"]) != _read(target["manifest.json"]):
        raise Conflict("manifest_changed", plan_id, "manifest.json", f"plan {plan_id[:8]}: the manifests differ")
    new_ledger, old_ledger = _read(source["ledger.jsonl"]) if "ledger.jsonl" in source else b"", (
        _read(target["ledger.jsonl"]) if "ledger.jsonl" in target else b"")
    if not new_ledger.startswith(old_ledger):
        raise Conflict("ledger_not_prefix", plan_id, "ledger.jsonl",
                       f"plan {plan_id[:8]}: the stored ledger is not a prefix of the new one (a line was changed, "
                       "removed or reordered)")
    stored_redacted = _redacted_attempts(target)
    target_full = not stored_redacted and not redact
    if target_full and _redacted_attempts(source):
        raise Conflict("redacted_into_full", plan_id, sorted(f"attempts/{name}/redacted.json"
                                                              for name in _redacted_attempts(source))[0],
                       f"plan {plan_id[:8]}: a redacted plan cannot be merged into a full store, which would lose "
                       "bytes")
    redact_new = redact or bool(stored_redacted)
    old_attempts = {key.split("/")[1] for key in target if key.startswith("attempts/")}
    for attempt in attempts:
        prefix = f"attempts/{attempt}/"
        if attempt not in old_attempts:
            if redact_new:
                kept, note = _redact(source, attempt)
                writes.update({key: source[key] for key in kept})
                writes[prefix + "redacted.json"] = note
            else:
                writes.update({key: path for key, path in source.items() if key.startswith(prefix)})
            added.append(attempt)
            continue
        # An attempt on both sides: every shared file byte-identical; a file absent on one side only under S-7.
        listed_into = _redacted_listing(target, attempt)
        names = {key for key in (*source, *target) if key.startswith(prefix)}
        for key in sorted(names):
            if key in source and key in target:
                if _read(source[key]) != _read(target[key]):
                    raise Conflict("file_changed", plan_id, key, f"plan {plan_id[:8]}: {named(key)} differs")
            elif key in source:
                if key in listed_into:
                    continue
                if key.startswith(prefix + "proofs/"):
                    writes[key] = source[key]
                    continue
                raise Conflict("redacted_into_full" if key == prefix + "redacted.json" else "file_unexpected",
                               plan_id, key, f"plan {plan_id[:8]}: {named(key)} is new in a stored attempt")
            elif key == prefix + "redacted.json" and not check:
                continue  # A full attempt merged into a redacted store attempt: the store stays redacted.
            else:
                raise Conflict("file_missing", plan_id, key, f"plan {plan_id[:8]}: {named(key)} is missing from FROM")
    for key, path in source.items():
        if key.startswith("attempts/") or key in ("manifest.json", "ledger.jsonl"):
            continue
        if key in target:
            if _read(path) != _read(target[key]):
                raise Conflict("file_changed", plan_id, key, f"plan {plan_id[:8]}: {named(key)} differs")
        else:
            writes[key] = path
    if check:
        for key in sorted(target):
            if key not in source and (not key.startswith("attempts/") or key.split("/")[1] not in attempts):
                raise Conflict("file_missing", plan_id, key, f"plan {plan_id[:8]}: {named(key)} is missing from FROM")
    if new_ledger != old_ledger:
        writes["ledger.jsonl"] = new_ledger
    state = "appended" if writes else "unchanged"
    return {"plan_id": plan_id, "state": state, "attempts_added": added, "writes": writes,
            "redacted": redact_new or bool(_redacted_attempts(source))}


def _write_plan(into: Path, change: dict) -> None:
    """Write one plan's new files: attempts and proofs first through a staging folder, the ledger last."""
    plans = _plans_dir(into)
    plans.mkdir(parents=True, exist_ok=True)
    staging = Path(into)/".tallylock"/"staging"/f"merge-{secrets.token_hex(16)}"
    staging.mkdir(parents=True)
    try:
        target = plans/change["plan_id"]
        writes = change["writes"]

        def put(base: Path, key: str) -> None:
            path = base/key
            path.parent.mkdir(parents=True, exist_ok=True)
            value = writes[key]
            path.write_bytes(value if isinstance(value, bytes) else value.read_bytes())

        if change["state"] == "added":
            for key in sorted(writes):
                put(staging, key)
            os.rename(staging, target)
            return
        attempts = sorted({key.split("/")[1] for key in writes if key.startswith("attempts/")
                           and key.split("/")[1] in change["attempts_added"]})
        for attempt in attempts:
            for key in sorted(key for key in writes if key.startswith(f"attempts/{attempt}/")):
                put(staging, key)
            (target/"attempts").mkdir(parents=True, exist_ok=True)
            os.rename(staging/"attempts"/attempt, target/"attempts"/attempt)
        for key in sorted(writes):
            if key == "ledger.jsonl" or key.startswith("attempts/") and key.split("/")[1] in attempts:
                continue
            path = target/key
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.exists():
                raise TallyLockError(f"{named(key)} appeared during the merge", code=5)
            value = writes[key]
            ledger._write(path, value if isinstance(value, bytes) else value.read_bytes(), replace=False)
        if "ledger.jsonl" in writes:
            ledger._write(target/"ledger.jsonl", writes["ledger.jsonl"])
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def merge(source: Path, into: Path, *, check: bool = False, redact: bool = False) -> dict:
    """S-3: merge every plan of FROM into INTO, append only. With check, write nothing and also require that every
    plan and file of INTO is still in FROM (S-2: FROM is the later store commit, INTO the earlier one)."""
    source, into = Path(source), Path(into)
    from_ids, into_ids = _plan_ids(source, "FROM"), _plan_ids(into, "INTO")
    for plan_id in from_ids:
        found = started.unrecorded(_plans_dir(source)/plan_id)
        if found is not None and not found[1]:
            raise TallyLockError(started.notice(_plans_dir(source)/plan_id), code=3)
        _verify(source, plan_id, "from")
    for plan_id in into_ids:
        if check or plan_id in from_ids:
            _verify(into, plan_id, "into")
    if check:
        for plan_id in into_ids:
            if plan_id not in from_ids:
                raise Conflict("plan_removed", plan_id, None, f"plan {plan_id[:8]} is in INTO but not in FROM")
    changes = []
    for plan_id in from_ids:
        target = _tree(_plans_dir(into)/plan_id, plan_id) if plan_id in into_ids else None
        changes.append(_plan(plan_id, _tree(_plans_dir(source)/plan_id, plan_id), target, check=check,
                             redact=redact))
    if not check:
        for change in changes:
            if change["writes"]:
                _write_plan(into, change)
        for change in changes:
            if change["writes"]:
                try:
                    _verify(into, change["plan_id"], "into")
                except Conflict as error:
                    error.written = True
                    raise
            if not redact:
                local.merge(source, into, change["plan_id"])
    return {"format": FORMAT, "code": 0, "check": check, "reason": None, "redact": redact,
            "plans": [{"plan_id": change["plan_id"], "state": change["state"],
                       "attempts_added": change["attempts_added"],
                       "files_written": len(change["writes"]) if not check else 0,
                       "redacted": change["redacted"]} for change in changes]}


def conflict_report(error: Conflict, *, check: bool, redact: bool) -> dict:
    return {"format": FORMAT, "code": 3, "check": check, "reason": "ledger_conflict", "redact": redact,
            "kind": error.kind, "plan_id": error.plan_id, "path": error.path, "message": error.message,
            "written": getattr(error, "written", False), "plans": []}


def digest_tree(root: Path) -> dict[str, str]:
    """SHA-256 of every file under root by relative path; used by the merge vectors."""
    root = Path(root)
    return {path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(root.rglob("*")) if path.is_file()}
