# DeepEval fixtures: `deepeval-test-run-v1` and `deepeval-test-run-v2`

Both profiles read the files of this folder. The ones in `v2/` were recorded later, for the second profile.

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

## `v2/`

Recorded on 2026-12-23 from DeepEval 4.3.7 on Python 3.12.16, with `DEEPEVAL_TELEMETRY_OPT_OUT=YES` and no API key: every kind
of case that DeepEval's own verdict depends on. `run.sh VENV` records all files in an empty folder that holds the scripts.
`metrics.py` has the metrics, none of which asks a model. Then the home folder, the user name and the host name were
replaced by `~`, `user` and `host`, where a file had them.

1. `groups.json` is `.deepeval/.latest_run_full.json` after `deepeval test run test_groups.py` (`groups.py` here, so that no
   test runner collects it). It has groups of cases with different metrics, a judge that raises, metrics that are marked flaky,
   that have no threshold or that miss a field, a metric that is called `success`, two conversations and a case with a picture.
   Three tests are not in it. DeepEval refuses a list of metrics without one that can decide (`only-flaky`, `no-threshold`),
   and one test raises before it asks DeepEval.
2. `groups-i-s.json` is the same with `-i -s`. A metric that raised now has its `error` text. One that misses a field is not
   in the file, and neither is a case that had no other metric.
3. `batch.json`, `classes.json`, `expects.json` and `trace.json` come from `run_eval.py`, which calls `deepeval.evaluate`: a
   list of metrics for all cases of which some are skipped, classifiers with and without an expected label, expectations, and
   an agent with metrics on its parts, one of which raises. In the files with `-metric`, a metric for the whole case comes on
   top.
