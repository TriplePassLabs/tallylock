# Import results from your eval tool

TallyLock reads the export your eval tool already writes. It locks the regression set before the first run, records each export as one attempt, and prints three claim lines: pass rate, cost per finished task and human intervention rate. Anyone can recheck them from the receipt file.

The full rules are in [the step 2 spec](roadmap/V0.2_STEP2_IMPORTS_CLAIMS.md) and, for the three profiles of 0.3, in [their own spec](roadmap/V0.3_IMPORT_PROFILES.md). The protocol summary is in [PROTOCOL.md](PROTOCOL.md#imports-and-claim-types-step-2).

## What TallyLock checks

TallyLock checks that each export was committed with its attempt and that the claim math is right. It does not check that the tool's numbers are true.

Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human. Runs made in the tool and never imported can never be ruled out.

A lock holds the names of the cases and TallyLock's own rules. It does not hold the checks inside your tool, such as promptfoo's `assert` lines or the scorer of an Inspect AI task. Make one of them easier, and more cases pass with the same lock. So give the file with the checks to every run: `tallylock run --dataset FILE`. The plan then holds a hash of it, and `compare --claims` and `gate` say when it differs between two versions.

## How the examples below were made

Every command and output on this page was run, in a fresh git repository per tool, against the recorded exports in `tests/fixtures/imports/` (the cases file comes from the script shown). Phoenix, DeepEval and OpenTelemetry exports were recorded from the real tools (Phoenix 23.0.0, DeepEval 4.3.7, OpenTelemetry Collector contrib 0.167.0), and so were the Inspect AI and promptfoo ones (Inspect AI 0.3.298, promptfoo 0.128.0; the home folder, user name and host name of the recording machine were then replaced, so hashes are of the scrubbed files). The LangSmith and Braintrust exports are provisional: built from the published API schema, not yet checked against a real export.

The sections for promptfoo, Inspect AI and DeepEval begin with the whole way. Those commands were run with the tools themselves, on a small eval of a support assistant: 14 questions, and a table of answers in place of a paid model.

All of them ran with `--no-tsa --no-anchor`, which most examples show, so no timestamp service was asked. Leave both off to get the usual RFC 3161 and Bitcoin timestamps. Output is trimmed only where a line says so.

## The three steps

1. Write the rules: which cases count, what a pass is, where cost comes from, and which trace items mean a human stepped in.
2. Lock them with `tallylock lock new`, before the first run you want to count.
3. Record each run's export with `tallylock import` (an export you already have) or `tallylock run --import` (a command that writes the export).

Then `tallylock score` prints the claim set, `tallylock export PLAN --format receipt` writes the receipt file, and `tallylock verify FILE` checks it.

When you add cases later, run your eval once and repeat the `lock new` command with `--replace`. It writes over the old lock, and over no other file, and says which cases are gone and which are new. Look at those that are gone: after an eval that stopped halfway, the new lock would lose the rest. The gate still compares the old cases: [when your cases change](QUICKSTART.md#when-your-cases-change).

## The rule files

Each rule file is JSON. Write decimals as strings, with no trailing zeros: `"0.5"`, `"1"`.

The pass rule is a list of conditions, all of which must hold. A score condition compares one score. A label condition checks one label (Phoenix, LangSmith, OpenTelemetry and Inspect AI only). `source` is `any`, `human` or `automated`, as each tool allows.

```json
{"conditions": [{"name": "Exact Match", "source": "any", "test": ">=", "value": "1"}, {"name": "Concise", "source": "any", "test": ">=", "value": "0.5"}]}
```

Three profiles have a default, so `--pass-rule` can be left out: `cases-jsonl-v1` (`pass` is true), `promptfoo-results-v1` and `deepeval-test-run-v2` (`success` is true, the tool's own verdict).

The cost rule names the currency (USD only), whether the tool's own docs say USD (`tool_docs`) or you do (`lock_declared`), and the scope (`task`, or `task_and_eval` to add the scorers' cost where the profile can):

```json
{"currency": "USD", "basis": "lock_declared", "scope": "task"}
```

The intervention rule lists matchers. A case's intervention count is the number of trace items that match any matcher. An item that matches two matchers counts once. Review after the task is not an intervention: match only what your agent records when a human acts during the task.

```json
{"matchers": [{"field": "tag", "equals": "human-approved"}, {"field": "metadata", "key": "handoff", "equals": "human"}]}
```

`--cost` and `--interventions` are optional. Without them, the claim set has only the pass rate line. `--tolerance FILE` sets how much worse a later run may be before `compare --claims` calls it worse (default 0 for all three). `--tool-ref` and `--content-sha256` record the tool's dataset name and a hash of your dataset file. They are shown as declared and never checked.

## Any eval: `cases-jsonl-v1`

On your computer: the commands below. On GitHub: [the workflow of the action](https://github.com/TriplePassLabs/tallylock-action/blob/v2/README.md#check-every-pull-request) reads such a file on every pull request.

This is the shortest way from any eval to the gate. If your eval tool is not on this page, or you have no tool, write one JSON object a line, one line a case:

```json
{"case": "arith-1", "pass": true, "scores": {"exact": 1}, "cost_usd": 0.0003}
{"case": "arith-2", "pass": false, "human": true, "tags": ["slow"], "metadata": {"topic": "sums"}}
{"case": "arith-3", "error": "the tool call timed out"}
```

| Field | Meaning |
|---|---|
| `case` | Required. The case's name, text or a whole number. Use the same name in every run |
| `pass` | `true` or `false` |
| `scores` | Named numbers, for pass rules such as "accuracy at least 0.8" |
| `error` | Text: the case broke before it could be scored. It counts as not passed |
| `cost_usd` | The case's cost in US dollars. Left out means unknown, which is not the same as 0 |
| `human` | `true`, or how many times a person had to step in during the task |
| `tags`, `metadata` | For intervention rules that match them |
| `run` | A name for this run. You do not need it with `tallylock run --import`; see below |

Every line needs `case` and at least one of `pass`, `scores` and `error`. Two lines with the same `case` are refused, so write a new file for each run. A JSON array is refused: write one object a line. A line may be at most 1 MiB, so keep long texts out of the file.

Here is a whole eval. `eval.py`:

```python
import json

SUMS = {"2+2": 4, "3*3": 9, "10-7": 3, "8/2": 4, "5+5": 10, "9-9": 0,
        "6*7": 42, "12/3": 4, "7+8": 15, "20-6": 14, "3*5": 15, "100/4": 25}
WRONG = {"100/4"}  # your model or agent goes here; this toy gets one sum wrong

with open("results.jsonl", "w") as out:
    for question, expected in SUMS.items():
        answer = expected + 1 if question in WRONG else expected
        out.write(json.dumps({"case": question, "pass": answer == expected, "cost_usd": 0.0003}) + "\n")
```

Run it once by hand, then lock the cases. No pass rule is needed: the default is that `pass` is true. `rules/cost.json` is `{"currency": "USD", "basis": "tool_docs", "scope": "task"}`; leave `--cost` out if you do not track cost. Put `results.jsonl` in `.gitignore` and commit the lock before the runs that count.

```text
$ python3 eval.py
$ tallylock lock new --profile cases-jsonl-v1 --cases-from results.jsonl --name "arith set" --cost rules/cost.json --out lock.json
(paths shortened)
Wrote the lock to lock.json.
Lock e7af0f54: 12 cases, profile cases-jsonl-v1.
Full digest: e7af0f54d00375483fee12317f2d0913dcb85ced1492262c52257b75a98b0021.
Next: tallylock run --repeat 5 --lock lock.json --import cases-jsonl-v1:RESULTS -- YOUR EVAL
```

Record five runs:

```text
$ tallylock run --lock lock.json --import cases-jsonl-v1:results.jsonl --repeat 5 --no-tsa --no-anchor -- python3 eval.py
Ran 5 times: 5 finished, 0 failed.
This record now has 5 runs.
Next: tallylock score
$ tallylock score
(trimmed to the claim set)
pass rate 0.917 mean ± 0.000 (95% CI), worst 0.917; 55 of 60 case runs passed, 0 errors, 0 missing; 5 runs, 5 completed, 0 failed; via cases-jsonl-v1; lock e7af0f54 (12 cases); plan f1f472f2 (1 of 1 in repo); ledger c7d07b95; tallylock check | cost per finished task 0.000327 USD, worst 0.000327 USD; total 0.018000 USD, 55 finished of 60 case runs, 0 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via cases-jsonl-v1; lock e7af0f54 (12 cases); plan f1f472f2 (1 of 1 in repo); ledger c7d07b95; tallylock check
$ tallylock export f1f472f2 --format receipt --with-outputs
$ tallylock verify f1f472f2.tallylock.json --reimport
(trimmed)
5 runs that fit together, but with no checked time.
A file that somebody rewrote from start to end would look the same.
This record has room for 100 runs, and 5 are in this file. Later runs may have been left out.
This file does not show who ran this, what really ran, or how many other tries there were.
The claim in this file matches its runs.
5 runs, 5 completed, 0 failed.
Pass rate 0.917 mean ± 0.000 (95% CI), worst 0.917; 55 of 60 case runs passed, 0 errors, 0 missing; 12 cases.
Cost per finished task 0.000327 USD, worst 0.000327 USD; total 0.018000 USD, 55 finished of 60 case runs, 0 with unknown cost; scope task.
Import: consistent.
Attempt 1: re-derived: matches.
Attempt 2: re-derived: matches.
Attempt 3: re-derived: matches.
Attempt 4: re-derived: matches.
Attempt 5: re-derived: matches.
```

The next commit changes nothing that matters. Five runs there give a second receipt file, and the gate compares the two:

```text
$ tallylock gate 8e47416c.tallylock.json --baseline f1f472f2.tallylock.json --no-require-timestamp
(trimmed)
TallyLock release check: passed, no clear change.
pass rate: not worse; candidate 91.7%, worst 91.7%; baseline 91.7%, worst 91.7%; tolerance 0.
cost per finished task: not worse; candidate 0.000327, worst 0.000327; baseline 0.000327, worst 0.000327; tolerance 0.
No case broke. 11 of 12 cases passed every baseline run, and each of them passed every candidate run too.
What this check could see: it would usually notice if 1 of 12 cases that always passed broke. A drop of the pass rate under 10.0 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 2.5 points.
Exit code 0: passed.
```

Then a commit breaks two sums:

```text
$ tallylock gate ca0b7064.tallylock.json --baseline f1f472f2.tallylock.json --no-require-timestamp
(trimmed)
TallyLock release check: blocked, worse.
Blocked (claim_worse): The pass rate fell from 91.7% to 75.0%. That is more than run-to-run noise: with nothing changed, a drop this large shows up at most 1 time in 10,000. 2 of 12 cases passed every baseline run and no candidate run.
Blocked (claim_worse): The cost per finished task rose from 0.000327 to 0.000400 USD. Every run on each side gave the same value, so run-to-run noise does not explain the rise.
Broken cases (2). They passed every baseline run and no candidate run:
- 3*3
- 6*7
Exit code 3: blocked.
```

Any number of cases works at the default 5 runs when the cases are steady. With 3 runs you need at least 11. A set of up to 10 cases with flaky ones can need 7 runs on each side; the message says how many should be enough.

### The line TallyLock adds to the file

This toy gives the same results every time, so all its files are the same. TallyLock refuses a file with the same bytes as an earlier one, because that is how one good run could be counted five times. But here it started the command itself and saw it write the file, so it knows that each is a new run. It writes that down: the committed export is your file with one line in front.

```text
{"run":"2026-12-22T06:22:28.632415Z-59df9ed0469fa189"}
{"case": "2+2", "pass": true, "cost_usd": 0.0003}
```

The line holds the time the command started and a random part, so the hash of the committed export is not the hash of your file. Your file on disk is not changed. The line is not a case and changes no number. If your file names its run already, in a first line like this one or in `run` on its rows, it is committed as it is.

`tallylock import` records a file it did not see being written, so it adds nothing and refuses a copy. Name each run yourself there, with a value that is new every time, such as the start time. The attempt number is not enough: it starts at 1 again at the next commit and in a new record, and the gate blocks a file with the same bytes as the baseline's.

### Scores instead of `pass`

If your lines have `scores` and no `pass`, write a pass rule. `lock new` shows the shape and the score names it found:

```text
$ tallylock lock new --profile cases-jsonl-v1 --cases-from scores.jsonl --name "arith set" --out lock.json
Failed (exit 2). The input was invalid.
Detail: no row has "pass". Say what a pass is: write rule.json with {"conditions": [{"name": "SCORE", "source": "any", "test": ">=", "value": "1"}]} and give --pass-rule rule.json. Scores in this file: "accuracy".
```

For interventions, use `{"matchers": [{"field": "event_name", "equals": "human"}]}` to count the `human` field.

What this cannot show: the file holds what your own script wrote. TallyLock checks that it was committed with its attempt and that the math follows from it, not that the script told the truth. A script that copies an old results file does write a file, so it counts as a new run. `verify` and the gate name the runs that have equal results.

## DeepEval: `deepeval-test-run-v2`

On your computer: the commands below. On GitHub: [the workflow for DeepEval](https://github.com/TriplePassLabs/tallylock-action/blob/v2/EVAL_TOOLS.md#deepeval), which checks every pull request.

First give every test case a `name`. It becomes the name of the case, and everyone who gets the lock, a receipt or the answer can read it. Commit everything that your eval reads, prompts too: TallyLock knows a version by its commit.

A case passes when DeepEval says that it passed. So you write no rule, and your cases can have different metrics. Run your tests once with `deepeval test run`, lock the cases, and record the version you have now:

```sh
deepeval test run test_support.py
tallylock lock new --profile deepeval-test-run-v2 --cases-from .deepeval/.latest_run_full.json --name "my cases" --out lock.json
printf '\n.deepeval/\n.tallylock/\n' >> .gitignore
git add test_support.py lock.json .gitignore
git commit -m "Lock the cases"
tallylock run --repeat 5 --lock lock.json --dataset test_support.py --import deepeval-test-run-v2:.deepeval/.latest_run_full.json -- deepeval test run test_support.py
```

Change your prompt or your model, commit the change, and record the new version with the same line. `score --all` shows the IDs of the two plans for `compare`:

```sh
git commit -am "A new prompt"
tallylock run --repeat 5 --lock lock.json --dataset test_support.py --import deepeval-test-run-v2:.deepeval/.latest_run_full.json -- deepeval test run test_support.py
tallylock score --all
tallylock compare OLD_ID NEW_ID --claims
```

Here the new prompt, "Answer in one short sentence", broke one answer for good:

```text
$ tallylock compare 7fd334fe ee555b3e --claims
Before (the baseline): record 7fd334fe, commit ee918752. Now (the candidate): record ee555b3e, commit 445a1825.
Pass rate: worse. The pass rate fell from 94.3% to 88.6%. 1 of 14 cases passed every baseline run and no candidate run, more than chance explains: with nothing changed, that many show up at most 4 times in 1,000.
Broken case (1). It passed every baseline run and no candidate run:
- refund-after-20-days
Other cases that passed less often (2). The largest moves come first, and one case alone can also move by chance:
- return-parcel-cost: 5 of 5 runs before, 3 of 5 now
- refund-time: 5 of 5 runs before, 4 of 5 now
What this check could see: it would usually notice if 1 of 14 cases that always passed broke. A drop of the pass rate under 14.3 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 5.8 points.
Baseline: 5 runs, 5 completed, 0 failed.
Candidate: 5 runs, 5 completed, 0 failed.
Exit code 3: at least one result is worse or unknown.
```

**What it costs.** 5 runs are five times your model calls, and five times those of the metrics that ask a model.

Good to know:

- **TallyLock 0.3.6 or later.** Everybody who uses this lock or checks a receipt with it needs that, and on GitHub version 2.1.4 or later of the Action. An older version refuses both. Locks with `deepeval-test-run-v1` [go on working](#deepeval-deepeval-test-run-v1).
- **Start the tests with `deepeval test run`.** With `pytest` alone, DeepEval writes no results file for `assert_test`.
- **Exit code 1.** `deepeval test run` ends with it when a test failed. Such a run counts as finished, because only its results count. `tallylock run` passes the 1 on.
- **No `-c`, and no `-r` of DeepEval.** With `-c`, DeepEval takes the scores of equal answers from its cache. Then the judge model is not asked again, and its noise does not show. With `-r`, every case is in the file more than once, and TallyLock refuses such a file. The repeats come from `tallylock run --repeat`.
- **What decides in DeepEval.** A metric that is marked `flaky` never decides, and neither does one without a threshold. When only such metrics ran, for example because the others were skipped, DeepEval's file still says that the case passed. TallyLock counts such a case as an error, which is not a pass. It does the same when a metric that decides gave no score, as in an outage of the judge model.
- **Your checks are not in the lock.** The test cases, the metrics and their thresholds stand in your test file. That is why `run` has `--dataset test_support.py`: when the file differs between two versions, `compare --claims` and `gate` say so.
- **What is compared of your metrics.** Every run also records which metrics ran in each case, with their names and thresholds, wherever you keep them. A receipt shows them. `compare`, `gate` and the check page name a metric that has another threshold now. They also name one that decided in every run of one side, and in half of the runs of the other or fewer: "Correctness only before (12 cases)", or "in 5 of 5 runs before, in 1 of 5 now". Over all cases that have it they name one whose share of the results differs by 20 points or more, and by 5 results or more: "Correctness decided in 80 of 80 results before, in 56 of 80 now". A smaller difference is not named, because the metrics of an agent's tools come and go with the path that it takes. One that is marked `flaky` does not decide.
- **How many metrics fit.** A run holds up to 64 different metrics, with names of up to 200 characters and thresholds of up to 40, and up to 20,000 for all its cases together. 320 cases with 63 metrics each are too many. When yours do not fit, `lock new` says which limit it is, and each answer says that it cannot show whether they changed.
- **On a board.** A [board](PROTOCOL.md#registry-entries-as-receipt-files-spec-part-6) is stricter. It ranks a record only when the same metrics ran in every run, and only against records with the same ones.
- **What is not compared.** An expectation, a classifier and its expected label are not on record. Of a metric, neither what it asks nor the model that judges is. When you make one of these easier, only `--dataset` can show that something changed, and only when it stands in that file.
- **Environment variables.** Their values are not recorded. If one of them chooses the model, put it into the command. Then every value gets a record of its own: `-- env SUPPORT_MODEL=small deepeval test run test_support.py`. `run` names such a variable when it [finds one](QUICKSTART.md#what-comes-from-the-environment). The command is part of every receipt, so never put a secret there.
- **The record** is the folder `.tallylock/`. It holds everything that the runs printed, answers too, so it stays out of git here. To show a result to others, use `tallylock export PLAN_ID --format receipt`.

### A rule of your own

To count one of your metrics instead of DeepEval's verdict, or to ask for more than its threshold, write a rule with its name:

```sh
echo '{"conditions": [{"name": "Contains", "source": "any", "test": ">=", "value": "1"}]}' > rule.json
tallylock lock new --profile deepeval-test-run-v2 --cases-from .deepeval/.latest_run_full.json --name "my cases" --pass-rule rule.json --out lock.json
```

Every case needs this metric then. One without it counts as an error, and `lock new` warns about it. When your rule and DeepEval do not agree about a case, `run`, `score` and `gate` say so: "In 1 case your lock says fail and DeepEval says pass, in every run: refund-2."

### What TallyLock reads

`deepeval test run` writes `.deepeval/.latest_run_full.json`. Set `DEEPEVAL_RESULTS_FOLDER` (or `DisplayConfig(results_folder=...)`) and DeepEval also writes `test_run_<date>.json`. Both work. `.deepeval/.latest_test_run.json` is a wrapper and is refused.

Conversations, cases with pictures, classifiers with an expected label, expectations, and metrics on the parts of a trace count as they do in DeepEval. All of these were tried with files of DeepEval 4.3.7: `tests/fixtures/imports/deepeval/v2/`. [The protocol](PROTOCOL.md#the-profile-deepeval-test-run-v2) has every rule.

The examples below read `tests/fixtures/imports/deepeval/test_run_llm.json`, a recorded test run with 7 cases.

Lock the set. `--cases-from` takes the case IDs from a reference export. `--cases FILE` takes a JSON array of IDs instead. The cost rule and the intervention rule are the two [above](#the-rule-files), and you can leave them out:

```text
$ tallylock lock new --profile deepeval-test-run-v2 --cases-from exports/test_run_llm.json --name "arith regression set" --cost rules/cost.json --interventions rules/interventions.json --out lock.json
(paths shortened)
Wrote the lock to lock.json.
Lock cdf684d4: 7 cases, profile deepeval-test-run-v2.
Full digest: cdf684d467ef8ece4413a06bb63283e79e004ac4a12e516fa451fdaee9f24d5d.
This lock needs TallyLock 0.3.6 or later everywhere, and version 2.1.4 or later of the GitHub Action.
Warning: 1 case ID looks like DeepEval's automatic names (test_case_N), which depend on test order. Set name on each test case or golden so a case keeps its ID.
Next: tallylock run --repeat 5 --lock lock.json --import deepeval-test-run-v2:RESULTS -- YOUR EVAL
```

The warning is real: one test case had no name, so DeepEval called it `test_case_6`. Name every test case so its ID stays the same between runs. `--json` prints the same as JSON.

The lock it writes:

```json
{"cost":{"basis":"lock_declared","currency":"USD","scope":"task"},"format":"tallylock.lock.v1","interventions":{"matchers":[{"equals":"human-approved","field":"tag"},{"equals":"human","field":"metadata","key":"handoff"}]},"options":{},"pass_rule":{"conditions":[{"name":"success","source":"any","test":"==","value":"1"}]},"profile":"deepeval-test-run-v2","set":{"case_count":7,"case_ids":["arith-1","arith-2","arith-3","arith-4","arith-5","arith-6","test_case_6"],"content_sha256":null,"name":"arith regression set","tool_ref":null},"tolerance":{"cost_per_finished_task":"0","intervention_rate":"0","pass_rate":"0"}}
```

Try the export without recording anything. `--check` exits 0 when the import would succeed and 2 when it would fail.

```text
$ tallylock import deepeval-test-run-v2 exports/test_run_llm.json --lock lock.json --check
Check passed: this export would import. Nothing was recorded.
It would record 5 of 7 cases passing (5 pass, 1 fail, 1 error).
Checked against the plan this import would use, including its earlier imports (replays count only there).
Exit code 0: the import would succeed.
tallylock: warning: 1 of 7 results is an error: the eval got no answer or no score there. It counts as failed. Check the key, the service and its limits before you look at the cases. exports/test_run_llm.json has the details.
```

Record it as an attempt:

```text
$ tallylock import deepeval-test-run-v2 exports/test_run_llm.json --lock lock.json --no-tsa --no-anchor
Run 1 of this record finished.
Score: 5/7.
Timestamp: not requested.
Next: tallylock score
tallylock: warning: 1 of 7 results is an error: the eval got no answer or no score there. It counts as failed. Check the key, the service and its limits before you look at the cases. exports/test_run_llm.json has the details.
```

```text
$ tallylock score
Plan 2f8098c9: 1 run, 1 completed, 0 failed.
Best 71.4%. Real pass rate 71.4% (one scored run, no range yet).
These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This plan holds 1 of the 100 attempts that it allows. Runs made outside TallyLock can never be ruled out.
Claim line to paste (values recorded in the export format, not checked as true):
pass rate 0.714 mean (no interval), worst 0.714; 5 of 7 case runs passed, 1 errors, 0 missing; 1 runs, 1 completed, 0 failed; via deepeval-test-run-v2; lock cdf684d4 (7 cases); plan 2f8098c9 (1 of 1 in repo); ledger 398c9faa; tallylock check | cost per finished task at least 0.003000 USD as declared, worst at least 0.003000 USD as declared; total at least 0.015000 USD as declared, 5 finished of 7 case runs, 1 with unknown cost; scope task; 1 runs, 1 completed, 0 failed; via deepeval-test-run-v2; lock cdf684d4 (7 cases); plan 2f8098c9 (1 of 1 in repo); ledger 398c9faa; tallylock check | human intervention rate 0.143 (1 of 7 case runs, 0 of them missing, 1 interventions), worst 0.143; rule e284c803; 1 runs, 1 completed, 0 failed; via deepeval-test-run-v2; lock cdf684d4 (7 cases); plan 2f8098c9 (1 of 1 in repo); ledger 398c9faa; tallylock check
```

What the numbers say. Five of seven cases passed. `arith-2` failed its exact match. `arith-3` is an error: its `Concise` metric raised, so the case is `metric_error`, not a fail. `arith-6` has no `tokenCost`, so its cost is unknown and both cost numbers read `at least`. `arith-4` carries the tag and the metadata, which counts as one intervention, not two. `USD as declared` means the lock, not DeepEval's docs, says the unit is USD.

Write the receipt file and check it. `--with-outputs` puts the export bytes in the file, which `--reimport` needs.

```text
$ tallylock export 2f8098c9 --format receipt --with-outputs
$ tallylock verify 2f8098c9.tallylock.json --reimport
1 run whose parts fit together, but with no checked time.
A file that somebody rewrote from start to end would look the same.
This record has room for 100 runs, and 1 is in this file. Later runs may have been left out.
This file does not show who ran this, what really ran, or how many other tries there were.
The claim in this file matches its run.
1 run, 1 completed, 0 failed.
Pass rate 0.714 mean (no interval), worst 0.714; 5 of 7 case runs passed, 1 errors, 0 missing; 7 cases.
Cost per finished task at least 0.003000 USD as declared, worst at least 0.003000 USD as declared; total at least 0.015000 USD as declared, 5 finished of 7 case runs, 1 with unknown cost; scope task.
Human intervention rate 0.143 (1 of 7 case runs, 0 of them missing, 1 interventions), worst 0.143; rule e284c803.
Label supplied by the file, not checked: 'TallyLock plan 2f8098c9' from 'not stated'. Title and submitter are the words of whoever made the file, and a change in them would not show here.
Plan 2f8098c94532a5e1343a9d41ecfb01c1b5aa1282f96196492980245ac6bc0dd8.
Import: consistent.
These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
Committed in the plan (consistent with this file's hashes; not proof they are true). Set 'arith regression set', 7 cases, lock cdf684d4, deepeval-test-run-v2.
This record is number 1 in the folder that it comes from, and a new folder starts at 1.
Attempt 1: re-derived: matches.
Time (RFC 3161): No RFC 3161 timestamp in this file.
Bitcoin: No OpenTimestamps proof in this file.
Other output files: checked.
Committed in the plan, not proof it is true: tallylock import deepeval-test-run-v2
```

(The export command's own output is left out: it prints the file's absolute path.) `Import: consistent` means the case results agree with the lock and the ledger (checks I1 to I8 in [PROTOCOL.md](PROTOCOL.md#imports-and-claim-types-step-2)). `re-derived: matches` means TallyLock ran the importer again on the export bytes in the file and got the same case results byte for byte. Without `--reimport`, `verify` leaves that line out. The browser page does the same with its own code, for this profile and those of 0.3, when the file holds the export bytes.

Check the claim set in the repository:

```text
$ tallylock check "pass rate 0.714 mean (no interval), worst 0.714; 5 of 7 case runs passed, 1 errors, 0 missing; 1 runs, 1 completed, 0 failed; via deepeval-test-run-v2; lock cdf684d4 (7 cases); plan 2f8098c9 (1 of 1 in repo); ledger 398c9faa; tallylock check | cost per finished task at least 0.003000 USD as declared, worst at least 0.003000 USD as declared; total at least 0.015000 USD as declared, 5 finished of 7 case runs, 1 with unknown cost; scope task; 1 runs, 1 completed, 0 failed; via deepeval-test-run-v2; lock cdf684d4 (7 cases); plan 2f8098c9 (1 of 1 in repo); ledger 398c9faa; tallylock check | human intervention rate 0.143 (1 of 7 case runs, 0 of them missing, 1 interventions), worst 0.143; rule e284c803; 1 runs, 1 completed, 0 failed; via deepeval-test-run-v2; lock cdf684d4 (7 cases); plan 2f8098c9 (1 of 1 in repo); ledger 398c9faa; tallylock check"
Claim checked: every number matches the recorded runs.
```

### The same export twice is refused, and the refusal is recorded

Importing one export again cannot add a run. The attempt is still recorded, as a failed one, so the try stays visible:

```text
$ tallylock import deepeval-test-run-v2 exports/test_run_llm.json --lock lock.json --no-tsa --no-anchor
Import failed: import_duplicate_export. This export has the same bytes as attempt 1. Every attempt needs its own run.
The export was committed as failed attempt 2 of this record, so it still counts.
Timestamp: not requested.
Exit code 3: the import failed.
Next: tallylock score
```

The claim lines now say `2 runs, 1 completed, 1 failed`. The same export pretty-printed or with its keys reordered is refused the same way. For LangSmith, Braintrust, Inspect AI and promptfoo, an export with the same tool-assigned run or experiment ID is refused too.

### Run the eval and import in one step

`tallylock run --lock L --import PROFILE:PATH -- CMD` runs your command, then imports the export it wrote at PATH. This is the stronger form: the command that makes the export is locked in the plan. The attempt is completed exactly when the import succeeds, whatever the command's exit code, because test runners such as pytest exit non-zero when tests fail.

The command must write the file. If PATH did not change during the command, or its modification time is older than the run, the attempt fails with `import_unreadable` and "the command did not write FILE during this run". Otherwise an eval that crashes early would have its last results counted again. An older file moved in place, or copied with its old time (`cp -p`, `rsync -t`), counts as old too. TallyLock cannot tell `touch` or a plain `cp` from a rewrite, so do not put those in the command.

In this example `eval.sh` stands in for your eval: it copies the recorded export to `.deepeval/.latest_run_full.json` and prints `eval done`.

```text
$ tallylock run --lock lock.json --import deepeval-test-run-v2:.deepeval/.latest_run_full.json --no-tsa --no-anchor -- sh eval.sh
eval done
Run 1 of this record finished.
Score: 5/7.
Timestamp: not requested.
Next: tallylock score
tallylock: warning: 1 of 7 results is an error: the eval got no answer or no score there. It counts as failed. Check the key, the service and its limits before you look at the cases. .deepeval/.latest_run_full.json has the details.
```

`tallylock run --lock L --import P:PATH --check -- CMD` checks the export already at PATH against the plan that `run` would use, without running CMD or recording anything.

### Compare a candidate with a baseline

`tallylock compare BASELINE CANDIDATE --claims` takes two receipt files (or two plan IDs in one repository) made under the same lock, apart from tolerance, or under a newer lock that only adds cases. When the locks differ in another way, it names the cases that are new or gone, and says what to record for a comparison. Its first line names the two records with their commits, and a warning follows when git shows that the second one is the older version. Then it says, for each claim type, `worse`, `unclear`, `not_worse`, `unknown` or `not_comparable`. It uses the baseline's tolerance. A claim is `worse` only when run-to-run noise does not explain the difference; [METHODS.md](METHODS.md#when-is-a-new-result-worse) says how. It exits 3 when a claim is worse, unknown or not comparable, else 0. Record at least 3 runs of each version, better 5: with fewer, every claim is `unknown`.

Here the two files come from the test vectors (`tests/vectors/compare-noise/worse/`), renamed. Each holds 5 runs of 30 cases:

```text
$ tallylock compare v1.4.0.tallylock.json v1.5.0.tallylock.json --claims --human
Before (the baseline): record 374375e3, commit b0b0b0b0. Now (the candidate): record d291afba, commit c0c0c0c0.
Pass rate: worse. The pass rate fell from 90.7% to 67.3%. That is more than run-to-run noise: with nothing changed, a drop this large shows up at most 1 time in 10,000. 10 of 30 cases passed less often than before. 4 of them passed every baseline run and no candidate run.
Cost per finished task: worse. The cost per finished task rose from 0.001103 to 0.001485 USD. That is more than run-to-run noise: with nothing changed, a rise this large shows up about 7 times in 10,000.
Human intervention rate: not worse. 0.0% before, 0.0% after.
Broken cases (4). They passed every baseline run and no candidate run:
- case-001
- case-002
- case-003
- case-004
Other cases that passed less often (6). The largest moves come first, and one case alone can also move by chance:
- case-005: 5 of 5 runs before, 2 of 5 now
- case-007: 5 of 5 runs before, 2 of 5 now
- case-009: 5 of 5 runs before, 2 of 5 now
- case-006: 5 of 5 runs before, 3 of 5 now
- case-008: 5 of 5 runs before, 3 of 5 now
- case-010: 5 of 5 runs before, 3 of 5 now
What this check could see: it would usually notice if 1 of 30 cases that always passed broke, or if 1 of 30 cases that never needed a human now always needed one, and a rise of the cost per finished task under 0.000239 USD would look like noise. A drop of the pass rate under 10.0 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 4.5 points. A rise of the human intervention rate under 6.0 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 1.5 points.
Baseline: 5 runs, 5 completed, 0 failed.
Candidate: 5 runs, 5 completed, 0 failed.
Exit code 3: at least one result is worse or unknown.
```

A cost is `unknown` when the baseline's cost is a lower bound, because some case had no recorded cost. `--rule exact` gives the 0.2 rule, where any drop of the headline or of the worst run is `worse`, and its `tallylock.claim-compare.v1` output.

### Gate a release on the comparison

`tallylock gate CANDIDATE --baseline BASELINE` puts this comparison in front of a release: a worse claim blocks, and so by default do an unknown claim, too few runs, a lock change, a wider tolerance, a dirty tree and a missing timestamp. An unclear claim warns. It reads files only. See [Gate a release](RELEASE_CHECK.md) for the GitHub workflow, and [the release gate](PROTOCOL.md#release-gate-step-3) and [the noise rule](PROTOCOL.md#the-noise-rule-03) in the protocol for every step and reason code.

## DeepEval: `deepeval-test-run-v1`

The profile for DeepEval until TallyLock 0.3.5. It reads the same file, needs a pass rule with the names of your metrics, and does not record their thresholds. A lock with it goes on working as before, and so do its receipts. Take the commands of the [section above](#deepeval-deepeval-test-run-v2) with `deepeval-test-run-v1` in them.

For a new lock take `deepeval-test-run-v2`. Results under two different locks are not compared, so record the version from before once more under the new lock: [how to do that](QUICKSTART.md#when-your-cases-change).

## Phoenix: `phoenix-experiment-v1`

On your computer: the commands below. On GitHub: [the workflow for other tools](https://github.com/TriplePassLabs/tallylock-action/blob/v2/EVAL_TOOLS.md#other-tools).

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
Run 1 of this record finished.
Score: 5/8.
Timestamp: not requested.
Next: tallylock score
$ tallylock score
(trimmed to the claim set)
pass rate 0.625 mean (no interval), worst 0.625; 5 of 8 case runs passed, 2 errors, 0 missing; 1 runs, 1 completed, 0 failed; via phoenix-experiment-v1; lock 625238e6 (8 cases); plan 4d70f87f (1 of 1 in repo); ledger ec883008; tallylock check | cost per finished task at least 0.001760 USD, worst at least 0.001760 USD; total at least 0.008800 USD, 5 finished of 8 case runs, 1 with unknown cost; scope task; 1 runs, 1 completed, 0 failed; via phoenix-experiment-v1; lock 625238e6 (8 cases); plan 4d70f87f (1 of 1 in repo); ledger ec883008; tallylock check | human intervention rate 0.250 (2 of 8 case runs, 0 of them missing, 3 interventions), worst 0.250; rule 86d0d408; 1 runs, 1 completed, 0 failed; via phoenix-experiment-v1; lock 625238e6 (8 cases); plan 4d70f87f (1 of 1 in repo); ledger ec883008; tallylock check
```

The two errors are a task that raised (`task_error`) and a scorer that raised (`metric_error`). Annotations with `annotator_kind` `HUMAN` count as human; `LLM`, `CODE`, `DECISION` and `AGENT` count as automated.

## OpenTelemetry: `otlp-json-v1`

On your computer: the commands below. On GitHub: [the workflow for other tools](https://github.com/TriplePassLabs/tallylock-action/blob/v2/EVAL_TOOLS.md#other-tools).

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
Run 1 of this record finished.
Score: 4/7.
Timestamp: not requested.
Next: tallylock score
$ tallylock score
(trimmed to the claim set)
pass rate 0.571 mean (no interval), worst 0.571; 4 of 7 case runs passed, 2 errors, 0 missing; 1 runs, 1 completed, 0 failed; via otlp-json-v1; lock 9ba97c8e (7 cases); plan d9b6d218 (1 of 1 in repo); ledger ea3ee845; tallylock check | cost per finished task at least 0.002200 USD as declared, worst at least 0.002200 USD as declared; total at least 0.008800 USD as declared, 4 finished of 7 case runs, 2 with unknown cost; scope task; 1 runs, 1 completed, 0 failed; via otlp-json-v1; lock 9ba97c8e (7 cases); plan d9b6d218 (1 of 1 in repo); ledger ea3ee845; tallylock check | human intervention rate 0.286 (2 of 7 case runs, 0 of them missing, 3 interventions), worst 0.286; rule 86d0d408; 1 runs, 1 completed, 0 failed; via otlp-json-v1; lock 9ba97c8e (7 cases); plan d9b6d218 (1 of 1 in repo); ledger ea3ee845; tallylock check
```

A root span with status code 2 is a task error. A trace with no span carrying the cost attribute has unknown cost. OTLP only allows `source: any`: it has no standard marker for a human score. When a logs file is given, evaluation results come only from it, never also from span events, so no result counts twice.

## Inspect AI: `inspect-log-v1`

On your computer: the commands below. On GitHub: [the workflow for Inspect AI](https://github.com/TriplePassLabs/tallylock-action/blob/v2/EVAL_TOOLS.md#inspect-ai), which checks every pull request.

First give every sample an `id`. It becomes the name of the case, and everyone who gets the lock, a receipt or the answer can read it. Commit everything that your eval reads, prompts too: TallyLock knows a version by its commit.

Inspect gives each log a new name, so put the eval into a script that leaves one log at a fixed path. `eval.sh`, with your task and your model:

```sh
rm -rf inspect-logs
inspect eval support.py --model YOUR_MODEL --log-format json --log-dir inspect-logs --no-fail-on-error
mv inspect-logs/*.json inspect.json
```

A rule says which score is a pass, here a right answer of the scorer `includes`. Run your eval once, lock its cases, and record the version you have now:

```sh
echo '{"conditions": [{"name": "includes", "source": "any", "test": ">=", "value": "1"}]}' > rule.json
sh eval.sh
tallylock lock new --profile inspect-log-v1 --cases-from inspect.json --name "my cases" --pass-rule rule.json --out lock.json
printf '\ninspect.json\ninspect-logs/\n.tallylock/\n' >> .gitignore
git add support.py eval.sh rule.json lock.json .gitignore
git commit -m "Lock the cases"
tallylock run --repeat 5 --lock lock.json --dataset support.py --import inspect-log-v1:inspect.json -- sh eval.sh
```

Change your prompt or your model, commit the change, and record the new version with the same line. `score --all` shows the IDs of the two plans for `compare`:

```sh
git commit -am "A new prompt"
tallylock run --repeat 5 --lock lock.json --dataset support.py --import inspect-log-v1:inspect.json -- sh eval.sh
tallylock score --all
tallylock compare OLD_ID NEW_ID --claims
```

The answer looks like the one [above](#deepeval-deepeval-test-run-v2), with the IDs of your samples as the names of the cases.

**What it costs.** 5 runs are five times your model calls. With 14 samples that is 70 calls for each version, and more with a grader model. 5 runs of each version are made for cases that break outright; [a small drop over many cases needs more](https://github.com/TriplePassLabs/tallylock/blob/main/docs/METHODS.md#how-many-runs-do-i-need).

Good to know:

- **Your checks are not in the lock.** The samples and the scorer stand in your task file. That is why `run` has `--dataset support.py`: when the file differs between two versions, `compare --claims` and `gate` say so. Keep your prompt in a file of its own, or every new prompt is a change of that file too.
- **Failed samples.** `--no-fail-on-error` keeps the run going when one sample fails, so the other samples still get their scores.
- **A task in a subfolder.** Stay in the top folder of your repository, because the command starts there wherever you stand. So write the paths in `eval.sh` from there. The paths in `--lock`, `--import` and `--dataset` count from where you stand.
- **The record** is the folder `.tallylock/`. It holds everything that the runs printed, answers too, so it stays out of git here. To show a result to others, use `tallylock export PLAN_ID --format receipt`.
- **The model cache.** Turn Inspect's cache off for runs you count. `inspect eval-retry` reuses finished samples of the earlier log, and TallyLock does not see that.
- A sample without an `id` gets a number from its place in the dataset, and `lock new` warns about it.
- A score that a person changed with Inspect's score editing counts as human. A sample marked as not valid is an error. Scoring or editing a log again keeps its run ID, so it is refused as a copy of the first import.
- `tallylock adapters import inspect` is the older reader. It needs no lock and labels its records "declared".

### What TallyLock reads

Recorded fixture: `tests/fixtures/imports/inspect/`, from Inspect AI 0.3.298 with its mock model. The one input file is a JSON log. Inspect writes `.eval` archives unless you say otherwise, so pass `--log-format json`, or convert a log you already have:

```text
$ tallylock import inspect-log-v1 exports/log.eval --lock lock.json --check
Check failed: import_malformed_json. Not strict JSON: invalid JSON. This is a .eval file. Convert it: inspect log convert --to json --output-dir converted LOG.eval (or run the eval with --log-format json).
Nothing was recorded. A real import of this export would be committed as a failed attempt.
Exit code 2: the import would fail.
```

One attempt is one epoch. A log with more is refused with the command to use instead: `inspect eval TASK --epochs 1 --log-format json`, run once for each attempt (`tallylock run --repeat N`).

Rules: `exact` at least 1. Under a score condition Inspect's `C`, `I`, `P` and `N` count as 1, 0, 0.5 and 0, as in Inspect itself. A label condition compares the letter or text as it stands. When a scorer returns several values, name one as `scorer/key`, such as `rubric/tone`.

A cost rule and an intervention rule are optional. Inspect puts the grader model's calls and the task's calls in one total, so the cost scope must be `task_and_eval`. The intervention rule here counts an `info` event that the task writes with the source `human-handoff`.

```json
{"conditions": [{"name": "exact", "source": "any", "test": ">=", "value": "1"}]}
{"currency": "USD", "basis": "tool_docs", "scope": "task_and_eval"}
{"matchers": [{"field": "attribute", "key": "source", "equals": "human-handoff"}]}
```

```text
$ tallylock lock new --profile inspect-log-v1 --cases-from exports/run-1.json --name "arith set" --pass-rule rules/pass-rule.json --cost rules/cost.json --interventions rules/interventions.json --out lock.json
(paths shortened)
Wrote the lock to lock.json.
Lock 8fa6eb70: 8 cases, profile inspect-log-v1.
Full digest: 8fa6eb70dc3c688dc700cfbdcb503d6de8094e4b88ce1f29b39700eb8919d952.
Next: tallylock run --repeat 5 --lock lock.json --import inspect-log-v1:RESULTS -- YOUR EVAL
$ tallylock import inspect-log-v1 exports/run-1.json --lock lock.json --no-tsa --no-anchor
Run 1 of this record finished.
Score: 4/8.
Timestamp: not requested.
Next: tallylock score
$ tallylock score
(trimmed to the claim set)
pass rate 0.500 mean (no interval), worst 0.500; 4 of 8 case runs passed, 2 errors, 0 missing; 1 runs, 1 completed, 0 failed; via inspect-log-v1; lock 8fa6eb70 (8 cases); plan a80bacf5 (1 of 1 in repo); ledger 7817cd30; tallylock check | cost per finished task at least 0.000004 USD, worst at least 0.000004 USD; total at least 0.000019 USD, 4 finished of 8 case runs, 1 with unknown cost; scope task and eval; 1 runs, 1 completed, 0 failed; via inspect-log-v1; lock 8fa6eb70 (8 cases); plan a80bacf5 (1 of 1 in repo); ledger 7817cd30; tallylock check | human intervention rate 0.125 (1 of 8 case runs, 0 of them missing, 1 interventions), worst 0.125; rule 155dc208; 1 runs, 1 completed, 0 failed; via inspect-log-v1; lock 8fa6eb70 (8 cases); plan a80bacf5 (1 of 1 in repo); ledger 7817cd30; tallylock check
```

The two errors are a solver that raised and a scorer that raised. Inspect records both as the sample's `error`, so both are `task_error`. `arith-6` called a model with no price, so its cost is unknown. Inspect knows a cost only for models it has a price for.

## promptfoo: `promptfoo-results-v1`

On your computer: the commands below. On GitHub: [the workflow for promptfoo](https://github.com/TriplePassLabs/tallylock-action/blob/v2/EVAL_TOOLS.md#promptfoo), which checks every pull request.

First give each test in `promptfooconfig.yaml` a short `description`. It becomes the name of the case, and everyone who gets the lock, a receipt or the answer can read it. Commit everything that your eval reads, prompts too: TallyLock knows a version by its commit.

Then run your eval once, lock its cases, and record the version you have now:

```sh
promptfoo eval --no-cache -o results.json
tallylock lock new --profile promptfoo-results-v1 --cases-from results.json --name "my cases" --out lock.json
printf '\nresults.json\n.tallylock/\n' >> .gitignore
git add promptfooconfig.yaml lock.json .gitignore
git commit -m "Lock the cases"
tallylock run --repeat 5 --lock lock.json --dataset promptfooconfig.yaml --import promptfoo-results-v1:results.json -- promptfoo eval --no-cache -o results.json
```

Change your prompt or your model, commit the change, and record the new version with the same line. `score --all` shows the IDs of the two plans for `compare`:

```sh
git commit -am "A new prompt"
tallylock run --repeat 5 --lock lock.json --dataset promptfooconfig.yaml --import promptfoo-results-v1:results.json -- promptfoo eval --no-cache -o results.json
tallylock score --all
tallylock compare OLD_ID NEW_ID --claims
```

Here the new prompt, "Answer in one short sentence", broke one answer for good:

```text
$ tallylock score --all
2 records, the one that ran last first:
4d3cceae  2026-12-22 06:31  5 runs  pass rate 87.1% ± 7.5 points  commit 1f15da95  "A new prompt"
350248d3  2026-12-22 06:29  5 runs  pass rate 92.9% ± 6.3 points  commit da6d965b  "Lock the cases"
All have the same command: promptfoo eval --no-cache -o results.json
To compare two of them, the older one first: tallylock compare 350248d3 4d3cceae --claims
$ tallylock compare 350248d3 4d3cceae --claims
Before (the baseline): record 350248d3, commit da6d965b. Now (the candidate): record 4d3cceae, commit 1f15da95.
Pass rate: worse. The pass rate fell from 92.9% to 87.1%. 1 of 14 cases passed every baseline run and no candidate run, more than chance explains: with nothing changed, that many show up at most 8 times in 1,000.
Broken case (1). It passed every baseline run and no candidate run:
- refund-after-20-days
Other case that passed less often (1). One case alone can also move by chance:
- refund-time: 5 of 5 runs before, 3 of 5 now
What this check could see: it would usually notice if 1 of 14 cases that always passed broke. A drop of the pass rate under 14.3 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 5.8 points.
Baseline: 5 runs, 5 completed, 0 failed.
Candidate: 5 runs, 5 completed, 0 failed.
Exit code 3: at least one result is worse or unknown.
```

**What it costs.** 5 runs are five times your model calls. With 14 tests that is 70 calls for each version. 5 runs of each version are made for cases that break outright; [a small drop over many cases needs more](https://github.com/TriplePassLabs/tallylock/blob/main/docs/METHODS.md#how-many-runs-do-i-need).

Good to know:

- **Exit code 100.** promptfoo ends with it when not every test passed. Such a run counts as finished, because only its results count. `tallylock run` passes the 100 on. With `PROMPTFOO_FAILED_TEST_EXIT_CODE=0` in front of `tallylock` it ends with 0.
- **Your checks are not in the lock.** The `assert` lines stand in `promptfooconfig.yaml`. That is why `run` has `--dataset promptfooconfig.yaml`: when the file differs between two versions, `compare --claims` and `gate` say so. Keep your prompts in files of their own, such as `file://prompts/support.txt`. Otherwise every new prompt is a change of that file too.
- **Two providers or two prompts in one config.** Record each alone, with the same lock: put `--filter-providers small` at the end of each command that runs promptfoo, and record a second plan with `--filter-providers large`. `--filter-prompts` does the same for prompts. Without a filter, each test counts once for each provider and prompt, as a case of its own.
- **A config in a subfolder.** Stay in the top folder of your repository, because the command starts there wherever you stand, and name the file: `promptfoo eval -c support/promptfooconfig.yaml --no-cache -o results.json`, and `--dataset support/promptfooconfig.yaml`. The paths in `--lock`, `--import` and `--dataset` count from where you stand.
- **No cache, and no `--repeat` of promptfoo.** promptfoo keeps answers on disk for 14 days. A file with such answers is refused, because it holds no new run. One attempt runs each test once; the repeats come from `tallylock run --repeat`.
- **The record** is the folder `.tallylock/`. It holds everything that the runs printed, answers too, so it stays out of git here. To show a result to others, use `tallylock export PLAN_ID --format receipt`.

### What TallyLock reads

Recorded fixture: `tests/fixtures/imports/promptfoo/`, from promptfoo 0.128.0 with local file providers. The one input file is the JSON that `promptfoo eval -o results.json` writes.

No pass rule is needed: the default is promptfoo's own `success`. To use one named metric instead, write a pass rule with its name.

A cost rule and an intervention rule are optional. Cost is what the provider reported; promptfoo documents it in USD. The intervention rule here matches metadata that the provider returned.

```json
{"currency": "USD", "basis": "tool_docs", "scope": "task"}
{"matchers": [{"field": "metadata", "key": "handoff", "equals": "human"}]}
```

```text
$ tallylock lock new --profile promptfoo-results-v1 --cases-from exports/results.json --name "arith set" --cost rules/cost.json --interventions rules/interventions.json --out lock.json
(paths shortened)
Wrote the lock to lock.json.
Lock 87b2096d: 8 cases, profile promptfoo-results-v1.
Full digest: 87b2096d46aad0f643592c19d715f55eae8efc9f5e7898f49b4f24d74adf339c.
Next: tallylock run --repeat 5 --lock lock.json --import promptfoo-results-v1:RESULTS -- YOUR EVAL
$ tallylock import promptfoo-results-v1 exports/results.json --lock lock.json --no-tsa --no-anchor
Run 1 of this record finished.
Score: 5/8.
Timestamp: not requested.
Next: tallylock score
$ tallylock score
(trimmed to the claim set)
pass rate 0.625 mean (no interval), worst 0.625; 5 of 8 case runs passed, 2 errors, 0 missing; 1 runs, 1 completed, 0 failed; via promptfoo-results-v1; lock 87b2096d (8 cases); plan f39aefe2 (1 of 1 in repo); ledger 1432f9ad; tallylock check | cost per finished task at least 0.000360 USD, worst at least 0.000360 USD; total at least 0.001800 USD, 5 finished of 8 case runs, 2 with unknown cost; scope task; 1 runs, 1 completed, 0 failed; via promptfoo-results-v1; lock 87b2096d (8 cases); plan f39aefe2 (1 of 1 in repo); ledger 1432f9ad; tallylock check | human intervention rate 0.125 (1 of 8 case runs, 0 of them missing, 1 interventions), worst 0.125; rule b2084149; 1 runs, 1 completed, 0 failed; via promptfoo-results-v1; lock 87b2096d (8 cases); plan f39aefe2 (1 of 1 in repo); ledger 1432f9ad; tallylock check
```

The two errors are a provider that failed (`task_error`) and a grading model whose answer was not a verdict (`metric_error`). promptfoo itself reports the second as a failed test. A JavaScript or Python assertion that throws is only a failed assertion in promptfoo's file, so it counts as a fail.

A second run with the cache on would repeat the first run's answers and hide the noise, so a file with cached answers is refused:

```text
$ tallylock import promptfoo-results-v1 exports/cached.json --lock lock.json --check
Check failed: import_bad_value. 2 of 2 answers came from promptfoo's cache, not from this run. Run again with: promptfoo eval --no-cache -o results.json
Nothing was recorded. A real import of this export would be committed as a failed attempt.
Exit code 2: the import would fail.
```

promptfoo gives a test no ID, so TallyLock builds one from what stays the same when you add or reorder tests:

- One provider and one prompt: the test's `description`, or its variables when it has none, such as `{"question":"2+2"}`.
- More than one provider or prompt: a list of the test, the provider and the prompt, such as `[{"question":"2+2"},"table-a","polite"]`. A part of which the file holds only one is `null`.
- Longer than 128 bytes: a short digest that starts with `sha256-`.

So give each test a short `description`, and each provider and prompt a `label`. Without a label, promptfoo puts the text of a prompt into its label, and so into the name of the case. Going from one prompt to two in one file changes the names of all cases, and needs a new lock.

A result that a person marked by hand in promptfoo's web viewer counts as human. Exporting the same eval again keeps its ID, so it is refused as a copy of the first import.

## LangSmith: `langsmith-runs-v1` (provisional)

On your computer: the commands below. On GitHub: [the workflow for other tools](https://github.com/TriplePassLabs/tallylock-action/blob/v2/EVAL_TOOLS.md#other-tools).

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
Run 1 of this record finished.
Score: 3/5.
Timestamp: not requested.
Next: tallylock score
$ tallylock score
(trimmed to the claim set)
pass rate 0.600 mean (no interval), worst 0.600; 3 of 5 case runs passed, 1 errors, 0 missing; 1 runs, 1 completed, 0 failed; via langsmith-runs-v1; lock 3ac402a4 (5 cases); plan 880e0fe1 (1 of 1 in repo); ledger 75cc6a7c; tallylock check | cost per finished task at least 0.001900 USD, worst at least 0.001900 USD; total at least 0.005700 USD, 3 finished of 5 case runs, 1 with unknown cost; scope task; 1 runs, 1 completed, 0 failed; via langsmith-runs-v1; lock 3ac402a4 (5 cases); plan 880e0fe1 (1 of 1 in repo); ledger 75cc6a7c; tallylock check | human intervention rate 0.400 (2 of 5 case runs, 0 of them missing, 2 interventions), worst 0.400; rule b914d139; 1 runs, 1 completed, 0 failed; via langsmith-runs-v1; lock 3ac402a4 (5 cases); plan 880e0fe1 (1 of 1 in repo); ledger 75cc6a7c; tallylock check
```

Feedback from `feedback_source.type` `app` is taken as human. LangSmith's docs do not say so; it is read from the API's list of source types. `task_and_eval` cost is not supported: evaluator runs live in other traces.

## Braintrust: `braintrust-events-v1` (provisional)

On your computer: the commands below. On GitHub: [the workflow for other tools](https://github.com/TriplePassLabs/tallylock-action/blob/v2/EVAL_TOOLS.md#other-tools).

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
Run 1 of this record finished.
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
pass rate 0.714 mean (no interval), worst 0.714; 5 of 7 case runs passed, 1 errors, 0 missing; 1 runs, 1 completed, 0 failed; via deepeval-test-run-v2; lock cdf684d4 (7 cases); plan 2f8098c9 (1 of 1 in repo); ledger 398c9faa; tallylock check
cost per finished task at least 0.003000 USD as declared, worst at least 0.003000 USD as declared; total at least 0.015000 USD as declared, 5 finished of 7 case runs, 1 with unknown cost; scope task; 1 runs, 1 completed, 0 failed; via deepeval-test-run-v2; lock cdf684d4 (7 cases); plan 2f8098c9 (1 of 1 in repo); ledger 398c9faa; tallylock check
human intervention rate 0.143 (1 of 7 case runs, 0 of them missing, 1 interventions), worst 0.143; rule e284c803; 1 runs, 1 completed, 0 failed; via deepeval-test-run-v2; lock cdf684d4 (7 cases); plan 2f8098c9 (1 of 1 in repo); ledger 398c9faa; tallylock check
```

- Pass rate: the mean over completed runs of passed cases divided by locked cases, its 95% interval once there are two or more completed runs, and the worst run. Errors and missing cases count as not passed.
- Cost per finished task: the total cost of every case run (failed and errored ones too) divided by the number of passed case runs. `at least` means some cost was unknown, so the number is a lower bound. `worst` is the costliest run; `unbounded` means a run finished nothing.
- Human intervention rate: the share of case runs with at least one matched intervention, plus missing case runs. `rule` is a short hash of the locked matchers.
- `via` names the export format. `lock` is the first 8 hex of the lock's hash. Failed attempts count in `runs` and `failed`, never in a value.

Paste the whole set into `tallylock check` to recheck it in the repository, or export a receipt file and run `tallylock verify FILE` or use the browser page.

Files with pass rate, cost or intervention claims need TallyLock 0.2.0b1 or later, or the current page. Older versions show the claim as not a TallyLock claim line.
