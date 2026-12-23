"""Small texts that sent the second stranger the wrong way. Each says what is wrong and what to type instead."""
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys

import pytest

from tallylock import cli, ledger
from portable import HANG
from test_unseen import git, repo  # noqa: F401  A git repository with an eval.


ROOT = Path(__file__).resolve().parents[1]
GATE = ROOT/"tests"/"vectors"/"gate-noise"/"not-worse"
WRITES_CASES = """
import json, sys
with open("results.jsonl", "w") as out:
    for n in range(8):
        out.write(json.dumps({"case": n, "pass": n > 0 or sys.argv[1] == "1"}) + chr(10))
"""


def text(capsys, *argv, code=0):
    """The lines that a person sees."""
    assert cli.main([*argv, "--human"] if "--" not in argv else [argv[0], "--human", *argv[1:]]) == code
    return capsys.readouterr().out.splitlines()


def refused(capsys, *argv, code=2):
    assert cli.main([*argv, "--json"]) == code
    return json.loads(capsys.readouterr().out)["errors"][0]["message"]


def runs(capsys, *scores):
    """Record a run for each score; the ID of the plan."""
    script = f"import sys; print('tallylock: score=' + {list(scores)!r}[int(sys.argv[1]) - 1])"
    text(capsys, "run", "--no-anchor", "--no-tsa", "--repeat", str(len(scores)), "--", sys.executable, "-c", script, "{seed}")
    return ledger.list_plans(cli._repo())[-1]


def test_the_way_on_after_a_new_lock_is_a_command_that_works(repo, capsys):
    (repo/"cases.py").write_text(WRITES_CASES)
    git(repo, "add", "cases.py")
    git(repo, "commit", "-qm", "two")
    subprocess.run([sys.executable, "cases.py", "1"], check=True)
    line = text(capsys, "lock", "new", "--profile", "cases-jsonl-v1", "--cases-from", "results.jsonl", "--name", "n", "--out",
                "my lock.json")[-1]
    assert line == "Next: tallylock run --repeat 5 --lock 'my lock.json' --import cases-jsonl-v1:RESULTS -- YOUR EVAL"
    command = shlex.split(line.removeprefix("Next: tallylock ").replace("RESULTS", "results.jsonl"))[:-2]
    assert text(capsys, *command, sys.executable, "cases.py", "{seed}")[0] == "Ran 5 times: 5 finished, 0 failed."


def test_verify_with_a_plan_id_says_how_to_make_the_file(repo, capsys):
    plan = runs(capsys, "0.5")
    for typed in (plan, plan[:8]):
        assert refused(capsys, "verify", typed) == (
            "verify reads a receipt file, and this looks like a plan ID. Make the file first: tallylock export PLAN_ID --format "
            "receipt --out receipt.json")
    # A file with such a name is a file.
    text(capsys, "export", plan, "--format", "receipt", "--out", plan[:8])
    assert text(capsys, "verify", plan[:8])[5].startswith("1 run, 1 completed, 0 failed. Best 0.500.")


def test_verify_says_plainly_that_there_is_no_such_file(repo, capsys):
    (repo/"dangling.json").symlink_to("nowhere.json")
    for typed, code in (("nowhere.json", 5), ("no/such/folder/x.json", 5), ("dangling.json", 2)):
        assert text(capsys, "verify", typed, code=code) == [f"There is no file {typed}."]


def test_export_with_a_file_says_what_it_takes(repo, capsys):
    plan = runs(capsys, "0.5")
    for typed in ("new.json", "out/new.json"):
        assert refused(capsys, "export", typed, "--format", "receipt") == (
            "export takes a plan ID, not a file. tallylock score shows the IDs")
    assert refused(capsys, "export", "0" * 8, "--format", "receipt", code=3) == (
        "No record here has the ID or the commit '00000000'. To list them: tallylock score --all")
    assert text(capsys, "score")[0].startswith(f"Plan {plan[:8]}: ")


def test_a_gate_without_a_baseline_says_what_to_give_and_when(capsys):
    message = refused(capsys, "gate", str(GATE/"candidate.tallylock.json"))
    assert message == ("gate compares with the receipt of the version before: add --baseline old.json. tallylock export PLAN_ID "
                       "--format receipt --out old.json writes it. For the very first version there is nothing to compare with: "
                       "add --no-baseline not_requested")


@pytest.mark.parametrize("ancestor", [False, True])
def test_a_baseline_file_is_not_called_chosen_or_committed_when_nobody_looked(capsys, ancestor):
    head = json.loads(json.loads((GATE/"baseline.tallylock.json").read_text())["plan"])["metadata"]["tallylock_plan"]["head"]
    argv = ["gate", str(GATE/"candidate.tallylock.json"), "--baseline", str(GATE/"baseline.tallylock.json"),
            "--no-require-timestamp", *(["--baseline-commit", head, "--baseline-ancestor"] if ancestor else [])]
    lines = text(capsys, *argv)
    given = "a receipt file that was given to this check; " + (
        "the caller says that its commit is an ancestor of the candidate's, and " if ancestor else "")
    given += "whether it is the right one was not checked"
    assert any(line.startswith(f"Baseline: {given}; file SHA-256 ") for line in lines)
    assert "committed in the repository" not in " ".join(lines)
    assert cli.main([*argv, "--json"]) == 0
    trust = json.loads(capsys.readouterr().out)["trust"]
    assert any(line.startswith(f"The baseline is {given}. TallyLock checked that it is intact.") for line in trust)
    assert "committed in the repository" not in " ".join(trust)
    # The report of 0.2 keeps its words.
    assert "chosen by the team and committed in the repository" in " ".join(text(capsys, *argv, "--rule", "exact"))


STOPS = ("import os, signal, sys, time; print('tallylock: score=0.5', flush=True); "
         "sys.argv[1] == sys.argv[2] and (os.kill(os.getppid(), signal.SIGINT), time.sleep(60))")


@pytest.mark.parametrize("repeat, at, words", [
    (5, 2, "3 of the 5 runs were not started. To do them, give the same command with --repeat 3"),
    (3, 2, "1 of the 3 runs was not started. To do it, give the same command with --repeat 1"),
    (2, 2, None), (1, 1, None)])
def test_a_repeat_that_was_stopped_says_what_is_left(repo, repeat, at, words):
    done = subprocess.run([sys.executable, "-m", "tallylock", "run", "--human", "--no-anchor", "--no-tsa", "--repeat", str(repeat),
                           "--", sys.executable, "-c", STOPS, "{seed}", str(at)], capture_output=True, text=True, timeout=HANG,
                          env={**os.environ, "PYTHONPATH": str(ROOT/"src")})
    assert done.returncode == 130
    recorded = f"Detail: Command interrupted. It is recorded as attempt {at} of this plan"
    assert done.stdout.splitlines()[-1] == recorded + (f". {words}" if words else "")


@pytest.mark.parametrize("scores, words", [
    (["0.5"], "Best 0.500. Real score 0.500 (one scored run, no range yet)."),
    # The range of these two is wider than the scale: 0.500 ± 5.083.
    (["0.9", "0.1"], "Best 0.900. Real score 0.500. Two scored runs are too few to tell how far the score moves; 5 or more make a "
                     "useful range."),
    (["0.5", "0.6", "0.7"], "The range comes from only 3 scored runs; 5 or more make it useful."),
    (["0.5", "0.6", "0.7", "0.6"], "The range comes from only 4 scored runs; 5 or more make it useful."),
    (["0.5", "0.5"], "Best 0.500. Real score 0.500. Two scored runs are too few to tell how far the score moves; 5 or more make a "
                     "useful range."),
    (["0.5", "0.6", "0.7", "0.6", "0.5"], r"± 0\.\d{3}\.")])
def test_a_range_from_few_runs_says_how_few_they_are(repo, tmp_path, capsys, scores, words):
    plan = runs(capsys, *scores)
    line = text(capsys, "score")[1]
    assert re.search(words if "\\" in words else re.escape(words), line).end() == len(line)
    # verify gives the same line about the file.
    text(capsys, "export", plan, "--format", "receipt", "--out", str(tmp_path/"plan.json"))
    assert text(capsys, "verify", str(tmp_path/"plan.json"))[5].endswith(line)


def test_the_list_of_plans_gives_two_runs_no_range_either_and_the_claim_line_keeps_it(repo, capsys):
    runs(capsys, "0.9", "0.1")
    [plan] = [line for line in text(capsys, "score", "--all") if "2 runs" in line]
    assert "score 0.500  " in plan and "±" not in plan
    assert any("adjusted 0.500 ± 5.083 (95% CI, 2 completed, 0 failed)" in line for line in text(capsys, "score"))


def test_the_closing_lines_of_a_repeat_ask_for_five(repo, capsys):
    argv = ["run", "--no-anchor", "--no-tsa", "--repeat", "2", "--", sys.executable, "eval.py", "score.txt"]
    ends = [text(capsys, *argv)[-2] for _ in range(3)]
    assert ends == ["This plan now has 2 recorded attempts. 5 or more give a useful range.",
                    "This plan now has 4 recorded attempts. 5 or more give a useful range.", "This plan now has 6 recorded attempts."]


def test_a_lock_with_few_runs_says_it_too(tmp_path, capsys):
    name = ROOT/"tests"/"vectors"/"claims"/"valid-set-of-two"/"receipt.tallylock.json"
    line = text(capsys, "verify", str(name))[5]
    assert line.startswith("Pass rate ") and line.endswith("only 3 scored runs; 5 or more make it useful.")


def test_the_demo_explains_the_option_and_where_the_rest_is(capsys):
    assert cli.main(["demo", "--human"]) == 0
    lines = capsys.readouterr().out.splitlines()
    first = next(place for place, line in enumerate(lines) if "--no-require-timestamp" in line)
    assert lines[first] == ("   (The demo is offline, so its runs have no timestamps. That is why the gate gets "
                            "--no-require-timestamp.)")
    assert lines[-2] == "Long output was cut here. All of it is in the report of: tallylock demo --json"


def test_a_file_name_in_front_of_a_message_keeps_its_letters():
    from tallylock.render import _sentence
    assert [_sentence(text) for text in ("the file has no rows", "no rows", "a line is too long", "results has no rows", "nofile.jsonl is empty", "",
                                         "The end")] == ["The file has no rows", "No rows", "A line is too long", "results has no rows",
                                                         "nofile.jsonl is empty", "", "The end"]
