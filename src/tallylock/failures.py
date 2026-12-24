"""Why runs gave no results, as far as their record says it (0.3.7). gate, compare and score say it with the same sentences.

Nothing here quotes what a command printed, because that can hold a key. The names of the results files are text from a file, so a
sentence has them only through show."""
from __future__ import annotations

from pathlib import Path
import re

from . import canonical, started
from .imports.engine import REASONS


SHOWN = 3  # groups with a sentence of their own
_IMPORTS = {"import_unreadable": "results_file", "import_too_large": "results_file_too_large", "import_no_rows": "no_locked_case",
            "import_duplicate_export": "repeated_file"}
# Behind the results file, or behind the start of the sentence.
_FILE = {"results_file": "was missing, was older than the run, or could not be read", "results_file_too_large": "was larger than TallyLock reads",
         "results_file_refused": "did not pass its check ({code})", "no_locked_case": "had no result for any case in the lock",
         "repeated_file": "repeated that of another run"}
_RUN = {"no_score": "the command gave no score that TallyLock can read", "stopped": "TallyLock was stopped before the command ended",
        "not_recorded": "TallyLock could not record the result", "other": "the reason is not known"}
# After these the command may have ended well, and only TallyLock could not go on.
_NOT_RECORDED = ("recording failed", "outputs refused", started.REASON)


def _why(entry: dict, result: dict, scores: bool) -> tuple[str, str | None] | None:
    """The kind of reason and the code of the import, or None for a run that gave results."""
    if entry["outcome"] == "completed":
        return ("no_score", None) if scores and entry["score"] is None else None
    said = result["reason"]
    code = said.removeprefix("import ")
    if code != said and code in REASONS:
        return _IMPORTS.get(code, "results_file_refused"), code
    if said in _NOT_RECORDED:
        return "not_recorded", None
    if said == f"exit code {entry['exit_code']}":
        return "exit_code", None
    return "stopped" if re.fullmatch(r"interrupted by SIG[A-Z0-9]{2,12}", said) else "other", None


def _files(result: dict) -> tuple[str, ...]:
    """The names of the results files that --import asked for: one or two."""
    names = result["metadata"]["tallylock_attempt"].get("import_names")
    return tuple(names) if isinstance(names, list) and len(names) in (1, 2) and all(isinstance(name, str) for name in names) else ()


def groups(entries: list, results: list, *, scores: bool = False, profile: str | None = None) -> list[dict]:
    """The runs of one side that gave no results, by the reason on record, the largest group first. entries: its ledger lines. results:
    the result object of each. scores: whether a finished run needs a score, too. profile: that of the lock. files has a name for each
    results file, or None where the runs of a group do not have the same one: with {seed} in it, each run has its own."""
    found = {}
    for entry, result in zip(entries, results, strict=True):
        if (why := _why(entry, result, scores)) is None:
            continue
        kind, code = why
        # An eval tool ends with 1 when a case fails. Without a lock the exit code itself is the reason.
        number = entry["exit_code"] if kind == "exit_code" or code is not None and entry["exit_code"] not in (0, 1) else None
        files = _files(result) if kind in _FILE else ()
        found.setdefault((kind, code, number, len(files)), []).append(files)
    return [{"reason": kind, "runs": len(runs), "exit_code": number, "files": [names[0] if len({*names}) == 1 else None for names in zip(*runs)],
             "import": code, "profile": profile} for (kind, code, number, _), runs in sorted(found.items(), key=lambda item: -len(item[1]))]


def in_plan(repo: Path, plan_id: str, *, scores: bool = False) -> list[dict]:
    """groups() for a plan of a folder."""
    from . import ledger
    info, entries = ledger.load_plan(repo, plan_id)["metadata"]["tallylock_plan"], ledger._read(repo, plan_id)[0]
    attempts = Path(repo)/".tallylock"/"plans"/plan_id/"attempts"
    return groups(entries, [canonical.loads((attempts/entry["attempt_id"]/"result.json").read_bytes()) for entry in entries],
                  scores=scores, profile=info.get("lock", {}).get("profile"))


def gave(side: dict) -> int:
    """How many runs of a side in a report gave results."""
    return side["runs"] - sum(group["runs"] for group in side.get("failures", ()))


def failed(side: dict) -> list[dict]:
    """The groups of a side in a report without the runs that ended well and only have no score."""
    return [group for group in side.get("failures", ()) if group["reason"] != "no_score"]


def hint(found: list[dict]) -> str | None:
    """What an eval has to do so that its runs count, for whoever reads it in Markdown. One is enough: that of the largest group."""
    kind, profile = (found[0]["reason"], found[0]["profile"]) if found else (None, None)
    if kind == "results_file" and profile == "cases-jsonl-v1":
        return 'That file needs one line for each case, for example `{"case": "arith-1", "pass": true}`.'
    if kind == "exit_code" and 0 < found[0]["exit_code"] < 126:  # From 126 on the shell or a signal says that the eval did not end by itself.
        return "An eval that prints its score must end with exit code 0, also when cases fail."
    return ("Let your eval print its score on a line of its own, for example `tallylock: score=0.74`. A score is 0 or more." if kind == "no_score" else
            None)


def _file(names: list, show) -> str:
    """The results file, with its name when show writes one."""
    known = names if show is not None and None not in names else []
    if len(names) == 2:
        return f"one of the {f'results files {show(names[0])} and {show(names[1])}' if known else 'two results files'}"
    return f"the results file{f' {show(names[0])}' if known else ''}"


def _end(number: int) -> str:
    return f"signal {-number} ended the command" if number < 0 else f"the command ended with exit code {number}"


def _said(group: dict, show) -> str:
    kind, number = group["reason"], group["exit_code"]
    if kind not in _FILE:
        return _end(number) if kind == "exit_code" else _RUN[kind]
    return f"{_file(group['files'], show)} {_FILE[kind].format(code=group['import'])}" + ("" if number is None else f", and {_end(number)}")


def _start(count: int, of: int, who: str, when: str) -> str:
    if of == 1:
        return f"In the one {who}run{when}, " if who or when else ""
    return f"In {'both' if count == of == 2 else f'{count} of {of}'} {who}runs{when}, "


def sentences(found: list[dict], of: int, *, who: str = "", when: str = "", show=None) -> list[str]:
    """One sentence for each group of groups(), and one for all beyond SHOWN. of: how many runs that side has. who and when say which
    side: "candidate " in front of the word run, or " before" behind it. show: how a name is written, or None for a text without."""
    said = [(group["runs"], _said(group, show)) for group in found[:SHOWN]]
    if more := sum(group["runs"] for group in found[SHOWN:]):
        said.append((more, "there were other reasons"))
    texts = [f"{_start(count, of, who, when)}{text}." for count, text in said]
    return [f"{text[0].upper()}{text[1:]}" for text in texts]
