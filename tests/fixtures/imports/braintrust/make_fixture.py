"""Write the provisional Braintrust fixture: events.json, one fetch response hand-built to ExperimentEvent.

Provisional: not yet checked against a real export. Every event carries the fields the Braintrust OpenAPI spec at
commit 2caa006 requires (id, _xact_id, created, project_id, experiment_id, span_id, root_span_id) plus the ones
the profile reads, shaped as `POST /v1/experiment/{id}/fetch` returns them: {"events": [...], "cursor": null}.
Run: python3 tests/fixtures/imports/braintrust/make_fixture.py
"""
import json
from pathlib import Path
import uuid

HERE = Path(__file__).parent
PROJECT = "1b0e5c7a-3a43-4b6e-9a0c-6d3c8f1e2a90"
EXPERIMENT = "8c2d4e6f-1a3b-4c5d-8e9f-0a1b2c3d4e5f"
DATASET = "d4e5f6a7-b8c9-4d0e-8f1a-2b3c4d5e6f70"


def uid(label: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"tallylock-braintrust-fixture/{label}"))


def event(label, *, root, parents=(), xact=1000, kind=None, name=None, purpose=None, origin=None, scores=None,
          error=None, cost=None, tags=None, metadata=None):
    metrics = {"start": 1797500000.0, "end": 1797500001.0}
    if kind == "llm":
        metrics.update(prompt_tokens=10, completion_tokens=2, tokens=12)
        if cost is not None:
            metrics["estimated_cost"] = cost
    return {"id": uid(label), "_xact_id": str(xact), "created": "2026-12-17T09:00:00.000Z", "_pagination_key": None,
            "project_id": PROJECT, "experiment_id": EXPERIMENT, "input": {"q": label}, "output": None if error else "ok",
            "expected": None, "error": error, "scores": scores, "metadata": metadata, "tags": tags, "metrics": metrics,
            "context": None, "span_id": uid(f"span-{label}"), "span_parents": [uid(f"span-{p}") for p in parents] or None,
            "root_span_id": uid(f"span-{root}"),
            "span_attributes": {"name": name or label, "type": kind, **({"purpose": purpose} if purpose else {})},
            "is_root": label == root, "origin": origin, "comments": None, "audit_data": None, "facets": None,
            "classifications": None}


def main():
    events = []
    costs = {1: 0.0012, 2: 0.0015, 3: 0.001, 4: None, 5: 0.002}
    for n in range(1, 6):
        root = f"root-{n}"
        origin = {"object_type": "dataset", "object_id": DATASET, "id": uid(f"example-{n}"), "_xact_id": "900",
                  "created": "2026-12-16T09:00:00.000Z"}
        scores = {"exact": 1 if n != 2 else 0}
        if n == 1:
            scores["human_ok"] = 1
        events.append(event(root, root=root, kind="eval", name="arith-agent", origin=origin, scores=scores,
                            error="ValueError: deliberate task failure" if n == 4 else None, xact=1000 + n))
        events.append(event(f"task-{n}", root=root, parents=[root], kind="task", name="task",
                            tags=["human-in-the-loop"] if n == 3 else None,
                            metadata={"handoff": "human"} if n == 5 else None))
        if n != 4:
            events.append(event(f"llm-{n}", root=root, parents=[root, f"task-{n}"], kind="llm", name="Chat Completion",
                                cost=costs[n] if n != 3 else None))
        events.append(event(f"score-{n}", root=root, parents=[root], kind="score", name="exact", purpose="scorer",
                            scores={"exact": scores["exact"]}))
        events.append(event(f"judge-{n}", root=root, parents=[root, f"score-{n}"], kind="llm", name="judge",
                            cost=0.0005))
        if n == 1:
            events.append(event(f"review-{n}", root=root, parents=[root], kind="review", name="Human review",
                                scores={"human_ok": 1}))
        if n == 5:
            events.append(event(f"approval-{n}", root=root, parents=[root, f"task-{n}"], kind="tool",
                                name="human_approval"))
    # An earlier version of root-2, replaced by the one with the larger _xact_id.
    old = event("root-2", root="root-2", kind="eval", name="arith-agent", scores={"exact": 1}, xact=999,
                origin=events[[e["id"] for e in events].index(uid("root-2"))]["origin"])
    events.insert(0, old)
    (HERE/"events.json").write_text(json.dumps({"events": events, "cursor": None}, indent=1) + "\n")
    (HERE/"meta.json").write_text(json.dumps({"experiment_id": EXPERIMENT, "dataset_id": DATASET,
                                              "example_ids": [uid(f"example-{n}") for n in range(1, 7)]}, indent=1) + "\n")


if __name__ == "__main__":
    main()
