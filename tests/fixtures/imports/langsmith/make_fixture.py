"""Write the provisional LangSmith fixture: runs.json and feedback.json, hand-built to the langsmith 0.17.0 SDK shapes.

Provisional: not yet checked against a real export. Each Run is the full RunBase + Run field set of schemas.py
(lines 394-610) as `json.dumps([r.dict() for r in client.list_runs(project_name=EXPERIMENT)], default=str)` writes
it: UUIDs and Decimals as strings, datetimes as str(datetime). Each Feedback is the FeedbackBase + Feedback field
set (lines 703-745) as `json.dumps([f.dict() for f in client.list_feedback(run_ids=ROOT_IDS)], default=str)` writes
it. Run: python3 tests/fixtures/imports/langsmith/make_fixture.py
"""
import json
from pathlib import Path
import uuid

HERE = Path(__file__).parent
SESSION = "6f9c1d2e-0b7a-4c55-9a51-3e2f4b8a7c10"


def uid(label: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"tallylock-langsmith-fixture/{label}"))


def run(label, *, name, run_type, trace, parent=None, example=None, error=None, total_cost=None, tags=None,
        metadata=None, start=0, children=()):
    started = f"2026-12-17 09:00:{start:02d}.000000+00:00"
    return {
        "id": uid(label), "name": name, "start_time": started, "run_type": run_type,
        "end_time": f"2026-12-17 09:00:{start:02d}.500000+00:00",
        "extra": {"metadata": {"ls_run_depth": 0 if parent is None else 1, **(metadata or {})},
                  "runtime": {"sdk": "langsmith-py", "sdk_version": "0.17.0"}},
        "error": error, "serialized": None, "events": [], "inputs": {"q": label}, "outputs": None if error else {"a": "ok"},
        "reference_example_id": example, "parent_run_id": None if parent is None else uid(parent), "tags": tags or [],
        "attachments": {}, "session_id": SESSION, "child_run_ids": [uid(child) for child in children] or None,
        "child_runs": None, "feedback_stats": None, "app_path": None, "manifest_id": None,
        "status": "error" if error else "success", "prompt_tokens": 10, "completion_tokens": 2, "total_tokens": 12,
        "prompt_token_details": None, "completion_token_details": None, "first_token_time": None,
        "total_cost": total_cost, "prompt_cost": None, "completion_cost": None, "prompt_cost_details": None,
        "completion_cost_details": None, "parent_run_ids": None if parent is None else [uid(parent)],
        "trace_id": uid(trace), "dotted_order": f"20261217T0900{start:02d}000000Z{uid(label)}", "in_dataset": None}


def feedback(label, *, run_label, key, score=None, value=None, source="model", user=None):
    return {"id": uid(f"fb-{label}"), "created_at": "2026-12-17 09:05:00.000000+00:00",
            "modified_at": "2026-12-17 09:05:00.000000+00:00", "run_id": uid(run_label), "trace_id": uid(run_label),
            "key": key, "score": score, "value": value, "comment": None, "correction": None,
            "feedback_source": {"type": source, "metadata": {}, "user_id": user, "user_name": None},
            "session_id": SESSION, "feedback_thread_id": None, "start_time": None, "comparative_experiment_id": None,
            "feedback_group_id": None, "extra": None}


def main():
    examples = {n: uid(f"example-{n}") for n in range(1, 7)}
    runs = []
    costs = {1: "0.0012", 2: "0.0015", 3: "0.001", 4: None, 5: "0.002", 6: "0.0031"}
    for n in range(1, 6):
        label = f"root-{n}"
        children = [f"llm-{n}"] + ([f"approval-{n}"] if n in (3, 5) else [])
        runs.append(run(label, name="arith-agent", run_type="chain", trace=label, example=examples[n],
                        error="ValueError('deliberate task failure')" if n == 4 else None, total_cost=costs[n],
                        start=n, children=children))
        runs.append(run(f"llm-{n}", name="ChatFake", run_type="llm", trace=label, parent=label, start=n,
                        total_cost=costs[n]))
        if n in (3, 5):
            runs.append(run(f"approval-{n}", name="human_approval", run_type="tool", trace=label, parent=label,
                            tags=["human-in-the-loop"], metadata={"handoff": "human"}, start=n))
    # A root with no dataset example (a warm-up call) counts as an extra row.
    runs.append(run("warmup", name="warmup", run_type="chain", trace="warmup", start=9))
    entries = []
    for n, correct in ((1, 1), (2, 0), (3, 1), (5, 1)):
        entries.append(feedback(f"correct-{n}", run_label=f"root-{n}", key="correctness", score=correct,
                                value="correct" if correct else "wrong"))
        entries.append(feedback(f"concise-{n}", run_label=f"root-{n}", key="is_concise", score=n != 2, source="api"))
    entries.append(feedback("review-1", run_label="root-1", key="user_rating", score=1, value="approve", source="app",
                            user=uid("reviewer")))
    entries.append(feedback("review-2", run_label="root-2", key="user_rating", score=0, value="reject", source="app",
                            user=uid("reviewer")))
    (HERE/"runs.json").write_text(json.dumps(runs, indent=1) + "\n")
    (HERE/"feedback.json").write_text(json.dumps(entries, indent=1) + "\n")
    (HERE/"meta.json").write_text(json.dumps({"session_id": SESSION, "example_ids": list(examples.values())},
                                             indent=1) + "\n")


if __name__ == "__main__":
    main()
