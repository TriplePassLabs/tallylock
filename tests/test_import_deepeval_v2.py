"""The profile deepeval-test-run-v2 on the command line, and what `lock new` says of a reference file, for every profile."""
import json
from pathlib import Path

import pytest

from tallylock import canonical, cli, imports, ledger
from tallylock.imports import lock as locks
from test_ledger import FakeGit


FIXTURES = Path(__file__).parent/"fixtures"/"imports"
V1, V2 = "deepeval-test-run-v1", "deepeval-test-run-v2"
NEEDS = "This lock needs TallyLock 0.3.6 or later everywhere, and version 2.1.4 or later of the GitHub Action."
NO_RULE = "With --profile deepeval-test-run-v2 no rule is needed: a case passes when DeepEval says so, whatever metrics it has."


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "_repo", lambda: tmp_path)
    monkeypatch.setattr(ledger, "_git", FakeGit())
    monkeypatch.chdir(tmp_path)
    return tmp_path


@pytest.fixture
def lock_new(repo, capsys):
    """lock new on a reference file, with a pass rule when conditions are given. Returns the exit code, the report and the lock."""
    def run(profile, export, *conditions, human=False, more=()):
        (repo/"lock.json").unlink(missing_ok=True)
        (repo/"rule.json").write_text(json.dumps({"conditions": list(conditions)}))
        code = cli.main(["lock", "new", "--profile", profile, "--cases-from", str(export), "--name", "set", "--out", "lock.json",
                         *(["--pass-rule", "rule.json"] if conditions else []), *more, "--human" if human else "--json"])
        said = capsys.readouterr()
        return code, said.out if human else json.loads(said.out), locks.loads((repo/"lock.json").read_bytes()) if code == 0 else None
    return run


def at_least(name, value="1", source="any"):
    return {"name": name, "source": source, "test": ">=", "value": value}


def test_two_groups_with_different_metrics_are_locked_without_a_rule(lock_new):
    code, report, lock = lock_new(V2, FIXTURES/"deepeval"/"v2"/"groups.json")
    assert (code, report["case_count"], report["needs"], report["warnings"]) == (0, 17, NEEDS, [])
    assert lock["pass_rule"] == {"conditions": [{"name": "success", "source": "any", "test": "==", "value": "1"}]}
    code, text, _ = lock_new(V2, FIXTURES/"deepeval"/"v2"/"groups.json", human=True)
    assert f"\n{NEEDS}\nNext: tallylock run " in text


def test_the_other_profiles_need_no_newer_version(lock_new):
    code, report, _ = lock_new("promptfoo-results-v1", FIXTURES/"promptfoo"/"one-run-1.json")
    assert code == 0 and report["needs"] is None
    assert "needs TallyLock" not in lock_new("promptfoo-results-v1", FIXTURES/"promptfoo"/"one-run-1.json", human=True)[1]


def test_a_lock_that_an_older_version_does_not_know_is_not_valid_there(lock_new, monkeypatch):
    _, _, lock = lock_new(V2, FIXTURES/"deepeval"/"v2"/"groups.json")
    monkeypatch.setattr(locks, "PROFILES", {name: item for name, item in locks.PROFILES.items() if name != V2})
    assert locks.lock_problem(lock) == "lock.profile"


def test_the_first_profile_without_a_rule_points_to_the_second(lock_new):
    code, report, _ = lock_new(V1, FIXTURES/"deepeval"/"v2"/"groups.json")
    message = report["errors"][0]["message"]
    assert code == 2 and message.startswith("deepeval-test-run-v1 has no default pass rule. Say what a pass is: write rule.json with ")
    assert message.endswith(f' Scores in this file: "Concise", "Contains", "Grounded", "Judge", "Resolved", "success". {NO_RULE}')


def test_a_score_that_some_cases_lack_is_named(lock_new):
    code, report, _ = lock_new(V1, FIXTURES/"deepeval"/"v2"/"groups.json", at_least("Contains"), at_least("Judge"))
    assert code == 0 and report["warnings"] == [
        '3 of 17 cases of the reference file have no score named "Contains", such as only-missing-context. A case without it counts as an error, and that is no pass. '
        + NO_RULE, '15 of 17 cases of the reference file have no score named "Judge", such as refund-1. A case without it counts as an error, and that is no pass. ' + NO_RULE]
    code, report, _ = lock_new(V2, FIXTURES/"deepeval"/"v2"/"groups-i-s.json", at_least("Contains", "0.3"))
    assert report["warnings"] == ['2 of 16 cases of the reference file have no score named "Contains", such as chat-1. A case without it counts as an error, and that is no pass.']


def test_deepeval_without_a_verdict_is_told(lock_new):
    code, report, _ = lock_new(V2, FIXTURES/"deepeval"/"v2"/"batch.json")
    rest = (" Nothing that can decide ran there: no metric that has a threshold and is not marked flaky, no classifier with an expected label, "
            "and no expectations. ")
    assert code == 0 and report["warnings"] == [
        f"DeepEval has no verdict on 2 of 3 cases of the reference file, such as only-flaky-left.{rest}Each counts as an error, and that is no pass."]
    code, report, _ = lock_new(V2, FIXTURES/"deepeval"/"v2"/"trace.json")
    assert report["warnings"] == [f"DeepEval has no verdict on 1 of 3 cases of the reference file: part-crash.{rest}It counts as an error, and that is no pass."]


@pytest.mark.parametrize("cases, each, more, holds", [
    (2, 64, {}, None), (2, 65, {}, "up to 64 different ones, and this file has 65"),
    # Not one of the limits that a user knows of: 63 different metrics are not too many.
    (317, 63, {}, None), (320, 63, {}, "up to 20,000 for all its cases together, and this file has 20,160"),
    (1, 1, {"name": "n" * 200}, None), (1, 1, {"name": "n" * 201}, "names of up to 200 characters, and this file has one with 201"),
    (1, 1, {"threshold": 1.5e-40}, "thresholds of up to 40 characters, and this file has a longer one")])
def test_metrics_that_will_not_fit_into_a_record_are_told_with_the_limit(lock_new, repo, cases, each, more, holds):
    """A receipt holds no metric then, and not which limit it was. So the lock is the place to say it."""
    metrics = [{"name": f"Metric {number}", "threshold": 0.5, "success": True, "score": 1.0, "flaky": False, **more} for number in range(each)]
    (repo/"run.json").write_text(json.dumps({"testCases": [{"name": f"case-{number}", "success": True, "metricsData": metrics} for number in range(cases)]}))
    code, report, _ = lock_new(V2, repo/"run.json")
    assert code == 0 and report["warnings"] == ([] if holds is None else [
        f"The metrics of the reference file do not fit into the record of a run. A run holds {holds}. So no comparison can show whether a metric or its "
        "threshold changed. Give your test file to tallylock run with --dataset. Then a comparison says when that file is another one."])


def test_a_reference_file_without_any_verdict_needs_a_rule(lock_new, repo):
    """DeepEval's file says success: true for each case, so "no row has success" would not help."""
    run = json.loads((FIXTURES/"deepeval"/"v2"/"batch.json").read_text())
    run["testCases"] = [case for case in run["testCases"] if case["name"] != "both"]
    (repo/"run.json").write_text(json.dumps(run))
    code, report, _ = lock_new(V2, repo/"run.json")
    message = report["errors"][0]["message"]
    assert code == 2 and message.startswith(
        "DeepEval has no verdict on any case of the reference file, because nothing ran that can decide: no metric that has a threshold and is "
        "not marked flaky, no classifier with an expected label, and no expectations. Say what a pass is: write rule.json with ")
    assert message.endswith(' Scores in this file: "Concise", "Contains".')
    assert lock_new(V2, repo/"run.json", at_least("Concise"))[0] == 0
    # A metric that is itself called success is not DeepEval's verdict on the case.
    (repo/"named.json").write_text(json.dumps(run).replace('"name": "Concise"', '"name": "success"'))
    code, report, _ = lock_new(V2, repo/"named.json")
    assert code == 2 and report["errors"][0]["message"].endswith(' Scores in this file: "Contains".')


def test_automatic_names_are_told_for_both_profiles(lock_new, repo):
    export = json.loads((FIXTURES/"deepeval"/"test_run_llm.json").read_text())
    (repo/"run.json").write_text(json.dumps(export))
    assert "1 case ID looks like DeepEval's automatic names (test_case_N)" in lock_new(V2, repo/"run.json")[1]["warnings"][0]


# Each profile with a file that has a score, that score, and the names that lock new must list.
SCORES = [("phoenix-experiment-v1", "phoenix/experiment.json", "exact", '"exact", "human_review", "judged", "release_gate"'), ("braintrust-events-v1", "braintrust/events.json", "exact", '"exact", "human_ok"'),
          (V1, "deepeval/test_run_llm.json", "Exact Match", '"Concise", "Exact Match"'), (V2, "deepeval/test_run_llm.json", "Exact Match", '"Concise", "Exact Match", "success"'),
          ("otlp-json-v1", "otlp/traces.jsonl", None, None), ("inspect-log-v1", "inspect/run-1.json", "exact", '"concise", "exact", "rubric/facts", "rubric/tone"'),
          ("promptfoo-results-v1", "promptfoo/one-run-1.json", "score", None), ("langsmith-runs-v1", "langsmith/runs.json", None, None)]


@pytest.mark.parametrize("profile, export, name, names", SCORES)
def test_a_score_that_no_row_has_is_told_for_every_profile(lock_new, repo, profile, export, name, names):
    (repo/"options.json").write_text('{"case_id_attribute": "tl.case_id", "cost_attribute": null}')
    more = ["--options", "options.json"] if profile == "otlp-json-v1" else []
    code, report, _ = lock_new(profile, FIXTURES/export, at_least("gone"), at_least("gone", "0"), more=more)
    said = [text for text in report["warnings"] if 'has a score named "gone"' in text]
    if profile == "langsmith-runs-v1":
        assert code == 0 and said == [], "LangSmith has its scores in a second file, which lock new does not read"
        return
    assert code == 0 and len(said) == 1 and said[0].startswith('No row of the reference file has a score named "gone". Scores in it: ')
    if names is not None:
        assert said[0].endswith(f"Scores in it: {names}.")
    if name is not None:
        assert not [text for text in lock_new(profile, FIXTURES/export, at_least(name), more=more)[1]["warnings"] if "No row" in text]


def test_a_case_that_broke_in_the_reference_run_is_no_case_without_a_score(lock_new, repo):
    rows = [{"case": "a", "scores": {"fits": 1}}, {"case": "b", "scores": {"fits": 0}}, {"case": "c", "error": "no answer"}]
    (repo/"rows.jsonl").write_text("\n".join(map(json.dumps, rows)))
    assert lock_new("cases-jsonl-v1", repo/"rows.jsonl", at_least("fits"))[1]["warnings"] == []
    (repo/"rows.jsonl").write_text("\n".join(map(json.dumps, [*rows, {"case": "d", "scores": {"style": 1}}])))
    assert lock_new("cases-jsonl-v1", repo/"rows.jsonl", at_least("fits"))[1]["warnings"] == [
        '1 of 4 cases of the reference file has no score named "fits": d. A case without it counts as an error, and that is no pass.']


def test_runs_under_the_new_lock_count_what_deepeval_says(repo, lock_new, capsys):
    export = (FIXTURES/"deepeval"/"v2"/"groups.json").read_bytes()
    _, _, lock = lock_new(V2, FIXTURES/"deepeval"/"v2"/"groups.json")
    (repo/"run.json").write_bytes(export)
    code = cli.main(["import", V2, "run.json", "--lock", "lock.json", "--no-anchor", "--no-tsa", "--json"])
    report = json.loads(capsys.readouterr().out)
    assert code == 0 and report["score"] == {"numerator": 9, "denominator": 17}
    results = canonical.loads((repo/report["receipt"]/"artifacts"/"case-results.json").read_bytes())
    said = dict(zip(lock["set"]["case_ids"], zip(results["verdict"], results["error"], results["tool"]["success"])))
    assert said["judge-silent"] == ("error", "metric_error", False), "a metric that raised has no score, and DeepEval writes no error text for it"
    assert said["judge-silent-flaky"] == said["flaky-fails"] == said["named-success"] == ("pass", None, True)
    assert said["named-success-decides"] == said["flaky-case"] == ("fail", None, False)


def test_a_case_that_deepeval_passes_without_a_verdict_is_an_error():
    """The agent raised in part-crash, no metric ran, and DeepEval's file says success: true."""
    data = (FIXTURES/"deepeval"/"v2"/"trace.json").read_bytes()
    case = next(case for case in json.loads(data)["testCases"] if case["name"] == "part-crash")
    assert case["success"] is True and case["metricsData"] == [] and case["trace"]["agentSpans"][0]["status"] == "ERRORED"
    lock = locks.build(V2, ["part-bad", "part-crash", "part-good"], "set", imports.default_pass_rule(V2))
    results = canonical.loads(imports.run(lock, [data]).case_results)
    assert results["verdict"] == ["fail", "error", "pass"] and results["error"] == [None, "score_missing", None]
