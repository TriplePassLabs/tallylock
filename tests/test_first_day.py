"""What people do on their first day with TallyLock: each of these once failed without saying why, or did nothing silently."""
import json
import subprocess
import sys

import pytest

from tallylock import cli, gate
from test_cli_tally import call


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


def run(capsys, *argv):
    """A run as a person sees it: exit code, standard output, standard error."""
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


def test_a_repeat_says_why_its_runs_failed(locked, capsys):
    code, out, _ = run(capsys, "--repeat", "3", "--lock", "lock.json", "--import", "cases-jsonl-v1:nofile.jsonl", "--",
                       sys.executable, "cases.py", "results.jsonl", "12")
    assert code == 3 and "Ran 3 times: 0 finished, 3 failed." in out
    assert "Runs 1, 2 and 3: import_unreadable. nofile.jsonl: the export file is missing, unreadable or a link" in out
    code, out, _ = run(capsys, "--repeat", "2", "--", sys.executable, "-c", "raise SystemExit(4 if '{seed}' == '2' else 0)")
    assert code == 4 and "Run 2: exit code 4." in out


def test_a_failed_command_gets_no_advice_about_scores(repo, capsys):
    code, out, _ = run(capsys, "--", sys.executable, "-c", "import nothere")
    assert code == 1 and "Run 1 failed (exit code 1)" in out and "Score" not in out


def test_cases_that_the_lock_does_not_know_are_named(locked, capsys):
    options = ["--lock", "lock.json", "--import", "cases-jsonl-v1:results.jsonl", "--"]
    said = "2 cases in the results are not in the lock, so they do not count."
    for repeat in ("1", "2"):
        code, _, err = run(capsys, "--repeat", repeat, *options, sys.executable, "cases.py", "results.jsonl", "14")
        assert code == 0 and err.count(said) == 1 and "tallylock lock new" in err
    code, _, err = run(capsys, *options, sys.executable, "cases.py", "results.jsonl", "12")
    assert code == 0 and "not in the lock" not in err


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


def test_a_lock_is_never_overwritten_and_the_message_says_what_to_do(locked, capsys):
    before = (locked/"lock.json").read_bytes()
    code = cli.main(["lock", "new", "--human", "--profile", "cases-jsonl-v1", "--cases-from", "results.jsonl", "--name", "n",
                     "--out", "lock.json"])
    out = capsys.readouterr().out
    assert code == 2 and "lock.json exists already, and TallyLock never overwrites a lock" in out and "another name" in out
    assert (locked/"lock.json").read_bytes() == before


@pytest.mark.parametrize("rows, said", [
    ("", "the file is empty: the eval wrote no line"),
    (json.dumps({"case": "ok", "pass": True}) + "\n" + json.dumps({"case": "x" * 129, "pass": True}), "row 2: the case ID is longer than 128 bytes"),
    (json.dumps({"case": "What is 1+1?\nThink.", "pass": True}), "row 1: the case ID has a line break or another character that does not print"),
    (json.dumps({"case": " a", "pass": True}), "row 1: the case ID starts or ends with a space"),
    (json.dumps({"case": "", "pass": True}), "row 1: the case ID is empty"),
])
def test_a_results_file_that_does_not_fit_says_why(locked, capsys, rows, said):
    (locked/"bad.jsonl").write_text(rows)
    for argv in (["lock", "new", "--human", "--profile", "cases-jsonl-v1", "--cases-from", "bad.jsonl", "--name", "n", "--out", "l2.json"],
                 ["import", "--human", "cases-jsonl-v1", "bad.jsonl", "--lock", "lock.json", "--check"]):
        assert cli.main(argv) == 2
        assert said in capsys.readouterr().out


def test_an_eval_that_writes_an_empty_file(locked, capsys):
    code, out, _ = run(capsys, "--lock", "lock.json", "--import", "cases-jsonl-v1:results.jsonl", "--", sys.executable, "cases.py",
                       "results.jsonl", "0")
    assert code == 3 and "Import failed: import_malformed_json. the file is empty: the eval wrote no line" in out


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
                                     "add wrote to")):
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


def test_a_gate_says_which_cases_it_did_not_count_and_what_changed_in_a_lock(locked, capsys):
    receipt(capsys, "old.json", 12)
    receipt(capsys, "more.json", 14)
    gate = ["gate", "more.json", "--baseline", "old.json", "--no-require-timestamp"]
    code, report, _ = call(capsys, *gate, "--json", "--comment-md", "comment.md")
    said = "2 cases in the candidate's results are not in the lock, so they were not compared. To count them, write a new lock."
    assert code == 0 and [r["detail"] for r in report["reasons"] if r["code"] == "cases_not_locked"] == [said]
    assert said in (locked/"comment.md").read_text()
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
    assert f"3 baseline runs and 3 candidate runs of 12 cases. {said}" in (locked/"comment2.md").read_text()
    assert cli.main(["compare", "--claims", "old.json", "new.json", "--human"]) == 0
    assert "2 cases are new in the candidate. The baseline does not have them" in capsys.readouterr().out
    # A case that is gone could hide a drop, so that still needs a person.
    code, report, _ = call(capsys, "gate", "old.json", "--baseline", "new.json", "--no-require-timestamp", "--json", "--comment-md",
                           "comment3.md")
    detail, = [r["detail"] for r in report["reasons"] if r["code"] == "lock_changed"]
    assert code == 3 and detail.startswith("The lock changed since the baseline (2 cases are gone), so nothing was compared.")
    assert "set on-lock-change to accept for this change, or record the baseline again with the new lock" in detail
    assert detail in (locked/"comment3.md").read_text().replace("\\", "")


@pytest.mark.parametrize("change, said", [
    ({"tolerance": {"pass_rate": "0.1"}}, "the tolerance changed"), ({"cost": 1, "options": 1}, "the cost rule changed, the import options changed"),
    ({"set": {"case_ids": ["a", "b"], "content_sha256": "2"}}, "the test data changed"),
    ({"set": {"case_ids": ["a", "c"], "content_sha256": "2"}}, "1 case is new, 1 case is gone"),
    ({"set": {"case_ids": ["a", "b"], "content_sha256": "1", "name": "x"}}, "its name or source"),
])
def test_what_changed_in_a_lock(change, said):
    old = {"set": {"case_ids": ["a", "b"], "content_sha256": "1"}, **dict.fromkeys(("tolerance", "cost", "options", "pass_rule",
                                                                                 "interventions", "profile"))}
    assert f"since the anchor ({said}), so nothing was compared." in gate._lock_changed(old, {**old, **change}, "anchor")
