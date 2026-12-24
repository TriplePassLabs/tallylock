"""The README's commands, copied from the page and run in a new repository, as a reader would.

The only changes: no timestamp services (tests use no network), and the plan's ID and the claim line where the page says
PLAN_ID and <that line>.
"""
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]
README = (ROOT/"README.md").read_text(encoding="utf-8")
QUICKSTART = (ROOT/"docs"/"QUICKSTART.md").read_text(encoding="utf-8")
# Six of the thirty cases pass by chance. The chance is the same in every run of these tests: without --seed the number of
# the eval's run is the seed. With real dice, one test in about a hundred found a harmless change worse.
EVAL = '''
import argparse, json, os, random
BROKEN = {}
parser = argparse.ArgumentParser(); parser.add_argument("--seed"); seed = parser.parse_args().seed
with open(os.environ["EVAL_RUNS"], "a+") as runs:
    runs.write("."); nth = runs.tell()
draw = random.Random(int(seed or nth))
cases = {f"case-{n:02}": n not in BROKEN and (n % 5 > 0 or draw.random() < 0.5) for n in range(30)}
with open("results.jsonl", "w") as out:
    for name, passed in cases.items():
        out.write(json.dumps({"case": name, "pass": passed}) + "\\n")
'''


PRINT = re.search(r"In Python: `(print\(.*?\))`", README).group(1)


def blocks(heading, page=README):
    """The command blocks under a heading, each as its lines."""
    section = re.split(r"\n##+ ", re.split(rf"\n##+ {re.escape(heading)}\n", page, maxsplit=1)[1], maxsplit=1)[0]
    return [block.splitlines() for block in re.findall(r"```sh\n(.*?)```", section, re.S)]


def commands(heading, page=README):
    return [line for block in blocks(heading, page) for line in block]


@pytest.fixture
def shell(tmp_path):
    repo, tools = tmp_path/"repo", tmp_path/"tools"
    repo.mkdir()
    tools.mkdir()
    (tools/"python").symlink_to(sys.executable)
    (tools/"tallylock").write_text(f'#!/bin/sh\nPYTHONPATH="{ROOT/"src"}" exec "{sys.executable}" -m tallylock "$@"\n')
    (tools/"tallylock").chmod(0o755)
    env = {**os.environ, "PATH": f"{tools}{os.pathsep}{os.environ['PATH']}", "GIT_CONFIG_GLOBAL": os.devnull,
           "GIT_AUTHOR_NAME": "Reader", "GIT_AUTHOR_EMAIL": "reader@example.com", "GIT_COMMITTER_NAME": "Reader",
           "GIT_COMMITTER_EMAIL": "reader@example.com", "EVAL_RUNS": str(tools/"runs")}

    def run(line, expect=0):
        line = line.replace("tallylock run ", "tallylock run --no-anchor --no-tsa ")
        line = re.sub(r"^(tallylock gate .*)", r"\1 --no-require-timestamp", line)
        done = subprocess.run(["sh", "-c", line], cwd=repo, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True)
        assert done.returncode == expect, f"{line}\n{done.stdout}\n{done.stderr}"
        return done.stdout
    run("git init -q -b main")
    return repo, run


def newest(run):
    """The score report of the newest plan."""
    return json.loads(run("tallylock score --json"))


def test_use_it_on_your_eval(shell):
    repo, run = shell
    (repo/"eval.py").write_text(EVAL + "passed, total = sum(cases.values()), len(cases)\n" + PRINT + "\n")
    run("git add eval.py && git commit -qm 'My eval'")
    record, score, check = commands("Use it on your eval")
    run(record)
    assert "5 completed, 0 failed" in run(score)
    assert json.loads(run(check.replace("<that line>", newest(run)["claim"])))["verdict"] == "match"


def test_an_eval_with_only_a_score_can_be_compared(shell):
    repo, run = shell
    gate = re.search(r"`(tallylock gate [^`]*--score-direction higher)`", README).group(1)
    record, export = commands("Use it on your eval")[0], commands("See which cases got worse")[3]
    assert export == "tallylock export PLAN_ID --format receipt --out old.json"
    for name, broken in (("old.json", "{}"), ("new.json", "{1, 2, 3, 4, 6, 7, 8, 9}")):
        (repo/"eval.py").write_text(EVAL.replace("BROKEN = {}", f"BROKEN = {broken}")
                                    + "passed, total = sum(cases.values()), len(cases)\n" + PRINT + "\n")
        run("git add eval.py && git commit -qm 'A version'")
        run(record)
        run(export.replace("PLAN_ID", newest(run)["plan"]["plan_id"][:8]).replace("old.json", name))
    report = json.loads(run(gate, expect=3))
    assert report["claims"]["score"] == "worse" and report["verdict"] == "blocked"


def test_two_models_are_two_plans(shell):
    repo, run = shell
    (repo/"eval.py").write_text("""
import argparse, os
parser = argparse.ArgumentParser(); parser.add_argument("--model"); model = parser.parse_args().model
seed = int(os.environ["TALLYLOCK_SEED"])
print(f"tallylock: score={ {'small': 0.7, 'large': 0.8}[model] + seed / 1000 }")
""")
    run("git add eval.py && git commit -qm 'My eval'")
    small, large, every, compare = commands("Compare two models or prompts")
    run(small)
    run(large)
    plans = json.loads(run(every))["plans"]
    assert [plan["command"][-1] for plan in plans] == ["large", "small"] and [plan["attempts"] for plan in plans] == [10, 10]
    assert "eval.py --model large" in run(every + " --human")
    text = run(compare.replace("OLD_ID", plans[1]["plan_id"][:8]).replace("NEW_ID", plans[0]["plan_id"][:8]) + " --human")
    assert "If a higher score is better, it got better." in text and "--on-command-change accept" in text


def test_the_quickstart_gates_any_eval_and_takes_new_cases(shell):
    repo, run = shell
    (repo/"eval.py").write_text(EVAL)
    (repo/".gitignore").write_text("results.jsonl\n")
    run("git add eval.py .gitignore && git commit -qm 'My eval'")
    (*lines, export), (record, score, again, gate) = blocks("Gate any eval", QUICKSTART)
    assert record in lines and score in lines and again == export.replace("before.", "after.")
    for line in lines:
        run(line)
    run(export.replace("PLAN", newest(run)["plan"]["plan_id"][:8]))
    (repo/"eval.py").write_text(EVAL.replace("range(30)", "range(35)"))
    for line in blocks("When your cases change", QUICKSTART)[0]:
        run(line)
    run("git add . && git commit -qm 'Five more cases'")
    run(record.replace("lock.json", "lock-2.json"))
    run(again.replace("PLAN", newest(run)["plan"]["plan_id"][:8]))
    report = json.loads(run(gate))
    said, = [item["detail"] for item in report["reasons"] if item["code"] == "cases_added"]
    assert report["verdict"] == "pass" and said.startswith("5 cases are new in the candidate's lock and passed ")


ASKS = """
import json, os, random
prompt, cases = open("prompt.txt").read().strip(), json.load(open("cases.json"))
draw = random.Random(os.environ.get("TALLYLOCK_SEED"))
with open("results.jsonl", "w") as out:
    for name in cases:
        passed = draw.random() < 0.7 if name.endswith("0") else prompt != "worse" or not name.startswith("refund")
        out.write(json.dumps({"case": name, "pass": passed}) + "\\n")
"""


def test_the_quickstart_compares_after_renamed_cases(shell):
    """One question was reworded and the prompt changed. The old commit asks the old question, so it is no fair baseline: there the
    reworded case has no result at all."""
    repo, run = shell
    old, new = [f"case {n}" for n in range(8, 20)] + ["refund 1", "refund 2"], [f"case {n}" for n in range(8, 20)] + ["refund 1", "refund two"]
    for name, text in (("eval.py", ASKS), (".gitignore", "results.jsonl\n"), ("prompt.txt", "good"), ("cases.json", json.dumps(old))):
        (repo/name).write_text(text)
    run("git add . && git commit -qm 'My eval'")
    first = run("git rev-parse HEAD").strip()
    (repo/"cases.json").write_text(json.dumps(new))
    (repo/"prompt.txt").write_text("worse")
    lock, (back, record, forward) = blocks("When your cases change", QUICKSTART)
    export = "tallylock export PLAN --format receipt --out {}.json"
    for line in lock:
        run(line)
    run("git add . && git commit -qm 'New question, new prompt'")
    run(record)
    run(export.format("after").replace("PLAN", newest(run)["plan"]["plan_id"][:8]))
    run(back.replace("OLD_COMMIT", first))
    assert (repo/"prompt.txt").read_text() == "good" and json.loads((repo/"cases.json").read_text()) == new
    run(record)
    run(export.format("before").replace("PLAN", newest(run)["plan"]["plan_id"][:8]))
    run(forward)
    assert run("git status --porcelain --untracked-files=no") == "" and (repo/"prompt.txt").read_text() == "worse"
    text = run("tallylock gate after.json --baseline before.json --human", expect=3)
    assert "blocked, worse" in text and "- refund 1" in text and "- refund two" in text


def test_see_which_cases_broke_and_share(shell):
    repo, run = shell
    (repo/"eval.py").write_text(EVAL)
    run("git add eval.py && git commit -qm 'My eval'")
    before, (*after, gate) = blocks("See which cases got worse")
    for block in (before, after):
        for line in block:
            run(line.replace("PLAN_ID", newest(run)["plan"]["plan_id"][:8]) if "PLAN_ID" in line else line)
        if block is before:
            run("git add lock.json && git commit -qm 'Lock the cases'")
            (repo/"eval.py").write_text(EVAL.replace("BROKEN = {}", "BROKEN = {1, 2, 3}"))
            run("git commit -qam 'A change'")
    report = json.loads(run(gate, expect=3))
    assert report["claims"]["pass_rate"] == "worse"
    text = run(gate + " --human", expect=3)
    assert "blocked, worse" in text and all(f"case-0{n}" in text for n in (1, 2, 3))
    assert json.loads(run("tallylock verify new.json"))["claim"]["state"] == "match"
    run("git remote add origin https://github.com/reader/evals.git")
    commit, share = commands("Share a result people can check")
    run(commit)
    link = run(share)
    assert "https://triplepasslabs.com/tallylock/verify/" in link and (repo/"badge.svg").is_file()


def test_the_readme_verifies_without_an_install():
    assert "`uvx tallylock verify new.json`" in README
