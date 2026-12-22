# TallyLock

**Lock the plan. Tally every run. See the real score.**

When someone shares an AI evaluation result, readers ask three things. How many tries did it take? Is the difference just noise? Is it comparable to the other numbers? TallyLock records every attempt, including failures, and answers all three in one claim line that anyone can recheck:

```text
0.742 best of 14 runs; adjusted 0.712 ± 0.011 (95% CI, 12 completed, 2 failed); plan 3f2a9c1d (1 of 3 in repo); ledger 9b1e04aa; tallylock check
```

Free and open source (Apache-2.0). Built by [TriplePass Labs](https://triplepasslabs.com/tallylock/). Created and maintained by [Christopher Ayers](https://github.com/BrianBoitano).

[Product page](https://triplepasslabs.com/tallylock/) · [PyPI](https://pypi.org/project/tallylock/) · [Releases](https://github.com/TriplePassLabs/tallylock/releases) · [GitHub organization](https://github.com/TriplePassLabs)

## Install

```sh
pipx install tallylock        # or: uv tool install tallylock
tallylock --version
```

Version `0.2.0` is the stable 0.2 release for Linux with Python 3.11 through 3.14, published with trusted publishing and signed provenance. On Windows, use WSL or a Linux container: commands that write files need Linux, and `tallylock doctor` says so. For offline installs from a reviewed wheel or source checkout, see the [quickstart](docs/QUICKSTART.md). On Ubuntu or Debian, a plain venv needs the matching venv package, for example `python3.12-venv`.

## Record every run

Run it inside a git repository. Your eval prints a line such as `tallylock: score=0.74` so TallyLock can read the score.

```sh
tallylock run --repeat 5 -- python eval.py --seed {seed}   # records every attempt, failures included
tallylock score                                            # best score, real score with its 95% interval, claim line
tallylock check "<claim line>"                             # anyone recomputes it from the ledger
```

The first run locks the plan: the commit, the command and the config files. Changing any of them starts a new plan, and the old one stays visible. The ledger lives in `.tallylock/`. Commit it when you want others to check your claim. `run` exits with your command's own exit code, so a failing eval still fails your CI.

Each ledger update gets an instant RFC 3161 timestamp from two public services and a Bitcoin timestamp through OpenTimestamps a few hours later. `tallylock refresh` finishes pending proofs. See [the quickstart](docs/QUICKSTART.md#record-every-run-and-get-the-real-score) and [the method](docs/METHODS.md).

## More commands

- `tallylock compare A B` says whether two results used the same dataset, harness, prompt and decoding settings, and whether the gap is just noise. It never ranks across a mismatch.
- `tallylock verify RECEIPT --online` and `tallylock check --online` check Bitcoin timestamps without running a node. The block and the blocks after it are checked against Bitcoin's real difficulty, and two public services must agree.
- `tallylock export`, `registry` and `board` publish a static Receipts Board where every entry is rechecked.
- `tallylock adapters import` reads Inspect AI logs and proofbundle files. `tallylock export --format intoto` writes statements cosign can sign.
- `tallylock capabilities --json` and `tallylock agent-guide` let AI assistants drive the CLI safely.

- `tallylock lock new`, `tallylock import` and `tallylock run --import` record exports from Phoenix, LangSmith, Braintrust, DeepEval and OpenTelemetry (arrives in 0.2.0b1). See below.
- `tallylock gate` and `tallylock merge-ledger` check a release against the previous one in CI (arrives in 0.2.0b2). See [Gate a release](#gate-a-release).
- `tallylock label sign` and `tallylock label verify` sign a receipt file with a keyless Sigstore signature and check it offline (arrives in 0.2.0b3, with `tallylock[sign]`). See [Sign a receipt](#sign-a-receipt).

Output is plain language on a terminal and one JSON object per line when piped. Force either with `--human` or `--json`. Exit codes: 0 success, 2 invalid input, 3 insufficient evidence, 4 unsupported evidence, 5 operational failure, 130 interrupted. See [how it compares](docs/COMPARISON.md) to other tools and the [receipt request](docs/RECEIPT_REQUEST.md) paragraph for reviewers.

## Import results from your eval tool

Imports arrive in 0.2.0b1. If your evals already run in Phoenix, LangSmith, Braintrust, DeepEval or an OpenTelemetry tracer, TallyLock can record their exports instead of a score line. You lock the regression set first. Then each run's export becomes one attempt, and `tallylock score` prints three claim lines: pass rate, cost per finished task and human intervention rate.

What it checks: TallyLock checks that each export was committed with its attempt and that the claim math is right. It does not check that the tool's numbers are true. Every case in the locked set counts: a case missing from an export counts as not passed, unknown cost and needing a human.

### Step 1: lock the set, before the first run

Write three small JSON files. The pass rule says what a pass is (all conditions must hold; write numbers as strings):

```json
{"conditions": [{"name": "Exact Match", "source": "any", "test": ">=", "value": "1"}, {"name": "Concise", "source": "any", "test": ">=", "value": "0.5"}]}
```

The cost rule says where cost comes from. `lock_declared` means you, not the tool's docs, say the unit is USD:

```json
{"currency": "USD", "basis": "lock_declared", "scope": "task"}
```

The intervention rule says which trace items mean a human stepped in during the task:

```json
{"matchers": [{"field": "tag", "equals": "human-approved"}, {"field": "metadata", "key": "handoff", "equals": "human"}]}
```

Then lock them. `--cases-from` takes the case IDs from a reference export; `--cases FILE` takes a JSON array of IDs instead. The lock becomes part of the plan, so changing it starts a new plan and the old one stays visible.

```sh
tallylock lock new --profile deepeval-test-run-v1 --cases-from exports/test_run_llm.json --name "arith regression set" --pass-rule rules/pass-rule.json --cost rules/cost.json --interventions rules/interventions.json --out lock.json
```

### Step 2: record each export

`tallylock import PROFILE PATH --lock lock.json` records an export you already have. `tallylock run --lock lock.json --import PROFILE:PATH -- CMD` runs your eval command and then records the export it wrote, which also locks the command in the plan. Add `--check` to either to test an export without recording it.

This worked example uses the DeepEval 4.3.7 export recorded in `tests/fixtures/imports/deepeval/`. It passes `--no-tsa --no-anchor` so it makes no network requests; leave them off to get timestamps.

```text
$ tallylock import deepeval-test-run-v1 exports/test_run_llm.json --lock lock.json --no-tsa --no-anchor
Run 1 finished. Recorded as attempt 1 of this plan.
Score: 5/7.
Timestamp: not requested.
Next: tallylock score
```

### Step 3: score, export and verify

```text
$ tallylock score
(trimmed: the classic score lines come first)
These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds 1 of the 100 attempts this plan allows. It cannot rule out later attempts left out of the file.
Import claims to paste (values recorded in the export format, not checked as true):
pass rate 0.714 mean (no interval), worst 0.714; 5 of 7 case runs passed, 1 errors, 0 missing; 1 runs, 1 completed, 0 failed; via deepeval-test-run-v1; lock 9c38f5b6 (7 cases); plan a61efe8c (1 of 1 in repo); ledger f5b8928a; tallylock check | cost per finished task at least 0.003000 USD as declared, worst at least 0.003000 USD as declared; total at least 0.015000 USD as declared, 5 finished of 7 case runs, 1 with unknown cost; scope task; 1 runs, 1 completed, 0 failed; via deepeval-test-run-v1; lock 9c38f5b6 (7 cases); plan a61efe8c (1 of 1 in repo); ledger f5b8928a; tallylock check | human intervention rate 0.143 (1 of 7 case runs, 0 of them missing, 1 interventions), worst 0.143; rule e284c803; 1 runs, 1 completed, 0 failed; via deepeval-test-run-v1; lock 9c38f5b6 (7 cases); plan a61efe8c (1 of 1 in repo); ledger f5b8928a; tallylock check
```

The claim set is three lines joined by ` | `. One per line:

```text
pass rate 0.714 mean (no interval), worst 0.714; 5 of 7 case runs passed, 1 errors, 0 missing; 1 runs, 1 completed, 0 failed; via deepeval-test-run-v1; lock 9c38f5b6 (7 cases); plan a61efe8c (1 of 1 in repo); ledger f5b8928a; tallylock check
cost per finished task at least 0.003000 USD as declared, worst at least 0.003000 USD as declared; total at least 0.015000 USD as declared, 5 finished of 7 case runs, 1 with unknown cost; scope task; 1 runs, 1 completed, 0 failed; via deepeval-test-run-v1; lock 9c38f5b6 (7 cases); plan a61efe8c (1 of 1 in repo); ledger f5b8928a; tallylock check
human intervention rate 0.143 (1 of 7 case runs, 0 of them missing, 1 interventions), worst 0.143; rule e284c803; 1 runs, 1 completed, 0 failed; via deepeval-test-run-v1; lock 9c38f5b6 (7 cases); plan a61efe8c (1 of 1 in repo); ledger f5b8928a; tallylock check
```

Five of seven cases passed; one is an error because a scorer raised. One case had no cost, so the cost numbers are lower bounds (`at least`). One case recorded a human handoff. `via` names the export format and `lock` the first 8 hex of the lock's hash. With two or more completed runs, the pass rate also gets a 95% interval.

Write the receipt file and check it. `--with-outputs` puts the export in the file, so `--reimport` can rerun the importer on it:

```text
$ tallylock export a61efe8c --format receipt --with-outputs
$ tallylock verify a61efe8c.tallylock.json --reimport
(trimmed to the import lines)
Import: consistent.
These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
Committed in the plan (consistent with this file's hashes; not proof they are true). Set 'arith regression set', 7 cases, lock 9c38f5b6, deepeval-test-run-v1.
Claim: receipt fields match.
Number of plans in the repository: not checkable from one file.
Attempt 1: re-derived: matches.
```

`tallylock check "<claim set>"` rechecks every line in the repository, and `tallylock compare BASELINE CANDIDATE --claims` says whether each claim got worse.

### The other tools

Each tool has a full worked example, with its rule files and real output, in [docs/IMPORTS.md](docs/IMPORTS.md).

| Tool | Profile | Command on the recorded fixture | Result |
|---|---|---|---|
| Phoenix 23.0.0 | `phoenix-experiment-v1` | `tallylock import phoenix-experiment-v1 exports/experiment.json,exports/spans.json --lock lock.json` | `Score: 5/8.` |
| DeepEval 4.3.7 | `deepeval-test-run-v1` | `tallylock import deepeval-test-run-v1 exports/test_run_llm.json --lock lock.json` | `Score: 5/7.` |
| OpenTelemetry (OTLP JSON) | `otlp-json-v1` | `tallylock import otlp-json-v1 exports/traces.jsonl,exports/logs.jsonl --lock lock.json` | `Score: 4/7.` |
| LangSmith, provisional | `langsmith-runs-v1` | `tallylock import langsmith-runs-v1 exports/runs.json,exports/feedback.json --lock lock.json` | `Score: 3/5.` |
| Braintrust, provisional | `braintrust-events-v1` | `tallylock import braintrust-events-v1 exports/events.json --lock lock.json` | `Score: 3/5.` |

Each command was run with `--no-tsa --no-anchor`. LangSmith and Braintrust are provisional: built from the published API schema, not yet checked against a real export.

Files with pass rate, cost or intervention claims need TallyLock 0.2.0b1 or later, or the current page. Older versions show the claim as not a TallyLock claim line.

## Gate a release

The release check compares the receipt file of a new release with the one attached to the previous release. It blocks when the pass rate, the cost per finished task or the human intervention rate got worse by more than run-to-run noise explains ([how it decides](docs/METHODS.md#when-is-a-new-result-worse)). By default it also blocks on too few runs to tell, a claim that cannot be compared, a lock change, a wider tolerance, a dirty tree, a missing timestamp and a failed attempt. A passed check means "not shown to be worse than the baseline", never "good". Record 5 runs a side; under 3 it does not judge at all.

`tallylock gate` reads files only. It runs no git, no network and no eval, so anyone can rerun it on the two receipt files of a release. Here it runs on two receipt files from the test vectors (`tests/vectors/gate-noise/not-worse/`), renamed. They carry test timestamps, so the example turns the timestamp rule off:

```text
$ tallylock gate v1.4.0.tallylock.json --baseline v1.3.0.tallylock.json --no-require-timestamp --human
TallyLock release check: passed, no clear change.
pass rate: not worse; candidate 0.860, worst 0.800; baseline 0.860, worst 0.800; tolerance 0.
cost per finished task: not worse; candidate 0.001163, worst 0.001250; baseline 0.001163, worst 0.001250; tolerance 0%.
human intervention rate: not worse; candidate 0.000, worst 0.000; baseline 0.000, worst 0.000; tolerance 0.
What this check could see: it would notice if about 3 of 30 cases that always passed broke, or if the cost per finished task rose by more than 0.000193 USD, or if about 1 of 30 cases that never needed a human started to need one.
Baseline: a receipt file chosen by the team and committed in the repository; file SHA-256 c6c4e89dd01f765d2a7ade2c70ca993034e3eb84ff798da10422004d7f57c096; plan 374375e3 at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.
Candidate: plan d291afba at commit c0c0c0c0, set golden set, lock 4bfa3ecc; 5 runs, 5 completed, 0 failed; file SHA-256 a0e348e269a1c31b36aac5ea010cb339a6665164e3fc91768e21ff544264c0f1.
0 earlier plans since the baseline, 0 blocked.
(trimmed: two warnings about equal results, the ledger store line and the trust sentences)
```

The same check on a candidate that broke some cases blocks with exit 3 (`tests/vectors/gate-noise/broken-cases-only/`):

```text
$ tallylock gate v2.1.0.tallylock.json --baseline v2.0.0.tallylock.json --no-require-timestamp --human
TallyLock release check: blocked, worse.
pass rate: worse; candidate 0.807, worst 0.767; baseline 0.840, worst 0.800; tolerance 0.
cost per finished task: unclear; candidate 0.001240, worst 0.001304; baseline 0.001190, worst 0.001250; tolerance 0%.
human intervention rate: not worse; candidate 0.000, worst 0.000; baseline 0.000, worst 0.000; tolerance 0.
Blocked (claim_worse): The pass rate fell from 0.840 to 0.807. 3 of 30 cases passed every baseline run and no candidate run, more than chance explains: with nothing changed, that many show up at most 0.01% of the time.
Warning (claim_unclear): The cost per finished task rose from 0.001190 to 0.001240 USD. That is within run-to-run noise: with nothing changed, a rise this large shows up as much as 15% of the time.
Broken cases (3). They passed every baseline run and no candidate run:
- case-001
- case-002
- case-003
2 cases failed every baseline run and passed every candidate run:
- case-004
- case-005
What this check could see: it would notice if about 3 of 30 cases that always passed broke, or if the cost per finished task rose by more than 0.000144 USD, or if about 1 of 30 cases that never needed a human started to need one.
(trimmed)
Exit code 3: blocked.
```

An eval without a lock can be gated by its plain score: `tallylock run --dataset FILE --repeat 5 -- YOUR_COMMAND` for each version, then `tallylock gate` with `--score-direction higher` or `lower`. `--rule exact` brings back the 0.2 rule, where any drop blocks.

Every reason has a code and a severity (`block`, `warn` or `note`), listed in [the protocol](docs/PROTOCOL.md#release-gate-step-3). Add `--json` for the `tallylock.release-gate.v2` report, `--summary-md FILE` for a GitHub job summary and `--comment-md FILE` for a short pull request comment.

### The GitHub workflow

A separate GitHub Action, `TriplePassLabs/tallylock-action`, runs the locked tests in CI, keeps every attempt in a ledger store branch and creates the release only after the gate passed. Its current release is [v1.2.0](https://github.com/TriplePassLabs/tallylock-action/releases/tag/v1.2.0), an immutable release that installs TallyLock 0.2.0 and can also sign the receipt file (`sign: true`), and the example pins it by its full commit. What the store keeps: in a public repository it stores each attempt redacted, without stdout, stderr or export files, and in a private one it stores them in full.

A tag push starts one workflow. The check job runs the eval with read-only permissions. The store job keeps the ledger whatever the verdict. The release job needs the check to pass, and anything that publishes needs the release job. `evals/lock.json` was made with `tallylock lock new` and committed before the first release.

```yaml
name: Release

on:
  push:
    tags:
      - 'v*'

permissions: {}

concurrency:
  group: tallylock-ledger
  cancel-in-progress: false
  queue: max

jobs:
  check:
    runs-on: ubuntu-24.04
    timeout-minutes: 60
    permissions:
      contents: read
    outputs:
      verdict: ${{ steps.gate.outputs.verdict }}
    steps:
      - name: Check out the tagged commit with full history
        uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          fetch-depth: 0
          persist-credentials: false

      - name: Set up Python
        uses: actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0 # v7.1.0
        with:
          python-version: '3.12'

      - name: Install the eval's dependencies
        run: python -m pip install --require-hashes -r evals/requirements.txt

      - name: Run the locked tests and compare with the previous release
        id: gate
        uses: TriplePassLabs/tallylock-action@20b386e248b3c137225d29d93c7aaf4fcffd2df4 # v1.2.0
        env:
          OPENAI_API_KEY: ${{ secrets.OPENAI_API_KEY }}
        with:
          lock: evals/lock.json
          command: '["deepeval", "test", "run", "evals/test_arith.py"]'
          import: deepeval-test-run-v1:.deepeval/.latest_run_full.json
          repeat: '3'

  store:
    needs: check
    if: ${{ !cancelled() }}
    runs-on: ubuntu-24.04
    timeout-minutes: 10
    permissions:
      contents: write
    outputs:
      tip: ${{ steps.store.outputs.tip }}
    steps:
      - name: Keep every attempt in the ledger store
        id: store
        uses: TriplePassLabs/tallylock-action/store@20b386e248b3c137225d29d93c7aaf4fcffd2df4 # v1.2.0

  release:
    needs: [check, store]
    if: ${{ needs.check.outputs.verdict == 'pass' }}
    runs-on: ubuntu-24.04
    timeout-minutes: 10
    environment: release
    permissions:
      contents: write
    steps:
      - name: Create the release with the receipt attached
        uses: TriplePassLabs/tallylock-action/attach@20b386e248b3c137225d29d93c7aaf4fcffd2df4 # v1.2.0
        with:
          store-tip: ${{ needs.store.outputs.tip }}

  publish:
    needs: release
    runs-on: ubuntu-24.04
    environment: release
    permissions:
      contents: read
      id-token: write
    steps:
      - run: echo "Publish packages here. This job runs only after the check passed and the release exists."
```

Rules that make the gate hold: never gate on `release: published` (the release is already public by then); push one tag at a time; turn on immutable releases, so a baseline receipt cannot be replaced; protect `v*` tags and the `tallylock-ledger` branch with rulesets; keep release secrets in an environment that only the release job uses.

### The ledger store

`tallylock merge-ledger --from DIR --into DIR` merges ledger plans append only. The action uses it to restore the store before a run and to write it after, so a re-run of a failed check adds attempts instead of starting a fresh ledger. A changed, removed or reordered ledger line, or a changed or deleted stored file, exits 3 with `ledger_conflict` and writes nothing. `--redact` stores new attempts without their output files, and `--check` checks that a later store only adds to an earlier one:

```text
$ tallylock merge-ledger --from tree --into store --redact --human
Plan 58a7b62b: appended, 1 new attempt, stored redacted.
Merged append-only. Exit code 0.
$ tallylock merge-ledger --check --from store --into store-before --human
Plan 58a7b62b: appended, 1 new attempt, stored redacted.
Check passed: the later store only adds to the earlier one. Nothing was written.
```

A redacted plan still verifies and still exports the same receipt file, because a receipt file never holds stdout, stderr or exports unless you ask with `--with-outputs`, which a redacted plan refuses.

## Receipts for any output files

TallyLock can also freeze a plan and ordinary output files into a standalone receipt that verifies offline:

```sh
tallylock init --out manifest.json --name "My evaluation"
tallylock pre-register manifest.json --receipt receipt
mkdir outputs
printf 'ordinary external output\n' > outputs/result.txt
tallylock seal receipt --artifacts outputs
tallylock verify receipt
```

Run your evaluation yourself and pass its output directory to `seal`. TallyLock never launches a model or runs a scorer named in a receipt. Anchoring is explicit: `tallylock anchor receipt`, then `tallylock upgrade receipt` as calendars confirm. Plain `verify` checks integrity offline and reports the timestamp as not checked. Add `--online` to check it against public block headers, or `--policy anchored --chain-cache FILE` to check against your own node's data. See [generic integration](docs/INTEGRATION.md) for score and trace options, reports and recovery.

## What a result proves

It proves that the plan, the attempts and their outputs existed by a stated time and were not changed later, and that the score counts every recorded attempt. It does not prove that the evaluation ran honestly, which model was used, or that no attempts happened outside the tool. TallyLock records evidence. It does not certify results.

## Check a receipt file

Receipt files arrived in TallyLock 0.2.0a1. Proof checks in the browser page, the **Check Bitcoin online** button and `export --with-outputs` arrive in 0.2.0a2. Earlier versions do not have these, so check `tallylock --version` first.

A receipt file is one JSON file named `<plan8>.tallylock.json`. It holds a plan, its ledger, each attempt's result and records, and any timestamp proofs. You can check it on its own, without the repository.

```sh
tallylock export PLAN_ID --format receipt                  # writes <plan8>.tallylock.json
tallylock export PLAN_ID --format receipt --with-outputs   # also puts the bytes of every output file in it
tallylock verify FILE                                      # checks it
tallylock verify FILE --online                             # also checks the Bitcoin blocks its proofs name
```

A sample is in this repository at [web/verify/sample.tallylock.json](web/verify/sample.tallylock.json), and you can download the same file from https://triplepasslabs.com/tallylock/verify/sample.tallylock.json. It is a real entry from the Receipts Board. Use the path of your copy in the commands below. On a terminal, `tallylock verify web/verify/sample.tallylock.json` prints the text below. When the output is piped, it prints the same result as one JSON line instead; add `--human` to get this text:

```text
Integrity: intact. Plan de3de50abeb724ad03d772eda72945aa17a3a818af12c84feb49090da27f6150.
This file holds 5 of the 100 attempts this plan allows. It cannot rule out later attempts left out of the file.
A timestamp proof on head 5 was checked, so attempts 1 to 5 existed by the time it shows.
Claim: receipt fields match.
Number of plans in the repository: not checkable from one file.
Time (RFC 3161): Attempts 1 to 5 signed at 2026-11-08T04:16:21Z by www.freetsa.org.
Bitcoin: Not checked against Bitcoin. Pass --chain-cache FILE or --online.
Other output files: committed, bytes not included.
Committed in the plan, not proof it is true: ./eval.sh grace {seed}
Label supplied by the file, not checked: 'Grace (Granite 4.0 H 350M, Q8_0) on Colony Zero sealed set 4, board subset' from 'TriplePass Labs (Colony Zero founders)'.
```

What each line means:

- **Integrity.** `intact` means every hash in the file agrees: the plan, attempts 1 to M in order, and their results and records. `broken` names the first check that failed, such as `edited at seq 1`. `unsupported` means this version cannot check that kind of plan. Exit codes: 0 intact, 2 broken or a proof that does not match its attempt, 3 the claim line does not match or a requested Bitcoin check found no anchor, 4 unsupported or a proof too large to check.
- **Completeness.** A file can hold fewer attempts than its plan allows, and a shorter file is still valid. So the result always says how many it holds, in one of two sentences. With M of N attempts: "This file holds M of the N attempts this plan allows. It cannot rule out later attempts left out of the file." With all N: "This file holds all N attempts this plan allows. Runs made outside TallyLock can never be ruled out." The sample holds 5 of 100, so later attempts could exist that are not in it.
- **Claim.** The claim line is checked field by field against what the file recomputes: best, runs, mean, range, completed, failed, unscored, plan, plan number and ledger. The number of plans in the repository cannot be checked from one file.
- **Time (RFC 3161) and Bitcoin.** These are the proof rows, checked on the latest attempt, head M. Without a proof, a file only shows that it agrees with itself, and anyone can build a fresh file that does. A proof on head M shows that attempts 1 to M existed by the time it states. If only an older head K has a proof, the row says that attempts after K have no proof in the file. Add `--online` or `--chain-cache FILE` to check the Bitcoin proof.
- **Other output files.** Without `--with-outputs`, the file holds only the hashes of the output files, so this line says `committed, bytes not included`. With it, the file also holds their bytes, stdout and stderr included, and `verify` checks each one against its hash. The file must still fit in 16 MiB.

`tallylock verify FILE --online` asks two public servers, blockstream.info and mempool.space, for the Bitcoin block headers at the heights the proofs name. It sends block heights, and block hashes those servers sent back, never any part of the file. It checks each header's proof of work against a difficulty table built into TallyLock and checks that the headers link. Both servers must agree. A positive Bitcoin line then ends with this sentence: "Two public servers agreed on this block. That is not the same as checking the chain yourself." To check against your own node's data instead, use `--chain-cache FILE`.

What it does not prove: who made the file, who ran the evaluation, or that it ran honestly. It cannot rule out runs made outside TallyLock. The label in the file (title, submitter, links) is shown but not checked.

You can also check a file in your browser at [triplepasslabs.com/tallylock/verify/](https://triplepasslabs.com/tallylock/verify/). The page does not send your file anywhere. Press **Try a sample** to load the sample above from the same site, or **Choose a file** for your own. Then press **Tamper with it**: the page changes one digit in a copy and checks the copy again, and the result turns to broken. The page checks integrity, completeness and the claim. It also checks the timestamp proofs on its own, with no requests: the time row shows when the latest attempt was signed and by which service, and the Bitcoin row names the blocks the proofs point to. To check those blocks, press **Check Bitcoin online**. Before it sends anything, the page lists the block heights it will ask about. It sends only block heights, and block hashes those servers sent back, to blockstream.info and mempool.space. It never sends any part of your file. Those servers see your IP address and the heights. When the check passes, the Bitcoin row says: "Two public servers agreed on this block. That is not the same as checking the chain yourself." Every entry on the Receipts Board links to its receipt file.

## Sign a receipt

Signed labels arrive in TallyLock 0.2.0b3: `tallylock label sign`, `tallylock label verify` and `tallylock verify --signed-label` need 0.2.0b3 or later with the `sign` extra. Check `tallylock --version` first: earlier versions do not have them. A signed label is a second file next to a receipt file, named like the receipt with `.json` replaced by `.label.sigstore.json`. It says who signed those exact bytes, and when, under the statement "tested by the builder". It uses Sigstore's keyless signing: a short-lived certificate for your sign-in or CI identity, recorded in Sigstore's public transparency log. The receipt file does not change, and old versions of TallyLock never read the label.

```sh
pipx install 'tallylock[sign]'                                   # the extra pins sigstore 4.6.0
tallylock label sign FILE                                        # writes <name>.tallylock.label.sigstore.json
tallylock label verify FILE LABEL --github OWNER/REPO            # signed by that repository's workflow on a tag push
tallylock label verify FILE LABEL --identity ID --issuer ISSUER  # signed by exactly this identity
tallylock verify FILE --signed-label LABEL --github OWNER/REPO   # the normal check plus a signed-label block
```

Signing writes your identity, the time and the receipt file's SHA-256 to Sigstore's public log, where they stay forever. The identity is an email address for a browser sign-in, or, in GitHub Actions, the workflow file, the tag and the repository. Before it asks for a token, `label sign` checks that the statement it built passes the label rules (for example, the receipt file's name) and that the label's folder takes a new file, so a problem on your side exits 2 and leaves nothing in the log. `label sign` prints the identity first and asks; without a terminal, it needs `--public-log-ok`. It takes the identity token from `--identity-token-file PATH`, then the `TALLYLOCK_IDENTITY_TOKEN` variable, then the GitHub Actions token (the job needs `permissions: id-token: write`), then a browser sign-in when it runs in a terminal. It never takes a token as an argument. It signs only a receipt file that passes its integrity check. `--git-tag REF` adds the tag the release was made from, whose commit must be the plan's commit. `--staging` signs with Sigstore's test instance, for trying it out. After signing, it checks the label it wrote and deletes it if that check fails.

To sign in a release workflow on a tag push:

```yaml
    permissions:
      contents: read
      id-token: write
    steps:
      - run: pipx install 'tallylock[sign]'
      - run: tallylock label sign "$RECEIPT" --git-tag "$GITHUB_REF" --public-log-ok
```

The action does this for you with `sign: 'true'` on `attach`.

`label verify` needs exactly one policy, because a default would either trust everyone or guess:

- `--github OWNER/REPO` accepts a label signed by a workflow file of that repository that ran on a tag push, from that tag. It refuses pull request triggers, reusable workflows from other repositories, and a workflow called at another ref. Add `--workflow FILE`, `--repository-id N` or `--trigger EVENT` to narrow it. It also binds the certificate's commit to the plan's commit. A tag object that the signer declared to point to the plan's commit is exit 3 unless you pass `--allow-declared-tag`, because only the signer says so. Any other commit is exit 3 unless you pass `--allow-commit-unverified`.
- `--identity ID --issuer ISSUER` compares the certificate's one identity and its issuer exactly: no patterns, no case folding. Use it for an email identity, for example `--identity you@example.com --issuer https://accounts.google.com`, or for a reusable workflow.
- `--any-identity` shows the signer without comparing it. Never use it as a gate.

The check is offline. It uses the Sigstore trust root that ships with TallyLock. `--tuf` fetches the current root through Sigstore's TUF repository (the only network use), and `--trusted-root FILE` uses your own. A label signed with `--staging` needs `--staging --tuf`. A label from a Sigstore log newer than your TallyLock reports `trust_root_outdated` (exit 4): update TallyLock or pass `--tuf`.

On a terminal, `label verify` prints:

```text
Signed label: tested by the builder.
Signer      https://github.com/acme/agent/.github/workflows/release.yml@refs/tags/v1.4.0
Issuer      https://token.actions.githubusercontent.com
Repository  https://github.com/acme/agent (ID 812345678), tag push of refs/tags/v1.4.0, commit 1d2e3f40 = the plan's commit
Covers      receipt file SHA-256 9b71...e2c0, plan 7c01aa52, 3 attempts, claim line included
Signed      between 2027-01-12 14:03:11 and 14:13:11 UTC; time from https://rekor.sigstore.dev (signed log promise): 2027-01-12 14:03:12 UTC. Entry 912345678.
This shows who signed these exact bytes and when. It does not show that the tests were honest or complete, that anyone independent ran them, or that this identity belongs to who you think it does.
```

Exit codes of `label verify`: 0 signed; 2 the label is broken, does not cover this receipt file, or misdescribes it; 3 signed, but not by the signer you named; 4 unsupported (an `independent` label, an outdated trust root, or the extra not installed); 5 operational. `tallylock verify FILE --signed-label LABEL` keeps the receipt's own exit code when it is not 0, and otherwise uses the label's code by the same meanings. Without `--signed-label`, `verify` only notes a label file that sits next to the receipt. The gate and `tallylock check` never read labels.

A signed label adds a name to a receipt. It adds nothing to what the receipt proves: not that the tests were honest or complete, not that anyone independent ran them, and not who is behind an identity. `acme/agent` and `acme-ai/agent` are different identities, and only the project can tell you which one it uses. The receipt's own label (title, submitter, links) is a different thing: it stays unsigned and is never compared with the signer. The browser page does not check signed labels yet.

## Documentation

- [Quickstart](docs/QUICKSTART.md) and [method](docs/METHODS.md)
- [Imports from eval tools](docs/IMPORTS.md)
- [Protocol](docs/PROTOCOL.md), [threat model](docs/THREAT_MODEL.md) and [security policy](SECURITY.md)
- [Comparison with other tools](docs/COMPARISON.md) and [sources](docs/SOURCES.md)
- [Roadmap](docs/roadmap/README.md): Phase 1 is built ([Phase 1 plan](docs/roadmap/PHASE1_RECUT.md)). Later phases are proposals.
- [Readiness audit](docs/READINESS.md), [acceptance tests](docs/ACCEPTANCE.md), [project plan](PLAN.md) and [review log](docs/reviews/REVIEW_LOG.md)

## Name and license

TallyLock was named Prove until 2026-11-07. Protocol v1 wire identifiers keep their original `prove.` prefix (for example `prove.manifest.v1`), and receipts keep their `.prove/` state directory, so existing receipt IDs and timestamps stay valid.

Licensed under [Apache-2.0](LICENSE). Copyright 2026 Christopher Ayers.
