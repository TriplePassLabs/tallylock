"""Record a small deterministic Phoenix 23.0.0 experiment and download it exactly as a user would.

Code evaluators only, no LLM calls, no API keys. Server: phoenix serve on 127.0.0.1:6106.
"""
import json
import sys
import urllib.request
from pathlib import Path

from opentelemetry import trace
from phoenix.client import Client
from phoenix.otel import register

BASE = "http://127.0.0.1:6106"
OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)

# The global provider sends the task's child spans to Phoenix; the experiment context merges its project resource.
register(endpoint=f"{BASE}/v1/traces", batch=False, project_name="tl-step2-agent", set_global_tracer_provider=True)
tracer = trace.get_tracer("tl-step2-agent")

client = Client(base_url=BASE)
QUESTIONS = [("2+2", "4"), ("3*3", "9"), ("10-7", "3"), ("6/2", "3"), ("5+5", "10"), ("7*6", "42"),
             ("9-9", "0"), ("8/4", "2")]
dataset = client.datasets.create_dataset(
    name="tl-step2-arith", examples=[{"input": {"q": q}, "output": {"a": a}, "metadata": {"n": i}}
                                     for i, (q, a) in enumerate(QUESTIONS, 1)])


def task(input):
    q = input["q"]
    if q == "6/2":
        raise ValueError("deliberate task failure")
    with tracer.start_as_current_span("plan") as span:
        span.set_attribute("openinference.span.kind", "CHAIN")
        if q == "5+5":
            span.add_event("human.approval", {"approver": "reviewer-1"})
        if q == "7*6":
            span.set_attribute("agent.handoff", "human")
            span.add_event("human.approval", {"approver": "reviewer-2"})
    if q != "9-9":  # one case makes no LLM call, so it costs 0
        with tracer.start_as_current_span("llm call") as span:
            span.set_attribute("openinference.span.kind", "LLM")
            span.set_attribute("llm.model_name", "fake-model")
            if q != "8/4":  # one LLM span without a cost, so the case cost is unknown
                span.set_attribute("llm.cost.total", {"2+2": 0.0012, "3*3": 0.0015, "10-7": 0.001,
                                                       "5+5": 0.002, "7*6": 0.0031}.get(q, 0.001))
    answer = str(int(eval(q)))  # noqa: S307 - fixed local questions
    return {"a": "7" if q == "3*3" else answer}  # a deliberate wrong answer


def exact(output, expected):
    return 1.0 if output == expected else 0.0


def judged(output, expected, input):
    # A scorer with its own LLM span (cost for task_and_eval) and a deliberate scorer error on one case.
    with trace.get_tracer("tl-step2-eval").start_as_current_span("judge llm") as span:
        span.set_attribute("openinference.span.kind", "LLM")
        span.set_attribute("llm.cost.total", 0.0005)
    if input["q"] == "10-7":
        raise RuntimeError("deliberate scorer failure")
    return {"score": 1.0 if output == expected else 0.0, "label": "correct" if output == expected else "wrong"}


ran = client.experiments.run_experiment(dataset=dataset, task=task, evaluators={"exact": exact, "judged": judged},
                                        experiment_name="tl-step2-run-1", print_summary=False)
experiment_id = ran["experiment_id"]
trace.get_tracer_provider().force_flush()

# Two human reviews and one DECISION annotation, through the public REST API, as a reviewer tool would.
runs = json.loads(urllib.request.urlopen(f"{BASE}/v1/experiments/{experiment_id}/runs").read())["data"]
by_example = {run["dataset_example_id"]: run for run in runs}
examples = {ex["id"]: ex for ex in dataset.examples}
order = [ex["id"] for ex in dataset.examples]
for index, kind, name, score, label in ((0, "HUMAN", "human_review", 1.0, "approve"),
                                        (1, "HUMAN", "human_review", 0.0, "reject"),
                                        (4, "DECISION", "release_gate", 1.0, "go")):
    run = by_example[order[index]]
    body = {"experiment_run_id": run["id"], "name": name, "annotator_kind": kind,
            "start_time": "2026-12-17T00:00:00Z", "end_time": "2026-12-17T00:00:01Z",
            "result": {"score": score, "label": label}}
    request = urllib.request.Request(f"{BASE}/v1/experiment_evaluations", data=json.dumps(body).encode(),
                                     headers={"content-type": "application/json"}, method="POST")
    urllib.request.urlopen(request).read()

# Give the server time to ingest the evaluator spans before downloading, as a user reading the UI would.
import time
time.sleep(10)
# The download a user gets from the UI or the REST API.
(OUT/"experiment.json").write_bytes(urllib.request.urlopen(f"{BASE}/v1/experiments/{experiment_id}/json").read())
project = ran["project_name"]
projects = [item["name"] for item in json.loads(urllib.request.urlopen(f"{BASE}/v1/projects").read())["data"]]
# The experiment's project first, then the project holding the evaluator traces, as one concatenated array.
spans, fetched = [], []
for name in [project] + sorted(item for item in projects if item != project):
    cursor = None
    while True:
        url = f"{BASE}/v1/projects/{urllib.request.quote(name)}/spans/otlpv1?limit=100"
        if cursor:
            url += f"&cursor={urllib.request.quote(cursor)}"
        page = json.loads(urllib.request.urlopen(url).read())
        spans.extend(page["data"])
        if page["data"]:
            fetched.append(name)
        cursor = page.get("next_cursor")
        if not cursor:
            break
(OUT/"spans.json").write_text(json.dumps(spans, indent=2, ensure_ascii=False) + "\n")
(OUT/"meta.json").write_text(json.dumps({"experiment_id": experiment_id, "project_name": project,
                                         "dataset_id": ran["dataset_id"], "example_ids": order, "span_projects": sorted(set(fetched))}, indent=2) + "\n")
print("recorded", experiment_id, project, len(spans), "spans")
