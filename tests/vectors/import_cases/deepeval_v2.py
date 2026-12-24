"""deepeval-test-run-v2 importer cases (docs/PROTOCOL.md, "The profile deepeval-test-run-v2")."""
from __future__ import annotations

import copy
import json

from _shared import (Case, LONG, cost, json_negatives, lock, long_decimals, many_keys, many_separators, matchers, raw_lock, replay,
                     score, text)
from make_import_vectors import FIXTURES


PROFILE = "deepeval-test-run-v2"
REAL = FIXTURES/"deepeval"
E = "1-export.json"
PASS = score("success", "==", "1")
HUMAN = matchers({"field": "tag", "equals": "human-approved"}, {"field": "metadata", "key": "handoff", "equals": "human"})


def metric(name, value=None, limit=1.0, success=None, **extra):
    """One metric. success: as DeepEval works it out, unless it is given. A None is absent, as in DeepEval's files."""
    if success is None and limit is not None:
        success = value is not None and value >= limit
    item = {"name": name, "threshold": limit, "success": success, "score": value, "strictMode": False, "flaky": False, **extra}
    return {key: held for key, held in item.items() if held is not None}


def case(name, *metrics, success=True, **extra):
    item = {"name": name, "input": "q", "actualOutput": "a", "flaky": False, "success": success, "metricsData": list(metrics), "order": 0, **extra}
    return {key: held for key, held in item.items() if held is not None}


def run(cases, conversations=None, **extra):
    value = {"testCases": cases}
    if conversations is not None:
        value["conversationalTestCases"] = conversations
    return {**value, "metricsScores": [], "testPassed": 0, "testFailed": 0, "runDuration": 0.5, "official": False, **extra}


def part(name, *metrics, status="SUCCESS"):
    return {"uuid": name, "name": name, "status": status, "type": "base", "metricsData": list(metrics)}


def _real():
    """Every recorded file with all its cases under the default rule."""
    notes = {"groups": "two groups with different metrics; judge-silent, missing-context and only-missing-context hold a metric without a "
                       "score, which is one that raised",
             "groups-i-s": "with --ignore-errors and --skip-on-missing-params: judge-silent has an error text, and a skipped metric is absent",
             "batch": "only-flaky-left and only-scored: DeepEval says true, but nothing decided it",
             "trace": "part-crash: the agent raised, and DeepEval says true",
             "trace-metric": "part-crash: the metric for the whole case raised"}
    for path in sorted((REAL/"v2").glob("*.json")):
        found = json.loads(path.read_text())
        ids = [item["name"] for item in [*found["testCases"], *found["conversationalTestCases"]]]
        yield Case(f"pos-real-{path.stem}", lock(PROFILE, [*ids, "not-there"], [PASS]), {E: path.read_bytes()}, "completed",
                   notes=[notes[path.stem]] if path.stem in notes else [])
    older = json.loads((REAL/"test_run_llm.json").read_text())
    yield Case("pos-real-arith-with-cost-and-help", lock(PROFILE, [item["name"] for item in older["testCases"]], [PASS],
                                                         cost=cost("lock_declared", "task_and_eval"), interventions=HUMAN),
               {E: (REAL/"test_run_llm.json").read_bytes()}, "completed", notes=["the file of the pos-real cases of deepeval-test-run-v1"])


def _verdicts():
    """What decides, and what is an error."""
    good, bad = metric("Fits", 1.0), metric("Fits", 0.0)
    rows = [case("a-true", good), case("a-false", bad, success=False), case("b-no-verdict", good, success=None),
            case("b-null", good) | {"success": None}, case("c-no-metrics"), case("c-metrics-absent") | {"metricsData": None},
            case("d-only-flaky", metric("Fits", 0.0, flaky=True)), case("d-only-scored", metric("Fits", 0.0, None)),
            case("d-own-verdict", metric("Fits", 1.0, None, True)), case("d-flaky-beside", metric("Style", 0.0, flaky=True), good),
            case("e-error", metric("Fits", None, error="boom"), success=False), case("e-no-score", metric("Fits"), success=False),
            case("e-score-null", metric("Fits") | {"score": None}, success=False), case("e-empty-error", bad | {"error": ""}, success=False),
            case("e-error-and-true", metric("Fits", 1.0, error="boom")), case("e-flaky-error", good, metric("Style", None, flaky=True, error="boom")),
            case("e-scored-error", good, metric("Style", None, None, error="boom")),
            case("e-limit-without-verdict", good, {"name": "Style", "threshold": 0.5, "error": "boom"})]
    yield Case("pos-what-decides", lock(PROFILE, [row["name"] for row in rows], [PASS]), {E: text(run(rows))}, "completed",
               notes=["c- and d-only-: nothing that decides ran, so DeepEval's true is no pass"])
    label = {"name": "Topic", "label": "refund", "expectedLabel": "refund", "success": True, "evidence": []}
    expects = {"success": True, "score": 1.0, "verdicts": []}
    others = [case("f-label", classifications=[label]), case("f-label-false", good, classifications=[label | {"success": False}], success=False),
              case("f-label-not-expected", classifications=[{"name": "Topic", "label": "refund"}], success=None),
              case("f-label-error", classifications=[label | {"success": False, "error": "boom"}], success=False),
              case("f-label-error-not-expected", good, classifications=[{"name": "Topic", "error": "boom"}]),
              case("g-expects", expectationsData=expects), case("g-expects-false", expectationsData=expects | {"success": False, "score": 0.0}, success=False),
              case("g-expects-no-score", good, expectationsData={"success": False}, success=False),
              case("g-expects-error", expectationsData={"success": False, "error": "boom"}, success=False)]
    yield Case("pos-classifiers-and-expectations", lock(PROFILE, [row["name"] for row in others], [PASS]), {E: text(run(others))}, "completed")
    parts = [case("h-part", trace={"baseSpans": [part("p", good)]}), case("h-part-false", trace={"agentSpans": [part("p", bad)]}, success=False),
             case("h-part-error", trace={"llmSpans": [part("p", metric("Fits"))]}, success=False),
             case("h-part-raised", trace={"toolSpans": [part("p", good, status="ERRORED")]}),
             case("h-part-raised-beside", trace={"toolSpans": [part("p", bad, status="ERRORED")], "retrieverSpans": [part("q", good)]}),
             case("h-part-flaky", trace={"baseSpans": [part("p", metric("Fits", 0.0, flaky=True)), {"name": "q", "status": "SUCCESS"}]}),
             case("h-trace-alone", trace={"status": "SUCCESS", "metricsData": [good]})]
    yield Case("pos-parts-of-a-trace", lock(PROFILE, [row["name"] for row in parts], [PASS]), {E: text(run(parts))}, "completed",
               notes=["the metrics of a part that raised never ran", "a metric of the whole trace also stands at its case, so the trace's own list is not read"])


def _records():
    """What the case results hold of the metrics."""
    one = lock(PROFILE, ["c1", "c2", "c3"], [PASS])
    yield Case("pos-metrics-sorted", one, {E: text(run([
        case("c1", metric("b", 1.0, 0.7), metric("a", 1.0, 0.50), metric("a", 1.0, 0.25), metric("a", 1.0, 0.25)),
        case("c2", metric("😀", 1.0), metric("�", 1.0), metric("a", 1.0, 0.5, flaky=True), metric("a", 1.0, None)),
        case("c9", metric("not in the lock", 1.0))]))}, "completed",
        notes=["by the bytes of the name, then the threshold with none first, then flaky last; c3 is missing; c9 is not in the lock"])
    spelled = text(run([case("c1", metric("a", 1.0, LONG)), case("c2", metric("a", 1.0, 0.5))]))
    yield Case("pos-threshold-spelling", one, {E: spelled.replace(b"0.987654", b"5.0e-1")}, "completed", notes=["0.5 and 5.0e-1 are one threshold"])
    yield Case("pos-threshold-negative", one, {E: text(run([case("c1", metric("a", 1.0, -0.5)), case("c2", metric("a", 1.0, 0))]))}, "completed")
    for digits, held in ((40, "held"), (41, "left-out")):
        long = b"0." + b"1" * (digits - 2)
        yield Case(f"pos-threshold-{digits}-characters-{held}", one, {E: spelled.replace(b"0.987654", long)}, "completed")
    for number, held in ((64, "held"), (65, "left-out")):
        many = [metric(f"m{place:02}", 1.0) for place in range(number)]
        yield Case(f"pos-{number}-metrics-{held}", one, {E: text(run([case("c1", *many), case("c2", many[0])]))}, "completed")
    for length, held in ((200, "held"), (201, "left-out")):
        yield Case(f"pos-name-{length}-characters-{held}", one, {E: text(run([case("c1", metric("😀" * length, 1.0)), case("c2")]))}, "completed")


def _rules():
    """A rule of one's own, and a metric that is itself called success."""
    rows = [case("c1", metric("Fits", 1.0, 0.5)), case("c2", metric("Fits", 0.6, 0.5)), case("c3", metric("Fits", 1.0, 0.5), metric("Style", 0.0), success=False),
            case("c4", metric("Style", 1.0)), case("c5", metric("Fits", None, 0.5, error="boom"), success=False), case("c6", metric("Fits", 0.0, 0.5), success=False),
            case("c7", metric("Fits", None, 0.5), success=False), case("c8", metric("Fits", 1.0), metric("Fits", 1.0))]
    own = lock(PROFILE, [row["name"] for row in rows], [score("Fits")])
    yield Case("pos-rule-of-its-own", own, {E: text(run(rows))}, "completed",
               notes=["c2: the lock says fail and DeepEval says pass; c3 the other way round; c4 has no Fits and c8 has two, so they are errors"])
    parts = [case("c1", metric("Fits", 1.0), trace={"baseSpans": [part("p", metric("Fits", 0.0))]}, success=False),
             case("c2", metric("Style", 1.0), trace={"baseSpans": [part("p", metric("Fits", 1.0))]})]
    yield Case("pos-a-rule-does-not-read-the-parts", lock(PROFILE, ["c1", "c2"], [score("Fits")]), {E: text(run(parts))}, "completed",
               notes=["a score is a metric of the case itself: c1 passes, and c2 has none of that name"])
    called = [case("c1", metric("success", 0.0), success=False), case("c2", metric("success", 1.0), metric("Fits", 0.0), success=False),
              case("c3", metric("success", 0.0, flaky=True), metric("Fits", 1.0))]
    yield Case("pos-a-metric-called-success", lock(PROFILE, ["c1", "c2", "c3"], [PASS]), {E: text(run(called))}, "completed",
               notes=["the score success is always DeepEval's verdict on the case"])


def cases():
    yield from _real()
    yield from _verdicts()
    yield from _records()
    yield from _rules()
    base = lock(PROFILE, ["c1", "c2", "c3"], [PASS])
    ok = [case(f"c{number}", metric("acc", 1.0)) for number in range(1, 4)]
    chat = {"name": "c3", "success": False, "metricsData": [metric("Resolved", 0.0)], "turns": [], "runDuration": 0.0, "order": 0, "flaky": False}
    yield Case("pos-extra-row-and-a-conversation", base, {E: text(run([*ok[:2], case("c9", metric("other", 1.0))], [chat]))}, "completed")
    marks = [case("c1", metric("acc", 1.0), tags=["human-approved", "x"], metadata={"handoff": "human"}),
             case("c2", metric("acc", 1.0), metadata={"handoff": "none"}), case("c3", metric("acc", 1.0), tags=["human-approved"])]
    yield Case("pos-help-of-a-human", dict(base, interventions=HUMAN), {E: text(run(marks))}, "completed")
    label = {"name": "Topic", "expectedLabel": "a", "success": True}
    paid = [case("c1", metric("acc", 1.0, evaluationCost=0.0004), tokenCost=0.001, trace={"baseSpans": [part("p", metric("acc", 1.0, evaluationCost=0.002)),
                                                                                                       part("q", metric("acc", 1.0, evaluationCost=9), status="ERRORED")]},
                 classifications=[label | {"label": "a", "evaluationCost": 0.03}, label | {"label": "b"}], expectationsData={"success": True, "score": 1, "evaluationCost": 0.4}),
            case("c2", metric("acc", 1.0), tokenCost=0.00000000000000000149), case("c3", metric("acc", 1.0, evaluationCost=0))]
    for scope in ("task", "task_and_eval"):
        yield Case(f"pos-cost-{scope}", dict(base, cost=cost("lock_declared", scope)), {E: text(run(paid))}, "completed",
                   notes=["c1 task_and_eval: 0.4334", "digits after the 18th are rounded"])
    yield Case("pos-declared", base, {E: text(run(ok, identifier="nightly", datasetAlias="golden", datasetVersion="3"))}, "completed")
    yield Case("pos-declared-empty", base, {E: text(run(ok, identifier="", datasetAlias="", datasetVersion=""))}, "completed")
    yield Case("pos-declared-version-only", base, {E: text(run(ok, datasetVersion="3"))}, "completed")
    yield Case("pos-ignored-keys-cap-64", base, {E: text(run([many_keys(ok[0])]))}, "completed")
    yield from json_negatives(base, run(ok), E, row_depth=2)
    yield from many_separators(base, E, text(run(ok, hyperparameters="@@MANY@@")))
    yield Case("neg-array-top-level", base, {E: text(ok)}, "failed", "import_wrong_shape")
    yield Case("neg-no-test-cases", base, {E: text({"identifier": "x"})}, "failed", "import_wrong_shape")
    yield Case("neg-test-cases-not-a-list", base, {E: text({"testCases": {}})}, "failed", "import_wrong_shape")
    yield Case("neg-latest-test-run-wrapper", base, {E: (REAL/"latest_test_run.json").read_bytes()}, "failed", "import_wrong_shape")
    yield Case("neg-wrapper-with-test-cases", base, {E: text(run(ok, testRunData={}))}, "failed", "import_wrong_shape")
    for name in ("test_cases", "conversational_test_cases", "metrics_data", "metrics_scores", "test_passed"):
        yield Case(f"neg-python-name-{name.replace('_', '-')}", base, {E: text(run(ok, **{name: 1}))}, "failed", "import_unknown_version")
    yield Case("neg-python-name-in-a-case", base, {E: text(run([ok[0], ok[1] | {"metrics_data": []}]))}, "failed", "import_unknown_version")
    yield Case("neg-python-name-in-a-conversation", base, {E: text(run(ok[:2], [chat | {"metrics_data": []}]))}, "failed", "import_unknown_version")
    yield Case("neg-snake-case-dump", base, {E: text({"test_cases": [{"name": "c1", "metrics_data": []}]})}, "failed", "import_unknown_version")
    for name, wrong in (("case-not-an-object", 5), ("no-name", {"metricsData": []}), ("name-not-text", case(5)), ("metrics-not-a-list", case("c1") | {"metricsData": {}}),
                        ("metric-not-an-object", case("c1", 5)), ("metric-without-a-name", case("c1", {"score": 1})),
                        ("success-not-true-or-false", case("c1", success="yes")), ("metric-success-a-number", case("c1", metric("a", 1.0) | {"success": 1})),
                        ("flaky-a-number", case("c1", metric("a", 1.0) | {"flaky": 1})), ("error-not-text", case("c1", metric("a", 1.0) | {"error": 5})),
                        ("threshold-not-a-number", case("c1", metric("a", 1.0) | {"threshold": "0.5"})), ("trace-not-an-object", case("c1", trace=[])),
                        ("parts-not-a-list", case("c1", trace={"baseSpans": {}})), ("part-not-an-object", case("c1", trace={"toolSpans": [5]})),
                        ("metrics-of-a-part-not-a-list", case("c1", trace={"llmSpans": [{"metricsData": 5}]})),
                        ("classifications-not-a-list", case("c1", classifications={})), ("classifier-without-a-name", case("c1", classifications=[{"label": "a"}])),
                        ("classifier-success-a-number", case("c1", classifications=[{"name": "Topic", "success": 1}])),
                        ("classifier-error-not-text", case("c1", classifications=[{"name": "Topic", "error": 5}])), ("case-flaky-a-number", case("c1", flaky=1)),
                        ("expectations-not-an-object", case("c1", expectationsData=[])), ("expectations-success-text", case("c1", expectationsData={"success": "yes"}))):
        yield Case(f"neg-{name}", base, {E: text(run([ok[1], wrong]))}, "failed", "import_wrong_shape")
    yield Case("neg-identifier-not-text", base, {E: text(run(ok, identifier=7))}, "failed", "import_bad_value")
    yield Case("neg-identifier-257-characters", base, {E: text(run(ok, identifier="x" * 257))}, "failed", "import_bad_value")
    yield Case("neg-dataset-version-not-text", base, {E: text(run(ok, datasetAlias="a", datasetVersion=3))}, "failed", "import_bad_value")
    yield Case("neg-dataset-together-too-long", base, {E: text(run(ok, datasetAlias="x" * 200, datasetVersion="y" * 100))}, "failed", "import_bad_value")
    yield Case("neg-case-id-129-bytes", base, {E: text(run([*ok, case("x" * 129)]))}, "failed", "import_bad_case_id")
    yield Case("neg-duplicate-case", base, {E: text(run(ok, [chat | {"name": "c1"}]))}, "failed", "import_duplicate_case")
    yield Case("neg-no-matching-rows", base, {E: text(run([case("c8", metric("acc", 1.0))]))}, "failed", "import_no_rows")
    costed = dict(base, cost=cost("lock_declared"))
    for name, value in (("negative", -0.01), ("too-big", 1e9), ("text", "0.01")):
        yield Case(f"neg-cost-{name}", costed, {E: text(run([case("c1", metric("acc", 1.0), tokenCost=value)]))}, "failed", "import_bad_cost")
    yield Case("neg-too-large-string", base, {E: text(run([*ok, case("c9", metric("@@LONG@@", 1.0))]))}, "failed", "import_too_large",
               recipe={"file": E, "expand": ["@@LONG@@", "x", 1024 * 1024 + 1]})
    yield Case("neg-too-large-string-in-a-part-that-raised", base, {E: text(run([*ok[:2], case("c3", trace={"toolSpans": [part("p", metric("@@LONG@@", 1.0), status="ERRORED")]})]))},
               "failed", "import_too_large", recipe={"file": E, "expand": ["@@LONG@@", "x", 1024 * 1024 + 1]})
    yield from replay(base, run(ok, identifier="nightly"), E)
    first = lock(PROFILE, ["c1"], [PASS], cost=cost("lock_declared"))
    yield from long_decimals(
        (first, {E: text(run([case("c1", metric("acc", 1.0), tokenCost=LONG)]))}),
        (dict(first, interventions=matchers({"field": "metadata", "key": "rate", "equals": "0.1"})), {E: text(run([case("c1", metric("acc", 1.0), metadata={"rate": LONG})]))}),
        (base, {E: text(run(ok, runDuration=LONG))}), exact=True)
    bad = copy.deepcopy(base)
    bad["cost"] = cost("tool_docs")
    yield Case("lock-refused-tool-docs", bad, {E: text(run(ok))}, "lock_refused", "lock_invalid", raw_lock=raw_lock(bad))
    for name, condition in (("human-source", PASS | {"source": "human"}), ("label", {"name": "success", "source": "any", "label_in": ["true"]})):
        bad = copy.deepcopy(base)
        bad["pass_rule"]["conditions"][0] = condition
        yield Case(f"lock-refused-{name}", bad, {E: text(run(ok))}, "lock_refused", "lock_invalid", raw_lock=raw_lock(bad))
