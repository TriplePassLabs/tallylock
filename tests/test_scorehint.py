"""F-3: a finished run without a score gets a clear warning, and score does not offer an empty claim."""
import json
import sys

import pytest

from tallylock import cli, ledger, scorehint
from test_cli_tally import call, repo  # noqa: F401 - repo is a fixture


@pytest.mark.parametrize("text,line", [
    ("accuracy: 0.8", "0.8"), ("Accuracy = 0.80", "0.80"), ("acc 0.8125", "0.8125"), ('"score": 17,', "17"),
    ("F1: 81.5%", "0.815"), ("Accuracy: 80 %", "0.80"), ("pass rate is 100%", "1.00"), ("passed 37 of 50", "37/50"),
    ("37/50 passed", "37/50"), ("37 out of 50 correct", "37/50"), ("0.91 accuracy", "0.91"),
    ("Final result: accuracy: 0.71, f1: 0.66", "0.66"), ("| **Accuracy** | x", None), ("exact_match: 0.4", "0.4"),
    ("TallyLock: score=0.8", "0.8"), ("tallylock: score = 0.8", "0.8"), ("INFO tallylock: score=0.8", "0.8"),
    ("accuracy: 1e-3", "1e-3"), ("accuracy: 0.8333333333333334", "0.8333333333333334"), ("score 1.5e-05%", "0.00000015"),
    ("passed 1e1 of 20", None), ("accuracy: -0.5", None), ("accuracy: nan", None), ("accuracy@1: 0.5", "0.5"),
    ("passed 9 of 0", None), ("passed 9 of 3", None), ("epoch 3 loss 0.2", None), ("version 0.8", None),
    ("inaccuracy: 0.8", None), ("accuracy: 0.8.1", None), ("Accuracy (%): 80", "80"), ("", None),
    ("tallylock: score=0.815.", "0.815"), ("Accuracy: 0.815. Done.", "0.815"), ("37/50 passed.", "37/50"), ("passed 37 of 50.", "37/50"),
    ("score 1.2.3", None),
])
def test_score_like_lines(text, line):
    assert scorehint.score_line(text) == (None if line is None else f"tallylock: score={line}")


@pytest.mark.parametrize("text", ["accuracy: 0.8", "F1: 81.5%", "passed 37 of 50", "score: 999999999999999",
                                  "accuracy: 0.1234567890123", "acc 0.1234567890123%",
                                  "accuracy: 0.8333333333333334", "acc: 83.33333333333333%", "loss score: 1e-05", "score: 000000000000001.5"])
def test_every_suggested_line_is_one_tallylock_reads(text):
    assert ledger.parse_score(scorehint.score_line(text).encode() + b"\n") is not None


@pytest.mark.parametrize("mode", ["--json", "--human"])
def test_the_warning_is_on_stderr_in_both_modes_and_names_the_line(repo, capsys, mode):
    code = cli.main(["run", mode, "--no-anchor", "--", sys.executable, "-c", "print('accuracy: 0.8'); print('done')"])
    out, err = capsys.readouterr()
    assert code == 0
    assert "Your eval printed:        accuracy: 0.8\n" in err and "Make it print this line:  tallylock: score=0.8\n" in err
    assert "tallylock: warning" not in out
    if mode == "--json":
        assert json.loads(out)["score"] is None


def test_the_first_run_without_a_score_warns_before_the_second_one_starts(repo, capsys, monkeypatch):
    """Five runs of an expensive eval that all lack the score line are a bad way to learn about it."""
    seen = []
    monkeypatch.setattr(cli, "_warn", lambda text: seen.append((len(list(repo.glob(".tallylock/plans/*/attempts/*"))), text)))
    command = ["--", sys.executable, "-c", "print('Accuracy: 0.8.')"]
    assert call(capsys, "run", "--json", "--no-anchor", "--repeat", "3", *command)[0] == 0
    said = [(runs, text) for runs, text in seen if text and "printed no score" in text]
    assert [runs for runs, _ in said] == [1, 3]
    assert said[0][1].endswith("The other 2 runs start now. Ctrl-C stops them; what ran stays on record.\n")
    assert all("Make it print this line:  tallylock: score=0.8\n" in text for _, text in said)
    assert "3 of 3 finished runs" in said[1][1] and "Ctrl-C" not in said[1][1]
    seen.clear()
    assert call(capsys, "run", "--json", "--no-anchor", "--repeat", "2", *command)[0] == 0
    assert "The other run starts now. Ctrl-C stops it;" in "".join(text for _, text in seen if text)
    seen.clear()
    assert call(capsys, "run", "--json", "--no-anchor", *command)[0] == 0
    assert "Ctrl-C" not in "".join(text for _, text in seen if text)


def test_no_early_warning_when_the_first_run_has_a_score_or_failed(repo, capsys):
    for script in ("import sys; print('tallylock: score=0.5' if sys.argv[1] in '14' else 'x')", "raise SystemExit(1)"):
        code, report, err = call(capsys, "run", "--json", "--no-anchor", "--repeat", "3", "--", sys.executable, "-c", script, "{seed}")
        assert "Ctrl-C" not in err and len(report["repeat"]) == 3 and code == ("sys.argv" not in script)


def test_repeats_get_one_warning_with_the_count(repo, capsys):
    script = "import sys; print('nothing here' if sys.argv[1] != '1' else 'tallylock: score=0.5')"
    code, _, err = call(capsys, "run", "--json", "--no-anchor", "--repeat", "3", "--", sys.executable, "-c", script, "{seed}")
    assert code == 0 and err.count("warning") == 1 and "2 of 3 finished runs printed no score" in err
    assert f"Make your eval print a line like this one:  {scorehint.EXAMPLE}" in err


@pytest.mark.parametrize("value", ["-0.5", "nan"])
def test_a_score_line_that_cannot_be_read_gets_the_rule(repo, capsys, value):
    _, _, err = call(capsys, "run", "--json", "--no-anchor", "--", sys.executable, "-c", f"print('tallylock: score={value}')")
    assert "printed no score that TallyLock can read" in err and "A score is 0 or more" in err


def test_no_warning_for_a_score_a_failure_or_an_import(repo, capsys):
    for script in ("print('tallylock: score=0.5')", "print('accuracy: 0.8'); raise SystemExit(3)"):
        _, _, err = call(capsys, "run", "--json", "--no-anchor", "--", sys.executable, "-c", script)
        assert "warning" not in err
    assert scorehint.warning([{"outcome": "completed", "score": {"numerator": 1, "denominator": 2}}], repo) is None


def test_a_line_on_stderr_is_found_and_control_characters_never_reach_the_terminal(repo, capsys):
    script = "import sys; sys.stderr.write('\\x1b[31maccuracy: 0.8\\x1b[0m \\u202e\\x07' + 'x' * 300 + '\\n')"
    _, _, err = call(capsys, "run", "--json", "--no-anchor", "--", sys.executable, "-c", script)
    hint = err[err.index("tallylock: warning"):]
    assert "score=0.8" in hint and "standard output" in hint
    assert not set("\x1b\x07\u202e") & set(hint) and max(map(len, hint.splitlines())) < 160


def test_a_bad_score_file_names_the_shape(repo, capsys):
    (repo/"score.json").write_text('{"accuracy": 0.8}')
    _, _, err = call(capsys, "run", "--json", "--no-anchor", "--score-file", str(repo/"score.json"), "--",
                     sys.executable, "-c", "print('accuracy: 0.8')")
    assert "left no usable score file" in err and '{"numerator": 74, "denominator": 100}' in err


def test_score_without_scores_says_so_and_offers_no_claim(repo, capsys):
    call(capsys, "run", "--json", "--no-anchor", "--", sys.executable, "-c", "print('accuracy: 0.8')")
    code, report, _ = call(capsys, "score", "--json")
    assert code == 0 and report["claim"].startswith("unscored best of 1 runs")  # The JSON of 0.2 stays.
    assert cli.main(["score", "--human"]) == 0
    text = capsys.readouterr().out
    assert "no claim line to paste yet" in text and scorehint.EXAMPLE in text and "unscored best" not in text
