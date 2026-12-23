"""`tallylock run CMD --repeat 5` without a -- : the option would go to the command, which fails, and the failed run would
stay on record. It is refused before anything is recorded."""
import json
import sys

import pytest

from portable import said_why
from tallylock import cli, ledger
from test_unseen import repo  # noqa: F401  A git repository with an eval.


SCORE = "print('tallylock: score=0.5')"


def refused(capsys, repo, *argv):
    """The message of a run that is refused with exit code 2, and that left nothing behind."""
    assert cli.main(["run", *argv]) == 2
    captured = capsys.readouterr()
    assert not (repo/".tallylock").exists() and captured.err == said_why(captured.out) != ""
    return json.loads(captured.out)["errors"][0]["message"]


def test_an_option_behind_the_command_is_refused_and_the_way_is_named(repo, capsys):
    assert refused(capsys, repo, sys.executable, "eval.py", "--repeat", "5") == (
        "--repeat stands after the command, so it would go to your command. Put TallyLock's options first and -- in front of the "
        "command: tallylock run --repeat 5 -- COMMAND. If --repeat belongs to your command, the -- in front of it is enough.")


def test_several_options_are_named_at_once(repo, capsys):
    message = refused(capsys, repo, "--no-tsa", sys.executable, "eval.py", "--no-anchor", "--repeat=3", "--repeat", "4", "--config", "x")
    assert message.startswith("--no-anchor, --repeat and --config stand after the command, so they would go to your command. ")
    assert "tallylock run --no-anchor --repeat 5 --config FILE -- COMMAND. If --no-anchor, --repeat and --config belong to" in message


def test_the_example_for_wait_is_a_number_of_seconds(repo, capsys):
    message = refused(capsys, repo, sys.executable, "eval.py", "--wait", "77")
    assert "tallylock run --wait 10 -- COMMAND" in message and "77" not in message


@pytest.mark.parametrize("argv", [["run", "--wait=VALUE", "--", "true"], ["refresh", "--wait=VALUE"],
                                  ["import", "cases-jsonl-v1", "results.jsonl", "--lock", "lock.json", "--wait=VALUE"]])
def test_wait_takes_a_whole_number_from_1_to_600(repo, capsys, argv):
    for value in ("0", "601", "-1", "1.5", "soon", ""):
        assert cli.main([word.replace("VALUE", value) for word in argv]) == 2
        assert json.loads(capsys.readouterr().out)["errors"][0]["message"] == (
            f"The value of --wait is missing or cannot be used. See: tallylock {argv[0]} --help")
    for value in ("1", "600"):
        assert cli._parser().parse_args([word.replace("VALUE", value) for word in argv]).wait == int(value)
    assert cli._parser().parse_args([word for word in argv if "VALUE" not in word]).wait is None


def every_option():
    return sorted(name for name in cli._parser().parse_args(["run", "x"]).options if name not in ("-h", "--help"))


def test_the_options_are_those_of_the_parser():
    assert {"--repeat", "--lock", "--import", "--json", "--human", "--config", "--no-tsa"} <= set(every_option())


@pytest.mark.parametrize("name", every_option())
def test_every_option_of_run_is_found_and_no_other_word_is_repeated(repo, capsys, name):
    secret = "sk-very-secret"
    message = refused(capsys, repo, "python3", secret, f"--api-key={secret}", f"{name}={secret}", f"--token-{secret}")
    assert message.startswith(f"{name} stands after the command") and "secret" not in message
    assert f"tallylock run {name}" in message


@pytest.mark.parametrize("argv", [
    ["--", sys.executable, "-c", SCORE, "--repeat", "5"],         # The -- says that all of it is the command.
    [sys.executable, "-c", SCORE, "--", "--repeat", "5"],         # Behind the command's own --.
    [sys.executable, "-c", SCORE, "--repeats", "5", "--help"],    # Not ours, and the help of an eval is not our help.
    [sys.executable, "-c", SCORE, "a--repeat", "repeat"]])
def test_what_belongs_to_the_command_is_left_alone(repo, capsys, argv):
    assert cli.main(["run", "--json", "--no-anchor", "--no-tsa", *argv]) == 0
    report = json.loads(capsys.readouterr().out)
    command = argv[1:] if argv[0] == "--" else argv
    assert report["seq"] == 1 and len(ledger.list_plans(repo)) == 1
    assert ledger.load_plan(repo, report["plan_id"])["metadata"]["tallylock_plan"]["argv"] == command


def test_the_first_word_is_the_command_whatever_its_name(repo, capsys):
    """A command cannot be told from a wrong option there: argparse has taken all options in front of it."""
    assert cli.main(["run", "--json", "--no-anchor", "--no-tsa", "no-such-program", "x"]) == 5
    assert "no-such-program" in json.loads(capsys.readouterr().out)["errors"][0]["message"]
