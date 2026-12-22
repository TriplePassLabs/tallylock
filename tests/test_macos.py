"""What differs between Linux and macOS: links in /, full flushes, Finder files, certificates and git."""
import errno
import os
from pathlib import Path
import ssl
import stat
import sys
from types import SimpleNamespace

import pytest

from tallylock import _http, canonical, cli, filesystem, ledger, ledgerstore, registry, schema, store, verify
from tallylock.errors import TallyLockError
from tallylock.filesystem import FINDER_FILE, Directory
from test_ledger import Project


ROOTS = Path(__file__).resolve().parents[1]/"src/tallylock/data/tsa"


@pytest.fixture
def run(tmp_path):
    project = Project(tmp_path, [{"stdout": "tallylock: score=0.5\n", "files": {"out/a.txt": "a", f"out/{FINDER_FILE}": "x",
                                                                               f"out/sub/{FINDER_FILE}": "x"}}] * 2)
    plan = project.plan()
    project.run(plan, outputs=project.repo/"out", cwd=project.repo)
    return project, plan


def test_a_link_directly_under_the_root_is_the_systems_own_and_is_followed(tmp_path, monkeypatch):
    # macOS keeps /tmp, /var and /etc as links into /private.
    for name in ("/tmp", "/var", "/etc"):
        with Directory(Path(name)) as directory:
            assert stat.S_ISDIR(os.fstat(directory.fd).st_mode)
    (tmp_path/"real").mkdir()
    (tmp_path/"link").symlink_to(tmp_path/"real", target_is_directory=True)
    with pytest.raises(TallyLockError):
        Directory(tmp_path/"link").__enter__()
    monkeypatch.chdir(tmp_path)
    with pytest.raises(TallyLockError):
        Directory(Path("link")).__enter__()
    with Directory(tmp_path) as parent, pytest.raises(TallyLockError):
        Directory(Path("link"), dir_fd=parent.fd).__enter__()


def test_output_directly_in_tmp_is_written(capsys):
    target = Path("/tmp")/f"tallylock-test-{os.getpid()}.json"
    try:
        assert cli.main(["init", "--out", str(target), "--json"]) == 0
        assert target.is_file()
    finally:
        target.unlink(missing_ok=True)


@pytest.mark.parametrize("answer,raises", [(None, False), (errno.ENOTSUP, False), (errno.EIO, True)])
def test_sync_asks_for_a_full_flush_where_there_is_one(tmp_path, monkeypatch, answer, raises):
    asked = []
    def control(fd, command):
        asked.append((fd, command))
        if answer is not None:
            raise OSError(answer, "injected")
    monkeypatch.setattr(filesystem, "fcntl", SimpleNamespace(F_FULLFSYNC=51, fcntl=control))
    with open(tmp_path/"file", "wb") as handle:
        if raises:
            with pytest.raises(OSError):
                filesystem.sync(handle.fileno())
        else:
            filesystem.sync(handle.fileno())
        assert asked == [(handle.fileno(), 51)]
    monkeypatch.setattr(filesystem, "fcntl", SimpleNamespace())
    with open(tmp_path/"file", "wb") as handle:
        filesystem.sync(handle.fileno())
    assert len(asked) == 1


def test_a_run_leaves_finder_files_out_of_its_outputs(run):
    _, plan = run
    names = {path.relative_to(plan.directory).as_posix() for path in plan.directory.rglob("*") if path.is_file()}
    assert "attempts/run-1/artifacts/outputs/a.txt" in names
    assert not any(name.endswith(FINDER_FILE) for name in names)


@pytest.mark.skipif(not hasattr(os, "chflags"), reason="this system has no file lock flags")
def test_a_locked_output_file_leaves_no_staging_folder_behind(tmp_path):
    project = Project(tmp_path, [{"stdout": "tallylock: score=0.5\n"}])
    (project.repo/"out").mkdir()
    locked = project.repo/"out/locked.txt"
    locked.write_text("kept")
    os.chflags(locked, stat.UF_IMMUTABLE)
    try:
        plan = project.plan()
        project.run(plan, outputs=project.repo/"out")
    finally:
        os.chflags(locked, 0)
    assert (plan.directory/"attempts/run-1/artifacts/outputs/locked.txt").read_text() == "kept"
    assert list((project.repo/".tallylock/staging").iterdir()) == []


@pytest.mark.parametrize("where", ["", "artifacts", "artifacts/outputs"])
def test_a_finder_file_in_a_receipt_still_fails_and_the_message_says_how_to_fix_it(run, where):
    project, plan = run
    receipt = plan.directory/"attempts/run-1"
    (receipt/where/FINDER_FILE).write_bytes(b"finder")
    report = verify.full(receipt, policy="integrity-only").report
    assert report["code"] == 2
    assert any("macOS Finder" in item["message"] and "Delete that file" in item["message"] for item in report["errors"])
    with pytest.raises(ledger.LedgerError) as caught:
        ledger.verify_ledger(project.repo, plan.plan_id)
    assert caught.value.kind == "receipt_invalid" and "Delete that file" in caught.value.message
    (receipt/where/FINDER_FILE).unlink()
    assert ledger.verify_ledger(project.repo, plan.plan_id)["entries"] == 1


def test_a_finder_file_in_the_next_attempt_does_not_stop_it(run):
    project, plan = run
    coming = plan.directory/"attempts/run-2"
    coming.mkdir()
    (coming/FINDER_FILE).write_bytes(b"finder")
    assert project.run(plan)["outcome"] == "completed"
    assert not (coming/FINDER_FILE).exists() and ledger.verify_ledger(project.repo, plan.plan_id)["entries"] == 2


def test_only_the_finder_file_itself_is_passed_over(tmp_path):
    manifest, results = schema.default_manifest(), tmp_path/"results"
    results.mkdir()
    (results/"a.txt").write_text("a")
    for number, name in enumerate((FINDER_FILE, ".ds_store", "notes.txt")):
        receipt = tmp_path/str(number)
        receipt.mkdir()
        (receipt/name).write_bytes(b"finder")
        if name == FINDER_FILE:
            assert store.register(manifest, receipt) == canonical.digest(manifest)
            assert store.seal(receipt, results)["outcome"] == "completed"  # It may come back at any moment.
            assert (receipt/name).exists()
            continue
        with pytest.raises(TallyLockError, match="unknown receipt-root entry"):
            store.register(manifest, receipt)
    folder = tmp_path/"folder"
    (folder/FINDER_FILE).mkdir(parents=True)
    with pytest.raises(TallyLockError, match="unknown receipt-root entry"):
        store.register(manifest, folder)


def test_outputs_inside_the_record_are_refused_under_every_spelling(run):
    project, plan = run
    for name in (".tallylock", ".TALLYLOCK", ".Tallylock/plans", ".TALLYLOCK/not/there/yet"):
        folder = project.repo/name
        if name != ".tallylock" and not (project.repo/".TALLYLOCK").exists():
            ledger._apart(project.repo, folder)  # Another folder here, because this file system tells the names apart.
            continue
        with pytest.raises(TallyLockError, match="--outputs must name a folder of its own"):
            ledger._apart(project.repo, folder)
    ledger._apart(project.repo, project.repo/"out")
    ledger._apart(project.repo, project.repo/"not/there/yet")
    with pytest.raises(TallyLockError, match="--outputs must name"):
        ledger._apart(project.repo, project.repo)


def test_the_finder_note_never_covers_for_another_change(run):
    _, plan = run
    receipt = plan.directory/"attempts/run-1"
    (receipt/"artifacts"/FINDER_FILE).write_bytes(b"finder")
    (receipt/"artifacts/outputs/a.txt").unlink()
    report = verify.full(receipt, policy="integrity-only").report
    assert report["code"] == 2 and not any("Finder" in item["message"] for item in report["errors"])


def test_finder_files_next_to_a_plan_do_not_travel_and_do_not_stop_a_merge(run, tmp_path):
    project, plan = run
    for folder in (plan.directory.parent, plan.directory, plan.directory/"attempts"):
        (folder/FINDER_FILE).write_bytes(b"finder")
    store = tmp_path/"store"
    store.mkdir()
    assert ledgerstore.merge(project.repo, store)["plans"][0]["state"] == "added"
    assert ledgerstore.merge(project.repo, store, check=True)["code"] == 0
    bundle = registry.export(project.repo, plan.plan_id, tmp_path/"bundle")
    for root in (store, bundle):
        assert not list(root.rglob(FINDER_FILE))
        assert ledger.verify_ledger(root, plan.plan_id)["entries"] == 1


def test_a_finder_file_in_a_registry_is_not_an_entry(tmp_path):
    (tmp_path/"entries").mkdir()
    (tmp_path/"entries"/FINDER_FILE).write_bytes(b"finder")
    assert registry.verify_registry(tmp_path)["entries"] == []


def test_a_python_without_roots_uses_the_certificates_macos_ships(monkeypatch):
    monkeypatch.setattr(_http.ssl, "create_default_context", lambda: ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT))
    monkeypatch.setattr(_http, "_SYSTEM_ROOTS", str(sorted(ROOTS.glob("*.pem"))[0]))
    monkeypatch.delenv("SSL_CERT_FILE", raising=False)
    monkeypatch.delenv("SSL_CERT_DIR", raising=False)
    monkeypatch.setattr(sys, "platform", "darwin")
    context = _http._tls()
    assert context.cert_store_stats()["x509_ca"] == 1
    assert context.verify_mode == ssl.CERT_REQUIRED and context.check_hostname
    monkeypatch.setenv("SSL_CERT_DIR", "/chosen/by/the/user")
    assert _http._tls().cert_store_stats()["x509_ca"] == 0
    monkeypatch.delenv("SSL_CERT_DIR")
    monkeypatch.setattr(sys, "platform", "linux")
    assert _http._tls().cert_store_stats()["x509_ca"] == 0


@pytest.mark.skipif(sys.platform != "darwin", reason="this file is part of macOS")
def test_macos_ships_the_certificates_file():
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.load_verify_locations(_http._SYSTEM_ROOTS)
    assert context.cert_store_stats()["x509_ca"] > 50


def test_a_missing_python_points_to_python3(tmp_path, monkeypatch):
    project = Project(tmp_path, [])
    (tmp_path/"bin").mkdir()
    (tmp_path/"bin/python3").symlink_to(sys.executable)
    monkeypatch.setenv("PATH", str(tmp_path/"bin"))
    for argv, text in (("python", "there is no program named 'python'. Use python3."),
                       ("no-such-eval", "there is no program named 'no-such-eval'.")):
        plan = ledger.start_plan(project.repo, [argv, "eval.py"], git=project.git)
        with pytest.raises(TallyLockError) as caught:
            project.run(plan)
        assert caught.value.code == 5 and caught.value.message == f"cannot start the command: {text}"


def test_the_git_that_only_asks_for_developer_tools_is_named(tmp_path, monkeypatch, capsys):
    shim = tmp_path/"git"
    shim.write_text("#!/bin/sh\necho 'xcrun: error: invalid active developer path' >&2\nexit 1\n")
    shim.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path))
    assert cli.main(["score", "--json"]) == 2
    assert "xcode-select --install" in capsys.readouterr().out
