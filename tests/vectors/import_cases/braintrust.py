"""braintrust-events-v1 importer cases (spec 7.1). The real-export cases use the provisional hand-built fixture."""
from __future__ import annotations

import copy
import json
import uuid

from _shared import (Case, LONG, cost, json_negatives, lock, long_decimals, many_keys, matchers, raw_lock, replay,
                     score, text)
from make_import_vectors import FIXTURES


PROFILE = "braintrust-events-v1"
REAL = FIXTURES/"braintrust"
E = "1-export.json"
EXPERIMENT = "0e9b5a77-6d1c-4a4e-8b0e-1c2d3e4f5a6b"
DATASET = "5d4c3b2a-1f0e-4d9c-8b7a-6f5e4d3c2b1a"


def uid(text_label: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"tallylock-braintrust-vectors/{text_label}"))


def example(n: int) -> str:
    return uid(f"example-{n}")


def event(name, *, root, parents=(), kind=None, n=None, scores=None, error=None, cost_value=None, purpose=None,
          tags=None, metadata=None, xact="1000", experiment=EXPERIMENT, span_name=None, **extra):
    metrics = {"start": 1797500000.5}
    if cost_value is not None:
        metrics["estimated_cost"] = cost_value
    attributes = {"name": span_name or name.split("#")[0], "type": kind}
    if purpose:
        attributes["purpose"] = purpose
    origin = None if n is None else {"object_type": "dataset", "object_id": DATASET, "id": example(n), "_xact_id": "1",
                                     "created": "2026-12-16T00:00:00Z"}
    return {"id": uid(name), "_xact_id": xact, "created": "2026-12-17T09:00:00Z", "project_id": uid("project"),
            "experiment_id": experiment, "input": None, "output": None, "expected": None, "error": error,
            "scores": scores, "metadata": metadata, "tags": tags, "metrics": metrics, "context": None,
            "span_id": uid(f"span-{name}"), "span_parents": [uid(f"span-{p}") for p in parents] or None,
            "root_span_id": uid(f"span-{root}"), "span_attributes": attributes, "is_root": name == root,
            "origin": origin, **extra}


def roots(count, value=1):
    return [event(f"root-{n}", root=f"root-{n}", kind="eval", n=n, scores={"exact": value}) for n in range(1, count + 1)]


def fetch(events):
    return text({"events": events, "cursor": None})


def cases():
    meta = json.loads((REAL/"meta.json").read_text())
    real = {E: (REAL/"events.json").read_bytes()}
    full = lock(PROFILE, meta["example_ids"], [score("exact")], cost=cost("tool_docs", "task_and_eval"),
                interventions=matchers({"field": "tag", "equals": "human-in-the-loop"},
                                       {"field": "span_name", "equals": "human_approval"},
                                       {"field": "metadata", "key": "handoff", "equals": "human"},
                                       {"field": "span_type", "equals": "tool"}))
    yield Case("pos-real-export", full, real, "completed", notes=["provisional fixture, not a recorded export"])
    yield Case("pos-real-human-review", lock(PROFILE, meta["example_ids"][:3], [score("human_ok", source="human")]),
               real, "completed")
    base = lock(PROFILE, [example(n) for n in range(1, 4)], [score("exact")])
    yield Case("pos-all-pass-fetch-response", base, {E: fetch(roots(3))}, "completed")
    yield Case("pos-all-pass-plain-array", base, {E: text(roots(3))}, "completed")
    mixed = [event("root-1", root="root-1", kind="eval", n=1, scores={"exact": 1}),
             event("root-2", root="root-2", kind="eval", n=2, scores={"exact": 0}),
             event("root-3", root="root-3", kind="eval", n=3, scores={"exact": 1}, error={"message": "boom"})]
    yield Case("pos-mixed-pass-fail-error", base, {E: fetch(mixed)}, "completed")
    yield Case("pos-missing-case", base, {E: fetch(roots(2))}, "completed")
    yield Case("pos-extra-rows", base, {E: fetch(roots(3) + [event("root-9", root="root-9", n=9, scores={"exact": 1}),
                                                             event("warmup", root="warmup")])}, "completed")
    errors = [event("root-1", root="root-1", n=1), event("root-2", root="root-2", n=2, scores={"exact": None}),
              event("root-3", root="root-3", n=3, scores={"exact": "high"}), event("root-4", root="root-4", n=4,
                                                                                    scores={"exact": True})]
    yield Case("pos-error-codes", lock(PROFILE, [example(n) for n in range(1, 5)], [score("exact")]),
               {E: fetch(errors)}, "completed",
               notes=["score_missing (no key), score_missing (null), score_not_numeric (text), score_not_numeric "
                      "(boolean: only LangSmith allows booleans)"])
    newer = event("root-2#v2", root="root-2", kind="eval", n=2, scores={"exact": 1}, xact="1001", id=uid("root-2"),
                  span_id=uid("span-root-2"))
    older = event("root-2", root="root-2", kind="eval", n=2, scores={"exact": 0}, xact="999")
    yield Case("pos-dedup-by-xact-id", base, {E: fetch([older, *roots(3)[:1], newer, roots(3)[2]])}, "completed",
               notes=["root-2 keeps _xact_id 1001 (exact 1), so 999 < 1001 compared as integers, not text"])
    reviewed = [event("root-1", root="root-1", kind="eval", n=1, scores={"exact": 1}),
                event("review-1", root="root-1", parents=["root-1"], kind="review", scores={"exact": 1}),
                event("root-2", root="root-2", kind="eval", n=2, scores={"exact": 1}),
                event("review-2", root="root-2", parents=["root-2"], kind="review", scores={"exact": None})]
    two = [example(1), example(2)]
    for source in ("any", "human", "automated"):
        yield Case(f"pos-review-span-{source}", lock(PROFILE, two, [score("exact", source=source)]),
                   {E: fetch(reviewed)}, "completed")
    tree = [event("root-1", root="root-1", kind="eval", n=1, scores={"exact": 1}, cost_value=9),
            event("task-1", root="root-1", parents=["root-1"], kind="task"),
            event("llm-1", root="root-1", parents=["root-1", "task-1"], kind="llm", cost_value=0.0012),
            event("scorer-1", root="root-1", parents=["root-1"], kind="score", purpose="scorer"),
            event("judge-1", root="root-1", parents=["root-1", "scorer-1"], kind="llm", cost_value=0.0005),
            event("deep-1", root="root-1", parents=["judge-1"], kind="llm", cost_value=0.0001),
            event("purpose-1", root="root-1", parents=["root-1"], kind="function", purpose="scorer"),
            event("judge-1b", root="root-1", parents=["purpose-1"], kind="llm", cost_value=0.0002),
            event("root-2", root="root-2", kind="eval", n=2, scores={"exact": 1}),
            event("llm-2", root="root-2", parents=["root-2"], kind="llm"),
            event("root-3", root="root-3", kind="eval", n=3, scores={"exact": 1}),
            event("tool-3", root="root-3", parents=["root-3"], kind="tool")]
    for scope in ("task", "task_and_eval"):
        yield Case(f"pos-cost-{scope}", lock(PROFILE, [example(n) for n in range(1, 4)], [score("exact")],
                                             cost=cost("tool_docs", scope)), {E: fetch(tree)}, "completed",
                   notes=["root's own estimated_cost never counts; an llm span under a scorer is eval cost; "
                          "case 2's llm span has no cost (unknown); case 3 has no llm span (zero)"])
    marks = [event("root-1", root="root-1", kind="eval", n=1, scores={"exact": 1}, tags=["human-in-the-loop"]),
             event("approval-1", root="root-1", parents=["root-1"], kind="tool", span_name="human_approval",
                   tags=["human-in-the-loop"], metadata={"handoff": "human", "level": 2}),
             event("scorer-1", root="root-1", parents=["root-1"], kind="score", span_name="human_approval",
                   tags=["human-in-the-loop"]),
             event("root-2", root="root-2", kind="eval", n=2, scores={"exact": 1}, metadata={"level": 2.0})]
    yield Case("pos-interventions-each-matcher", lock(PROFILE, two, [score("exact")], interventions=matchers(
        {"field": "span_name", "equals": "human_approval"}, {"field": "span_type", "equals": "tool"},
        {"field": "tag", "equals": "human-in-the-loop"}, {"field": "metadata", "key": "level", "equals": "2"})),
        {E: fetch(marks)}, "completed", notes=["approval-1 matches four matchers and counts once; eval spans never "
                                               "count; metadata 2.0 reads as 2"])
    yield Case("pos-ignored-keys", base, {E: fetch([dict(roots(3)[0], zeta=1, alpha=2), *roots(3)[1:]])}, "completed")
    yield Case("pos-ignored-keys-cap-64", base, {E: fetch([many_keys(roots(1)[0])])}, "completed")
    yield from json_negatives(base, roots(3), E)
    yield Case("neg-object-without-events", base, {E: text({"rows": roots(3)})}, "failed", "import_wrong_shape")
    yield Case("neg-row-without-span-id", base, {E: fetch([{k: v for k, v in roots(1)[0].items() if k != "span_id"}])},
               "failed", "import_wrong_shape")
    yield Case("neg-xact-id-not-digits", base, {E: fetch([dict(roots(1)[0], _xact_id="1000a"), *roots(3)[1:]])},
               "failed", "import_bad_value")
    yield Case("neg-xact-id-41-digits", base, {E: fetch([dict(roots(1)[0], _xact_id="1" * 41), *roots(3)[1:]])},
               "failed", "import_bad_value")
    yield Case("neg-same-id-and-xact-differ", base, {E: fetch(roots(3) + [dict(roots(1)[0], output="changed")])},
               "failed", "import_bad_value")
    yield Case("pos-same-id-and-xact-equal", base, {E: fetch(roots(3) + [roots(1)[0]])}, "completed")
    yield Case("neg-experiment-id-not-text", base, {E: fetch([dict(roots(1)[0], experiment_id=[EXPERIMENT]),
                                                              *roots(3)[1:]])}, "failed", "import_bad_value",
               notes=["found by the importer fuzz: a list here once crashed"])
    yield Case("neg-case-id-129-bytes", base, {E: fetch(roots(3) + [dict(event("root-9", root="root-9", n=9),
                                                                         origin={"object_type": "dataset", "id": "a" * 129})])},
               "failed", "import_bad_case_id")
    yield Case("neg-case-id-zero-width", base, {E: fetch(roots(3) + [dict(event("root-9", root="root-9", n=9),
                                                                          origin={"object_type": "dataset", "id": "a​b"})])},
               "failed", "import_bad_case_id")
    yield Case("neg-duplicate-case-trials", base, {E: fetch(roots(3) + [event("root-1#trial-2", root="root-1#trial-2",
                                                                              n=1, scores={"exact": 1})])},
               "failed", "import_duplicate_case")
    yield Case("neg-no-matching-rows", base, {E: fetch([event("root-8", root="root-8", n=8, scores={"exact": 1})])},
               "failed", "import_no_rows")
    one = lock(PROFILE, [example(1)], [score("exact")], cost=cost("tool_docs"))
    for name, value in (("negative", -0.01), ("too-big", 1e9), ("text", "0.01"), ("19-digits", 0.987654)):
        events = [roots(1)[0], event("llm-1", root="root-1", parents=["root-1"], kind="llm", cost_value=value)]
        data = fetch(events).replace(b"0.987654", b"0.0000000000000000001")
        yield Case(f"neg-cost-{name}", one, {E: data}, "failed", "import_bad_cost")
    yield Case("neg-too-large-string", base, {E: fetch(roots(3) + [event("x", root="x", n=9, span_name="@@LONG@@")])},
               "failed", "import_too_large", recipe={"file": E, "expand": ["@@LONG@@", "x", 1024 * 1024 + 1]})
    yield from replay(base, {"events": roots(3), "cursor": None}, E)
    yield from long_decimals(
        (one, {E: fetch([roots(1)[0], event("llm-1", root="root-1", parents=["root-1"], kind="llm", cost_value=LONG)])}),
        (dict(one, interventions=matchers({"field": "metadata", "key": "rate", "equals": "0.1"})),
         {E: fetch([dict(roots(1)[0], metadata={"rate": LONG})])}),
        (base, {E: fetch([dict(roots(1)[0], metrics={"start": LONG}), *roots(3)[1:]])}))
    twins = [dict(roots(1)[0], metrics={"start": LONG}), dict(roots(1)[0], metrics={"start": 0.123456}), *roots(3)[1:]]
    twins = fetch(twins).replace(b"0.987654", b"0.1" + b"0" * 29 + b"1").replace(b"0.123456", b"0.1" + b"0" * 29 + b"2")
    yield Case("pos-equal-versions-31st-digit-differs", base, {E: twins}, "completed",
               notes=["the two copies of root-1 are equal in their first 28 digits, so 0.2 reads one event"])
    again = [dict(item, id=uid(f"again-{n}"), _xact_id="2000") for n, item in enumerate(roots(3), 1)]
    yield Case("replay-same-experiment-update-true", base, {E: fetch(again)}, "failed", "import_duplicate_export",
               prior={"files": ["0" * 64], "run_refs": [EXPERIMENT]},
               notes=["update=True appends to the same experiment: refused with the update=True message"])
    yield Case("replay-new-experiment-imports", base, {E: fetch([dict(item, experiment_id=uid("exp-2"))
                                                                 for item in again])}, "completed",
               prior={"files": ["0" * 64], "run_refs": [EXPERIMENT]})
    bad = copy.deepcopy(base)
    bad["pass_rule"] = {"conditions": [{"name": "exact", "source": "any", "label_in": ["yes"]}]}
    yield Case("lock-refused-label-condition", bad, {E: fetch(roots(3))}, "lock_refused", "lock_invalid",
               raw_lock=raw_lock(bad))
    bad = copy.deepcopy(base)
    bad["interventions"] = {"matchers": [{"field": "attribute", "key": "k", "equals": "v"}]}
    yield Case("lock-refused-attribute-matcher", bad, {E: fetch(roots(3))}, "lock_refused", "lock_invalid",
               raw_lock=raw_lock(bad))
