"""Write display/failures.json: why runs gave no results, in the words of gate, compare, score and the check page.

    python tests/vectors/make_failure_vectors.py
"""
from __future__ import annotations

import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
if str(HERE.parent.parent/"src") not in sys.path:
    sys.path.insert(0, str(HERE.parent.parent/"src"))

from tallylock import failures, started  # noqa: E402
from tallylock.imports.engine import REASONS  # noqa: E402


OUT = HERE/"display"/"failures.json"
FILE, TWO = ["results.jsonl"], ["runs.json", "feedback.json"]


def run(reason: str | None = None, exit_code: int = 0, *, outcome: str | None = None, scored: bool = False, files=()) -> dict:
    """What a record holds about one run. Without a reason it is one that finished."""
    return {"outcome": outcome or ("completed" if reason is None else "failed"), "reason": reason, "exit_code": exit_code, "scored": scored,
            "files": [*files]}


def cases() -> list[tuple[str, bool, str | None, list[dict]]]:
    """(what it is about, whether the record has a lock, which side of a comparison, its runs)."""
    def failed(reason, exit_code=0, files=FILE):
        return run(f"import {reason}", exit_code, files=files)
    good, scored, unread = run(files=FILE), run(scored=True), failed("import_unreadable", 1)
    killed = run("interrupted by SIGTERM", 143, outcome="aborted")
    lost = run(started.REASON, started.EXIT_CODE, outcome="aborted")
    return [
        *((f"every run with {code}", True, None, [failed(code)] * 5) for code in REASONS),
        ("one of two results files", True, None, [failed("import_unreadable", files=TWO)] * 3),
        ("a results file without a name on record", True, None, [failed("import_unreadable", files=())] * 3),
        ("a results file with a name of its own in each run", True, None, [failed("import_unreadable", files=[f"results-{seed}.json"]) for seed in range(1, 6)]),
        ("some runs of a side before", True, "before", [unread, unread, good, good, good]),
        ("some runs of a side now", True, "now", [good, unread, good, good, good]),
        ("beside an anchor", True, "in the baseline", [unread] * 4),
        ("one run", True, None, [unread]),
        ("one run of one side", True, "before", [unread]),
        ("both runs", True, None, [unread, unread]),
        ("both runs of one side", True, "now", [unread, unread]),
        ("one of two runs", True, None, [good, unread]),
        ("an exit code beside the results file", True, None, [failed("import_unreadable", 127)] * 5),
        ("two exit codes beside the results file", True, None, [failed("import_unreadable", 127)] * 2 + [failed("import_unreadable", 2)] * 3),
        ("a signal beside the results file", True, None, [failed("import_unreadable", -9)] * 5),
        ("a run that was stopped and one that nobody recorded", True, None, [good, killed, lost, good, good]),
        ("a run that could not be recorded", True, None, [good, run("recording failed"), run("outputs refused"), good, good]),
        ("a reason that nobody knows", True, None, [good, run("the machine was on fire"), run("import import_something"), good, good]),
        ("more than three reasons", True, None, [failed("import_unreadable", code) for code in (0, 2, 2, 3, 3, 3, 127)] + [killed, good]),
        ("an exit code without a lock", False, None, [run("exit code 1", 1)] * 5),
        ("a signal without a lock", False, None, [run("exit code -11", -11)] * 5),
        ("runs without a score", False, None, [run()] * 5),
        ("one run without a score", False, "now", [scored, run(), scored, scored, scored]),
        ("nothing to say", True, None, [good] * 5),
        ("nothing to say without a lock", False, None, [scored] * 5),
    ]


def said(lock: bool, when: str | None, runs: list[dict]) -> list[str]:
    entries = [{"outcome": item["outcome"], "exit_code": item["exit_code"], "score": {"numerator": 1, "denominator": 2} if item["scored"] else None}
               for item in runs]
    results = [{"reason": item["reason"], "metadata": {"tallylock_attempt": {"import_names": item["files"]}}} for item in runs]
    return failures.sentences(failures.groups(entries, results, scores=not lock), len(runs), when=f" {when}" if when else "")


def generate() -> str:
    lines = [json.dumps({"name": name, "lock": lock, "when": when, "runs": runs, "says": said(lock, when, runs)})
             for name, lock, when, runs in cases()]
    return "[\n" + ",\n".join(lines) + "\n]\n"


if __name__ == "__main__":
    OUT.write_text(generate(), encoding="utf-8")
    print(f"wrote {len(cases())} cases")
