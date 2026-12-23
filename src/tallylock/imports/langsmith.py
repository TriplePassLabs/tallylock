"""langsmith-runs-v1: LangSmith SDK 0.17.0 v1 Run objects, with optional Feedback objects (spec 2.2)."""
from __future__ import annotations

import re

from ._common import Item, count, fail, kind, metadata_hit, shape, tag_hit
from .engine import Model, cost_value


JSON_LINES = False
BOOLEANS = True
RUN_REF = True
_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\Z")
# Every field of RunBase and Run in schemas.py (lines 394-610); anything else is listed in ignored_keys.
_KNOWN = ("id", "name", "start_time", "run_type", "end_time", "extra", "error", "serialized", "events", "inputs",
          "outputs", "reference_example_id", "parent_run_id", "tags", "attachments", "session_id", "child_run_ids",
          "child_runs", "feedback_stats", "app_path", "manifest_id", "status", "prompt_tokens", "completion_tokens",
          "total_tokens", "prompt_token_details", "completion_token_details", "first_token_time", "total_cost",
          "prompt_cost", "completion_cost", "prompt_cost_details", "completion_cost_details", "parent_run_ids",
          "trace_id", "dotted_order", "in_dataset")
_HUMAN = ("app",)
_AUTOMATED = ("api", "model", "auto_eval")


def replay_message(seq: str) -> str:
    return (f"this export has the same LangSmith experiment (session_id) as attempt {seq}. "
            "Run a new experiment for each attempt, then import again.")


def _metadata(run):
    extra = run.get("extra")
    return extra.get("metadata") if isinstance(extra, dict) else None


class _Row:
    def __init__(self, run, children, feedback):
        self.case_id = run["reference_example_id"]
        self.keys = list(run)
        self.task_error = (isinstance(run["error"], str) and run["error"] != "") or run.get("status") == "error"
        self.success = None
        self._run, self._children, self._feedback = run, children, feedback

    def names(self):
        return [entry["key"] for entry in self._feedback.get(self._run["id"], ())]

    def items(self, name, source, kind):
        found = []
        for entry in self._feedback.get(self._run["id"], ()):
            if entry["key"] != name:
                continue
            origin = entry.get("feedback_source")
            kind_of = origin.get("type") if isinstance(origin, dict) else None
            human = kind_of in _HUMAN
            if source == "human" and not human or source == "automated" and kind_of not in _AUTOMATED:
                continue
            found.append(Item(entry.get("score") if kind == "score" else entry.get("value"), False, human))
        return found

    def cost(self, scope):
        raw = self._run.get("total_cost")
        return None if raw is None else cost_value(raw, strings=True)

    def interventions(self, matchers):
        runs = [self._run, *self._children.get(self._run["trace_id"], ())]
        return count(matchers, (({"span_name": lambda m, r=run: r["name"] == m["equals"],
                                  "tag": lambda m, r=run: tag_hit(r.get("tags"), m),
                                  "metadata": lambda m, r=run: metadata_hit(_metadata(r), m)}, ()) for run in runs))


def started(values: list) -> list:
    return [run.get("start_time") for run in values[0]]


def parse(values: list, lock: dict) -> Model:
    runs = values[0][0]
    kind(isinstance(runs, list), "LangSmith runs are a JSON array of Run objects")
    shape(all(isinstance(run, dict) for run in runs), "every run must be an object")
    for run in runs:
        if isinstance(run.get("run_type"), str) and run["run_type"] != run["run_type"].lower() \
                or "project_id" in run and "session_id" not in run:
            fail("import_unknown_version", "this is the v2 runs/query shape; export with the SDK's list_runs instead")
    strings, problems = [], []
    for run in runs:
        for name in ("id", "trace_id", "run_type", "name"):
            shape(isinstance(run.get(name), str), f"a run's {name} is not a string")
        for name in ("parent_run_id", "reference_example_id", "error"):
            shape(name in run and (run[name] is None or isinstance(run[name], str)), f"a run's {name} is not text or null")
        strings.extend((run["name"], run["reference_example_id"]))
        for name in ("id", "trace_id", "parent_run_id", "reference_example_id"):
            if isinstance(run[name], str) and not _UUID.match(run[name]):
                problems.append(f"a run's {name} is not a lowercase UUID")
    feedback = {}
    entries = []
    if len(values) > 1:
        entries = values[1][0]
        shape(isinstance(entries, list), "LangSmith feedback is a JSON array of Feedback objects")
        for entry in entries:
            shape(isinstance(entry, dict) and isinstance(entry.get("key"), str), "a feedback entry has no key")
            shape(entry.get("run_id") is None or isinstance(entry["run_id"], str), "a feedback run_id is not text")
            origin = entry.get("feedback_source")
            shape(origin is None or isinstance(origin, dict), "feedback_source is not an object")
            strings.extend((entry["key"], entry.get("value")))
    roots = [run for run in runs if run["parent_run_id"] is None]
    ids = {run["id"] for run in roots}
    for entry in entries:
        if entry.get("run_id") in ids:
            feedback.setdefault(entry["run_id"], []).append(entry)
    children = {}
    for run in runs:
        if run["parent_run_id"] is not None:
            children.setdefault(run["trace_id"], []).append(run)
    sessions = [run.get("session_id") for run in runs]
    if any(value is not None and not isinstance(value, str) for value in sessions):
        problems.append("a run's session_id is not text")
    roots_sessions = [run.get("session_id") for run in roots]
    session = (roots_sessions[0] if roots_sessions and isinstance(roots_sessions[0], str)
               and all(value == roots_sessions[0] for value in roots_sessions) else None)
    model = Model([_Row(run, children, feedback) for run in roots], len(runs) + len(entries), strings, problems,
                  known_keys=frozenset(_KNOWN))
    model.declared["run_ref"] = session
    return model
