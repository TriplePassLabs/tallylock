# Phoenix fixture: `phoenix-experiment-v1`

Recorded on 2026-12-17 from Arize Phoenix 23.0.0 (`pip install arize-phoenix==23.0.0 arize-phoenix-client==5.0.0`,
which brought `openinference-semantic-conventions` 0.1.48 and `opentelemetry-sdk` 1.46.1) on Python 3.12.16.

How: `run_phoenix.sh` starts `phoenix serve` on 127.0.0.1:6106 with a fresh working directory and telemetry off,
runs `record_phoenix.py`, then stops the server. The script:

1. creates a dataset of 8 arithmetic examples;
2. runs one experiment (`client.experiments.run_experiment`, repetitions 1) whose task writes a `plan` span and an
   `llm call` span (`openinference.span.kind` `LLM`, `llm.cost.total` as a double) through a global tracer
   provider. Deliberate behavior: `3*3` answers wrong, `6/2` raises (a task error), `9-9` makes no LLM call (cost 0),
   `8/4`'s LLM span has no cost (unknown), `5+5` and `7*6` record a `human.approval` span event and `7*6` sets
   `agent.handoff` = `human`;
3. two code evaluators: `exact` (score) and `judged` (score and label, with its own LLM span costing 0.0005), which
   raises on `10-7` (a scorer error);
4. adds two `HUMAN` annotations (`human_review`) and one `DECISION` annotation (`release_gate`) through
   `POST /v1/experiment_evaluations`;
5. waits 10 seconds for ingestion, then downloads `GET /v1/experiments/{id}/json` as `experiment.json` (unchanged
   bytes), and the concatenated `data` arrays of `GET /v1/projects/{project}/spans/otlpv1` (limit 100, following
   `next_cursor`) for the experiment's project and then the `evaluators` project as `spans.json`;
6. `meta.json` records the experiment ID, project names and example IDs (not an export file).

Fields of spec 2.1 present: every record field (`example_id`, `repetition_number`, `error`, `trace_id`,
`annotations`, `input`, `reference_output`, `output`, `latency_ms`, `start_time`, `end_time`,
`prompt_token_count`, `completion_token_count`); every annotation field (`name`, `score`, `label`,
`annotator_kind` with values `CODE`, `HUMAN` and `DECISION`, `error`, `trace_id`); span fields `trace_id`,
`span_id`, `parent_span_id`, `name`, `attributes`, `events`. Absent: annotator kinds `LLM` and `AGENT` (no LLM
evaluator was run); an unknown annotator kind (the server accepts only its five kinds, so the vectors cover it).

AnyValue spelling (open question 1, now pinned): Phoenix's `OtlpSpan` export writes every attribute value as an
object with all seven snake_case members `array_value`, `bool_value`, `bytes_value`, `double_value`, `int_value`,
`kvlist_value` and `string_value`, with `null` for the unused ones. The value is the single non-null member.
`events` is `null` on a span without events. Human annotations have a null `trace_id`.

Recorded as described; the recording machine's home path and host name were then replaced with neutral values. Nothing else was changed.
