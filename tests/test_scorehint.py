"""F-3: a finished run without a score gets a clear warning, and score does not offer an empty claim."""
import json
from pathlib import Path
import shlex
import subprocess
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


def test_one_finished_run_among_failed_ones_is_not_counted_out(repo, capsys):
    script = "import sys; print('nothing here'); raise SystemExit(sys.argv[1] != '1')"
    _, _, err = call(capsys, "run", "--json", "--no-anchor", "--repeat", "2", "--", sys.executable, "-c", script, "{seed}")
    assert "tallylock: warning: The finished run printed no score that TallyLock can read, so it cannot count" in err


@pytest.mark.parametrize("value", ["-0.5", "nan"])
def test_a_score_line_that_cannot_be_read_gets_the_rule(repo, capsys, value):
    _, _, err = call(capsys, "run", "--json", "--no-anchor", "--", sys.executable, "-c", f"print('tallylock: score={value}')")
    assert "printed no score that TallyLock can read" in err and "A score is 0 or more" in err


IMPORTS_PAGE = "https://github.com/TriplePassLabs/tallylock/blob/main/docs/IMPORTS.md#"
PF, IN, DE = "promptfoo-results-v1", "inspect-log-v1", "deepeval-test-run-v2"
LATEST = ".deepeval/.latest_run_full.json"


@pytest.mark.parametrize("argv, profile, path", [
    ("promptfoo eval -o results.json", PF, "results.json"),
    ("npx promptfoo@latest eval -c conf.yaml --output=out/r.json --no-cache", PF, "out/r.json"),
    ("npx --yes promptfoo eval --output page.html r-{seed}.JSON --no-cache", PF, "r-{seed}.JSON"),
    ("pf/node_modules/.bin/promptfoo --verbose eval -o ./a/../r.json", PF, "r.json"),
    ("node node_modules/promptfoo/dist/src/main.js eval -o /tmp/r.json", PF, "/tmp/r.json"),
    ("pf eval -o r.json", PF, "r.json"),
    # Not one that TallyLock can read, or not one that it can name.
    ("promptfoo eval -c conf.json -o page.html", PF, None), ("promptfoo eval", PF, None), ("promptfoo eval -o", PF, None),
    ("promptfoo eval -o r.csv --config r.json", PF, None),
    (["sh", "-c", "promptfoo eval -o $OUT/r.json"], PF, None), (["sh", "-c", "promptfoo eval -o `date`.json"], PF, None),
    (["sh", "-c", "cd support && npx promptfoo eval -o r.json; echo done"], PF, "support/r.json"),
    (["bash", "-euo", "pipefail", "-c", "cd a\ncd b\nNODE_ENV=x promptfoo eval \\\n  --no-cache -o r.json 2>&1 | tee log.json"], PF, "a/b/r.json"),
    (["nice", "/bin/zsh", "-lc", "(promptfoo eval -o 'my results.json')"], PF, "my results.json"),
    (["bash", "-c", "cd \"$HOME/x\" && promptfoo eval -o r.json"], PF, None),
    ("inspect eval task.py --log-dir logs", IN, "inspect.json"), ("uv run inspect eval-set a.py b.py", IN, "inspect.json"),
    (".venv/bin/python -m inspect_ai eval task.py", IN, "inspect.json"),
    (["nice", "sh", "with-env.sh", "promptfoo", "eval", "-c", "conf.yaml", "-o", "r.json"], PF, "r.json"),
    (["sh", "-c", "promptfoo eval -o page.html > log.json"], PF, None),
    ("deepeval test run test_x.py", DE, LATEST), (["sh", "-c", "cd evals && deepeval test run test_x.py"], DE, "evals/" + LATEST),
])
def test_a_command_of_a_tool_that_tallylock_reads_is_known(tmp_path, argv, profile, path):
    tool = scorehint.known(argv.split() if isinstance(argv, str) else argv, tmp_path)
    assert (tool.profile, tool.path) == (profile, path)


@pytest.mark.parametrize("argv", [
    "python eval.py", "promptfoo view", "promptfoo", "inspect view", "inspect log dump x", "python -m inspect eval", "deepeval login",
    "python run.py --name promptfoo", "make eval", "npm run eval", "pytest tests", "python promptfoo_eval.py eval",
    "python eval.py promptfoo/eval.yaml", "sh -c", "", ["python", "-c", "promptfoo eval -o r.json"], ["sh", "-c", "echo 'promptfoo eval"],
    ["sh", "-c", ""], ["echo", "promptfoo eval -o r.json"], ["bash", "run.sh", "x"], ["sh", "-c", "promptfoo view; make eval"],
    # The words are there, and another program runs.
    "docker inspect eval", "echo promptfoo eval -o r.json", "python eval.py --tool promptfoo eval", "nice python -u eval.py deepeval test run",
    "node run.js promptfoo eval", ["sh", "-c", "cd x && grep promptfoo eval"], "python eval.py -m inspect_ai eval", "uv run eval.py pytest ."])
def test_other_commands_are_not(tmp_path, argv):
    assert scorehint.known(argv.split() if isinstance(argv, str) else argv, tmp_path) is None


@pytest.mark.parametrize("before", [
    "", "npx --yes", "pnpm dlx", "yarn", "uv run --with x", "poetry run", "conda run -n evals", "env -u A B=c", "A=b", "time -p", "nice -n 10",
    "timeout 600", "caffeinate -s", "nohup nice", "./with-env.sh", "sh with-env.sh", "dotenv -f .env run --", "python3.12 -u", "uv run python"])
def test_a_tool_is_known_behind_a_program_that_starts_it(tmp_path, before):
    assert scorehint.known([*before.split(), "node_modules/.bin/promptfoo", "eval", "-o", "r.json"], tmp_path).path == "r.json"
    assert scorehint.known([*before.split(), "inspect", "eval", "x.py"], tmp_path).name == "Inspect AI"


@pytest.mark.parametrize("script, profile, path", [
    ("#!/bin/sh\n# Runs promptfoo eval once, and doesn't use the cache\nset -eu\n[ $# -gt 0 ] && echo no\ncd support   # it's the config\n"
     "promptfoo eval \\\n  --no-cache -o out.json # results\n", PF, "support/out.json"),
    ("rm -rf inspect-logs\ninspect eval x.py --log-format json --log-dir inspect-logs\nmv inspect-logs/*.json inspect.json\n", IN, "inspect.json"),
    ("if deepeval test run test_x.py; then\n  echo done\nfi\n", DE, LATEST),
    ("# promptfoo eval -o r.json\npython eval.py\n", None, None), ("echo 'promptfoo eval\n", None, None), ("", None, None)])
def test_a_shell_script_says_which_tool_it_runs(tmp_path, script, profile, path):
    """Inspect needs a short script, so `sh eval.sh` is what people run."""
    (tmp_path/"evals").mkdir()
    (tmp_path/"evals"/"run.sh").write_text(script)
    for words in ("sh evals/run.sh", "bash -e evals/run.sh now", "evals/run.sh", "nice ./evals/run.sh"):
        tool = scorehint.known(words.split(), tmp_path)
        assert (tool and (tool.profile, tool.path)) == (profile and (profile, path)), words
    for words in ("python eval.py evals/run.sh", "cat evals/run.sh", "sh evals/nothere.sh", "sh evals", "sh \0.sh", "sh ."):
        assert scorehint.known(words.split(" "), tmp_path) is None
    (tmp_path/"folder.sh").mkdir()
    (tmp_path/"long.sh").write_text("x" * 70000 + f"\n{script}")
    assert scorehint.known(["sh", "folder.sh"], tmp_path) is None and scorehint.known(["sh", "long.sh"], tmp_path) is None


def test_pytest_is_deepeval_when_a_test_file_says_so(tmp_path):
    (tmp_path/"evals"/"deep").mkdir(parents=True)
    (tmp_path/"evals"/"test_unit.py").write_text("# from deepeval import nothing\nimport json\n")
    (tmp_path/"evals"/"deep"/"test_llm.py").write_text("import json\nfrom deepeval import assert_test\n")
    for words, folder in (("pytest evals/deep/test_llm.py::test_one -q", ""), ("python -m pytest -x evals", ""), ("pytest .", ""),
                          (["sh", "-c", "cd evals && pytest deep"], "evals/")):
        tool = scorehint.known(words.split() if isinstance(words, str) else words, tmp_path)
        assert (tool.name, tool.path) == ("DeepEval", folder + LATEST) and "deepeval test run in place of pytest" in tool.needs
    for words in ("pytest evals/test_unit.py", "pytest nothere.py", "pytest", "python evals/deep/test_llm.py", "pytest -k " + "x" * 5000,
                  "pytest \0.py"):
        assert scorehint.known(words.split(" "), tmp_path) is None


FAKE = """
import json, sys
print("Results: 13 passed, 1 failed (92.86%)")
raise SystemExit(int(sys.argv[2]))
"""


@pytest.fixture
def tool(repo, monkeypatch):
    """A program with the name of an eval tool that prints a pass rate and ends with the given code."""
    monkeypatch.chdir(repo)
    (repo/"fake.py").write_text(FAKE)

    def make(name, code, *words):
        program = repo/name
        program.write_text(f"#!/bin/sh\nexec {sys.executable} {repo/'fake.py'} x {code}\n")
        program.chmod(0o755)
        return ["--", f"./{name}", *words]
    return make


def told(err):
    return err[err.index("tallylock: warning:"):].splitlines()


def test_promptfoo_is_told_of_its_results_file_and_never_of_a_score_line(tool, capsys):
    """All five runs of a good eval were called failed, and with the exit code turned off the advice was to print score=13."""
    lines = [
        "tallylock: warning: This looks like promptfoo. TallyLock reads its results file: add --import promptfoo-results-v1:out/r.json",
        "promptfoo ends with exit code 100 when not every test passed. With --import, a run is finished when its results could be read, "
        "whatever the exit code.",
        "First lock the cases:  tallylock lock new --profile promptfoo-results-v1 --cases-from out/r.json --name \"my cases\" --out lock.json",
        "Then record the runs:  tallylock run --repeat 5 --lock lock.json --import promptfoo-results-v1:out/r.json -- YOUR COMMAND",
        f"Step by step: {IMPORTS_PAGE}promptfoo-promptfoo-results-v1"]
    code, report, err = call(capsys, "run", "--json", "--no-anchor", *tool("promptfoo", 100, "eval", "--no-cache", "-o", "out/r.json"))
    assert (code, report["outcome"], told(err)) == (100, "failed", lines)
    code, report, err = call(capsys, "run", "--json", "--no-anchor", *tool("promptfoo", 0, "eval", "-o", "out/r.json"))
    assert (code, report["outcome"]) == (0, "completed") and told(err) == [
        lines[0], "This run printed no score that TallyLock can read, so it cannot count toward the real score.",
        "Add --no-cache to the command as well. TallyLock refuses answers from promptfoo's cache, because they are not from a new run.",
        *lines[2:]]
    # A real failure is not a question of the results file.
    code, _, err = call(capsys, "run", "--json", "--no-anchor", *tool("promptfoo", 1, "eval", "-o", "out/r.json"))
    assert code == 1 and "tallylock: warning" not in err


def test_promptfoo_without_a_results_file_is_told_how_to_write_one(tool, capsys):
    _, _, err = call(capsys, "run", "--json", "--no-anchor", *tool("promptfoo", 100, "eval", "--no-cache"))
    assert told(err)[0] == ("tallylock: warning: This looks like promptfoo. TallyLock reads the file that promptfoo writes with -o results.json: "
                            "add --import promptfoo-results-v1:results.json")
    assert "--cases-from results.json" in err


def test_inspect_and_deepeval_are_told_too(tool, capsys):
    _, _, err = call(capsys, "run", "--json", "--no-anchor", *tool("inspect", 0, "eval", "task.py"))
    assert told(err) == [
        "tallylock: warning: This looks like Inspect AI. TallyLock reads its log as JSON: add --import inspect-log-v1:inspect.json",
        "This run printed no score that TallyLock can read, so it cannot count toward the real score.",
        "Inspect gives every log a new name, so a short script has to leave it at that path.",
        "First say what a pass is, with the name of your scorer for SCORER:  echo '{\"conditions\": [{\"name\": \"SCORER\", \"source\": \"any\", "
        "\"test\": \">=\", \"value\": \"1\"}]}' > rule.json",
        "Then lock the cases:  tallylock lock new --profile inspect-log-v1 --cases-from inspect.json --name \"my cases\" --pass-rule rule.json "
        "--out lock.json",
        "Then record the runs:  tallylock run --repeat 5 --lock lock.json --import inspect-log-v1:inspect.json -- YOUR COMMAND",
        f"Step by step: {IMPORTS_PAGE}inspect-ai-inspect-log-v1"]
    _, _, err = call(capsys, "run", "--json", "--no-anchor", *tool("deepeval", 1, "test", "run", "test_x.py"))
    assert told(err) == [
        f"tallylock: warning: This looks like DeepEval. TallyLock reads its results file: add --import deepeval-test-run-v2:{LATEST}",
        "pytest and deepeval test run end with exit code 1 when a test failed. With --import, a run is finished when its results could be read, "
        "whatever the exit code.",
        f"First lock the cases:  tallylock lock new --profile deepeval-test-run-v2 --cases-from {LATEST} --name \"my cases\" --out lock.json",
        f"Then record the runs:  tallylock run --repeat 5 --lock lock.json --import deepeval-test-run-v2:{LATEST} -- YOUR COMMAND",
        f"Step by step: {IMPORTS_PAGE}deepeval-deepeval-test-run-v2"]


def test_the_tool_is_named_before_the_other_runs_start_and_again_at_the_end(tool, capsys, repo, monkeypatch):
    seen = []
    monkeypatch.setattr(cli, "_warn", lambda text: seen.append((len(list(repo.glob(".tallylock/plans/*/attempts/*"))), text)))
    call(capsys, "run", "--json", "--no-anchor", "--repeat", "3", *tool("promptfoo", 100, "eval", "--no-cache", "-o", "r-{seed}.json"))
    said = [(runs, text) for runs, text in seen if text and "This looks like promptfoo" in text]
    assert [runs for runs, _ in said] == [1, 3]
    assert said[0][1].endswith("The other 2 runs start now. Ctrl-C stops them; what ran stays on record.\n") and "Ctrl-C" not in said[1][1]
    # The lock is made from one file, and each run has its own.
    assert "--cases-from r-3.json" in said[1][1] and "--import promptfoo-results-v1:'r-{seed}.json'" in said[1][1]


def test_a_tool_whose_wrapper_prints_a_score_needs_no_results_file(repo, capsys, monkeypatch):
    monkeypatch.chdir(repo)
    (repo/"promptfoo").write_text("#!/bin/sh\n[ $2 = 2 ] || echo 'tallylock: score=0.5'\n")
    (repo/"promptfoo").chmod(0o755)
    code, _, err = call(capsys, "run", "--json", "--no-anchor", "--repeat", "3", "--", "./promptfoo", "eval", "{seed}")
    assert code == 0 and "1 of 3 finished runs printed no score" in err and "This looks like" not in err


def test_the_path_is_the_one_to_type_from_where_the_user_stands(tool, capsys, repo, monkeypatch):
    command = tool("promptfoo", 100, "eval", "--no-cache", "-o", "evals/r.json")
    (repo/"evals").mkdir()
    monkeypatch.chdir(repo/"evals")
    monkeypatch.setattr(cli, "_from_top", lambda *_: None)
    assert "add --import promptfoo-results-v1:r.json\n" in call(capsys, "run", "--json", "--no-anchor", *command)[2]


def test_score_names_the_results_file_of_a_known_tool(tool, capsys):
    call(capsys, "run", "--json", "--no-anchor", *tool("promptfoo", 100, "eval", "--no-cache", "-o", "r.json"))
    assert cli.main(["score", "--human"]) == 0
    text = capsys.readouterr().out
    assert ("No finished run of this record has a score, so there is no claim line to paste yet.\nThis looks like promptfoo. TallyLock reads its "
            "results file: add --import promptfoo-results-v1:r.json\nFirst lock the cases:  ") in text
    assert "score=" not in text and "whatever the exit code" not in text


@pytest.mark.parametrize("command, profile, path, way", [
    ("make eval", PF, "r.json", " Give --import the file that your command writes."),
    ("promptfoo eval -o out/r.json", PF, "r.json", " promptfoo writes out/r.json, so give --import promptfoo-results-v1:out/r.json"),
    ("promptfoo eval -o r-{seed}.json", PF, "r.json",
     " promptfoo writes 'r-{seed}.json', so give --import promptfoo-results-v1:'r-{seed}.json'"),
    ("promptfoo eval -o ./r.json", PF, "r.json", " promptfoo did not write that file. It writes its results where -o says."),
    ("promptfoo eval", PF, "r.json", " promptfoo did not write that file. It writes its results where -o says."),
    ("promptfoo eval -o out/r.json", IN, "r.json", " Give --import the file that your command writes."),
    ("inspect eval x.py", IN, "logs/x.json", " Inspect gives every log a new name, so a short script has to leave it at that path. Step by step: "
     + IMPORTS_PAGE + "inspect-ai-inspect-log-v1"),
    ("deepeval test run x.py", DE, "x.json", f" DeepEval writes {LATEST}, so give --import deepeval-test-run-v2:{LATEST}"),
    ("deepeval test run x.py", "deepeval-test-run-v1", "x.json", f" DeepEval writes {LATEST}, so give --import deepeval-test-run-v1:{LATEST}"),
    ("deepeval test run x.py", DE, LATEST, " DeepEval did not write that file."),
    ("pytest test_deep.py", DE, LATEST, " With pytest alone, DeepEval does not write that file for assert_test. Start your tests with deepeval "
     f"test run in place of pytest. Step by step: {IMPORTS_PAGE}deepeval-deepeval-test-run-v2")])
def test_an_import_without_a_file_names_the_one_that_the_tool_writes(tmp_path, monkeypatch, command, profile, path, way):
    monkeypatch.chdir(tmp_path)
    (tmp_path/"test_deep.py").write_text("import deepeval\n")
    # The same plan goes on when only --import changes, and no other advice is that.
    assert scorehint.place(command.split(), tmp_path, profile, (tmp_path/path,)) == (f"TallyLock looked for {path}.{way}", "ive --import " in way)


@pytest.mark.parametrize("name, profile", [("DeepEval", DE), ("promptfoo", PF), ("Inspect AI", IN)])
def test_the_printed_commands_work_as_they_are_printed(repo, capsys, monkeypatch, name, profile):
    """With the file of the tool where the hint says that it is. Only the word SCORER has to be replaced."""
    monkeypatch.chdir(repo)
    export = Path(__file__).parent/"fixtures"/"imports"/{"DeepEval": "deepeval/v2/groups.json", "promptfoo": "promptfoo/one-run-1.json", "Inspect AI": "inspect/run-1.json"}[name]
    path = repo/scorehint.TOOLS[name][1]
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(export.read_bytes())
    lines = [line.partition(":  ")[2] for line in scorehint.how(scorehint.Tool(name, scorehint.TOOLS[name][1]), repo, 1) if ":  " in line]
    *rule, lock, run = lines
    for line in rule:
        subprocess.run(["sh", "-c", line.replace("SCORER", "exact")], check=True, cwd=repo)
    assert lock.startswith("tallylock lock new ") and run.startswith("tallylock run ") and len(rule) == (name == "Inspect AI")
    assert cli.main([*shlex.split(lock)[1:], "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["profile"] == profile and not [text for text in report["warnings"] if "score named" in text]
    words = [*shlex.split(run)[1:-3], "--no-anchor", "--json", "--check", "--", "true"]
    words[words.index("--repeat"):words.index("--repeat") + 2] = []
    assert cli.main(words) == 0 and json.loads(capsys.readouterr().out)["reason"] is None


def test_two_files_without_one_are_both_named(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert scorehint.place(["make"], tmp_path, "phoenix-experiment-v1", (tmp_path/"a.json", tmp_path/"b.json")) == (
        "TallyLock looked for a.json and b.json. Give --import the files that your command writes.", True)


def test_the_page_has_the_sections_that_the_hints_link_to():
    from test_docs import ROOT, _anchors
    assert {section for *_, section in scorehint.TOOLS.values()} <= _anchors(ROOT/"docs"/"IMPORTS.md")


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
