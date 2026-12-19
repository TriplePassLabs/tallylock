# OpenTelemetry fixture: `otlp-json-v1`

Recorded on 2026-12-17 with the OpenTelemetry Collector contrib 0.167.0 (release binary
`otelcol-contrib_0.167.0_darwin_arm64.tar.gz`, SHA-256 checked against the release's `.sha256` file) and the
OpenTelemetry Python SDK 1.46.1 with `opentelemetry-exporter-otlp-proto-http` 1.46.1, on Python 3.12.16.

How: `run_otlp.sh` starts the Collector with `otelcol.yaml` (an OTLP/HTTP receiver on 127.0.0.1:4328 and two
`file` exporters with `format: json`), runs `record_otlp.py`, waits 3 seconds and stops the Collector. The
script sends 7 cases as root spans `agent.run` with attribute `tl.case_id`, child spans `plan` and `llm call`
(attribute `tl.cost_usd`, a double, on the LLM span only), and emits each evaluation result as a log record with
`event_name` `gen_ai.evaluation.result` inside the root span. Deliberate behavior: `case-02` answers wrong and also
writes its result as a span event; `case-03`'s `concise` result carries `error.type`; `case-04` fails (status code
2) and has no result; `case-05` and `case-06` record `human.approval` events and `case-06` sets
`agent.handoff` = `human`; `case-07` makes no LLM call; one `warmup` root has no case attribute.

`traces.jsonl` and `logs.jsonl` are the Collector's `fileexporter` output, unchanged: JSON Lines of `TracesData`
and `LogsData`.

Fields of spec 2.5 present: `resourceSpans`, `scopeSpans`, `spans` with `traceId`, `spanId`, `parentSpanId`,
`name`, `attributes`, `events`, `status.code`; `intValue` written as a decimal string; `doubleValue`;
`resourceLogs`, `scopeLogs`, `logRecords` with `eventName`, `traceId`, `spanId`, `attributes`;
`gen_ai.evaluation.name`, `gen_ai.evaluation.score.value`, `gen_ai.evaluation.score.label`, `error.type`.
Absent: the transitional `event.name` attribute (the SDK writes `eventName`), uppercase hex IDs and `intValue` as a
number token (the vectors cover them).

Recorded as described; the recording machine's home path and host name were then replaced with neutral values. Nothing else was changed.
