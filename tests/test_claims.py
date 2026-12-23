"""Claims and the import row of 0.2 step 2: the 7.2 vectors, the claim math under hostile decimal contexts,
claim sets in a repository (score, check, export) and --reimport."""
from decimal import localcontext
import importlib.util
import json
from pathlib import Path
import sys

import pytest

from tallylock import canonical, claims, cli, importrow, ledger, receipt
from tallylock.imports import lock as locks
from test_import_cli import deepeval_run
from test_ledger import FakeGit
from test_receipt import HOSTILE


VECTORS = Path(__file__).parent/"vectors"
CASES = VECTORS/"claims"
CASE_DIRS = sorted(path for path in CASES.iterdir() if path.is_dir())


def _load(name):
    spec = importlib.util.spec_from_file_location(name, VECTORS/f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules.setdefault(name, module)
    spec.loader.exec_module(module)
    return module


GENERATOR = _load("make_claim_vectors")
IMPORTS = _load("make_import_vectors")


@pytest.mark.parametrize("case", CASE_DIRS, ids=lambda path: path.name)
def test_every_claim_vector_gives_its_expected_rows(case):
    assert GENERATOR.verdict(case) == json.loads((case/"expected.json").read_text())


def test_claim_vectors_regenerate_byte_identical(tmp_path):
    GENERATOR.generate(tmp_path/"out")
    fresh = {path.relative_to(tmp_path/"out"): path for path in (tmp_path/"out").rglob("*") if path.is_file()}
    committed = {path.relative_to(CASES): path for path in CASES.rglob("*") if path.is_file() and path.name != "README.md"}
    assert sorted(fresh) == sorted(committed)
    assert [name for name in fresh if fresh[name].read_bytes() != committed[name].read_bytes()] == []


def test_claim_corpus_covers_every_import_reason_and_both_i8_reasons():
    found = [json.loads((case/"expected.json").read_text()) for case in CASE_DIRS]
    reasons = {item["import_reason"] for item in found}
    assert reasons == {None, "lock_invalid", "case_results_missing", "case_results_malformed", "case_results_lock",
                       "case_results_aggregate", "case_results_unexpected", "case_results_source",
                       "case_results_duplicate_source"}
    by_name = {case.name: json.loads((case/"expected.json").read_text()) for case in CASE_DIRS}
    assert (by_name["import-i8-same-export-in-attempts-2-and-4"]["import_seq"],
            by_name["import-i8-five-attempts-one-export"]["import_seq"]) == (4, 2)
    assert by_name["import-pair-i3-and-i5-in-one-attempt"]["import_reason"] == "case_results_malformed"
    assert (by_name["import-pair-i5-then-i3"]["import_reason"], by_name["import-pair-i5-then-i3"]["import_seq"]) == (
        "case_results_aggregate", 1)
    for kind in ("pass_rate", "cost", "intervention"):
        for group in claims.group_order(kind):
            name = f"claim-{kind.replace('_', '-')}-{group}"
            if group in ("pernone", "wnone"):
                continue
            fields = by_name[name]["claim_segments"][["pass_rate", "cost", "intervention"].index(kind)]["fields"]
            assert fields == ([] if group == "plans" else [group]), name


def test_new_claim_math_ignores_hostile_decimal_contexts():
    names = ["valid-boundary-rate-half-even-down", "valid-boundary-money-half-even-up",
             "valid-boundary-money-lower-bound-rounds-down", "valid-twenty-attempts", "valid-t-table-c31",
             "valid-cost-finished-zero-in-one-attempt", "valid-interventions-with-missing"]
    files = [(CASES/name/"receipt.tallylock.json").read_bytes() for name in names]
    reports = [receipt.verify_bytes(data) for data in files]
    assert all(report["claim"]["state"] == "match" for report in reports)
    for context in HOSTILE:
        with localcontext(context):
            assert [receipt.verify_bytes(data) for data in files] == reports


def test_reimport_matches_every_positive_importer_vector():
    for case in sorted((VECTORS/"import").glob("*/pos-*")):
        if json.loads((case/"expected.json").read_text())["outcome"] != "completed":
            continue
        lock = locks.loads((case/"lock.json").read_bytes())
        exports = IMPORTS.materialize(case)
        value = json.loads((case/"case-results.json").read_bytes())
        doc = GENERATOR.doc(lock, [{"results": value, "exports": exports}], outputs=True)
        report = receipt.verify_data(GENERATOR.encode(doc), reimport_exports=True)
        assert report["import"]["state"] == "consistent", case
        assert [row["state"] for row in report["reimport"]] == ["matches"], case


def test_reimport_reports_a_difference_and_bytes_not_in_the_file():
    lock = GENERATOR.make_lock()
    export = deepeval_run({"c1": 1, "c2": 1, "c3": 0})
    honest = json.loads(IMPORTS.run(lock, [export]).case_results)
    forged = GENERATOR.results(lock, ["pass", "pass", "pass"], exports=[export],
                               cost=honest["cost"], interventions=honest["interventions"])
    doc = GENERATOR.doc(lock, [{"results": forged, "exports": [export]}], outputs=True)
    report = receipt.verify_data(GENERATOR.encode(doc), reimport_exports=True)
    assert report["import"]["state"] == "consistent" and report["code"] == 2
    assert report["reimport"] == [{"seq": 1, "state": "differs", "text": "re-derived: differs at seq 1"}]
    without = GENERATOR.doc(lock, [{"results": honest, "exports": [export]}])
    report = receipt.verify_data(GENERATOR.encode(without), reimport_exports=True)
    assert report["code"] == 0 and report["reimport"][0]["state"] == "not_re_derived"


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "_repo", lambda: tmp_path/"repo")
    monkeypatch.setattr(ledger, "_git", FakeGit())
    (tmp_path/"repo").mkdir()
    lock = locks.build("deepeval-test-run-v1", ["c1", "c2", "c3"], "golden",
                       {"conditions": [{"name": "Exact Match", "source": "any", "test": ">=", "value": "1"}]},
                       cost={"currency": "USD", "basis": "lock_declared", "scope": "task"},
                       interventions={"matchers": [{"field": "tag", "equals": "human"}]})
    (tmp_path/"lock.json").write_bytes(canonical.dumps(lock))
    for seq, results in enumerate(({"c1": 1, "c2": 0, "c3": 1}, {"c1": 1, "c2": 1, "c3": None},
                                   {"c1": 0, "c2": 1}), 1):
        (tmp_path/f"run{seq}.json").write_bytes(deepeval_run(results, identifier=f"run-{seq}"))
        assert cli.main(["import", "deepeval-test-run-v1", str(tmp_path/f"run{seq}.json"), "--lock",
                         str(tmp_path/"lock.json"), "--no-anchor", "--no-tsa", "--json"]) == 0
    return tmp_path


def call(capsys, *argv):
    code = cli.main([*argv, "--json"])
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 1
    return code, json.loads(lines[0])


def test_score_check_and_export_round_trip_a_claim_set(repo, capsys):
    capsys.readouterr()
    code, score = call(capsys, "score")
    assert code == 0 and score["import"]["state"] == "consistent" and len(score["trust"]) == 4
    claim = score["claim_set"]
    assert claim.count(" | ") == 2 and claim.startswith("pass rate 0.556 mean ± ")
    assert "via deepeval-test-run-v1" in claim and score["claim"].endswith("tallylock check")
    code, checked = call(capsys, "check", claim)
    assert code == 0 and checked["verdict"] == "match" and len(checked["segments"]) == 3
    code, checked = call(capsys, "check", f"{score['claim']} | {claim}")
    assert code == 0 and [item["type"] for item in checked["segments"]] == ["classic", "pass_rate", "cost",
                                                                            "intervention"]
    wrong = claim.replace("pass rate 0.556", "pass rate 0.557")
    code, checked = call(capsys, "check", wrong)
    assert code == 3 and checked["reasons"][0]["segment"] == 1 and checked["reasons"][0]["field"] == "mean"
    out = repo/"plan.tallylock.json"
    code, exported = call(capsys, "export", score["plan"]["plan_id"][:8], "--format", "receipt", "--out", str(out),
                          "--with-outputs")
    assert code == 0 and exported["claim"] == claim
    code, verified = call(capsys, "verify", str(out), "--reimport")
    assert code == 0 and verified["claim"]["state"] == "match"
    assert [row["state"] for row in verified["reimport"]] == ["matches"] * 3
    assert verified["committed"]["lock"]["case_count"] == 3 and verified["trust"][0].startswith("These numbers")


def test_a_plan_with_a_lock_goes_on_the_board_with_the_claim_that_score_prints(repo, capsys):
    capsys.readouterr()
    plan, = ledger.list_plans(repo/"repo")
    _, score = call(capsys, "score")
    code, report = call(capsys, "registry", "add", str(repo/"registry"), str(repo/"repo"), plan[:8], "--title", "Mine",
                        "--trust", "declared", "--submitted-by", "me")
    assert code == 0 and report["claim"] == score["claim_set"] and "stored" not in report
    assert call(capsys, "registry", "verify", str(repo/"registry"))[1]["verified"] == 1
    code, report = call(capsys, "board", str(repo/"registry"), "--out", str(repo/"site"))
    assert code == 0 and (report["rows"], report["excluded"], report["receipts"]) == (1, 0, 1)
    page = (repo/"site"/"index.html").read_text()
    assert score["claim_set"] in page and "3 runs of 3 cases" in page


def test_export_refuses_a_claim_set_over_1000_characters_and_writes_nothing(repo, capsys, monkeypatch):
    capsys.readouterr()
    plan = ledger.list_plans(repo/"repo")[0]
    monkeypatch.setattr(claims, "claim_set", lambda data, tail: "pass rate " + "9" * 1000)
    out = repo/"long.tallylock.json"
    code, report = call(capsys, "export", plan[:8], "--format", "receipt", "--out", str(out))
    assert code == 4 and "claim_too_long" in report["errors"][0]["message"] and not out.exists()


@pytest.mark.parametrize("name", ["valid-twenty-attempts", "import-i5-aggregate", "import-i1-lock-invalid",
                                  "identical-third-equals-first", "claim-pass-rate-mean"])
def test_human_verify_shows_the_import_row_trust_and_claim_segments(name, capsys):
    path = CASES/name/"receipt.tallylock.json"
    code = cli.main(["verify", str(path), "--human"])
    out = capsys.readouterr().out
    expected = json.loads((CASES/name/"expected.json").read_text())
    shared = json.loads((CASES.parent/"display"/"verdict.json").read_text(encoding="utf-8"))
    said = shared["receipts"][f"claims/{name}"]
    assert code == expected["proofs"]["code"] and out.splitlines()[0] == said.get("first", shared["sentences"].get(said["says"]))
    assert ("Import: inconsistent" in out) == (expected["import"] == "inconsistent")
    assert "verified" not in out.lower().replace("not verified", "")
    if expected["import"] == "consistent":
        assert "in the format of DeepEval" in out


@pytest.mark.parametrize("name", ["import-i8-same-export-in-attempts-2-and-4", "import-i1-lock-invalid"])
def test_inconsistent_row_never_says_the_exports_were_checked(name, capsys):
    """Build note 16: trust sentence 1 says what was checked, so an inconsistent row says the check failed."""
    report = receipt.verify_bytes((CASES/name/"receipt.tallylock.json").read_bytes())
    assert report["import"]["state"] == "inconsistent"
    assert report["trust"][0] == importrow.FAILED and len(report["trust"]) == 4
    cli.main(["verify", str(CASES/name/"receipt.tallylock.json"), "--human"])
    out = capsys.readouterr().out
    assert importrow.FAILED in out and "TallyLock checked that" not in out


def test_human_score_shows_the_trust_statement_and_claim_set(repo, capsys):
    capsys.readouterr()
    assert cli.main(["score", "--human"]) == 0
    out = capsys.readouterr().out
    assert "in the format of DeepEval" in out and "pass rate 0.556" in out
    # There is no file here: score reads the plan in its repository.
    assert "This plan holds 3 of the 100 attempts that it allows. Runs made outside TallyLock" in out
    assert "This file" not in out


@pytest.mark.parametrize("m, n, words", [(5, 100, "5 of the 100 attempts"), (3, 3, "all 3 attempts"), (1, 1, "the 1 attempt")])
def test_a_plan_says_how_many_attempts_it_holds(m, n, words):
    assert receipt.plan_holds(m, n) == (f"This plan holds {words} that it allows. "
                                        "Runs made outside TallyLock can never be ruled out.")


@pytest.mark.parametrize("name, sentence", [
    ("identical-two-attempts-equal-columns", "Attempt 2 has the same case results as an earlier attempt (2 as 1). "),
    ("valid-set-of-four", "Attempts 2, 3 have the same case results as earlier attempts (2 as 1, 3 as 1). ")])
def test_identical_results_sentence_is_singular_for_one_attempt(name, sentence, capsys):
    """Build note 15: one listed attempt reads "Attempt S has ... an earlier attempt"."""
    cli.main(["verify", str(CASES/name/"receipt.tallylock.json"), "--human"])
    assert sentence in capsys.readouterr().out
