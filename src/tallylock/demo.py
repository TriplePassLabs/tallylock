"""`tallylock demo`: a toy eval, its real score, and a gate that stops a planted regression (F-5).

Everything happens in a git repository of its own in a temporary folder, with no network, no git identity and no git
configuration of the user. The steps are real TallyLock commands with their real output; long output is cut on the
screen and complete in the JSON report."""
from __future__ import annotations

from contextlib import contextmanager
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from . import filesystem, ledger, tally
from .command import Interrupted
from .errors import TallyLockError


FORMAT = "tallylock.demo.v1"
CASES = 40
RUNS = 5
TOPICS = ("sums", "dates", "units", "spelling")
_WRITER = """\
with open("results.jsonl", "w") as file:
    for case, ok in results.items():
        print(json.dumps({"case": case, "pass": ok}), file=file)"""
_EVAL = '''\
"""A toy eval: a made-up model answers {cases} made-up questions. No network and no API key."""
import json, os, random

run = os.environ["TALLYLOCK_ATTEMPT"]
version = json.load(open("model.json"))["version"]
results = {{}}
for case in json.load(open("cases.json")):
    luck = random.Random(f"{{version}}, {{run}}, {{case}}").random()
    results[case] = luck < .6 if case.startswith("spelling") else True   # "spelling" is flaky: right 6 times in 10
    if version == "C" and case.startswith("dates"):                      # the planted regression
        results[case] = False
print(f"model {{version}}: {{sum(results.values())}} of {{len(results)}} right")
{writer}
'''


@contextmanager
def _surroundings(folder: Path):
    """Work in folder with a git that reads no configuration and knows no other repository; put everything back."""
    before, environment, durable = os.getcwd(), dict(os.environ), filesystem.DURABLE
    who = {"NAME": "TallyLock demo", "EMAIL": "demo@example.invalid"}
    try:
        for name in [name for name in os.environ if name.startswith("GIT_")]:
            del os.environ[name]
        os.environ.update({"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
                           **{f"GIT_{role}_{key}": value for role in ("AUTHOR", "COMMITTER") for key, value in who.items()}})
        os.chdir(folder)
        filesystem.DURABLE = False  # A demo does not have to survive a power cut, and slow disks make it slow.
        yield
    finally:
        filesystem.DURABLE = durable
        os.chdir(before)
        os.environ.clear()
        os.environ.update(environment)


def _git(*arguments: str) -> None:
    try:
        done = subprocess.run(["git", *arguments], stdin=subprocess.DEVNULL, capture_output=True)
    except OSError:
        raise TallyLockError("The demo needs git. Install git, then run it again.", code=2) from None
    if done.returncode:
        raise TallyLockError("The demo could not make its own git repository. Is git installed?", code=5)


class _Demo:
    def __init__(self, show):
        self.show, self.steps = show, []

    def say(self, text: str) -> None:
        self.show(f"\n{text}\n")

    def run(self, *argv: str, expect: int = 0, lines: int = 100) -> None:
        """Run one TallyLock command in this process and show it with the first lines of its output."""
        from . import cli
        shown = " ".join(["tallylock", *(f'"{item}"' if " " in item else item for item in argv)])
        shown = shown.replace(sys.executable, "python3")
        self.show(f"\n$ {shown}\n")
        output = io.TextIOWrapper(io.BytesIO(), encoding="utf-8", write_through=True)
        real = sys.stdout, sys.stderr
        sys.stdout = sys.stderr = output
        try:
            # Everything after -- belongs to the eval.
            code = cli.main([argv[0], "--human", *argv[1:]] if "--" in argv else [*argv, "--human"])
        finally:
            sys.stdout, sys.stderr = real
        # The path of a temporary folder says nothing and is gone at the end.
        text = output.buffer.getvalue().decode("utf-8", "replace").replace(f"{Path.cwd()}{os.sep}", "")
        rows = text.splitlines(keepends=True)
        if len(rows) <= lines + 2:
            lines = len(rows)  # Two lines take no more room than a note about them.
        self.show("".join(rows[:lines]))
        if len(rows) > lines:
            self.show(f"  ({len(rows) - lines} more lines)\n")
        self.steps.append({"command": shown, "code": code, "output": text})
        if code > 128:
            raise Interrupted(code - 128)
        if code != expect:
            raise TallyLockError(f"The demo stopped: this step ended with exit code {code}, not {expect}: {shown}", code=5)


def _story(demo: _Demo, repo: Path) -> None:
    profile, results = "cases-jsonl-v1", "results.jsonl"
    cases = [f"{topic}-{number:02}" for topic in TOPICS for number in range(1, CASES // len(TOPICS) + 1)]
    (repo/"eval.py").write_text(_EVAL.format(cases=CASES, writer=_WRITER))
    (repo/"cases.json").write_text(json.dumps(cases))
    (repo/"pass-rule.json").write_text(json.dumps({"conditions": [{"name": "pass", "source": "any", "test": "==",
                                                                   "value": "1"}]}))
    (repo/"model.json").write_text('{"version": "A"}\n')
    _git("init", "-q")
    _git("add", ".")
    _git("commit", "-qm", "Toy eval, model A")

    def version():
        demo.run("run", "--repeat", str(RUNS), "--no-anchor", "--lock", "lock.json", "--import", f"{profile}:{results}",
                 "--", sys.executable, "eval.py")
        return ledger.list_plans(repo)[-1]

    demo.say(f"1. A toy eval asks a made-up model {CASES} questions. First, lock which questions count.")
    demo.run("lock", "new", "--profile", profile, "--cases", "cases.json", "--pass-rule", "pass-rule.json", "--name",
             "toy questions", "--out", "lock.json", lines=2)
    demo.say(f"2. Run it {RUNS} times. The model is a little random, so no single run is the real score.")
    first = version()
    demo.say("3. The real score is the average with its range, not the best run.")
    demo.run("score", lines=4)
    claim = tally.format_claim(tally.plan_summary(repo, first), tally.repo_summary(repo))
    demo.say("4. Anyone can check the claim line. A line with a changed number fails.")
    demo.run("check", claim)
    demo.run("check", claim.replace(f"best of {RUNS} runs", "best of 1 runs"), expect=3)
    demo.run("export", first[:8], "--format", "receipt", "--out", "version-a.json", lines=1)

    def release(name, change, expect):
        demo.say(change)
        (repo/"model.json").write_text(json.dumps({"version": name}) + "\n")
        _git("commit", "-qam", f"Model {name}")
        plan, file = version(), f"version-{name.lower()}.json"
        demo.run("export", plan[:8], "--format", "receipt", "--out", file, lines=1)
        return lambda lines: demo.run("gate", file, "--baseline", "version-a.json", "--no-require-timestamp", expect=expect,
                                      lines=lines)

    gate = release("B", "5. Model B is as good as model A, only its luck is different. It scores a little lower.", 0)
    demo.say("6. Is that a real drop? The gate cannot tell it from noise, so the release goes on.\n"
             "   (The demo is offline, so its runs have no timestamps. That is why the gate gets --no-require-timestamp.)")
    gate(3)
    gate = release("C", "7. Model C gets every question about dates wrong.", 3)
    demo.say("8. That is a real drop. The gate stops the release and names the cases that broke.")
    gate(8)


def run(keep: Path | None = None, show=lambda text: None) -> dict:
    """Play the demo and return its report. With keep, work there and leave everything; keep must be new or empty."""
    if keep is not None:
        if keep.exists() and (not keep.is_dir() or any(keep.iterdir())):
            raise TallyLockError("--keep needs a new or empty folder", code=2)
        keep.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="tallylock-demo-")) if keep is None else keep
    demo = _Demo(show)
    try:
        with _surroundings(folder):
            _story(demo, Path.cwd())
    finally:
        if keep is None:
            shutil.rmtree(folder, ignore_errors=True)
    return {"format": FORMAT, "code": 0, "steps": demo.steps, "kept": None if keep is None else str(keep)}
