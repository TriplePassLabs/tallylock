"""0.2 step 3, S-3 and S-7: merge-ledger, its vectors (spec 9.1) and the redacted ledger store."""
import importlib.util
import json
from pathlib import Path
import shutil
import sys

import pytest

from tallylock import canonical, cli, ledger, ledgerstore, receipt
from tallylock.errors import TallyLockError


VECTORS = Path(__file__).parent/"vectors"
CASES = VECTORS/"merge"
CASE_DIRS = sorted(path for path in CASES.iterdir() if path.is_dir())


def _load(name):
    spec = importlib.util.spec_from_file_location(name, VECTORS/f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules.setdefault(name, module)
    spec.loader.exec_module(module)
    return module


GATES = _load("make_gate_vectors")
GENERATOR = _load("make_merge_vectors")
SPEC_CASES = {"new-plan-added", "append", "identical-no-op", "changed-line", "removed-line", "reordered-line",
              "changed-manifest", "changed-attempt-file", "deleted-attempt-file", "removed-plan", "staging-ignored",
              "full-into-redacted-stays-redacted", "redacted-into-full-refused", "new-gates-file",
              "second-redacted-append"}


@pytest.mark.parametrize("case", CASE_DIRS, ids=lambda path: path.name)
def test_every_merge_vector_gives_its_expected_outcome(case):
    assert GENERATOR.outcome(case) == json.loads((case/"expected.json").read_text())


def test_merge_vectors_regenerate_byte_identical(tmp_path):
    GENERATOR.generate(tmp_path/"out")
    fresh = {path.relative_to(tmp_path/"out"): path for path in (tmp_path/"out").rglob("*") if path.is_file()}
    committed = {path.relative_to(CASES): path for path in CASES.rglob("*") if path.is_file() and path.name != "README.md"}
    assert sorted(fresh) == sorted(committed)
    assert [name for name in fresh if fresh[name].read_bytes() != committed[name].read_bytes()] == []


def test_merge_corpus_holds_every_case_the_spec_names():
    assert SPEC_CASES <= {path.name for path in CASE_DIRS}
    kinds = {json.loads((case/"expected.json").read_text()).get("kind") for case in CASE_DIRS}
    assert {"ledger_not_prefix", "from_invalid", "plan_removed", "redacted_into_full"} <= kinds


def test_second_redacted_append_adds_only_new_files():
    case = CASES/"second-redacted-append"
    expected = json.loads((case/"expected.json").read_text())
    before = ledgerstore.digest_tree(case/"into")
    after = expected["into_after"]
    plan = next(iter((case/"into"/".tallylock"/"plans").iterdir())).name
    prefix = f".tallylock/plans/{plan}/"
    for attempt in ("run-1", "run-2"):
        key = f"{prefix}attempts/{attempt}/redacted.json"
        assert after[key] == before[key]
    new = sorted(set(after) - set(before))
    assert all(key.startswith(prefix + "attempts/run-3/") for key in new)
    assert prefix + "attempts/run-3/artifacts/import/1-export.json" not in after
    assert [key for key in before if key in after and before[key] != after[key]] == [prefix + "ledger.jsonl"]
    assert expected["check_after"] == 0


def test_a_merge_over_a_staging_folder_leaves_it_uncopied():
    expected = json.loads((CASES/"staging-ignored"/"expected.json").read_text())
    assert not any("staging" in key for key in expected["into_after"])


def test_a_conflict_writes_nothing(tmp_path):
    case = CASES/"redacted-into-full-refused"
    shutil.copytree(case/"into", tmp_path/"into")
    before = ledgerstore.digest_tree(tmp_path/"into")
    with pytest.raises(ledgerstore.Conflict) as caught:
        ledgerstore.merge(case/"from", tmp_path/"into")
    assert caught.value.code == 3 and caught.value.kind == "redacted_into_full"
    assert ledgerstore.digest_tree(tmp_path/"into") == before


def test_merge_ledger_arguments(tmp_path, capsys):
    (tmp_path/"a").mkdir()
    assert cli.main(["merge-ledger", "--from", str(tmp_path/"a"), "--into", str(tmp_path/"missing"), "--json"]) == 2
    capsys.readouterr()
    assert cli.main(["merge-ledger", "--from", str(tmp_path/"a"), "--into", str(tmp_path/"a"), "--check", "--redact",
                     "--json"]) == 2
    capsys.readouterr()
    assert cli.main(["merge-ledger", "--from", str(tmp_path/"a"), "--into", str(tmp_path/"a"), "--human"]) == 0
    assert "No plans to merge." in capsys.readouterr().out


def test_human_conflict_names_the_plan_and_path(capsys):
    case = CASES/"changed-line"
    code = cli.main(["merge-ledger", "--check", "--from", str(case/"from"), "--into", str(case/"into"), "--human"])
    out = capsys.readouterr().out
    assert code == 3 and "Refused (ledger_conflict, ledger_not_prefix)" in out and "at ledger.jsonl" in out


# S-7: how a redacted store attempt is checked, exported and used for the replay check.

def _store(tmp_path, *, redact=True):
    """A plan of two import attempts as a work tree holds it, and the same plan in a redacted store."""
    tree, store = tmp_path/"tree", tmp_path/"store"
    doc = GENERATOR.imported(2)
    GENERATOR.folder(tree, doc)
    store.mkdir()
    ledgerstore.merge(tree, store, redact=redact)
    return doc["plan_id"], tree, store


def test_a_redacted_plan_verifies_and_exports_the_same_receipt_file(tmp_path):
    plan, tree, store = _store(tmp_path)
    attempt = store/".tallylock"/"plans"/plan/"attempts"/"run-1"
    assert not (attempt/"artifacts"/"import"/"1-export.json").exists()
    assert canonical.loads((attempt/"redacted.json").read_bytes()) == {
        "format": "tallylock.redacted.v1", "attempt_id": "run-1", "paths": ["import/1-export.json"]}
    assert ledger.verify_ledger(store, plan)["entries"] == 2
    assert receipt.build(store, plan)[0] == receipt.build(tree, plan)[0]


def test_export_with_outputs_refuses_a_redacted_plan(tmp_path):
    plan, _, store = _store(tmp_path)
    with pytest.raises(TallyLockError) as caught:
        receipt.build(store, plan, with_outputs=True)
    assert caught.value.code == 4 and caught.value.message.startswith("redacted:")


def _edit_redaction(store, plan, change):
    path = store/".tallylock"/"plans"/plan/"attempts"/"run-1"/"redacted.json"
    value = canonical.loads(path.read_bytes())
    change(value)
    path.write_bytes(canonical.dumps(value))


@pytest.mark.parametrize("change", [
    lambda value: value["paths"].append("import/9-not-in-inventory.json"),
    lambda value: value["paths"].insert(0, "case-results.json"),
    lambda value: value.update(attempt_id="run-2"),
    lambda value: value.update(format="tallylock.redacted.v2")], ids=["not-in-inventory", "kept-file", "attempt-id",
                                                                       "format"])
def test_a_redacted_json_that_does_not_match_its_attempt_is_edited(tmp_path, change):
    plan, _, store = _store(tmp_path)
    _edit_redaction(store, plan, change)
    with pytest.raises(ledger.LedgerError) as caught:
        ledger.verify_ledger(store, plan)
    assert caught.value.kind == "edited"


def test_an_unlisted_missing_file_and_a_listed_present_file_fail(tmp_path):
    plan, tree, store = _store(tmp_path)
    _edit_redaction(store, plan, lambda value: value.update(paths=[]))
    with pytest.raises(ledger.LedgerError):
        ledger.verify_ledger(store, plan)
    _edit_redaction(store, plan, lambda value: value.update(paths=["import/1-export.json"]))
    source = tree/".tallylock"/"plans"/plan/"attempts"/"run-1"/"artifacts"/"import"/"1-export.json"
    target = store/".tallylock"/"plans"/plan/"attempts"/"run-1"/"artifacts"/"import"/"1-export.json"
    target.parent.mkdir(parents=True)
    target.write_bytes(source.read_bytes())
    with pytest.raises(ledger.LedgerError):
        ledger.verify_ledger(store, plan)


@pytest.fixture
def restored(tmp_path, monkeypatch):
    """A repository whose plan was recorded, stored redacted and restored from the store (S-1)."""
    import test_import_cli
    from test_ledger import FakeGit
    from tallylock.imports import lock as locks
    repo = tmp_path/"repo"
    repo.mkdir()
    monkeypatch.setattr(cli, "_repo", lambda: repo)
    monkeypatch.setattr(ledger, "_git", FakeGit())
    lock = locks.build("deepeval-test-run-v1", ["c1", "c2", "c3"], "golden",
                       {"conditions": [{"name": "Exact Match", "source": "any", "test": ">=", "value": "1"}]})
    (tmp_path/"lock.json").write_bytes(canonical.dumps(lock))
    for n in range(2):
        (tmp_path/f"run{n}.json").write_bytes(test_import_cli.deepeval_run({"c1": 1, "c2": n, "c3": 1},
                                                                           identifier=f"r{n}"))
        assert cli.main(["import", "deepeval-test-run-v1", str(tmp_path/f"run{n}.json"), "--lock",
                         str(tmp_path/"lock.json"), "--no-anchor", "--no-tsa", "--json"]) == 0
    (tmp_path/"store").mkdir()
    ledgerstore.merge(repo, tmp_path/"store", redact=True)
    shutil.rmtree(repo/".tallylock")
    ledgerstore.merge(tmp_path/"store", repo)
    return tmp_path


def _import(tmp_path, capsys, name):
    capsys.readouterr()
    code = cli.main(["import", "deepeval-test-run-v1", str(tmp_path/name), "--lock", str(tmp_path/"lock.json"),
                     "--no-anchor", "--no-tsa", "--json"])
    return code, json.loads(capsys.readouterr().out)


def test_run_import_on_a_restored_redacted_plan_uses_the_stored_digest(restored, capsys):
    import test_import_cli
    plan = ledger.list_plans(restored/"repo")[0]
    assert (restored/"repo"/".tallylock"/"plans"/plan/"attempts"/"run-1"/"redacted.json").exists()
    (restored/"run2.json").write_bytes(test_import_cli.deepeval_run({"c1": 0, "c2": 1, "c3": 1}, identifier="r2"))
    code, report = _import(restored, capsys, "run2.json")
    assert code == 0 and report["seq"] == 3 and report["outcome"] == "completed"
    # The replay check still sees attempt 1 through its stored normalized digest.
    code, report = _import(restored, capsys, "run0.json")
    assert code == 3 and report["reason"] == "import import_duplicate_export"


def test_without_the_stored_digest_a_redacted_plan_refuses_and_records_nothing(restored, capsys):
    repo = restored/"repo"
    plan = ledger.list_plans(repo)[0]
    directory = repo/".tallylock"/"plans"/plan
    path = directory/"attempts"/"run-1"/"result.json"
    result = canonical.loads(path.read_bytes())
    del result["metadata"]["tallylock_attempt"]["import_normalized_sha256"]
    path.write_bytes(canonical.dumps(result))
    # Rebuild the ledger to match the edited receipt, so only the missing digest is left.
    entries, _ = ledger._read(repo, plan)
    lines, previous = [], None
    for entry in entries:
        if entry["seq"] == 1:
            entry["receipt_id"] = canonical.digest(result)
        entry["prev_sha256"] = previous
        line = canonical.dumps(entry)
        previous = __import__("hashlib").sha256(line).hexdigest()
        lines.append(line + b"\n")
    (directory/"ledger.jsonl").write_bytes(b"".join(lines))
    before = {key: value for key, value in ledgerstore.digest_tree(directory).items() if key != "run.lock"}
    (restored/"run2.json").write_bytes(b'{"testCases": [], "identifier": "r2"}')
    code, report = _import(restored, capsys, "run2.json")
    assert code == 5 and report["errors"][0]["message"].startswith("replay_prior_unavailable")
    assert {key: value for key, value in ledgerstore.digest_tree(directory).items() if key != "run.lock"} == before


def test_a_conflict_after_writing_says_the_merge_was_written(tmp_path, monkeypatch, capsys):
    case = CASES/"append"
    original = ledgerstore._verify

    def run(flag):
        target = tmp_path/flag
        shutil.copytree(case/"into", target)
        calls = []

        def verify(root, plan_id, side):
            calls.append(side)
            if side == "into" and calls.count("into") == 2:
                raise ledgerstore.Conflict("into_invalid", plan_id, None, "planted")
            return original(root, plan_id, side)

        monkeypatch.setattr(ledgerstore, "_verify", verify)
        code = cli.main(["merge-ledger", "--from", str(case/"from"), "--into", str(target), f"--{flag}"])
        return code, capsys.readouterr().out

    code, out = run("human")
    assert code == 3 and "The merge was written" in out and "Nothing was written." not in out and "Both folders hold" not in out
    code, out = run("json")
    assert code == 3 and json.loads(out)["written"] is True
