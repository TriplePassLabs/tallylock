"""deepeval-test-run-v1: one DeepEval 4.3.7 TestRun JSON object with camelCase aliases (spec 2.4)."""
from __future__ import annotations

from ._common import Item, count, fail, kind, metadata_hit, shape, tag_hit
from .engine import Model, cost_sum, cost_value


JSON_LINES = False
BOOLEANS = False
RUN_REF = False
FAILED_TEST = 1  # pytest's exit code when a test failed, and that of a Python program that crashed.
# LLMApiTestCase and ConversationalApiTestCase aliases in test_run/api.py; anything else is listed in ignored_keys.
KNOWN = frozenset(("expectationsData", "name", "input", "actualOutput", "expectedOutput", "context", "retrievalContext",
          "toolsCalled", "expectedTools", "tokenCost", "inputTokenCount", "outputTokenCount", "completionTime", "tags",
          "flaky", "imagesMapping", "success", "metricsData", "classifications", "runDuration", "evaluationCost",
          "order", "metadata", "comments", "trace", "turns", "scenario", "expectedOutcome", "userDescription"))
_SNAKE = ("test_cases", "conversational_test_cases", "metrics_data", "metrics_scores", "test_passed")


def replay_message(seq: str) -> str:
    return f"this export repeats attempt {seq}."


class _Row:
    def __init__(self, case):
        self.case_id = case["name"]
        self.keys = list(case)
        self.task_error = False
        success = case.get("success")
        self.success = success if isinstance(success, bool) else None
        self._case = case

    def names(self):
        return [metric["name"] for metric in self._case["metricsData"]]

    def items(self, name, source, kind):
        found = []
        for metric in self._case["metricsData"]:
            if metric["name"] == name:
                error = metric.get("error")
                found.append(Item(metric.get("score"), isinstance(error, str) and error != "", False))
        return found

    def cost(self, scope):
        raw = self._case.get("tokenCost")
        values = [None if raw is None else cost_value(raw)]
        if scope == "task_and_eval":
            for metric in self._case["metricsData"]:
                raw = metric.get("evaluationCost")
                values.append(None if raw is None else cost_value(raw))
        return cost_sum(values)

    def interventions(self, matchers):
        case = self._case
        return count(matchers, [({"tag": lambda m: tag_hit(case.get("tags"), m),
                                  "metadata": lambda m: metadata_hit(case.get("metadata"), m)}, ())])


def opened(values: list) -> tuple[dict, list]:
    """The test run in a file that DeepEval wrote, and its test cases, conversations behind the others."""
    run = values[0][0]
    kind(isinstance(run, dict), "a DeepEval test run is one JSON object")
    if "testRunData" in run:
        fail("import_wrong_shape", "this is .deepeval/.latest_test_run.json, a wrapper. Import the results-folder "
             "file test_run_<date>.json or .deepeval/.latest_run_full.json instead.", lasting=True)
    snake = any(key in run for key in _SNAKE) or any(
        isinstance(case, dict) and "metrics_data" in case
        for name in ("testCases", "conversationalTestCases", "test_cases") if isinstance(run.get(name), list)
        for case in run[name])
    if snake:
        fail("import_unknown_version", "this file uses Python field names (test_cases, metrics_data); DeepEval "
             "writes camelCase aliases. Import the file DeepEval wrote itself.")
    kind("testCases" in run or "conversationalTestCases" in run, "the test run has no testCases")
    cases = []
    for name in ("testCases", "conversationalTestCases"):
        if name in run:
            shape(isinstance(run[name], list), f"{name} is not an array")
            cases.extend(run[name])
    return run, cases


def parse(values: list, lock: dict) -> Model:
    run, cases = opened(values)
    strings = []
    for case in cases:
        shape(isinstance(case, dict), "a test case is not an object")
        shape(isinstance(case.get("name"), str), "a test case has no name")
        shape(isinstance(case.get("metricsData"), list), "a test case has no metricsData")
        strings.append(case["name"])
        for metric in case["metricsData"]:
            shape(isinstance(metric, dict) and isinstance(metric.get("name"), str), "a metric has no name")
            strings.append(metric["name"])
    return declare(run, Model([_Row(case) for case in cases], len(cases), strings, known_keys=KNOWN))


def declare(run: dict, model: Model) -> Model:
    """What the run says of itself: the name that the user gave it and the dataset."""
    declared = {name: run.get(name) for name in ("identifier", "datasetAlias", "datasetVersion")}
    for name, value in declared.items():
        if value is not None and not isinstance(value, str):
            model.value_errors.append(f"{name} is not text")
    model.declared["run_ref"] = declared["identifier"] if isinstance(declared["identifier"], str) else None
    alias, version = (value if isinstance(value, str) else None for value in (declared["datasetAlias"],
                                                                               declared["datasetVersion"]))
    if alias is not None or version is not None:
        model.declared["dataset_ref"] = f"{alias or ''}@{version or ''}"
    return model
