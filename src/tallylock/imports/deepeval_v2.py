"""deepeval-test-run-v2: the file of deepeval-test-run-v1, with DeepEval's own verdict on a test case as the score `success`
(docs/PROTOCOL.md, "The profile deepeval-test-run-v2"). Written against DeepEval 4.3.7."""
from __future__ import annotations

from ..adapters import _json
from ..terminal import example
from . import deepeval
from ._common import Item, count, declare, is_number, metadata_hit, shape, tag_hit
from .engine import Model, cost_sum, cost_value


JSON_LINES = False
BOOLEANS = True
RUN_REF = False
RULES_03 = True
FAILED_TEST = deepeval.FAILED_TEST
VERDICT = "success"
# What the case results hold of the metrics at most: different ones, characters of a name and of a threshold, entries over all cases.
MAX_METRICS, MAX_NAME, MAX_LIMIT, MAX_ENTRIES = 64, 200, 40, 20_000
_PARTS = ("baseSpans", "agentSpans", "llmSpans", "retrieverSpans", "toolSpans")
_NOTHING = "no metric that has a threshold and is not marked flaky, no classifier with an expected label, and no expectations"
NO_VERDICT = f"DeepEval has no verdict on any case of the reference file, because nothing ran that can decide: {_NOTHING}"

replay_message = deepeval.replay_message


def _decides(item) -> bool:
    """Whether DeepEval folds this result into its verdict. A metric marked flaky never counts there, and one without a
    threshold, or a classifier without an expected label, has no verdict of its own."""
    return item.get("flaky") is not True and (item.get("threshold") is not None or item.get("success") is not None)


def _broke(metric) -> bool:
    """Whether a metric gave no answer. Under assert_test DeepEval writes no error for one that raised: only its score is absent."""
    return bool(metric.get("error")) or metric.get("score") is None


class _Row:
    def __init__(self, case):
        self.case_id = case["name"]
        self.keys = list(case)
        self.task_error = False
        self.success = case.get("success")
        self._case, self._own = case, case.get("metricsData") or []
        # DeepEval does not run the metrics of a part that raised. What the file holds for them is of another case.
        trace = case.get("trace") or {}
        self.metrics = [*self._own, *(metric for name in _PARTS for part in trace.get(name) or () if part.get("status") != "ERRORED"
                                      for metric in part.get("metricsData") or ())]
        expects = case.get("expectationsData")
        self._judged = [item for item in [*self.metrics, *([] if expects is None else [expects])] if _decides(item)]
        self._labels = [item for item in case.get("classifications") or () if _decides(item)]

    @property
    def verdict(self):
        """What DeepEval says of the case. It writes true before any metric runs, so without one that decides it says nothing."""
        return self.success if self._judged or self._labels else None

    def names(self):
        """A metric that is itself called success decides like the others, and a rule cannot name it."""
        return [*([VERDICT] if self.verdict is not None else ()), *(metric["name"] for metric in self._own if metric["name"] != VERDICT)]

    def items(self, name, source, kind):
        if name == VERDICT:
            return [Item(self.verdict, any(map(_broke, self._judged)) or any(item.get("error") for item in self._labels))]
        return [Item(metric.get("score"), _broke(metric)) for metric in self._own if metric["name"] == name]

    def cost(self, scope):
        paid = [self._case.get("tokenCost")]
        if scope == "task_and_eval":
            # Only the first label of a classifier has its cost.
            first = {item["name"]: item for item in reversed(self._case.get("classifications") or ())}
            expects = self._case.get("expectationsData")
            paid += [item.get("evaluationCost") for item in (*self.metrics, *first.values(), *([] if expects is None else [expects]))]
        return cost_sum([None if raw is None else cost_value(raw, rounded=True) for raw in paid])

    def interventions(self, matchers):
        case = self._case
        return count(matchers, [({"tag": lambda m: tag_hit(case.get("tags"), m),
                                  "metadata": lambda m: metadata_hit(case.get("metadata"), m, exact=True)}, ())])


def _list(place: dict, name: str, what: str) -> list:
    """The objects of a list that may be absent."""
    value = place.get(name)
    shape(value is None or isinstance(value, list) and all(isinstance(item, dict) for item in value), f"{what} is not a list of objects")
    return value or []


def _check(case) -> list:
    """The shape of one test case. Returns its metrics."""
    shape(isinstance(case, dict), "a test case is not an object")
    shape(isinstance(case.get("name"), str), "a test case has no name")
    trace, expects = case.get("trace"), case.get("expectationsData")
    shape(all(isinstance(value, (dict, type(None))) for value in (trace, expects)), "a test case's trace or expectationsData is not an object")
    metrics = list(_list(case, "metricsData", "a test case's metricsData"))
    for name in _PARTS:
        for part in _list(trace or {}, name, f"a trace's {name}"):
            metrics += _list(part, "metricsData", "the metricsData of a part of a trace")
    for item in (*metrics, *_list(case, "classifications", "a test case's classifications")):
        shape(isinstance(item.get("name"), str), "a metric or a classifier has no name")
    for item in (case, expects or {}, *metrics, *(case.get("classifications") or ())):
        shape(isinstance(item.get("success"), (bool, type(None))), "a success is not true or false")
        shape(isinstance(item.get("flaky"), (bool, type(None))), "a flaky is not true or false")
        shape(isinstance(item.get("error"), (str, type(None))), "an error is not text")
    for metric in metrics:
        shape(metric.get("threshold") is None or is_number(metric["threshold"]), "a metric's threshold is not a number")
    return metrics


def parse(values: list, lock: dict) -> Model:
    run, cases = deepeval.opened(values)
    strings = []
    for case in cases:
        metrics = _check(case)
        strings += [case["name"], *(metric["name"] for metric in metrics)]
    model = Model([_Row(case) for case in cases], len(cases), strings, known_keys=deepeval.KNOWN)
    declare(model, "run_ref", run.get("identifier"))
    data = [run.get(name) for name in ("datasetAlias", "datasetVersion")]
    if any(value is not None and not isinstance(value, str) for value in data):
        model.value_errors.append("datasetAlias or datasetVersion is not text")
    elif any(data):
        model.declared["dataset_ref"] = "@".join(value or "" for value in data)
    return model


def _used(rows: list) -> list:
    """The different metrics of each row by name, threshold and mark, None for no row."""
    return [None if row is None else {(metric["name"].encode("utf-8"), _json.decimal_text(metric["threshold"], exact=True)
                                       if metric.get("threshold") is not None else "", metric.get("flaky") is True)
                                      for metric in row.metrics} for row in rows]


def _too_much(used: list, every: list) -> str | None:
    """Which limit of the case results these metrics are over, or None."""
    entries, longest = sum(map(len, filter(None, used))), max((len(name.decode("utf-8")) for name, _, _ in every), default=0)
    if len(every) > MAX_METRICS:
        return f"up to {MAX_METRICS} different ones, and this file has {len(every):,}"
    if entries > MAX_ENTRIES:
        return f"up to {MAX_ENTRIES:,} for all its cases together, and this file has {entries:,}"
    if longest > MAX_NAME:
        return f"names of up to {MAX_NAME} characters, and this file has one with {longest:,}"
    return f"thresholds of up to {MAX_LIMIT} characters, and this file has a longer one" if any(len(limit) > MAX_LIMIT for _, limit, _ in every) else None


def tool(rows: list) -> dict:
    """What the case results hold of DeepEval itself, for the rows of the locked cases (None: no row): its verdict on each, the
    different metrics, and which of them each case had. Without the metrics when they are over a limit."""
    used = _used(rows)
    every = sorted(set().union(*filter(None, used)))
    kept = _too_much(used, every) is None
    at = {metric: place for place, metric in enumerate(every)}
    return {"success": [None if row is None else row.success for row in rows],
            "metrics": [{"name": name.decode("utf-8"), "threshold": limit or None, "flaky": flaky} for name, limit, flaky in every] if kept else None,
            "case_metrics": [None if own is None else sorted(at[metric] for metric in own) for own in used] if kept else None}


def advice(model: Model) -> list[str]:
    """A case without a verdict would be an error in every run. With metrics over a limit, no comparison could show another threshold,
    and a receipt does not hold which limit it was."""
    found, silent, used = [], [row.case_id for row in model.rows if row.verdict is None], _used(model.rows)
    if silent:
        one = len(silent) == 1
        found.append(f"DeepEval has no verdict on {len(silent)} of {len(model.rows)} cases of the reference file{':' if one else ', such as'} {example(silent)}. "
                     f"Nothing that can decide ran there: {_NOTHING}. {'It' if one else 'Each'} counts as an error, and that is no pass.")
    if (over := _too_much(used, sorted(set().union(*used)))) is not None:
        found.append(f"The metrics of the reference file do not fit into the record of a run. A run holds {over}. So no comparison can show whether a metric "
                     "or its threshold changed. Give your test file to tallylock run with --dataset. Then a comparison says when that file is another one.")
    return found
