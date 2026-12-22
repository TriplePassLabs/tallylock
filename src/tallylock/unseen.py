"""What git does not see (0.3). TallyLock tells two versions apart by the commit, the uncommitted changes in tracked files,
the command and the files given with --config. It cannot know what else an eval reads. It can name the files whose change
makes no new version: a file of the command that git does not track, and a file that changed after the last run.

This only looks: one call of git with a time limit, and at most FILES files. Nothing it finds stops a run."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import re
import stat
import subprocess
import threading

from . import ledger, started
from .errors import TallyLockError
from .terminal import named


FILES, SECONDS, BYTES = 5000, 5, 8 * 1024 * 1024
NAMES, LISTED, OPENED = 3, 20, 100
_NO_CHANGES = hashlib.sha256(b"").hexdigest()
_CODE = frozenset(("", *"py js mjs cjs ts tsx jsx sh bash rb go rs java".split()))
_TEXT = _CODE - {""} | frozenset("yaml yml toml ini cfg conf env properties json jsonc json5 jsonl ndjson txt md mdx rst prompt "
                                 "jinja jinja2 j2 tmpl tpl mustache hbs liquid xml sql csv tsv".split())
# Folders of tools. Most repositories ignore them as a whole, and then git does not list what is in them.
_TOOLS = frozenset((".tallylock", ".venv", "venv", "env", "node_modules", "__pycache__", ".pytest_cache", ".ruff_cache",
                    ".mypy_cache", ".ipynb_checkpoints", ".tox", ".nox", ".idea", ".vscode"))
# A file that TallyLock wrote: a receipt file, any JSON with one of its format names, the summary or the comment of a gate.
_OURS = re.compile(rb'\A\{"attempts":\[\{"attempt_id":"run-|\b(?:tallylock|prove)\.[a-z-]+\.v[0-9]'
                   rb'|\A#{2,3} TallyLock (?:release check: |\()')


def look(plan: ledger.Plan, given=()) -> dict:
    """The names for the JSON report. given are the paths that TallyLock was told about; {seed} in one stands for a number.
    complete is false when git took too long or there were too many files to look at each."""
    info = ledger.load_plan(plan.repo, plan.plan_id)["metadata"]["tallylock_plan"]
    found = {"command": [], "changed": [], "changed_count": 0, "uncommitted": info["diff_sha256"] != _NO_CHANGES,
             "complete": False}
    try:
        names, whole = _outside(plan.repo)
        known = _known(plan.repo, given)
        names = [name for name in names if not known(name) and _TOOLS.isdisjoint(name.split("/")[:-1])]
        texts = [name for name in names if _is_text(name)]
        changed = _changed(plan, texts[:FILES])
        others = set(names) - set(changed)
        command = [name for name in _words(plan)
                   if name in others and (_ending(name) in _CODE or not _made_by_a_run(plan, name))]
        found.update(command=command, changed=changed[:LISTED], changed_count=len(changed),
                     complete=whole and len(texts) <= FILES)
    except (OSError, TallyLockError):
        pass  # The run itself says what is wrong, in better words.
    return found


def sentences(found: dict, runs: int = 1, done: bool = False) -> list[str]:
    """What to tell a person before the first run, and once more after the last one."""
    lines = [_late(found, "this run" if runs == 1 else "these runs", done)] if found["changed"] else []
    for name in found["command"][:NAMES]:
        advice = "Commit it, or" if _ending(name) in _CODE else "If your eval reads it, commit it, or"
        lines.append(f"{named(name)} is not in git, so a change in it does not make a new version. {advice} add --config "
                     f"{named(name)}.")
    if (more := len(found["command"]) - NAMES) > 0:
        lines.append(f"{more} more {'file' if more == 1 else 'files'} of your command {'is' if more == 1 else 'are'} not in git "
                     "either.")
    if found["uncommitted"]:
        lines.append("You have changes that are not committed. This version is known by their hash only. Commit first for a "
                     "result that you want to gate or share.")
    return lines


def _late(found: dict, runs: str, done: bool) -> str:
    names, one = [named(name) for name in found["changed"][:NAMES]], found["changed_count"] == 1
    if (more := found["changed_count"] - len(names)) > 0:
        names.append(f"{'' if found['complete'] else 'at least '}{more} more")
    files = f"{', '.join(names[:-1])} and {names[-1]}" if len(names) > 1 else names[0]
    when, counts, stop = (f"before {runs}", "counted", "") if done else ("since the last run", "counts", "stop, and ")
    return (f"{files} changed {when} and {'is' if one else 'are'} not in git, so TallyLock {counts} {runs} for the same version. "
            f"If your eval reads {'it' if one else 'one of them'}, {stop}run again with --config {names[0] if one else 'NAME'}.")


def _outside(repo: Path) -> tuple[list[str], bool]:
    """The files that git does not track, and whether that is all of them. What is in a folder that git ignores as a whole
    stays out, because git lists only the folder."""
    with subprocess.Popen(["git", "--no-optional-locks", "status", "--porcelain=v1", "-z", "--untracked-files=all",
                           "--ignored=matching"], cwd=repo, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL) as process:
        timer = threading.Timer(SECONDS, process.kill)
        timer.start()
        try:
            data = process.stdout.read(BYTES)
            if len(data) == BYTES:
                process.kill()
            whole = process.wait() == 0
        finally:
            timer.cancel()
    names, fields = [], iter(data.split(b"\0")[:-1])
    for field in fields:
        if field[:2] in (b"??", b"!!"):
            if not field.endswith(b"/"):
                names.append(os.fsdecode(field[3:]))
        elif {*b"RC"} & {*field[:2]}:
            next(fields, None)  # The old name.
    return names, whole


def _name(repo: Path, path) -> str:
    """A path as git names it, from the top folder of the repository."""
    folder, last = os.path.split(path)
    return os.path.normpath(os.path.join(os.path.relpath(os.path.realpath(folder), os.path.realpath(repo)), last))


def _known(repo: Path, paths):
    """A test for the names of those files, and of all files in those folders."""
    wanted = [re.escape(_name(repo, os.path.abspath(path))).replace(re.escape("{seed}"), "[0-9]+") for path in paths]
    return re.compile(f"(?:{'|'.join(wanted)})(?:/.*)?", re.DOTALL).fullmatch if wanted else lambda name: None


def _words(plan: ledger.Plan) -> list[str]:
    """The files that the command names, also after the = of an option. The command starts in the top folder."""
    parts = (part for word in plan.argv for part in (word, word.partition("=")[2]) if part)
    paths = (os.path.join(plan.repo, part) for part in parts)
    return list(dict.fromkeys(_name(plan.repo, path) for path in paths if os.path.isfile(path)))


def _ending(name: str) -> str:
    return os.path.splitext(name)[1][1:].lower()


def _is_text(name: str) -> bool:
    last = os.path.basename(name).lower()
    return _ending(name) in _TEXT or last.startswith(".env") or "prompt" in last


def _span(attempt: Path) -> tuple[int, int]:
    """When an attempt ran, by the first and the last file of its receipt, in nanoseconds."""
    return (attempt/"manifest.json").stat().st_mtime_ns, (attempt/"result.json").stat().st_mtime_ns


def _spans(plans: Path, since: int) -> list[tuple[int, int]]:
    """When the attempts of all plans ran that did not end before that moment."""
    found = []
    for attempts in plans.glob("*/attempts"):
        for attempt in sorted(attempts.glob("run-*"), key=lambda path: (len(path.name), path.name), reverse=True):
            try:
                span = _span(attempt)
            except OSError:
                continue
            if span[1] < since:
                break
            found.append(span)
    return found


def _changed(plan: ledger.Plan, names: list[str]) -> list[str]:
    """Those files that changed after the last attempt of this plan ended, and not while an attempt of another plan ran."""
    directory = plan.directory
    entries = ledger._read(plan.repo, plan.plan_id)[0]
    if not entries or started.unrecorded(directory) is not None:
        return []
    first, last = _span(directory/"attempts"/entries[-1]["attempt_id"])
    if last - first < max(entries[-1]["duration_ms"], 20) * 500_000:
        # Less than half of the time that the attempt took: a fresh clone, where all files have the time of the checkout.
        return []
    spans, late = _spans(directory.parent, last + 1), []
    for name in names:
        when = _time(plan.repo/name, last)
        if when > last and (_ending(name) in _CODE or not any(start <= when <= end for start, end in spans)):
            late.append(name)
    return [name for name in late[:OPENED] if not _ours(plan.repo/name)] + late[OPENED:]


def _time(path: Path, since: int) -> int:
    """When a file changed, 0 for what is not a file. mv keeps the time of the contents, so the time of its name counts too
    if the folder changed after since. Alone it proves nothing: a chmod moves it, and on macOS an app that opens the file."""
    try:
        found, link = os.stat(path), os.lstat(path)
        if not stat.S_ISREG(found.st_mode):
            return 0
        when = max(found.st_mtime_ns, link.st_mtime_ns)
        if when <= since < link.st_ctime_ns and os.stat(path.parent).st_mtime_ns > since:
            return link.st_ctime_ns
        return when
    except OSError:
        return 0


def _made_by_a_run(plan: ledger.Plan, name: str) -> bool:
    """Whether a file was last written while an attempt ran, as the results are that an eval writes."""
    when = (plan.repo/name).stat().st_mtime_ns
    return any(start <= when for start, _ in _spans(plan.directory.parent, when))


def _ours(path: Path) -> bool:
    try:
        with open(path, "rb") as handle:
            return _OURS.search(handle.read(65536)) is not None
    except OSError:
        return False
