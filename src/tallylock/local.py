"""What only this folder knows about a record (0.3.6): when each of its runs started by this computer's clock, which timestamps
were asked for, a fingerprint of the environment variables that look like a choice of version, and whether the record was
begun with --new-record.

It is one small file for each record, .tallylock/local/PLAN_ID.json. It stands outside the record's own folder, because older
versions and the ledger store take no file there that they do not know. Nothing checks it. No receipt, bundle or registry
entry holds it. No command needs it: without it, or when it is damaged, a record works as before, and what it would say is
not known. An entry names the receipt of its run, so one that was left behind never speaks for another run."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import os
from pathlib import Path
import secrets

from . import canonical
from .errors import TallyLockError
from .filesystem import read_regular


FOLDER = "local"
FORMAT = "tallylock.local.v1"
_LIMIT = 16 * 1024 * 1024
_TIME = "%Y-%m-%dT%H:%M:%SZ"


def now() -> datetime:
    return datetime.now(timezone.utc)


def _path(repo: Path, plan_id: str) -> Path:
    return Path(repo)/".tallylock"/FOLDER/f"{plan_id}.json"


def read(repo: Path, plan_id: str) -> dict | None:
    """The file of a record, or None when there is none that can be used."""
    try:
        data = read_regular(_path(repo, plan_id), _LIMIT)
        note = None if data is None else canonical.loads(data)
    except (OSError, TallyLockError):
        return None
    if (isinstance(note, dict) and note.get("format") == FORMAT and note.get("plan_id") == plan_id
            and type(note.get("plan_number")) is int and note["plan_number"] > 0 and type(note.get("new_record")) is bool
            and isinstance(note.get("runs"), dict)):
        return note
    return None


def runs(repo: Path, plan_id: str, entries: list) -> dict[int, dict]:
    """What the file has about these ledger entries, by their number."""
    kept = (read(repo, plan_id) or {}).get("runs", {})
    found = {entry["seq"]: kept.get(str(entry["seq"])) for entry in entries}
    return {entry["seq"]: item for entry in entries
            if isinstance(item := found[entry["seq"]], dict) and item.get("receipt_id") == entry["receipt_id"]}


def when(item: dict) -> datetime | None:
    """When a run started, by the clock of the computer that ran it."""
    try:
        return datetime.strptime(item.get("started_at"), _TIME).replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def fingerprint(plan_id: str, name: str, value: str) -> str:
    """Enough to see that a value is another one. It is not the value, but whoever has the file can test a guess with it."""
    return hashlib.sha256(b"\0".join((FORMAT.encode(), plan_id.encode(), name.encode(), os.fsencode(value)))).hexdigest()[:16]


def gone(repo: Path, here: set[str]) -> list[int]:
    """The numbers of the records that this folder had and that are not here any more: the file of a deleted record stays."""
    notes = (read(repo, path.stem) for path in (Path(repo)/".tallylock"/FOLDER).glob("*.json") if path.stem not in here)
    return [note["plan_number"] for note in notes if note is not None]


def begin(repo: Path, plan_id: str, number: int, new_record: bool) -> None:
    """The file of a record that was just made. The caller holds the lock for new plans."""
    _save(repo, {"format": FORMAT, "plan_id": plan_id, "plan_number": number, "new_record": new_record, "runs": {}})


def add(repo: Path, plan_id: str, number: int, entry: dict, started_at: datetime | str, asked: tuple, environment: dict | None) -> None:
    """Keep what is known about one run that is on record now. asked is whether the calendars were, and the hosts of the
    services; environment has a fingerprint, or None for a variable that was not set. The caller holds the run lock."""
    note = read(repo, plan_id) or {"format": FORMAT, "plan_id": plan_id, "plan_number": number, "new_record": False, "runs": {}}
    started = started_at if isinstance(started_at, str) else f"{started_at:{_TIME}}"
    item = {"receipt_id": entry["receipt_id"], "started_at": started, "environment": environment,
            "asked": {"calendars": bool(asked[0]), "services": list(asked[1])}}
    _save(repo, {**note, "runs": {**note["runs"], str(entry["seq"]): item}})


def merge(source: Path, into: Path, plan_id: str) -> None:
    """Take along what source has about the runs of a record. What is known in into stays."""
    theirs, ours = read(source, plan_id), read(into, plan_id)
    if theirs is not None:
        merged = theirs if ours is None else {**ours, "runs": {**theirs["runs"], **ours["runs"]}}
        if merged != ours:
            _save(into, merged)


def _save(repo: Path, note: dict) -> None:
    path = _path(repo, note["plan_id"])
    try:
        if path.parent.is_symlink():
            return
        path.parent.mkdir(exist_ok=True)
        for left in path.parent.glob(f".{path.name}.*.tmp"):
            left.unlink()  # From a run that was killed while it wrote.
        _write(path, canonical.dumps(note))
    except (OSError, TallyLockError):
        pass  # The record does not need it.


def _write(path: Path, data: bytes) -> None:
    """The whole file or none. It is not flushed to the drive as the record is: that takes time in every run, and a file that a
    power cut damaged is no loss."""
    temporary = path.with_name(f".{path.name}.{secrets.token_hex(8)}.tmp")
    temporary.write_bytes(data)
    os.replace(temporary, path)
