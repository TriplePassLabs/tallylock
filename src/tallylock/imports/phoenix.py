"""phoenix-experiment-v1: the Arize Phoenix 23.0.0 experiment download, with optional OtlpSpan spans (spec 2.1)."""
from __future__ import annotations

from decimal import Decimal

from ._common import Item, count, fail, is_number, kind, shape, text_equals
from .engine import Model, cost_sum, cost_value


JSON_LINES = False
BOOLEANS = False
RUN_REF = False
_RECORD = ("example_id", "repetition_number", "input", "reference_output", "output", "error", "latency_ms",
           "start_time", "end_time", "trace_id", "prompt_token_count", "completion_token_count", "annotations")
_ANNOTATION = ("name", "score", "label", "annotator_kind", "error", "trace_id")
_AUTOMATED = ("LLM", "CODE", "DECISION", "AGENT")
# Phoenix writes every AnyValue member, with null for the unused ones; the value is the single non-null member.
_ANY = ("string_value", "bool_value", "int_value", "double_value", "array_value", "kvlist_value", "bytes_value")


def replay_message(seq: int) -> str:
    return f"this export repeats attempt {seq}."


_COST = "llm.cost.total"


def _any_value(value, cost=False):
    """With cost, a number member holding a non-number is kept, so the cost sum fails it with import_bad_cost (1.6,
    check 11) instead of a shape error (build note 18)."""
    shape(isinstance(value, dict), "a span attribute value is not an object")
    present = [(key, item) for key, item in value.items() if key in _ANY and item is not None]
    if len(present) != 1:
        return None
    key, item = present[0]
    if key == "string_value":
        shape(isinstance(item, str), "string_value is not a string")
        return item
    if key == "bool_value":
        shape(isinstance(item, bool), "bool_value is not a boolean")
        return item
    if key == "int_value":
        if isinstance(item, str) and item.isascii() and item.lstrip("-").isdigit():
            return int(item)
        if cost and not is_number(item):
            return item
        shape(isinstance(item, int) and not isinstance(item, bool), "int_value is not an integer")
        return item
    if key == "double_value":
        if cost and not is_number(item):
            return item
        shape(is_number(item), "double_value is not a number")
        return item
    return None


class _Span:
    def __init__(self, span):
        shape(isinstance(span, dict), "a span is not an object")
        for name in ("trace_id", "span_id", "name"):
            shape(isinstance(span.get(name), str), f"a span's {name} is not a string")
        shape(span.get("parent_span_id") is None or isinstance(span["parent_span_id"], str),
              "a span's parent_span_id is not a string or null")
        attributes = span.get("attributes")
        shape(attributes is None or isinstance(attributes, list), "a span's attributes are not an array")
        self.attributes = {}
        for entry in attributes or ():
            shape(isinstance(entry, dict) and isinstance(entry.get("key"), str) and "value" in entry,
                  "a span attribute is not {key, value}")
            self.attributes.setdefault(entry["key"], _any_value(entry["value"], entry["key"] == _COST))
        events = span.get("events")
        shape(events is None or isinstance(events, list), "a span's events are not an array")
        for event in events or ():
            shape(isinstance(event, dict) and isinstance(event.get("name"), str), "a span event has no name")
        self.events = [event["name"] for event in events or ()]
        self.trace_id, self.name = span["trace_id"], span["name"]


class _Row:
    def __init__(self, record, traces, has_spans):
        self.case_id = record["example_id"]
        self.keys = list(record)
        self.task_error = isinstance(record["error"], str) and record["error"] != ""
        self.success = None
        self._record, self._traces, self._has_spans = record, traces, has_spans

    def names(self):
        return [annotation["name"] for annotation in self._record["annotations"]]

    def items(self, name, source, kind):
        found = []
        for annotation in self._record["annotations"]:
            if annotation["name"] != name:
                continue
            human = annotation["annotator_kind"] == "HUMAN"
            if source == "human" and not human or source == "automated" and annotation["annotator_kind"] not in _AUTOMATED:
                continue
            error = isinstance(annotation["error"], str) and annotation["error"] != ""
            found.append(Item(annotation["score"] if kind == "score" else annotation["label"], error, human))
        return found

    def _trace_cost(self, trace_id) -> Decimal | None:
        spans = self._traces.get(trace_id) if trace_id is not None else None
        if not spans:
            return None
        values = []
        for span in spans:
            if span.attributes.get("openinference.span.kind") != "LLM":
                continue
            raw = span.attributes.get(_COST)
            values.append(None if raw is None else cost_value(raw))
        return cost_sum(values)

    def cost(self, scope):
        if not self._has_spans:
            return None
        traces = [self._record["trace_id"]]
        if scope == "task_and_eval":
            for annotation in self._record["annotations"]:
                if annotation["trace_id"] is not None and annotation["trace_id"] not in traces:
                    traces.append(annotation["trace_id"])
        values = [self._trace_cost(trace_id) for trace_id in traces]
        return cost_sum(values)

    def interventions(self, matchers):
        trace_id = self._record["trace_id"]
        spans = self._traces.get(trace_id, ()) if trace_id is not None else ()
        return count(matchers, (({"span_name": lambda m, s=span: s.name == m["equals"],
                                  "attribute": lambda m, s=span: m["key"] in s.attributes
                                  and text_equals(s.attributes[m["key"]], m)}, span.events) for span in spans))


def started(values: list) -> list:
    return [record["start_time"] for record in values[0]]


def parse(values: list, lock: dict) -> Model:
    records = values[0][0]
    kind(isinstance(records, list), "a Phoenix experiment download is a JSON array of records")
    shape(all(isinstance(record, dict) for record in records), "every record must be an object")
    for record in records:
        if "dataset_example_id" in record or "experiment_id" in record:
            fail("import_unknown_version", "this is the REST /runs shape, not the experiment download. "
                 "Download the experiment from /v1/experiments/{id}/json instead.")
    strings = []
    for record in records:
        for name in _RECORD:
            shape(name in record, f"a record has no {name}")
        shape(isinstance(record["example_id"], str), "example_id is not a string")
        shape(type(record["repetition_number"]) is int, "repetition_number is not an integer")
        shape(record["error"] is None or isinstance(record["error"], str), "error is not a string or null")
        shape(record["trace_id"] is None or isinstance(record["trace_id"], str), "trace_id is not a string or null")
        shape(isinstance(record["annotations"], list), "annotations is not an array")
        strings.append(record["example_id"])
        for annotation in record["annotations"]:
            shape(isinstance(annotation, dict), "an annotation is not an object")
            for name in _ANNOTATION:
                shape(name in annotation, f"an annotation has no {name}")
            shape(isinstance(annotation["name"], str), "an annotation name is not a string")
            shape(annotation["score"] is None or is_number(annotation["score"]), "an annotation score is not a number")
            shape(annotation["label"] is None or isinstance(annotation["label"], str), "an annotation label is not text")
            shape(isinstance(annotation["annotator_kind"], str), "annotator_kind is not a string")
            for name in ("error", "trace_id"):
                shape(annotation[name] is None or isinstance(annotation[name], str), f"annotation {name} is not text")
            strings.extend((annotation["name"], annotation["label"]))
    spans = []
    if len(values) > 1:
        raw = values[1][0]
        shape(isinstance(raw, list), "the spans file is a JSON array of OtlpSpan objects")
        spans = [_Span(span) for span in raw]
    traces = {}
    for span in spans:
        traces.setdefault(span.trace_id, []).append(span)
        strings.append(span.name)
        strings.extend(value for value in span.attributes.values() if isinstance(value, str))
    rows = [_Row(record, traces, len(values) > 1) for record in records]
    return Model(rows, len(records) + len(spans), strings, known_keys=frozenset(_RECORD))
