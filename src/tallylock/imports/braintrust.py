"""braintrust-events-v1: Braintrust experiment events, a fetch response or an array (spec 2.3)."""
from __future__ import annotations

import re

from ..adapters import _json
from ._common import Item, count, fail, kind, metadata_hit, shape, tag_hit
from .engine import Model, cost_sum, cost_value


JSON_LINES = False
BOOLEANS = False
RUN_REF = True
_XACT = re.compile(r"[0-9]{1,40}\Z")
# ExperimentEvent properties in the OpenAPI spec at 2caa006; anything else is listed in ignored_keys.
_KNOWN = ("id", "_xact_id", "created", "_pagination_key", "project_id", "experiment_id", "input", "output", "expected",
          "error", "scores", "metadata", "tags", "metrics", "context", "span_id", "span_parents", "root_span_id",
          "span_attributes", "is_root", "origin", "comments", "audit_data", "facets", "classifications")


def replay_message(seq: int) -> str:
    return (f"This export has the same Braintrust experiment ID as attempt {seq}. Braintrust adds runs made with "
            "update=True to the same experiment. Start a new experiment for each attempt (leave update off or give "
            "a new experiment name), then import again.")


def _attributes(event) -> dict:
    value = event.get("span_attributes")
    return value if isinstance(value, dict) else {}


def _type(event):
    return _attributes(event).get("type")


class _Row:
    def __init__(self, root, spans, eval_spans):
        origin = root.get("origin")
        self.case_id = (origin.get("id") if isinstance(origin, dict) and origin.get("object_type") == "dataset"
                        and isinstance(origin.get("id"), str) else None)
        self.keys = list(root)
        self.task_error = root.get("error") is not None
        self.success = None
        self._root, self._spans, self._eval = root, spans, eval_spans

    def names(self):
        scores = self._root.get("scores")
        return list(scores) if isinstance(scores, dict) else []

    def items(self, name, source, kind):
        scores = self._root.get("scores")
        if not isinstance(scores, dict) or name not in scores:
            return []
        reviewed = any(_type(span) == "review" and isinstance(span.get("scores"), dict)
                       and span["scores"].get(name) is not None for span in self._spans)
        if source == "human" and not reviewed or source == "automated" and reviewed:
            return []
        return [Item(scores[name], False, reviewed)]

    def cost(self, scope):
        values = []
        for span in self._spans:
            if span is self._root or _type(span) != "llm" or scope == "task" and span["id"] in self._eval:
                continue
            metrics = span.get("metrics")
            raw = metrics.get("estimated_cost") if isinstance(metrics, dict) else None
            values.append(None if raw is None else cost_value(raw))
        return cost_sum(values)

    def interventions(self, matchers):
        spans = [span for span in self._spans if span["id"] not in self._eval]
        return count(matchers, (({"span_name": lambda m, s=span: _attributes(s).get("name") == m["equals"],
                                  "span_type": lambda m, s=span: _type(s) == m["equals"],
                                  "tag": lambda m, s=span: tag_hit(s.get("tags"), m),
                                  "metadata": lambda m, s=span: metadata_hit(s.get("metadata"), m)}, ())
                                for span in spans))


def started(values: list) -> list:
    return [event.get("created") for event in (values[0]["events"] if isinstance(values[0], dict) else values[0])]


def parse(values: list, lock: dict) -> Model:
    top = values[0][0]
    if isinstance(top, dict):
        kind("events" in top, "a Braintrust fetch response is an object with events")
        top = top["events"]
    kind(isinstance(top, list), "Braintrust events are a fetch response or a JSON array of ExperimentEvent objects")
    shape(all(isinstance(event, dict) for event in top), "every event must be an object")
    strings, problems = [], []
    for event in top:
        for name in ("id", "_xact_id", "span_id", "root_span_id"):
            shape(isinstance(event.get(name), str), f"an event's {name} is not a string")
        parents = event.get("span_parents")
        shape(parents is None or isinstance(parents, list) and all(isinstance(p, str) for p in parents),
              "span_parents is not an array of strings")
        for name in ("origin", "span_attributes", "scores", "metrics"):
            shape(event.get(name) is None or isinstance(event[name], dict), f"an event's {name} is not an object")
        origin = event.get("origin")
        if isinstance(origin, dict):
            strings.append(origin.get("id"))
        strings.append(_attributes(event).get("name"))
        if not _XACT.match(event["_xact_id"]):
            problems.append("an _xact_id is not 1 to 40 digits")
    # Deduplication first: the version with the largest _xact_id wins; equal versions must hold the same content.
    latest = {}
    for event in top:
        key = int(event["_xact_id"]) if _XACT.match(event["_xact_id"]) else -1
        held = latest.get(event["id"])
        if held is None or key > held[0]:
            latest[event["id"]] = (key, event)
        elif key == held[0] and _json.normalized_sha256([event]) != _json.normalized_sha256([held[1]]):
            problems.append("two events share an id and an _xact_id but differ")
    events = [event for _, event in sorted(latest.values(), key=lambda item: item[1]["id"].encode("utf-8"))]
    traces = {}
    for event in events:
        traces.setdefault(event["root_span_id"], []).append(event)
    rows = []
    for root_span_id, spans in traces.items():
        by_span = {span["span_id"]: span for span in spans}
        marked = {span["span_id"] for span in spans
                  if _type(span) == "score" or _attributes(span).get("purpose") == "scorer"}
        # Every descendant of an eval span is an eval span too, through span_parents.
        changed = True
        while changed:
            changed = False
            for span in spans:
                if span["span_id"] not in marked and any(p in marked for p in span.get("span_parents") or ()):
                    marked.add(span["span_id"])
                    changed = True
        eval_ids = {by_span[span_id]["id"] for span_id in marked}
        for span in spans:
            if span["span_id"] == span["root_span_id"]:
                rows.append(_Row(span, spans, eval_ids))
    experiments = [row._root.get("experiment_id") for row in rows]
    datasets = [row._root["origin"].get("object_id") for row in rows if row.case_id is not None]
    if any(value is not None and not isinstance(value, str) for value in experiments + datasets):
        problems.append("an experiment_id or origin.object_id is not text")
    model = Model(rows, len(top), strings, problems, known_keys=frozenset(_KNOWN))
    model.declared["run_ref"] = _common_text(experiments)
    model.declared["dataset_ref"] = _common_text(datasets)
    return model


def _common_text(values: list):
    """The one text value every row shares, or None."""
    return values[0] if values and isinstance(values[0], str) and all(value == values[0] for value in values) else None
