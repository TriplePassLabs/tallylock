"""Import attempts (0.2 step 2, build step 5): run --lock --import, import, import --check, R-2 and R-8 to R-11."""
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from tallylock import canonical, cli, ledger
from tallylock.errors import TallyLockError
from tallylock.imports import lock as locks, reference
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
    assert "committed as failed attempt 1 of this record" in text and "Exit code 3: the import failed." in text
    assert "score=" not in text and "from your command" not in text
    code = cli.main(["run", "--human", "--lock", str(repo/"lock.json"), "--import",
                     f"deepeval-test-run-v1:{repo/'never.json'}", "--no-anchor", "--no-tsa", "--",
                     sys.executable, "-c", "pass"])
    text = capsys.readouterr().out
    assert code == 3 and "Import failed: import_unreadable." in text
    assert "score=" not in text and "from your command" not in text


@pytest.mark.parametrize("spec, near", [
    ("promptfoo:results.json", " Did you mean promptfoo-results-v1?"), ("inspect:x", " Did you mean inspect-log-v1?"), ("results.json", ""),
    ("secret:x", ""), ("deepeval-test-run-v1", " Did you mean deepeval-test-run-v1:PATH?")])
def test_an_unknown_format_after_import_names_the_probable_one(repo, capsys, spec, near):
    code, report = call(capsys, "run", "--json", "--lock", str(repo/"lock.json"), "--import", spec, "--", "true")
    [error] = report["errors"]
    assert code == 2 and error["message"] == (
        "--import takes PROFILE:PATH[,PATH2] with one of the import profiles: phoenix-experiment-v1, langsmith-runs-v1, braintrust-events-v1, "
        f"deepeval-test-run-v1, otlp-json-v1, cases-jsonl-v1, inspect-log-v1, promptfoo-results-v1, deepeval-test-run-v2{'.' + near if near else ''}")


@pytest.mark.parametrize("values, counts", [
    ({"c1": None, "c2": None, "c3": None}, "0 of 3 cases passing (3 errors)"), ({"c1": 1, "c2": None}, "1 of 3 cases passing (1 pass, 1 error, "
                                                                                 "1 missing)"),
    ({"c1": 1, "c2": 0, "c3": 1}, "2 of 3 cases passing (2 pass, 1 fail)")])
def test_the_check_of_an_import_counts_errors_too(repo, capsys, values, counts):
    (repo/"run.json").write_bytes(deepeval_run(values))
    assert cli.main(["import", "deepeval-test-run-v1", str(repo/"run.json"), "--lock", str(repo/"lock.json"), "--check", "--human"]) == 0
    assert f"It would record {counts}." in capsys.readouterr().out


FIXTURES = Path(__file__).parent/"fixtures"/"imports"
PASS = {"conditions": [{"name": "pass", "source": "any", "test": "==", "value": "1"}]}
ANY_RULE = {"conditions": [{"name": "exact", "source": "any", "test": ">=", "value": "1"}]}


def seconds(text):
    return int(datetime.fromisoformat(text).timestamp())


@pytest.fixture
def note(repo, capsys, monkeypatch):
    """Imports a file into a new commit of a given time: what standard error says about the two."""
    heads = iter("abcdef")

    def imports(profile, data, committed, *options, name="results.json", changed=None):
        monkeypatch.setattr(ledger, "_git", FakeGit(next(heads) * 40, committed=committed if isinstance(committed, int) else seconds(committed)))
        (repo/name).write_bytes(data)
        if changed is not None:
            os.utime(repo/name, (0, seconds(changed)))
        # Whatever the file holds, the lock names its first case. The options are for OpenTelemetry.
        extra = {"case_id_attribute": "tl.case_id", "cost_attribute": None} if profile == "otlp-json-v1" else None
        case = next(row.case_id for row in reference(profile, data, extra).rows if row.case_id)
        (repo/"own.json").write_bytes(canonical.dumps(locks.build(profile, [case], "s", ANY_RULE, options=extra)))
        code = cli.main(["import", profile, str(repo/name), "--lock", str(repo/"own.json"), "--no-anchor", "--no-tsa", "--json", *options])
        streams = capsys.readouterr()
        assert code == 0, streams.out
        return "".join(line for line in streams.err.splitlines(True) if ": note: " in line), json.loads(streams.out)
    return imports


@pytest.mark.parametrize("profile, fixture, began", [
    ("promptfoo-results-v1", "promptfoo/one-run-1.json", "2026-12-22 05:14"), ("inspect-log-v1", "inspect/run-1.json", "2026-12-22 05:14"),
    ("phoenix-experiment-v1", "phoenix/experiment.json", "2026-12-17 09:45"), ("langsmith-runs-v1", "langsmith/runs.json", "2026-12-17 09:00"),
    ("braintrust-events-v1", "braintrust/events.json", "2026-12-17 09:00"), ("otlp-json-v1", "otlp/traces.jsonl", "2026-12-17 09:31")])
def test_results_from_before_the_commit_are_questioned(note, profile, fixture, began):
    """Five files of the day before, from the old prompt, were recorded as runs of today's commit without a word."""
    data = (FIXTURES/fixture).read_bytes()
    said, report = note(profile, data, "2026-12-23T09:10:00+00:00")
    assert said == (f"tallylock: note: this eval started on {began} UTC, before the commit that it is recorded for (2026-12-23 09:10 UTC). Is it of "
                    "this version?\n")
    assert report["outcome"] == "completed" and "2026-12-23" not in json.dumps(report)
    assert note(profile, data, "2026-12-17T08:00:00+00:00")[0] == ""


@pytest.mark.parametrize("profile, fixture, key", [
    ("phoenix-experiment-v1", "phoenix/experiment.json", "start_time"), ("langsmith-runs-v1", "langsmith/runs.json", "start_time"),
    ("braintrust-events-v1", "braintrust/events.json", "created")])
def test_an_eval_began_with_its_earliest_case(note, profile, fixture, key):
    """The cases of a file do not stand in the order of their times."""
    rows = json.loads((FIXTURES/fixture).read_bytes())
    for place, row in enumerate(rows["events"] if isinstance(rows, dict) else rows):
        row[key] = f"2026-12-17T{(10, 9, 11)[place % 3]:02}:00:00+00:00"
    said, _ = note(profile, json.dumps(rows).encode(), "2026-12-17T10:30:00+00:00")
    assert said.startswith("tallylock: note: this eval started on 2026-12-17 09:00 UTC, before the commit that it is recorded for")


def test_a_format_without_a_time_is_judged_by_the_time_of_the_file(note):
    row = b'{"case": "a", "scores": {"exact": 1}}'
    said, _ = note("cases-jsonl-v1", row, "2026-12-23T09:10:00+00:00", name="my results.jsonl", changed="2026-12-22T15:03:59+01:00")
    assert said == ("tallylock: note: 'my results.jsonl' was last changed on 2026-12-22 14:03 UTC, before the commit that it is recorded for "
                    "(2026-12-23 09:10 UTC). Is it of this version?\n")
    assert note("cases-jsonl-v1", row, "2026-12-23T09:10:00+00:00", changed="2026-12-23T09:10:00+00:00")[0] == ""
    said, _ = note("deepeval-test-run-v1", (FIXTURES/"deepeval"/"test_run_llm.json").read_bytes(), "2026-12-23T09:10:00+00:00",
                   changed="2026-12-23T09:09:59+00:00")
    assert "results.json was last changed on 2026-12-23 09:09 UTC, before" in said


def test_two_times_in_one_minute_are_told_apart(note):
    said, _ = note("cases-jsonl-v1", b'{"case": "a", "scores": {"exact": 1}}', "2026-12-23T09:10:07+00:00", changed="2026-12-23T09:10:06+00:00")
    assert "on 2026-12-23 09:10:06 UTC, before the commit that it is recorded for (2026-12-23 09:10:07 UTC)." in said


@pytest.mark.parametrize("value", [None, 5, True, "", "yesterday", "2026-12-20T05:14:20", "0001-01-01T00:00:00+14:00", "9999-12-31T23:59:59-14:00",
                                   "1970-01-01T00:00:00Z", {"a": 1}])
def test_a_time_that_says_nothing_leaves_the_time_of_the_file(note, value):
    output = json.loads((FIXTURES/"promptfoo"/"one-run-1.json").read_bytes())
    output["results"]["timestamp"] = value
    said, _ = note("promptfoo-results-v1", json.dumps(output).encode(), "2026-12-23T09:10:00+00:00", changed="2026-12-22T14:03:00+00:00")
    assert "note: results.json was last changed on 2026-12-22 14:03 UTC, before" in said


def test_the_check_of_an_import_asks_before_anything_is_recorded(note, repo):
    said, report = note("promptfoo-results-v1", (FIXTURES/"promptfoo"/"one-run-1.json").read_bytes(), "2026-12-23T09:10:00+00:00", "--check")
    assert "before the commit that it would be recorded for (2026-12-23 09:10 UTC)" in said and report["recorded"] is False
    assert not (repo/"repo"/".tallylock").exists()


def test_the_question_never_makes_an_import_fail(note, monkeypatch):
    class Broken(FakeGit):
        def __call__(self, where, args):
            if args[0] == "log":
                raise TallyLockError("git failed", code=5)
            return super().__call__(where, args)
    monkeypatch.setattr("test_import_cli.FakeGit", Broken)
    assert note("promptfoo-results-v1", (FIXTURES/"promptfoo"/"one-run-1.json").read_bytes(), 0)[0] == ""


def test_the_time_of_the_commit_comes_from_git(tmp_path, monkeypatch, capsys):
    """With the real git, where a signed commit prints more than its time."""
    monkeypatch.chdir(tmp_path)
    when = {**os.environ, "GIT_AUTHOR_DATE": "2026-12-01T00:00:00Z", "GIT_COMMITTER_DATE": "2026-12-23T09:10:00Z"}
    for argv in (["init", "-q"], ["config", "log.showSignature", "true"],
                 ["-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "--allow-empty", "-m", "x"]):
        subprocess.run(["git", *argv], check=True, env=when)
    data = (FIXTURES/"promptfoo"/"one-run-1.json").read_bytes()
    (tmp_path/"results.json").write_bytes(data)
    (tmp_path/"lock.json").write_bytes(canonical.dumps(locks.build("promptfoo-results-v1", ["arith-1"], "s", ANY_RULE)))
    assert cli.main(["import", "promptfoo-results-v1", "results.json", "--lock", "lock.json", "--no-anchor", "--no-tsa", "--human"]) == 0
    assert "this eval started on 2026-12-22 05:14 UTC, before the commit that it is recorded for (2026-12-23 09:10 UTC)." in capsys.readouterr().err


ERRORS = """
import json, sys
seed, with_error = int(sys.argv[1]), json.loads(sys.argv[2])
with open("results.jsonl", "w") as file:
    for n in range(int(sys.argv[3])):
        row = {"case": n, "error": "401 for key sk-SECRET"} if n < with_error[min(seed, len(with_error)) - 1] else {"case": n, "pass": True}
        file.write(json.dumps({**row, "run": str(seed)}) + chr(10))
"""
KEY = "Check the key, the service and its limits before you look at the cases."


@pytest.fixture
def broken(repo, capsys, monkeypatch):
    """Runs an eval of 12 locked cases, or of fewer, with errors in the first cases of each run. Tells what stands where, in order."""
    monkeypatch.chdir(repo/"repo")
    (repo/"repo"/"eval.py").write_text(ERRORS)
    (repo/"twelve.json").write_bytes(canonical.dumps(locks.build("cases-jsonl-v1", [str(n) for n in range(12)], "s", PASS)))

    def runs(with_error, *options, rows=12, mode="--json"):
        order = []
        monkeypatch.setattr(cli, "_warn", lambda text, real=cli._warn: (order.append(("err", text)), real(text)) if text else None)
        monkeypatch.setattr(cli, "_emit", lambda *args, real=cli._emit: (order.append(("out", None)), real(*args))[1])
        code = cli.main(["run", mode, "--no-anchor", "--no-tsa", "--lock", str(repo/"twelve.json"), "--import", "cases-jsonl-v1:results.jsonl",
                         *options, "--", sys.executable, "eval.py", "{seed}", json.dumps(with_error), str(rows)])
        streams = capsys.readouterr()
        assert code == 0 and "SECRET" not in streams.out + streams.err
        monkeypatch.undo()
        monkeypatch.chdir(repo/"repo")
        return [(where, text) for where, text in order if text is None or "error" in text]
    return runs


@pytest.mark.parametrize("with_error, rows, said", [
    ([12], 12, "12 of 12 results are errors: the eval got no answer or no score there. They count as failed."),
    ([1], 10, "1 of 10 results is an error: the eval got no answer or no score there. It counts as failed."),
    ([1], 11, None), ([2], 12, "2 of 12 results are errors: the eval got no answer or no score there. They count as failed."), ([0], 12, None)])
def test_a_tenth_of_errors_is_said_after_the_summary(broken, with_error, rows, said):
    """With a wrong key, 42 of 42 results were errors, and run said: 3 finished, 0 failed."""
    after = [] if said is None else [("err", f"tallylock: warning: {said} {KEY} results.jsonl has the details.\n")]
    assert broken(with_error, rows=rows) == [("out", None), *after]


def test_errors_of_a_repeat_are_counted_over_all_its_runs(broken, capsys):
    first, summary, last = broken([12, 0, 3], "--repeat", "3", mode="--human")
    assert first == ("err", "tallylock: warning: Run 1 gave an error for 12 cases of the lock (0, 1, 10 and 9 more). They count as failed.\n"
                     "tallylock: warning: 12 of 12 results are errors: the eval got no answer or no score there. They count as failed. "
                     f"{KEY} results.jsonl has the details.\nThe other 2 runs start now. To stop here, press Ctrl-C. The run that is under way then "
                     "counts as failed, so begin again with --new-record.\n")
    assert summary == ("out", None) and "warning: 15 of 36 results are errors" in last[1] and "Ctrl-C" not in last[1]


def test_the_details_of_an_earlier_run_are_in_its_receipt(broken, repo):
    *_, (_, said) = broken([12, 0], "--repeat", "2")
    [plan] = ledger.list_plans(repo/"repo")
    assert said.endswith(f" {KEY} .tallylock/plans/{plan}/attempts/run-1/artifacts/import/1-export.json has the details.\n")
    assert b"SECRET" in (repo/"repo"/said.split()[-4]).read_bytes()


def test_a_score_that_is_gone_is_no_question_of_the_key(repo, capsys):
    (repo/"run.json").write_bytes(deepeval_run({"c1": 1, "c2": None, "c3": 1}))
    argv = ["import", "deepeval-test-run-v1", str(repo/"run.json"), "--lock", str(repo/"lock.json"), "--no-anchor", "--no-tsa", "--human"]
    said = ("tallylock: warning: 1 of 3 results is an error: the eval got no answer or no score there. It counts as failed. Check that your eval "
            "still writes the scores that the pass rule of the lock names. ")
    for more in (["--check"], []):
        assert cli.main([*argv, *more]) == 0
        assert said in capsys.readouterr().err
