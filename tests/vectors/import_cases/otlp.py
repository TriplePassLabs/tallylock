"""otlp-json-v1 importer cases (spec 7.1)."""
from __future__ import annotations

import base64
import copy
import json

from _shared import (Case, LONG, cost, json_negatives, label, lock, long_decimals, many_keys, matchers, raw_lock,
                     score, text)
from make_import_vectors import FIXTURES, normalized_sha


PROFILE = "otlp-json-v1"
REAL = FIXTURES/"otlp"
E, S = "1-export.json", "2-logs.json"
OPTIONS = {"case_id_attribute": "tl.case_id", "cost_attribute": "tl.cost_usd"}


def value(item):
    if isinstance(item, bool):
        return {"boolValue": item}
    if isinstance(item, str):
        return {"stringValue": item}
    if isinstance(item, int):
        return {"intValue": str(item)}
    if isinstance(item, tuple):
        return {item[0]: item[1]}
    return {"doubleValue": item}


def attrs(mapping):
    return [{"key": key, "value": value(item)} for key, item in mapping.items()]


def tid(n):
    return f"{n:032x}"


def span(n, k, name="step", *, parent=None, case=None, attributes=None, events=(), status=None):
    item = {"traceId": tid(n), "spanId": f"{n:08x}{k:08x}", "name": name, "kind": 1,
            "startTimeUnixNano": "1797499888695443000", "endTimeUnixNano": "1797499888695456000"}
    if parent is not None:
        item["parentSpanId"] = f"{n:08x}{parent:08x}"
    found = dict(attributes or {})
    if case is not None:
        found["tl.case_id"] = case
    if found:
        item["attributes"] = attrs(found)
    if events:
        item["events"] = [{"timeUnixNano": "1797499888695450000", "name": event[0], **(
            {"attributes": attrs(event[1])} if len(event) > 1 else {})} for event in events]
    item["status"] = {} if status is None else {"code": status}
    return item


def request(spans):
    return {"resourceSpans": [{"resource": {"attributes": attrs({"service.name": "agent"})},
                               "scopeSpans": [{"scope": {"name": "agent"}, "spans": list(spans)}]}]}


def lines(spans):
    return b"".join(json.dumps(request([item]), separators=(",", ":")).encode() + b"\n" for item in spans)


def result(n, name, score_value=None, *, label_value=None, error=None, span_k=1, event_name="gen_ai.evaluation.result",
           event_attr=None, trace=None):
    found = {"gen_ai.evaluation.name": name}
    if score_value is not None:
        found["gen_ai.evaluation.score.value"] = score_value
    if label_value is not None:
        found["gen_ai.evaluation.score.label"] = label_value
    if error is not None:
        found["error.type"] = error
    if event_attr is not None:
        found["event.name"] = event_attr
    record = {"observedTimeUnixNano": "1797499888703501000", "body": {}, "attributes": attrs(found), "flags": 1,
              "traceId": tid(n) if trace is None else trace, "spanId": "" if span_k is None else f"{n:08x}{span_k:08x}"}
    if event_name is not None:
        record["eventName"] = event_name
    return record


def logs(records):
    return {"resourceLogs": [{"resource": {}, "scopeLogs": [{"scope": {"name": "eval"}, "logRecords": list(records)}]}]}


def roots(count):
    return [span(n, 1, "agent.run", case=f"case-{n}") for n in range(1, count + 1)]


def scores(count, value_=1.0):
    return [result(n, "exact", value_) for n in range(1, count + 1)]


def otlp_lock(ids, conditions, **rules):
    return lock(PROFILE, ids, conditions, options=dict(OPTIONS), **rules)


def cases():
    real = {E: (REAL/"traces.jsonl").read_bytes(), S: (REAL/"logs.jsonl").read_bytes()}
    ids = [f"case-0{n}" for n in range(1, 8)] + ["case-08"]
    full = otlp_lock(ids, [score("exact"), label("concise", "short")], cost=cost("lock_declared"),
                     interventions=matchers({"field": "event_name", "equals": "human.approval"},
                                            {"field": "attribute", "key": "agent.handoff", "equals": "human"}))
    yield Case("pos-real-export-with-logs", full, real, "completed",
               notes=["recorded through the OpenTelemetry Collector contrib 0.167.0 fileexporter"])
    yield Case("pos-real-export-spans-only", full, {E: real[E]}, "completed",
               notes=["without a logs file only span events count: case-02 has one exact result as a span event"])
    base = otlp_lock(["case-1", "case-2", "case-3"], [score("exact")])
    ok = roots(3)
    yield Case("pos-all-pass-request", base, {E: text(request(ok)), S: text(logs(scores(3)))}, "completed")
    yield Case("pos-all-pass-json-lines", base, {E: lines(ok), S: b"\n".join(
        json.dumps(logs([item])).encode() for item in scores(3))}, "completed")
    mixed = [span(1, 1, "agent.run", case="case-1"), span(2, 1, "agent.run", case="case-2"),
             span(3, 1, "agent.run", case="case-3", status=2)]
    yield Case("pos-mixed-pass-fail-error", base, {E: text(request(mixed)), S: text(logs(
        [result(1, "exact", 1.0), result(2, "exact", 0.0), result(3, "exact", 1.0)]))}, "completed")
    yield Case("pos-missing-case", base, {E: text(request(ok[:2])), S: text(logs(scores(2)))}, "completed")
    yield Case("pos-extra-rows", base, {E: text(request(ok + [span(8, 1, "agent.run", case="case-8"),
                                                              span(9, 1, "warmup")])), S: text(logs(scores(3)))},
               "completed", notes=["an unlocked case and a root without the case attribute are extra rows"])
    errors = [result(2, "exact", 1.0), result(2, "exact", 0.0), result(3, "exact", error="TimeoutError"),
              result(4, "exact", error=""), result(5, "exact", ("stringValue", "high")),
              result(6, "exact", ("intValue", "1"))]
    six = [f"case-{n}" for n in range(1, 7)]
    yield Case("pos-error-codes", otlp_lock(six, [score("exact")]), {E: text(request(roots(6))), S: text(logs(errors))},
               "completed", notes=["score_missing, score_ambiguous, metric_error, score_missing (empty error.type), "
                                   "score_not_numeric, pass (intValue as a string)"])
    labels = [result(1, "tone", label_value="short"), result(2, "tone", label_value="long"),
              result(3, "tone", ("intValue", 3)), result(3, "tone2", label_value=None)]
    yield Case("pos-label-condition", otlp_lock(["case-1", "case-2", "case-3"], [label("tone", "short")]),
               {E: text(request(roots(3))), S: text(logs([labels[0], labels[1],
                                                         {**labels[2], "attributes": attrs({
                                                             "gen_ai.evaluation.name": "tone",
                                                             "gen_ai.evaluation.score.label": ("intValue", 3)})}]))},
               "completed", notes=["a label written as an integer is label_missing"])
    upper = copy.deepcopy(ok)
    for item in upper:
        item["traceId"], item["spanId"] = item["traceId"].upper(), item["spanId"].upper()
    upper_logs = [dict(item, traceId=item["traceId"].upper()) for item in scores(3)]
    yield Case("pos-uppercase-hex-ids", base, {E: text(request(upper)), S: text(logs(upper_logs))}, "completed")
    numbers = [result(1, "exact", ("intValue", 1)), result(2, "exact", ("intValue", "1")),
               result(3, "exact", ("doubleValue", 1))]
    yield Case("pos-int-value-string-and-number", base, {E: text(request(ok)), S: text(logs(numbers))}, "completed")
    events_only = [span(1, 1, "agent.run", case="case-1", events=[("gen_ai.evaluation.result", {
        "gen_ai.evaluation.name": "exact", "gen_ai.evaluation.score.value": 1.0})]),
        span(2, 1, "agent.run", case="case-2"), span(2, 2, parent=1, events=[("gen_ai.evaluation.result", {
            "gen_ai.evaluation.name": "exact", "gen_ai.evaluation.score.value": 0.0})]),
        span(3, 1, "agent.run", case="case-3")]
    yield Case("pos-results-as-span-events-only", base, {E: text(request(events_only))}, "completed")
    yield Case("pos-results-in-both-forms-logs-win", base, {E: text(request(events_only)), S: text(logs(scores(3)))},
               "completed", notes=["with a logs file span events are never read, so each result counts once"])
    odd = [result(1, "exact", 1.0, trace=""), result(2, "exact", 1.0, span_k=7), result(3, "exact", 1.0, trace=tid(99)),
           result(1, "exact", 1.0, span_k=None)]
    yield Case("pos-results-ignored-when-unjoined", base, {E: text(request(ok)), S: text(logs(odd))}, "completed",
               notes=["an empty traceId, a spanId naming no span of its trace and an unknown trace are ignored; an "
                      "empty spanId joins by trace only"])
    named = [result(1, "exact", 1.0, event_name="", event_attr="gen_ai.evaluation.result"),
             result(2, "exact", 1.0, event_name=None, event_attr="gen_ai.evaluation.result"),
             result(3, "exact", 1.0, event_name="other.event", event_attr="gen_ai.evaluation.result")]
    yield Case("pos-event-name-attribute", base, {E: text(request(ok)), S: text(logs(named))}, "completed",
               notes=["event.name counts when eventName is empty or absent, never when eventName names another event"])
    costed = [span(1, 1, "agent.run", case="case-1"), span(1, 2, parent=1, attributes={"tl.cost_usd": 0.0012}),
              span(1, 3, parent=1, attributes={"tl.cost_usd": ("intValue", "1")}),
              span(2, 1, "agent.run", case="case-2"),
              span(3, 1, "agent.run", case="case-3", attributes={"tl.cost_usd": 0})]
    yield Case("pos-cost-known-unknown-zero", otlp_lock(["case-1", "case-2", "case-3"], [score("exact")],
                                                       cost=cost("lock_declared")),
               {E: text(request(costed)), S: text(logs(scores(3)))}, "completed")
    no_attr = otlp_lock(["case-1", "case-2", "case-3"], [score("exact")], cost=cost("lock_declared"))
    no_attr["options"]["cost_attribute"] = None
    from tallylock.imports import lock as locks
    yield Case("pos-cost-without-attribute", locks.validate(no_attr), {E: text(request(costed)),
                                                                       S: text(logs(scores(3)))}, "completed")
    marks = [span(1, 1, "agent.run", case="case-1", events=[("human.approval",), ("human.approval",)]),
             span(1, 2, "approve", parent=1, attributes={"agent.handoff": "human", "tries": 2, "ok": True}),
             span(2, 1, "agent.run", case="case-2", attributes={"rate": 0.5})]
    yield Case("pos-interventions-each-matcher", otlp_lock(["case-1", "case-2"], [score("exact")],
                                                          interventions=matchers(
        {"field": "span_name", "equals": "approve"}, {"field": "attribute", "key": "agent.handoff", "equals": "human"},
        {"field": "event_name", "equals": "human.approval"}, {"field": "attribute", "key": "tries", "equals": "2"},
        {"field": "attribute", "key": "ok", "equals": "true"}, {"field": "attribute", "key": "rate", "equals": "0.5"})),
        {E: text(request(marks)), S: text(logs(scores(2)))}, "completed",
        notes=["span 2 matches four matchers and counts once; the two events count twice; log records never count"])
    yield Case("pos-ignored-keys", base, {E: text(request([dict(ok[0], zeta=1, alpha=2), *ok[1:]])),
                                          S: text(logs(scores(3)))}, "completed")
    yield Case("pos-ignored-keys-cap-64", base, {E: text(request([many_keys(ok[0])])), S: text(logs(scores(1)))},
               "completed")
    yield from json_negatives(base, request(ok), E, {S: text(logs(scores(3)))}, row_depth=2)
    snake = {"resource_spans": [{"scope_spans": [{"spans": [{"trace_id": tid(1), "span_id": "1" * 16}]}]}]}
    yield Case("neg-snake-case-traces", base, {E: text(snake)}, "failed", "import_unknown_version")
    snake_logs = {"resourceLogs": [{"scopeLogs": [{"logRecords": [{"trace_id": tid(1), "event_name": "x"}]}]}]}
    yield Case("neg-snake-case-logs", base, {E: text(request(ok)), S: text(snake_logs)}, "failed",
               "import_unknown_version")
    enum = copy.deepcopy(ok)
    enum[0]["status"] = {"code": "STATUS_CODE_ERROR"}
    yield Case("neg-enum-written-as-name", base, {E: text(request(enum))}, "failed", "import_wrong_shape")
    two = copy.deepcopy(ok)
    two[0]["attributes"][0]["value"] = {"stringValue": "case-1", "intValue": "1"}
    yield Case("neg-any-value-two-members", base, {E: text(request(two))}, "failed", "import_wrong_shape")
    yield Case("neg-not-an-object", base, {E: text([request(ok)])}, "failed", "import_wrong_shape")
    b64 = copy.deepcopy(ok)
    b64[0]["traceId"] = base64.b64encode(bytes.fromhex(tid(1))).decode()
    yield Case("neg-base64-trace-id", base, {E: text(request(b64))}, "failed", "import_bad_value",
               notes=["standard proto3 JSON (MessageToJson) writes IDs as base64, which OTLP JSON forbids"])
    bad_int = copy.deepcopy(ok)
    bad_int[0]["attributes"].append({"key": "n", "value": {"intValue": "1.5"}})
    yield Case("neg-int-value-not-integer", base, {E: text(request(bad_int))}, "failed", "import_bad_value")
    yield Case("neg-case-id-129-bytes", base, {E: text(request(ok + [span(9, 1, case="x" * 129)]))}, "failed",
               "import_bad_case_id")
    yield Case("neg-case-id-zero-width", base, {E: text(request(ok + [span(9, 1, case="a​b")]))}, "failed",
               "import_bad_case_id")
    yield Case("neg-duplicate-case", base, {E: text(request(ok + [span(9, 1, case="case-1")]))}, "failed",
               "import_duplicate_case")
    yield Case("neg-no-matching-rows", base, {E: text(request([span(8, 1, case="case-8")]))}, "failed",
               "import_no_rows")
    one = otlp_lock(["case-1"], [score("exact")], cost=cost("lock_declared"))
    for name, item in (("negative", -0.01), ("too-big", 1e9), ("text", "0.01"), ("19-digits", 0.987654),
                       ("nan-string", ("doubleValue", "NaN")), ("double-value-boolean", ("doubleValue", True)),
                       ("int-value-object", ("intValue", {"v": 1}))):
        data = text(request([span(1, 1, case="case-1", attributes={"tl.cost_usd": item})]))
        yield Case(f"neg-cost-{name}", one, {E: data.replace(b"0.987654", b"0.0000000000000000001")}, "failed",
                   "import_bad_cost")
    yield Case("neg-too-large-string", base, {E: text(request(ok + [span(9, 1, "@@LONG@@")]))}, "failed",
               "import_too_large", recipe={"file": E, "expand": ["@@LONG@@", "x", 1024 * 1024 + 1]})
    yield from long_decimals(
        (one, {E: text(request([span(1, 1, case="case-1", attributes={"tl.cost_usd": LONG})]))}),
        (otlp_lock(["case-1"], [score("exact")], interventions=matchers({"field": "attribute", "key": "rate", "equals": "0.1"})),
         {E: text(request([span(1, 1, case="case-1", attributes={"rate": LONG})]))}),
        (base, {E: text(request([dict(ok[0], zz=LONG), *ok[1:]]))}))
    data = text(request(ok))
    import hashlib
    yield Case("replay-same-bytes", base, {E: data}, "failed", "import_duplicate_export",
               prior={"files": [hashlib.sha256(data).hexdigest()]})
    prior = {"files": ["0" * 64], "normalized": [normalized_sha(base, lines(ok))]}
    yield Case("replay-json-lines-other-whitespace", base, {E: lines(ok).replace(b'":', b'": ').replace(b"\n", b"\r\n")},
               "failed", "import_duplicate_export", prior=prior)
    yield Case("replay-pretty-printed-lines", base, {E: text(request(ok))}, "failed", "import_duplicate_export",
               prior={"files": ["0" * 64], "normalized": [normalized_sha(base, text(request(ok)).replace(b"\n", b""))]})
    logs_bytes = text(logs(scores(3)))
    yield Case("replay-second-file-equal-imports", base, {E: data, S: logs_bytes}, "completed",
               prior={"files": [hashlib.sha256(logs_bytes).hexdigest()]})
    for basis, scope in (("tool_docs", "task"), ("lock_declared", "task_and_eval")):
        bad = copy.deepcopy(base)
        bad["cost"] = cost(basis, scope)
        yield Case(f"lock-refused-{basis}-{scope}", bad, {E: data}, "lock_refused", "lock_invalid",
                   raw_lock=raw_lock(bad))
    bad = copy.deepcopy(base)
    bad["pass_rule"]["conditions"][0]["source"] = "human"
    yield Case("lock-refused-human-source", bad, {E: data}, "lock_refused", "lock_invalid", raw_lock=raw_lock(bad))
    bad = copy.deepcopy(base)
    bad["options"] = {}
    yield Case("lock-refused-no-options", bad, {E: data}, "lock_refused", "lock_invalid", raw_lock=raw_lock(bad))
