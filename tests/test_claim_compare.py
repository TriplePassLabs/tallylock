"""Part 4 of 0.2 step 2: compare --claims, its vectors (spec 7.3) and the command on files and plans."""
import importlib.util
import json
from pathlib import Path
import sys

import pytest

from tallylock import cli, ledger


VECTORS = Path(__file__).parent/"vectors"
CASES = VECTORS/"compare"
CASE_DIRS = sorted(path for path in CASES.iterdir() if path.is_dir())


def _load(name):
    spec = importlib.util.spec_from_file_location(name, VECTORS/f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules.setdefault(name, module)
    spec.loader.exec_module(module)
    return module


GENERATOR = _load("make_compare_vectors")


@pytest.mark.parametrize("case", CASE_DIRS, ids=lambda path: path.name)
def test_every_comparison_vector_gives_its_expected_states(case):
    assert GENERATOR.verdict(case) == json.loads((case/"expected.json").read_text())


def test_comparison_vectors_regenerate_byte_identical(tmp_path):
    GENERATOR.generate(tmp_path/"out")
    fresh = {path.relative_to(tmp_path/"out"): path for path in (tmp_path/"out").rglob("*") if path.is_file()}
    committed = {path.relative_to(CASES): path for path in CASES.rglob("*") if path.is_file() and path.name != "README.md"}
    assert sorted(fresh) == sorted(committed)
    assert [name for name in fresh if fresh[name].read_bytes() != committed[name].read_bytes()] == []


def test_comparison_corpus_covers_every_state_and_reason():
    found = [json.loads((case/"expected.json").read_text()) for case in CASE_DIRS]
    states = {item[name] for item in found for name in ("pass_rate", "cost", "interventions")}
    assert states == {"worse", "not_worse", "unknown", "not_comparable"}
    assert {item["reason"] for item in found} == {None, "not_valid", "no_lock", "different_lock"}


def test_cli_compare_claims_on_files_and_on_plans(tmp_path, capsys, monkeypatch):
    case = CASES/"one-case-worse-tolerance-0"
    code = cli.main(["compare", str(case/"baseline.tallylock.json"), str(case/"candidate.tallylock.json"),
                     "--claims", "--rule", "exact", "--json"])
    report = json.loads(capsys.readouterr().out)
    assert code == 3 and report["format"] == "tallylock.claim-compare.v1" and report["pass_rate"]["state"] == "worse"
    case = CASES/"equal-values-tolerance-0"
    code = cli.main(["compare", str(case/"baseline.tallylock.json"), str(case/"candidate.tallylock.json"),
                     "--claims", "--rule", "exact", "--json"])
    assert code == 0 and json.loads(capsys.readouterr().out)["cost"]["state"] == "not_worse"
    from test_import_cli import deepeval_run
    from test_ledger import FakeGit
    from tallylock import canonical
    from tallylock.imports import lock as locks
    monkeypatch.setattr(cli, "_repo", lambda: tmp_path/"repo")
    monkeypatch.setattr(ledger, "_git", FakeGit())
    (tmp_path/"repo").mkdir()
    rule = {"conditions": [{"name": "Exact Match", "source": "any", "test": ">=", "value": "1"}]}
    for index, (max_attempts, runs) in enumerate(((100, ({"a": 1, "b": 1}, {"a": 1, "b": 0})),
                                                  (101, ({"a": 0, "b": 0},)))):
        lock = locks.build("deepeval-test-run-v1", ["a", "b"], "set", rule)
        (tmp_path/"lock.json").write_bytes(canonical.dumps(lock))
        for seq, results in enumerate(runs):
            (tmp_path/f"r{index}{seq}.json").write_bytes(deepeval_run(results, identifier=f"{index}{seq}"))
            assert cli.main(["import", "deepeval-test-run-v1", str(tmp_path/f"r{index}{seq}.json"), "--lock",
                             str(tmp_path/"lock.json"), "--max-attempts", str(max_attempts), "--no-anchor", "--no-tsa",
                             "--json"]) == 0
    capsys.readouterr()
    left, right = ledger.list_plans(tmp_path/"repo")
    code = cli.main(["compare", left[:8], right[:8], "--claims", "--rule", "exact", "--json"])
    report = json.loads(capsys.readouterr().out)
    assert code == 3 and report["reason"] is None and report["pass_rate"]["state"] == "worse"
    assert report["baseline"] == {"runs": 2, "completed": 2, "failed": 0} and "cost" not in report


def test_cli_compare_claims_human_output_has_a_line_per_claim_type(capsys):
    case = CASES/"one-case-worse-tolerance-0"
    code = cli.main(["compare", str(case/"baseline.tallylock.json"), str(case/"candidate.tallylock.json"),
                     "--claims", "--rule", "exact", "--human"])
    text = capsys.readouterr().out
    assert code == 3 and "Pass rate: worse (headline" in text and ", worst " in text
    assert "Baseline: " in text and "Exit code 3: at least one claim type is worse" in text
    assert "Finished with exit" not in text
