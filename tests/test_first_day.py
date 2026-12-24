"""What people do on their first day with TallyLock: each of these once failed without saying why, or did nothing silently."""
import json
from pathlib import Path
import re
import subprocess
import sys

import pytest

from tallylock import canonical, cli, compare, gate, ledger, started
from tallylock.capabilities import capabilities
from tallylock.errors import Exists
from test_cli_tally import call


VECTORS = Path(__file__).parent/"vectors"


CASES = """
import json, sys
name, count = sys.argv[1], int(sys.argv[2])
with open(name, "w") as out:
    for n in range(count):
        out.write(json.dumps({"case": n, "pass": n > 0}) + chr(10))
"""
WRITES_A_SCORE_FILE = """
import json, sys
open(sys.argv[1], "w").write(json.dumps({"numerator": 1, "denominator": 2}))
"""
WRITES_A_FOLDER = """
import os, sys
os.mkdir(sys.argv[1])
open(os.path.join(sys.argv[1], "a.txt"), "w").write(sys.argv[1])
print("tallylock: score=0.5")
"""


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A real git repository with a few evals, and the user in its top folder."""
    root = (tmp_path/"repo").resolve()
    (root/"evals").mkdir(parents=True)
    for name, text in (("cases.py", CASES), ("score_file.py", WRITES_A_SCORE_FILE), ("folder.py", WRITES_A_FOLDER),
                       ("evals/mine.py", "print('tallylock: score=0.5')")):
        (root/name).write_text(text)
    monkeypatch.chdir(root)
    for argv in (["init", "-q"], ["add", "."], ["-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "evals"]):
        subprocess.run(["git", *argv], check=True)
    return root


@pytest.fixture
def locked(repo, capsys):
    """The same, with a lock for the 12 cases of cases.py."""
    subprocess.run([sys.executable, "cases.py", "results.jsonl", "12"], check=True)
    assert call(capsys, "lock", "new", "--json", "--profile", "cases-jsonl-v1", "--cases-from", "results.jsonl", "--name", "n",
                "--out", "lock.json")[0] == 0
    return repo


def human(capsys, *argv):
    """A command as a person sees it: exit code, standard output, standard error."""
    code = cli.main([*argv, "--human"])
    return code, *capsys.readouterr()


def run(capsys, *argv):
    """The same for a run."""
    code = cli.main(["run", "--human", "--no-anchor", "--no-tsa", *argv])
    return code, *capsys.readouterr()


@pytest.mark.parametrize("options, command", [
    (["--lock", "lock.json", "--import", "cases-jsonl-v1:out-{seed}.jsonl"], ["cases.py", "out-{seed}.jsonl", "12"]),
    (["--score-file", "score-{seed}.json"], ["score_file.py", "score-{seed}.json"]),
    (["--outputs", "out-{seed}"], ["folder.py", "out-{seed}"]),
])
def test_the_seed_can_stand_in_the_name_of_a_results_file(locked, capsys, options, command):
    code, report, _ = call(capsys, "run", "--json", "--no-anchor", "--no-tsa", "--repeat", "2", *options, "--",
                           sys.executable, *command)
    assert code == 0, report
    assert [row["outcome"] for row in report["repeat"]] == ["completed", "completed"]
    assert all(row["score"] is not None for row in report["repeat"])
    if "--outputs" in options:
        artifacts = locked/report["receipt"]/"artifacts"
        assert next(artifacts.rglob("a.txt")).read_text() == "out-2"


def test_a_missing_outputs_folder_is_named(repo, capsys):
    code, _, err = run(capsys, "--outputs", "nowhere", "--", sys.executable, "evals/mine.py")
    assert code == 0 and "there was no folder nowhere after the run, so no output files were stored" in err


def test_a_check_of_one_export_wants_its_real_name(locked, capsys):
    code = cli.main(["run", "--human", "--check", "--lock", "lock.json", "--import", "cases-jsonl-v1:out-{seed}.jsonl", "--", "x"])
    assert code == 2 and "--check reads one file, so give its name with the number in place of {seed}" in capsys.readouterr().out


@pytest.mark.parametrize("script, said", [
    ("pass", "missing"), ("import os; os.symlink('lock.json', 'out.jsonl')", "a link"), ("import os; os.mkdir('out.jsonl')", "cannot be read")])
def test_a_run_says_what_is_wrong_with_the_results_file(locked, capsys, script, said):
    """It said "missing, unreadable or a link" of all three."""
    code, report, _ = call(capsys, "run", "--json", "--no-anchor", "--no-tsa", "--lock", "lock.json", "--import", "cases-jsonl-v1:out.jsonl",
                           "--", sys.executable, "-c", script)
    verb = "" if said.startswith("cannot") else "is "
    assert (code, report["reason"], report["import_message"]) == (3, "import import_unreadable", f"out.jsonl: the export file {verb}{said}")


def test_a_repeat_says_why_its_runs_failed(locked, capsys):
    # The eval broke. That can be different in the next run, so all three ran.
    code, out, _ = run(capsys, "--repeat", "3", "--lock", "lock.json", "--import", "cases-jsonl-v1:nofile.jsonl", "--",
                       sys.executable, "-c", "raise SystemExit(4)")
    assert code == 4 and "Ran 3 times: 0 finished, 3 failed." in out
    assert "Runs 1, 2 and 3: import_unreadable. nofile.jsonl: the export file is missing" in out
    code, out, _ = run(capsys, "--repeat", "2", "--", sys.executable, "-c", "raise SystemExit(4 if '{seed}' == '2' else 0)")
    assert code == 4 and "Run 2: exit code 4." in out


OTHER_NAMES = "import json; print(chr(10).join(json.dumps({'case': f'new-{n}', 'pass': True}) for n in range(12)), file=open('results.jsonl', 'w'))"
NOT_LOCKED = ("import_no_rows. No row in this export names a locked case. It has new-0 and 11 more, and the lock has 0 and 11 more. Is it the right "
              "file? If it is, write a new lock for its names with: tallylock lock new")


STAYS = (" If only --import changes, the runs go on in this record. Its failed run stays there, and tallylock gate then needs "
         "--max-failed-runs 1.")


@pytest.mark.parametrize("path, script, said, way, stays", [
    # The wrong file, or the wrong lock: with the right file the same plan goes on.
    ("results.jsonl", OTHER_NAMES, NOT_LOCKED, "", STAYS),
    ("nofile.jsonl", "pass", "import_unreadable. nofile.jsonl: the export file is missing",
     " TallyLock looked for nofile.jsonl. Give --import the file that your command writes.", STAYS),
    # The file of the first run by hand is still there.
    ("results.jsonl", "pass", "import_unreadable. The command did not write results.jsonl during this run",
     " TallyLock looked for results.jsonl. Give --import the file that your command writes.", STAYS),
    ("results.jsonl", "print([{'case': 0}], file=open('results.jsonl', 'w'))", "import_malformed_json", None, ""),
    # Here the eval has to change, and that is a new plan.
    ("results.jsonl", "print('[{\"case\": 0, \"pass\": true}]', file=open('results.jsonl', 'w'))",
     "import_wrong_shape. This file is one JSON array. Write one JSON object a line instead", "", ""),
])
def test_a_repeat_stops_when_the_next_runs_would_fail_the_same_way(locked, capsys, path, script, said, way, stays):
    """All five runs were paid for, and run 1 already knew that no row names a locked case."""
    argv = ["--repeat", "5", "--lock", "lock.json", "--import", f"cases-jsonl-v1:{path}", "--", sys.executable, "-c", script]
    code, out, err = run(capsys, *argv)
    lines = out.splitlines()
    assert code == 3 and "Traceback" not in err
    if way is None:  # A broken line can be different next time.
        assert lines[0] == "Ran 5 times: 0 finished, 5 failed." and "not started" not in out + err
        return
    assert lines == ["Stopped after 1 of 5 runs: 0 finished, 1 failed.", f"Run 1: {said}",
                     f"The other 4 runs would most likely end the same way, so they were not started.{way}",
                     "This record now has 1 run.", "Exit code 3: the import failed.", *lines[5:-1],
                     f"Next: change that, then start the runs again.{stays}"] and "not started" not in err
    [plan] = ledger.list_plans(locked)
    assert [entry["outcome"] for entry in ledger.verify_ledger(locked, plan)["ledger"]] == ["failed"]
    # The next try: the same plan, and its report as JSON. The reason also goes to standard error, once.
    code, report, err = call(capsys, "run", "--json", "--no-anchor", "--no-tsa", *argv)
    assert (code, report["code"], report["seq"], len(report["repeat"])) == (3, 3, 2, 1)
    assert report["stopped"] == {"after": 1, "of": 5, "next": way.strip() or None, "failed_runs": 2 if stays else None}
    stays = stays.replace("Its failed run stays", "Its 2 failed runs stay").replace("-runs 1", "-runs 2")
    assert err.count("tallylock: note: Stopped after 1 of 5 runs. ") == 1 and "lasting" not in json.dumps(report)
    sentence = said.partition(". ")[2]
    assert f"{sentence}. The other 4 runs would most likely end the same way, so they were not started.{stays}{way}\n" in err


def test_a_plan_goes_on_after_a_stop_and_the_gate_counts_its_failed_run(locked, capsys):
    """The sentence after the stop is right: another --import is the same plan, and the gate blocks without the option it names."""
    argv = ["--repeat", "3", "--lock", "lock.json", "--import", "cases-jsonl-v1:{}", "--", sys.executable, "cases.py", "results.jsonl", "12"]
    for path, files in (("results.jsonl", 0), ("nofile.jsonl", 1), ("results.jsonl", 1)):
        if path == "nofile.jsonl":
            assert call(capsys, "export", "--json", ledger.list_plans(locked)[0], "--format", "receipt", "--out", "old.json")[0] == 0
            argv[2:2] = ["--config", "cases.py"]  # A second plan.
        code, out, _ = run(capsys, *[word.format(path) for word in argv])
        assert (code, len(ledger.list_plans(locked))) == (3 if path == "nofile.jsonl" else 0, files + 1)
        assert (STAYS in out) == (path == "nofile.jsonl")
    assert call(capsys, "export", "--json", call(capsys, "score", "--json")[1]["plan"]["plan_id"], "--format", "receipt", "--out", "new.json")[0] == 0
    gate = ["gate", "new.json", "--baseline", "old.json", "--no-require-timestamp", "--json"]
    code, report, _ = call(capsys, *gate)
    assert code == 3 and [item["code"] for item in report["reasons"] if item["severity"] == "block"] == ["too_many_failed_runs"]
    assert call(capsys, *gate, "--max-failed-runs", "1")[0] == 0
    # Once more, after 3 good runs: they are not counted.
    out = run(capsys, *[word.format("nofile.jsonl") for word in argv])[1]
    assert "Its 2 failed runs stay there, and tallylock gate then needs --max-failed-runs 2." in out


def test_a_file_of_other_cases_leaves_a_failed_run_too(locked, capsys):
    """The path named the results of another eval. With the right path the plan went on, and nobody had said that its failed run counts."""
    (locked/"both.py").write_text((locked/"cases.py").read_text() + OTHER_NAMES.replace("results.jsonl", "others.jsonl") + "\n")
    argv = ["--repeat", "3", "--lock", "lock.json", "--import", "cases-jsonl-v1:{}", "--", sys.executable, "both.py", "results.jsonl", "12"]
    code, out, _ = run(capsys, *[word.format("others.jsonl") for word in argv])
    assert code == 3 and "import_no_rows" in out and out.endswith(STAYS + "\n")
    assert run(capsys, *[word.format("results.jsonl") for word in argv])[0] == 0
    [plan] = ledger.list_plans(locked)
    assert [entry["outcome"] for entry in ledger.verify_ledger(locked, plan)["ledger"]] == ["failed", *["completed"] * 3]


def test_another_file_of_the_tool_is_the_same_plan(repo, capsys):
    """DeepEval writes two files, and the wrong one of them was named."""
    (repo/"rule.json").write_text(json.dumps({"conditions": [{"name": "exact", "source": "any", "test": ">=", "value": "1"}]}))
    assert call(capsys, "lock", "new", "--json", "--profile", "deepeval-test-run-v1", "--cases-from", str(IMPORTS/"deepeval/test_run_llm.json"),
                "--name", "n", "--pass-rule", "rule.json", "--out", "lock.json")[0] == 0
    copies = f"open('out.json', 'wb').write(open({str(IMPORTS/'deepeval/latest_test_run.json')!r}, 'rb').read())"
    code, out, _ = run(capsys, "--repeat", "2", "--lock", "lock.json", "--import", "deepeval-test-run-v1:out.json", "--", sys.executable, "-c", copies)
    assert code == 3 and "this is .deepeval/.latest_test_run.json, a wrapper." in out.lower() and out.endswith(f"start the runs again.{STAYS}\n")


def test_a_repeat_can_stop_later_and_names_the_runs_of_this_command(locked, capsys):
    """Run 1 imports. From run 2 on the eval adds to its old file, so each case is in it twice."""
    adds = "import json; print(chr(10).join(json.dumps({'case': n, 'pass': True}) for n in range(12)), file=open('adds.jsonl', 'a'))"
    argv = ["--lock", "lock.json", "--import", "cases-jsonl-v1:adds.jsonl", "--", sys.executable, "-c", adds]
    code, out, _ = run(capsys, "--repeat", "4", *argv)
    lines = out.splitlines()
    assert code == 3 and lines[0] == "Stopped after 2 of 4 runs: 1 finished, 1 failed."
    assert lines[1].startswith("Run 2: import_duplicate_case. Two rows share a case ID") and "Write a new file for each run" in lines[1]
    assert lines[2] == "The other 2 runs would most likely end the same way, so they were not started."
    assert lines[3] == "This record now has 2 runs."
    code, out, _ = run(capsys, "--repeat", "2", *argv)
    assert out.splitlines()[0:2] == ["Stopped after 1 of 2 runs: 0 finished, 1 failed.", lines[1].replace("Run 2", "Run 3")]
    assert "The other run would most likely end the same way, so it was not started." in out


def test_a_run_that_went_well_shows_that_the_path_and_the_names_are_right(locked, capsys):
    """Run 2 leaves no file, run 3 writes other names, and run 4 is as good as run 1."""
    script = (f"import sys\nseed, sys.argv[1:] = sys.argv[1], ['results.jsonl', '12']\nif seed == '3':\n    exec({OTHER_NAMES!r})\n"
              f"elif seed != '2':\n    exec({CASES!r})")
    code, out, _ = run(capsys, "--repeat", "4", "--lock", "lock.json", "--import", "cases-jsonl-v1:results.jsonl", "--", sys.executable,
                       "-c", script, "{seed}")
    assert code == 3 and out.startswith("Ran 4 times: 2 finished, 2 failed.\nRun 2: import_unreadable. ") and "\nRun 3: import_no_rows. " in out


def test_the_last_run_has_nothing_to_stop(locked, capsys):
    options = ["--lock", "lock.json", "--import", "cases-jsonl-v1:results.jsonl", "--"]
    code, out, _ = run(capsys, *options, sys.executable, "-c", OTHER_NAMES)
    assert code == 3 and "Import failed: " + NOT_LOCKED in out and "Stopped" not in out and "not started" not in out
    fails_last = f"import sys\nif sys.argv[1] == '2':\n    exec({OTHER_NAMES!r})\nelse:\n    sys.argv = ['x', 'results.jsonl', '12']; exec({CASES!r})"
    code, out, _ = run(capsys, "--repeat", "2", *options, sys.executable, "-c", fails_last, "{seed}")
    assert code == 3 and "Ran 2 times: 1 finished, 1 failed." in out and "not started" not in out


@pytest.mark.parametrize("code", [1, 3, 124])
def test_a_command_that_failed_is_never_a_reason_to_stop(locked, capsys, code):
    """It names no locked case either, but it says itself that it broke or ran out of time."""
    ended, out, _ = run(capsys, "--repeat", "3", "--lock", "lock.json", "--import", "cases-jsonl-v1:results.jsonl", "--",
                        sys.executable, "-c", f"{OTHER_NAMES}; raise SystemExit({code})")
    assert ended == code and "Ran 3 times: 0 finished, 3 failed." in out and "not started" not in out


IMPORTS = Path(__file__).parent/"fixtures"/"imports"


@pytest.mark.parametrize("profile, fixture, code, path, cases, stops", [
    # promptfoo ends with 100 when a test failed. Its file is written by then.
    ("promptfoo-results-v1", "promptfoo/one-run-1.json", 100, "other.json", ["arith-1"], True),
    ("promptfoo-results-v1", "promptfoo/one-run-1.json", 100, "out.json", ["else"], True),
    ("promptfoo-results-v1", "promptfoo/one-run-1.json", 1, "other.json", ["arith-1"], False),
    ("promptfoo-results-v1", "promptfoo/one-run-1.json", 1, "out.json", ["else"], False),
    # pytest ends with 1 when a test failed, and so does Python when it crashed. Only the new file tells them apart.
    ("deepeval-test-run-v1", "deepeval/test_run_llm.json", 1, "out.json", ["else"], True),
    ("deepeval-test-run-v1", "deepeval/test_run_llm.json", 1, "other.json", ["arith-1"], False),
    ("deepeval-test-run-v1", "deepeval/test_run_llm.json", 1, "old.json", ["arith-1"], False),
    ("promptfoo-results-v1", "promptfoo/one-run-1.json", 100, "old.json", ["arith-1"], True),
    ("deepeval-test-run-v1", "deepeval/test_run_llm.json", 0, "other.json", ["arith-1"], True),
    ("deepeval-test-run-v1", "deepeval/test_run_llm.json", 2, "out.json", ["else"], False),
    ("inspect-log-v1", "inspect/run-1.json", 1, "out.json", ["else"], False),
])
def test_a_tool_that_ends_with_a_code_for_a_failed_test_came_to_its_end(repo, capsys, profile, fixture, code, path, cases, stops):
    (repo/"rule.json").write_text(json.dumps({"conditions": [{"name": "exact", "source": "any", "test": ">=", "value": "1"}]}))
    (repo/"cases.json").write_text(json.dumps(cases))
    assert call(capsys, "lock", "new", "--json", "--profile", profile, "--cases", "cases.json", "--name", "n", "--pass-rule", "rule.json",
                "--out", "lock.json")[0] == 0
    (repo/"old.json").write_bytes((IMPORTS/fixture).read_bytes())  # Of an earlier run by hand.
    copies = f"open('out.json', 'wb').write(open({str(IMPORTS/fixture)!r}, 'rb').read()); raise SystemExit({code})"
    ended, out, _ = run(capsys, "--repeat", "2", "--lock", "lock.json", "--import", f"{profile}:{path}", "--", sys.executable, "-c", copies)
    assert ended == (code or 3) and ("not started" in out) is stops, out


@pytest.mark.parametrize("profile, fixture, code, said", [
    ("promptfoo-results-v1", "promptfoo/one-run-1.json", 100, "Exit code 100, from your command: promptfoo ends with it when not every test "
     "passed. To end with 0, put PROMPTFOO_FAILED_TEST_EXIT_CODE=0 in front of tallylock."),
    ("deepeval-test-run-v1", "deepeval/test_run_llm.json", 1, "Exit code 1, from your command: pytest and deepeval test run end with it when a "
     "test failed."),
    ("promptfoo-results-v1", "promptfoo/one-run-1.json", 1, "Exit code 1, from your command."),
    ("inspect-log-v1", "inspect/run-1.json", 1, "Exit code 1, from your command.")])
def test_a_finished_run_says_why_its_command_ended_with_a_code(repo, capsys, profile, fixture, code, said):
    (repo/"rule.json").write_text(json.dumps({"conditions": [{"name": "exact", "source": "any", "test": ">=", "value": "1"}]}))
    assert call(capsys, "lock", "new", "--json", "--profile", profile, "--cases-from", str(IMPORTS/fixture), "--name", "n", "--pass-rule",
                "rule.json", "--out", "lock.json")[0] == 0
    copies = f"open('out.json', 'wb').write(open({str(IMPORTS/fixture)!r}, 'rb').read()); raise SystemExit({code})"
    ended, out, _ = run(capsys, "--lock", "lock.json", "--import", f"{profile}:out.json", "--", sys.executable, "-c", copies)
    assert ended == code and out.startswith("Run 1 of this record finished.\n") and said in out.splitlines()


def test_the_place_that_was_looked_at_is_named_as_the_user_sees_it(locked, capsys, monkeypatch):
    monkeypatch.chdir(locked/"evals")
    options = ["--repeat", "2", "--lock", "../lock.json", "--import"]
    _, out, _ = run(capsys, *options, "cases-jsonl-v1:results.jsonl", "--", sys.executable, "cases.py", "results.jsonl", "12")
    assert "started. TallyLock looked for results.jsonl. Give --import the file that your command writes." in out
    _, out, _ = run(capsys, *options, "cases-jsonl-v1:../nofile.jsonl", "--", sys.executable, "cases.py", "results.jsonl", "12")
    assert "started. TallyLock looked for ../nofile.jsonl. Give" in out


COMMENT = ("tallylock: warning: your command has a # and more words behind it. If that is a comment, your shell passed it on. zsh does that in a "
           "terminal. Press Ctrl-C, and give the command again without it.\n")


@pytest.mark.parametrize("words, warns", [
    (["#", "records", "every", "attempt"], True), (["#"], False), (["#1", "x"], False), (["a # b"], False), ([], False)])
def test_a_comment_behind_the_command_is_named_before_it_runs(repo, capsys, monkeypatch, words, warns):
    """`tallylock run -- python eval.py   # records every attempt`, pasted on a Mac: the eval gets five more words."""
    said = []
    monkeypatch.setattr(cli, "_warn", lambda text: said.append((bool(list(repo.glob(".tallylock/plans/*"))), text)) if text else None)
    code, report, _ = call(capsys, "run", "--json", "--no-anchor", "--no-tsa", "--", sys.executable, "evals/mine.py", *words)
    assert code == 0 and report["score"] is not None
    assert [(ran, text) for ran, text in said if "comment" in text] == ([(False, COMMENT)] if warns else [])


def test_a_comment_in_place_of_a_command_is_no_program(repo, capsys):
    code, _, err = call(capsys, "run", "--json", "--repeat", "5", "#", "five", "runs")
    assert code == 5 and err == "tallylock: error: cannot start the command: there is no program named '#'.\n"


def test_the_list_of_plans_ends_with_the_comparison_that_names_cases(locked, capsys):
    """With a lock, compare without --claims says only which average is higher."""
    options = ["--repeat", "2", "--lock", "lock.json", "--import", "cases-jsonl-v1:results.jsonl", "--", sys.executable, "cases.py", "results.jsonl"]
    for count in ("12", "11"):
        commit(count)
        assert run(capsys, *options, count)[0] == 0
    code, out, _ = human(capsys, "score", "--all")
    said, = [line for line in out.splitlines() if line.startswith("To compare two of them, the older one first: ")]
    assert code == 0 and re.search(r": tallylock compare [0-9a-f]{8} [0-9a-f]{8} --claims$", said)
    code, out, _ = human(capsys, *said.partition(": tallylock ")[2].split())
    assert "Pass rate: " in out
    # A new lock with one case more has all the old ones. With one case less, nothing can be compared with it, so two others are offered.
    for cases in ("13", "5"):
        subprocess.run([sys.executable, "cases.py", "results.jsonl", cases], check=True)
        assert call(capsys, "lock", "new", "--json", "--profile", "cases-jsonl-v1", "--cases-from", "results.jsonl", "--name", "demo", "--out",
                    f"lock-{cases}.json")[0] == 0
        assert run(capsys, *("--repeat", "2", "--lock", f"lock-{cases}.json", *options[4:]), cases)[0] == 0
        assert human(capsys, "score", "--all")[1].endswith("before first: tallylock compare BEFORE NOW --claims\n")
    # Neither can a record with a score only, but two of them can, without --claims.
    assert run(capsys, "--repeat", "2", "--", sys.executable, "evals/mine.py")[0] == 0
    assert human(capsys, "score", "--all")[1].endswith("before first: tallylock compare BEFORE NOW --claims\n")
    assert run(capsys, "--repeat", "2", "--new-record", "--", sys.executable, "evals/mine.py")[0] == 0
    assert human(capsys, "score", "--all")[1].endswith("before first: tallylock compare BEFORE NOW\n")


def test_a_failed_command_gets_no_advice_about_scores(repo, capsys):
    code, out, _ = run(capsys, "--", sys.executable, "-c", "import nothere")
    assert code == 1 and "Run 1 of this record failed (exit code 1)" in out and "Score" not in out


def test_cases_that_the_lock_does_not_know_are_named(locked, capsys):
    options = ["--lock", "lock.json", "--import", "cases-jsonl-v1:results.jsonl", "--"]
    said = "2 cases in the results are not in the lock, so they do not count: 12, 13."
    for repeat in ("1", "2"):
        code, _, err = run(capsys, "--repeat", repeat, *options, sys.executable, "cases.py", "results.jsonl", "14")
        assert code == 0 and err.count(said) == 1 and "tallylock lock new" in err
    code, _, err = run(capsys, *options, sys.executable, "cases.py", "results.jsonl", "12")
    assert code == 0 and "not in the lock" not in err


LEAVES_CASES_OUT = """
import json, sys
name, seed, out = sys.argv[1], sys.argv[2], json.loads(sys.argv[3])
with open(name, "w") as file:
    for n in range(12):
        if seed not in out.get(str(n), ""):
            file.write(json.dumps({"case": n, "pass": True}) + chr(10))
"""
TAKEN_OUT = "Did you take {} out of the eval? Then write a new lock with tallylock lock new."


@pytest.mark.parametrize("repeat, out, said", [
    ("1", {"3": "1"}, ["1 case of the lock has no result in run 1, so it counts as failed: 3. " + TAKEN_OUT.format("it")]),
    ("3", {"3": "123"}, ["Run 1 gave no result for 1 case of the lock (3). It counts as failed.",
                         "1 case of the lock has no result in any of the 3 runs, so it counts as failed: 3. " + TAKEN_OUT.format("it")]),
    ("3", {"3": "2"}, ["1 case of the lock has no result in 1 of the 3 runs, so it counts as failed there: 3."]),
    ("3", {"3": "13", "10": "2", "5": "123"}, [
        "Run 1 gave no result for 2 cases of the lock (3, 5). They count as failed.",
        "1 case of the lock has no result in any of the 3 runs, so it counts as failed: 5. " + TAKEN_OUT.format("it"),
        "2 cases of the lock have no result in some of the 3 runs, so they count as failed there: 10 (1 run), 3 (2 runs)."]),
    ("2", {str(n): "12" for n in range(7)}, ["Run 1 gave no result for 7 cases of the lock (0, 1, 2 and 4 more). They count as failed.",
                                             "7 cases of the lock have no result in any of the 2 runs, so they count as failed: "
                                             "0, 1, 2, 3, 4 and 2 more. " + TAKEN_OUT.format("them")]),
    ("2", {}, []),
])
def test_cases_of_the_lock_without_a_result_are_named(locked, capsys, repeat, out, said):
    """Such a case counts as failed. A case that was taken out of the eval looked like one that broke, and nothing said why."""
    code, _, err = run(capsys, "--repeat", repeat, "--lock", "lock.json", "--import", "cases-jsonl-v1:results.jsonl", "--",
                       sys.executable, "-c", LEAVES_CASES_OUT, "results.jsonl", "{seed}", json.dumps(out))
    assert code == 0
    assert [line for line in err.splitlines() if "no result" in line] == [f"tallylock: warning: {text}" for text in said]


def test_only_runs_with_results_say_which_cases_are_missing(locked, capsys):
    options = ["--lock", "lock.json", "--import", "cases-jsonl-v1:out-{seed}.jsonl", "--", sys.executable, "-c"]
    script = f"import sys\nif sys.argv[2] != '2':\n    exec({LEAVES_CASES_OUT!r})"
    code, _, err = run(capsys, "--repeat", "3", *options, script, "out-{seed}.jsonl", "{seed}", '{"3": "123"}')
    assert code == 3 and "no result in any of the 2 completed runs, so it counts as failed: 3. Did you" in err
    code, _, err = run(capsys, "--repeat", "2", *options, script, "out-{seed}.jsonl", "{seed}", '{"3": "13"}')
    assert code == 3 and "1 case of the lock has no result in run 1, so it counts as failed: 3. Did you" in err
    # Without any result there is nothing to say about a single case.
    code, _, err = run(capsys, *options, "pass", "x")
    assert code == 3 and "no result" not in err


def test_an_import_names_the_cases_without_a_result_too(locked, capsys):
    subprocess.run([sys.executable, "-c", LEAVES_CASES_OUT, "results.jsonl", "1", '{"3": "1", "7": "1"}'], check=True)
    code = cli.main(["import", "cases-jsonl-v1", "results.jsonl", "--lock", "lock.json", "--no-anchor", "--no-tsa", "--human"])
    assert code == 0
    said = "2 cases of the lock have no result in run 1, so they count as failed: 3, 7. " + TAKEN_OUT.format("them")
    assert said in capsys.readouterr().err


def test_from_a_folder_inside_the_repository(repo, capsys, monkeypatch):
    monkeypatch.chdir(repo/"evals")
    code, out, _ = run(capsys, "--", sys.executable, "mine.py")
    assert code == 2 and "mine.py is in evals, but TallyLock starts your command in the top folder of the repository" in out
    assert "evals/mine.py" in out and "sh -c 'cd evals && YOUR COMMAND'" in out
    assert not (repo/".tallylock").exists()  # Nothing was recorded.
    code, out, err = run(capsys, "--", sys.executable, "evals/mine.py")
    assert code == 0 and "your command starts in the top folder of the repository, not in evals" in err
    monkeypatch.chdir(repo)
    code, out, err = run(capsys, "--", sys.executable, "evals/mine.py")
    assert code == 0 and "top folder" not in out + err


def test_from_a_folder_inside_only_a_script_that_is_not_found_stops_the_run(repo, capsys, monkeypatch):
    """Commands that worked before still do: values of options, long arguments and files that exist in the top folder too."""
    (repo/"evals"/"notes.txt").write_text("x")
    (repo/"evals"/"closed").mkdir(mode=0)
    monkeypatch.chdir(repo/"evals")
    for argv in ([sys.executable, "evals/mine.py", "notes.txt"], [sys.executable, "-c", "print('tallylock: score=0.5')" + "#" * 300],
                 [sys.executable, "-c", "print('tallylock: score=0.5')", "--note", "notes.txt"],
                 [sys.executable, "evals/mine.py", "closed/x"], [sys.executable, "evals/mine.py", "a\nb"]):
        code, out, err = run(capsys, "--", *argv)
        assert code == 0, (argv, out)
        assert ("notes.txt is only in evals" in err) == ("notes.txt" in argv)
    for argv in (["env", "python3", "mine.py"], [sys.executable, "-u", "mine.py"]):
        assert run(capsys, "--", *argv)[0] == 2
    # A word without an ending is a name such as a make target, not a file. A program that is only here is one.
    (repo/"evals"/"eval").write_text("x")
    code, _, err = run(capsys, "--", "echo", "eval")
    assert code == 0 and "eval is only in evals" in err
    (repo/"evals"/"only.sh").write_text("#!/bin/sh\n")
    (repo/"evals"/"only.sh").chmod(0o755)
    code, out, _ = run(capsys, "--", "./only.sh", "--fast")
    assert code == 2 and "./only.sh is in evals" in out and "Write evals/only.sh" in out
    (repo/"my evals").mkdir()
    (repo/"my evals"/"other.py").write_text("")
    monkeypatch.chdir(repo/"my evals")
    code, out, _ = run(capsys, "--", sys.executable, "other.py")
    assert code == 2 and "sh -c 'cd \"my evals\" && YOUR COMMAND'" in out


def test_from_a_folder_inside_the_place_of_the_results_file_is_named(locked, capsys, monkeypatch):
    monkeypatch.chdir(locked/"evals")
    code, _, err = run(capsys, "--lock", "../lock.json", "--import", "cases-jsonl-v1:../results.jsonl", "--", sys.executable,
                       "cases.py", "results.jsonl", "12")
    assert code == 0 and "The results are looked for at results.jsonl there." in err
    code, _, err = run(capsys, "--lock", "../lock.json", "--import", "cases-jsonl-v1:results.jsonl", "--", sys.executable,
                       "cases.py", "results.jsonl", "12")
    assert code == 3 and "The results are looked for at evals/results.jsonl there." in err


def test_a_lock_is_not_overwritten_without_replace_and_the_message_says_what_to_do(locked, capsys):
    before = (locked/"lock.json").read_bytes()
    code = cli.main(["lock", "new", "--human", "--profile", "cases-jsonl-v1", "--cases-from", "results.jsonl", "--name", "n",
                     "--out", "lock.json"])
    out = capsys.readouterr().out
    assert code == 2 and "lock.json exists already. To write over it, add --replace" in out and "another name" in out
    assert (locked/"lock.json").read_bytes() == before


@pytest.mark.parametrize("rows, said", [
    ("", "the file is empty: the eval wrote no line"),
    (json.dumps({"case": "ok", "pass": True}) + "\n" + json.dumps({"case": "x" * 129, "pass": True}), "row 2: the case ID is longer than 128 bytes"),
    (json.dumps({"case": "What is 1+1?\nThink.", "pass": True}), "row 1: the case ID has a line break or another character that does not print"),
    (json.dumps({"case": " a", "pass": True}), "row 1: the case ID starts or ends with a space"),
    (json.dumps({"case": "", "pass": True}), "row 1: the case ID is empty"),
    # The number that an editor shows: blank lines and the line that names the run count too.
    ('{"case": "ok", "pass": true}\n{"case": "b", "pass": tru}\n{"case":\n', "line 2 is not valid JSON"),
    ('{"run": "one"}\n\n{"case": "ok", "pass": true}\n{"case": "b"', "line 4 is not valid JSON"),
    ('\n{"run": "one"}\n{"case": "b"', "line 3 is not valid JSON"),
    ('\n\n{"case": "b"', "line 3 is not valid JSON"),
    ('{"case": "ok", "pass": true}\n{"case": "b", "pass": true, "pass": false}\n', "line 2 is not strict JSON: duplicate JSON key: 'pass'"),
    ('{"run": "one"}\n[\n  {"case": "ok", "pass": true},\n  {"case": "b", "pass": tru}\n]\n', "line 4 is not valid JSON"),
])
def test_a_results_file_that_does_not_fit_says_why(locked, capsys, rows, said):
    (locked/"bad.jsonl").write_text(rows)
    for argv, words in ((["lock", "new", "--human", "--profile", "cases-jsonl-v1", "--cases-from", "bad.jsonl", "--name", "n", "--out",
                          "l2.json"], said),
                        (["import", "--human", "cases-jsonl-v1", "bad.jsonl", "--lock", "lock.json", "--check"],
                         said if said.startswith("row") else f"{said[0].upper()}{said[1:]}")):
        assert cli.main(argv) == 2
        assert words in capsys.readouterr().out


def test_an_eval_that_writes_an_empty_file(locked, capsys):
    code, out, _ = run(capsys, "--lock", "lock.json", "--import", "cases-jsonl-v1:results.jsonl", "--", sys.executable, "cases.py",
                       "results.jsonl", "0")
    assert code == 3 and "Import failed: import_malformed_json. The file is empty: the eval wrote no line" in out


def test_an_eval_that_writes_a_broken_line(locked, capsys):
    """The code is what the runs always recorded; the line stands behind it."""
    code, out, _ = run(capsys, "--lock", "lock.json", "--import", "cases-jsonl-v1:results.jsonl", "--", sys.executable, "-c",
                       "print('{\"case\": 1, \"pass\": true}\\n{\"case\": 2, \"pass\": tru}', file=open('results.jsonl', 'w'))")
    assert code == 3 and "Import failed: import_malformed_json. Line 2 is not valid JSON\n" in out


WRITES_ONE = "tallylock export PLAN_ID --format receipt writes one."
NO_RECEIPT = {"lock.json": json.dumps({"format": "tallylock.lock.v1", "profile": "cases-jsonl-v1"}),
              "report.json": json.dumps({"format": "tallylock.release-gate.v2", "plan_id": "0" * 64, "compare": None}),
              "results.jsonl": '{"case": 1, "pass": true}\n{"case": 2, "pass": true}\n',
              "page.html": "<!DOCTYPE html><html>Not Found</html>", "list.json": "[]", "number.json": "5", "empty.json": ""}


@pytest.mark.parametrize("name", NO_RECEIPT)
def test_a_file_that_is_no_receipt_file_is_called_that(tmp_path, monkeypatch, capsys, name):
    """It said that "its integrity, proofs, claim or import row failed the check", as if somebody had changed something."""
    monkeypatch.chdir(tmp_path)
    good = str(VECTORS/"compare-noise"/"worse"/"baseline.tallylock.json")
    (tmp_path/name).write_text(NO_RECEIPT[name])
    code, out, _ = human(capsys, "verify", name)
    assert code == 2 and out.splitlines()[0] == f"This is not a receipt file (malformed). {WRITES_ONE}"
    for rule in ("noise", "exact"):
        code, report, _ = call(capsys, "gate", good, "--baseline", name, "--rule", rule, "--no-require-timestamp", "--json")
        [reason] = report["reasons"]
        assert (code, reason["code"], reason["severity"]) == (3, "baseline_not_valid", "block")
        assert reason["detail"] == f"The baseline is not a receipt file, so nothing was compared with it. {WRITES_ONE}"
        code, report, _ = call(capsys, "gate", name, "--baseline", good, "--rule", rule, "--no-require-timestamp", "--json")
        [reason] = report["reasons"]
        assert (code, reason["code"], reason["severity"]) == (3, "candidate_not_valid", "block")
        assert reason["detail"] == f"The candidate is not a receipt file, so nothing was compared. {WRITES_ONE}"
        for sides, who in (((name, good), "the baseline is not a receipt file"), ((good, name), "the candidate is not a receipt file"),
                           ((name, name), "the baseline and the candidate are not receipt files")):
            code, out, _ = human(capsys, "compare", *sides, "--claims", "--rule", rule)
            assert code == 3 and f"Not comparable: {who}. {WRITES_ONE}\n" in out
    code, out, _ = human(capsys, "gate", good, "--baseline", name, "--no-require-timestamp")
    assert "\nBaseline: a file that was given to this check; file SHA-256 " in out and "a receipt file that was given" not in out
    report = call(capsys, "gate", good, "--baseline", name, "--no-require-timestamp", "--json")[1]
    assert "The baseline is not a receipt file, so this check blocked and compared nothing with it." in report["trust"]


@pytest.mark.parametrize("change", [
    lambda data: data[:900], lambda data: data.replace(b"tallylock.receipt-file.v1", b"tallylock.receipt-file.v2", 1),
    lambda data: data.replace(b"tallylock.receipt-file.v1", b"other", 1), lambda data: data.replace(b'"heads":', b'"head":', 1),
    lambda data: b"\xef\xbb\xbf" + data, lambda data: b"[" + data + b"]"])
def test_a_damaged_receipt_file_keeps_the_words_about_integrity(tmp_path, monkeypatch, capsys, change):
    monkeypatch.chdir(tmp_path)
    good = VECTORS/"compare-noise"/"worse"/"baseline.tallylock.json"
    (tmp_path/"bad.json").write_bytes(change(good.read_bytes()))
    code, out, _ = human(capsys, "verify", "bad.json")
    said = ("This file is damaged, or a later version of TallyLock made it: a format name in it is not one that this version knows "
            "(malformed at format)." if b"receipt-file.v1" not in change(good.read_bytes()) else
            "This file is damaged or not complete: it is not in the form of a receipt file (malformed")
    assert code == 2 and out.startswith(said)
    code, report, _ = call(capsys, "gate", str(good), "--baseline", "bad.json", "--no-require-timestamp", "--json")
    assert report["reasons"][0]["detail"].startswith("The baseline receipt file is not valid: its integrity, ")
    code, out, _ = human(capsys, "compare", str(good), "bad.json", "--claims")
    assert code == 3 and "Not comparable: a receipt file is broken, or its import rows are inconsistent.\n" in out


def test_a_file_over_the_size_limit_is_not_judged():
    good = (VECTORS/"compare-noise"/"worse"/"baseline.tallylock.json").read_bytes()
    report = gate.evaluate(good, gate.Options(require_timestamp=False), baseline=b" " * (16 * 1024 * 1024 + 1))
    assert [item["code"] for item in report["reasons"]] == ["baseline_unsupported"]
    assert not any("is not a receipt file" in line for line in report["trust"])
    assert gate._detail("anchor_baseline_not_valid", {"foreign": True}) == (
        f"The anchor is not a receipt file, so nothing was compared with it. {WRITES_ONE}")


def test_score_takes_a_plan_the_way_compare_does(repo, capsys):
    """"There is an argument too many" was the answer to: tallylock score 1a2b3c4d"""
    old, new = (call(capsys, "run", "--json", "--no-anchor", "--no-tsa", "--", sys.executable, "-c", f"print('tallylock: score={score}')")[1]["plan_id"]
                for score in ("0.25", "0.75"))
    for given in ([old[:8]], [old], ["--plan", old[:8]]):
        code, report, _ = call(capsys, "score", *given, "--json")
        assert (code, report["plan"]["plan_id"]) == (0, old)
    code, report, _ = call(capsys, "score", "--json")
    assert (code, report["plan"]["plan_id"]) == (0, new)
    for given in ("0" * 8, "deadbeef"):
        code, out, _ = human(capsys, "score", given)
        assert code == 3 and f"No record here has the ID or the commit '{given}'. To list them: tallylock score --all" in out
    code, out, _ = human(capsys, "score", old[:8], "--plan", new[:8])
    assert code == 2 and "Give the plan once, as in: tallylock score PLAN_ID" in out
    code, out, _ = human(capsys, "score", old[:8], "--all")
    assert code == 2 and "--all lists every plan, so it goes without a plan ID and without --online" in out


def test_a_command_that_failed_says_why_on_standard_error_too(repo, capsys):
    """In a pipe the report is one line of JSON, and the reason stood deep inside it."""
    for options in ([], ["--json"]):
        code, report, err = call(capsys, "score", "deadbeef", *options)
        assert (code, report["code"]) == (3, 3)
        assert err == "tallylock: error: No record here has the ID or the commit 'deadbeef'. To list them: tallylock score --all\n"
    code, report, err = call(capsys, "verify", "nothing.json")
    assert code != 0 and err == f"tallylock: error: {report['errors'][0]['message']}\n"
    # On a terminal it stands in the text already.
    code, out, err = human(capsys, "score", "deadbeef")
    assert code == 3 and "No record here has the ID or the commit 'deadbeef'" in out and err == ""
    assert call(capsys, "run", "--no-anchor", "--no-tsa", "--", sys.executable, "-c", "print('tallylock: score=1')")[2] == "tallylock: score=1\n"
    assert call(capsys, "score")[2] == ""
    # An answer is no failure, also when it is not the one that people hope for.
    worse = VECTORS/"compare-noise"/"worse"
    code, report, err = call(capsys, "gate", str(worse/"candidate.tallylock.json"), "--baseline", str(worse/"baseline.tallylock.json"),
                             "--no-require-timestamp")
    assert (code, report["verdict"], err) == (3, "blocked", "")
    code, report, err = call(capsys, "run", "--no-anchor", "--no-tsa", "--", sys.executable, "-c", "raise SystemExit(1)")
    assert (code, report["outcome"], err) == (1, "failed", "")
    (repo/"other.json").write_text("{}")
    code, report, err = call(capsys, "verify", "other.json")
    assert (code, report["reason"], err) == (2, "malformed", "")
    [note] = [text for text in capabilities()["notes"] if "stderr" in text]
    assert note == ("With JSON output, a report that has errors also writes the first one to stderr, as one line of plain text. A failed "
                    "run, a receipt that does not pass and a blocked gate are answers, and write no such line.")


@pytest.mark.parametrize("errors, line", [
    ([], ""), ([("input", "One")], "tallylock: error: One\n"), ([("input", "One"), ("input", "Two")], "tallylock: error: One (and 1 more)\n"),
    ([("input", "Two\n::error::lines ##[group]")], "tallylock: error: Two ::error::lines ##\\x5bgroup]\n"),
    # Whoever stops a command knows why.
    ([("interrupt", "Command interrupted")], "tallylock: Command interrupted\n")])
def test_that_line_is_one_line(capsys, errors, line):
    report = {"code": 2, "errors": [{"stage": stage, "code": 2, "message": message} for stage, message in errors]}
    assert cli._emit(report) == 2 and capsys.readouterr().err == line


def test_a_command_in_quotes_and_a_script_that_may_not_run(repo, capsys):
    code, out, _ = run(capsys, "--", "python eval.py --seed 1")
    assert code == 5 and "Write the command without quotes around all of it" in out
    (repo/"go.sh").write_text("#!/bin/sh\n")
    code, out, _ = run(capsys, "--", "./go.sh")
    assert code == 5 and "./go.sh may not be run (permission denied)" in out and "chmod +x" in out
    assert not (repo/".tallylock").exists()
    (repo/"plain").write_text("echo hi\n")
    (repo/"plain").chmod(0o755)
    code, out, _ = run(capsys, "--", "./plain")
    assert code == 5 and "./plain does not say which program reads it" in out


@pytest.mark.parametrize("line, said", [
    ("score=0.5", "0.5"), ("score=1.0", "1.0"), ("score=0", "0"), ("score=0.0", "0.0"), ("score=84.25", "84.25"), ("score=37", "37"),
    ("score=5/7", "5/7"), ("score=0.8333333333333334", "0.833333"), ("score=1.25e-7", "0.000000125"),
    ("score=0.00000012345678", "0.0000001235"), ("score=123456789.125", "123456789.125")])
def test_a_score_is_shown_the_way_it_was_printed(repo, capsys, line, said):
    """833333333333333/1000000000000000 is right, and nobody reads it."""
    code, out, _ = run(capsys, "--", sys.executable, "-c", f"print('tallylock: {line}')")
    assert code == 0 and f"\nScore: {said}.\n" in out


def test_a_score_from_cases_is_shown_as_cases(locked, capsys):
    code, out, _ = run(capsys, "--lock", "lock.json", "--import", "cases-jsonl-v1:results.jsonl", "--", sys.executable, "cases.py",
                       "results.jsonl", "12")
    assert code == 0 and "\nScore: 11/12.\n" in out
    assert call(capsys, "lock", "new", "--json", "--profile", "cases-jsonl-v1", "--cases-from", "ten.jsonl", "--name", "n", "--out",
                "ten.json")[0] == 5
    (locked/"ten.jsonl").write_text("".join((locked/"results.jsonl").read_text().splitlines(True)[:10]))
    assert call(capsys, "lock", "new", "--json", "--profile", "cases-jsonl-v1", "--cases-from", "ten.jsonl", "--name", "n", "--out",
                "ten.json")[0] == 0
    code, out, _ = run(capsys, "--lock", "ten.json", "--import", "cases-jsonl-v1:results.jsonl", "--", sys.executable, "cases.py",
                       "results.jsonl", "10")
    assert code == 0 and "\nScore: 9/10.\n" in out


def test_a_wrong_file_name_is_named(repo, capsys, monkeypatch):
    def person(*argv):
        code = cli.main([*argv, "--human"])
        return code, capsys.readouterr().out
    (repo/"old.json").write_text("{}")
    (repo/"link.json").symlink_to(repo/"old.json")
    for name in ("new.json", "../new.json", "/no-such-folder/new.json"):  # The shorter way to write it, not ../../../no-such-folder.
        assert person("verify", name) == (5, f"There is no file {name}.\n")
        assert f"there is no file {name}\n" in person("gate", name, "--baseline", "old.json")[1]
    for argv in (["gate", "old.json", "--baseline", "evals/new.json"], ["share", "evals/new.json"]):
        code, out = person(*argv)
        assert code == 5 and "Detail: there is no file evals/new.json\n" in out
    assert "there is no file evals/new.json\n" in person("compare", "--claims", "evals/new.json", "old.json")[1]
    assert "there is no file new.json\n" in person("compare", "--claims", "old.json", "new.json")[1]
    for argv in (["gate", "link.json", "--baseline", "old.json"], ["compare", "--claims", "link.json", "old.json"]):
        assert "link.json is a link. Give the file itself\n" in person(*argv)[1]
    (repo/"folder").symlink_to(repo/"evals")
    for name in ("link.json", "folder"):
        assert person("verify", name) == (2, f"{name} is a link. Give the file or folder itself.\n")
    code, out = person("verify", "evals")
    assert code == 2 and out == ("The folder evals holds no receipt: there is no manifest.json in it. To check a receipt file, give the "
                                 "file itself.\n")
    # A program gets the same report as before.
    assert cli.main(["verify", "new.json", "--json"]) == 5
    assert json.loads(capsys.readouterr().out)["format"] == "prove.verification.v1"
    assert run(capsys, "--", sys.executable, "-c", "print('tallylock: score=0.5')")[0] == 0
    plan = call(capsys, "score", "--json")[1]["plan"]["plan_id"]
    code, out = person("export", plan, "--format", "receipt", "--out", "nodir/new.json")
    assert code == 5 and "cannot open the folder" in out and "nodir: No such file or directory" in out


def test_a_wrong_folder_does_not_pass_as_an_empty_registry(repo, capsys):
    """A check in CI that finds nothing to check must not be green."""
    for argv in (["registry", "verify"], ["registry", "migrate"], ["board", "--out", "site"]):
        for name, said in (("registri", "there is no folder registri"),
                           ("evals", "evals is no registry: it has no folder named entries. Give the folder that tallylock registry "
                                     "add wrote to. A new registry gets it with its first entry")):
            code, report, _ = call(capsys, *argv, name, "--json")
            assert code == 2 and report["errors"][0]["message"] == said
    (repo/"registry"/"entries").mkdir(parents=True)
    assert call(capsys, "registry", "verify", "registry", "--json")[0] == 0 and not (repo/"site").exists()


def test_an_old_line_says_that_more_runs_were_recorded_since(repo, locked, capsys):
    """An early lucky line still matches its runs. A reader must hear of the later ones."""
    def check(line):
        assert cli.main(["check", line, "--human"]) == 0
        return capsys.readouterr().out.splitlines()

    def record(*argv):
        code, report, _ = call(capsys, "run", "--json", "--no-anchor", "--no-tsa", *argv)
        assert code == 0, report
        score = call(capsys, "score", "--json", "--plan", report["plan_id"])[1]
        return score.get("claim_set") or score["claim"]
    for argv in (["--", sys.executable, "evals/mine.py"],
                 ["--lock", "lock.json", "--import", "cases-jsonl-v1:results.jsonl", "--", sys.executable, "cases.py", "results.jsonl",
                  "12"]):
        old = record(*argv)
        assert check(old) == ["Claim checked: every number matches the recorded runs."]
        record(*argv)
        new = record(*argv)
        assert check(old) == ["Claim checked: every number matches the recorded runs.",
                              "It covers run 1. The plan has 3 runs now, so this line is out of date. tallylock score prints the new "
                              "one."]
        assert len(check(new)) == 1
        report = call(capsys, "check", old, "--json")[1]
        assert (report["verdict"], report["seq"], report["attempts"]) == ("match", 1, 3)


@pytest.mark.parametrize("argv, same", [
    (["help"], []), (["help", "run"], ["run"]), (["help", "lock", "new"], ["lock", "new"]), (["help", "lock"], ["lock"]),
    (["help", "run", sys.executable, "eval.py"], ["run"])])
def test_help_is_a_word_too(capsys, argv, same):
    """And it runs nothing, whatever stands behind the command."""
    assert cli.main(argv) == 0
    out = capsys.readouterr().out
    assert cli.main([*same, "--help"]) == 0
    assert out == capsys.readouterr().out and "usage: tallylock" in out


def receipt(capsys, name, count, lock="lock.json"):
    """Three runs of cases.py with this many cases, exported to a file."""
    code, report, _ = call(capsys, "run", "--json", "--no-anchor", "--no-tsa", "--repeat", "3", "--lock", lock, "--import",
                           "cases-jsonl-v1:results.jsonl", "--", sys.executable, "cases.py", "results.jsonl", str(count))
    assert code == 0, report
    assert call(capsys, "export", report["plan_id"][:12], "--json", "--format", "receipt", "--out", name)[0] == 0


FROM_A_TABLE = """
import json, sys
name, run, table = sys.argv[1], int(sys.argv[2]) - 1, sys.argv[3].split(",")
with open(name, "w") as file:
    for number, runs in enumerate(table):
        file.write(json.dumps({"case": number, "pass": runs[run] == "1"}) + chr(10))
"""


def test_a_tie_of_two_locked_plans_that_the_gate_calls_worse_says_so(locked, capsys):
    """One case broke for sure, and the flaky ones hide it in the average."""
    plans = []
    for number, table in enumerate((["11111", "10110", "01011", "00100", *["11111"] * 8], ["00000", "11110", "01111", "10010", *["11111"] * 8])):
        code, report, _ = call(capsys, "run", "--json", "--no-anchor", "--no-tsa", "--repeat", "5", "--lock", "lock.json", "--import",
                               "cases-jsonl-v1:results.jsonl", "--", sys.executable, "-c", FROM_A_TABLE, "results.jsonl", "{seed}", ",".join(table))
        assert code == 0 and call(capsys, "export", report["plan_id"][:12], "--json", "--format", "receipt", "--out", f"{number}.json")[0] == 0
        plans.append(report["plan_id"][:8])
    code, report, _ = call(capsys, "compare", *plans, "--json")
    assert code == 0 and report["verdict"] == "statistically tied"
    assert report["plain"][2] == (f"tallylock gate says that the pass rate of plan {plans[1]} got worse. It compares case by case and "
                                  "asks only for a loss, and that takes less evidence.")
    code, report, _ = call(capsys, "gate", "1.json", "--baseline", "0.json", "--no-require-timestamp", "--json")
    assert code == 3 and report["claims"]["pass_rate"] == "worse"


def test_a_gate_says_which_cases_it_did_not_count_and_what_changed_in_a_lock(locked, capsys):
    receipt(capsys, "old.json", 12)
    receipt(capsys, "more.json", 14)
    gate = ["gate", "more.json", "--baseline", "old.json", "--no-require-timestamp"]
    code, report, _ = call(capsys, *gate, "--json", "--comment-md", "comment.md")
    said = "2 cases in the candidate's results are not in the lock, so they were not compared. To count them, write a new lock."
    assert code == 0 and [r["detail"] for r in report["reasons"] if r["code"] == "cases_not_locked"] == [said]
    assert "- Warning: 2 cases in the results are not in the lock, so they were not compared.\n" in (locked/"comment.md").read_text()
    assert "cases_not_locked" not in str(call(capsys, *gate, "--json", "--rule", "exact")[1])
    assert call(capsys, "lock", "new", "--json", "--profile", "cases-jsonl-v1", "--cases-from", "results.jsonl", "--name", "n",
                "--out", "lock2.json")[0] == 0
    receipt(capsys, "new.json", 14, "lock2.json")
    code, report, _ = call(capsys, "gate", "new.json", "--baseline", "old.json", "--no-require-timestamp", "--json", "--comment-md",
                           "comment2.md")
    said = ("2 cases are new in the candidate's lock and passed 6 of 6 times. The baseline does not have them, so they were not "
            "compared, and the numbers here are those of the other 12 cases.")
    assert code == 0 and report["claims"]["pass_rate"] == "not_worse" and report["compare"]["added_cases"] == 2
    assert [r["detail"] for r in report["reasons"] if r["code"] == "cases_added"] == [said]
    comment = (locked/"comment2.md").read_text()
    assert f"\n{said}\n" in comment.partition("<details>")[0] and "\n3 runs before and 3 now, with 12 cases each.\n" in comment
    assert cli.main(["compare", "--claims", "old.json", "new.json", "--human"]) == 0
    assert "2 cases are new in the candidate. The baseline does not have them" in capsys.readouterr().out
    # A case that is gone could hide a drop, so that still needs a person.
    code, report, _ = call(capsys, "gate", "old.json", "--baseline", "new.json", "--no-require-timestamp", "--json", "--comment-md",
                           "comment3.md")
    detail, = [r["detail"] for r in report["reasons"] if r["code"] == "lock_changed"]
    assert code == 3 and detail.startswith("The lock changed since the baseline (2 cases are gone), so nothing was compared.")
    assert "record the old version again with the new eval: keep the new test cases and the new lock, put back only what" in detail
    accept = f"accept:{canonical.digest(json.loads((locked/'lock.json').read_text()))}"
    assert f"--on-lock-change {accept}, which accepts this lock and no other." in detail
    comment = (locked/"comment3.md").read_text().replace("\\", "")
    assert detail.partition(" To let the change pass")[0] in comment and f"\non-lock-change: {accept}\n" in comment


MODELS = """
import json, sys
model, seed = sys.argv[1], int(sys.argv[2])
passes = {"small": 7, "large": 9, "broken": 2}[model]
with open("results.jsonl", "w") as out:
    for n in range(12):
        out.write(json.dumps({"case": n, "pass": (n * 5 + seed) % 12 < passes}) + chr(10))
print(f"tallylock: score={passes / 12 + seed / 1000}")
"""


def record(capsys, *command, options=()):
    """Three runs of one command; the plan's ID."""
    code, report, _ = call(capsys, "run", "--json", "--no-anchor", "--no-tsa", "--repeat", "3", *options, "--", sys.executable, *command)
    assert code == 0, report
    return report["plan_id"]


def typed(capsys, old, new):
    """The text of compare for a person, and the gate it suggests, run as it is printed on the files that export writes."""
    assert cli.main(["compare", old[:12], new[:12], "--human"]) == 0
    text = capsys.readouterr().out
    line = next((line for line in text.splitlines() if line.startswith("  tallylock gate ")), None)
    if line is None:
        return text, None
    for plan in (old, new):
        if not Path(f"{plan[:8]}.tallylock.json").exists():
            assert call(capsys, "export", plan, "--json", "--format", "receipt")[0] == 0
    return text, call(capsys, *line.split()[1:], "--no-require-timestamp", "--json")


def test_the_gate_command_of_compare_runs_as_it_is_printed(locked, capsys):
    (locked/"models.py").write_text(MODELS)
    small, large = (record(capsys, "models.py", model, "{seed}") for model in ("small", "large"))
    text, (code, report, _) = typed(capsys, small, large)
    assert code == 0 and report["compare"]["reason"] is None and report["claims"]["score"] == "not_worse"
    assert "--on-command-change accept says that the command may differ, because it names what you compare" in text
    assert ("The candidate ran a different command than the baseline, and --on-command-change accept allows that."
            in [item["detail"] for item in report["reasons"]])
    # Without the option the gate says which one it is.
    code, report, _ = call(capsys, "gate", f"{large[:8]}.tallylock.json", "--baseline", f"{small[:8]}.tallylock.json", "--json",
                           "--no-require-timestamp", "--score-direction", "higher")
    assert code == 3 and "such as the model, pass --on-command-change accept." in str(report["reasons"])
    # The same command, another version of the code.
    (locked/"models.py").write_text(MODELS.replace('"small": 7', '"small": 8'))
    for argv in (["add", "models.py"], ["-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "better"]):
        subprocess.run(["git", *argv], check=True)
    text, (code, report, _) = typed(capsys, small, record(capsys, "models.py", "small", "{seed}"))
    assert code == 0 and report["compare"]["reason"] is None and "--on-command-change" not in text


def test_the_gate_command_for_plans_with_a_lock(locked, capsys):
    (locked/"models.py").write_text(MODELS)
    with_lock = ["--lock", "lock.json", "--import", "cases-jsonl-v1:results.jsonl"]
    small, broken = (record(capsys, "models.py", model, "{seed}", options=with_lock) for model in ("small", "broken"))
    text, (code, report, _) = typed(capsys, small, broken)
    assert code == 3 and report["claims"]["pass_rate"] == "worse" and "--score-direction" not in text
    assert f"To see which cases moved: tallylock compare {small[:8]} {broken[:8]} --claims" in text
    assert cli.main(["compare", small[:8], broken[:8], "--claims", "--human"]) == 3
    out = capsys.readouterr().out
    fell = report["compare"]["pass_rate"]["fell"]["cases"]
    assert fell and f"- {fell[0]['case']}: {fell[0]['baseline']} of 3 runs before, {fell[0]['candidate']} of 3 now" in out
    # The other way round nothing is worse, and compare still names the cases that B loses to A; the gate does not.
    both = {"small": 0, "broken": 0}
    (locked/"swap.py").write_text(MODELS.replace("(n * 5 + seed) % 12 < passes", "(n * 5 + seed) % 12 < passes if n else model == 'small'"))
    both = {model: record(capsys, "swap.py", model, "{seed}", options=with_lock) for model in both}
    assert cli.main(["compare", both["broken"][:8], both["small"][:8], "--claims", "--human"]) == 0
    assert "Pass rate: better." in capsys.readouterr().out
    # A gate would refuse these pairs, so compare says so and prints no command that cannot work.
    plain = record(capsys, "models.py", "small", "{seed}")
    text, ran = typed(capsys, small, plain)
    assert ran is None and "Only one of the two plans has a lock, so tallylock gate would not compare them." in text
    subprocess.run([sys.executable, "cases.py", "results.jsonl", "5"], check=True)
    assert call(capsys, "lock", "new", "--json", "--profile", "cases-jsonl-v1", "--cases-from", "results.jsonl", "--name", "n",
                "--out", "fewer.json")[0] == 0
    fewer = record(capsys, "models.py", "small", "{seed}", options=["--lock", "fewer.json", *with_lock[2:]])
    text, ran = typed(capsys, small, fewer)
    assert ran is None and ("The two plans have different locks, so tallylock gate would not compare them. A new lock may only add cases. To see what "
                            f"changed and how to compare them all the same: tallylock compare {small[:8]} {fewer[:8]} --claims\n") in text
    out = human(capsys, "compare", small[:8], fewer[:8], "--claims")[1]
    assert "\nThe lock changed since the baseline (7 cases are gone), so nothing was compared. To compare, record the old version again with" in out
    # More cases than before are fine.
    text, (code, report, _) = typed(capsys, fewer, small)
    assert report["compare"]["reason"] is None and report["compare"]["added_cases"] == 7


def commit(message):
    """Commits everything but TallyLock's folder and the results; the first digits of the new commit."""
    for argv in (["add", "--", ".", ":!.tallylock", ":!*.jsonl"], ["-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "--allow-empty", "-m", message]):
        subprocess.run(["git", *argv], check=True)
    return subprocess.run(["git", "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout[:8]


WRONG_WAY = ("Warning: The second one was recorded at commit {}, which comes before commit {} of the first one. If the two are the wrong way "
             "round, swap them: tallylock compare {} {}{}")
CANNOT_SAY = " Git cannot say which of the two came first."


@pytest.mark.parametrize("claims", [False, True])
def test_compare_begins_with_its_two_sides(locked, capsys, claims):
    """The hint of score --all led somebody to "better" for a version that was worse, and compare did not say which was which."""
    (locked/"models.py").write_text(MODELS)
    more, options = (["--claims"], ["--lock", "lock.json", "--import", "cases-jsonl-v1:results.jsonl"]) if claims else ([], [])
    before, now = ("Before (the baseline)", "Now (the candidate)") if claims else ("Before", "Now")

    def kept(name):
        """Three runs of the version in the folder, their record's ID, and the name that compare gets for it: a file or that ID."""
        plan = record(capsys, "models.py", "small", "{seed}", options=options)[:8]
        assert call(capsys, "export", plan, "--json", "--format", "receipt", "--out", f"{name}.json")[0] == 0
        return plan

    def said(old, new, *extra):
        code, out, _ = human(capsys, "compare", old, new, *more, *extra)
        report = call(capsys, "compare", old, new, *more, *extra, "--json")[1]
        lines = out.splitlines()
        assert lines[0] == report["sides"] and (lines[1] == f"Warning: {report['order']}") is (report["order"] is not None)
        assert out.count("Before") == out.count("Now (") + (not claims) and out.count("wrong way round") == (report["order"] is not None)
        return lines
    one = commit("one")
    first = kept("first")
    (locked/"models.py").write_text(MODELS + "# two\n")
    two = commit("two")
    second = kept("second")
    both = f"{before}: record {first}, commit {one}. {now}: record {second}, commit {two}."
    lines = said(first, second)
    assert lines[0] == both and not lines[1].startswith("Warning: The second")
    end = " --claims" if claims else ""
    lines = said(second, first)
    assert lines[0] == f"{before}: record {second}, commit {two}. {now}: record {first}, commit {one}."
    assert lines[1] == WRONG_WAY.format(one, two, first, second, end)
    # The command that it prints is the right way round.
    assert said(*lines[1].partition(": tallylock compare ")[2].split()[:2])[0] == both
    if claims:
        assert said("first.json", "second.json")[0] == both
        assert said("second.json", "first.json")[1] == WRONG_WAY.format(one, two, "first.json", "second.json", end)
        assert said("second.json", "first.json", "--rule", "exact")[:2] == said("second.json", "first.json")[:2]
    # Of changes that are in no commit git knows nothing. The advice for changed test cases makes such records of the old version.
    (locked/"models.py").write_text(MODELS + "# three\n")
    third = kept("third")
    assert said(second, third)[0] == f"{before}: record {second}, commit {two}. {now}: record {third}, commit {two} and changes.{CANNOT_SAY}"
    assert said(third, second)[0] == f"{before}: record {third}, commit {two} and changes. {now}: record {second}, commit {two}.{CANNOT_SAY}"
    for sides in ((third, first), (first, third)):
        assert CANNOT_SAY not in said(*sides)[0] and " and changes" in said(*sides)[0]
    # Two that look the same have what tells them apart in the list of all plans.
    (locked/"models.py").write_text(MODELS + "# four\n")
    fourth = kept("fourth")
    listed = human(capsys, "score", "--all")[1]
    words = [re.search(rf"^  {plan} .*  (commit {two} and changes \([0-9a-f]{{8}}\))  ", listed.replace("\n", "\n  "), re.M).group(1) for plan in (third, fourth)]
    assert words[0] != words[1]
    assert said(third, fourth)[0] == f"{before}: record {third}, {words[0]}. {now}: record {fourth}, {words[1]}.{CANNOT_SAY}"
    # One record on both sides has no order.
    assert said(third, third)[0] == f"{before}: record {third}, commit {two} and changes. {now}: record {third}, commit {two} and changes."


def test_compare_shows_two_commands_that_differ(locked, capsys):
    (locked/"models.py").write_text(MODELS)
    head = commit("one")
    options = ["--lock", "lock.json", "--import", "cases-jsonl-v1:results.jsonl"]
    small, large = (record(capsys, "models.py", model, "{seed}", options=options)[:8] for model in ("small", "large"))
    # Long ones are cut, and never where they differ.
    shown = compare._commands([{"argv": [sys.executable, "models.py", model, "{seed}"]} for model in ("small", "large")])
    assert [words[0].endswith(f" models.py {model} {{seed}}") for words, model in zip(shown, ("small", "large"))] == [True, True]
    for more, names in (((), ("Before", "Now")), (("--claims",), ("Before (the baseline)", "Now (the candidate)"))):
        out = human(capsys, "compare", small, large, *more)[1]
        assert out.splitlines()[0] == " ".join(f"{name}: record {plan}, commit {head}, {words}."
                                               for name, plan, [words] in zip(names, (small, large), shown))


def test_two_long_commands_are_cut_where_they_do_not_differ():
    def shown(left, right):
        return [words for [words] in compare._commands([{"argv": left}, {"argv": right}])]
    assert shown(["python", "a.py", "small", "{seed}"], ["python", "a.py", "two words", "{seed}"]) == [
        "command python a.py small {seed}", "command python a.py 'two words' {seed}"]
    start, end = ["python"] + ["--same"] * 40, ["--more"] * 40
    small, large = shown([*start, "small", *end], [*start, "large", *end])
    assert (len(small), len(large)) == (len("command ") + 106, len("command ") + 106) and small.replace("small", "large") == large != small
    assert small.startswith("command ...") and small.endswith("...")
    # They differ at the start, at the end, or because one goes on where the other ends.
    assert [text[:16] for text in shown(["a", *end], ["b", *end])] == ["command a --more", "command b --more"]
    assert [text[-6:] for text in shown([*start, "small"], [*start, "large"])] == [" small", " large"]
    ends, goes_on = shown(start, [*start, "large"])
    assert ends.endswith(" --same") and goes_on.endswith(" --same large")


DAY = r"20[0-9]{2}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}"


def test_score_lists_every_plan_with_what_tells_it_from_the_others(repo, capsys):
    assert call(capsys, "score", "--all", "--json")[:2] == (0, {"format": "tallylock.plan-list.v1", "code": 0, "plans": []})
    (repo/"models.py").write_text(MODELS)
    small, large = (record(capsys, "models.py", model, "{seed}") for model in ("small", "large"))
    assert cli.main(["score", "--human"]) == 0
    out = capsys.readouterr().out
    command = f"{sys.executable} models.py large {{seed}}"
    assert f"Command: {command}\n" in out
    command = command if len(command) <= 100 else command[:97] + "..."
    assert "starts a new one. To list them: tallylock score --all\n" in out
    assert cli.main(["score", "--all", "--human"]) == 0
    lines = capsys.readouterr().out.splitlines()
    head = subprocess.run(["git", "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout[:8]
    assert lines[0] == "2 records, the one that ran last first:"
    # The time is that of the computer. tests/test_folder.py looks at it.
    assert re.fullmatch(re.escape(f"{large[:8]}  TIME  3 runs  score 0.752 ± 0.003  commit {head}  \"evals\"  {command}").replace("TIME", DAY), lines[1])
    assert re.match(re.escape(f"{small[:8]}  TIME  3 runs  score 0.585 ± 0.003  commit {head}  \"evals\"  ").replace("TIME", DAY), lines[2])
    # Both were made from one commit, so nobody but the person knows which one is the version before.
    assert lines[3] == "To compare two of them, put the version from before first: tallylock compare BEFORE NOW"
    assert call(capsys, "score", "--all", "--plan", large, "--json")[0] == 2 == call(capsys, "score", "--all", "--online", "--json")[0]
    # Plans that look the same say what differs between them.
    assert all(row["differs"] == [] for row in call(capsys, "score", "--all", "--json")[1]["plans"])
    (repo/"prompt.txt").write_text("one")
    record(capsys, "models.py", "large", "{seed}", options=["--config", "prompt.txt"])
    (repo/"prompt.txt").write_text("two")
    record(capsys, "models.py", "large", "{seed}", options=["--config", "prompt.txt", "--max-attempts", "7"])
    seven, hundred, first, other = [row["differs"] for row in call(capsys, "score", "--all", "--json")[1]["plans"]]
    assert first == ["no config", "at most 100 runs"] and hundred[1:] == ["at most 100 runs"] and seven[1:] == ["at most 7 runs"]
    assert seven[0].startswith("config ") and hundred[0].startswith("config ") and seven[0] != hundred[0] and other == []
    assert cli.main(["score", "--all", "--human"]) == 0
    assert f"  commit {head}, {seven[0]}, at most 7 runs  " in capsys.readouterr().out
    # The one that runs again comes first; a failed run and uncommitted changes show.
    (repo/"cases.py").write_text("raise SystemExit(1)")
    call(capsys, "run", "--json", "--no-anchor", "--no-tsa", "--", sys.executable, "cases.py")
    code, report, _ = call(capsys, "score", "--all", "--json")
    assert code == 0 and [row["uncommitted_changes"] for row in report["plans"]] == [True, False, False, False, False]
    assert report["plans"][0]["command"] == [sys.executable, "cases.py"] and report["plans"][0]["mean"] is None
    assert cli.main(["score", "--all", "--human"]) == 0
    out = capsys.readouterr().out
    assert f"1 run, 1 failed  no score             commit {head} and changes" in out
    # One damaged record does not hide the others.
    ledger = repo/".tallylock"/"plans"/small/"ledger.jsonl"
    ledger.write_text(ledger.read_text().replace('"exit_code":0', '"exit_code":7', 1))
    assert cli.main(["score", "--all", "--human"]) == 2
    out = capsys.readouterr().out
    assert re.search(rf"^{small[:8]} +its record fails its check ", out, re.M) and large[:8] in out


def test_an_option_behind_the_dashes_is_named_when_the_command_fails(repo, capsys):
    (repo/"strict.py").write_text("import sys\nsys.exit(len(sys.argv) > 1)")
    code, _, err = run(capsys, "--", sys.executable, "strict.py", "--repeat", "5")
    assert code == 1 and ("tallylock: note: --repeat went to your command, because it stands behind the --. If you meant the option of "
                          "TallyLock: tallylock run --repeat 5 -- COMMAND\n") in err
    code, _, err = run(capsys, "--", sys.executable, "strict.py", "--repeat=5", "--no-anchor")
    assert "--repeat and --no-anchor went to your command, because they stand" in err
    assert "tallylock run --repeat 5 --no-anchor -- COMMAND" in err
    (repo/"knows.py").write_text("print('tallylock: score=0.5')")
    assert "went to your command" not in run(capsys, "--", sys.executable, "knows.py", "--repeat", "5")[2]
    assert "went to your command" not in run(capsys, "--", sys.executable, "strict.py", "--other")[2]


def test_a_line_that_cannot_be_checked_here_says_where_it_can(repo, locked, capsys, tmp_path, monkeypatch):
    (repo/"models.py").write_text(MODELS)
    record(capsys, "models.py", "small", "{seed}")
    line = call(capsys, "score", "--json")[1]["claim"]
    assert cli.main(["check", line[:-24].rpartition("ledger ")[0] + "ledger 00000000; tallylock check", "--human"]) == 3
    out = capsys.readouterr().out
    assert out.startswith("Claim not found: the record is here, but not the run list that this line names.") and "tallylock verify FILE" in out
    other = tmp_path/"other"
    other.mkdir()
    subprocess.run(["git", "init", "-q", str(other)], check=True)
    monkeypatch.chdir(other)
    assert cli.main(["check", line, "--human"]) == 3
    out = capsys.readouterr().out
    assert out.startswith("Claim not found: that plan is not in this repository. It is in the folder .tallylock")
    assert "tallylock verify FILE" in out


def test_export_says_how_many_runs_the_file_holds(repo, capsys):
    (repo/"models.py").write_text(MODELS)
    plan = record(capsys, "models.py", "small", "{seed}")
    assert cli.main(["export", plan, "--format", "receipt", "--human"]) == 0
    assert (f"Wrote the plan {plan[:8]} receipt file to {plan[:8]}.tallylock.json.\nIt holds all 3 runs recorded so far (this plan "
            f"allows 100). Check it with: tallylock verify {plan[:8]}.tallylock.json\n") in capsys.readouterr().out
    run(capsys, "--max-attempts", "1", "--", sys.executable, "models.py", "small", "1")
    assert cli.main(["export", call(capsys, "score", "--json")[1]["plan"]["plan_id"], "--format", "receipt", "--human"]) == 0
    assert "It holds the 1 run recorded so far. Check" in capsys.readouterr().out


MORE = "To start again at run 1, add --new-record"


def all_in_one(repeat, most):
    return f"For all {repeat} in one record, " + ("start a new one with --new-record." if repeat <= most else f"use --max-attempts {repeat}.")


def tried(capsys, repeat, most, *command):
    """Runs of one command in a record that is limited to most: exit code, text, and the notes about its room."""
    code, out, err = run(capsys, "--repeat", str(repeat), "--max-attempts", str(most), "--", sys.executable, *(command or ["evals/mine.py"]))
    return code, out, [line for line in err.splitlines() if line.startswith("tallylock: note: This record is limited to ")]


def test_a_plan_with_too_little_room_makes_the_runs_that_fit(repo, capsys):
    """A plan for five runs had one that failed. Of the next five, four were made, paid for and recorded, and all that came was that the
    input was invalid."""
    assert tried(capsys, 1, 3)[::2] == (0, [])
    code, out, notes = tried(capsys, 3, 3)
    assert (code, notes) == (0, ["tallylock: note: This record is limited to 3 runs and has 1, so only 2 of these 3 can run. "
                                 + all_in_one(3, 3)])
    assert out == "tallylock: score=0.5\n" * 2 + (
        "Ran 2 times: 2 finished, 0 failed.\nThis record now has 3 runs. 5 or more give a useful range.\n"
        f"Only 2 of the 3 runs that you asked for fit into this record, which is limited to 3. {all_in_one(3, 3)}\nNext: tallylock score\n")
    # Nothing fits, so nothing runs.
    full = f"Failed (exit 2). The input was invalid.\nDetail: this plan has used all 3 attempts that it allows. {MORE}\n"
    assert tried(capsys, 3, 3) == tried(capsys, 1, 3) == (2, full, [])
    # All of them fit, also exactly.
    for repeat in (2, 3):
        code, out, notes = tried(capsys, repeat, 5)
        assert (code, notes) == (0, []) and "fit into" not in out
    # A plan that is new, and one with a single place.
    code, out, notes = tried(capsys, 5, 4)
    assert notes == [f"tallylock: note: This record is limited to 4 runs, so only 4 of these 5 can run. {all_in_one(5, 4)}"]
    assert "\nOnly 4 of the 5 runs " in out
    code, out, notes = tried(capsys, 2, 1)
    assert notes == [f"tallylock: note: This record is limited to 1 run, so only 1 of these 2 can run. {all_in_one(2, 1)}"]
    assert code == 0 and "\nRan 1 time: 1 finished, 0 failed.\n" in out and "\nOnly 1 of the 2 runs that you asked for fit into " in out
    assert f"Detail: this plan has used the 1 attempt that it allows. {MORE}" in tried(capsys, 2, 1)[1]


def test_the_report_says_how_many_runs_fitted_and_why(repo, capsys):
    def report(repeat, most, *command):
        code, report, _ = call(capsys, "run", "--json", "--no-anchor", "--no-tsa", "--repeat", str(repeat), "--max-attempts", str(most), "--",
                               sys.executable, *(command or ["evals/mine.py"]))
        assert code == report["code"]
        return report
    assert "plan_full" not in report(2, 5)
    said = report(5, 5)
    assert (said["code"], said["seq"], [item["seq"] for item in said["repeat"]], "stopped" in said) == (0, 5, [3, 4, 5], False)
    assert said["plan_full"] == {"asked": 5, "fitted": 3, "allows": 5, "note": (
        f"Only 3 of the 5 runs that you asked for fit into this record, which is limited to 5. {all_in_one(5, 5)}")}
    # The exit code is that of the runs.
    assert report(3, 2, "-c", "raise SystemExit(4)")["code"] == 4
    assert report(3, 2, "-c", "raise SystemExit(4)")["errors"][0]["message"].startswith("this plan has used all 2 attempts that it allows. ")


def test_a_plan_that_another_process_fills_ends_the_row(repo, capsys, monkeypatch):
    """The room is looked up before the first run. Runs of another process can take it meanwhile."""
    monkeypatch.setattr(ledger, "room", lambda plan: 100)
    code, out, notes = tried(capsys, 5, 2)
    assert (code, notes) == (0, []) and "\nRan 2 times: 2 finished, 0 failed.\n" in out
    assert "\nOnly 2 of the 5 runs that you asked for fit into this record, which is limited to 2. " in out
    [plan] = ledger.list_plans(repo)
    assert len(ledger.verify_ledger(repo, plan)["ledger"]) == 2
    assert tried(capsys, 5, 2)[0] == 2


def test_a_stop_counts_only_the_runs_that_fit(locked, capsys):
    """Five asked for and two fit: the first shows that no run can work, so one was not started. And a full plan does not go on."""
    argv = ["--lock", "lock.json", "--import", "cases-jsonl-v1:nofile.jsonl", "--max-attempts", "3", "--", sys.executable, "-c", "pass"]
    assert run(capsys, *argv)[0] == 3
    code, out, _ = run(capsys, "--repeat", "5", *argv)
    assert code == 3 and out.startswith("Stopped after 1 of 2 runs: 0 finished, 1 failed.\n") and "fit into" not in out
    assert "\nThe other run would most likely end the same way, so it was not started. " in out
    code, out, _ = run(capsys, "--repeat", "5", *argv)
    assert code == 3 and out.startswith("Ran 1 time: 0 finished, 1 failed.\nRun 3: import_unreadable. ")
    assert "\nOnly 1 of the 5 runs that you asked for fit into this record" in out and "go on in this record" not in out


def test_what_is_said_between_the_runs_counts_those_that_fit(repo, capsys):
    script = ["--", sys.executable, "-c", "print('87 of 100')"]
    err = run(capsys, "--repeat", "5", "--max-attempts", "3", *script)[2]
    assert "The other 2 runs start now. " in err and "The other 4 runs" not in err
    # After the only one that fits, none starts.
    err = run(capsys, "--repeat", "5", "--max-attempts", "1", *script)[2]
    assert "It must be on standard output, alone on its line." in err and "The other run" not in err


def test_a_killed_run_takes_a_place(repo, capsys):
    """It is recorded before the next one, so it counts already."""
    assert tried(capsys, 1, 6)[0] == 0
    [plan] = ledger.list_plans(repo)
    started.mark(repo/".tallylock/plans"/plan, 2)
    code, out, notes = tried(capsys, 5, 6)
    assert (code, notes) == (0, ["tallylock: note: This record is limited to 6 runs and has 2, so only 4 of these 5 can run. " + all_in_one(5, 6)])
    assert [entry["outcome"] for entry in ledger.verify_ledger(repo, plan)["ledger"]] == ["completed", "aborted"] + ["completed"] * 4


@pytest.mark.parametrize("change, said", [
    ({"tolerance": {"pass_rate": "0.1"}}, "the tolerance changed"), ({"cost": 1, "options": 1}, "the cost rule changed, the import options changed"),
    ({"set": {"case_ids": ["a", "b"], "content_sha256": "2"}}, "the test data changed"),
    ({"set": {"case_ids": ["a", "c"], "content_sha256": "2"}}, "1 case is new, 1 case is gone"),
    ({"set": {"case_ids": ["a", "b"], "content_sha256": "1", "name": "x"}}, "its name or source"),
])
def test_what_changed_in_a_lock(change, said):
    old = {"set": {"case_ids": ["a", "b"], "content_sha256": "1"}, **dict.fromkeys(("tolerance", "cost", "options", "pass_rule",
                                                                                 "interventions", "profile"))}
    assert f"since the anchor ({said}), so nothing was compared with it." in gate._lock_changed(old, {**old, **change}, "anchor")


def test_an_output_file_that_is_there_already_is_named_and_kept(repo, capsys):
    assert run(capsys, "--repeat", "3", "--", sys.executable, "evals/mine.py")[0] == 0
    plan = next((repo/".tallylock"/"plans").iterdir()).name
    export = ["export", plan, "--out", "a.json", "--format"]
    assert call(capsys, *export, "receipt")[0] == 0
    (repo/"b.svg").write_text("mine")
    kept = [(repo/name).read_bytes() for name in ("a.json", "b.svg")]
    gated = ["gate", "a.json", "--baseline", "a.json", "--no-require-timestamp"]
    for argv in ([*export, "receipt"], [*export, "intoto"], [*gated, "--summary-md", "a.json"], [*gated, "--comment-md", "a.json"],
                 ["share", "a.json", "--github", "o/r", "--commit", "a"*40, "--path", "a.json", "--badge", "b.svg"]):
        assert cli.main([*argv, "--human"]) == 2, argv
        assert capsys.readouterr().out == (
            "Failed (exit 2). The output could not be written.\n"
            f"Detail: {argv[-1] if argv[-1] == 'b.svg' else 'a.json'} exists already. TallyLock never overwrites a file: delete it, "
            "or give another name\n"), argv
        assert [(repo/name).read_bytes() for name in ("a.json", "b.svg")] == kept


def test_nobody_is_told_to_delete_a_file_of_the_store():
    """Only an output file is the user's to delete."""
    assert cli._diagnostic(Exists("ledger.jsonl exists already"), "local") == "ledger.jsonl exists already"


@pytest.mark.parametrize("options,wait", [([], None), (["--wait", "10"], 10)])
def test_run_and_import_wait_as_long_as_they_are_told(locked, monkeypatch, capsys, options, wait):
    seen = []

    class Asked(Exception):
        pass

    def noted(plan, *count, **given):
        seen.append(given["wait"])
        raise Asked

    monkeypatch.setattr(ledger, "run_attempts", noted)
    for argv in (["run", *options, "--", sys.executable, "evals/mine.py"],
                 ["import", "cases-jsonl-v1", "results.jsonl", "--lock", "lock.json", *options]):
        cli.main([*argv, "--json"])
    assert seen == [wait] * 2


@pytest.mark.parametrize("options,asked", [
    ([], None), (["--no-anchor"], None), (["--no-tsa"], False), (["--tsa", "https://tsa.example"], True),
    (["--no-anchor", "--tsa", "https://tsa.example"], True), (["--no-tsa", "--tsa", "https://tsa.example"], False)])
def test_a_timestamp_service_that_is_named_is_asked(locked, monkeypatch, capsys, options, asked):
    """--no-anchor --tsa URL once asked nobody, without a word."""
    seen = []

    class Asked(Exception):
        pass

    def noted(plan, *count, **given):
        seen.append((given["anchor"], given["tsa"], given["tsas"]))
        raise Asked

    monkeypatch.setattr(ledger, "run_attempts", noted)
    for argv in (["run", *options, "--", sys.executable, "evals/mine.py"],
                 ["import", "cases-jsonl-v1", "results.jsonl", "--lock", "lock.json", *options]):
        cli.main([*argv, "--json"])
    named = ["https://tsa.example"] if "--tsa" in options else None
    assert seen == [("--no-anchor" not in options, asked, named)]*2
