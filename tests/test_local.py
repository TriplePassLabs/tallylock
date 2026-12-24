"""The small file beside a record: what only this folder knows about its runs, and that nothing needs it."""
from datetime import datetime, timedelta, timezone
import json
import os
import shutil
import signal

import pytest

from tallylock import canonical, folder, ledger, ledgerstore, local, receipt, registry, stamps, started, tally
from tallylock.filesystem import read_regular
from test_import_cli import call, deepeval_run, repo  # noqa: F401 - repo is a fixture
from test_ledger import Project
from test_stamps import SCORE, attempts, service  # noqa: F401 - service is a fixture
from test_started import finish, kill_during_the_command, program  # noqa: F401 - program is a fixture


def read(project, plan):
    return json.loads((project.repo/".tallylock/local"/f"{plan.plan_id}.json").read_bytes())


def entries(project, plan):
    return ledger._read(project.repo, plan.plan_id)[0]


def now():
    return datetime.now(timezone.utc).replace(microsecond=0)


def test_a_run_leaves_its_start_and_what_was_asked_beside_the_record(tmp_path, service):
    project = Project(tmp_path, [SCORE] * 3)
    plan = project.plan()
    assert read(project, plan) == {"format": "tallylock.local.v1", "plan_id": plan.plan_id, "plan_number": 1, "new_record": False,
                                   "runs": {}}
    before = now()
    project.run(plan)
    attempts(project, plan, 1, tsas=[service.url("good")])
    attempts(project, plan, 1, anchor=True, tsas=[service.url("good")], calendar_submit=lambda *_, **__: 1/0)
    after, note = now(), read(project, plan)
    assert set(note["runs"]) == {"1", "2", "3"}
    for entry in entries(project, plan):
        item = note["runs"][str(entry["seq"])]
        assert set(item) == {"receipt_id", "started_at", "asked", "environment"} and item["receipt_id"] == entry["receipt_id"]
        assert before <= datetime.strptime(item["started_at"], "%Y-%m-%dT%H:%M:%S%z") <= after
    assert [note["runs"][seq]["asked"] for seq in "123"] == [
        {"calendars": False, "services": []}, {"calendars": False, "services": ["127.0.0.1"]},
        {"calendars": True, "services": ["127.0.0.1"]}]
    assert canonical.dumps(note) == (project.repo/".tallylock/local"/f"{plan.plan_id}.json").read_bytes()
    # In the folder of the record nothing is new. Older versions refuse to merge a record with a file that they do not know.
    assert {path.name for path in plan.directory.iterdir()} <= {"manifest.json", "ledger.jsonl", "attempts", "run.lock", stamps.PENDING_FILE,
                                                                "ledger-head-2.127.0.0.1.tsr", "ledger-head-3.127.0.0.1.tsr"}


def test_the_start_is_the_moment_before_the_command_and_not_after_it(tmp_path, monkeypatch):
    project = Project(tmp_path, [SCORE])
    plan, real = project.plan(), ledger.command.run
    ended = []

    def late(*args, **options):
        found = real(*args, **options)
        monkeypatch.setattr(local, "now", lambda: datetime(2030, 1, 1, tzinfo=timezone.utc))
        ended.append(found)
        return found
    monkeypatch.setattr(ledger.command, "run", late)
    project.run(plan)
    assert ended and local.runs(project.repo, plan.plan_id, entries(project, plan))[1]["started_at"] < "2030"


def test_a_run_that_was_killed_keeps_its_start(program):
    repo, start = program
    before = now()
    kill_during_the_command(repo, start)
    after = now()
    finish(start("refresh", "--json"), 0)
    plan_id, = ledger.list_plans(repo)
    entry, = ledger._read(repo, plan_id)[0]
    item = local.runs(repo, plan_id, [entry])[1]
    assert entry["outcome"] == "aborted" and before <= local.when(item) <= after
    assert item["asked"] == {"calendars": False, "services": []} and item["environment"] is None


def test_what_a_killed_run_asked_for_is_kept_too(tmp_path, monkeypatch):
    project = Project(tmp_path, [SCORE])
    plan = project.plan()
    stamps.Pending(plan.directory).want(1, True, ["freetsa.org"])
    ledger.started.mark(plan.directory, 1)
    monkeypatch.setattr(local, "now", lambda: datetime(2030, 1, 1, tzinfo=timezone.utc))
    assert ledger.recover(project.repo, plan.plan_id)["recovered"] == [1]
    item = read(project, plan)["runs"]["1"]
    assert item["asked"] == {"calendars": True, "services": ["freetsa.org"]} and item["started_at"] < "2030"


@pytest.fixture
def in_time():
    """A read without an end fails its test and does not hold up the others."""
    def late(*_):
        raise AssertionError("this waits")
    before = signal.signal(signal.SIGALRM, late)
    signal.alarm(20)
    yield
    signal.alarm(0)
    signal.signal(signal.SIGALRM, before)


def replace(path, how):
    """Put something that is no regular file in its place."""
    whole = path.read_bytes()
    path.unlink()
    if how == "a pipe":
        os.mkfifo(path)
    elif how == "a link to a device":
        path.symlink_to("/dev/zero")
    else:
        path.with_name("kept").write_bytes(whole)
        path.symlink_to("kept")


def damage(path, how):
    if how in ("a pipe", "a link to a device", "a link"):
        replace(path, how)
    elif how == "gone":
        path.unlink()
    elif how == "a folder in its place":
        path.unlink()
        path.mkdir()
    elif how == "another record":
        path.write_bytes(path.read_bytes().replace(path.stem.encode(), b"0" * 64))
    else:
        path.write_bytes({"empty": b"", "no JSON": b"{", "a list": b"[]", "another format": path.read_bytes().replace(b"local.v1", b"local.v2"),
                          "no runs": path.read_bytes().replace(b'"runs"', b'"walks"'),
                          "runs that are none": b'{"format":"tallylock.local.v1","new_record":true,"plan_id":"%s","plan_number":1,"runs":[1]}'
                                                % path.stem.encode(),
                          "no number": path.read_bytes().replace(b'"plan_number":1', b'"plan_number":"1"')}[how])


HOW = ["gone", "a folder in its place", "another record", "empty", "no JSON", "a list", "another format", "no runs", "runs that are none",
       "no number", "a pipe", "a link to a device", "a link"]


@pytest.mark.parametrize("how", HOW)
def test_no_command_needs_the_file(tmp_path, how, in_time):
    project = Project(tmp_path, [SCORE] * 3)
    plan = project.plan()
    for _ in range(2):
        project.run(plan)
    path = project.repo/".tallylock/local"/f"{plan.plan_id}.json"
    whole = receipt.build(project.repo, plan.plan_id)[0]
    damage(path, how)
    assert local.read(project.repo, plan.plan_id) is None and local.runs(project.repo, plan.plan_id, entries(project, plan)) == {}
    assert receipt.build(project.repo, plan.plan_id)[0] == whole
    assert [(row["last_run_at"], row["attempts"]) for row in folder.listed(project.repo)[0]["plans"]] == [(None, 2)]
    # The next run goes on in the same record and keeps what it knows.
    assert project.plan().plan_id == plan.plan_id and project.run(plan)["seq"] == 3
    if how != "a folder in its place":
        assert set(read(project, plan)["runs"]) == {"3"} and read(project, plan)["new_record"] is False and not path.is_symlink()


def test_a_file_is_read_whole_or_not_at_all(tmp_path):
    (tmp_path/"file").write_bytes(b"12345")
    (tmp_path/"link").symlink_to("file")
    assert [read_regular(tmp_path/"file", limit) for limit in (4, 5, 6)] == [None, b"12345", b"12345"]
    assert read_regular(tmp_path/"link", 5, follow=True) == b"12345" and read_regular(tmp_path, 5) is None
    with pytest.raises(OSError):
        read_regular(tmp_path/"link", 5)


def test_a_file_over_the_limit_is_not_read(tmp_path, monkeypatch):
    project = Project(tmp_path, [SCORE])
    plan = project.plan()
    size = (project.repo/".tallylock/local"/f"{plan.plan_id}.json").stat().st_size
    for limit, known in ((size, True), (size - 1, False)):
        monkeypatch.setattr(local, "_LIMIT", limit)
        assert (local.read(project.repo, plan.plan_id) is not None) == known


@pytest.mark.parametrize("how", ["a pipe", "a link to a device"])
def test_nobody_waits_for_a_ledger_that_is_no_file(tmp_path, how, in_time):
    """0.3.5 waited too."""
    project = Project(tmp_path, [SCORE] * 2)
    plans = [project.plan(new_record=True) for _ in range(2)]
    for plan in plans:
        project.run(plan)
    replace(plans[0].directory/"ledger.jsonl", how)
    with pytest.raises(ledger.LedgerError, match="the ledger cannot be read as a file") as found:
        ledger.verify_ledger(project.repo, plans[0].plan_id)
    assert found.value.kind == "malformed" and started._listed(plans[0].directory) == 0 and started._listed(plans[1].directory) == 1
    assert [row["state"] for row in tally.repo_summary(project.repo)["plans"]] == ["invalid", "valid"]
    assert folder.newest_first(project.repo, ledger.list_plans(project.repo))[-1] == plans[0].plan_id
    # The list of stamps that a record waits for is read in the same way.
    os.mkfifo(plans[1].directory/stamps.PENDING_FILE)
    assert stamps.Pending(plans[1].directory).heads == {} and ledger.wanted_stamps(project.repo, plans[1].plan_id) == (False, False)


def test_a_ledger_behind_a_link_counts_as_before(tmp_path):
    project = Project(tmp_path, [SCORE] * 2)
    plan = project.plan()
    project.run(plan)
    replace(plan.directory/"ledger.jsonl", "a link")
    assert ledger.verify_ledger(project.repo, plan.plan_id)["entries"] == 1 == started._listed(plan.directory)


def test_a_folder_that_cannot_be_written_does_not_stop_a_run(tmp_path, monkeypatch):
    project = Project(tmp_path, [SCORE] * 2)
    (project.repo/".tallylock").mkdir()
    (project.repo/".tallylock/local").write_text("a file")
    plan = project.plan()
    assert project.run(plan)["seq"] == 1 and local.read(project.repo, plan.plan_id) is None
    os.unlink(project.repo/".tallylock/local")
    monkeypatch.setattr(local, "_write", lambda *_: (_ for _ in ()).throw(OSError(28, "No space left on device")))
    assert project.run(plan)["seq"] == 2 and local.read(project.repo, plan.plan_id) is None


def test_an_entry_speaks_only_for_the_run_whose_receipt_it_names(tmp_path):
    project = Project(tmp_path, [SCORE] * 2)
    plan = project.plan()
    for _ in range(2):
        project.run(plan)
    listed, note = entries(project, plan), read(project, plan)
    assert set(local.runs(project.repo, plan.plan_id, listed)) == {1, 2}
    note["runs"]["2"]["receipt_id"] = "0" * 64  # As after an older version recorded another run 2 in this folder.
    note["runs"]["3"] = note["runs"]["1"]
    path = project.repo/".tallylock/local"/f"{plan.plan_id}.json"
    path.write_bytes(canonical.dumps(note))
    assert set(local.runs(project.repo, plan.plan_id, listed)) == {1}
    path.write_bytes(canonical.dumps({**note, "runs": {"1": 5, "2": None}}))
    assert local.runs(project.repo, plan.plan_id, listed) == {}


@pytest.mark.parametrize("started_at", [None, 5, "", "yesterday", "2026-13-01T00:00:00Z", "2026-12-01 00:00:00"])
def test_a_time_that_cannot_be_read_is_no_time(started_at):
    assert local.when({"started_at": started_at}) is None
    assert local.when({"started_at": "2026-12-01T00:00:00Z"}) == datetime(2026, 12, 1, tzinfo=timezone.utc)


def test_it_never_leaves_with_a_receipt_a_bundle_or_an_entry(tmp_path):
    project = Project(tmp_path, [SCORE] * 2)
    plan = project.plan()
    for _ in range(2):
        project.run(plan)
    start = read(project, plan)["runs"]["2"]["started_at"]
    registry.export(project.repo, plan.plan_id, tmp_path/"bundle")
    meta = {"source": "tallylock", "trust": "declared", "title": "An eval", "submitted_by": "me"}
    registry.add_entry(tmp_path/"files", project.repo, plan.plan_id, meta)
    registry.add_entry(tmp_path/"folders", project.repo, plan.plan_id, meta, folder=True)
    data = [path.read_bytes() for name in ("bundle", "files", "folders") for path in (tmp_path/name).rglob("*") if path.is_file()]
    assert data and not [path for name in ("bundle", "files", "folders") for path in (tmp_path/name).rglob("local")]
    assert not [item for item in [*data, receipt.build(project.repo, plan.plan_id)[0]] if local.FORMAT.encode() in item or start.encode() in item]


def two_folders(tmp_path, runs=2):
    """A folder with a record, and a copy of it as it was after the first run."""
    project = Project(tmp_path, [SCORE] * (runs + 1))
    plan = project.plan()
    project.run(plan)
    shutil.copytree(project.repo, tmp_path/"copy", ignore=shutil.ignore_patterns("run.lock"))
    for _ in range(runs - 1):
        project.run(plan)
    return project, plan, tmp_path/"copy"


def test_a_merge_takes_along_what_is_kept_about_the_runs_it_adds(tmp_path):
    project, plan, copy = two_folders(tmp_path)
    ours, theirs = local.read(copy, plan.plan_id), read(project, plan)
    assert set(ours["runs"]) == {"1"}
    assert ledgerstore.merge(project.repo, copy, check=False)["plans"][0]["attempts_added"] == ["run-2"]
    assert local.read(copy, plan.plan_id) == theirs
    (tmp_path/"new").mkdir()
    ledgerstore.merge(project.repo, tmp_path/"new")
    assert local.read(tmp_path/"new", plan.plan_id) == theirs
    # What the folder knows already stays, and a folder without the file changes nothing.
    own = {**theirs, "new_record": True, "runs": {"1": {**theirs["runs"]["1"], "started_at": "2020-01-01T00:00:00Z"}}}
    (copy/".tallylock/local"/f"{plan.plan_id}.json").write_bytes(canonical.dumps(own))
    ledgerstore.merge(project.repo, copy)
    assert local.read(copy, plan.plan_id) == {**own, "runs": {**theirs["runs"], **own["runs"]}}
    shutil.rmtree(project.repo/".tallylock/local")
    ledgerstore.merge(project.repo, copy)
    assert set(local.read(copy, plan.plan_id)["runs"]) == {"1", "2"}


def test_a_check_writes_nothing_and_a_redacted_store_gets_no_such_file(tmp_path):
    project, plan, copy = two_folders(tmp_path)
    for path in (copy/".tallylock/local", project.repo/".tallylock/local"):
        assert path.is_dir()
    shutil.rmtree(copy/".tallylock/local")
    assert ledgerstore.merge(project.repo, copy, check=True)["code"] == 0
    assert not (copy/".tallylock/local").exists()
    (tmp_path/"store").mkdir()
    ledgerstore.merge(project.repo, tmp_path/"store", redact=True)
    assert sorted(path.name for path in (tmp_path/"store/.tallylock").iterdir()) in (["plans"], ["plans", "staging"])
    # Neither does what is already there stand in the way of the next check.
    ledgerstore.merge(project.repo, copy)
    assert ledgerstore.merge(copy, project.repo, check=True)["code"] == 0


def test_nothing_is_written_through_a_link(tmp_path):
    project, plan, copy = two_folders(tmp_path, 3)
    shutil.rmtree(copy/".tallylock/local")
    (tmp_path/"elsewhere").mkdir()
    (copy/".tallylock/local").symlink_to(tmp_path/"elsewhere")
    ledgerstore.merge(project.repo, copy)
    project.repo = copy
    assert project.run(project.plan())["seq"] == 4
    assert not list((tmp_path/"elsewhere").iterdir()) and ledger.verify_ledger(copy, plan.plan_id)["entries"] == 4


def test_two_runs_on_different_days_keep_their_days(tmp_path, monkeypatch):
    project = Project(tmp_path, [SCORE] * 2)
    plan, first = project.plan(), datetime(2026, 12, 2, 9, 30, 15, 999, tzinfo=timezone.utc)
    for moment in (first, first + timedelta(days=21)):
        monkeypatch.setattr(local, "now", lambda moment=moment: moment)
        project.run(plan)
    found = local.runs(project.repo, plan.plan_id, entries(project, plan))
    assert [local.when(found[seq]) for seq in (1, 2)] == [first.replace(microsecond=0), first.replace(microsecond=0) + timedelta(days=21)]


def test_the_import_command_keeps_it_too(repo, capsys):
    (repo/"run1.json").write_bytes(deepeval_run({"c1": 1, "c2": 0}))
    before = now()
    _, report = call(capsys, "import", "deepeval-test-run-v1", str(repo/"run1.json"), "--lock", str(repo/"lock.json"), "--no-anchor", "--no-tsa")
    item = local.runs(repo/"repo", report["plan_id"], ledger._read(repo/"repo", report["plan_id"])[0])[1]
    assert before <= local.when(item) <= now() and item["asked"] == {"calendars": False, "services": []}
