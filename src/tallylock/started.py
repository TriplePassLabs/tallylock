"""The note that an attempt has started (0.3, F-1).

It is on the drive before the command starts and goes away after the ledger line is. So a note that no live run stands
behind is an attempt that nobody recorded, for example after `kill -9` or a power cut."""
from __future__ import annotations

from datetime import datetime, timezone
import fcntl
import os
from pathlib import Path

from . import canonical
from .errors import TallyLockError
from .filesystem import write_file


FILE = "run-started.json"
FORMAT = "tallylock.run-started.v1"
REASON = "TallyLock was stopped before this run could be recorded"
EXIT_CODE = -9  # Nobody saw how the command ended. A negative number stands for a signal, and 9 is the one we cannot catch.
_LIMIT = 4096


def mark(directory: Path, seq: int) -> int:
    """Note in the plan folder that attempt seq starts now. Return the note's modification time in nanoseconds, which
    is the start of the run by the clock of the volume that holds the repository. The caller holds the run lock."""
    note = {"format": FORMAT, "seq": seq, "attempt_id": f"run-{seq}",
            "started_at": f"{datetime.now(timezone.utc):%Y-%m-%dT%H:%M:%SZ}"}
    write_file(directory/FILE, canonical.dumps(note))
    return os.stat(directory/FILE).st_mtime_ns


def device(directory: Path) -> int:
    """The volume of the note. The time that mark returns compares only with files on it."""
    return os.stat(directory/FILE).st_dev


def read(directory: Path) -> dict | None:
    """The note of this plan, or None when there is none that we wrote."""
    try:
        with open(directory/FILE, "rb") as handle:
            note = canonical.loads(handle.read(_LIMIT))
    except (OSError, TallyLockError):
        return None
    valid = (isinstance(note, dict) and set(note) == {"format", "seq", "attempt_id", "started_at"}
             and note["format"] == FORMAT and type(note["seq"]) is int and note["seq"] > 0
             and note["attempt_id"] == f"run-{note['seq']}" and isinstance(note["started_at"], str))
    return note if valid else None


def clear(directory: Path) -> None:
    """Remove the note. One that stays behind does no harm: its attempt is in the ledger, and the next run removes it."""
    try:
        (directory/FILE).unlink(missing_ok=True)
    except OSError:
        pass


def unrecorded(directory: Path) -> tuple[int, bool] | None:
    """The number of an attempt that started and is not in the ledger, and whether its run is still alive. Writes
    nothing."""
    note = read(directory)
    if note is None:
        return None
    alive = locked(directory)
    # In this order: a run that ends in between has written its line and is not reported as lost.
    try:
        lines = (directory/"ledger.jsonl").read_bytes().count(b"\n")
    except OSError:
        lines = 0
    return (note["seq"], alive) if note["seq"] > lines else None


def notice(directory: Path) -> str | None:
    """What to tell someone who reads a plan with an open attempt."""
    found = unrecorded(directory)
    if found is None:
        return None
    seq, alive = found
    if alive:
        return f"Attempt {seq} of plan {directory.name[:8]} is running now. It is not counted yet."
    return (f"Attempt {seq} of plan {directory.name[:8]} was started and never recorded, because TallyLock was stopped. "
            "The next tallylock run counts it as aborted, and so does tallylock refresh.")


def locked(directory: Path) -> bool:
    """Whether a live run of this plan holds its run lock."""
    try:
        with open(directory/"run.lock", "rb") as lock:
            fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
    except BlockingIOError:
        return True
    except OSError:
        return False
    return False
