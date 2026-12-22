"""An attempt that was started and never recorded is counted by the next run and named until then."""
import json
import os
import random
import re
import shutil
import signal
import subprocess
import time

import pytest

from tallylock import canonical, ledger, started
from tallylock.errors import TallyLockError
from tallylock.imports import lock as locks
from portable import HANG
from test_import_cli import deepeval_run
from test_every_attempt import ENVIRONMENT, Eval, intact, program, tallylock  # noqa: F401 - program is a fixture
from test_stamps import lines, until


# The command runs until the file `go` is there, so no test depends on how long a step takes. If a test fails, it ends by
# itself after a while.
WAIT = f"n=0; until [ -e go ] || [ $n -gt {HANG * 10} ]; do n=$((n+1)); sleep .05; done"
SLOW = ["--", "sh", "-c", f'echo "tallylock: score=0.1"; echo x >> ran; {WAIT}']


def plan_of(repo):
    return next((repo/".tallylock/plans").iterdir())


def finish(child, code=None):
    out, err = child.communicate(timeout=HANG)
    assert code is None or child.returncode == code, (child.returncode, out, err)
    return out, err.decode()


def kill_during_the_command(repo, start):
    child = start("run", "--json", "--no-anchor", *SLOW)
    until(lambda: (repo/"ran").exists() and (repo/"ran").read_text())
    child.kill()
    finish(child, -signal.SIGKILL)
    (repo/"go").touch()


def test_a_killed_run_is_counted_under_its_own_number_by_the_next_run(program):
    repo, start = program
    kill_during_the_command(repo, start)
    assert lines(repo) == 0
    note = canonical.loads((plan_of(repo)/started.FILE).read_bytes())
    assert set(note) == {"format", "seq", "attempt_id", "started_at"}
    assert (note["format"], note["seq"], note["attempt_id"]) == (started.FORMAT, 1, "run-1")
    assert re.fullmatch(r"20\d\d-\d\d-\d\dT\d\d:\d\d:\d\dZ", note["started_at"])
    out, _ = finish(start("run", "--json", "--no-anchor", *SLOW), 0)
    report = json.loads(out)
    assert (report["seq"], report["recovered"], report["outcome"]) == (2, [1], "completed")
    first, second = (json.loads(line) for line in (plan_of(repo)/"ledger.jsonl").read_bytes().splitlines())
    assert (first["seq"], first["outcome"], first["exit_code"], first["score"]) == (1, "aborted", started.EXIT_CODE, None)
    assert first["format"] == ledger.RECOVERED_FORMAT and second["outcome"] == "completed"
    result = json.loads((plan_of(repo)/"attempts/run-1/result.json").read_bytes())
    assert result["reason"] == started.REASON and result["inventory"] == {}
    assert not (plan_of(repo)/started.FILE).exists() and not list((repo/".tallylock/staging").iterdir())
    intact(repo, plan_of(repo).name, 2)


def test_reading_commands_name_it_and_write_nothing(program):
    repo, start = program
    finish(start("run", "--json", "--no-anchor", "--", "true"), 0)
    kill_during_the_command(repo, start)
    lost = next(path for path in (repo/".tallylock/plans").iterdir() if (path/started.FILE).exists())
    before = {path: path.stat().st_mtime_ns for path in (repo/".tallylock").rglob("*")}
    text = f"Attempt 1 of plan {lost.name[:8]} was started and never recorded"
    for mode in ("--json", "--human"):
        out, err = finish(start("score", mode), 0)
        assert text in err and b"never recorded" not in out
    claim = json.loads(finish(start("score", "--json"))[0])["claim"]
    assert text in finish(start("check", "--json", claim), 0)[1]
    for form in ("receipt", "bundle", "intoto"):
        out, _ = finish(start("export", "--json", lost.name[:8], "--format", form, "--out", str(repo.parent/form)), 3)
        assert text in json.loads(out)["errors"][0]["message"] and not (repo.parent/form).exists()
    (repo.parent/"store").mkdir()
    out, _ = finish(start("merge-ledger", "--json", "--from", str(repo), "--into", str(repo.parent/"store")), 3)
    assert text in out.decode() and not list((repo.parent/"store").rglob("ledger.jsonl"))
    assert {path: path.stat().st_mtime_ns for path in (repo/".tallylock").rglob("*")} == before


def test_a_run_in_progress_is_called_that(program):
    repo, start = program
    child = start("run", "--json", "--no-anchor", *SLOW)
    until(lambda: (repo/"ran").exists() and (repo/"ran").read_text())
    text = "is running now. It is not counted yet."
    assert text in finish(start("score", "--json"), 0)[1]
    out, _ = finish(start("export", "--json", plan_of(repo).name[:8], "--format", "receipt", "--out", "r.json"), 3)
    assert text in json.loads(out)["errors"][0]["message"]
    (repo/"go").touch()
    finish(child, 0)
    assert "Attempt" not in finish(start("score", "--json"), 0)[1]


def test_a_killed_import_run_is_counted_and_the_import_row_stays_consistent(program):
    repo, start = program
    lock = locks.build("deepeval-test-run-v1", ["c1"], "golden", {"conditions": [
        {"name": "Exact Match", "source": "any", "test": ">=", "value": "1"}]})
    (repo/"lock.json").write_bytes(canonical.dumps(lock))
    (repo/"ready.json").write_bytes(deepeval_run({"c1": 1}))
    run = ["run", "--json", "--no-anchor", "--lock", "lock.json", "--import", "deepeval-test-run-v1:export.json", "--", "sh",
           "-c", f"cat ready.json > export.json; echo x >> ran; {WAIT}"]
    child = start(*run)
    until(lambda: (repo/"ran").exists())
    child.kill()
    finish(child)
    (repo/"go").touch()
    report = json.loads(finish(start(*run), 0)[0])
    assert (report["seq"], report["recovered"], report["outcome"]) == (2, [1], "completed")
    checked = intact(repo, report["plan_id"], 2)
    assert (checked["import"]["state"], checked["claim"]["state"]) == ("consistent", "match")


def test_refresh_records_it_too(program):
    repo, start = program
    kill_during_the_command(repo, start)
    finish(start("refresh", "--json"))
    assert lines(repo) == 1 and not (plan_of(repo)/started.FILE).exists()
    intact(repo, plan_of(repo).name, 1)


def test_a_run_that_was_saved_but_not_listed_keeps_its_outcome(program):
    repo, start = program
    for _ in range(2):
        finish(start("run", "--json", "--no-anchor", "--", "true"), 0)
    # Stopped between the complete receipt and the ledger line.
    book = plan_of(repo)/"ledger.jsonl"
    listed = book.read_bytes().splitlines(keepends=True)
    book.write_bytes(listed[0])
    started.mark(plan_of(repo), 2)
    assert started.notice(plan_of(repo)).endswith("The next tallylock run counts it, and so does tallylock refresh.")
    error = json.loads(finish(start("score", "--json"), 2)[0])["errors"][0]["message"]
    assert error.startswith("sealed attempt run-2 is missing") and "tallylock refresh" in error
    finish(start("refresh", "--json"))
    first, second = (json.loads(line) for line in book.read_bytes().splitlines())
    assert (second["seq"], second["outcome"], second["exit_code"]) == (2, "completed", 0)
    intact(repo, plan_of(repo).name, 2)


def test_random_kills_never_make_a_run_vanish(program):
    repo, start = program
    count = lambda: (repo/"ran").read_text().count("x") if (repo/"ran").exists() else 0  # noqa: E731
    for number in range(8):
        before = count()
        child = start("run", "--json", "--no-anchor", "--repeat", "4", "--", "sh", "-c", "echo x >> ran; sleep .2")
        until(lambda: count() > before)
        time.sleep(random.Random(number).uniform(0, .8))
        child.kill()
        finish(child)
    finish(start("refresh", "--json"))
    ran = count()
    # A kill between the note and the start of the command counts a run that never began. None is missing.
    assert ran <= lines(repo) <= ran + 8 and ran >= 8
    intact(repo, plan_of(repo).name, lines(repo))
    assert not list((repo/".tallylock/staging").iterdir())


def test_a_command_that_never_started_leaves_no_note(tmp_path):
    project = Eval(tmp_path, "")
    project.argv = ["no-such-program"]
    with pytest.raises(TallyLockError, match="cannot start"):
        project.run()
    directory = project.plan().directory
    assert not (directory/started.FILE).exists() and started.notice(directory) is None


@pytest.fixture
def plan(tmp_path):
    directory = tmp_path/"repo/.tallylock/plans"/("ab" * 32)
    directory.mkdir(parents=True)
    return directory


def test_the_note_returns_the_start_by_the_clock_of_the_plan_folder(plan):
    before = time.time_ns()
    when = started.mark(plan, 7)
    assert when == (plan/"run.lock").stat().st_mtime_ns and abs(when - before) < 60 * 10**9
    (plan/"later").write_bytes(b"x")
    assert (plan/"later").stat().st_mtime_ns >= when
    assert started.read(plan)["seq"] == 7 and started.unrecorded(plan) == (7, False)
    (plan/"ledger.jsonl").write_bytes(b"{}\n" * 7)
    assert started.unrecorded(plan) is None
    started.clear(plan)
    started.clear(plan)
    assert started.read(plan) is None and started.notice(plan) is None


NOTE = {"format": started.FORMAT, "seq": 7, "attempt_id": "run-7", "started_at": "2026-12-22T10:00:00Z"}


@pytest.mark.parametrize("data", [b"", b"[]", b'{"seq":1}', b"\xff", *(canonical.dumps({**NOTE, **change}) for change in (
    {"seq": 0}, {"seq": 8}, {"more": 1}, {"format": "tallylock.run-started.v2"}, {"started_at": " " * 5000}))])
def test_a_damaged_note_is_an_error_that_says_what_to_do(plan, data):
    (plan/started.FILE).write_bytes(data)
    for reader in (started.read, started.unrecorded, started.notice):
        with pytest.raises(TallyLockError) as caught:
            reader(plan)
        for part in (str(plan/started.FILE), "it is damaged", "an attempt may be missing", "then delete the file"):
            assert part in caught.value.message
        assert caught.value.code == 5


@pytest.mark.skipif(os.getuid() == 0, reason="root may read every file")
def test_a_note_that_may_not_be_read_is_an_error_too(plan):
    started.mark(plan, 1)
    (plan/started.FILE).chmod(0)
    with pytest.raises(TallyLockError, match="Permission denied.*Make the file readable"):
        started.read(plan)


def test_a_damaged_note_stops_every_command_until_it_is_settled(program):
    repo, start = program
    finish(start("run", "--json", "--no-anchor", "--", "true"), 0)
    (plan_of(repo)/started.FILE).write_bytes(b"{")
    claim = ["check", "--json", "best 1 of 1"]
    for arguments in (["run", "--json", "--no-anchor", "--", "true"], ["refresh", "--json"], ["score", "--json"], claim,
                      ["export", "--json", plan_of(repo).name[:8], "--format", "receipt", "--out", "r.json"]):
        out, _ = finish(start(*arguments), 5)
        assert "an attempt may be missing from the ledger" in json.loads(out)["errors"][0]["message"], arguments
    assert lines(repo) == 1
    (plan_of(repo)/started.FILE).unlink()
    finish(start("run", "--json", "--no-anchor", "--", "true"), 0)


def test_a_note_far_ahead_of_the_ledger_is_named_and_kept(tmp_path):
    project = Eval(tmp_path, "")
    directory = project.plan().directory
    project.run(outputs=None)
    started.mark(directory, 5)
    with pytest.raises(TallyLockError, match="Attempt 5 .* ends with attempt 1. An older .tallylock") as refused:
        project.run(outputs=None)
    assert started.notice(directory) == refused.value.message  # Someone who only looks gets the same answer.
    assert started.read(directory)["seq"] == 5
    (directory/started.FILE).unlink()
    assert project.run(outputs=None)["seq"] == 2


def git(folder, *arguments):
    who = ["-c", "user.name=a", "-c", "user.email=a@example.invalid", "-c", "commit.gpgsign=false"]
    done = subprocess.run(["git", *who, *arguments], cwd=folder, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="worker image has no git binary")


@needs_git
def test_the_note_is_in_the_git_folder_that_git_names(tmp_path, monkeypatch):
    for name in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(name)
    main, linked, bare, tree = (tmp_path/name for name in ("main", "linked", "bare.git", "tree"))
    git(tmp_path, "init", "-q", str(main))
    git(main, "commit", "-q", "--allow-empty", "-m", "one")
    git(main, "worktree", "add", "-q", str(linked))
    git(tmp_path, "clone", "-q", str(main), str(tmp_path/"part"))
    git(main, "-c", "protocol.file.allow=always", "submodule", "--quiet", "add", str(tmp_path/"part"), "sub")
    folders = [main, linked, main/"sub"]
    for repo in folders:
        found = started._git_folder(repo)
        assert os.path.samefile(found, git(repo, "rev-parse", "--absolute-git-dir"))
        directory = repo/".tallylock/plans"/("cd" * 32)
        directory.mkdir(parents=True)
        started.mark(directory, 1)
        assert (found/"tallylock"/f"{directory.name}.json").is_file() and not (directory/started.FILE).exists()
    started.clear(folders[0]/".tallylock/plans"/("cd" * 32))
    assert [started.read(repo/".tallylock/plans"/("cd" * 32)) is None for repo in folders] == [True, False, False]
    # A folder inside a repository, such as an exported bundle, has no git folder of its own.
    assert started._git_folder(main/".tallylock") is None
    git(tmp_path, "init", "-q", "--bare", str(bare))
    tree.mkdir()
    monkeypatch.setenv("GIT_DIR", str(bare))
    monkeypatch.setenv("GIT_WORK_TREE", str(tree))
    assert os.path.samefile(started._git_folder(tree), bare) and started._git_folder(tmp_path) is None


@needs_git
def test_a_commit_in_the_middle_of_a_run_does_not_carry_the_note_into_a_clone(program):
    repo, start = program
    git(repo, "init", "-q")
    child = start("run", "--json", "--no-anchor", *SLOW)
    until(lambda: (repo/"ran").exists() and (repo/"ran").read_text())
    name = plan_of(repo).name
    assert (repo/".git/tallylock"/f"{name}.json").is_file()
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "In the middle")
    git(repo.parent, "clone", "-q", str(repo), "clone")
    clone = repo.parent/"clone"
    assert started.notice(clone/".tallylock/plans"/name) is None
    (clone/"go").touch()
    done = subprocess.run(tallylock(repo, "run", "--json", "--no-anchor", *SLOW), cwd=clone, env=ENVIRONMENT, capture_output=True)
    report = json.loads(done.stdout)
    assert (done.returncode, report["seq"], report["recovered"], report["outcome"]) == (0, 1, [], "completed")
    (repo/"go").touch()
    finish(child, 0)
    assert lines(repo) == lines(clone) == 1 and not list((repo/".git/tallylock").iterdir())
    intact(clone, name, 1)


@needs_git
@pytest.mark.skipif(os.getuid() == 0, reason="root may write everywhere")
def test_a_git_folder_that_cannot_be_written_does_not_stop_the_run(program):
    repo, start = program
    git(repo, "init", "-q")
    (repo/".git").chmod(0o555)
    try:
        kill_during_the_command(repo, start)
        assert started.unrecorded(plan_of(repo)) == (1, False) and (plan_of(repo)/started.FILE).exists()
    finally:
        (repo/".git").chmod(0o755)
    report = json.loads(finish(start("run", "--json", "--no-anchor", *SLOW), 0)[0])
    assert (report["seq"], report["recovered"]) == (2, [1])
    assert not (plan_of(repo)/started.FILE).exists() and not list((repo/".git/tallylock").iterdir())


def test_nothing_runs_when_the_note_cannot_be_written(tmp_path, monkeypatch):
    project = Eval(tmp_path, "open('ran', 'w')")

    def full(path, data, **_):
        raise OSError(28, "No space left on device")
    project.plan()
    monkeypatch.setattr(started, "write_file", full)
    with pytest.raises(TallyLockError, match="Nothing was run, because .* cannot be written: No space left"):
        project.run()
    assert not (project.repo/"out/ran").exists() and not (project.repo/"ran").exists()


def test_staging_folders_of_other_live_runs_stay(tmp_path):
    project = Eval(tmp_path, "")
    plan = project.plan()
    staging = project.repo/".tallylock/staging"
    names = [f"{plan.plan_id[:16]}-{'a' * 32}", f"{'b' * 16}-{'c' * 32}", "d" * 32, f"merge-{'e' * 32}"]
    for name in names:
        (staging/name).mkdir(parents=True)
    project.run(outputs=None)
    assert sorted(path.name for path in staging.iterdir()) == sorted([names[1], names[3]])
    # A folder without a plan in its name is from 0.2. It stays while any plan has a live run.
    other = ledger.start_plan(project.repo, ["other"], git=project.git)
    (staging/names[2]).mkdir()
    with ledger._lock(other.directory):
        project.run(outputs=None)
        assert (staging/names[2]).exists()
    project.run(outputs=None)
    assert not (staging/names[2]).exists()
