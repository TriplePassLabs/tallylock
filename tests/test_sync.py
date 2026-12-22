"""Every byte and every name is synced before it counts, and nothing is synced twice for no reason."""
import errno
import hashlib
import os

import pytest

from tallylock import filesystem, schema, store
from tallylock.errors import TallyLockError
from tallylock.filesystem import Directory, WriterLock
from test_ledger import Project


@pytest.fixture
def synced(monkeypatch):
    """The inodes given to fsync, in order."""
    seen, real = [], os.fsync
    def observe(fd):
        real(fd)
        seen.append(os.fstat(fd).st_ino)
    monkeypatch.setattr(os, "fsync", observe)
    return seen


def test_under_the_lock_unchanged_bytes_are_read_again_but_not_flushed_again(tmp_path, synced):
    with Directory(tmp_path) as directory, WriterLock(directory):
        directory.atomic_write("folder/file", b"durable")
        assert directory.persist_file("folder/file") == (hashlib.sha256(b"durable").hexdigest(), 7)
        del synced[:]
        assert directory.persist_file("folder/file") == (hashlib.sha256(b"durable").hexdigest(), 7)
        assert synced == []
        (tmp_path/"folder/file").write_bytes(b"changed by someone else")
        assert directory.persist_file("folder/file")[1] == 23
        assert synced == [(tmp_path/"folder/file").stat().st_ino]
        del synced[:]
        (tmp_path/"folder/other").write_bytes(b"a new name in the folder")
        directory.persist_file("folder/file")
        assert synced == [(tmp_path/"folder").stat().st_ino]


def test_what_an_earlier_process_left_unsynced_is_flushed_once_under_the_lock(tmp_path, synced):
    (tmp_path/"left/behind").mkdir(parents=True)
    (tmp_path/"left/behind/file").write_bytes(b"left behind")
    with Directory(tmp_path) as directory, WriterLock(directory):
        del synced[:]
        directory.persist_file("left/behind/file")
        directory.persist_file("left/behind/file")
    chain = [tmp_path/"left/behind/file", tmp_path/"left/behind", tmp_path/"left", tmp_path]
    assert synced[:4] == [path.stat().st_ino for path in chain]
    assert len(synced) == 5  # The fifth is the release of the lock.


def test_nothing_is_remembered_after_the_lock_or_after_a_failed_sync(tmp_path, synced, monkeypatch):
    with Directory(tmp_path) as directory:
        with WriterLock(directory):
            directory.atomic_write("file", b"durable")
        del synced[:]
        directory.persist_file("file")
        assert len(synced) == 2
        with WriterLock(directory):
            real = filesystem.sync
            def broken(fd):
                raise OSError(errno.EIO, "injected")
            monkeypatch.setattr(filesystem, "sync", broken)
            for _ in range(2):
                with pytest.raises(TallyLockError) as caught:
                    directory.persist_file("file")
                assert caught.value.code == 5
            monkeypatch.setattr(filesystem, "sync", real)
            del synced[:]
            directory.persist_file("file")
            assert len(synced) == 2


class Disk:
    """What a power cut could lose: inodes written, and folders whose names changed, since their last sync."""

    def __init__(self, monkeypatch, commit):
        self.lost, self.at_commit = set(), {}
        real = {name: getattr(os, name) for name in ("write", "link", "replace", "unlink", "mkdir", "open", "fsync")}

        def write(fd, data):
            self.lost.add(os.fstat(fd).st_ino)
            return real["write"](fd, data)

        def opened(path, flags, *args, **options):
            if flags & os.O_CREAT and options.get("dir_fd") is not None:
                self.lost.add(os.fstat(options["dir_fd"]).st_ino)
            return real["open"](path, flags, *args, **options)

        def named(name, folder):
            def change(*args, **options):
                if name == "link" and args[1] in commit:
                    self.at_commit[args[1]] = set(self.lost)
                answer = real[name](*args, **options)
                if options.get(folder) is not None:
                    self.lost.add(os.fstat(options[folder]).st_ino)
                return answer
            return change

        def synced(fd):
            real["fsync"](fd)
            self.lost.discard(os.fstat(fd).st_ino)

        for name, value in (("write", write), ("open", opened), ("fsync", synced), ("link", named("link", "dst_dir_fd")),
                            ("replace", named("replace", "dst_dir_fd")), ("unlink", named("unlink", "dir_fd")),
                            ("mkdir", named("mkdir", "dir_fd"))):
            monkeypatch.setattr(os, name, value)


def test_a_power_cut_after_a_seal_loses_nothing_the_result_names(tmp_path, monkeypatch):
    receipt, source = tmp_path/"receipt", tmp_path/"source"
    receipt.mkdir()
    (source/"nested/deeper").mkdir(parents=True)
    (source/"a.txt").write_bytes(b"a")
    (source/"nested/deeper/b.txt").write_bytes(b"b")
    disk = Disk(monkeypatch, ("seal.json", "result.json"))
    store.register(schema.default_manifest(), receipt)
    store.seal(receipt, source)
    tree = [receipt, *receipt.rglob("*")]
    assert not {path: path.stat().st_ino for path in tree if path.stat().st_ino in disk.lost}
    named = [receipt/"manifest.json", receipt/"records.jsonl", receipt/"artifacts", *(receipt/"artifacts").rglob("*")]
    assert len(named) == 7
    assert not [path for path in named if path.stat().st_ino in disk.at_commit["result.json"]]
    # The journal is the point of no return: a crash after it must find the whole stage.
    stage = [receipt/"manifest.json", receipt/".prove/staging", *(receipt/".prove/staging").rglob("*")]
    assert len(stage) == 10
    assert not [path for path in stage if path.stat().st_ino in disk.at_commit["seal.json"]]


def test_the_folder_names_of_a_plan_and_an_attempt_are_synced(tmp_path, synced):
    project = Project(tmp_path, [{"stdout": "tallylock: score=0.5\n"}])
    plan = project.plan()
    plans = plan.directory.parent
    assert {path.stat().st_ino for path in (project.repo, plans.parent, plans, plan.directory/"attempts")} <= set(synced)
    del synced[:]
    project.run(plan)
    assert (plan.directory/"attempts").stat().st_ino in synced


def test_one_attempt_needs_few_flushes(tmp_path, synced):
    project = Project(tmp_path, [{"stdout": "tallylock: score=0.5\n"}] * 2)
    plan = project.plan()
    project.run(plan)
    del synced[:]
    project.run(plan)
    # 0.2.0 needed 168 for the same attempt.
    assert len(synced) <= 60
