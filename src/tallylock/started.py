"""The note that an attempt has started (0.3, F-1).

It is on the drive before the command starts and goes away after the ledger line is. So a note that no live run stands
behind is an attempt that nobody recorded, for example after `kill -9` or a power cut.

It is in the repository's own git folder, because .tallylock may be committed at any moment, and in a clone the note
would stand for a run that was never started there. A linked worktree has a git folder of its own. Where the git folder
cannot be written, as in some sandboxes, or does not exist, the note is in the plan folder."""
from __future__ import annotations

from datetime import datetime, timezone
import fcntl
import os
from pathlib import Path
import subprocess

from . import canonical
from .errors import TallyLockError
from .filesystem import sync_folder, write_file
from .terminal import named


FILE = "run-started.json"
FORMAT = "tallylock.run-started.v1"
REASON = "TallyLock was stopped before this run could be recorded"
EXIT_CODE = -9  # Nobody saw how the command ended. A negative number stands for a signal, and 9 is the one we cannot catch.
_LIMIT = 4096


def mark(directory: Path, seq: int) -> int:
    """Note that attempt seq of the plan in directory starts now. Return this moment in nanoseconds, by the clock of the
    volume that holds the plan folder, wherever the note itself is. The caller holds the run lock."""
    note = canonical.dumps({"format": FORMAT, "seq": seq, "attempt_id": f"run-{seq}",
                            "started_at": f"{datetime.now(timezone.utc):%Y-%m-%dT%H:%M:%SZ}"})
    places = _places(directory)
    for path in places:
        try:
            if not path.parent.is_dir():
                path.parent.mkdir()
                sync_folder(path.parent.parent)
            for left in path.parent.glob(f".{path.name}.*.tmp"):
                left.unlink()  # From a run that was killed while it wrote its note.
            write_file(path, note)
            break
        except OSError as error:
            if path == places[-1]:
                raise TallyLockError(f"Nothing was run, because {named(path)} cannot be written: {error.strerror}", code=5) from error
    clock = directory/"run.lock"
    clock.touch()
    return clock.stat().st_mtime_ns


def read(directory: Path) -> dict | None:
    """The newest note of this plan, or None when there is none. A note that cannot be read is an error, because the
    attempt that it stands for would vanish without a word."""
    notes = [note for path in _places(directory) if (note := _load(path, directory)) is not None]
    return max(notes, key=lambda note: note["seq"], default=None)


def clear(directory: Path) -> None:
    """Remove the note. One that stays behind does no harm: its attempt is in the ledger, and the next run replaces it."""
    for path in _places(directory):
        try:
            path.unlink(missing_ok=True)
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
    return (note["seq"], alive) if note["seq"] > _listed(directory) else None


def _listed(directory: Path) -> int:
    path = directory/"ledger.jsonl"
    try:
        return path.read_bytes().count(b"\n") if path.is_file() else 0  # Nobody waits on a pipe.
    except OSError:
        return 0


def _saved(directory: Path, seq: int) -> bool:
    """Whether the receipt of an attempt is complete, so that the next run can list it with its own outcome."""
    receipt = directory/"attempts"/f"run-{seq}"
    return any(path.exists() for path in (receipt/"result.json", receipt/".prove"/"seal.json"))


def notice(directory: Path) -> str | None:
    """What to tell someone who reads a plan with an open attempt."""
    found = unrecorded(directory)
    if found is None:
        return None
    seq, alive = found
    if alive:
        return f"Attempt {seq} of plan {directory.name[:8]} is running now. It is not counted yet."
    entries = _listed(directory)
    while _saved(directory, entries + 1):
        entries += 1
    if seq > entries + 1:
        return ahead(directory, seq, entries).message  # The next run refuses it with the same words.
    return (f"Attempt {seq} of plan {directory.name[:8]} was started and never recorded, because TallyLock was stopped. "
            f"The next tallylock run counts it{'' if seq <= entries else ' as aborted'}, and so does tallylock refresh.")


def ahead(directory: Path, seq: int, entries: int) -> TallyLockError:
    """The error for a note that the ledger is too short for."""
    paths = " and ".join(named(path) for path in _places(directory) if os.path.lexists(path))
    return TallyLockError(
        f"Attempt {seq} of plan {directory.name[:8]} was started, but the ledger here ends with attempt {entries}. An older "
        f".tallylock folder seems to be checked out. Bring back the one with attempt {seq - 1}. If it is gone for good, "
        f"delete {paths} and run again.", code=5)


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


def _load(path: Path, directory: Path) -> dict | None:
    try:
        with open(path, "rb") as handle:
            note = canonical.loads(handle.read(_LIMIT))
        why = "it is damaged"
    except FileNotFoundError:
        return None
    except OSError as error:
        note, why = None, error.strerror
    except TallyLockError:
        note, why = None, "it is damaged"
    if (isinstance(note, dict) and set(note) == {"format", "seq", "attempt_id", "started_at"}
            and note["format"] == FORMAT and type(note["seq"]) is int and note["seq"] > 0
            and note["attempt_id"] == f"run-{note['seq']}" and isinstance(note["started_at"], str)):
        return note
    raise TallyLockError(
        f"{named(path)} cannot be used: {why}. It stands for a run of plan {directory.name[:8]} that was started, so an attempt may "
        "be missing from the ledger. Make the file readable if you can. If not, compare the ledger with the runs you "
        "started, then delete the file.", code=5)


def _places(directory: Path) -> list[Path]:
    """Where the note of a plan can be, the best place first."""
    folder = _git_folder(directory.absolute().parent.parent.parent)
    return [*([] if folder is None else [folder/"tallylock"/f"{directory.name}.json"]), directory/FILE]


def _git_folder(repo: Path) -> Path | None:
    """What `git rev-parse --absolute-git-dir` says in repo, or None when no repository starts there. Read from the files,
    because git itself refuses a repository of another user, which is common in containers."""
    name = repo/".git"
    try:
        if name.is_file():
            # A linked worktree or a submodule: one line that names the folder.
            kind, _, target = name.read_text("utf-8").rstrip("\n").partition(": ")
            name = repo/target if kind == "gitdir" else name
        elif not name.is_dir() and "GIT_DIR" in os.environ:
            done = subprocess.run(["git", "rev-parse", "--show-toplevel", "--absolute-git-dir"], cwd=repo,
                                  stdin=subprocess.DEVNULL, capture_output=True)
            top, _, target = os.fsdecode(done.stdout).rstrip("\n").partition("\n")
            name = Path(target) if target and os.path.samefile(top, repo) else name
        return name if name.is_dir() else None
    except (OSError, ValueError):
        return None
