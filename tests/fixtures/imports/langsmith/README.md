# LangSmith fixture: `langsmith-runs-v1` (provisional)

Provisional: not yet checked against a real export. Hand-built on 2026-12-17 by `make_fixture.py` to the
`langsmith` Python SDK 0.17.0 schemas (`schemas.py`: `RunBase` and `Run`, lines 394-610; `FeedbackBase`,
lines 703-745), read from the PyPI wheel.

- `runs.json`: what `json.dumps([r.dict() for r in client.list_runs(project_name=EXPERIMENT)], default=str)`
  writes: every Run field, UUIDs and `Decimal` costs as strings, datetimes as `str(datetime)`. 5 root runs with
  `reference_example_id`, their `llm` child runs, two `human_approval` tool runs (tag `human-in-the-loop`,
  metadata `handoff` = `human`), and one `warmup` root with no example. Root 4 has an `error` and status `error`;
  root 4's `total_cost` is null.
- `feedback.json`: what `json.dumps([f.dict() for f in client.list_feedback(run_ids=ROOT_IDS)], default=str)`
  writes: `correctness` from `feedback_source.type` `model`, a boolean `is_concise` from `api`, and `user_rating`
  from `app` (taken as human, open question 3).
- `meta.json`: the session ID and example IDs (not an export file).

To record a real export: a LangSmith account and an API key in `LANGSMITH_API_KEY`; run an experiment with
`langsmith.evaluate(...)` over a small dataset; then run the two `json.dumps` lines above with the experiment's
project name and the root run IDs, and replace these files. Check that `total_cost` is a decimal string, that
`feedback_source.type` for UI reviews is `app`, and that `extra.metadata` holds run metadata.
