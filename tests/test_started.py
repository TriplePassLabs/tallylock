"""An attempt that was started and never recorded is counted by the next run and named until then."""
import json
import random
import re
import signal
import time

import pytest

from tallylock import canonical, ledger, started
from tallylock.errors import TallyLockError
from test_every_attempt import ENVIRONMENT, Eval, intact, program  # noqa: F401 - program is a fixture
from test_stamps import lines, until


SLOW = ["--", "sh", "-c", 'echo "tallylock: score=0.1"; echo x >> ran; sleep ${WAIT:-60}']


def plan_of(repo):
    return next((repo/".tallylock/plans").iterdir())


def finish(child, code=None):
    out, err = child.communicate(timeout=60)
    assert code is None or child.returncode == code, (child.returncode, out, err)
    return out, err.decode()


def kill_during_the_command(repo, start):
    child = start("run", "--json", "--no-anchor", *SLOW)
    until(lambda: (repo/"ran").exists() and (repo/"ran").read_text())
    child.kill()
    finish(child, -signal.SIGKILL)


@pytest.fixture
def quick(monkeypatch):
    """A command that outlives its TallyLock ends by itself soon."""
    monkeypatch.setitem(ENVIRONMENT, "WAIT", "3")


def test_a_killed_run_is_counted_under_its_own_number_by_the_next_run(program, quick):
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


def test_reading_commands_name_it_and_write_nothing(program, quick):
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


def test_a_run_in_progress_is_called_that(program, quick):
    repo, start = program
    child = start("run", "--json", "--no-anchor", *SLOW)
    until(lambda: (repo/"ran").exists() and (repo/"ran").read_text())
    text = "is running now. It is not counted yet."
    assert text in finish(start("score", "--json"), 0)[1]
    out, _ = finish(start("export", "--json", plan_of(repo).name[:8], "--format", "receipt", "--out", "r.json"), 3)
    assert text in json.loads(out)["errors"][0]["message"]
    finish(child, 0)
    assert "Attempt" not in finish(start("score", "--json"), 0)[1]


def test_refresh_records_it_too(program, quick):
    repo, start = program
    kill_during_the_command(repo, start)
    finish(start("refresh", "--json"))
    assert lines(repo) == 1 and not (plan_of(repo)/started.FILE).exists()
    intact(repo, plan_of(repo).name, 1)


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
    time.sleep(.5)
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


def test_the_note_returns_the_time_of_the_volume_and_ignores_what_is_not_ours(tmp_path):
    before = time.time_ns()
    when = started.mark(tmp_path, 7)
    assert when == (tmp_path/started.FILE).stat().st_mtime_ns and abs(when - before) < 60 * 10**9
    assert started.read(tmp_path)["seq"] == 7 and started.unrecorded(tmp_path) == (7, False)
    (tmp_path/"ledger.jsonl").write_bytes(b"{}\n" * 7)
    assert started.unrecorded(tmp_path) is None
    for data in (b"", b"[]", b'{"seq":1}', canonical.dumps({**started.read(tmp_path), "seq": 0}),
                 canonical.dumps({**started.read(tmp_path), "more": 1}) if started.read(tmp_path) else b""):
        (tmp_path/started.FILE).write_bytes(data)
        assert started.read(tmp_path) is None and started.notice(tmp_path) is None
        started.mark(tmp_path, 7)
    started.clear(tmp_path)
    started.clear(tmp_path)
    assert started.read(tmp_path) is None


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
