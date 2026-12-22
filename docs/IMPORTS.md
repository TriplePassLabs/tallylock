# Import results from your eval tool

Imports arrive in TallyLock 0.2.0b1. Check `tallylock --version` first: earlier versions do not have `lock`, `import`, `run --import` or the three new claim lines.

TallyLock reads the export your eval tool already writes. It locks the regression set before the first run, records each export as one attempt, and prints three claim lines: pass rate, cost per finished task and human intervention rate. Anyone can recheck them from the receipt file.

The full rules are in [the step 2 spec](roadmap/V0.2_STEP2_IMPORTS_CLAIMS.md). The protocol summary is in [PROTOCOL.md](PROTOCOL.md#imports-and-claim-types-step-2).

## What TallyLock checks

TallyLock checks that each export was committed with its attempt and that the claim math is right. It does not check that the tool's numbers are true.

Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human. Runs made in the tool and never imported can never be ruled out.

## How the examples below were made

Every command and output on this page was run against the recorded exports in `tests/fixtures/imports/`, in a fresh git repository per tool. Phoenix, DeepEval and OpenTelemetry exports were recorded from the real tools (Phoenix 23.0.0, DeepEval 4.3.7, OpenTelemetry Collector contrib 0.167.0). The LangSmith and Braintrust exports are provisional: built from the published API schema, not yet checked against a real export.

The examples pass `--no-tsa --no-anchor`, so they make no network requests. Leave both off to get the usual RFC 3161 and Bitcoin timestamps. Output is trimmed only where a line says so.

## The three steps

1. Write the rules: which cases count, what a pass is, where cost comes from, and which trace items mean a human stepped in.
2. Lock them with `tallylock lock new`, before the first run you want to count.
3. Record each run's export with `tallylock import` (an export you already have) or `tallylock run --import` (a command that writes the export).

Then `tallylock score` prints the claim set, `tallylock export PLAN --format receipt` writes the receipt file, and `tallylock verify FILE` checks it.

## The rule files

Each rule file is JSON. Write decimals as strings, with no trailing zeros: `"0.5"`, `"1"`.

The pass rule is a list of conditions, all of which must hold. A score condition compares one score. A label condition checks one label (Phoenix, LangSmith and OpenTelemetry only). `source` is `any`, `human` or `automated`, as each tool allows.

```json
{"conditions": [{"name": "Exact Match", "source": "any", "test": ">=", "value": "1"}, {"name": "Concise", "source": "any", "test": ">=", "value": "0.5"}]}
```

The cost rule names the currency (USD only), whether the tool's own docs say USD (`tool_docs`) or you do (`lock_declared`), and the scope (`task`, or `task_and_eval` to add the scorers' cost where the profile can):

```json
{"currency": "USD", "basis": "lock_declared", "scope": "task"}
```

The intervention rule lists matchers. A case's intervention count is the number of trace items that match any matcher. An item that matches two matchers counts once. Review after the task is not an intervention: match only what your agent records when a human acts during the task.

```json
{"matchers": [{"field": "tag", "equals": "human-approved"}, {"field": "metadata", "key": "handoff", "equals": "human"}]}
```

`--cost` and `--interventions` are optional. Without them, the claim set has only the pass rate line. `--tolerance FILE` sets how much worse a later run may be before `compare --claims` calls it worse (default 0 for all three). `--tool-ref` and `--content-sha256` record the tool's dataset name and a hash of your dataset file. They are shown as declared and never checked.

## DeepEval: `deepeval-test-run-v1`

Recorded fixture: `tests/fixtures/imports/deepeval/test_run_llm.json`, a DeepEval 4.3.7 test run. Set `DEEPEVAL_RESULTS_FOLDER` (or `DisplayConfig(results_folder=...)`) and DeepEval writes `test_run_<date>.json`; it also writes `.deepeval/.latest_run_full.json`. Both work. `.deepeval/.latest_test_run.json` is a wrapper and is refused.

Lock the set. `--cases-from` takes the case IDs from a reference export. `--cases FILE` takes a JSON array of IDs instead.

```text
$ tallylock lock new --profile deepeval-test-run-v1 --cases-from exports/test_run_llm.json --name "arith regression set" --pass-rule rules/pass-rule.json --cost rules/cost.json --interventions rules/interventions.json --out lock.json
Finished with exit 0.
```

The terminal summary says little. Add `--json` to see the lock's hash and any warnings. Here the same lock was written a second time, to a scratch path:

```text
$ tallylock lock new --profile deepeval-test-run-v1 --cases-from exports/test_run_llm.json --name "arith regression set" --pass-rule rules/pass-rule.json --cost rules/cost.json --interventions rules/interventions.json --out /tmp/lock-again.json --json
{"format":"tallylock.lock-new.v1","code":0,"out":"/tmp/lock-again.json","profile":"deepeval-test-run-v1","lock_sha256":"9c38f5b6228d4650dd6faa7bb798b17cff2cfd87507c43d100e709b2ba3469cc","lock8":"9c38f5b6","case_count":7,"warnings":["1 case ID looks like DeepEval's automatic names (test_case_N), which depend on test order. Set name on each test case or golden so a case keeps its ID."]}
```

The warning is real: one test case had no name, so DeepEval called it `test_case_6`. Name every test case so its ID stays the same between runs.

The lock it writes:

```json
{"cost":{"basis":"lock_declared","currency":"USD","scope":"task"},"format":"tallylock.lock.v1","interventions":{"matchers":[{"equals":"human-approved","field":"tag"},{"equals":"human","field":"metadata","key":"handoff"}]},"options":{},"pass_rule":{"conditions":[{"name":"Exact Match","source":"any","test":">=","value":"1"},{"name":"Concise","source":"any","test":">=","value":"0.5"}]},"profile":"deepeval-test-run-v1","set":{"case_count":7,"case_ids":["arith-1","arith-2","arith-3","arith-4","arith-5","arith-6","test_case_6"],"content_sha256":null,"name":"arith regression set","tool_ref":null},"tolerance":{"cost_per_finished_task":"0","intervention_rate":"0","pass_rate":"0"}}
```

Try the export without recording anything. `--check` exits 0 when the import would succeed and 2 when it would fail.

```text
$ tallylock import deepeval-test-run-v1 exports/test_run_llm.json --lock lock.json --check
Finished with exit 0.
```

Record it as an attempt:

```text
$ tallylock import deepeval-test-run-v1 exports/test_run_llm.json --lock lock.json --no-tsa --no-anchor
Run 1 finished. Recorded as attempt 1 of this plan.
Score: 5/7.
Timestamp: not requested.
Next: tallylock score
```

```text
$ tallylock score
Plan a61efe8c: 1 runs, 1 completed, 0 failed.
Best 0.714. Real score 0.714 (one scored run, no range yet).
Claim line to paste:
0.714 best of 1 runs; adjusted 0.714 (no interval, 1 completed, 0 failed); plan a61efe8c (1 of 1 in repo); ledger f5b8928a; tallylock check
These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds 1 of the 100 attempts this plan allows. It cannot rule out later attempts left out of the file.
Import claims to paste (values recorded in the export format, not checked as true):
pass rate 0.714 mean (no interval), worst 0.714; 5 of 7 case runs passed, 1 errors, 0 missing; 1 runs, 1 completed, 0 failed; via deepeval-test-run-v1; lock 9c38f5b6 (7 cases); plan a61efe8c (1 of 1 in repo); ledger f5b8928a; tallylock check | cost per finished task at least 0.003000 USD as declared, worst at least 0.003000 USD as declared; total at least 0.015000 USD as declared, 5 finished of 7 case runs, 1 with unknown cost; scope task; 1 runs, 1 completed, 0 failed; via deepeval-test-run-v1; lock 9c38f5b6 (7 cases); plan a61efe8c (1 of 1 in repo); ledger f5b8928a; tallylock check | human intervention rate 0.143 (1 of 7 case runs, 0 of them missing, 1 interventions), worst 0.143; rule e284c803; 1 runs, 1 completed, 0 failed; via deepeval-test-run-v1; lock 9c38f5b6 (7 cases); plan a61efe8c (1 of 1 in repo); ledger f5b8928a; tallylock check
```

What the numbers say. Five of seven cases passed. `arith-2` failed its exact match. `arith-3` is an error: its `Concise` scorer raised, so the case is `metric_error`, not a fail. `arith-6` has no `tokenCost`, so its cost is unknown and both cost numbers read `at least`. `arith-4` carries the tag and the metadata, which counts as one intervention, not two. `USD as declared` means the lock, not DeepEval's docs, says the unit is USD.

Write the receipt file and check it. `--with-outputs` puts the export bytes in the file, which `--reimport` needs.

```text
$ tallylock export a61efe8c --format receipt --with-outputs
$ tallylock verify a61efe8c.tallylock.json --reimport
Integrity: intact. Plan a61efe8c83769906ddbca816d051d263de75de92bd68dddfb8c02b3a9e56110d.
This file holds 1 of the 100 attempts this plan allows. It cannot rule out later attempts left out of the file.
Every hash in this file agrees. That is consistent with this file's hashes only: it does not show when the file was made, or that it was not rebuilt from scratch.
Import: consistent.
These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
Committed in the plan (consistent with this file's hashes; not proof they are true). Set 'arith regression set', 7 cases, lock 9c38f5b6, deepeval-test-run-v1.
Claim: receipt fields match.
Number of plans in the repository: not checkable from one file.
Attempt 1: re-derived: matches.
Time (RFC 3161): No RFC 3161 timestamp in this file.
Bitcoin: No OpenTimestamps proof in this file.
Other output files: checked.
Committed in the plan, not proof it is true: tallylock import deepeval-test-run-v1
Label supplied by the file, not checked: 'TallyLock plan a61efe8c' from 'not stated'.
```

(The export command's own output is left out: it prints the file's absolute path.) `Import: consistent` means the case results agree with the lock and the ledger (checks I1 to I8 in [PROTOCOL.md](PROTOCOL.md#imports-and-claim-types-step-2)). `re-derived: matches` means TallyLock ran the importer again on the export bytes in the file and got the same case results byte for byte. Without `--reimport`, `verify` leaves that line out. The browser page never runs importers and says so.

Check the claim set in the repository:

```text
$ tallylock check "pass rate 0.714 mean (no interval), worst 0.714; 5 of 7 case runs passed, 1 errors, 0 missing; 1 runs, 1 completed, 0 failed; via deepeval-test-run-v1; lock 9c38f5b6 (7 cases); plan a61efe8c (1 of 1 in repo); ledger f5b8928a; tallylock check | cost per finished task at least 0.003000 USD as declared, worst at least 0.003000 USD as declared; total at least 0.015000 USD as declared, 5 finished of 7 case runs, 1 with unknown cost; scope task; 1 runs, 1 completed, 0 failed; via deepeval-test-run-v1; lock 9c38f5b6 (7 cases); plan a61efe8c (1 of 1 in repo); ledger f5b8928a; tallylock check | human intervention rate 0.143 (1 of 7 case runs, 0 of them missing, 1 interventions), worst 0.143; rule e284c803; 1 runs, 1 completed, 0 failed; via deepeval-test-run-v1; lock 9c38f5b6 (7 cases); plan a61efe8c (1 of 1 in repo); ledger f5b8928a; tallylock check"
Claim checked: every number matches the recorded runs.
```

### The same export twice is refused, and the refusal is recorded

Importing one export again cannot add a run. The attempt is still recorded, as a failed one, so the try stays visible:

```text
$ tallylock import deepeval-test-run-v1 exports/test_run_llm.json --lock lock.json --no-tsa --no-anchor
Run 2 failed (import import_duplicate_export). Recorded as attempt 2 of this plan.
Score: none found. Print a line like 'tallylock: score=0.74' to record one.
Timestamp: not requested.
Exit code 3, from your command.
Next: tallylock score
```

The claim lines now say `2 runs, 1 completed, 1 failed`. The same export pretty-printed or with its keys reordered is refused the same way. For LangSmith and Braintrust, an export with the same tool-assigned experiment ID is refused too.

### Run the eval and import in one step

`tallylock run --lock L --import PROFILE:PATH -- CMD` runs your command, then imports the export it wrote at PATH. This is the stronger form: the command that makes the export is locked in the plan. The attempt is completed exactly when the import succeeds, whatever the command's exit code, because test runners such as pytest exit non-zero when tests fail.

In this example `eval.sh` stands in for your eval: it copies the recorded export to `.deepeval/.latest_run_full.json` and prints `eval done`.

```text
$ tallylock run --lock lock.json --import deepeval-test-run-v1:.deepeval/.latest_run_full.json --no-tsa --no-anchor -- sh eval.sh
eval done
Run 1 finished. Recorded as attempt 1 of this plan.
Score: 5/7.
Timestamp: not requested.
Next: tallylock score
```

`tallylock run --lock L --import P:PATH --check -- CMD` checks the export already at PATH against the plan that `run` would use, without running CMD or recording anything.

### Compare a candidate with a baseline

`tallylock compare BASELINE CANDIDATE --claims` takes two receipt files (or two plan IDs in one repository) made under the same lock, apart from tolerance. It says, for each claim type, `worse`, `unclear`, `not_worse`, `unknown` or `not_comparable`. It uses the baseline's tolerance. A claim is `worse` only when run-to-run noise does not explain the difference; [METHODS.md](METHODS.md#when-is-a-new-result-worse) says how. It exits 3 when a claim is worse, unknown or not comparable, else 0. Record at least 3 runs a side, better 5: with fewer, every claim is `unknown`.

Here the two files come from the test vectors (`tests/vectors/compare-noise/worse/`), renamed. Each holds 5 runs of 30 cases:

```text
$ tallylock compare v1.4.0.tallylock.json v1.5.0.tallylock.json --claims --human
Pass rate: worse. The pass rate fell from 0.907 to 0.673. That is more than run-to-run noise: with nothing changed, a drop this large shows up at most 0.01% of the time. 4 of 30 cases passed every baseline run and no candidate run.
Cost per finished task: worse. The cost per finished task rose from 0.001103 to 0.001485 USD. That is more than run-to-run noise: with nothing changed, a rise this large shows up at most 0.07% of the time.
Human intervention rate: not worse. 0.000 before, 0.000 after.
Broken cases (4). They passed every baseline run and no candidate run:
- case-001
- case-002
- case-003
- case-004
What this check could see: it would notice if about 3 of 30 cases that always passed broke, or if the cost per finished task rose by more than 0.000200 USD, or if about 1 of 30 cases that never needed a human started to need one.
Baseline: 5 runs, 5 completed, 0 failed.
Candidate: 5 runs, 5 completed, 0 failed.
Exit code 3: at least one claim type is worse or unknown.
```

A cost is `unknown` when the baseline's cost is a lower bound, because some case had no recorded cost. `--rule exact` gives the 0.2 rule, where any drop of the headline or of the worst run is `worse`, and its `tallylock.claim-compare.v1` output.

### Gate a release on the comparison

`tallylock gate CANDIDATE --baseline BASELINE` puts this comparison in front of a release: a worse claim blocks, and so by default do an unknown claim, too few runs, a lock change, a wider tolerance, a dirty tree and a missing timestamp. An unclear claim warns. It reads files only. See [Gate a release](../README.md#gate-a-release) in the README for the GitHub workflow, and [the release gate](PROTOCOL.md#release-gate-step-3) and [the noise rule](PROTOCOL.md#the-noise-rule-03) in the protocol for every step and reason code.

## Phoenix: `phoenix-experiment-v1`

Recorded fixture: `tests/fixtures/imports/phoenix/`, from Arize Phoenix 23.0.0. The first file is the experiment download, `GET /v1/experiments/{experiment_id}/json`. The second file is optional: the spans, the concatenated `data` arrays of `GET /v1/projects/{project}/spans/otlpv1`. Without spans, every cost is unknown and every intervention count is 0. The REST `/runs` shape is refused with a message naming the `/json` endpoint.

Rules: `exact` at least 1 and the `judged` label `correct`; cost from `llm.cost.total` on LLM spans, which the OpenInference conventions define in USD, so `basis` is `tool_docs`; interventions from the `human.approval` span event or the attribute `agent.handoff` = `human`.

```json
{"conditions": [{"name": "exact", "source": "any", "test": ">=", "value": "1"}, {"name": "judged", "source": "any", "label_in": ["correct"]}]}
{"currency": "USD", "basis": "tool_docs", "scope": "task"}
{"matchers": [{"field": "event_name", "equals": "human.approval"}, {"field": "attribute", "key": "agent.handoff", "equals": "human"}]}
```

```text
$ tallylock lock new --profile phoenix-experiment-v1 --cases-from exports/experiment.json --name "arith regression set" --pass-rule rules/pass-rule.json --cost rules/cost.json --interventions rules/interventions.json --out lock.json
Finished with exit 0.
$ tallylock import phoenix-experiment-v1 exports/experiment.json,exports/spans.json --lock lock.json --no-tsa --no-anchor
Run 1 finished. Recorded as attempt 1 of this plan.
Score: 5/8.
Timestamp: not requested.
Next: tallylock score
$ tallylock score
(trimmed to the claim set)
pass rate 0.625 mean (no interval), worst 0.625; 5 of 8 case runs passed, 2 errors, 0 missing; 1 runs, 1 completed, 0 failed; via phoenix-experiment-v1; lock 625238e6 (8 cases); plan 4d70f87f (1 of 1 in repo); ledger ec883008; tallylock check | cost per finished task at least 0.001760 USD, worst at least 0.001760 USD; total at least 0.008800 USD, 5 finished of 8 case runs, 1 with unknown cost; scope task; 1 runs, 1 completed, 0 failed; via phoenix-experiment-v1; lock 625238e6 (8 cases); plan 4d70f87f (1 of 1 in repo); ledger ec883008; tallylock check | human intervention rate 0.250 (2 of 8 case runs, 0 of them missing, 3 interventions), worst 0.250; rule 86d0d408; 1 runs, 1 completed, 0 failed; via phoenix-experiment-v1; lock 625238e6 (8 cases); plan 4d70f87f (1 of 1 in repo); ledger ec883008; tallylock check
```

The two errors are a task that raised (`task_error`) and a scorer that raised (`metric_error`). Annotations with `annotator_kind` `HUMAN` count as human; `LLM`, `CODE`, `DECISION` and `AGENT` count as automated.

## OpenTelemetry: `otlp-json-v1`

Recorded fixture: `tests/fixtures/imports/otlp/`, written by the OpenTelemetry Collector contrib 0.167.0 `fileexporter` with `format: json`. The first file holds traces (one `ExportTraceServiceRequest`, or JSON Lines of `TracesData`). The second file is optional and holds logs, where `gen_ai.evaluation.result` events normally are. Do not convert protobuf with `MessageToJson`: it writes IDs as base64, which OTLP JSON forbids.

OpenTelemetry has no standard case ID or cost field, so the lock names them with `--options`:

```json
{"case_id_attribute": "tl.case_id", "cost_attribute": "tl.cost_usd"}
```

Rules: `exact` at least 1 and the `concise` label `short`; cost `lock_declared` (OTLP states no unit); the same matchers as Phoenix.

```text
$ tallylock lock new --profile otlp-json-v1 --cases-from exports/traces.jsonl --name "arith regression set" --pass-rule rules/pass-rule.json --cost rules/cost.json --interventions rules/interventions.json --options rules/options.json --out lock.json
Finished with exit 0.
$ tallylock import otlp-json-v1 exports/traces.jsonl,exports/logs.jsonl --lock lock.json --no-tsa --no-anchor
Run 1 finished. Recorded as attempt 1 of this plan.
Score: 4/7.
Timestamp: not requested.
Next: tallylock score
$ tallylock score
(trimmed to the claim set)
pass rate 0.571 mean (no interval), worst 0.571; 4 of 7 case runs passed, 2 errors, 0 missing; 1 runs, 1 completed, 0 failed; via otlp-json-v1; lock 9ba97c8e (7 cases); plan d9b6d218 (1 of 1 in repo); ledger ea3ee845; tallylock check | cost per finished task at least 0.002200 USD as declared, worst at least 0.002200 USD as declared; total at least 0.008800 USD as declared, 4 finished of 7 case runs, 2 with unknown cost; scope task; 1 runs, 1 completed, 0 failed; via otlp-json-v1; lock 9ba97c8e (7 cases); plan d9b6d218 (1 of 1 in repo); ledger ea3ee845; tallylock check | human intervention rate 0.286 (2 of 7 case runs, 0 of them missing, 3 interventions), worst 0.286; rule 86d0d408; 1 runs, 1 completed, 0 failed; via otlp-json-v1; lock 9ba97c8e (7 cases); plan d9b6d218 (1 of 1 in repo); ledger ea3ee845; tallylock check
```

A root span with status code 2 is a task error. A trace with no span carrying the cost attribute has unknown cost. OTLP only allows `source: any`: it has no standard marker for a human score. When a logs file is given, evaluation results come only from it, never also from span events, so no result counts twice.

## LangSmith: `langsmith-runs-v1` (provisional)

Provisional: built from the published API schema, not yet checked against a real export. The fixture in `tests/fixtures/imports/langsmith/` was built by hand to the `langsmith` 0.17.0 SDK schemas.

The first file is the runs, as `json.dumps([r.dict() for r in client.list_runs(project_name=EXPERIMENT)], default=str)` writes them. The second file is optional: the feedback, from `client.list_feedback(run_ids=[root ids])`. Root runs with a `reference_example_id` are the cases.

Rules: `correctness` from an automated source at least 1, and `is_concise` equal to 1 (LangSmith allows boolean scores; true is 1); cost from the root run's `total_cost` with `basis` `tool_docs`; interventions from the tag `human-in-the-loop` or a run named `human_approval`.

```json
{"conditions": [{"name": "correctness", "source": "automated", "test": ">=", "value": "1"}, {"name": "is_concise", "source": "any", "test": "==", "value": "1"}]}
{"currency": "USD", "basis": "tool_docs", "scope": "task"}
{"matchers": [{"field": "tag", "equals": "human-in-the-loop"}, {"field": "span_name", "equals": "human_approval"}]}
```

```text
$ tallylock lock new --profile langsmith-runs-v1 --cases-from exports/runs.json --name "arith regression set" --pass-rule rules/pass-rule.json --cost rules/cost.json --interventions rules/interventions.json --out lock.json
Finished with exit 0.
$ tallylock import langsmith-runs-v1 exports/runs.json,exports/feedback.json --lock lock.json --no-tsa --no-anchor
Run 1 finished. Recorded as attempt 1 of this plan.
Score: 3/5.
Timestamp: not requested.
Next: tallylock score
$ tallylock score
(trimmed to the claim set)
pass rate 0.600 mean (no interval), worst 0.600; 3 of 5 case runs passed, 1 errors, 0 missing; 1 runs, 1 completed, 0 failed; via langsmith-runs-v1; lock 3ac402a4 (5 cases); plan 880e0fe1 (1 of 1 in repo); ledger 75cc6a7c; tallylock check | cost per finished task at least 0.001900 USD, worst at least 0.001900 USD; total at least 0.005700 USD, 3 finished of 5 case runs, 1 with unknown cost; scope task; 1 runs, 1 completed, 0 failed; via langsmith-runs-v1; lock 3ac402a4 (5 cases); plan 880e0fe1 (1 of 1 in repo); ledger 75cc6a7c; tallylock check | human intervention rate 0.400 (2 of 5 case runs, 0 of them missing, 2 interventions), worst 0.400; rule b914d139; 1 runs, 1 completed, 0 failed; via langsmith-runs-v1; lock 3ac402a4 (5 cases); plan 880e0fe1 (1 of 1 in repo); ledger 75cc6a7c; tallylock check
```

Feedback from `feedback_source.type` `app` is taken as human. LangSmith's docs do not say so; it is read from the API's list of source types. `task_and_eval` cost is not supported: evaluator runs live in other traces.

## Braintrust: `braintrust-events-v1` (provisional)

Provisional: built from the published API schema, not yet checked against a real export. The fixture in `tests/fixtures/imports/braintrust/` was built by hand to the Braintrust OpenAPI spec at commit 2caa006 and the `braintrust` 0.58.0 SDK.

The one input file is a `POST /v1/experiment/{id}/fetch` response, or a JSON array of its events from several pages. Rows with the same `id` keep the newest `_xact_id`. Root spans whose `origin` is a dataset record are the cases.

Rules: `exact` at least 1 (Braintrust scores are numbers; label conditions are not supported); cost from `metrics.estimated_cost` on LLM spans, documented in USD, so `basis` is `tool_docs`; interventions from spans of type `tool` or the tag `human-in-the-loop`.

```json
{"conditions": [{"name": "exact", "source": "any", "test": ">=", "value": "1"}]}
{"currency": "USD", "basis": "tool_docs", "scope": "task"}
{"matchers": [{"field": "span_type", "equals": "tool"}, {"field": "tag", "equals": "human-in-the-loop"}]}
```

```text
$ tallylock lock new --profile braintrust-events-v1 --cases-from exports/events.json --name "arith regression set" --pass-rule rules/pass-rule.json --cost rules/cost.json --interventions rules/interventions.json --out lock.json
Finished with exit 0.
$ tallylock import braintrust-events-v1 exports/events.json --lock lock.json --no-tsa --no-anchor
Run 1 finished. Recorded as attempt 1 of this plan.
Score: 3/5.
Timestamp: not requested.
Next: tallylock score
$ tallylock score
(trimmed to the claim set)
pass rate 0.600 mean (no interval), worst 0.600; 3 of 5 case runs passed, 1 errors, 0 missing; 1 runs, 1 completed, 0 failed; via braintrust-events-v1; lock e3a5fd3b (5 cases); plan 2c97b175 (1 of 1 in repo); ledger 24fb8d2f; tallylock check | cost per finished task at least 0.001566 USD, worst at least 0.001566 USD; total at least 0.004700 USD, 3 finished of 5 case runs, 1 with unknown cost; scope task; 1 runs, 1 completed, 0 failed; via braintrust-events-v1; lock e3a5fd3b (5 cases); plan 2c97b175 (1 of 1 in repo); ledger 24fb8d2f; tallylock check | human intervention rate 0.400 (2 of 5 case runs, 0 of them missing, 2 interventions), worst 0.400; rule 07c59718; 1 runs, 1 completed, 0 failed; via braintrust-events-v1; lock e3a5fd3b (5 cases); plan 2c97b175 (1 of 1 in repo); ledger 24fb8d2f; tallylock check
```

Start a new Braintrust experiment for each attempt. `Eval(..., update=True)` adds runs to the same experiment, so a second export has the same experiment ID and is refused as a replay.

## Reading the claim lines

`tallylock score` prints the set on one line, joined by ` | `. Here are the DeepEval lines one per line:

```text
pass rate 0.714 mean (no interval), worst 0.714; 5 of 7 case runs passed, 1 errors, 0 missing; 1 runs, 1 completed, 0 failed; via deepeval-test-run-v1; lock 9c38f5b6 (7 cases); plan a61efe8c (1 of 1 in repo); ledger f5b8928a; tallylock check
cost per finished task at least 0.003000 USD as declared, worst at least 0.003000 USD as declared; total at least 0.015000 USD as declared, 5 finished of 7 case runs, 1 with unknown cost; scope task; 1 runs, 1 completed, 0 failed; via deepeval-test-run-v1; lock 9c38f5b6 (7 cases); plan a61efe8c (1 of 1 in repo); ledger f5b8928a; tallylock check
human intervention rate 0.143 (1 of 7 case runs, 0 of them missing, 1 interventions), worst 0.143; rule e284c803; 1 runs, 1 completed, 0 failed; via deepeval-test-run-v1; lock 9c38f5b6 (7 cases); plan a61efe8c (1 of 1 in repo); ledger f5b8928a; tallylock check
```

- Pass rate: the mean over completed runs of passed cases divided by locked cases, its 95% interval once there are two or more completed runs, and the worst run. Errors and missing cases count as not passed.
- Cost per finished task: the total cost of every case run (failed and errored ones too) divided by the number of passed case runs. `at least` means some cost was unknown, so the number is a lower bound. `worst` is the costliest run; `unbounded` means a run finished nothing.
- Human intervention rate: the share of case runs with at least one matched intervention, plus missing case runs. `rule` is a short hash of the locked matchers.
- `via` names the export format. `lock` is the first 8 hex of the lock's hash. Failed attempts count in `runs` and `failed`, never in a value.

Paste the whole set into `tallylock check` to recheck it in the repository, or export a receipt file and run `tallylock verify FILE` or use the browser page.

Files with pass rate, cost or intervention claims need TallyLock 0.2.0b1 or later, or the current page. Older versions show the claim as not a TallyLock claim line.
