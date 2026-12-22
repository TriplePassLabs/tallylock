"""Files that git does not see. TallyLock cannot know what an eval reads, but it names what would change without a new
version. Real git repositories, real evals."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

import pytest

from tallylock import cli, ledger, started, unseen
from test_cli_tally import call


# Prints the score that the file in its first argument holds, and tells standard error that it began.
EVAL = """
import pathlib, sys, time
print("the eval began", file=sys.stderr, flush=True)
time.sleep(0.05)
print("tallylock: score=" + pathlib.Path(sys.argv[1]).read_text().strip())
for name in sys.argv[2:]:
    pathlib.Path(name.rpartition("=")[2]).write_text("a result")
"""
CHANGED = ("prompt.yaml changed since the last run and is not in git, so TallyLock counts this run for the same version. "
           "If your eval reads it, stop, and run again with --config prompt.yaml.")
AFTER = ("prompt.yaml changed before this run and is not in git, so TallyLock counted this run for the same version. "
         "If your eval reads it, run again with --config prompt.yaml.")
NOT_COMMITTED = ("You have changes that are not committed. This version is known by their hash only. Commit first for a result "
                 "that you want to gate or share.")


def git(folder, *argv):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *argv], cwd=folder, check=True,
                   capture_output=True)


@pytest.fixture
def repo(tmp_path, monkeypatch):
    root = (tmp_path/"repo").resolve()
    root.mkdir()
    (root/"eval.py").write_text(EVAL)
    (root/"score.txt").write_text("0.5")
    (root/".gitignore").write_text("prompt.yaml\n*.json\n*.log\n.venv/\nnode_modules\n")
    monkeypatch.chdir(root)
    git(root, "init", "-q", "-b", "main")
    git(root, "add", ".")
    git(root, "commit", "-qm", "one")
    return root


def edit(path, text="0.5"):
    """Write a file later than everything before it, by the clock of the disk, which may only tick every 10 ms."""
    time.sleep(.05)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def person(capfd, *argv):
    """A run as a person sees it: exit code, standard output and standard error as lines."""
    code = cli.main(["run", "--human", "--no-anchor", "--no-tsa", *argv])
    out, err = capfd.readouterr()
    return code, out.splitlines(), err.splitlines()


def machine(capsys, *argv):
    """The same for a program: what the one new key of the report holds."""
    code, report, _ = call(capsys, "run", "--json", "--no-anchor", "--no-tsa", *argv)
    assert code == 0, report
    return report["unversioned"]


ON_PROMPT, ON_SCORE = (sys.executable, "eval.py", "prompt.yaml"), (sys.executable, "eval.py", "score.txt")
NOTHING = {"command": [], "changed": [], "changed_count": 0, "uncommitted": False, "complete": True}


def test_a_prompt_that_git_ignores_and_that_changed_is_named_before_the_run_and_after_it(repo, capfd):
    """The stranger's case: both versions of the prompt landed in one plan without a word."""
    edit(repo/"prompt.yaml", "0.25")
    code, _, err = person(capfd, "--", *ON_PROMPT)
    assert code == 0 and not any("changed since" in line for line in err)
    edit(repo/"prompt.yaml", "0.75")
    code, out, err = person(capfd, "--repeat", "2", "--", *ON_PROMPT)
    assert code == 0 and len(ledger.list_plans(repo)) == 1
    first = f"tallylock: warning: {CHANGED.replace('this run', 'these runs')}"
    assert err.count(first) == 1 and err.index(first) < err.index("the eval began")
    assert out[-2:] == [AFTER.replace("this run", "these runs"), "Next: tallylock score"]
    # It was said once. The next run finds nothing new.
    code, out, err = person(capfd, "--", *ON_PROMPT)
    assert code == 0 and not any("changed" in line for line in out + err)


def test_a_file_given_with_config_makes_a_new_version_and_no_words(repo, capfd):
    edit(repo/"prompt.yaml", "0.25")
    person(capfd, "--config", "prompt.yaml", "--", *ON_PROMPT)
    edit(repo/"prompt.yaml", "0.75")
    code, out, err = person(capfd, "--config", "prompt.yaml", "--", *ON_PROMPT)
    assert code == 0 and len(ledger.list_plans(repo)) == 2
    assert err == ["the eval began"] and not any("prompt.yaml" in line for line in out)


def test_the_json_report_has_the_same_in_one_key(repo, capsys):
    assert machine(capsys, "--", *ON_SCORE) == NOTHING
    edit(repo/"prompt.yaml")
    edit(repo/"rules"/"tone.md")
    assert machine(capsys, "--", *ON_SCORE) == {**NOTHING, "changed": ["prompt.yaml", "rules/tone.md"], "changed_count": 2}


def test_a_file_of_the_command_that_git_does_not_track_is_named(repo, capfd):
    shutil.copy(repo/"eval.py", repo/"mine.py")
    edit(repo/"cases.csv")
    edit(repo/".venv"/"bin"/"tool.py")
    argv = [sys.executable, "mine.py", "score.txt", "--data=cases.csv", ".venv/bin/tool.py"]
    code, out, err = person(capfd, "--", *argv[:3])
    said = ["mine.py is not in git, so a change in it does not make a new version. Commit it, or add --config mine.py."]
    assert code == 0 and err == [f"tallylock: warning: {said[0]}", "the eval began"] and out[-2:-1] == said
    # An absolute path is the same file, and so is one after the = of an option. A data file may also be a result.
    said = [said[0], "cases.csv is not in git, so a change in it does not make a new version. If your eval reads it, commit it, "
                     "or add --config cases.csv."]
    found = unseen.look(ledger.start_plan(repo, [argv[0], str(repo/"mine.py"), *argv[2:]]))
    assert unseen.sentences(found) == said and found["command"] == ["mine.py", "cases.csv"]
    git(repo, "add", "mine.py", "cases.csv")
    git(repo, "commit", "-qm", "two")
    assert unseen.look(ledger.start_plan(repo, argv))["command"] == []


def test_a_file_that_changed_is_not_named_twice(repo, capfd):
    shutil.copy(repo/"eval.py", repo/"mine.py")
    argv = (sys.executable, "mine.py", "score.txt")
    person(capfd, "--", *argv)
    edit(repo/"mine.py", EVAL + "# changed\n")
    _, _, err = person(capfd, "--", *argv)
    assert err == [f"tallylock: warning: {CHANGED.replace('prompt.yaml', 'mine.py')}", "the eval began"]


def test_what_an_eval_writes_into_the_repository_is_not_named(repo, capsys):
    """Two evals that take turns. Each writes a file that git does not track, or ignores, and that its command names."""
    one, two = (*ON_SCORE, "one.txt", "--out=one.json"), (*ON_SCORE, "two-{seed}.txt", "two.json")
    for argv in (one, two, one, one, two):
        assert machine(capsys, "--", *argv) == NOTHING
    assert (repo/"one.txt").exists() and (repo/"one.json").exists() and (repo/"two-2.txt").exists()
    edit(repo/"one.txt")
    assert machine(capsys, "--", *two)["changed"] == ["one.txt"]


def test_what_tallylock_was_told_about_is_not_named(repo, capsys):
    writes = repo/"writes.py"
    writes.write_text("import json, pathlib, sys, time\ntime.sleep(.05)\npathlib.Path('out').mkdir(exist_ok=True)\n"
                      "pathlib.Path('out/new.txt').write_text('x')\n"
                      "pathlib.Path(sys.argv[1]).write_text(json.dumps({'numerator': 1, 'denominator': 2}))\n")
    git(repo, "add", "writes.py")
    git(repo, "commit", "-qm", "two")
    edit(repo/"data.csv")
    edit(repo/"about.json", json.dumps({"model": {"name": "m"}}))
    argv = ("--dataset", "data.csv", "--setup", "about.json", "--score-file", "s-{seed}.json", "--outputs", "out", "--",
            sys.executable, "writes.py", "s-{seed}.json", "data.csv")
    assert machine(capsys, *argv) == NOTHING
    for name in ("data.csv", "about.json", "s-1.json", "s-7.json", "out/old.txt", "out/deep/old.md"):
        path = repo/name
        edit(path, path.read_text() if path.exists() else "x")
    assert machine(capsys, *argv) == NOTHING
    edit(repo/"outer.txt")
    assert machine(capsys, *argv)["changed"] == ["outer.txt"]


def test_what_tallylock_wrote_itself_is_not_named(repo, capsys):
    assert machine(capsys, "--", *ON_SCORE) == NOTHING
    plan, = ledger.list_plans(repo)
    (repo/".gitignore").write_text("")
    git(repo, "add", ".gitignore")
    git(repo, "commit", "-qm", "two")
    assert machine(capsys, "--", *ON_SCORE)["changed"] == []
    time.sleep(.05)
    for argv in (["export", plan, "--format", "receipt", "--out", "old.json"],
                 ["export", plan, "--format", "receipt", "--with-outputs", "--out", "whole.json"]):
        assert call(capsys, *argv, "--json")[0] == 0
    cli.main(["gate", "old.json", "--baseline", "old.json", "--no-require-timestamp", "--summary-md", "summary.md",
              "--comment-md", "comment.md", "--json"])
    (repo/"gate.json").write_text(capsys.readouterr().out)
    cli.main(["share", "old.json", "--github", "a/b", "--commit", "0" * 40, "--path", "old.json", "--badge", "badge.svg", "--json"])
    capsys.readouterr()
    (repo/"mine.json").write_text('{"temperature": 0}')
    found = {path.name for path in repo.iterdir() if path.is_file()}
    assert found >= {"old.json", "whole.json", "gate.json", "summary.md", "comment.md", "badge.svg", "mine.json"}
    assert machine(capsys, "--", *ON_SCORE)["changed"] == ["mine.json"]


def test_a_fresh_clone_says_nothing_about_files_that_are_all_new(repo, tmp_path, capsys, monkeypatch):
    slow = (sys.executable, "-c", "import time; time.sleep(.4); print('tallylock: score=0.5')")
    assert machine(capsys, "--", *slow) == NOTHING
    (repo/".gitignore").write_text("*.json\n!.tallylock/**\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "the record too")
    machine(capsys, "--", *slow)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "the record of the second version")
    git(tmp_path, "clone", "-q", str(repo), "clone")
    for folder in (repo, tmp_path/"clone"):
        edit(folder/"settings.json", "made by an earlier step")
    git(repo, "checkout", "-q", "HEAD~1")
    git(tmp_path/"clone", "checkout", "-q", "HEAD~1")
    here = unseen.look(next(plan for plan in plans(repo) if plan.argv == slow and seen(plan)))
    monkeypatch.chdir(tmp_path/"clone")
    clone = unseen.look(next(plan for plan in plans(tmp_path/"clone") if plan.argv == slow and seen(plan)))
    assert here["changed"] == ["settings.json"] and clone["changed"] == []


def plans(repo):
    for plan_id in ledger.list_plans(repo):
        info = ledger.load_plan(repo, plan_id)["metadata"]["tallylock_plan"]
        yield ledger.Plan(repo, plan_id, info["key"], tuple(info["argv"]), info["max_attempts"], False)


def seen(plan):
    return (plan.directory/"ledger.jsonl").exists()


def test_a_line_break_in_a_name_stays_in_its_line(repo, capfd):
    name = "pro\nmpt \x1b[2K::error::.yaml"
    person(capfd, "--", *ON_SCORE)
    edit(repo/name)
    _, out, err = person(capfd, "--", *ON_SCORE)
    shown = r"'pro\nmpt \x1b[2K\x3a\x3aerror\x3a\x3a.yaml'"
    assert err == [f"tallylock: warning: {CHANGED.replace('prompt.yaml', shown)}", "the eval began"]
    assert out[-2] == AFTER.replace("prompt.yaml", shown)


def test_twenty_thousand_ignored_files_are_a_moment_and_three_names(repo, capsys, record_property):
    (repo/"logs").mkdir()
    (repo/"logs"/"readme.txt").write_text("kept")
    git(repo, "add", "logs/readme.txt")
    git(repo, "commit", "-qm", "two")
    for n in range(20000):
        (repo/"logs"/f"{n:05}.json").write_text("{}")
    plan = ledger.start_plan(repo, ON_SCORE)
    began = time.monotonic()
    assert unseen.look(plan) == {**NOTHING, "complete": False}
    print(f"20,000 ignored files, first run: {time.monotonic() - began:.2f} s")
    machine(capsys, "--", *ON_SCORE)
    time.sleep(.05)
    for n in range(20000):
        os.utime(repo/"logs"/f"{n:05}.json")
    began = time.monotonic()
    found = unseen.look(plan)
    print(f"20,000 ignored files that all changed: {time.monotonic() - began:.2f} s")
    assert found["changed_count"] == unseen.FILES and len(found["changed"]) == unseen.LISTED and not found["complete"]
    assert unseen.sentences(found)[0].startswith(
        "logs/00000.json, logs/00001.json, logs/00002.json and at least 4997 more changed since the last run and are not in git")
    assert unseen.sentences(found)[0].endswith("If your eval reads one of them, stop, and run again with --config NAME.")


def test_folders_of_tools_are_never_named_even_when_git_does_not_ignore_them(repo, capsys):
    (repo/".gitignore").write_text("")
    git(repo, "commit", "-qam", "nothing is ignored")
    machine(capsys, "--", *ON_SCORE)
    for name in (".venv/lib/a.py", "node_modules/b/package.json", ".mypy_cache/c.json", "sub/__pycache__/d.txt"):
        edit(repo/name)
    edit(repo/"environment.txt")
    assert machine(capsys, "--", *ON_SCORE)["changed"] == ["environment.txt"]


@pytest.mark.parametrize("name, named", [(".env", True), (".env.local", True), ("system_prompt", True), ("data.JSONL", True),
                                         ("picture.png", False), ("model.bin", False), ("Makefile", False)])
def test_only_files_that_look_like_text_are_named(repo, capsys, name, named):
    machine(capsys, "--", *ON_SCORE)
    edit(repo/name)
    assert machine(capsys, "--", *ON_SCORE)["changed"] == [name] * named


def test_a_file_that_was_swapped_keeps_its_old_time_and_is_still_seen(repo, capsys):
    for name in ("prompt.yaml", "other.yaml", "link.txt", "quiet.txt"):
        (repo/name).write_text(name)
    (repo/"linked.md").symlink_to("quiet.txt")
    machine(capsys, "--", *ON_SCORE)
    time.sleep(.05)
    os.replace(repo/"other.yaml", repo/"prompt.yaml")
    os.unlink(repo/"linked.md")
    (repo/"linked.md").symlink_to("link.txt")
    assert machine(capsys, "--", *ON_SCORE)["changed"] == ["linked.md", "prompt.yaml"]


def test_a_file_that_only_got_other_rights_did_not_change(repo, capsys):
    edit(repo/"notes"/"a.md")
    machine(capsys, "--", *ON_SCORE)
    time.sleep(.05)
    os.chmod(repo/"notes"/"a.md", 0o600)
    assert machine(capsys, "--", *ON_SCORE) == NOTHING


def test_changes_that_are_not_committed_are_said_and_the_record_itself_is_none(repo, capfd, capsys):
    assert machine(capsys, "--", *ON_SCORE) == NOTHING
    git(repo, "add", "-f", ".tallylock")
    git(repo, "commit", "-qm", "the record too")
    machine(capsys, "--", *ON_SCORE)
    assert machine(capsys, "--", *ON_SCORE) == NOTHING  # The ledger itself has grown now, and git tracks it.
    edit(repo/"score.txt", "0.6")
    code, out, err = person(capfd, "--", *ON_SCORE)
    assert code == 0 and err == [f"tallylock: warning: {NOT_COMMITTED}", "the eval began"] and out[-2] == NOT_COMMITTED


def test_after_a_run_that_was_killed_nobody_can_say_who_wrote_a_file(repo, capsys):
    machine(capsys, "--", *ON_SCORE)
    plan, = plans(repo)
    started.mark(plan.directory, 2)
    edit(repo/"results.txt")
    assert machine(capsys, "--", *ON_SCORE) == NOTHING
    assert ledger.aborted(repo, plan.plan_id) == 1


@pytest.mark.parametrize("fake", ["sleep 30", "exit 3", "echo unreadable; exit 0"])
def test_a_git_that_is_slow_or_fails_stops_nothing(repo, tmp_path, capsys, monkeypatch, fake):
    machine(capsys, "--", *ON_SCORE)
    edit(repo/"prompt.yaml")
    real, tools = shutil.which("git"), tmp_path/"tools"
    tools.mkdir()
    (tools/"git").write_text(f'#!/bin/sh\ncase "$*" in *--porcelain*) {fake};; esac\nexec "{real}" "$@"\n')
    (tools/"git").chmod(0o755)
    monkeypatch.setenv("PATH", f"{tools}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setattr(unseen, "SECONDS", .3)
    began = time.monotonic()
    found = machine(capsys, "--", *ON_SCORE)
    assert found["changed"] == [] and time.monotonic() - began < 15
    assert found["complete"] == fake.startswith("echo")


def test_the_words_for_several_files_are_grammatical():
    def words(*names, count=None, **more):
        found = {**NOTHING, "changed": list(names), "changed_count": count or len(names), **more}
        return re.split(r", so | If ", unseen.sentences(found)[0])[0::2]
    assert words("a.txt") == ["a.txt changed since the last run and is not in git",
                              "your eval reads it, stop, and run again with --config a.txt."]
    assert words("a.txt", "b.md") == ["a.txt and b.md changed since the last run and are not in git",
                                      "your eval reads one of them, stop, and run again with --config NAME."]
    assert words("a", "b", "c", "d")[0] == "a, b, c and 1 more changed since the last run and are not in git"
    assert words("a", "b", "c", count=9)[0] == "a, b, c and 6 more changed since the last run and are not in git"
    several = {**NOTHING, "command": ["a.py", "b.py", "c.py", "d.py", "e.py"]}
    assert unseen.sentences(several)[-1] == "2 more files of your command are not in git either."
    assert len(unseen.sentences(several)) == 4
