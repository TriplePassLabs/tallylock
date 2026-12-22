"""inspect-log-v1 importer cases (docs/roadmap/V0.3_IMPORT_PROFILES.md, section 3)."""
from __future__ import annotations

import copy
import json

from _shared import (Case, LONG, cost, json_negatives, label, lock, long_decimals, many_keys, matchers,
                     many_separators, raw_lock, replay, score, text)
from make_import_vectors import FIXTURES


PROFILE = "inspect-log-v1"
REAL = FIXTURES/"inspect"
E = "1-export.json"
IDS = [f"arith-{n}" for n in range(1, 9)]
TASK_COST = cost("tool_docs", "task_and_eval")


def scored(value, **extra):
    return {"value": value, "history": [], **extra}


def sample(name, scores=None, **extra):
    return {"id": name, "epoch": 1, "input": "q", "target": "a", "scores": scores or {}, "metadata": {}, "events": [],
            "model_usage": {}, "error_retries": [], **extra}


def log(samples, **extra):
    return {"version": 2, "status": "success",
            "eval": {"eval_id": "SKWzJLUguXHT4wh7qSygEz", "task": "arith", "dataset": {"name": "golden"},
                     "config": {"epochs": 1}, "packages": {"inspect_ai": "0.3.298"}},
            "samples": samples, **extra}


def raw(value) -> bytes:
    """A log with its float('nan') and infinities written as Inspect writes them."""
    return json.dumps(value, indent=1).encode() + b"\n"


def with_eval(value, **extra):
    return dict(value, eval={**value["eval"], **extra})


def cases():
    def real(name):
        return {E: (REAL/name).read_bytes()}
    full = lock(PROFILE, IDS + ["arith-9"], [score("exact"), score("concise", ">=", "0.1")], cost=TASK_COST,
                interventions=matchers({"field": "attribute", "key": "source", "equals": "human-handoff"},
                                       {"field": "event_name", "equals": "approval"},
                                       {"field": "metadata", "key": "handoff", "equals": "human"}))
    yield Case("pos-real-log", full, real("run-1.json"), "completed",
               notes=["arith-3's concise score is NaN (metric_error); arith-4 is P and arith-6 is N (fail); arith-7's "
                      "scorer raised and arith-8's solver raised (task_error); arith-6 used a model with no price"])
    yield Case("pos-real-labels-and-object-value", lock(PROFILE, IDS, [
        label("exact", "C", "P"), score("rubric/facts"), score("rubric/tone", "==", "0.5")]), real("run-1.json"), "completed")
    yield Case("pos-real-two-samples", lock(PROFILE, IDS, [score("exact")]), real("first-two.json"), "completed",
               notes=["six cases are missing from this log"])
    yield Case("pos-real-edited-any", lock(PROFILE, IDS, [score("exact")]), real("edited.json"), "completed",
               notes=["arith-1 was marked as not valid: task_error; arith-2 was edited from I to C: human"])
    yield Case("pos-real-edited-automated", lock(PROFILE, IDS, [score("exact", source="automated")]), real("edited.json"),
               "completed", notes=["the edited score of arith-2 is not read: score_missing"])
    yield Case("neg-real-two-epochs", lock(PROFILE, IDS, [score("exact")]), real("two-epochs.json"), "failed",
               "import_wrong_shape")
    yield Case("neg-real-no-samples", lock(PROFILE, IDS, [score("exact")]), real("no-samples.json"), "failed",
               "import_wrong_shape")
    base = lock(PROFILE, ["c1", "c2", "c3"], [score("acc")])
    ok = [sample(f"c{n}", {"acc": scored("C")}) for n in range(1, 4)]
    good = log(ok)
    yield Case("pos-all-pass", base, {E: text(good)}, "completed")
    yield Case("pos-missing-case", base, {E: text(log(ok[:2], status="cancelled"))}, "completed")
    yield Case("pos-extra-row", base, {E: text(log(ok + [sample("c9")], status="error"))}, "completed")
    yield Case("pos-integer-ids", lock(PROFILE, ["1", "2", "10"], [score("acc")]),
               {E: text(log([sample(n, {"acc": scored(1)}) for n in (10, 2, 1)]))}, "completed")
    nan, inf = float("nan"), float("inf")
    values = [("C", 1), ("I", 0), ("P", 0.5), ("N", 0), (True, 1), (0.75, 0), ("yes", 0), ("1", 0), ("c", 0), ([1], 0),
              ({"a": 1}, 0), (nan, 0), (inf, 0), (None, 0)]
    yield Case("pos-score-values", lock(PROFILE, [f"v{n:02d}" for n in range(len(values) + 2)], [score("acc", ">=", "0.5")]),
               {E: raw(log([sample(f"v{n:02d}", {"acc": scored(value)}) for n, (value, _) in enumerate(values)]
                           + [sample("v14", {"other": scored(1)}), sample("v15", scores=None) | {"scores": None}]))},
               "completed", notes=["C, P, true and 0.75 pass; I and N fail; other text, a list, an object and Infinity are "
                                   "score_not_numeric; NaN is metric_error; null and no score are score_missing"])
    yield Case("pos-label-values", lock(PROFILE, [f"v{n:02d}" for n in range(len(values))], [label("acc", "C", "yes", "1")]),
               {E: raw(log([sample(f"v{n:02d}", {"acc": scored(value)}) for n, (value, _) in enumerate(values)]))},
               "completed", notes=["a value that is not text is label_missing, NaN is metric_error"])
    nested = [sample("c1", {"rubric": scored({"tone": 1, "facts": "C"})}),
              sample("c2", {"rubric": scored({"tone": None}), "rubric/tone": scored(1)}),
              sample("c3", {"rubric": scored({"tone": 1}), "rubric/tone": scored(1)})]
    yield Case("pos-object-value-names", lock(PROFILE, ["c1", "c2", "c3"], [score("rubric/tone")]),
               {E: text(log(nested))}, "completed", notes=["c3 has two items of that name: score_ambiguous"])
    edited = [sample("c1", {"acc": scored("C", history=[{"value": "I"}, {"value": "C"}])}),
              sample("c2", {"acc": scored("C", history=None)}),
              sample("c3", {"acc": scored({"x": 1}, history=[{"value": {"x": 0}}])})]
    for source in ("any", "human", "automated"):
        yield Case(f"pos-edited-score-{source}", lock(PROFILE, ["c1", "c2"], [score("acc", source=source)]),
                   {E: text(log(edited))}, "completed")
    yield Case("pos-edited-object-value", lock(PROFILE, ["c3"], [score("acc/x", source="human")]), {E: text(log(edited))},
               "completed")
    errors = [sample("c1", {"acc": scored("C")}, error={"message": "boom"}), sample("c2", {"acc": scored("C")}, error=None),
              sample("c3", {"acc": scored("C")}, invalidation={"author": "a"})]
    yield Case("pos-task-errors", base, {E: text(log(errors))}, "completed")
    yield from _costs()
    events = [{"event": "input", "source": "input"}, {"event": "approval", "approver": "human"},
              {"event": "approval", "approver": "auto"}, {"event": "info", "level": 2.0, "flag": True}, {"event": 7}, {}]
    marks = [sample("c1", {"acc": scored("C")}, events=events, metadata={"handoff": "human"}), sample("c2"),
             sample("c3", metadata=None, events=None)]
    yield Case("pos-interventions-each-matcher", dict(base, interventions=matchers(
        {"field": "event_name", "equals": "input"}, {"field": "attribute", "key": "source", "equals": "input"},
        {"field": "attribute", "key": "approver", "equals": "human"}, {"field": "attribute", "key": "level", "equals": "2"},
        {"field": "metadata", "key": "handoff", "equals": "human"})), {E: text(log(marks))}, "completed",
        notes=["the input event matches twice and counts once: four in all"])
    yield Case("pos-ignored-keys", base, {E: text(log([dict(ok[0], zeta=1, Alpha=2), *ok[1:]]))}, "completed")
    yield Case("pos-ignored-keys-cap-64", base, {E: text(log([many_keys(ok[0])]))}, "completed")
    bare = {"version": 2, "status": "success", "eval": {}, "samples": ok}
    yield Case("pos-nothing-declared", base, {E: text(bare)}, "completed")
    yield Case("pos-empty-declared", base, {E: text(with_eval(good, eval_id="", dataset={"name": ""}, packages=[]))},
               "completed")
    yield Case("pos-nan-outside-scores", base, {E: raw(dict(good, results={"value": nan, "low": -inf}))}, "completed")
    yield from (case for case in json_negatives(base, good, E, row_depth=2) if case.name != "neg-nan")
    yield Case("neg-nan-spelled-otherwise", base, {E: raw(dict(good, x=nan)).replace(b"NaN", b"nan")}, "failed",
               "import_malformed_json")
    yield Case("neg-eval-archive", base, {E: b"PK\x03\x04\x14\x00\x00\x00\x08\x00header.json"}, "failed",
               "import_malformed_json", notes=["a .eval file is a zip archive"])
    first = ok[0]
    wrong = {"array-top-level": [good], "no-version": {k: v for k, v in good.items() if k != "version"},
             "version-is-text": dict(good, version="2"), "version-is-a-decimal": dict(good, version=2.0),
             "no-eval": {k: v for k, v in good.items() if k != "eval"}, "no-status": dict(good, status=None),
             "samples-is-an-object": dict(good, samples={}), "sample-is-text": log(["c1"]), "id-is-null": log([dict(first, id=None)]),
             "id-is-a-boolean": log([dict(first, id=True)]), "id-is-a-decimal": log([dict(first, id=1.5)]),
             "epoch-is-missing": log([{k: v for k, v in first.items() if k != "epoch"}]),
             "scores-is-an-array": log([dict(first, scores=[])]), "score-is-text": log([dict(first, scores={"acc": "C"})]),
             "history-is-an-object": log([dict(first, scores={"acc": scored("C", history={})})]),
             "metadata-is-text": log([dict(first, metadata="x")]), "usage-is-an-array": log([dict(first, model_usage=[])]),
             "usage-entry-is-a-number": log([dict(first, model_usage={"m": 1})]),
             "events-is-an-object": log([dict(first, events={})]), "event-is-text": log([dict(first, events=["input"])]),
             "error-retries-is-an-object": log([dict(first, error_retries={})]),
             "second-epoch": log([first, dict(ok[1], epoch=2)]), "epochs-in-config": with_eval(good, config={"epochs": 3})}
    for name, value in wrong.items():
        yield Case(f"neg-{name}", base, {E: text(value)}, "failed", "import_wrong_shape")
    yield Case("pos-epochs-written-as-a-decimal", base, {E: text(with_eval(good, config={"epochs": 1.0}))}, "completed")
    yield Case("neg-version-1", base, {E: text(dict(good, version=1, eval=None))}, "failed", "import_unknown_version")
    yield Case("neg-version-3", base, {E: text(dict(good, version=3))}, "failed", "import_unknown_version")
    yield Case("neg-status-started", base, {E: text(dict(good, status="started"))}, "failed", "import_bad_value")
    for name, extra in (("eval-id-is-a-number", {"eval_id": 7}), ("eval-id-257-characters", {"eval_id": "x" * 257}),
                        ("dataset-name-is-an-array", {"dataset": {"name": []}}),
                        ("tool-version-is-a-number", {"packages": {"inspect_ai": 3}})):
        yield Case(f"neg-{name}", base, {E: text(with_eval(good, **extra))}, "failed", "import_bad_value")
    yield Case("neg-case-id-129-bytes", base, {E: text(log(ok + [sample("x" * 129)]))}, "failed", "import_bad_case_id")
    yield Case("neg-case-id-zero-width", base, {E: text(log(ok + [sample("a​b")]))}, "failed", "import_bad_case_id")
    yield Case("neg-duplicate-case", base, {E: text(log(ok + [ok[0]]))}, "failed", "import_duplicate_case")
    yield Case("neg-duplicate-integer-and-text", base, {E: text(log([sample(5), sample("5")]))}, "failed",
               "import_duplicate_case")
    yield Case("neg-no-matching-rows", base, {E: text(log([sample("c8")]))}, "failed", "import_no_rows")
    yield Case("neg-empty-samples", base, {E: text(log([]))}, "failed", "import_no_rows")
    yield Case("neg-too-large-string", base, {E: text(log(ok + [sample("c9", {"@@LONG@@": scored(1)})]))}, "failed",
               "import_too_large", recipe={"file": E, "expand": ["@@LONG@@", "x", 1024 * 1024 + 1]})
    yield Case("neg-file-over-64-mib", base, {E: text(good)}, "failed", "import_too_large",
               recipe={"file": E, "pad_spaces_to": 64 * 1024 * 1024 + 1})
    yield from replay(base, good, E)
    costed = lock(PROFILE, ["c1"], [score("acc")], cost=TASK_COST)
    yield from long_decimals(
        (costed, {E: raw(log([sample("c1", {"acc": scored(1)}, model_usage={"m": {"total_cost": LONG}})]))}),
        (dict(costed, cost=None, interventions=matchers({"field": "metadata", "key": "rate", "equals": "0.1"},
                                                        {"field": "attribute", "key": "rate", "equals": "0.1"})),
         {E: raw(log([sample("c1", {"acc": scored(1)}, metadata={"rate": LONG}, events=[{"event": "info", "rate": LONG}])]))}),
        (base, {E: raw(dict(good, stats={"seconds": LONG}))}), exact=True)
    yield from many_separators(base, E, raw(dict(good, stats="@@MANY@@")))
    other = {"files": ["0" * 64], "run_refs": ["SKWzJLUguXHT4wh7qSygEz"]}
    yield Case("replay-same-eval-id-scored-again", base, {E: text(log(ok[:2]))}, "failed", "import_duplicate_export",
               prior=other)
    yield Case("replay-new-eval-id-imports", base, {E: text(with_eval(good, eval_id="new"))}, "completed", prior=other)
    for name, change in (("scope-task", {"cost": cost("tool_docs", "task")}),
                         ("tag-matcher", {"interventions": matchers({"field": "tag", "equals": "x"})}),
                         ("options", {"options": {"epoch": 1}})):
        bad = {**copy.deepcopy(base), **change}
        yield Case(f"lock-refused-{name}", bad, {E: text(good)}, "lock_refused", "lock_invalid", raw_lock=raw_lock(bad))


def _costs():
    price = {"input_tokens": 7, "total_cost": 2.85e-06}
    model = [{"event": "model"}]
    rows = {"a-two-models": {"model_usage": {"m": price, "n": {"total_cost": 0.1}}},
            "b-one-unpriced": {"model_usage": {"m": price, "n": {"input_tokens": 1}}},
            "c-null-price": {"model_usage": {"m": {"total_cost": None}}}, "d-no-call": {"model_usage": {}},
            "e-call-without-usage": {"model_usage": {}, "events": model}, "f-absent": {"model_usage": None},
            "g-retried": {"model_usage": {"m": price}, "error_retries": [{"message": "x"}]},
            "h-long-float": {"model_usage": {"m": {"total_cost": 0.00030000000000000003}}},
            "i-errored": {"model_usage": {"m": price}, "error": {"message": "x"}}}
    base = lock(PROFILE, list(rows), [score("acc")], cost=TASK_COST)
    data = text(log([sample(name, {"acc": scored("C")}, **extra) for name, extra in rows.items()]))
    yield Case("pos-cost-task_and_eval", base, {E: data}, "completed",
               notes=["known: a, d (0), h, i; unknown: b, c, e, f, g"])
    one = lock(PROFILE, ["c1"], [score("acc")], cost=TASK_COST)
    for name, value in (("negative", -0.01), ("too-big", 1e9), ("text", "0.01"), ("nan", float("nan"))):
        yield Case(f"neg-cost-{name}", one, {E: raw(log([sample("c1", model_usage={"m": {"total_cost": value}})]))},
                   "failed", "import_bad_cost")
    yield Case("neg-cost-bad-beside-unknown", one, {E: raw(log([sample("c1", error_retries=[{}], model_usage={
        "m": {}, "n": {"total_cost": -1}})]))}, "failed", "import_bad_cost",
        notes=["a bad value fails the import also where the case's cost would be unknown"])
    yield Case("neg-cost-sum-too-big", one, {E: raw(log([sample("c1", model_usage={
        "m": {"total_cost": 6e8}, "n": {"total_cost": 6e8}})]))}, "failed", "import_bad_cost")
