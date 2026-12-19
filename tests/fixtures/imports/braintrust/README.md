# Braintrust fixture: `braintrust-events-v1` (provisional)

Provisional: not yet checked against a real export. Hand-built on 2026-12-17 by `make_fixture.py` to the
Braintrust OpenAPI spec at commit 2caa006 (`ExperimentEvent`, `FetchExperimentEventsResponse`, `SpanAttributes`)
and the `braintrust` Python SDK 0.58.0, both read from their published files.

- `events.json`: one `POST /v1/experiment/{id}/fetch` response, `{"events": [...], "cursor": null}`. Every event
  has the required fields (`id`, `_xact_id`, `created`, `project_id`, `experiment_id`, `span_id`,
  `root_span_id`). 5 root spans (`span_attributes.type` `eval`, `origin.object_type` `dataset`) each with a
  `task` span, an `llm` span with `metrics.estimated_cost`, a scorer span (`type` `score`, `purpose` `scorer`)
  and a judge `llm` span under it; root 1 has a `review` span with a human score `human_ok`; root 2 appears twice
  (`_xact_id` 999 and 1002), so deduplication keeps the newer one; root 4 has an `error`; root 3's LLM span has no
  `estimated_cost`.
- `meta.json`: the experiment ID, dataset ID and example IDs (not an export file).

To record a real export: a Braintrust account and an API key in `BRAINTRUST_API_KEY`; run
`braintrust.Eval(...)` over a small dataset with a code scorer, add a human review score in the UI, then
`curl -X POST https://api.braintrust.dev/v1/experiment/$EXPERIMENT_ID/fetch -H "Authorization: Bearer
$BRAINTRUST_API_KEY" -d '{"limit": 1000}'` (following `cursor` until null) and replace this file. Check open
question 5 (are review scores on `review` spans in the fetch?) and open question 6 (does the UI's Download JSON
use the fetch shape?).
