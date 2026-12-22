"""deepeval-test-run-v1 importer cases (spec 7.1)."""
from __future__ import annotations

import copy
import json

from _shared import (Case, LONG, cost, json_negatives, lock, long_decimals, many_keys, matchers, raw_lock, replay,
                     score, text)
from make_import_vectors import FIXTURES


PROFILE = "deepeval-test-run-v1"
REAL = FIXTURES/"deepeval"
E = "1-export.json"


def metric(name, value=None, *, error=None, cost_value=None, success=None):
    item = {"name": name, "threshold": 1.0, "strictMode": False, "flaky": False}
    if success is not None:
        item["success"] = success
    if value is not None:
        item["score"] = value
    if error is not None:
        item["error"] = error
    if cost_value is not None:
        item["evaluationCost"] = cost_value
    return item


def case(name, *metrics, success=None, token_cost=None, **extra):
    item = {"name": name, "input": "q", "actualOutput": "a", "flaky": False, "metricsData": list(metrics), "order": 0}
    if success is not None:
        item["success"] = success
    if token_cost is not None:
        item["tokenCost"] = token_cost
    item.update(extra)
    return item


def run(cases, conversations=None, **extra):
    value = {"testCases": cases}
    if conversations is not None:
        value["conversationalTestCases"] = conversations
    value.update({"metricsScores": [], "prompts": [], "testPassed": 0, "testFailed": 0, "runDuration": 0.5,
                  "official": False, **extra})
    return value


def cases():
    real = json.loads((REAL/"test_run_llm.json").read_text())
    real_ids = [item["name"] for item in real["testCases"]]
    real_file = {E: (REAL/"test_run_llm.json").read_bytes()}
    full = lock(PROFILE, real_ids + ["arith-9"], [score("Exact Match"), score("Concise", ">=", "0.5")],
                cost=cost("lock_declared", "task"), interventions=matchers(
                    {"field": "tag", "equals": "human-approved"}, {"field": "metadata", "key": "handoff", "equals": "human"}))
    yield Case("pos-real-export", full, real_file, "completed",
               notes=["arith-3's Concise metric failed (metric_error); test_case_6 is DeepEval's automatic name"])
    yield Case("pos-real-export-task-and-eval", dict(full, cost=cost("lock_declared", "task_and_eval")), real_file,
               "completed", notes=["the Concise metric records no evaluationCost, so task and eval cost is unknown"])
    yield Case("pos-real-tool-disagreement", lock(PROFILE, real_ids, [score("Exact Match")]), real_file, "completed",
               notes=["arith-3 passes Exact Match but DeepEval marked it failed (its Concise metric errored)"])
    chat = json.loads((REAL/"test_run_chat.json").read_text())
    yield Case("pos-real-conversational", lock(PROFILE, ["chat-1", "chat-2"], [score("Resolved")]),
               {E: (REAL/"test_run_chat.json").read_bytes()}, "completed")
    yield Case("pos-real-latest-run-full", lock(PROFILE, ["chat-1", "chat-2"], [score("Resolved")]),
               {E: (REAL/"latest_run_full.json").read_bytes()}, "completed")
    both = run(real["testCases"][:2], chat["conversationalTestCases"])
    yield Case("pos-test-cases-and-conversations", lock(PROFILE, real_ids[:2] + ["chat-1", "chat-2"],
                                                        [score("Exact Match")]), {E: text(both)}, "completed",
               notes=["chat cases have no Exact Match metric: score_missing"])
    base = lock(PROFILE, ["c1", "c2", "c3"], [score("acc")])
    ok = [case(f"c{n}", metric("acc", 1)) for n in range(1, 4)]
    yield Case("pos-all-pass", base, {E: text(run(ok))}, "completed")
    mixed = [case("c1", metric("acc", 1), success=True), case("c2", metric("acc", 0), success=False),
             case("c3", metric("acc", None, error="RuntimeError: judge"), success=False)]
    yield Case("pos-mixed-pass-fail-error", base, {E: text(run(mixed))}, "completed")
    yield Case("pos-missing-case", base, {E: text(run(ok[:2]))}, "completed")
    yield Case("pos-extra-row", base, {E: text(run(ok + [case("c9", metric("acc", 1))]))}, "completed")
    errors = [case("c1"), case("c2", metric("acc", 1), metric("acc", 1)), case("c3", metric("acc", None, error="boom")),
              case("c4", metric("acc", None, error="")), case("c5", metric("acc", "high"))]
    yield Case("pos-error-codes", lock(PROFILE, ["c1", "c2", "c3", "c4", "c5"], [score("acc")]), {E: text(run(errors))},
               "completed", notes=["score_missing, score_ambiguous, metric_error (error, no score), score_missing "
                                   "(empty error, no score), score_not_numeric"])
    disagree = [case("c1", metric("acc", 1), success=False), case("c2", metric("acc", 0), success=True),
                case("c3", metric("acc", 1), success=True)]
    yield Case("pos-tool-disagreements", base, {E: text(run(disagree))}, "completed")
    yield Case("pos-automatic-names", lock(PROFILE, ["test_case_0", "test_case_1"], [score("acc")]),
               {E: text(run([case("test_case_0", metric("acc", 1)), case("test_case_1", metric("acc", 0))]))},
               "completed", notes=["accepted; lock new warns that these names depend on test order"])
    costed = [case("c1", metric("acc", 1, cost_value=0.0004), token_cost=0.001),
              case("c2", metric("acc", 1, cost_value=0.0004)), case("c3", metric("acc", 1, cost_value=0), token_cost=0)]
    for scope in ("task", "task_and_eval"):
        yield Case(f"pos-cost-{scope}", lock(PROFILE, ["c1", "c2", "c3"], [score("acc")],
                                             cost=cost("lock_declared", scope)), {E: text(run(costed))}, "completed")
    marks = [case("c1", metric("acc", 1), tags=["human-approved", "x"], metadata={"handoff": "human"}),
             case("c2", metric("acc", 1), metadata={"handoff": "none", "level": 2}), case("c3", metric("acc", 1))]
    yield Case("pos-interventions-each-matcher", lock(PROFILE, ["c1", "c2", "c3"], [score("acc")],
                                                      interventions=matchers(
        {"field": "tag", "equals": "human-approved"}, {"field": "metadata", "key": "handoff", "equals": "human"},
        {"field": "metadata", "key": "level", "equals": "2"})), {E: text(run(marks))}, "completed",
        notes=["c1 matches two matchers and counts once"])
    yield Case("pos-declared-identifier-and-dataset", base,
               {E: text(run(ok, identifier="nightly", datasetAlias="golden", datasetVersion="3"))}, "completed")
    yield Case("pos-declared-alias-only", base, {E: text(run(ok, datasetAlias="golden"))}, "completed")
    yield Case("pos-ignored-keys", base, {E: text(run([dict(ok[0], zeta=1, alpha=2), *ok[1:]]))}, "completed")
    yield Case("pos-ignored-keys-cap-64", base, {E: text(run([many_keys(ok[0])]))}, "completed")
    yield from json_negatives(base, run(ok), E, row_depth=2)
    dup_top = text(run(ok)).replace(b'"official": false', b'"official": false,\n "official": true')
    yield Case("neg-duplicate-key-depth-0", base, {E: dup_top}, "failed", "import_malformed_json")
    yield Case("neg-array-top-level", base, {E: text(ok)}, "failed", "import_wrong_shape")
    yield Case("neg-no-test-cases", base, {E: text({"identifier": "x"})}, "failed", "import_wrong_shape")
    yield Case("neg-latest-test-run-wrapper", base, {E: (REAL/"latest_test_run.json").read_bytes()}, "failed",
               "import_wrong_shape")
    snake = {"test_cases": [{"name": "c1", "metrics_data": [{"name": "acc", "score": 1}]}],
             "conversational_test_cases": []}
    yield Case("neg-snake-case-dump", base, {E: text(snake)}, "failed", "import_unknown_version")
    yield Case("neg-snake-case-metrics-data", base,
               {E: text(run([{"name": "c1", "metrics_data": [{"name": "acc", "score": 1}], "metricsData": []}]))},
               "failed", "import_unknown_version")
    yield Case("neg-identifier-not-text", base, {E: text(run(ok, identifier=7))}, "failed", "import_bad_value")
    yield Case("neg-identifier-257-characters", base, {E: text(run(ok, identifier="x" * 257))}, "failed",
               "import_bad_value")
    yield Case("neg-case-id-129-bytes", base, {E: text(run(ok + [case("x" * 129)]))}, "failed", "import_bad_case_id")
    yield Case("neg-case-id-zero-width", base, {E: text(run(ok + [case("a​b")]))}, "failed", "import_bad_case_id")
    yield Case("neg-duplicate-case", base, {E: text(run(ok, [case("c1", metric("acc", 1))]))}, "failed",
               "import_duplicate_case", notes=["c1 as a test case and as a conversational test case"])
    yield Case("neg-no-matching-rows", base, {E: text(run([case("c8", metric("acc", 1))]))}, "failed",
               "import_no_rows")
    one = lock(PROFILE, ["c1"], [score("acc")], cost=cost("lock_declared"))
    for name, value in (("negative", -0.01), ("too-big", 1e9), ("text", "0.01"), ("19-digits", 0.987654)):
        data = text(run([case("c1", metric("acc", 1), token_cost=value)])).replace(b"0.987654",
                                                                                   b"0.0000000000000000001")
        yield Case(f"neg-cost-{name}", one, {E: data}, "failed", "import_bad_cost")
    eval_one = lock(PROFILE, ["c1"], [score("acc")], cost=cost("lock_declared", "task_and_eval"))
    yield Case("neg-cost-negative-evaluation-cost", eval_one,
               {E: text(run([case("c1", metric("acc", 1, cost_value=-1), token_cost=0)]))}, "failed", "import_bad_cost")
    yield Case("neg-too-large-string", base, {E: text(run(ok + [case("c9", metric("@@LONG@@", 1))]))}, "failed",
               "import_too_large", recipe={"file": E, "expand": ["@@LONG@@", "x", 1024 * 1024 + 1]})
    yield from replay(base, run(ok, identifier="nightly"), E)
    yield from long_decimals(
        (one, {E: text(run([case("c1", metric("acc", 1), token_cost=LONG)]))}),
        (dict(one, interventions=matchers({"field": "metadata", "key": "rate", "equals": "0.1"})),
         {E: text(run([case("c1", metric("acc", 1), metadata={"rate": LONG})]))}),
        (base, {E: text(run(ok, runDuration=LONG))}))
    yield Case("replay-identifier-repeats-imports", base, {E: text(run(ok[::-1], identifier="nightly"))}, "completed",
               prior={"files": ["0" * 64], "run_refs": ["nightly"]},
               notes=["DeepEval identifiers are chosen by the user and never compared"])
    for basis, scope in (("tool_docs", "task"), ("tool_docs", "task_and_eval")):
        bad = copy.deepcopy(base)
        bad["cost"] = cost(basis, scope)
        yield Case(f"lock-refused-{basis}-{scope}", bad, {E: text(run(ok))}, "lock_refused", "lock_invalid",
                   raw_lock=raw_lock(bad))
    bad = copy.deepcopy(base)
    bad["pass_rule"]["conditions"][0]["source"] = "human"
    yield Case("lock-refused-human-source", bad, {E: text(run(ok))}, "lock_refused", "lock_invalid",
               raw_lock=raw_lock(bad))
