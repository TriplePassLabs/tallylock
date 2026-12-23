"""What the eval tool itself said, beside the lock: tallylock.evaltool and the profile deepeval-test-run-v2 around it."""
import json
from pathlib import Path
import re

import pytest

from tallylock import canonical, cli, evaltool, imports, importrow, ledger, receipt
from tallylock.imports import lock as locks
from test_ledger import FakeGit


HERE = Path(__file__).parent
FIXTURES = HERE/"fixtures"/"imports"
V1, V2 = "deepeval-test-run-v1", "deepeval-test-run-v2"
FITS = {"conditions": [{"name": "Fits", "source": "any", "test": ">=", "value": "1"}]}
OWN = {"conditions": [{"name": "success", "source": "any", "test": "==", "value": "1"}]}
NEW_LOCK = " The pass rule of your lock decides. A new lock with --profile deepeval-test-run-v2 takes DeepEval's own verdict."


def metric(name, value, threshold=1.0, **more):
    return {"name": name, "threshold": threshold, "success": value >= threshold, "score": value, "flaky": False, **more}


def export(cases, identifier="nightly"):
    """A DeepEval file of {case: its metrics}, with the verdict that DeepEval folds from them."""
    return json.dumps({"testCases": [{"name": name, "success": all(item["success"] for item in metrics if not item["flaky"]), "metricsData": metrics}
                                     for name, metrics in cases.items()], "identifier": identifier}).encode()


def runs_of(profile, rule, *files, names=None):
    """A lock over the cases of the files and the case results of one run each: what a record holds."""
    lock = locks.build(profile, names or sorted({name for data in files for name in imports.case_ids_from(profile, data)}), "set", rule)
    done = [imports.run(lock, [data]) for data in files]
    assert [item.reason for item in done] == [None] * len(files)
    return lock, {seq: canonical.loads(item.case_results) for seq, item in enumerate(done, 1)}, {seq: [data] for seq, data in enumerate(files, 1)}


HALF, GOOD, BAD = [metric("Fits", 0.6, 0.5)], [metric("Fits", 1.0, 0.5)], [metric("Fits", 0.0, 0.5)]


@pytest.mark.parametrize("files,said", [
    ([{"refund-1": GOOD, "refund-2": HALF}], "In 1 case your lock says fail and DeepEval says pass: refund-2."),
    ([{"refund-1": GOOD, "refund-2": HALF}] * 5, "In 1 case your lock says fail and DeepEval says pass, in every run: refund-2."),
    ([{"a": HALF, "b": HALF}] * 3, "In 2 cases your lock says fail and DeepEval says pass, in every run: a, b."),
    ([{"a": HALF}, {"a": GOOD}, {"a": HALF}], "In 1 case your lock says fail and DeepEval says pass, in 2 of the 3 runs: a."),
    ([{"a": HALF, "b": GOOD}, {"a": HALF, "b": HALF}], "In 2 cases your lock says fail and DeepEval says pass, in some of the 2 runs: a (2 runs), b (1 run)."),
    ([{f"c{number}": HALF for number in range(1, 8)}], "In 7 cases your lock says fail and DeepEval says pass: c1, c2, c3, c4, c5 and 2 more."),
    ([{"a": [*GOOD, metric("Style", 0.0)]}] * 2, "In 1 case your lock says pass and DeepEval says fail, in every run: a."),
    ([{"a": [metric("Style", 1.0)], "b": GOOD}] * 2, "In 1 case your lock counts an error and DeepEval says pass, in every run: a."),
    ([{"a": HALF, "b": [metric("Style", 1.0)], "c": [*GOOD, metric("Style", 0.0)], "d": BAD}],
     "In 1 case your lock says fail and DeepEval says pass: a. In 1 case your lock counts an error and DeepEval says pass: b. "
     "In 1 case your lock says pass and DeepEval says fail: c."),
    ([{"a": GOOD, "b": BAD, "c": [*BAD, metric("Style", 0.0)]}], None)])
def test_the_cases_that_the_lock_and_deepeval_see_differently_are_named(files, said):
    lock, results, exports = runs_of(V1, FITS, *(export(cases, f"run {number}") for number, cases in enumerate(files)))
    assert evaltool.disagree(lock, results, exports) == (said and said + NEW_LOCK)


@pytest.mark.parametrize("files,said", [
    ([{"a": HALF}], "Your lock and DeepEval do not agree whether 1 case passed."), ([{"a": HALF, "b": HALF}], "Your lock and DeepEval do not agree whether 2 cases passed."),
    ([{"a": HALF}] * 3, "In every run, your lock and DeepEval do not agree whether 1 case passed."),
    ([{"a": HALF, "b": HALF}, {"a": HALF, "b": GOOD}], "In every run, your lock and DeepEval do not agree whether 1 to 2 cases passed."),
    ([{"a": HALF, "b": HALF}, {"a": GOOD, "b": BAD}, {"a": GOOD, "b": HALF}], "In 2 of the 3 runs, your lock and DeepEval do not agree whether 1 to 2 cases passed.")])
def test_without_the_exports_only_the_counts_are_said(files, said):
    lock, results, exports = runs_of(V1, FITS, *(export(cases, f"run {number}") for number, cases in enumerate(files)))
    assert evaltool.disagree(lock, results) == said
    assert evaltool.disagree(lock, results, {seq: files for seq, files in exports.items() if seq > 1}) == said, "one export is not at hand"
    assert evaltool.disagree(lock, results, plan="91f0aa3e" + "0" * 56) == f"{said} To see which: tallylock score 91f0aa3e, in the repository that has the record."
    other = export({"a": GOOD, "b": GOOD})
    assert evaltool.disagree(lock, results, {seq: [other] for seq in results}) == said, "the export is not the one that was imported"
    assert evaltool.disagree(lock, results, {seq: [b"{"] for seq in results}) == said


def test_the_word_for_a_run_and_the_names_can_be_given():
    lock, results, exports = runs_of(V1, FITS, *(export({"a b": HALF}, f"run {number}") for number in range(3)))
    assert evaltool.disagree(lock, results, exports, "candidate run", show=lambda name: f"`{name}`").startswith(
        "In 1 case your lock says fail and DeepEval says pass, in every candidate run: `a b`.")
    assert evaltool.disagree(lock, results, exports).startswith("In 1 case your lock says fail and DeepEval says pass, in every run: 'a b'.")
    assert evaltool.disagree(lock, results, runs="candidate run").startswith("In every candidate run, your lock and DeepEval")
    results[2]["tool_disagreements"] = 0
    assert evaltool.disagree(lock, results, runs="candidate run").startswith("In 2 of the 3 candidate runs, your lock and DeepEval")


def test_a_text_can_be_had_that_holds_nothing_from_a_file():
    """The reasons of a gate go into logs and into Markdown, and a case can have the name ::error:: or @org/team."""
    silent = [metric("Style", 1.0)]
    files = [export({"@org/team": good, "::error::": silent, "c": GOOD}, f"run {number}") for number, good in enumerate((HALF, HALF, GOOD))]
    lock, results, exports = runs_of(V1, FITS, *files)
    assert evaltool.disagree(lock, results, exports, "candidate run", show=None) == (
        "In 1 case your lock says fail and DeepEval says pass, in 2 of the 3 candidate runs. "
        "In 1 case your lock counts an error and DeepEval says pass, in every candidate run." + NEW_LOCK)
    lock, results, exports = runs_of(V1, FITS, export({"a": HALF, "b": GOOD}), export({"a": HALF, "b": HALF}, "2"))
    assert evaltool.disagree(lock, results, exports, show=None) == (
        "In 2 cases your lock says fail and DeepEval says pass, in some of the 2 runs." + NEW_LOCK)


def test_a_lock_of_the_second_profile_names_the_cases_without_any_export():
    lock, results, _ = runs_of(V2, FITS, export({"refund-1": GOOD, "refund-2": HALF}))
    assert evaltool.disagree(lock, results) == ("In 1 case your lock says fail and DeepEval says pass: refund-2. The pass rule of your lock decides. "
                                                "A new lock without --pass-rule takes DeepEval's own verdict.")
    lock, results, _ = runs_of(V2, OWN, export({"a": [metric("Fits", 0.0, flaky=True)], "b": GOOD}))
    assert evaltool.disagree(lock, results) == ("In 1 case your lock counts an error and DeepEval says pass: a. A metric gave no answer there, or none ran "
                                                "that can decide. TallyLock never counts an error as a pass.")


def test_the_other_tools_with_a_verdict_of_their_own():
    lines = b'{"case": "a", "pass": true, "scores": {"Fits": 0.5}}\n{"case": "b", "pass": true, "error": "no answer"}\n'
    lock, results, exports = runs_of("cases-jsonl-v1", FITS, lines)
    assert evaltool.disagree(lock, results, exports) == (
        "In 1 case your lock says fail and your eval says pass: a. In 1 case your lock counts an error and your eval says pass: b. "
        "The pass rule of your lock decides. A new lock without --pass-rule takes your eval's own verdict.")
    lock, results, exports = runs_of("cases-jsonl-v1", {"conditions": [{**OWN["conditions"][0], "name": "pass"}]}, lines)
    assert evaltool.disagree(lock, results, exports) == ("In 1 case your lock counts an error and your eval says pass: b. TallyLock never counts an error as a pass.")
    data = (FIXTURES/"promptfoo"/"one-run-1.json").read_bytes()
    strict = {"conditions": [{"name": "score", "source": "any", "test": ">", "value": "1"}]}
    lock, results, exports = runs_of("promptfoo-results-v1", strict, data)
    said = evaltool.disagree(lock, results, exports)
    assert "your lock says fail and promptfoo says pass: " in said and said.endswith("A new lock without --pass-rule takes promptfoo's own verdict.")


VECTORS = json.loads((HERE/"vectors"/"evaltool"/"metrics-changed.json").read_text())


def _side(side):
    return {"set": {"case_ids": side["case_ids"]}}, {seq: {"tool": run} for seq, run in enumerate(side["runs"], 1)}


@pytest.mark.parametrize("vector", VECTORS, ids=lambda vector: vector["name"])
def test_metrics_that_are_not_the_same_on_both_sides(vector):
    assert evaltool.metrics_changed(*_side(vector["before"]), *_side(vector["now"])) == vector["text"]


SAME = (" are not the same on both sides. An easier metric can look like a better version, and a harder one like a worse version. "
        "Look at that change first.")


@pytest.mark.parametrize("vector", VECTORS, ids=lambda vector: vector["name"])
def test_metrics_that_are_not_the_same_without_their_names(vector):
    said = vector["text"] and re.sub("(?<= on both sides): .*(?=[.] An easier metric)", "", vector["text"])
    assert evaltool.metrics_changed(*_side(vector["before"]), *_side(vector["now"]), show=None) == said
    assert said is None or said in ("The thresholds of your DeepEval metrics" + SAME, "The DeepEval metrics of your cases" + SAME)


def test_only_a_lock_of_the_second_profile_has_the_metrics_and_names_are_shown_with_care():
    old, new = export({"a": [metric("Correctness [GEval]", 1.0, 0.7)]}), export({"a": [metric("Correctness [GEval]", 1.0, 0.5)]})
    first, second = (runs_of(V2, OWN, data)[:2] for data in (old, new))
    assert evaltool.metrics_changed(*first, *second).startswith("The thresholds of your DeepEval metrics are not the same on both sides: "
                                                                "'Correctness [GEval]' 0.7 before, 0.5 now (1 case).")
    assert "sides: <Correctness [GEval]> 0.7" in evaltool.metrics_changed(*first, *second, show=lambda name: f"<{name}>")
    first, second = (runs_of(V1, {"conditions": [{**FITS["conditions"][0], "name": "Correctness [GEval]"}]}, data)[:2] for data in (old, new))
    assert evaltool.metrics_changed(*first, *second) is None


def test_too_many_metrics_are_left_out_of_the_record():
    """20,000 entries over all cases is the most that the case results hold. No vector has such a file."""
    from tallylock.imports import deepeval_v2
    def held(cases, each):
        rows = [deepeval_v2._Row({"name": f"c{place}", "success": True, "metricsData": [metric(f"m{number}", 1, 1) for number in range(each)]}) for place in range(cases)]
        return deepeval_v2.tool(rows)
    assert len(held(400, 50)["metrics"]) == 50 and len(held(400, 50)["case_metrics"]) == 400
    assert held(401, 50)["metrics"] is None and held(401, 50)["case_metrics"] is None and held(401, 50)["success"] == [True] * 401


@pytest.mark.parametrize("change,field", [
    (lambda value: value.pop("tool"), "case_results"), (lambda value: value.update(more=1), "case_results"), (lambda value: value.update(tool=None), "tool"),
    (lambda value: value["tool"].update(more=1), "tool"), (lambda value: value["tool"].pop("metrics"), "tool"),
    (lambda value: value["tool"].update(success=[True]), "tool.success"), (lambda value: value["tool"]["success"].__setitem__(0, 1), "tool.success"),
    (lambda value: value["tool"].update(success=None), "tool.success"), (lambda value: value["tool"]["success"].__setitem__(2, True), "tool.success"),
    (lambda value: value["tool"]["success"].__setitem__(0, False), "tool_disagreements"), (lambda value: value.update(tool_disagreements=1), "tool_disagreements"),
    (lambda value: value["tool"].update(metrics=None), "tool.metrics"), (lambda value: value["tool"].update(metrics={}), "tool.metrics"),
    (lambda value: value["tool"]["metrics"].append(5), "tool.metrics"), (lambda value: value["tool"]["metrics"][0].update(more=1), "tool.metrics"),
    (lambda value: value["tool"]["metrics"][0].update(name=5), "tool.metrics"), (lambda value: value["tool"]["metrics"][1].update(name="x" * 201), "tool.metrics"),
    (lambda value: value["tool"]["metrics"][0].update(flaky=None), "tool.metrics"), (lambda value: value["tool"]["metrics"][0].update(threshold=0.5), "tool.metrics"),
    (lambda value: value["tool"]["metrics"][0].update(threshold="0.50"), "tool.metrics"), (lambda value: value["tool"]["metrics"][0].update(threshold="0." + "1" * 39), "tool.metrics"),
    (lambda value: value["tool"]["metrics"].reverse(), "tool.metrics"), (lambda value: value["tool"]["metrics"].insert(0, value["tool"]["metrics"][0]), "tool.metrics"),
    (lambda value: value["tool"].update(metrics=[{"name": f"{place:03}", "threshold": None, "flaky": False} for place in range(65)]), "tool.metrics"),
    (lambda value: value["tool"].update(case_metrics=None), "tool.case_metrics"), (lambda value: value["tool"]["case_metrics"].append([]), "tool.case_metrics"),
    (lambda value: value["tool"]["case_metrics"].__setitem__(0, None), "tool.case_metrics"), (lambda value: value["tool"]["case_metrics"].__setitem__(2, []), "tool.case_metrics"),
    (lambda value: value["tool"]["case_metrics"].__setitem__(0, [2]), "tool.case_metrics"), (lambda value: value["tool"]["case_metrics"].__setitem__(0, [-1]), "tool.case_metrics"),
    (lambda value: value["tool"]["case_metrics"].__setitem__(0, [1, 0]), "tool.case_metrics"), (lambda value: value["tool"]["case_metrics"].__setitem__(0, [0, 0]), "tool.case_metrics"),
    (lambda value: value["tool"]["case_metrics"].__setitem__(0, [True]), "tool.case_metrics"), (lambda value: value["tool"]["case_metrics"].__setitem__(0, 0), "tool.case_metrics")])
def test_the_part_of_the_tool_has_one_closed_form(change, field):
    lock, results, _ = runs_of(V2, OWN, export({"a": [metric("Fits", 1.0), metric("Style", 1.0)], "b": BAD}), names=["a", "b", "c"])
    value = results[1]
    value["tool"]["metrics"] = value["tool"]["metrics"][:2]
    value["tool"]["case_metrics"] = [[0, 1], [0], None]
    assert importrow.shape_problem(value, lock) is None
    change(value)
    assert importrow.shape_problem(value, lock) == field


def test_the_metrics_can_be_left_out_and_the_other_profiles_keep_their_form():
    lock, results, _ = runs_of(V2, OWN, export({"a": GOOD}))
    results[1]["tool"].update(metrics=None, case_metrics=None)
    assert importrow.shape_problem(results[1], lock) is None
    lock, results, _ = runs_of(V1, FITS, export({"a": GOOD}))
    assert "tool" not in results[1] and importrow.shape_problem(results[1], lock) is None
    results[1]["tool"] = {"success": [True], "metrics": None, "case_metrics": None}
    assert importrow.shape_problem(results[1], lock) == "case_results"


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "_repo", lambda: tmp_path/"repo")
    monkeypatch.setattr(ledger, "_git", FakeGit())
    (tmp_path/"repo").mkdir()
    return tmp_path


def recorded(repo, profile, rule, *files):
    """The files as runs of one record. Returns the repository and the ID."""
    lock = locks.build(profile, sorted({name for data in files for name in imports.case_ids_from(profile, data)}), "set", rule)
    for number, data in enumerate(files):
        (repo/f"run-{number}.json").write_bytes(data)
        plan = ledger.start_plan(repo/"repo", ["tallylock", "import", profile], lock=lock)
        done = ledger.run_attempt(plan, anchor=False, tsa=False, importing=ledger.ImportRequest(lock, [repo/f"run-{number}.json"], "file"))
        assert done["outcome"] == "completed", done
    return repo/"repo", plan.plan_id


SAID = "In 1 case your lock says fail and DeepEval says pass, in every run: refund-2." + NEW_LOCK


def test_a_record_in_the_folder_names_the_cases_and_a_redacted_one_counts_them(repo):
    root, plan = recorded(repo, V1, FITS, *(export({"refund-1": GOOD, "refund-2": HALF}, f"run {number}") for number in range(2)))
    assert evaltool.in_record(root, plan) == SAID
    (root/".tallylock"/"plans"/plan/"attempts"/"run-2"/"artifacts"/"import"/"1-export.json").unlink()
    assert evaltool.in_record(root, plan) == "In every run, your lock and DeepEval do not agree whether 1 case passed."


def test_a_record_with_nothing_to_say(repo):
    root, plan = recorded(repo, V1, FITS, export({"refund-1": GOOD}))
    assert evaltool.in_record(root, plan) is None
    plan = ledger.start_plan(root, ["true"])
    assert evaltool.in_record(root, plan.plan_id) is None


def test_a_receipt_file_names_the_cases_when_it_holds_the_exports(repo):
    root, plan = recorded(repo, V1, FITS, *(export({"refund-1": GOOD, "refund-2": HALF}, f"run {number}") for number in range(2)))
    for outputs, said in ((True, SAID), (False, "In every run, your lock and DeepEval do not agree whether 1 case passed. "
                                         f"To see which: tallylock score {plan[:8]}, in the repository that has the record.")):
        _, state = receipt.verify_state(receipt.build(root, plan, with_outputs=outputs)[0])
        assert evaltool.of_receipt(state) == said
    assert evaltool.of_receipt(state, "candidate run").startswith("In every candidate run, your lock")
    _, state = receipt.verify_state(receipt.build(root, plan, with_outputs=True)[0])
    assert evaltool.of_receipt(state, show=None) == SAID.replace(": refund-2.", ".")
    assert [len(receipt.exports(receipt.verify_state(receipt.build(root, plan, with_outputs=True)[0])[1], seq)) for seq in (1, 2)] == [1, 1]
