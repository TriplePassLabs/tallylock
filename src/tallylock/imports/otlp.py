"""otlp-json-v1: OTLP JSON traces (one request or JSON Lines), with an optional logs file (spec 2.5)."""
from __future__ import annotations

import re

from ._common import Item, count, fail, is_number, shape, text_equals
from .engine import Model, cost_sum, cost_value


JSON_LINES = True
BOOLEANS = False
RUN_REF = False
RESULT = "gen_ai.evaluation.result"
_TRACE = re.compile(r"[0-9a-fA-F]{32}\Z")
_SPAN = re.compile(r"[0-9a-fA-F]{16}\Z")
_ANY = ("stringValue", "boolValue", "intValue", "doubleValue", "arrayValue", "kvlistValue", "bytesValue")
_INT = re.compile(r"-?[0-9]{1,19}\Z")
# Fields of the Span message (trace.proto v1.12.0); anything else on a root span is listed in ignored_keys.
_KNOWN = ("traceId", "spanId", "traceState", "parentSpanId", "flags", "name", "kind", "startTimeUnixNano",
          "endTimeUnixNano", "attributes", "droppedAttributesCount", "events", "droppedEventsCount", "links",
          "droppedLinksCount", "status")
_SNAKE = ("resource_spans", "scope_spans", "resource_logs", "scope_logs", "log_records", "trace_id", "span_id",
          "parent_span_id", "event_name", "string_value", "int_value", "double_value", "bool_value")


def replay_message(seq: str) -> str:
    return f"this export repeats attempt {seq}."


def _snake(value) -> bool:
    """snake_case field names anywhere in the used structure mark a non-OTLP-JSON dump."""
    stack = [value]
    while stack:
        item = stack.pop()
        if isinstance(item, dict):
            if any(key in _SNAKE for key in item):
                return True
            stack.extend(item.values())
        elif isinstance(item, list):
            stack.extend(item)
    return False


def _value(value, cost=False):
    """An AnyValue: at most one member; a typed Python value for the scalar members, else None. With cost, a number
    member holding a non-number is kept, so the cost sum fails it with import_bad_cost (build note 18)."""
    shape(isinstance(value, dict), "an AnyValue is not an object")
    present = [key for key in _ANY if key in value]
    shape(len(present) <= 1, "an AnyValue holds more than one value")
    if not present:
        return None
    key = present[0]
    item = value[key]
    if key == "stringValue":
        shape(isinstance(item, str), "stringValue is not a string")
        return item
    if key == "boolValue":
        shape(isinstance(item, bool), "boolValue is not a boolean")
        return item
    if key == "intValue":
        if isinstance(item, str):
            return _IntText(item)
        if cost and not is_number(item):
            return item
        shape(isinstance(item, int) and not isinstance(item, bool), "intValue is not an integer")
        return item
    if key == "doubleValue":
        if cost and not is_number(item):
            return item
        shape(is_number(item) or isinstance(item, str), "doubleValue is not a number")
        return item
    return None


class _IntText(str):
    """An intValue written as a decimal string; checked as a value rule (check 10), then read as an integer."""


def _attributes(entries, problems, cost_key=None) -> dict:
    shape(entries is None or isinstance(entries, list), "attributes are not an array")
    found = {}
    for entry in entries or ():
        shape(isinstance(entry, dict) and isinstance(entry.get("key"), str), "an attribute has no key")
        value = _value(entry.get("value", {}), entry["key"] == cost_key)
        if isinstance(value, _IntText):
            if not _INT.match(value):
                problems.append("an intValue string is not an integer")
                value = None
            else:
                value = int(value)
        found.setdefault(entry["key"], value)
    return found


def _id(value, pattern, problems, what):
    shape(value is None or isinstance(value, str), f"{what} is not a string")
    value = value or ""
    if value and not pattern.match(value):
        problems.append(f"{what} is not hex")
    return value.lower()


class _Span:
    def __init__(self, span, problems, cost_key=None):
        shape(isinstance(span, dict), "a span is not an object")
        self.trace_id = _id(span.get("traceId"), _TRACE, problems, "traceId")
        self.span_id = _id(span.get("spanId"), _SPAN, problems, "spanId")
        shape(self.trace_id != "" and self.span_id != "", "a span has no traceId or spanId")
        self.parent = _id(span.get("parentSpanId"), _SPAN, problems, "parentSpanId")
        self.name = span.get("name", "")
        shape(isinstance(self.name, str), "a span name is not a string")
        self.attributes = _attributes(span.get("attributes"), problems, cost_key)
        status = span.get("status")
        shape(status is None or isinstance(status, dict), "status is not an object")
        code = (status or {}).get("code", 0)
        shape(type(code) is int, "status.code is not an integer")
        self.error = code == 2
        events = span.get("events")
        shape(events is None or isinstance(events, list), "events are not an array")
        self.events = []
        for event in events or ():
            shape(isinstance(event, dict), "an event is not an object")
            name = event.get("name", "")
            shape(isinstance(name, str), "an event name is not a string")
            attributes = _attributes(event.get("attributes"), problems)
            if name:  # an event without a name can match nothing
                self.events.append((name, attributes))
        self.keys = list(span)


def _result(attributes) -> tuple[str | None, Item]:
    name = attributes.get("gen_ai.evaluation.name")
    error = attributes.get("error.type")
    return (name if isinstance(name, str) else None,
            {"score": attributes.get("gen_ai.evaluation.score.value"),
             "label": attributes.get("gen_ai.evaluation.score.label"),
             "error": error is not None and error != ""})


class _Row:
    def __init__(self, root, case_id, spans, results, options):
        self.case_id = case_id
        self.keys = root.keys
        self.task_error = root.error
        self.success = None
        self._spans, self._results, self._options = spans, results, options

    def names(self):
        return [name for name, _ in self._results if name is not None]

    def items(self, name, source, kind):
        return [Item(found[kind], found["error"]) for key, found in self._results if key == name]

    def cost(self, scope):
        name = self._options["cost_attribute"]
        values = [cost_value(span.attributes[name]) for span in self._spans
                  if name is not None and span.attributes.get(name) is not None]
        return cost_sum(values) if values else None

    def interventions(self, matchers):
        return count(matchers, (({"span_name": lambda m, s=span: s.name == m["equals"],
                                  "attribute": lambda m, s=span: m["key"] in s.attributes
                                  and text_equals(s.attributes[m["key"]], m)}, [name for name, _ in span.events])
                                for span in self._spans))


def _walk(values, outer, inner, items, what):
    found = []
    for value in values:
        shape(isinstance(value, dict), f"each {what} line or request is an object")
        groups = value.get(outer, [])
        shape(isinstance(groups, list), f"{outer} is not an array")
        for group in groups:
            shape(isinstance(group, dict), f"an entry of {outer} is not an object")
            scopes = group.get(inner, [])
            shape(isinstance(scopes, list), f"{inner} is not an array")
            for scope in scopes:
                shape(isinstance(scope, dict), f"an entry of {inner} is not an object")
                entries = scope.get(items, [])
                shape(isinstance(entries, list), f"{items} is not an array")
                found.extend(entries)
    return found


def started(values: list) -> list:
    found = [str(span.get("startTimeUnixNano")) for span in _walk(values, "resourceSpans", "scopeSpans", "spans", "traces")]
    return [int(value) // 10**9 for value in found if re.fullmatch(r"[0-9]{1,19}", value)]


def parse(values: list, lock: dict) -> Model:
    if any(_snake(value) for file_values in values for value in file_values):
        fail("import_unknown_version", "snake_case field names: this is not OTLP JSON (use the Collector's "
             "fileexporter with format json, not protobuf MessageToJson)")
    problems, strings = [], []
    cost_key = lock["options"].get("cost_attribute")
    spans = [_Span(span, problems, cost_key) for span in _walk(values[0], "resourceSpans", "scopeSpans", "spans", "traces")]
    records = _walk(values[1], "resourceLogs", "scopeLogs", "logRecords", "logs") if len(values) > 1 else None
    traces = {}
    for span in spans:
        traces.setdefault(span.trace_id, []).append(span)
        strings.append(span.name)
        strings.extend(value for value in span.attributes.values() if isinstance(value, str))
    results = {}
    if records is not None:
        for record in records:
            shape(isinstance(record, dict), "a log record is not an object")
            event_name = record.get("eventName", "")
            shape(isinstance(event_name, str), "eventName is not a string")
            attributes = _attributes(record.get("attributes"), problems)
            trace_id = _id(record.get("traceId"), _TRACE, problems, "traceId")
            span_id = _id(record.get("spanId"), _SPAN, problems, "spanId")
            name = event_name if event_name else attributes.get("event.name")
            if name != RESULT or not trace_id or trace_id not in traces:
                continue
            if span_id and span_id not in {span.span_id for span in traces[trace_id]}:
                continue
            results.setdefault(trace_id, []).append(_result(attributes))
    else:
        for trace_id, members in traces.items():
            for span in members:
                for name, attributes in span.events:
                    if name == RESULT:
                        results.setdefault(trace_id, []).append(_result(attributes))
    options = lock["options"]
    rows = []
    for span in spans:
        if span.parent:
            continue
        case_id = span.attributes.get(options["case_id_attribute"])
        strings.append(case_id)
        rows.append(_Row(span, case_id if isinstance(case_id, str) else None, traces[span.trace_id],
                         results.get(span.trace_id, []), options))
    return Model(rows, len(spans) + len(records or ()), strings, problems, known_keys=frozenset(_KNOWN))
