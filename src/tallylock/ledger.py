"""Plans of repeated attempts, their runs and the append-only run ledger."""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import datetime, timezone
import errno
import fcntl
from fractions import Fraction
import hashlib
import os
from pathlib import Path
import re
import secrets
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit

from opentimestamps.calendar import DEFAULT_AGGREGATORS

from . import (anchors, canonical, chain, command, local, rfc3161, schema, stamps, started, store, timestamping, transport, unicode15,
               verify)
from .errors import TallyLockError
from .filesystem import FINDER_FILE, Directory, read_regular, recover_lock, sync_folder, write_file as _write
from .terminal import named


LEDGER_FORMAT = "tallylock.ledger-entry.v1"
RECOVERED_FORMAT = "tallylock.ledger-recovered-entry.v1"
SETUP_FORMAT = "tallylock.setup.v1"
PLAN_FORMAT = "tallylock.plan.v1"
KEY_FORMAT = "tallylock.plan-key.v1"
ATTEMPT_FORMAT = "tallylock.attempt.v1"
PLAN_WAIT = 30  # Seconds to wait while another run makes its plan. That takes a moment.
STREAM_LIMIT = 64 * 1024 * 1024
MAX_ATTEMPTS = 10000
_LEDGER_LIMIT = 64 * 1024 * 1024
_LINE_LIMIT = 4096
_HEX = re.compile(r"[0-9a-f]{64}\Z")
_COMMIT = re.compile(r"[0-9a-f]{40}([0-9a-f]{24})?\Z")
_PROOF = re.compile(r"ledger-head-([1-9][0-9]{0,15})\.ots\Z")
_TOKEN = re.compile(r"ledger-head-([1-9][0-9]{0,15})\.([a-z0-9](?:[a-z0-9.-]{0,251}[a-z0-9])?)\.tsr\Z")
_OLD_STAGING = re.compile(r"[0-9a-f]{32}\Z")
_LEFTOVER = re.compile(r"\.(?:manifest\.json|ledger\.jsonl|ledger-head-.*|stamps-pending\.json)\.[0-9a-f]{16}\.tmp\Z")
_SETUP_LIMIT = 64 * 1024
_SETUP_OBJECTS = {"dataset": {"name", "version", "sha256"}, "harness": {"name", "version"},
                  "model": {"name", "revision"}}
_SETUP_FIELDS = {"format", "prompt_template_sha256", "decoding", "notes", *_SETUP_OBJECTS}
_SCORE = re.compile(rb"tallylock: score[ \t]*=[ \t]*(?:([0-9]{1,15})(?:\.([0-9]{1,40}))?(?:[eE]([+-]?[0-9]{1,2}))?|"
                    rb"([0-9]{1,15})/([0-9]{1,15}))[ \t]*\Z")
_SCORE_DECIMALS = 15
_FIELDS = {"format", "plan_id", "seq", "attempt_id", "receipt_id", "outcome", "exit_code",
           "duration_ms", "score", "argv", "prev_sha256"}
_RUN = re.compile(r"run-[1-9][0-9]{0,4}\Z")
OUTCOMES = ("completed", "failed", "aborted", "budget_exceeded")
NEW_RECORD = "To start again at run 1, add --new-record"
_NOT_TREE = "TallyLock plans need a git work tree. Run this inside a git repository."


class LedgerError(TallyLockError):
    """A ledger check failure; kind names what was wrong."""

    def __init__(self, kind: str, message: str) -> None:
        super().__init__(message, code=2)
        self.kind = kind


class PlanFull(TallyLockError):
    """The plan has used every attempt that it allows."""


@dataclass(frozen=True)
class Plan:
    repo: Path
    plan_id: str
    key: str
    argv: tuple[str, ...]
    max_attempts: int
    created: bool

    @property
    def directory(self) -> Path:
        return self.repo/".tallylock"/"plans"/self.plan_id


@dataclass(frozen=True)
class ImportRequest:
    """One import per attempt (0.2 step 2): the plan's lock and the export files, first file first."""
    lock: dict
    paths: tuple
    mode: str = "run"


def _require(condition, message, code=2):
    if not condition:
        raise TallyLockError(message, code=code)


def _git(repo: Path, args: list[str]) -> bytes:
    """What git prints. It goes into files and not into pipes: a program that git starts and that goes on, such as a file
    monitor, could hold a pipe open for good."""
    try:
        files = tempfile.TemporaryFile(), tempfile.TemporaryFile()
    except OSError:  # Nothing can be written here, as in a read-only container.
        files = subprocess.PIPE, subprocess.PIPE
    try:
        done = subprocess.run(["git", *args], cwd=repo, stdin=subprocess.DEVNULL, stdout=files[0], stderr=files[1])
    except OSError as error:
        raise TallyLockError(f"cannot run git: {error.strerror}", code=5) from error
    printed, said = done.stdout, done.stderr
    if printed is None:
        with files[0], files[1]:
            printed, said = (file.seek(0) or file.read() for file in files)
    _require(done.returncode == 0, said.decode(errors="replace").strip() or "git failed", code=5)
    return printed


def _decimal(digits: int, places: int) -> dict:
    """digits / 10**places. Python prints 5/6 with 16 decimals, more than a recorded score can hold, so what does not fit is
    rounded to the most decimals that do, 15 at most, half to even."""
    digits, places = digits * 10 ** max(0, -places), max(0, places)
    for kept in range(min(places, _SCORE_DECIMALS), -1, -1):
        numerator = round(Fraction(digits, 10 ** (places - kept)))
        if numerator <= canonical.MAX_SAFE_INTEGER:
            break
    return {"numerator": numerator, "denominator": 10 ** kept}


def _score(line: bytes) -> dict | None:
    match = _SCORE.fullmatch(line.rstrip(b"\r"))
    if match is None:
        return None
    whole, fraction, exponent, numerator, denominator = match.groups()
    if numerator is not None:
        value = {"numerator": int(numerator), "denominator": int(denominator)}
    else:
        value = _decimal(int(whole + (fraction or b"")), len(fraction or b"") - int(exponent or 0))
    if not 0 < value["denominator"] <= canonical.MAX_SAFE_INTEGER or value["numerator"] > canonical.MAX_SAFE_INTEGER:
        return None
    return value


class _Scanner:
    """Keep the last score line of a byte stream, holding only one bounded line."""

    def __init__(self) -> None:
        self.tail: bytes | None = b""
        self.score: dict | None = None

    def feed(self, chunk: bytes) -> None:
        parts = chunk.split(b"\n")
        for index, part in enumerate(parts):
            if self.tail is not None:
                self.tail = self.tail + part if len(self.tail) + len(part) <= _LINE_LIMIT else None
            if index < len(parts) - 1:
                self.finish()
                self.tail = b""

    def finish(self) -> None:
        if self.tail:
            self.score = _score(self.tail) or self.score


def parse_score(data: bytes) -> dict | None:
    """Return the value of the last `tallylock: score=` line, exact up to 15 decimals, or None."""
    scanner = _Scanner()
    scanner.feed(data)
    scanner.finish()
    return scanner.score


def is_int(value, low=-canonical.MAX_SAFE_INTEGER, high=canonical.MAX_SAFE_INTEGER) -> bool:
    """A JSON integer in range; booleans are never integers here."""
    return type(value) is int and low <= value <= high


def _argv(value) -> bool:
    return isinstance(value, list) and bool(value) and all(isinstance(item, str) and item for item in value)


def _aggregate(value) -> bool:
    return value is None or (isinstance(value, dict) and set(value) == {"numerator", "denominator"}
                             and is_int(value["numerator"], 0) and is_int(value["denominator"], 1))


def same(left, right) -> bool:
    """Exact JSON equality, so true never equals 1."""
    return canonical.dumps(left) == canonical.dumps(right)


def entry_problem(entry, plan_id: str) -> str | None:
    """Name the first ledger-line field that fails its type, or None when every field passes."""
    if not isinstance(entry, dict) or set(entry) != _FIELDS:
        return "fields"
    checks = (("format", entry["format"] in (LEDGER_FORMAT, RECOVERED_FORMAT)),
              ("plan_id", entry["plan_id"] == plan_id),
              ("seq", is_int(entry["seq"], 1)),
              ("attempt_id", isinstance(entry["attempt_id"], str) and _RUN.match(entry["attempt_id"]) is not None),
              ("receipt_id", isinstance(entry["receipt_id"], str) and _HEX.match(entry["receipt_id"]) is not None),
              ("outcome", entry["outcome"] in OUTCOMES),
              ("exit_code", is_int(entry["exit_code"])),
              ("duration_ms", is_int(entry["duration_ms"], 0)),
              ("score", _aggregate(entry["score"])),
              ("argv", _argv(entry["argv"])),
              ("prev_sha256", entry["prev_sha256"] is None
               or (isinstance(entry["prev_sha256"], str) and _HEX.match(entry["prev_sha256"]) is not None)))
    return next((name for name, ok in checks if not ok), None)


def attempt_problem(attempt) -> str | None:
    """Name the first tallylock_attempt field that fails its type, or None."""
    if not isinstance(attempt, dict):
        return "tallylock_attempt"
    checks = (("format", attempt.get("format") == ATTEMPT_FORMAT),
              ("exit_code", is_int(attempt.get("exit_code"))),
              ("duration_ms", is_int(attempt.get("duration_ms"), 0)),
              ("score", "score" in attempt and _aggregate(attempt["score"])),
              ("argv", _argv(attempt.get("argv"))))
    return next((name for name, ok in checks if not ok), None)


def plan_problem(manifest: dict) -> str | None:
    """Name the first tallylock_plan field that fails its type, or None."""
    info = manifest["metadata"].get("tallylock_plan")
    if not isinstance(info, dict):
        return "tallylock_plan"
    checks = (("format", info.get("format") == PLAN_FORMAT),
              ("plan_number", is_int(info.get("plan_number"), 1)),
              ("max_attempts", is_int(info.get("max_attempts"), 1, MAX_ATTEMPTS)),
              ("argv", _argv(info.get("argv"))))
    return next((name for name, ok in checks if not ok), None)


def _score_file(path: Path) -> tuple[dict | None, bytes | None]:
    try:
        if not path.is_file() or path.stat().st_size > _LINE_LIMIT:
            return None, None
        data = path.read_bytes()
        value = canonical.loads(data)
    except (TallyLockError, OSError):
        return None, None
    valid = (isinstance(value, dict) and set(value) == {"numerator", "denominator"}
             and all(type(value[k]) is int for k in value)
             and 0 <= value["numerator"] <= canonical.MAX_SAFE_INTEGER
             and 0 < value["denominator"] <= canonical.MAX_SAFE_INTEGER)
    return (value, data) if valid else (None, None)


def _text(value, label, limit=256):
    _require(isinstance(value, str) and 0 < len(value) <= limit,
             f"setup field {label} must be nonempty text up to {limit} characters")


def validate_setup(value) -> dict:
    """Check a tallylock.setup.v1 object and return it with its format named."""
    _require(isinstance(value, dict), "the setup file must hold a JSON object")
    for key in value:
        _require(key in _SETUP_FIELDS, f"the setup file has an unknown field {key!r}")
    _require(value.get("format", SETUP_FORMAT) == SETUP_FORMAT, f"the setup file format must be {SETUP_FORMAT}")
    for name, allowed in _SETUP_OBJECTS.items():
        if name not in value:
            continue
        _require(isinstance(value[name], dict), f"setup field {name} must be an object")
        for key, item in value[name].items():
            _require(key in allowed, f"setup field {name} has an unknown field {key!r}")
            if key == "sha256":
                _require(isinstance(item, str) and _HEX.fullmatch(item),
                         f"setup field {name}.sha256 must be 64 lowercase hex characters")
            else:
                _text(item, f"{name}.{key}")
    if "prompt_template_sha256" in value:
        _require(isinstance(value["prompt_template_sha256"], str) and _HEX.fullmatch(value["prompt_template_sha256"]),
                 "setup field prompt_template_sha256 must be 64 lowercase hex characters")
    if "decoding" in value:
        decoding = value["decoding"]
        _require(isinstance(decoding, dict) and len(decoding) <= 64, "setup field decoding must be an object")
        for key, item in decoding.items():
            _require(0 < len(key) <= 64, "setup field decoding names must be 1 to 64 characters")
            _require(type(item) in (str, int, bool) and (type(item) is not str or len(item) <= 256),
                     "setup field decoding values must be strings, integers or booleans")
    if "notes" in value:
        _text(value["notes"], "notes", 4096)
    return {**value, "format": SETUP_FORMAT}


def read_setup(path) -> dict:
    """Read and check a JSON setup file; floats are refused, so decimals are written as strings."""
    path = Path(path)
    _require(path.is_file(), f"setup file {str(path)!r} was not found")
    _require(path.stat().st_size <= _SETUP_LIMIT, "the setup file exceeds 64 KiB")
    try:
        value = canonical.loads(path.read_bytes())
    except TallyLockError as error:
        raise TallyLockError(f"the setup file is not valid JSON: {error.message}. "
                             "Write decimals as strings.") from None
    return validate_setup(value)


def plan_setup(setup=None, dataset=None) -> dict | None:
    """The setup a plan records: the setup file, with the name and SHA-256 of a dataset file added when one is given."""
    value = None if setup is None else read_setup(setup)
    if dataset is None:
        return value
    path = Path(dataset)
    _require(value is None or "dataset" not in value, "the setup file already names a dataset, so --dataset cannot")
    digest = _dataset_digest(path)
    _require(digest is not None, f"dataset file {str(path)!r} was not found")
    return validate_setup({**(value or {}), "dataset": {"name": path.name, "sha256": digest}})


def _dataset_digest(path: Path) -> str | None:
    if not path.is_file():
        return None
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _same_dataset(manifest: dict, dataset) -> None:
    """The dataset file still has the SHA-256 the plan recorded (0.3 C-2). Every attempt before this one is recorded."""
    recorded = manifest["metadata"]["tallylock_plan"]["setup"]["dataset"]["sha256"]
    _require(_dataset_digest(Path(dataset)) == recorded,
             f"dataset file {str(dataset)!r} changed after this plan recorded it, so the run stopped. The attempts so "
             "far are recorded and may have used different files. Run again to start a new plan for the file as it is now")


def plan_identity(repo: Path, argv, *, configs=(), max_attempts: int = 100, setup: dict | None = None,
                  git=None, lock: dict | None = None) -> dict:
    """Digest the commit, tracked changes, command, declared configs, setup, attempt budget and any import lock."""
    git = _git if git is None else git
    repo = Path(repo)
    _require(isinstance(argv, (list, tuple)) and argv and all(isinstance(a, str) and a for a in argv),
             "the command must be a nonempty list of nonempty strings")
    _require(type(max_attempts) is int and 1 <= max_attempts <= MAX_ATTEMPTS,
             f"max attempts must be an integer from 1 to {MAX_ATTEMPTS}")
    try:
        inside = git(repo, ["rev-parse", "--is-inside-work-tree"]).strip() == b"true"
    except TallyLockError:
        inside = False
    _require(inside, _NOT_TREE)
    try:
        head = git(repo, ["rev-parse", "--verify", "HEAD"]).decode("ascii", "replace").strip()
    except TallyLockError:
        head = ""
    _require(_COMMIT.fullmatch(head), "TallyLock plans need at least one git commit. Commit your work first.")
    diff = git(repo, ["diff", "--no-ext-diff", "--no-textconv", "--no-color", "--binary", "HEAD",
                      "--", ".", ":(exclude).tallylock"])
    digests = {}
    for name in configs:
        name = str(name)
        relative = Path(name)
        _require(not relative.is_absolute() and ".." not in relative.parts and (repo/relative).is_file(),
                 f"config file {name!r} must be a file inside the repository")
        digests[relative.as_posix()] = _dataset_digest(repo/relative)
    identity = {"format": KEY_FORMAT, "head": head, "diff_sha256": hashlib.sha256(diff).hexdigest(),
                "argv": list(argv), "configs": digests, "max_attempts": max_attempts}
    if setup is not None:
        identity["setup"] = validate_setup(setup)
    if lock is not None:
        # R-3: the lock is part of the plan, so a new lock is a new plan; plans without one keep their exact key.
        from .imports import lock as locks
        identity["lock"] = locks.validate(lock)
    identity["key"] = canonical.digest(identity)
    return identity


def load_plan(repo: Path, plan_id: str) -> dict:
    """Return a plan's frozen manifest after checking it against its ID."""
    _require(isinstance(plan_id, str) and _HEX.fullmatch(plan_id), "plan IDs are 64 lowercase hex characters")
    path = Path(repo)/".tallylock"/"plans"/plan_id/"manifest.json"
    _require(path.is_file(), f"plan {plan_id[:8]} was not found")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != plan_id:
        raise LedgerError("plan_invalid", f"plan {plan_id[:8]} manifest does not match its ID")
    manifest = schema.validate_manifest(canonical.loads(data))
    if plan_problem(manifest) is not None:
        raise LedgerError("plan_invalid", f"plan {plan_id[:8]} is not a TallyLock plan")
    if manifest["metadata"]["tallylock_plan"]["max_attempts"] != len(manifest["attempts"]):
        raise LedgerError("plan_invalid", f"plan {plan_id[:8]} declares a different number of attempts")
    return manifest


def list_plans(repo: Path) -> list[str]:
    """List plan IDs with valid manifests, in plan-number order."""
    return [plan_id for plan_id, _ in _listed(repo)]


def numbered(repo: Path) -> int:
    """The second number in "4 of 5 in repo": the highest number that this folder ever gave to a record, as far as it knows, or how
    many records it holds when that is more, as after a merge. So a record that was deleted leaves a gap."""
    listed = _listed(repo)
    highest, gone = max([len(listed), *(info["plan_number"] for _, info in listed)]), local.gone(repo, {plan_id for plan_id, _ in listed})
    # Nothing checks a local file, so a number that this folder cannot have given is passed over. Records that a version before
    # 0.3.6 made leave no such file when somebody deletes them, so there is room for a thousand of those.
    return max([highest, *(number for number in gone if number <= highest + len(gone) + 1000)])


def _listed(repo: Path) -> list[tuple[str, dict]]:
    """The ID of every record with what its manifest says about the plan, in the order of their numbers."""
    root = Path(repo)/".tallylock"/"plans"
    found = []
    for path in root.iterdir() if root.is_dir() else ():
        if _HEX.fullmatch(path.name) and (path/"manifest.json").is_file():
            try:
                manifest = load_plan(repo, path.name)
            except TallyLockError:
                continue
            found.append((path.name, manifest["metadata"]["tallylock_plan"]))
    return sorted(found, key=lambda item: (item[1]["plan_number"], item[0]))


def start_plan(repo: Path, argv, *, configs=(), max_attempts: int = 100, setup=None, git=None, lock=None,
               dataset=None, new_record: bool = False) -> Plan:
    """Resolve the plan for this exact setup, freezing a new one when the key changed. With new_record it is a new one in any
    case, with the same key and the next number. The runs after that go to the newest."""
    repo = Path(repo)
    setup = plan_setup(setup, dataset)
    identity = plan_identity(repo, argv, configs=configs, max_attempts=max_attempts, setup=setup, git=git, lock=lock)
    plan_id = None if new_record else _plan_with(repo, identity["key"])
    if plan_id is None:
        (repo/".tallylock").mkdir(exist_ok=True)
        # Runs that start at the same moment must not each make a plan of their own, so look again inside the lock.
        with _exclusive(repo/".tallylock"/"plans.lock", PLAN_WAIT, "another tallylock process is making a plan here"):
            plan_id = None if new_record else _plan_with(repo, identity["key"])
            if plan_id is None:
                return _new_plan(repo, argv, max_attempts, identity, new_record)
    return Plan(repo, plan_id, identity["key"], tuple(argv), max_attempts, False)


def with_key(repo: Path, key: str) -> list[str]:
    """The records with this key, in the order of their numbers. The next run goes to the last of them."""
    return [plan_id for plan_id, info in _listed(repo) if info["key"] == key]


def newest(repo: Path, plan_id: str) -> str:
    """The record that a plain run of this record's code and command adds to."""
    return with_key(repo, load_plan(repo, plan_id)["metadata"]["tallylock_plan"]["key"])[-1]


def alike(repo: Path, plan_id: str) -> list[str]:
    """The records of the same code and command as this one, with itself, and with the same lock and settings. Another
    --max-attempts makes no difference here: it begins a new record just as --new-record does."""
    found = {other: {name: value for name, value in info.items() if name not in ("plan_number", "max_attempts", "key")}
             for other, info in _listed(repo)}
    return [other for other in found if found[other] == found.get(plan_id)]


def _plan_with(repo: Path, key: str) -> str | None:
    return next(reversed(with_key(repo, key)), None)


def room(plan: Plan) -> int:
    """How many more attempts the plan allows. One that was started and never recorded has its place: the next run records it."""
    lost = started.unrecorded(plan.directory)
    return plan.max_attempts - (len(_read(plan.repo, plan.plan_id)[0]) if lost is None else lost[0])


def split_plans(repo: Path) -> list[list[str]]:
    """Records of one code and command that nobody is known to have begun with --new-record. A merge of two folders makes them, and
    0.2 did when runs started at the same moment."""
    groups = {}
    for plan_id, info in _listed(repo):
        if not (local.read(repo, plan_id) or {}).get("new_record"):
            groups.setdefault(info["key"], []).append(plan_id)
    return [group for group in groups.values() if len(group) > 1]


def _drop_half_made(plans: Path) -> None:
    """Remove the plan folders of runs that were killed while they made one. The caller holds the lock for new plans."""
    for folder in list(plans.iterdir()) if plans.is_dir() else ():
        if _HEX.fullmatch(folder.name) and folder.is_dir() and _half_made(folder):
            shutil.rmtree(folder, ignore_errors=True)


def _half_made(folder: Path) -> bool:
    """Only what _new_plan writes before the plan's manifest. Anything else may be a plan that someone copies in or
    repairs just now."""
    first = folder/"attempts"/"run-1"
    inside = {path.name for path in first.iterdir()} if first.is_dir() else set()
    return (all(path.name == "attempts" or _LEFTOVER.fullmatch(path.name) for path in folder.iterdir())
            and all(path == first for path in folder.glob("attempts/*"))
            and all(name in {".prove", "manifest.json"} or name.startswith(".prove-tmp-") for name in inside)
            and (not inside or ".prove" in inside) and not (first/".prove"/"seal.json").exists())


def _new_plan(repo: Path, argv, max_attempts: int, identity: dict, new_record: bool) -> Plan:
    _drop_half_made(repo/".tallylock"/"plans")
    manifest = schema.default_manifest("TallyLock plan")
    manifest["description"] = "Repeated attempts of one fixed command and configuration."
    manifest["attempts"] = [{"id": f"run-{n}", "sample_ids": []} for n in range(1, max_attempts + 1)]
    manifest["stopping_rule"] = f"at most {max_attempts} attempts; every attempt is recorded in the plan ledger"
    manifest["metadata"]["tallylock_plan"] = {"format": PLAN_FORMAT, "plan_number": min(numbered(repo) + 1, canonical.MAX_SAFE_INTEGER),
                                              **{k: v for k, v in identity.items() if k != "format"}}
    plan_id = canonical.digest(manifest)
    plan = Plan(repo, plan_id, identity["key"], tuple(argv), max_attempts, True)
    first = plan.directory/"attempts"/"run-1"
    first.mkdir(parents=True)
    # The names of new folders are as durable as what is written in them.
    for folder in (first.parent, plan.directory.parent, plan.directory.parent.parent, repo):
        sync_folder(folder)
    _require(store.register(manifest, first) == plan_id, "plan registration ID differs", code=5)
    _write(plan.directory/"manifest.json", (first/"manifest.json").read_bytes(), replace=False)
    local.begin(repo, plan_id, manifest["metadata"]["tallylock_plan"]["plan_number"], new_record)
    return plan


def aborted(repo: Path, plan_id: str) -> int:
    """How many of the plan's failed attempts were stopped before their command ended by itself."""
    return sum(entry["outcome"] == "aborted" for entry in _read(repo, plan_id)[0])


def _read(repo: Path, plan_id: str) -> tuple[list[dict], list[bytes]]:
    """Parse the ledger and check order, contiguity and chaining, without receipts."""
    path = Path(repo)/".tallylock"/"plans"/plan_id/"ledger.jsonl"
    if not path.exists():
        return [], []
    _require(path.stat().st_size <= _LEDGER_LIMIT, "ledger exceeds its size limit")
    data = read_regular(path, _LEDGER_LIMIT, follow=True)
    if data is None:
        raise LedgerError("malformed", "the ledger cannot be read as a file")
    if data and not data.endswith(b"\n"):
        raise LedgerError("malformed", "the ledger ends with a partial line")
    lines = data.split(b"\n")[:-1]
    entries = []
    for number, line in enumerate(lines, 1):
        try:
            entry = canonical.loads(line)
        except TallyLockError:
            raise LedgerError("malformed", f"ledger line {number} is not valid JSON") from None
        if entry_problem(entry, plan_id) is not None or canonical.dumps(entry) != line:
            raise LedgerError("malformed", f"ledger line {number} is not a canonical ledger entry")
        entries.append(entry)
    seqs = [entry["seq"] for entry in entries]
    if len(set(seqs)) != len(seqs):
        raise LedgerError("duplicated", "the ledger repeats an attempt")
    if sorted(seqs) != list(range(1, len(seqs) + 1)):
        raise LedgerError("removed", "the ledger is missing an attempt")
    if seqs != sorted(seqs):
        raise LedgerError("reordered", "ledger attempts are out of order")
    previous = None
    for entry, line in zip(entries, lines):
        if entry["prev_sha256"] != previous or entry["attempt_id"] != f"run-{entry['seq']}":
            raise LedgerError("edited", f"ledger entry {entry['seq']} does not chain to the entry before it")
        previous = hashlib.sha256(line).hexdigest()
    return entries, lines


def ledger_head(repo: Path, plan_id: str) -> str | None:
    """SHA256 of the last canonical ledger line; it commits to every earlier line."""
    load_plan(repo, plan_id)
    _, lines = _read(repo, plan_id)
    return hashlib.sha256(lines[-1]).hexdigest() if lines else None


@contextmanager
def _exclusive(path: Path, wait: float, refusal: str):
    """Hold the lock file at path; give up with the refusal after so many seconds."""
    end = time.monotonic() + wait
    with open(path, "a+b") as lock:
        while True:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= end:
                    raise TallyLockError(refusal, code=5) from None
                time.sleep(.02)
        yield


@contextmanager
def _lock(directory: Path):
    # Not at once: started.locked() holds it for an instant when someone only looks.
    with _exclusive(directory/"run.lock", .3, "another tallylock run is using this plan"):
        # The holder is the only writer, so an unfinished file here was left by a crash.
        for path in directory.iterdir():
            if _LEFTOVER.fullmatch(path.name):
                path.unlink(missing_ok=True)
        yield


def _receipt_problem(checked) -> str:
    """Why a receipt failed. First the one cause that its owner can fix without losing anything."""
    messages = [item["message"] for item in checked.report["errors"]]
    return "".join(f": {message}" for message in ([m for m in messages if FINDER_FILE in m] or messages)[:1])


def _recover(plan_id: str, manifest: dict, directory: Path, entries: list, lines: list) -> list[int]:
    """Append entries for sealed attempts the ledger lost; the caller holds the run lock."""
    info = manifest["metadata"]["tallylock_plan"]
    recovered = []
    _sweep(directory)
    note = started.read(directory)
    while len(entries) < len(manifest["attempts"]):
        seq = len(entries) + 1
        receipt = directory/"attempts"/f"run-{seq}"
        _release(receipt)
        published = (receipt/"result.json").exists()
        if (receipt/".prove"/"seal.json").exists() and (
                not published or (receipt/".prove"/"pending-write.json").exists()):
            store.recover_seal(receipt)  # Killed between the complete seal and the end of its publication.
        elif not published:
            if note is None or note["seq"] != seq:
                break
            _seal_unrecorded(manifest, receipt, seq)
        checked = verify.full(receipt, policy="integrity-only")
        if checked.code != 0:
            raise LedgerError("receipt_invalid", f"sealed attempt run-{seq} failed verification and cannot be recovered"
                                                 + _receipt_problem(checked))
        data = (receipt/"result.json").read_bytes()
        result = canonical.loads(data)
        attempt = result["metadata"].get("tallylock_attempt")
        aggregate = result["score"]["aggregate"] if result["score"] is not None else None
        if not (result["registration_id"] == plan_id and result["attempt_id"] == f"run-{seq}"
                and attempt_problem(attempt) is None
                and same(attempt["argv"], info["argv"]) and same(attempt["score"], aggregate)):
            raise LedgerError("receipt_invalid", f"sealed attempt run-{seq} does not belong to this plan")
        entry = {"format": RECOVERED_FORMAT, "plan_id": plan_id, "seq": seq, "attempt_id": f"run-{seq}",
                 "receipt_id": hashlib.sha256(data).hexdigest(), "outcome": result["outcome"],
                 "exit_code": attempt["exit_code"], "duration_ms": attempt["duration_ms"], "score": aggregate,
                 "argv": list(info["argv"]), "prev_sha256": hashlib.sha256(lines[-1]).hexdigest() if lines else None}
        entries.append(entry)
        lines.append(canonical.dumps(entry))
        recovered.append(seq)
    if recovered:
        _write(directory/"ledger.jsonl", b"".join(item + b"\n" for item in lines))
        if note is not None and note["seq"] in recovered:
            asked = stamps.Pending(directory).heads.get(note["seq"], (False, ()))
            local.add(directory.parents[2], plan_id, info["plan_number"], entries[note["seq"] - 1], note["started_at"], asked, None)
    if note is not None:
        if note["seq"] > len(entries):
            raise started.ahead(directory, note["seq"], len(entries))
        started.clear(directory)
    return recovered


def _seal_unrecorded(manifest: dict, receipt: Path, seq: int) -> None:
    """Seal an attempt that started under a run that was killed. Nothing it left can be told apart, so it holds no file."""
    _prepare(manifest, receipt)
    store.seal(receipt, attempt_id=f"run-{seq}", outcome="aborted", reason=started.REASON,
               metadata={"tallylock_attempt": unrecorded(manifest["metadata"]["tallylock_plan"]["argv"], seq)})


def unrecorded(argv: list, seq: int) -> dict:
    """What an attempt says about itself when nobody saw it end."""
    return {"format": ATTEMPT_FORMAT, "argv": argv, "executed_argv": _executed(argv, seq), "seed": seq,
            "exit_code": started.EXIT_CODE, "duration_ms": 0, "score": None, "score_source": None, "streams": None,
            "outputs": None}


def _executed(argv: list, seq: int) -> list:
    """{seed} in the command becomes the attempt number; the plan keeps the template."""
    return [arg.replace("{seed}", str(seq)) for arg in argv]


def _numbered(path, seq: int) -> Path | None:
    """{seed} in the name of a results file becomes the attempt number too."""
    return None if path is None else Path(str(path).replace("{seed}", str(seq)))


def _prepare(manifest: dict, receipt: Path) -> None:
    """Make a receipt folder ready for a seal, also after one that failed or never came."""
    receipt.mkdir(parents=True, exist_ok=True)
    _release(receipt)
    _tidy(receipt)
    shutil.rmtree(receipt/".prove"/"staging", ignore_errors=True)
    store.register(manifest, receipt)


def _tidy(receipt: Path) -> None:
    """Remove the file that the macOS Finder leaves in a folder it shows. A sealed receipt with one fails its check."""
    try:
        (receipt/FINDER_FILE).unlink(missing_ok=True)
    except OSError:
        pass  # Not a file, so not the Finder's. The seal refuses it.


def _staging(directory: Path) -> str:
    """The start of the names of a plan's staging folders. Only the holder of the plan's run lock has one."""
    return f"{directory.name[:16]}-"


def _sweep(directory: Path) -> None:
    """Remove the staging folders of runs that were killed. The caller holds the run lock and has none itself yet."""
    root = directory.parent.parent/"staging"
    if not root.is_dir():
        return
    # 0.2 did not put the plan in the name, so those wait until no plan has a live run.
    others = [path for path in directory.parent.iterdir() if path != directory]
    quiet = not any(started.locked(path) for path in others)
    for path in list(root.iterdir()):
        if path.name.startswith(_staging(directory)) or (quiet and _OLD_STAGING.fullmatch(path.name)):
            shutil.rmtree(path, ignore_errors=True)


def recover(repo: Path, plan_id: str) -> dict:
    """Append ledger entries for attempts sealed before a crash, marked as recovered; idempotent."""
    repo = Path(repo)
    manifest = load_plan(repo, plan_id)
    directory = repo/".tallylock"/"plans"/plan_id
    with _lock(directory):
        entries, lines = _read(repo, plan_id)
        recovered = _recover(plan_id, manifest, directory, entries, lines)
    return {"format": "tallylock.ledger-recovery.v1", "plan_id": plan_id,
            "state": "recovered" if recovered else "unchanged", "recovered": recovered}


def anchor_head(repo: Path, plan_id: str, *, seq: int | None = None, submit=None) -> dict:
    """Submit one ledger head digest to the calendars and store its detached proof."""
    load_plan(repo, plan_id)
    _, lines = _read(repo, plan_id)
    _require(lines, "the ledger is empty. Run an attempt first.", code=3)
    seq = len(lines) if seq is None else seq
    _require(type(seq) is int and 1 <= seq <= len(lines), "no such ledger entry")
    head = hashlib.sha256(lines[seq - 1]).hexdigest()
    relative = f".tallylock/plans/{plan_id}/ledger-head-{seq}.ots"
    path = Path(repo)/relative
    report = {"format": "tallylock.ledger-anchor.v1", "plan_id": plan_id, "seq": seq,
              "head_sha256": head, "proof": relative, "warnings": []}
    if path.exists():
        anchors.inspect(path.read_bytes(), head)
        return {**report, "state": "unchanged"}
    with stamps.Stamper(path.parent, submit=submit) as stamper:
        stamper.ask(seq, head, origins=DEFAULT_AGGREGATORS)
    asked = stamper.anchor_report(seq)
    report["warnings"] = [f"{origin}: calendar request failed" for origin in DEFAULT_AGGREGATORS
                          if origin in stamper.heads[seq].failed | stamper.heads[seq].waiting]
    _require(asked["submitted"], asked.get("warning"), code=5)
    return {**report, "state": asked["state"]}


def upgrade_heads(repo: Path, plan_id: str, *, upgrade=None, wait: float | None = None) -> dict:
    """Ask calendars to complete pending ledger-head proofs, newest head first, within wait seconds, 120 by default."""
    upgrade = transport.upgrade if upgrade is None else upgrade
    repo = Path(repo)
    load_plan(repo, plan_id)
    directory = repo/".tallylock"/"plans"/plan_id
    with _lock(directory):
        _, lines = _read(repo, plan_id)
        stored = sorted(((int(match.group(1)), path) for path in directory.iterdir()
                         if (match := _PROOF.fullmatch(path.name))), reverse=True)
        heads, warnings, count = [], [], 0
        deadline = time.monotonic() + (120 if wait is None else wait)
        for seq, path in stored:
            if seq > len(lines):
                raise LedgerError("removed", f"anchored ledger head {seq} is missing from the ledger")
            _require(path.stat().st_size <= anchors.MAX_PROOF_BYTES, "ledger head proof exceeds its byte limit")
            head = hashlib.sha256(lines[seq - 1]).hexdigest()
            original = proof = path.read_bytes()
            try:
                info = anchors.inspect(proof, head)
            except TallyLockError:
                raise LedgerError("anchor_mismatch", f"anchored ledger head {seq} does not match the ledger") from None
            attempts = failures = 0
            deferred = []
            jobs = [] if info["bitcoin_heights"] else timestamping._jobs(f"head {seq}", proof, None, head, "upgrade", warnings)
            for _, origin, commitment, _ in jobs:
                if count >= 8 or time.monotonic() >= deadline:
                    deferred.append(int(time.time()) + 300)
                    continue
                count += 1
                attempts += 1
                try:
                    response = upgrade(origin, commitment, deadline=deadline)
                except transport.RetryDeferred as error:
                    deferred.append(error.next_retry_at)
                    continue
                except TallyLockError as error:
                    if error.code != 5:
                        raise
                    failures += 1
                    if len(warnings) < 16:
                        warnings.append(f"head {seq}: calendar request failed")
                    continue
                if response is None:
                    continue
                try:
                    proof = timestamping._merge(proof, head, None, commitment, response)
                except TallyLockError:
                    failures += 1
                    if len(warnings) < 16:
                        warnings.append(f"head {seq}: invalid calendar proof")
            if proof != original:
                history = directory/"proof-history"/f"ledger-head-{seq}"
                history.mkdir(parents=True, exist_ok=True)
                backup = history/f"{hashlib.sha256(original).hexdigest()}.ots"
                if not backup.exists():
                    _write(backup, original, replace=False)
                _write(path, proof)
                info = anchors.inspect(proof, head)
                state = "attestation_present" if info["bitcoin_heights"] else "pending"
            elif deferred:
                state = "retry_wait"
            elif attempts and failures == attempts:
                state = "failed"
            else:
                state = "unchanged"
            heads.append({"seq": seq, "state": state, "proof": f".tallylock/plans/{plan_id}/{path.name}",
                          "bitcoin_heights": info["bitcoin_heights"], "pending_count": info["pending_count"],
                          "next_retry_at": min(deferred) if deferred else None})
    return {"format": "tallylock.ledger-upgrade.v1", "plan_id": plan_id, "heads": heads, "warnings": warnings}


def _services(tsas) -> list[tuple[str, str]]:
    tsas = rfc3161.DEFAULT_TSAS if tsas is None else tsas
    _require(isinstance(tsas, (list, tuple)) and 1 <= len(tsas) <= 8, "list one to eight timestamp services")
    found = []
    for url in tsas:
        try:
            parsed = urlsplit(url)
            host = parsed.hostname
            valid = (parsed.scheme in {"http", "https"} and host is not None and stamps.HOST.fullmatch(host)
                     and parsed.username is None and parsed.password is None)
        except (TypeError, ValueError, AttributeError):
            valid = False
        _require(valid, f"timestamp service {url!r} is not an http or https URL")
        _require(host not in {known for _, known in found}, f"timestamp service host {named(host)} is listed twice")
        found.append((url, host))
    return found


def _limit(wait: float | None) -> dict:
    """How long a Stamper waits; without a number its own limit holds."""
    return {} if wait is None else {"limit": wait}


def timestamp_head(repo: Path, plan_id: str, *, seq: int | None = None, tsas=None, post=None,
                   wait: float | None = None) -> dict:
    """Get an RFC 3161 token for one ledger head from each service; failures are reported, never raised."""
    services = _services(tsas)
    load_plan(repo, plan_id)
    _, lines = _read(repo, plan_id)
    _require(lines, "the ledger is empty. Run an attempt first.", code=3)
    seq = len(lines) if seq is None else seq
    _require(type(seq) is int and 1 <= seq <= len(lines), "no such ledger entry")
    head = hashlib.sha256(lines[seq - 1]).hexdigest()
    directory = Path(repo)/".tallylock"/"plans"/plan_id
    results = {}
    for url, host in services:
        path = stamps.token_path(directory, seq, host)
        if not path.exists():
            continue
        item = results[host] = {"url": url, "tsa": host, "state": "failed", "token": None, "time": None,
                                "signer": None, "reason": None}
        try:
            _require(path.stat().st_size <= rfc3161.TOKEN_LIMIT, "the stored timestamp token is too large")
            checked = rfc3161.verify(path.read_bytes(), bytes.fromhex(head))
            item.update(state="unchanged", token=f".tallylock/plans/{plan_id}/{path.name}", time=checked["time"],
                        signer=checked["tsa"])
        except TallyLockError as error:
            item["reason"] = error.message
    with stamps.Stamper(directory, post=post, **_limit(wait)) as stamper:
        stamper.ask(seq, head, services=[(url, host) for url, host in services if host not in results])
    results.update({item["tsa"]: item for item in stamper.heads[seq].tokens})
    results = [results[host] for _, host in services]
    return {"format": "tallylock.ledger-tsa.v1", "plan_id": plan_id, "seq": seq, "head_sha256": head,
            "state": stamps.overall(results), "tsas": results}


def wanted_stamps(repo: Path, plan_id: str) -> tuple[bool, bool]:
    """Whether a record wants any timestamp: its last run asked for one, or an older run still waits for its own. And whether the
    last run asked an instant service. The local file says it. A record without it wanted both when it has a stamp or waits for one."""
    entries, _ = _read(repo, plan_id)
    directory = Path(repo)/".tallylock"/"plans"/plan_id
    asked, waits = local.runs(repo, plan_id, entries[-1:]).get(len(entries), {}).get("asked"), bool(stamps.Pending(directory).heads)
    if isinstance(asked, dict):
        return bool(asked.get("calendars") or asked.get("services")) or waits, bool(asked.get("services"))
    stamped = bool(entries) and (waits or any(directory.glob("ledger-head-*")))
    return stamped, stamped


def finish_stamps(repo: Path, plan_id: str, *, tsas=None, submit=None, post=None, wait: float | None = None) -> dict:
    """Ask again for every stamp an earlier run did not get; return the ones still missing, by sequence number."""
    known = {host: url for url, host in _services(tsas)}
    load_plan(repo, plan_id)
    directory = Path(repo)/".tallylock"/"plans"/plan_id
    with _lock(directory):
        _, lines = _read(repo, plan_id)
        pending = stamps.Pending(directory)
        with stamps.Stamper(directory, submit=submit, post=post,
                            limit=stamps.REFRESH_WAIT if wait is None else wait) as stamper:
            for seq, (calendars, hosts) in sorted(pending.settle(len(lines)).items(), reverse=True):
                stamper.ask(seq, hashlib.sha256(lines[seq - 1]).hexdigest(),
                            origins=DEFAULT_AGGREGATORS if calendars else (),
                            services=[(known[host], host) for host in hosts if host in known])
        return pending.settle(len(lines))


def _view(chain_cache):
    return None if chain_cache is None else chain.prepare(chain_cache)


def verify_anchor(repo: Path, plan_id: str, seq: int, *, chain_cache: dict | None = None,
                  minimum_confirmations: int = 6) -> dict:
    """Check one stored ledger-head proof offline against an explicit chain cache."""
    load_plan(repo, plan_id)
    _, lines = _read(repo, plan_id)
    _require(type(seq) is int and 1 <= seq <= len(lines), "no such ledger entry")
    head = hashlib.sha256(lines[seq - 1]).hexdigest()
    path = Path(repo)/".tallylock"/"plans"/plan_id/f"ledger-head-{seq}.ots"
    data = path.read_bytes() if path.is_file() else None
    result = anchors.verify(data, head, _view(chain_cache), minimum_confirmations=minimum_confirmations)
    return {"seq": seq, "head_sha256": head, **result}


def check_heads_online(repo: Path, plan_id: str, *, minimum_confirmations: int = 6) -> dict:
    """Check completed ledger-head proofs against two public header providers; pending proofs only report."""
    from . import headers
    load_plan(repo, plan_id)
    _, lines = _read(repo, plan_id)
    directory = Path(repo)/".tallylock"/"plans"/plan_id
    found = sorted((int(match.group(1)), path) for path in directory.iterdir()
                   if (match := _PROOF.fullmatch(path.name)) and int(match.group(1)) <= len(lines))
    heads, heights = [], set()
    # Newest heads first: they cover every earlier entry, and one provider check takes at most 16 blocks.
    for seq, path in reversed(found):
        item = {"seq": seq, "head_sha256": hashlib.sha256(lines[seq - 1]).hexdigest(), "state": "pending",
                "height": None, "confirmations": None, "reason": None}
        data = None
        try:
            _require(path.stat().st_size <= anchors.MAX_PROOF_BYTES, "ledger head proof exceeds its byte limit")
            data = path.read_bytes()
            attested = anchors.inspect(data, item["head_sha256"])["bitcoin_heights"]
        except TallyLockError as error:
            item.update(state="failed", reason=error.message)
        else:
            if attested and len(heights | set(attested)) > headers.MAX_HEIGHTS:
                item.update(state="skipped", reason="too many separate blocks to check at once")
            elif attested:
                heights.update(attested)
                item["state"] = "to_check"
        heads.append((item, data))
    view = providers = None
    try:
        if heights:
            checked = headers.check(headers.observe(sorted(heights)))
            view, providers = checked.view, checked.summary
    except TallyLockError as error:
        for item, _ in heads:
            if item["state"] == "to_check":
                item.update(state="failed", reason=error.message)
    for item, data in heads:
        if item["state"] != "to_check":
            continue
        try:
            result = anchors.verify(data, item["head_sha256"], view, minimum_confirmations=minimum_confirmations)
        except TallyLockError as error:
            item.update(state="failed", reason=error.message)
            continue
        item.update(height=result["height"], confirmations=result["confirmations"])
        if result["state"] == "anchored":
            item["state"] = "checked"
        elif result["state"] == "insufficient_confirmations":
            item["state"] = "too_few_confirmations"
        else:
            item.update(state="failed", reason="the providers do not have the block named in the proof")
    return {"format": "tallylock.head-timestamps.v1", "minimum_confirmations": minimum_confirmations,
            "providers": providers, "heads": sorted((item for item, _ in heads), key=lambda item: item["seq"])}


REDACTED_FORMAT = "tallylock.redacted.v1"
_REDACTED_LIMIT = 1024 * 1024


def kept_path(result: dict) -> str | None:
    """The one artifact a redacted store attempt keeps: its score file (case results for an import plan)."""
    return result["score"]["path"] if isinstance(result.get("score"), dict) else None


def redacted_paths(result: dict) -> list[str]:
    """What a redacted store leaves out of one attempt (S-7): every inventory path but the kept score file."""
    kept = kept_path(result)
    return sorted((path for path in result["inventory"] if path != kept), key=lambda path: path.encode("utf-8"))


def redaction(receipt: Path, attempt_id: str, result: dict) -> frozenset | None:
    """The paths a redacted store attempt lists in attempts/<id>/redacted.json (0.2 step 3, S-7), or None when
    the attempt is not redacted. A listed path must be in the inventory that receipt_id binds and must not be the
    kept score file; a file that breaks this is edited."""
    path = receipt/"redacted.json"
    if not path.exists() and not path.is_symlink():
        return None
    try:
        _require(path.is_file() and not path.is_symlink() and path.stat().st_size <= _REDACTED_LIMIT, "")
        data = path.read_bytes()
        value = canonical.loads(data)
        _require(isinstance(value, dict) and canonical.dumps(value) == data
                 and set(value) == {"format", "attempt_id", "paths"} and value["format"] == REDACTED_FORMAT
                 and value["attempt_id"] == attempt_id and isinstance(value["paths"], list)
                 and all(isinstance(item, str) for item in value["paths"]), "")
        paths = value["paths"]
        _require(paths == sorted(set(paths), key=lambda item: item.encode("utf-8")), "")
        _require(all(item in result["inventory"] and item != kept_path(result) for item in paths), "")
    except (TallyLockError, OSError):
        raise LedgerError("edited", f"attempt {attempt_id} redacted.json does not match its attempt") from None
    return frozenset(paths)


def verify_ledger(repo: Path, plan_id: str, *, chain_cache: dict | None = None,
                  minimum_confirmations: int = 6) -> dict:
    """Recheck the chain, contiguity, every attempt receipt and any stored head proofs."""
    repo = Path(repo)
    manifest = load_plan(repo, plan_id)
    info = manifest["metadata"]["tallylock_plan"]
    entries, lines = _read(repo, plan_id)
    directory = repo/".tallylock"/"plans"/plan_id
    for entry in entries:
        receipt = directory/"attempts"/entry["attempt_id"]
        try:
            result = canonical.loads((receipt/"result.json").read_bytes())
        except (OSError, TallyLockError):
            result = None
        absent = (redaction(receipt, entry["attempt_id"], result)
                  if isinstance(result, dict) and isinstance(result.get("inventory"), dict) else None)
        checked = verify.full(receipt, policy="integrity-only", absent=absent)
        if checked.code != 0:
            raise LedgerError("receipt_invalid", f"attempt {entry['attempt_id']} receipt failed verification"
                                                 + _receipt_problem(checked))
        data = (receipt/"result.json").read_bytes()
        result = canonical.loads(data)
        attempt = result["metadata"].get("tallylock_attempt")
        aggregate = result["score"]["aggregate"] if result["score"] is not None else None
        if not (hashlib.sha256(data).hexdigest() == entry["receipt_id"] and result["registration_id"] == plan_id
                and result["attempt_id"] == entry["attempt_id"] and result["outcome"] == entry["outcome"]
                and attempt_problem(attempt) is None
                and all(same(attempt[k], entry[k]) for k in ("exit_code", "duration_ms", "score", "argv"))
                and same(aggregate, entry["score"]) and same(entry["argv"], info["argv"])):
            raise LedgerError("edited", f"ledger entry {entry['seq']} differs from its attempt receipt")
    listed = {entry["attempt_id"] for entry in entries}
    attempts = directory/"attempts"
    for path in sorted(attempts.iterdir()) if attempts.is_dir() else ():
        if path.name not in listed and (path/"result.json").exists():
            left = path.name == f"run-{len(entries) + 1}"
            raise LedgerError("removed", f"sealed attempt {named(path.name)} is missing from the ledger" + (
                ". If TallyLock was stopped while it saved this run, the next tallylock run records it, and so does "
                "tallylock refresh" if left else ""))
    view = _view(chain_cache)
    proofs = []
    # One OpenTimestamps evaluation budget covers this plan's head proofs, read in seq order (1B).
    budget = anchors.EvaluationBudget()
    found = [(int(match.group(1)), path) for path in directory.iterdir() if (match := _PROOF.fullmatch(path.name))]
    for seq, path in sorted(found, key=lambda item: item[0]):
        if seq > len(lines):
            raise LedgerError("removed", f"anchored ledger head {seq} is missing from the ledger")
        _require(path.stat().st_size <= anchors.MAX_PROOF_BYTES, "ledger head proof exceeds its byte limit")
        try:
            checked = anchors.verify(path.read_bytes(), hashlib.sha256(lines[seq - 1]).hexdigest(), view,
                                     minimum_confirmations=minimum_confirmations, budget=budget)
        except anchors.BudgetExceeded:
            raise TallyLockError("the ledger head proofs are too large to evaluate: more than 1,000,000 operations "
                                 "or 64 MiB of hashing", code=4) from None
        except TallyLockError:
            raise LedgerError("anchor_mismatch", f"anchored ledger head {seq} does not match the ledger") from None
        proofs.append({"seq": seq, "state": checked["state"], "heights": checked["required_heights"]})
    stamps = []
    for path in directory.iterdir():
        match = _TOKEN.fullmatch(path.name)
        if match is None:
            continue
        seq = int(match.group(1))
        if seq > len(lines):
            raise LedgerError("removed", f"timestamped ledger head {seq} is missing from the ledger")
        item = {"seq": seq, "tsa": match.group(2), "state": "verified", "time": None, "signer": None, "reason": None}
        try:
            data = path.read_bytes() if path.stat().st_size <= rfc3161.TOKEN_LIMIT else None
            checked = rfc3161.verify(data, bytes.fromhex(hashlib.sha256(lines[seq - 1]).hexdigest()))
            item.update(time=checked["time"], signer=checked["tsa"])
        except rfc3161.TSAError as error:
            if error.kind == "imprint":
                raise LedgerError("timestamp_mismatch", f"timestamped ledger head {seq} does not match the ledger") from None
            item.update(state="rejected", reason=error.kind)
        stamps.append(item)
    return {"format": "tallylock.ledger-verification.v1", "plan_id": plan_id,
            "plan_number": info["plan_number"], "entries": len(entries), "receipts_verified": len(entries),
            "head_sha256": hashlib.sha256(lines[-1]).hexdigest() if lines else None,
            "anchors": sorted(proofs, key=lambda item: item["seq"]),
            "instant_timestamps": sorted(stamps, key=lambda item: (item["seq"], item["tsa"])),
            "recovered": [entry["seq"] for entry in entries if entry["format"] == RECOVERED_FORMAT],
            "ledger": entries}


_IMPORT_LIMIT = 64 * 1024 * 1024
# How far another volume's clock may be behind ours, its rounding included (0.3 import profiles, 1.9).
_CLOCK_SLACK_NS = 2_000_000_000


def _read_export(path: Path) -> tuple[bytes | None, str | None]:
    """Check 1 and 2 of spec 1.10 for one export file: missing, unreadable or a link, then over 64 MiB."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError:
        return None, "import_unreadable"
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return None, "import_unreadable"
        chunks, size = [], 0
        while size <= _IMPORT_LIMIT and (chunk := os.read(fd, min(1 << 20, _IMPORT_LIMIT + 1 - size))):
            chunks.append(chunk)
            size += len(chunk)
    except OSError:
        return None, "import_unreadable"
    finally:
        os.close(fd)
    data = b"".join(chunks)
    return data, "import_too_large" if len(data) > _IMPORT_LIMIT else None


def _unreadable(path: Path) -> str:
    """Why an export file could not be read, right after that (0.3.10)."""
    try:
        mode = os.lstat(path).st_mode
    except OSError:
        return "the export file is missing"
    return "the export file is a link" if stat.S_ISLNK(mode) else "the export file cannot be read"


def _written(path: Path) -> tuple | None:
    """What changes when a command writes this path (0.3 import profiles, 1.9), or None when nothing is there. Not the
    change time: chmod changes that too."""
    try:
        found = os.lstat(path)
    except OSError:
        return None
    return found.st_dev, found.st_ino, found.st_size, found.st_mtime_ns


@dataclass(frozen=True)
class _Start:
    """The moment before the command: each export path as it was, and the time by the clock of the plan's volume and by
    the system's."""
    paths: list
    volume_ns: int
    device: int
    system_ns: int

    def missed(self, index: int, path: Path) -> str | None:
        """Why the command cannot have written this file, or None."""
        found = _written(path)
        if found is None:
            return None
        device, _, _, modified = found
        if found == self.paths[index]:
            return f"the command did not write {named(Path(path).name)} during this run"
        if modified < (self.volume_ns if device == self.device else self.system_ns - _CLOCK_SLACK_NS):
            return (f"the command did not write {named(Path(path).name)} during this run: its modification time is older than "
                    "the run. A copy that keeps the old time (cp -p, rsync -t) counts as old too")
        return None


def new_run_name() -> str:
    """A name no other run has: the time now, in UTC, and a random part (0.3 import profiles, 2.4)."""
    return f"{datetime.now(timezone.utc):%Y-%m-%dT%H:%M:%S.%f}Z-{secrets.token_hex(8)}"


def case_results(repo: Path, report: dict) -> dict:
    """The case results of a completed import attempt; report is what run_attempts said of it."""
    from .filesystem import Directory
    with Directory(Path(repo)/report["receipt"]) as receipt:
        return canonical.loads(receipt.read("artifacts/case-results.json", 1024 * 1024))


def exports(repo: Path, report: dict) -> list[bytes]:
    """The results files of a completed import attempt, as they were stored."""
    from .filesystem import Directory
    with Directory(Path(repo)/report["receipt"]) as receipt:
        files = canonical.loads(receipt.read("artifacts/case-results.json", 1024 * 1024))["source"]["files"]
        return [receipt.read(f"artifacts/{item['path']}", _IMPORT_LIMIT) for item in files]


def import_priors(repo: Path, plan_id: str, lock: dict, entries: list) -> list:
    """The plan's earlier completed attempts for the replay checks (R-11), read again from their receipts. The
    normalized digest stored at import time is used when present (build note 21); older attempts parse the export."""
    from . import imports
    from .filesystem import Directory
    found = []
    directory = Path(repo)/".tallylock"/"plans"/plan_id/"attempts"
    for entry in entries:
        if entry["outcome"] != "completed":
            continue
        with Directory(directory/entry["attempt_id"]) as receipt:
            results = canonical.loads(receipt.read("artifacts/case-results.json", 1024 * 1024))
            data = receipt.read("result.json", canonical.MAX_JSON_BYTES)
            attempt = canonical.loads(data)["metadata"].get("tallylock_attempt")
            stored = attempt.get("import_normalized_sha256") if isinstance(attempt, dict) else None
            # A stored digest counts only when the receipt still matches its ledger line; otherwise parse the export.
            if not (isinstance(stored, str) and _HEX.match(stored)
                    and hashlib.sha256(data).hexdigest() == entry["receipt_id"]):
                # A redacted store attempt (0.2 step 3, S-7) has no export bytes to parse: fail closed.
                if not (directory/entry["attempt_id"]/"artifacts"/"import"/"1-export.json").is_file():
                    raise TallyLockError(f"replay_prior_unavailable: attempt {entry['seq']} of this plan has no "
                                         "stored normalized digest and its export is not here (a redacted ledger "
                                         "store), so the replay check cannot run. Nothing was recorded.", code=5)
                stored = imports.normalized_sha256(lock, receipt.read("artifacts/import/1-export.json", _IMPORT_LIMIT))
        found.append(imports.Prior(entry["seq"], results["source"]["files"][0]["sha256"], stored,
                                   results["source"]["declared"]["run_ref"]))
    return found


def replay_priors(repo: Path, key: str, plan_id: str | None, lock: dict, entries: list) -> list:
    """The completed attempts that a new import must not repeat: those of this plan, if there is one, and those of every other
    record with the same key. Else a good export could be recorded once more in a new record."""
    found = [] if plan_id is None else import_priors(repo, plan_id, lock, entries)
    for other in with_key(repo, key):
        if other == plan_id:
            continue
        try:
            found += [replace(prior, record=other[:8]) for prior in import_priors(repo, other, lock, _read(repo, other)[0])]
        except (TallyLockError, OSError):
            pass  # An older record that is damaged or redacted must not hold up a new one: --new-record is the way out.
    return found


def _import(request: ImportRequest, prior: list, staging: Path, start: _Start | None, run: str | None) -> dict:
    """Read, check and import the export files into staging; every file that exists is committed (R-9). start is the
    moment before the command, if one ran, and run names a cases file that names no run itself."""
    from . import imports
    from .imports import engine
    names = engine.paths(request.lock["profile"], len(request.paths))
    files, reason, message, lasting = [], None, None, False
    for index, (name, path) in enumerate(zip(names, request.paths)):
        missed = start.missed(index, path) if start is not None else None
        data, problem = _read_export(Path(path))
        if missed is not None:
            problem = "import_unreadable"
        elif problem is None and run is not None and not files:
            data = imports.name_run(request.lock, data, run)
        if data is not None:
            target = staging/name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        if problem is not None and reason is None:
            reason = problem
            message = missed if missed is not None else f"{named(Path(path).name)}: " + (
                _unreadable(Path(path)) if problem == "import_unreadable"
                else "the export file is over 64 MiB")
            lasting = problem == "import_unreadable"  # A command that came to its end does not write there.
        files.append(data)
    if reason is None:
        outcome = imports.run(request.lock, files, prior)
        reason, message, lasting = outcome.reason, outcome.message, outcome.lasting
    media = {}
    for index, name in enumerate(names):
        if (staging/name).exists():
            lines = reason is None and outcome.json_lines[index]
            media[name] = "application/x-ndjson" if lines else "application/json"
    result = {"reason": reason, "message": message, "lasting": lasting, "media": media, "score": None, "case_results": None,
              "normalized_sha256": None, "extra_rows": 0}
    if reason is None:
        (staging/"case-results.json").write_bytes(outcome.case_results)
        value = canonical.loads(outcome.case_results)
        result.update(score=dict(value["aggregate"]), case_results=outcome.case_results,
                      normalized_sha256=outcome.normalized_sha256, extra_rows=value["extra_rows"])
    return result


def run_attempt(plan: Plan, **options) -> dict:
    """One attempt; see run_attempts."""
    return run_attempts(plan, 1, **options)[0]


def run_attempts(plan: Plan, count: int, *, outputs: Path | None = None, score_file: Path | None = None,
                 stdout=None, stderr=None, cwd: Path | None = None, anchor: bool = True,
                 calendar_submit=None, tsa: bool | None = None, tsas=None, tsa_post=None,
                 importing: ImportRequest | None = None, dataset=None, between=None,
                 wait: float | None = None, environment: dict | None = None) -> list[dict]:
    """Run the caller's command count times; seal each receipt and append its ledger entry before the next one starts.
    Before each next attempt, between gets the reports so far and whether that attempt would most likely fail as the last one
    did. It stops the rest by returning True. A plan that is full ends the row too, and what ran is the result. With no attempt
    left for the first one it is an error.

    The dataset file, when given, is hashed again before every attempt and after the last one.
    Each new head goes to the timestamp services in the background. After the last attempt the run waits for the rest,
    at most wait seconds, stamps.FINAL_WAIT by default; what is missing then stays pending for refresh.
    With importing, the attempt is an import attempt (0.2 step 2): its outcome is completed exactly when the import
    succeeds (R-8), and in file mode no command runs at all. environment is for the local file beside the record.

    SIGINT, SIGTERM and SIGHUP stop the command too. Its attempt is recorded as aborted, then Interrupted is raised."""
    if outputs is not None:
        _apart(plan.repo, outputs)
    stdout = sys.stdout.buffer if stdout is None else stdout
    stderr = sys.stderr.buffer if stderr is None else stderr
    manifest = load_plan(plan.repo, plan.plan_id)
    # Instant timestamps follow the anchor choice unless asked for separately; failures only report.
    instant, services, refused = anchor if tsa is None else tsa, [], None
    if instant:
        try:
            services = _services(tsas)
        except TallyLockError as error:
            refused = error.message
    reports = []
    try:
        with command.Signals() as signals, _lock(plan.directory):
            pending = stamps.Pending(plan.directory)

            asked = bool(anchor), [host for _, host in services]

            def want(seq):
                pending.want(seq, *asked)

            def keep(entry, moment):
                local.add(plan.repo, plan.plan_id, manifest["metadata"]["tallylock_plan"]["plan_number"], entry, moment, asked, environment)

            try:
                with stamps.Stamper(plan.directory, submit=calendar_submit, post=tsa_post, **_limit(wait)) as stamper:
                    for _ in range(count):
                        if dataset is not None:
                            _same_dataset(manifest, dataset)
                        with signals.hold():
                            try:
                                report = _attempt(plan, manifest, want, keep, outputs, score_file, stdout, stderr, cwd,
                                                  importing, signals)
                            except PlanFull:
                                if not reports:
                                    raise
                                break
                            lasting = report.pop("lasting")
                            reports.append(report)
                            if anchor or services:
                                stamper.ask(report["seq"], report["ledger_head"],
                                            origins=DEFAULT_AGGREGATORS if anchor else (), services=services)
                        if between is not None and len(reports) < count and between(reports, lasting):
                            break
            finally:
                pending.settle()
    except command.Interrupted as error:
        if reports and reports[-1]["outcome"] == "aborted":
            error.message += f". It is recorded as attempt {reports[-1]['seq']} of this plan"
        elif len(reports) == count and (anchor or services):
            error.message, error.waited = "Stopped waiting for timestamps. Every finished run is recorded", plan.directory
        if count > 1 and (left := count - len(reports)):
            error.message += (f". {left} of the {count} runs {'was' if left == 1 else 'were'} not started. To do "
                              f"{'it' if left == 1 else 'them'}, give the same command with --repeat {left}")
        raise
    for report in reports:
        seq = report["seq"]
        if anchor:
            report["anchor"] = stamper.anchor_report(seq)
        if refused is not None:
            report["instant"] = {"state": "failed", "seq": seq, "tsas": [], "warning": refused}
        elif services:
            tokens = stamper.heads[seq].tokens
            report["instant"] = {"state": stamps.overall(tokens), "seq": seq, "tsas": tokens}
    if dataset is not None:
        _same_dataset(manifest, dataset)
    return reports


def find_program(repo: Path, argv) -> None:
    """Refuse a command whose program cannot start, so that a typing mistake makes no plan. This looks where the start
    itself looks: in the folders of PATH, or at a path as the command's folder sees it. A program that is gone again
    when the run starts fails there, as before."""
    program = argv[0]
    if "{seed}" in program:
        if not _VARIABLE.match(program):
            return  # Its name is known only when an attempt has its number.
        program = program.replace("{seed}", "1")  # NAME=v{seed} is nearly always a variable, so look for the first one.
    names = [program] if os.path.dirname(program) else [os.path.join(folder, program) for folder in os.get_exec_path()]
    places = [os.path.join(repo, name) for name in names]
    if any(os.path.isfile(place) and os.access(place, os.X_OK) for place in places):
        return
    reason = errno.EACCES if any(map(os.path.exists, places)) else errno.ENOENT
    raise TallyLockError(f"cannot start the command: {_why(argv[0], OSError(reason, os.strerror(reason)))}", code=5)


_VARIABLE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")


def _why(program: str, error: OSError) -> str:
    """Name the program that is missing; many Macs have python3 and no python."""
    if isinstance(error, PermissionError):
        return (f"{named(program)} may not be run (permission denied). If it is a script, allow it with chmod +x, or start it "
                "with the program that reads it, such as python or sh")
    if error.errno == errno.ENOEXEC:
        return (f"{named(program)} does not say which program reads it. Start it with that program, such as python or sh, or "
                "give it a first line such as #!/bin/sh")
    if not isinstance(error, FileNotFoundError):
        return str(error.strerror)
    if _VARIABLE.match(program):  # Its value is often a key, so it is not repeated.
        return "environment variables go before tallylock, like this: NAME=... tallylock run -- YOUR_COMMAND"
    hint = (" Use python3." if program == "python" and shutil.which("python3") else
            " Write the command without quotes around all of it." if " " in program else "")
    return f"there is no program named {program!r}.{hint}"


@dataclass
class _Record:
    """What one attempt's receipt says, next to the files in its staging folder."""
    outcome: str
    reason: str | None
    roles: dict
    media: dict
    score: dict | None = None
    score_path: str | None = None
    source: str | None = None
    outputs: str | None = None
    refused: str | None = None         # For the run report, like import_message; never part of the receipt.
    import_message: str | None = None
    extra_rows: int = 0
    normalized: str | None = None
    lasting: bool = False              # The import failed, and the next run's would most likely fail in the same way.


def _ended(exit_code: int, stopped: int | None, runs: bool) -> _Record:
    """How the command ended, before anything it left behind is looked at."""
    outcome, reason = "completed", None
    if stopped is not None:
        outcome, reason = "aborted", f"interrupted by {signal.Signals(stopped).name}"
    elif exit_code != 0:
        outcome, reason = "failed", f"exit code {exit_code}"
    names = {"stdout.log": "stdout", "stderr.log": "stderr"} if runs else {}
    return _Record(outcome, reason, names, {name: "text/plain" for name in names})


def _keep_score(record: _Record, staging: Path, score: dict | None, data: bytes | None, source: str) -> None:
    if score is not None:
        (staging/"score.json").write_bytes(data)
        record.score, record.score_path, record.source = score, "score.json", source
        record.media["score.json"] = "application/json"


def _keep_import(record: _Record, staging: Path, importing: "ImportRequest", prior: list,
                 start: _Start | None, run_name: str | None, exit_code: int) -> None:
    """The import alone decides the outcome, whatever the command's exit code (R-8)."""
    from . import imports
    imported = _import(importing, prior, staging, start, run_name)
    record.lasting = imported["lasting"] and imports.ended(importing.lock["profile"], exit_code,
                                                           imported["reason"] != "import_unreadable")
    record.outcome = "completed" if imported["reason"] is None else "failed"
    record.reason = None if imported["reason"] is None else f"import {imported['reason']}"
    record.import_message, record.normalized = imported["message"], imported["normalized_sha256"]
    record.extra_rows = imported["extra_rows"]
    for name, media in imported["media"].items():
        record.roles[name], record.media[name] = "import-source", media
    if imported["score"] is not None:
        record.score, record.score_path = imported["score"], "case-results.json"
        record.source = f"import:{importing.lock['profile']}"
        record.media["case-results.json"] = "application/json"


def _copy_outputs(source: Path, target: Path) -> None:
    """Copy the outputs folder, or name the first thing in it that a receipt cannot hold."""
    def refuse(path, error):
        name = Path(path).relative_to(source).as_posix()
        raise TallyLockError(f"{name!r} could not be copied: {error.strerror}") from error

    def copy(path, copied):
        # Contents only: a macOS lock flag on the copy would stop the staging folder from being removed.
        try:
            shutil.copyfile(path, copied)
        except OSError as error:
            refuse(path, error)

    files = []
    for folder, folders, names in os.walk(source, onerror=lambda error: refuse(error.filename, error)):
        for path in (Path(folder)/name for name in sorted(folders + names) if name != FINDER_FILE):
            name, mode = path.relative_to(source).as_posix(), path.lstat().st_mode
            _require(unicode15.nfc(name) == name,
                     f"{name!r} is not NFC: its accents are separate characters, {ascii(name)}. Give the file the composed name, "
                     "for example with unicodedata.normalize('NFC', name) in Python")
            _require(not stat.S_ISLNK(mode), f"{name!r} is a link")
            _require(stat.S_ISREG(mode) or stat.S_ISDIR(mode), f"{name!r} is not a regular file")
            if stat.S_ISREG(mode):
                files.append(f"outputs/{name}")
    schema.validate_inventory_paths(files)
    shutil.copytree(source, target, symlinks=True, copy_function=copy, ignore=shutil.ignore_patterns(FINDER_FILE))


def _apart(repo: Path, outputs: Path) -> None:
    """An outputs folder around .tallylock would copy the record into itself, so refuse it before anything runs."""
    def within(folder, path):
        """By identity, not by name: a Mac takes .TALLYLOCK for .tallylock."""
        return any(os.path.samefile(folder, item) for item in (path, *path.parents) if item.exists())

    record, chosen = (repo/".tallylock").resolve(), Path(outputs).resolve()
    _require(not within(record, chosen) and not (chosen.exists() and within(chosen, record)),
             "--outputs must name a folder of its own. This one holds .tallylock or is inside it.")


def _cause(error: Exception) -> str:
    if isinstance(error, TallyLockError):
        return error.message
    return error.strerror if isinstance(error, OSError) and error.strerror else "an internal error"


def _release(receipt: Path) -> None:
    """The run lock is ours, so a writer lock and unfinished files in this receipt were left by a run that was killed."""
    lock = receipt/".prove"/"lock"
    if lock.is_file():
        with Directory(receipt) as folder:
            recover_lock(folder, hashlib.sha256(lock.read_bytes()).hexdigest())
    for path in list((receipt/".prove").glob(".prove-tmp-*")):
        path.unlink(missing_ok=True)


def _unfinished(error: Exception) -> TallyLockError:
    return TallyLockError(f"The attempt is sealed, but it is not in the ledger yet: {_cause(error)}. "
                          "Finish it with: tallylock refresh", code=5)


def _salvage(error: Exception, record: _Record, receipt: Path, staging: Path, outputs, seal) -> dict:
    """The command ran, so its attempt goes on record even when what it left behind cannot: first without the
    outputs, then without any file."""
    if (receipt/".prove"/"seal.json").exists():
        # The seal was complete and only its last step failed. Nothing else may take its place.
        try:
            _release(receipt)
            return store.recover_seal(receipt)
        except Exception as last:
            raise _unfinished(last) from last
    _require((receipt.parent.parent/"manifest.json").exists(),
             "the command deleted TallyLock's own files in .tallylock, so its attempt could not be recorded", code=5)
    record.refused, finished = _cause(error), record.outcome == "completed"
    if finished:
        record.outcome = "failed"
        record.reason = "recording failed" if outputs is None else "outputs refused"
    if record.outputs != "skipped":
        record.outputs = None if outputs is None else "refused"
    if record.score_path == "case-results.json":
        # Case results belong to a completed import only; the export itself stays.
        (staging/record.score_path).unlink(missing_ok=True)
        del record.media[record.score_path]
        record.score = record.score_path = record.source = None
    shutil.rmtree(staging/"outputs", ignore_errors=True)
    try:
        return seal(staging)
    except Exception as last:
        error = last
    record.roles, record.media, record.score, record.score_path, record.source = {}, {}, None, None, None
    if finished:
        record.reason = "recording failed"
    try:
        return seal(None)
    except Exception as last:
        raise TallyLockError(f"The command ran, but its attempt could not be recorded: {_cause(last)}. The next run of this "
                             "plan counts it as aborted", code=5) from last


def _attempt(plan: Plan, manifest: dict, want, keep, outputs, score_file, stdout, stderr, cwd, importing, signals) -> dict:
    """Run, seal and record one attempt. The caller holds the run lock; want notes the stamps this head needs, and keep when the
    attempt began."""
    directory = plan.directory
    entries, lines = _read(plan.repo, plan.plan_id)
    # A crash after sealing leaves a receipt the ledger lacks; append it, marked, before running again.
    recovered = _recover(plan.plan_id, manifest, directory, entries, lines)
    seq = len(entries) + 1
    most = len(manifest["attempts"])
    if seq > most:
        raise PlanFull(f"this plan has used {f'all {most} attempts' if most > 1 else 'the 1 attempt'} that it allows. {NEW_RECORD}")
    outputs, score_file = _numbered(outputs, seq), _numbered(score_file, seq)
    if importing is not None and importing.mode == "run":
        importing = replace(importing, paths=tuple(_numbered(path, seq) for path in importing.paths))
    # The replay priors are read before anything runs, so a refusal (replay_prior_unavailable) records nothing.
    prior = None if importing is None else replay_priors(plan.repo, plan.key, plan.plan_id, importing.lock, entries)
    attempt_id = f"run-{seq}"
    executed = _executed(plan.argv, seq)
    receipt = directory/"attempts"/attempt_id
    receipt.mkdir(parents=True, exist_ok=True)
    sync_folder(receipt.parent)
    _require(not (receipt/"result.json").exists(),
             f"attempt {attempt_id} was sealed but is missing from the ledger", code=5)
    want(seq)
    _prepare(manifest, receipt)
    staging = plan.repo/".tallylock"/"staging"/f"{_staging(directory)}{secrets.token_hex(16)}"
    staging.mkdir(parents=True)
    scanner, runs = _Scanner(), importing is None or importing.mode == "run"
    streams = {name: {"bytes": 0, "captured": 0, "truncated": False} for name in ("stdout", "stderr")}
    exit_code, stopped, duration_ms, clock = 0, None, None, time.monotonic_ns()
    start, run_name, moment = None, None, local.now()

    def seal(artifacts):
        attempt = {"format": ATTEMPT_FORMAT, "argv": list(plan.argv), "executed_argv": executed, "seed": seq,
                   "exit_code": exit_code, "duration_ms": duration_ms, "score": record.score,
                   "score_source": record.source, "streams": streams if runs else None, "outputs": record.outputs}
        if importing is not None:
            attempt.update(mode=importing.mode, import_names=[Path(path).name for path in importing.paths])
            if record.outcome == "completed":
                # Read back by import_priors for check 12; never interpreted by a verifier (build note 21).
                attempt["import_normalized_sha256"] = record.normalized
        if record.refused is not None:
            # A second try: the command may have deleted the receipt, and the first try may have copied half of it.
            _prepare(manifest, receipt)
        _tidy(receipt)
        return store.seal(receipt, artifacts, attempt_id=attempt_id, outcome=record.outcome, reason=record.reason,
                          roles=record.roles, media_types=record.media, score_path=record.score_path,
                          aggregate=record.score, metadata={"tallylock_attempt": attempt})

    try:
        if runs:
            before = [_written(path) for path in importing.paths] if importing is not None else []
            with (open(staging/"stdout.log", "wb", buffering=0) as out,
                  open(staging/"stderr.log", "wb", buffering=0) as err):
                try:
                    volume_ns = started.mark(directory, seq)
                    if importing is not None:
                        # The device of a file: in a container a folder may report another one than the files in it.
                        start = _Start(before, volume_ns, os.stat(directory/"run.lock").st_dev, time.time_ns())
                        run_name = new_run_name()
                    exit_code, stopped = command.run(
                        executed, cwd=plan.repo if cwd is None else cwd, signals=signals,
                        env={**os.environ, "TALLYLOCK_SEED": str(seq), "TALLYLOCK_ATTEMPT": str(seq)},
                        streams=[command.Stream(stdout, out, streams["stdout"], STREAM_LIMIT, scanner.feed),
                                 command.Stream(stderr, err, streams["stderr"], STREAM_LIMIT)])
                except command.Interrupted:
                    started.clear(directory)  # The signal came before the command started.
                    raise
                except OSError as error:
                    started.clear(directory)
                    raise TallyLockError(f"cannot start the command: {_why(executed[0], error)}", code=5) from error
            scanner.finish()
            duration_ms = (time.monotonic_ns() - clock) // 1_000_000
        record = _ended(exit_code, stopped, runs)
        try:
            if importing is not None and stopped is None:
                _keep_import(record, staging, importing, prior, start, run_name, exit_code)
            elif importing is None and score_file is not None and stopped is None:
                _keep_score(record, staging, *_score_file(Path(score_file)), "score_file")
            elif importing is None and scanner.score is not None and score_file is None:
                data = canonical.dumps({"format": "tallylock.score.v1", "source": "stdout", **scanner.score})
                _keep_score(record, staging, scanner.score, data, "stdout")
            if not runs:
                duration_ms = (time.monotonic_ns() - clock) // 1_000_000
            if outputs is not None:
                # After a signal the time may be short, so the record comes first and the outputs stay out.
                record.outputs = "skipped" if stopped is not None else "sealed" if Path(outputs).is_dir() else "missing"
                if record.outputs == "sealed":
                    _copy_outputs(Path(outputs), staging/"outputs")
            result = seal(staging)
        except Exception as error:
            if not runs:
                raise
            result = _salvage(error, record, receipt, staging, outputs, seal)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    entry = {"format": LEDGER_FORMAT, "plan_id": plan.plan_id, "seq": seq, "attempt_id": attempt_id,
             "receipt_id": canonical.digest(result), "outcome": record.outcome, "exit_code": exit_code,
             "duration_ms": duration_ms, "score": record.score, "argv": list(plan.argv),
             "prev_sha256": hashlib.sha256(lines[-1]).hexdigest() if lines else None}
    line = canonical.dumps(entry)
    try:
        _write(directory/"ledger.jsonl", b"".join(item + b"\n" for item in lines) + line + b"\n")
    except OSError as error:
        raise _unfinished(error) from error
    keep(entry, moment)
    started.clear(directory)
    report = {"format": "tallylock.run.v1", "plan_id": plan.plan_id, "seq": seq, "attempt_id": attempt_id,
              "executed_argv": executed,
              "receipt": f".tallylock/plans/{plan.plan_id}/attempts/{attempt_id}", "receipt_id": entry["receipt_id"],
              "outcome": record.outcome, "reason": record.reason, "import_message": record.import_message,
              "exit_code": exit_code, "duration_ms": duration_ms, "score": record.score,
              "ledger_head": hashlib.sha256(line).hexdigest(), "anchor": {"state": "not_requested"},
              "instant": {"state": "not_requested"},
              "recovered": recovered, "lasting": record.lasting}
    if importing is not None:
        report["extra_rows"] = record.extra_rows
    if outputs is not None:
        report["outputs"] = record.outputs
    return report if record.refused is None else {**report, "message": record.refused}
