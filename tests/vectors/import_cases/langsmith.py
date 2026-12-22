"""langsmith-runs-v1 importer cases (spec 7.1). The real-export cases use the provisional hand-built fixture."""
from __future__ import annotations

import copy
import json
import uuid

from _shared import (Case, LONG, cost, json_negatives, label, lock, long_decimals, many_keys, matchers, raw_lock,
                     replay, score, text)
from make_import_vectors import FIXTURES


PROFILE = "langsmith-runs-v1"
REAL = FIXTURES/"langsmith"
E, S = "1-export.json", "2-feedback.json"
SESSION = "11111111-2222-4333-8444-555555555555"


def uid(label_text: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"tallylock-langsmith-vectors/{label_text}"))


def example(n: int) -> str:
    return uid(f"example-{n}")


def run(name, *, n=None, parent=None, trace=None, error=None, total_cost=None, tags=None, metadata=None,
        run_type="chain", status=None, session=SESSION, **extra):
    me = uid(name)
    return {"id": me, "name": name.split("#")[0], "start_time": "2026-12-17 09:00:00+00:00", "run_type": run_type,
            "end_time": "2026-12-17 09:00:01+00:00", "extra": {"metadata": metadata or {}}, "error": error,
            "serialized": None, "events": [], "inputs": {}, "outputs": None, "reference_example_id":
            None if n is None else example(n), "parent_run_id": None if parent is None else uid(parent), "tags": tags,
            "attachments": {}, "session_id": session, "child_run_ids": None, "child_runs": None, "feedback_stats": None,
            "app_path": None, "manifest_id": None, "status": status or ("error" if error else "success"),
            "prompt_tokens": None, "completion_tokens": None, "total_tokens": None, "prompt_token_details": None,
            "completion_token_details": None, "first_token_time": None, "total_cost": total_cost, "prompt_cost": None,
            "completion_cost": None, "prompt_cost_details": None, "completion_cost_details": None,
            "parent_run_ids": None, "trace_id": uid(trace or name), "dotted_order": "", "in_dataset": None, **extra}


def feedback(run_name, key, *, score_value=None, value=None, source="model"):
    return {"id": uid(f"fb-{run_name}-{key}-{source}-{score_value}-{value}"), "created_at": None, "modified_at": None,
            "run_id": uid(run_name), "trace_id": uid(run_name), "key": key, "score": score_value, "value": value,
            "comment": None, "correction": None,
            "feedback_source": None if source is None else {"type": source, "metadata": {}, "user_id": None,
                                                            "user_name": None},
            "session_id": SESSION, "feedback_thread_id": None, "start_time": None, "comparative_experiment_id": None,
            "feedback_group_id": None, "extra": None}


def roots(count):
    return [run(f"root-{n}", n=n) for n in range(1, count + 1)]


def passing(count):
    return [feedback(f"root-{n}", "correctness", score_value=1) for n in range(1, count + 1)]


def files(runs, entries=None):
    out = {E: text(runs)}
    if entries is not None:
        out[S] = text(entries)
    return out


def cases():
    meta = json.loads((REAL/"meta.json").read_text())
    real = {E: (REAL/"runs.json").read_bytes(), S: (REAL/"feedback.json").read_bytes()}
    full = lock(PROFILE, meta["example_ids"], [score("correctness", source="automated"), score("is_concise", "==", "1")],
                cost=cost("tool_docs"), interventions=matchers({"field": "tag", "equals": "human-in-the-loop"},
                                                               {"field": "span_name", "equals": "human_approval"},
                                                               {"field": "metadata", "key": "handoff", "equals": "human"}))
    yield Case("pos-real-export", full, real, "completed", notes=["provisional fixture, not a recorded export"])
    yield Case("pos-real-human-feedback", lock(PROFILE, meta["example_ids"][:2], [score("user_rating", source="human")]),
               real, "completed")
    base = lock(PROFILE, [example(n) for n in range(1, 4)], [score("correctness")])
    yield Case("pos-all-pass", base, files(roots(3), passing(3)), "completed")
    mixed = [run("root-1", n=1), run("root-2", n=2), run("root-3", n=3, error="ValueError('boom')")]
    entries = [feedback("root-1", "correctness", score_value=1), feedback("root-2", "correctness", score_value=0),
               feedback("root-3", "correctness", score_value=1)]
    yield Case("pos-mixed-pass-fail-error", base, files(mixed, entries), "completed")
    yield Case("pos-status-error-is-task-error", base, files([run("root-1", n=1, status="error"), *roots(3)[1:]],
                                                            passing(3)), "completed")
    yield Case("pos-missing-case", base, files(roots(2), passing(2)), "completed")
    yield Case("pos-extra-rows", base, files(roots(3) + [run("root-9", n=9), run("warmup")], passing(3)), "completed",
               notes=["one root names an unlocked example, one names none: both are extra rows"])
    yield Case("pos-without-feedback", base, files(roots(3)), "completed")
    errors = [run("root-1", n=1), run("root-2", n=2), run("root-3", n=3), run("root-4", n=4)]
    error_feedback = [feedback("root-2", "correctness", score_value=1), feedback("root-2", "correctness", score_value=0),
                      feedback("root-3", "correctness", value="yes"), feedback("root-4", "correctness")]
    yield Case("pos-error-codes", lock(PROFILE, [example(n) for n in range(1, 5)], [score("correctness")]),
               files(errors, error_feedback), "completed",
               notes=["score_missing, score_ambiguous, score_missing (string value only), score_missing (null)"])
    numeric = [feedback("root-1", "correctness", score_value="@@TEXT@@")]
    data = text(numeric).replace(b'"@@TEXT@@"', b'{"v": 1}')
    yield Case("pos-score-not-numeric", lock(PROFILE, [example(1)], [score("correctness")]),
               {E: text(roots(1)), S: data}, "completed")
    labels = [feedback("root-1", "verdict", value="correct"), feedback("root-2", "verdict", value="wrong"),
              feedback("root-3", "verdict", value=7)]
    yield Case("pos-label-condition", lock(PROFILE, [example(n) for n in range(1, 4)], [label("verdict", "correct")]),
               files(roots(3), labels), "completed", notes=["a number value is label_missing"])
    booleans = [feedback("root-1", "ok", score_value=True), feedback("root-2", "ok", score_value=False)]
    yield Case("pos-boolean-scores", lock(PROFILE, [example(1), example(2)], [score("ok", "==", "1")]),
               files(roots(2), booleans), "completed")
    sources = [feedback("root-1", "q", score_value=1, source="app"), feedback("root-2", "q", score_value=1, source="api"),
               feedback("root-3", "q", score_value=1, source="auto_eval"),
               feedback("root-4", "q", score_value=1, source="reviewer-bot"), feedback("root-5", "q", score_value=1,
                                                                                       source=None)]
    five = [example(n) for n in range(1, 6)]
    for source in ("any", "human", "automated"):
        yield Case(f"pos-feedback-sources-{source}", lock(PROFILE, five, [score("q", source=source)]),
                   files(roots(5), sources), "completed")
    other = [feedback("root-1", "correctness", score_value=1), feedback("child-1", "correctness", score_value=0)]
    yield Case("pos-feedback-on-child-ignored", lock(PROFILE, [example(1)], [score("correctness")]),
               files([run("root-1", n=1), run("child-1", parent="root-1", trace="root-1")], other), "completed")
    costed = [run("root-1", n=1, total_cost="0.0012"), run("root-2", n=2, total_cost="@@NUM@@"),
              run("root-3", n=3), run("root-4", n=4, total_cost="0"), run("root-5", n=5, total_cost="1E-3"),
              run("child-5", parent="root-5", trace="root-5", total_cost="0.5")]
    data = text(costed).replace(b'"@@NUM@@"', b"0.00150")
    yield Case("pos-cost-string-number-unknown-zero", lock(PROFILE, five, [score("correctness")],
                                                           cost=cost("tool_docs")),
               {E: data, S: text(passing(5))}, "completed", notes=["child costs are never added (rollup on the root)"])
    marks = [run("root-1", n=1, tags=["human-in-the-loop"]),
             run("approval#1", parent="root-1", trace="root-1", tags=["human-in-the-loop"], metadata={"handoff": "human"}),
             run("approval#2", parent="root-1", trace="root-1", metadata={"handoff": "human", "level": 2}),
             run("root-2", n=2, metadata={"level": 2})]
    yield Case("pos-interventions-each-matcher", lock(PROFILE, [example(1), example(2)], [score("correctness")],
                                                      interventions=matchers(
        {"field": "span_name", "equals": "approval"}, {"field": "tag", "equals": "human-in-the-loop"},
        {"field": "metadata", "key": "handoff", "equals": "human"}, {"field": "metadata", "key": "level",
                                                                     "equals": "2"})),
        files(marks, passing(2)), "completed", notes=["approval#1 matches three matchers and counts once"])
    yield Case("pos-ignored-keys", base, files([run("root-1", n=1, zeta=1, alpha=2), *roots(3)[1:]], passing(3)),
               "completed")
    yield Case("pos-ignored-keys-cap-64", base, files([many_keys(run("root-1", n=1))], passing(1)), "completed")
    yield from json_negatives(base, roots(3), E, {S: text(passing(3))})
    yield Case("neg-not-an-array", base, files({"runs": roots(3)}), "failed", "import_wrong_shape")
    yield Case("neg-missing-trace-id", base, files([{k: v for k, v in run("root-1", n=1).items() if k != "trace_id"}]),
               "failed", "import_wrong_shape")
    upper = [dict(item, run_type="CHAIN") for item in roots(3)]
    yield Case("neg-v2-uppercase-run-type", base, files(upper), "failed", "import_unknown_version")
    v2 = [{**{k: v for k, v in item.items() if k != "session_id"}, "project_id": SESSION} for item in roots(3)]
    yield Case("neg-v2-project-id", base, files(v2), "failed", "import_unknown_version")
    yield Case("neg-not-a-uuid", base, files([dict(roots(1)[0], id="run-1")]), "failed", "import_bad_value")
    yield Case("neg-session-id-not-text", base, files([dict(roots(1)[0], session_id={"id": SESSION}), *roots(3)[1:]]),
               "failed", "import_bad_value", notes=["found by the importer fuzz: an object here once crashed"])
    yield Case("neg-case-id-129-bytes", base, files(roots(3) + [dict(run("root-9"), reference_example_id="a" * 129)]),
               "failed", "import_bad_case_id")
    yield Case("neg-case-id-zero-width", base, files(roots(3) + [dict(run("root-9"), reference_example_id="a​b")]),
               "failed", "import_bad_case_id")
    yield Case("neg-duplicate-case", base, files(roots(3) + [run("root-1#again", n=1)]), "failed",
               "import_duplicate_case")
    yield Case("neg-no-matching-rows", base, files([run("root-8", n=8)]), "failed", "import_no_rows")
    one = lock(PROFILE, [example(1)], [score("correctness")], cost=cost("tool_docs"))
    for name, value in (("negative", "-0.01"), ("too-big", "1e9"), ("nan-string", "NaN"),
                        ("19-digits", "0.0000000000000000001"), ("boolean", True), ("not-a-number", "cheap")):
        yield Case(f"neg-cost-{name}", one, files([run("root-1", n=1, total_cost=value)]), "failed", "import_bad_cost")
    yield Case("neg-too-large-string", base, files(roots(3) + [run("@@LONG@@", n=9)]), "failed", "import_too_large",
               recipe={"file": E, "expand": ["@@LONG@@", "x", 1024 * 1024 + 1]})
    yield from replay(base, roots(3), E, {S: text(passing(3))})
    yield from long_decimals(
        (one, files([run("root-1", n=1, total_cost=str(LONG))])),
        (dict(one, interventions=matchers({"field": "metadata", "key": "rate", "equals": "0.1"})),
         files([run("root-1", n=1, metadata={"rate": LONG})])),
        (base, files([dict(roots(1)[0], total_cost=LONG), *roots(3)[1:]])))
    renamed = [dict(item, id=uid(f"rerun-{n}"), trace_id=uid(f"rerun-{n}")) for n, item in enumerate(roots(3), 1)]
    yield Case("replay-same-run-ref", base, files(renamed), "failed", "import_duplicate_export",
               prior={"files": ["0" * 64], "run_refs": [SESSION]})
    other_session = [dict(item, session_id=uid("other-session")) for item in renamed]
    yield Case("replay-other-run-ref-imports", base, files(other_session), "completed",
               prior={"files": ["0" * 64], "run_refs": [SESSION]})
    mixed_sessions = [dict(renamed[0], session_id=uid("s-a")), *renamed[1:]]
    yield Case("replay-mixed-sessions-no-run-ref", base, files(mixed_sessions), "completed",
               prior={"files": ["0" * 64], "run_refs": [SESSION]}, notes=["rows do not share one session: run_ref null"])
    for scope in ("task_and_eval",):
        bad = copy.deepcopy(base)
        bad["cost"] = cost("tool_docs", scope)
        yield Case(f"lock-refused-scope-{scope}", bad, files(roots(3)), "lock_refused", "lock_invalid",
                   raw_lock=raw_lock(bad))
    bad = copy.deepcopy(base)
    bad["interventions"] = {"matchers": [{"field": "event_name", "equals": "x"}]}
    yield Case("lock-refused-event-matcher", bad, files(roots(3)), "lock_refused", "lock_invalid", raw_lock=raw_lock(bad))
