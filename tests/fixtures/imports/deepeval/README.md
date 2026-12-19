# DeepEval fixture: `deepeval-test-run-v1`

Recorded on 2026-12-17 from DeepEval 4.3.7 (`pip install deepeval==4.3.7`) on Python 3.12.16, with
`DEEPEVAL_TELEMETRY_OPT_OUT=1` and no API key.

How: `run_deepeval.sh` runs `record_deepeval.py` from an empty working directory. The script calls
`deepeval.evaluate` twice with code metrics only (`AsyncConfig(run_async=False)`,
`ErrorConfig(ignore_errors=True)`, `DisplayConfig(results_folder=...)`):

1. `test_run_llm.json`: 7 `LLMTestCase`s (`identifier` `tl-step2-llm`) with metrics `Exact Match` (records an
   `evaluationCost` of 0.0004) and `Concise` (raises on `10-7`, so DeepEval records `error` and no `score`).
   `3*3` answers wrong; `9-9` has no `token_cost`; the last case has no name, so DeepEval named it `test_case_6`;
   `5+5` carries tags and metadata `{"handoff": "human"}`. The file is DeepEval's own
   `<results_folder>/test_run_20261217_013031.json`, renamed.
2. `test_run_chat.json`: 2 `ConversationalTestCase`s with a conversational metric `Resolved`
   (`identifier` `tl-step2-chat`).
3. `latest_run_full.json` and `latest_test_run.json` are DeepEval's `.deepeval/.latest_run_full.json` and
   `.deepeval/.latest_test_run.json` after the second run. The second is the `testRunData` wrapper that the profile
   refuses.

Fields of spec 2.4 present: `testCases`, `conversationalTestCases` (in separate runs; the vectors join them),
`[].name`, `[].success`, `[].metricsData` with `name`, `score`, `error` and `evaluationCost`, `[].tokenCost`,
`[].tags`, `[].metadata`, `identifier`. Absent: `datasetAlias` and `datasetVersion` (set only when evaluating a
named dataset; the vectors cover them).
