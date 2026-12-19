"""Import attempts (0.2 step 2, build step 5): run --lock --import, import, import --check, R-2 and R-8 to R-11."""
import hashlib
import json
import sys

import pytest

from tallylock import canonical, cli, ledger
from tallylock.imports import lock as locks
from test_ledger import FakeGit


def deepeval_run(results, identifier="nightly"):
    """A DeepEval test run with one Exact Match metric per case: {name: score or None}."""
    cases = [{"name": name, "success": value == 1, "tokenCost": 0.001,
              "metricsData": [{"name": "Exact Match", "threshold": 1.0, "success": value == 1,
                               **({} if value is None else {"score": value})}]}
             for name, value in results.items()]
    return json.dumps({"testCases": cases, "identifier": identifier}).encode()


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "_repo", lambda: tmp_path/"repo")
    monkeypatch.setattr(ledger, "_git", FakeGit())
    (tmp_path/"repo").mkdir()
    lock = locks.build("deepeval-test-run-v1", ["c1", "c2", "c3"], "golden",
                       {"conditions": [{"name": "Exact Match", "source": "any", "test": ">=", "value": "1"}]},
                       cost={"currency": "USD", "basis": "lock_declared", "scope": "task"})
    (tmp_path/"lock.json").write_bytes(canonical.dumps(lock))
    return tmp_path


def call(capsys, *argv):
    code = cli.main([*argv, "--json"] if "--" not in argv else list(argv))
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 1
    return code, json.loads(lines[0])


def tree(root):
    return {str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
            for path in sorted(root.rglob("*"))}


def receipt_of(root, report):
    return root/"repo"/report["receipt"]


def test_import_records_a_completed_attempt_with_its_export_and_case_results(repo, capsys):
    (repo/"run1.json").write_bytes(deepeval_run({"c1": 1, "c2": 0, "c4": 1}))
    code, report = call(capsys, "import", "deepeval-test-run-v1", str(repo/"run1.json"), "--lock", str(repo/"lock.json"),
                        "--no-anchor", "--no-tsa")
    assert code == 0 and report["outcome"] == "completed" and report["exit_code"] == 0
    assert report["score"] == {"numerator": 1, "denominator": 3}
    result = canonical.loads((receipt_of(repo, report)/"result.json").read_bytes())
    inventory = result["inventory"]
    assert inventory["import/1-export.json"]["role"] == "import-source"
    assert inventory["case-results.json"]["role"] == "score" and "stdout.log" not in inventory
    attempt = result["metadata"]["tallylock_attempt"]
    assert attempt["mode"] == "file" and attempt["score_source"] == "import:deepeval-test-run-v1"
    assert attempt["import_names"] == ["run1.json"] and attempt["argv"] == ["tallylock", "import", "deepeval-test-run-v1"]
    results = json.loads((receipt_of(repo, report)/"artifacts"/"case-results.json").read_bytes())
    assert results["verdict"] == ["pass", "fail", "missing"] and results["extra_rows"] == 1
    assert results["source"]["files"][0]["path"] == "import/1-export.json"
    manifest = ledger.load_plan(repo/"repo", report["plan_id"])
    assert manifest["metadata"]["tallylock_plan"]["lock"] == locks.loads((repo/"lock.json").read_bytes())
    assert ledger.verify_ledger(repo/"repo", report["plan_id"])["entries"] == 1


def test_a_replayed_export_is_a_recorded_failed_attempt(repo, capsys):
    data = deepeval_run({"c1": 1, "c2": 1, "c3": 1})
    (repo/"a.json").write_bytes(data)
    (repo/"b.json").write_bytes(json.dumps(json.loads(data), indent=2, sort_keys=True).encode())
    args = ("--lock", str(repo/"lock.json"), "--no-anchor", "--no-tsa")
    assert call(capsys, "import", "deepeval-test-run-v1", str(repo/"a.json"), *args)[0] == 0
    code, report = call(capsys, "import", "deepeval-test-run-v1", str(repo/"a.json"), *args)
    assert code == 3 and report["outcome"] == "failed" and report["reason"] == "import import_duplicate_export"
    code, report = call(capsys, "import", "deepeval-test-run-v1", str(repo/"b.json"), *args)
    assert code == 3 and report["reason"] == "import import_duplicate_export" and report["score"] is None
    result = canonical.loads((receipt_of(repo, report)/"result.json").read_bytes())
    assert "import/1-export.json" in result["inventory"] and result["score"] is None
    assert result["outcome"] == "failed" and result["reason"] == "import import_duplicate_export"
    checked = ledger.verify_ledger(repo/"repo", report["plan_id"])
    assert [entry["outcome"] for entry in checked["ledger"]] == ["completed", "failed", "failed"]


def test_replay_priors_use_the_stored_normalized_digest_and_parse_old_exports_once(repo, capsys, monkeypatch):
    """Build note 21: each completed import stores its normalized digest; import_priors reads it back instead of
    parsing every earlier export again, and parses an export only for an attempt without it, once."""
    from tallylock import filesystem, imports
    args = ("--lock", str(repo/"lock.json"), "--no-anchor", "--no-tsa")
    reads = []
    original = filesystem.Directory.read
    monkeypatch.setattr(filesystem.Directory, "read", lambda self, path, *rest, **named: reads.append(path) or original(
        self, path, *rest, **named))
    for n in range(4):
        (repo/f"run{n}.json").write_bytes(deepeval_run({"c1": 1, "c2": n % 2, "c3": 1}, identifier=f"r{n}"))
        reads.clear()
        code, report = call(capsys, "import", "deepeval-test-run-v1", str(repo/f"run{n}.json"), *args)
        assert code == 0 and "artifacts/import/1-export.json" not in reads, report
    plan = report["plan_id"]
    entries = ledger.verify_ledger(repo/"repo", plan)["ledger"]
    lock = locks.loads((repo/"lock.json").read_bytes())
    stored = [prior.normalized_sha256 for prior in ledger.import_priors(repo/"repo", plan, lock, entries)]
    exports = [(repo/f"run{n}.json").read_bytes() for n in range(4)]
    assert stored == [imports.normalized_sha256(lock, data) for data in exports]
    # An attempt sealed before the digest was stored: its export is parsed once, giving the same digest.
    path = repo/"repo"/".tallylock"/"plans"/plan/"attempts"/"run-2"/"result.json"
    result = canonical.loads(path.read_bytes())
    del result["metadata"]["tallylock_attempt"]["import_normalized_sha256"]
    path.write_bytes(canonical.dumps(result))
    reads.clear()
    assert [prior.normalized_sha256 for prior in ledger.import_priors(repo/"repo", plan, lock, entries)] == stored
    assert reads.count("artifacts/import/1-export.json") == 1
    # A planted digest in an edited receipt no longer matches the ledger line, so it is ignored and the export parsed.
    path = repo/"repo"/".tallylock"/"plans"/plan/"attempts"/"run-1"/"result.json"
    result = canonical.loads(path.read_bytes())
    result["metadata"]["tallylock_attempt"]["import_normalized_sha256"] = "0" * 64
    path.write_bytes(canonical.dumps(result))
    reads.clear()
    assert [prior.normalized_sha256 for prior in ledger.import_priors(repo/"repo", plan, lock, entries)] == stored
    assert reads.count("artifacts/import/1-export.json") == 2


def test_a_missing_export_is_recorded_as_a_failed_attempt(repo, capsys):
    code, report = call(capsys, "import", "deepeval-test-run-v1", str(repo/"absent.json"), "--lock",
                        str(repo/"lock.json"), "--no-anchor", "--no-tsa")
    assert code == 3 and report["reason"] == "import import_unreadable"
    result = canonical.loads((receipt_of(repo, report)/"result.json").read_bytes())
    assert set(result["inventory"]) == set()


def test_import_check_writes_nothing_and_reports_what_would_happen(repo, capsys):
    (repo/"run.json").write_bytes(deepeval_run({"c1": 1, "c2": None, "c3": 1}))
    args = ("--lock", str(repo/"lock.json"), "--no-anchor", "--no-tsa")
    assert call(capsys, "import", "deepeval-test-run-v1", str(repo/"run.json"), *args)[0] == 0
    (repo/"next.json").write_bytes(deepeval_run({"c1": 1, "c2": 1}))
    before = tree(repo)
    code, report = call(capsys, "import", "deepeval-test-run-v1", str(repo/"next.json"), *args, "--check")
    assert code == 0 and report["format"] == "tallylock.import-check.v1" and report["recorded"] is False
    assert report["case_results"]["verdict"] == ["pass", "pass", "missing"]
    code, report = call(capsys, "import", "deepeval-test-run-v1", str(repo/"run.json"), *args, "--check")
    assert code == 2 and report["reason"] == "import_duplicate_export"
    assert tree(repo) == before


def test_run_import_completes_when_the_import_succeeds_whatever_the_exit_code(repo, capsys):
    script = ("import json, sys; n = int(sys.argv[1]); open(sys.argv[2], 'w').write(json.dumps({'testCases': ["
              "{'name': 'c1', 'metricsData': [{'name': 'Exact Match', 'score': n % 2}]}], 'identifier': str(n)})); "
              "sys.exit(1)")
    out = repo/"export.json"
    code, report = call(capsys, "run", "--json", "--no-anchor", "--no-tsa", "--lock", str(repo/"lock.json"),
                        "--import", f"deepeval-test-run-v1:{out}", "--repeat", "2", "--",
                        sys.executable, "-c", script, "{seed}", str(out))
    assert code == 1 and [item["outcome"] for item in report["repeat"]] == ["completed", "completed"]
    assert [item["exit_code"] for item in report["repeat"]] == [1, 1]
    result = canonical.loads((receipt_of(repo, report)/"result.json").read_bytes())
    assert {"stdout.log", "stderr.log", "import/1-export.json", "case-results.json"} == set(result["inventory"])
    assert result["metadata"]["tallylock_attempt"]["mode"] == "run"


def test_run_check_uses_the_priors_of_the_run_plan_and_runs_nothing(repo, capsys):
    """Build note 22: --check looks up the plan the real import would use, in both modes."""
    script = ("import json, sys; n = int(sys.argv[1]); open(sys.argv[2], 'w').write(json.dumps({'testCases': ["
              "{'name': 'c1', 'metricsData': [{'name': 'Exact Match', 'score': n % 2}]}], 'identifier': str(n)}))")
    out = repo/"export.json"
    run = ("run", "--json", "--no-anchor", "--no-tsa", "--lock", str(repo/"lock.json"), "--import",
           f"deepeval-test-run-v1:{out}")
    command = ("--", sys.executable, "-c", script, "{seed}", str(out))
    assert call(capsys, *run, *command)[0] == 0
    before = tree(repo)
    code, report = call(capsys, *run, "--check", *command)
    assert code == 2 and report["format"] == "tallylock.import-check.v1" and report["reason"] == "import_duplicate_export"
    assert tree(repo) == before
    # The file-mode plan is another plan, so the same export would import there.
    code, report = call(capsys, "import", "deepeval-test-run-v1", str(out), "--lock", str(repo/"lock.json"), "--check")
    assert code == 0 and report["recorded"] is False and tree(repo) == before
    (repo/"other.json").write_bytes(deepeval_run({"c1": 1}, identifier="other"))
    code, report = call(capsys, *run[:-1], f"deepeval-test-run-v1:{repo/'other.json'}", "--check", *command)
    assert code == 0 and report["case_results"]["verdict"] == ["pass", "missing", "missing"]
    code = cli.main(["run", "--json", "--check", "--", sys.executable, "-c", "pass"])
    assert code == 2 and "--lock" in capsys.readouterr().out


def test_run_import_with_a_failed_import_exits_three_when_the_command_succeeded(repo, capsys):
    code, report = call(capsys, "run", "--json", "--no-anchor", "--no-tsa", "--lock", str(repo/"lock.json"),
                        "--import", f"deepeval-test-run-v1:{repo/'never.json'}", "--", sys.executable, "-c", "pass")
    assert code == 3 and report["outcome"] == "failed" and report["reason"] == "import import_unreadable"


@pytest.mark.parametrize("argv", [
    ("--import", "deepeval-test-run-v1:x.json"),
    ("--lock", "LOCK"),
    ("--lock", "LOCK", "--import", "phoenix-experiment-v1:x.json"),
    ("--lock", "LOCK", "--import", "deepeval-test-run-v1:a.json,b.json"),
    ("--lock", "LOCK", "--import", "nope:x.json"),
    ("--lock", "LOCK", "--import", "deepeval-test-run-v1:x.json", "--score-file", "s.json")])
def test_import_arguments_are_refused_before_any_command_runs(repo, capsys, argv):
    argv = [str(repo/"lock.json") if item == "LOCK" else item for item in argv]
    code, report = call(capsys, "run", "--json", "--no-anchor", *argv, "--", sys.executable, "-c",
                        f"open({str(repo/'ran')!r}, 'w')")
    assert code == 2 and not (repo/"ran").exists() and not (repo/"repo"/".tallylock").exists()


def test_lock_new_takes_case_ids_from_a_reference_export(repo, capsys):
    (repo/"ref.json").write_bytes(deepeval_run({"b": 1, "a": 0}))
    (repo/"rule.json").write_text(json.dumps({"conditions": [
        {"name": "Exact Match", "source": "any", "test": ">=", "value": "1"}]}))
    code, report = call(capsys, "lock", "new", "--profile", "deepeval-test-run-v1", "--cases-from", str(repo/"ref.json"),
                        "--name", "ref", "--pass-rule", str(repo/"rule.json"), "--out", str(repo/"new.json"))
    assert code == 0 and locks.loads((repo/"new.json").read_bytes())["set"]["case_ids"] == ["a", "b"]
    (repo/"dup.json").write_bytes(json.dumps({"testCases": [{"name": "a", "metricsData": []}] * 2}).encode())
    code, report = call(capsys, "lock", "new", "--profile", "deepeval-test-run-v1", "--cases-from", str(repo/"dup.json"),
                        "--name", "ref", "--pass-rule", str(repo/"rule.json"), "--out", str(repo/"dup-lock.json"))
    assert code == 2 and not (repo/"dup-lock.json").exists()


def test_the_same_export_bytes_under_two_file_names_give_identical_case_results(repo, capsys):
    data = deepeval_run({"c1": 1, "c2": 0, "c3": 1})
    (repo/"first-name.json").write_bytes(data)
    (repo/"another name.json").write_bytes(data)
    found = []
    for name in ("first-name.json", "another name.json"):
        code, report = call(capsys, "import", "deepeval-test-run-v1", str(repo/name), "--lock", str(repo/"lock.json"),
                            "--check")
        assert code == 0
        found.append(canonical.dumps(report["case_results"]))
    assert found[0] == found[1] and b"first-name" not in found[0]
    assert json.loads(found[0])["source"]["files"][0]["path"] == "import/1-export.json"


def human(capsys, *argv):
    code = cli.main([*argv, "--human"])
    return code, capsys.readouterr().out


def test_human_import_check_says_whether_the_export_would_import(repo, capsys):
    (repo/"run.json").write_bytes(deepeval_run({"c1": 1, "c2": 0, "c3": 1}))
    args = ("--lock", str(repo/"lock.json"), "--no-anchor", "--no-tsa")
    code, text = human(capsys, "import", "deepeval-test-run-v1", str(repo/"run.json"), *args, "--check")
    assert code == 0 and "Check passed: this export would import. Nothing was recorded." in text
    assert "2 of 3 cases passing (2 pass, 1 fail)" in text and "Finished with exit" not in text
    assert cli.main(["import", "deepeval-test-run-v1", str(repo/"run.json"), *args, "--json"]) == 0
    capsys.readouterr()
    code, text = human(capsys, "import", "deepeval-test-run-v1", str(repo/"run.json"), *args, "--check")
    assert code == 2 and "Check failed: import_duplicate_export." in text and "Exit code 2" in text


def test_a_failed_import_is_worded_in_import_terms(repo, capsys):
    args = ("--lock", str(repo/"lock.json"), "--no-anchor", "--no-tsa")
    code, text = human(capsys, "import", "deepeval-test-run-v1", str(repo/"absent.json"), *args)
    assert code == 3 and "Import failed: import_unreadable. absent.json: the export file is missing" in text
    assert "committed as failed attempt 1 of this plan" in text and "Exit code 3: the import failed." in text
    assert "score=" not in text and "from your command" not in text
    code = cli.main(["run", "--human", "--lock", str(repo/"lock.json"), "--import",
                     f"deepeval-test-run-v1:{repo/'never.json'}", "--no-anchor", "--no-tsa", "--",
                     sys.executable, "-c", "pass"])
    text = capsys.readouterr().out
    assert code == 3 and "Import failed: import_unreadable." in text
    assert "score=" not in text and "from your command" not in text
