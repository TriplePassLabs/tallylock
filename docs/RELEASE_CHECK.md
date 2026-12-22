# Check a release or a pull request

The release check compares the receipt file of a new release with the one attached to the previous release. It blocks when the pass rate, the cost per finished task or the human intervention rate got worse by more than run-to-run noise explains ([how it decides](METHODS.md#when-is-a-new-result-worse)). By default it also blocks on too few runs to tell, a claim that cannot be compared, a lock change, a wider tolerance, a dirty tree, a missing timestamp and a failed attempt. A passed check means "not shown to be worse than the baseline", never "good". Record 5 runs a side; under 3 it does not judge at all.

`tallylock gate` reads files only. It runs no git, no network and no eval, so anyone can rerun it on the two receipt files of a release. Here it runs on two receipt files from the test vectors (`tests/vectors/gate-noise/not-worse/`), renamed. They carry test timestamps, so the example turns the timestamp rule off:

```text
$ tallylock gate v1.4.0.tallylock.json --baseline v1.3.0.tallylock.json --no-require-timestamp --human
TallyLock release check: passed, no clear change.
pass rate: not worse; candidate 0.860, worst 0.800; baseline 0.860, worst 0.800; tolerance 0.
cost per finished task: not worse; candidate 0.001163, worst 0.001250; baseline 0.001163, worst 0.001250; tolerance 0%.
human intervention rate: not worse; candidate 0.000, worst 0.000; baseline 0.000, worst 0.000; tolerance 0.
No case broke. 21 of 30 cases passed every baseline run, and each of them passed at least one candidate run.
What this check could see: it would usually notice if 1 of 30 cases that always passed broke, or if 1 of 30 cases that never needed a human now always needed one, and a rise of the cost per finished task under 0.000227 USD would look like noise.
Baseline: a receipt file that was given to this check; whether it is the right one was not checked; file SHA-256 4c05c7d25bc904ab1a15ffe2e8703d3c0b04c7d7b831590b2a3bc6be9d3e4a56; plan 374375e3 at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.
Candidate: plan d291afba at commit c0c0c0c0, set golden set, lock 4bfa3ecc; 5 runs, 5 completed, 0 failed; file SHA-256 633a3afbb465e7fc89aeafd19908568a77583f81cfa8034663407c6183737a4a.
0 earlier plans since the baseline, 0 blocked.
(trimmed: two notes about equal results, the ledger store line and the trust sentences)
```

The same check on a candidate that broke some cases blocks with exit 3 (`tests/vectors/gate-noise/broken-cases-only/`):

```text
$ tallylock gate v2.1.0.tallylock.json --baseline v2.0.0.tallylock.json --no-require-timestamp --human
TallyLock release check: blocked, worse.
pass rate: worse; candidate 0.807, worst 0.767; baseline 0.840, worst 0.800; tolerance 0.
cost per finished task: unclear; candidate 0.001240, worst 0.001304; baseline 0.001190, worst 0.001250; tolerance 0%.
human intervention rate: not worse; candidate 0.000, worst 0.000; baseline 0.000, worst 0.000; tolerance 0.
Blocked (claim_worse): The pass rate fell from 0.840 to 0.807. 3 of 30 cases passed every baseline run and no candidate run, more than chance explains: with nothing changed, that many show up at most 0.01% of the time.
Warning (claim_unclear): The cost per finished task rose from 0.001190 to 0.001240 USD. This check cannot tell it from noise: with nothing changed, a rise this large shows up as much as 15% of the time.
Broken cases (3). They passed every baseline run and no candidate run:
- case-001
- case-002
- case-003
2 cases failed every baseline run and passed every candidate run:
- case-004
- case-005
What this check could see: it would usually notice if 2 of 30 cases that always passed broke, or if 1 of 30 cases that never needed a human now always needed one, and a rise of the cost per finished task under 0.000170 USD would look like noise.
(trimmed)
Exit code 3: blocked.
```

An eval without a lock can be gated by its plain score: `tallylock run --dataset FILE --repeat 5 -- YOUR_COMMAND` for each version, then `tallylock gate` with `--score-direction higher` or `lower`. `--rule exact` brings back the 0.2 rule, where any drop blocks.

Read the first line of the answer, also when the check passed. `the baseline runs disagree with each other` means that a baseline run is far below the others and that without it the check would say `worse`. The text names the run. Look at it, or record the baseline again.

Every reason has a code and a severity (`block`, `warn` or `note`), listed in [the protocol](PROTOCOL.md#release-gate-step-3). Add `--json` for the `tallylock.release-gate.v2` report, `--summary-md FILE` for a GitHub job summary and `--comment-md FILE` for a short pull request comment.

## The GitHub workflow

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

## The ledger store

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
