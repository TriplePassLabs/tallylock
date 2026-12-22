"""phoenix-experiment-v1 importer cases (spec 7.1)."""
from __future__ import annotations

import json

from _shared import (Case, LONG, cost, json_negatives, label, lock, long_decimals, many_keys, matchers, raw_lock,
                     replay, score, text)
from make_import_vectors import FIXTURES


PROFILE = "phoenix-experiment-v1"
REAL = FIXTURES/"phoenix"
E, S = "1-export.json", "2-spans.json"


def gid(n: int) -> str:
    import base64
    return base64.b64encode(f"DatasetExample:{n}".encode()).decode()


def annotation(name, score_value=None, label_value=None, kind="CODE", error=None, trace=None):
    return {"name": name, "annotator_kind": kind, "label": label_value, "score": score_value, "explanation": None,
            "trace_id": trace, "error": error, "metadata": {}, "start_time": "2026-12-17T09:00:00+00:00",
            "end_time": "2026-12-17T09:00:01+00:00"}


def record(n, *annotations, error=None, trace=None, **extra):
    return {"example_id": gid(n), "repetition_number": 1, "input": {"q": n}, "reference_output": {"a": n},
            "output": None if error else {"a": n}, "error": error, "latency_ms": 1.5,
            "start_time": "2026-12-17T09:00:00+00:00", "end_time": "2026-12-17T09:00:01+00:00",
            "trace_id": f"{n:032x}" if trace is None else trace, "prompt_token_count": None,
            "completion_token_count": None, "annotations": list(annotations), **extra}


def any_value(value):
    slots = dict.fromkeys(("array_value", "bool_value", "bytes_value", "double_value", "int_value", "kvlist_value",
                           "string_value"))
    key = ("bool_value" if isinstance(value, bool) else "string_value" if isinstance(value, str)
           else "int_value" if isinstance(value, int) else "double_value")
    if isinstance(value, tuple):
        key, value = value
    slots[key] = value
    return slots


def span(trace, n, name, *, parent=None, attributes=None, events=()):
    return {"attributes": [{"key": key, "value": any_value(value)} for key, value in (attributes or {}).items()],
            "dropped_attributes_count": None, "dropped_events_count": None, "dropped_links_count": None,
            "end_time_unix_nano": 1797499761709405952,
            "events": [{"attributes": [], "dropped_attributes_count": None, "name": event,
                        "time_unix_nano": 1797499761655822080} for event in events] or None,
            "flags": None, "kind": "SPAN_KIND_INTERNAL", "links": None, "name": name, "parent_span_id": parent,
            "span_id": f"{trace[-8:]}{n:08x}", "start_time_unix_nano": 1797499761704267008,
            "status": {"code": 1, "message": None}, "trace_id": trace, "trace_state": None}


def llm(trace, n, cost_value=None, parent="p"):
    attributes = {"openinference.span.kind": "LLM"}
    if cost_value is not None:
        attributes["llm.cost.total"] = cost_value
    return span(trace, n, "llm call", parent=parent, attributes=attributes)


def trace(n):
    return f"{n:032x}"


def pass_rule():
    return [score("exact")]


def files(records, spans=None):
    out = {E: text(records)}
    if spans is not None:
        out[S] = text(spans)
    return out


def cases():
    real = json.loads((REAL/"experiment.json").read_text())
    ids = json.loads((REAL/"meta.json").read_text())["example_ids"]
    real_files = {E: (REAL/"experiment.json").read_bytes(), S: (REAL/"spans.json").read_bytes()}
    full = lock(PROFILE, ids, [score("exact"), label("judged", "correct")], cost=cost("tool_docs", "task_and_eval"),
                interventions=matchers({"field": "event_name", "equals": "human.approval"},
                                       {"field": "attribute", "key": "agent.handoff", "equals": "human"}))
    yield Case("pos-real-export", full, real_files, "completed")
    yield Case("pos-real-export-task-cost", dict(full, cost=cost("lock_declared", "task")), real_files, "completed")
    yield Case("pos-real-human-review", lock(PROFILE, ids[:2], [score("human_review", source="human")]),
               real_files, "completed")
    yield Case("pos-real-decision-kind", lock(PROFILE, ids[4:5], [score("release_gate", source="automated")]),
               real_files, "completed")
    yield Case("pos-real-extra-and-missing", lock(PROFILE, ids[1:] + [gid(99)], pass_rule()), real_files, "completed")
    yield Case("pos-real-without-spans", dict(full), {E: real_files[E]}, "completed")
    base = lock(PROFILE, [gid(n) for n in range(1, 4)], pass_rule())
    ok = [record(n, annotation("exact", 1)) for n in range(1, 4)]
    yield Case("pos-all-pass", base, files(ok), "completed")
    mixed = [record(1, annotation("exact", 1)), record(2, annotation("exact", 0)),
             record(3, annotation("exact", 1), error="ValueError('boom')")]
    yield Case("pos-mixed-pass-fail-error", base, files(mixed), "completed")
    yield Case("pos-missing-case", base, files(mixed[:2]), "completed")
    yield Case("pos-extra-row", base, files(ok + [record(7, annotation("exact", 1))]), "completed")
    # Each error code Phoenix can produce; score_not_numeric and label_missing cannot occur (shape check 5).
    errors = [record(1, annotation("exact", 1), error="boom"), record(2),
              record(3, annotation("exact", 1), annotation("exact", 0)),
              record(4, annotation("exact", None, error="RuntimeError('scorer')")),
              record(5, annotation("exact", None, error="")), record(6, annotation("exact", None))]
    yield Case("pos-error-codes", lock(PROFILE, [gid(n) for n in range(1, 7)], pass_rule()), files(errors),
               "completed", notes=["task_error, score_missing, score_ambiguous, metric_error (error set, score null), "
                                   "score_missing (error empty), score_missing (null)"])
    kinds = [record(1, annotation("q", 1, kind="HUMAN")), record(2, annotation("q", 1, kind="LLM")),
             record(3, annotation("q", 1, kind="DECISION")), record(4, annotation("q", 1, kind="REVIEWER"))]
    four = [gid(n) for n in range(1, 5)]
    for source in ("any", "human", "automated"):
        yield Case(f"pos-annotator-kinds-{source}", lock(PROFILE, four, [score("q", source=source)]), files(kinds),
                   "completed")
    labels = [record(1, annotation("j", None, "correct")), record(2, annotation("j", None, "wrong")),
              record(3, annotation("j", None, None))]
    yield Case("pos-label-condition", lock(PROFILE, [gid(n) for n in range(1, 4)], [label("j", "correct")]),
               files(labels), "completed")
    exact = [record(1, annotation("exact", "@@A@@")), record(2, annotation("exact", "@@B@@")),
             record(3, annotation("exact", "@@C@@"))]
    exact_bytes = (text(exact).replace(b'"@@A@@"', b"0.5").replace(b'"@@B@@"', b"0.49999999999999999999")
                   .replace(b'"@@C@@"', b"5E-1"))
    yield Case("pos-exact-decimal-compare", lock(PROFILE, [gid(n) for n in range(1, 4)],
                                                 [score("exact", ">=", "0.5")]), {E: exact_bytes}, "completed",
               notes=["0.49999999999999999999 is below 0.5 exactly; a binary double would round it to 0.5"])
    t = {n: trace(n) for n in range(1, 8)}
    spans = [llm(t[1], 1, 0.0012), llm(t[1], 2, 0.0003),          # known: 0.0015
             llm(t[2], 1),                                          # LLM span without a cost: unknown
             span(t[3], 1, "plan"),                                 # no LLM span: zero
             llm(t[5], 1, 1), llm(t[6], 1, 0)]                      # integer cost, zero cost
    costed = [record(n, annotation("exact", 1)) for n in (1, 2, 3, 4, 5, 6)]
    six = [gid(n) for n in range(1, 7)]
    yield Case("pos-cost-known-unknown-zero", lock(PROFILE, six, pass_rule(), cost=cost("tool_docs")),
               files(costed, spans), "completed", notes=["case 4 has no span in the file: unknown"])
    evals = [record(1, annotation("exact", 1, trace=t[7])), record(2, annotation("exact", 1, trace="f" * 32))]
    yield Case("pos-cost-task-and-eval", lock(PROFILE, [gid(1), gid(2)], pass_rule(),
                                              cost=cost("lock_declared", "task_and_eval")),
               files(evals, [llm(t[1], 1, 0.001), llm(t[7], 1, 0.0005), llm(t[2], 1, 0.002)]), "completed",
               notes=["case 2 names an eval trace with no span: unknown"])
    marks = [span(t[1], 1, "approve"), span(t[1], 2, "x", attributes={"agent.handoff": "human"}),
             span(t[1], 3, "approve", attributes={"agent.handoff": "human"}, events=["human.approval", "human.approval"]),
             span(t[2], 1, "y", attributes={"tries": 2, "ok": True, "rate": 0.5})]
    yield Case("pos-interventions-each-matcher", lock(PROFILE, [gid(1), gid(2)], pass_rule(), interventions=matchers(
        {"field": "span_name", "equals": "approve"}, {"field": "attribute", "key": "agent.handoff", "equals": "human"},
        {"field": "event_name", "equals": "human.approval"}, {"field": "attribute", "key": "tries", "equals": "2"},
        {"field": "attribute", "key": "ok", "equals": "true"}, {"field": "attribute", "key": "rate", "equals": "0.5"})),
        files([record(1, annotation("exact", 1)), record(2, annotation("exact", 1))], marks), "completed",
        notes=["span 3 matches two matchers and counts once; its two events count twice; case 2 matches three "
               "attribute matchers on one span, once"])
    yield Case("pos-ignored-keys", base, files([record(1, annotation("exact", 1), tool="x", zeta=1),
                                                record(2, annotation("exact", 1), alpha=None)]), "completed")
    yield Case("pos-ignored-keys-cap-64", base, files([many_keys(record(1, annotation("exact", 1)))]), "completed")
    # Negatives.
    yield from json_negatives(base, ok, E)
    yield Case("neg-not-an-array", base, files({"records": ok}), "failed", "import_wrong_shape")
    yield Case("neg-missing-example-id", base, files([{k: v for k, v in ok[0].items() if k != "example_id"}]),
               "failed", "import_wrong_shape")
    yield Case("neg-boolean-score", base, files([record(1, annotation("exact", True))]), "failed",
               "import_wrong_shape")
    rest = [{**{k: v for k, v in item.items() if k not in ("example_id", "annotations")},
             "dataset_example_id": item["example_id"], "experiment_id": "RXhwZXJpbWVudDox", "id": "x"} for item in ok]
    yield Case("neg-rest-runs-shape", base, files(rest), "failed", "import_unknown_version")
    yield Case("neg-case-id-129-bytes", base, files(ok + [record(9, annotation("exact", 1), example_id="x" * 129)]),
               "failed", "import_bad_case_id")
    yield Case("neg-case-id-zero-width", base, files(ok + [record(9, example_id="a​b")]), "failed",
               "import_bad_case_id")
    yield Case("neg-duplicate-case-repetitions", base, files(ok + [dict(ok[0], repetition_number=2)]), "failed",
               "import_duplicate_case")
    yield Case("neg-no-matching-rows", base, files([record(8, annotation("exact", 1))]), "failed", "import_no_rows")
    one = [record(1, annotation("exact", 1))]
    for name, value in (("negative", -0.01), ("too-big", 1e9), ("19-digits", 0.987654), ("text", "0.01"),
                        ("double-value-text", ("double_value", "0.01")), ("double-value-boolean", ("double_value", True)),
                        ("int-value-text", ("int_value", "ten"))):
        data = text(one), text([llm(t[1], 1, value)])
        if value == 0.987654:
            data = data[0], data[1].replace(b"0.987654", b"0.0000000000000000001")
        yield Case(f"neg-cost-{name}", lock(PROFILE, [gid(1)], pass_rule(), cost=cost("tool_docs")),
                   {E: data[0], S: data[1]}, "failed", "import_bad_cost")
    yield Case("pos-cost-ignored-without-cost-rule", lock(PROFILE, [gid(1)], pass_rule()),
               {E: text(one), S: text([llm(t[1], 1, -1)])}, "completed")
    yield Case("neg-too-large-file", base, files(ok), "failed", "import_too_large",
               recipe={"file": E, "pad_spaces_to": 64 * 1024 * 1024 + 1})
    yield Case("neg-too-large-string", base, files(ok + [record(9, annotation("@@LONG@@", 1))]), "failed",
               "import_too_large", recipe={"file": E, "expand": ["@@LONG@@", "x", 1024 * 1024 + 1]})
    yield from replay(base, ok, E, {S: text([span(t[1], 1, "plan")])})
    yield from long_decimals(
        (lock(PROFILE, [gid(1)], pass_rule(), cost=cost("tool_docs")), files(one, [llm(t[1], 1, LONG)])),
        (lock(PROFILE, [gid(1)], pass_rule(), interventions=matchers({"field": "attribute", "key": "rate", "equals": "0.1"})),
         files(one, [span(t[1], 1, "plan", attributes={"rate": LONG})])),
        (base, files([dict(ok[0], latency_ms=LONG), *ok[1:]])))
    near = [record(1, annotation("exact", 0.5)), record(2, annotation("exact", 1))]
    near_lock = lock(PROFILE, [gid(1), gid(2)], [score("exact", ">=", "0.5")])
    from make_import_vectors import normalized_sha
    prior = {"files": ["0" * 64], "normalized": [normalized_sha(near_lock, text(near))]}
    yield Case("replay-050-equals-05", near_lock, files(near).copy() | {E: text(near).replace(b"0.5", b"0.50")},
               "failed", "import_duplicate_export", prior=prior)
    yield Case("replay-051-differs", near_lock, files(near).copy() | {E: text(near).replace(b"0.5", b"0.51")},
               "completed", prior=prior)
    renamed = files(ok)
    yield Case("paths-same-bytes-other-name", base, renamed, "completed",
               notes=["the same bytes as pos-all-pass; the folder name never reaches case-results.json"])
    # Lock refusals: Phoenix supports every basis and scope; an unknown matcher field is refused.
    bad = dict(base, interventions={"matchers": [{"field": "tag", "equals": "x"}]})
    yield Case("lock-refused-tag-matcher", bad, files(ok), "lock_refused", "lock_invalid", raw_lock=raw_lock(bad))
    bad = dict(base, options={"case_id_attribute": "x", "cost_attribute": None})
    yield Case("lock-refused-otlp-options", bad, files(ok), "lock_refused", "lock_invalid", raw_lock=raw_lock(bad))
