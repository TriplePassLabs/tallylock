# Check a release or a pull request

The release check compares the receipt file of a new release with the one attached to the previous release, under the locked rules. A worse pass rate, cost per finished task or human intervention rate blocks the release. By default, so do a claim that cannot be compared, a lock change, a wider tolerance, a dirty tree, a missing timestamp and a failed attempt. A passed check means "not worse than the baseline under the locked rules", never "good".

`tallylock gate` reads files only. It runs no git, no network and no eval, so anyone can rerun it on the two receipt files of a release. Here it runs on two receipt files from the gate test vectors (`tests/vectors/gate/pass-equal/`), renamed. They carry test timestamps, so the example turns the timestamp rule off:

```text
$ tallylock gate v1.4.0.tallylock.json --baseline v1.3.0.tallylock.json --no-require-timestamp --human
TallyLock release check: passed.
pass rate: not worse; candidate 0.833, worst 0.667; baseline 0.833, worst 0.667; tolerance 0.
cost per finished task: not worse; candidate 0.001200, worst 0.001500; baseline 0.001200, worst 0.001500; tolerance 0%.
human intervention rate: not worse; candidate 0.167, worst 0.333; baseline 0.167, worst 0.333; tolerance 0.
Baseline: a receipt file chosen by the team and committed in the repository; file SHA-256 54a537d328badd37a68a60b9ba7e7b8dafe96fd67b73d442ad0247b912a1bcd8; plan 23633542 at commit b0b0b0b0; 2 runs, 2 completed, 0 failed.
Candidate: plan 6f0b3554 at commit c0c0c0c0, set golden set, lock 671bab74; 2 runs, 2 completed, 0 failed; file SHA-256 c78f60995664b78f9ff345ef77566e8df49749a695bd94b971af77bcca4a9764.
0 earlier plans since the baseline, 0 blocked.
(trimmed: the ledger store line and the trust sentences follow)
```

The same check on a candidate whose pass rate fell blocks it with exit 3:

```text
$ tallylock gate v2.1.0.tallylock.json --baseline v2.0.0.tallylock.json --no-require-timestamp --human
TallyLock release check: blocked.
pass rate: worse; candidate 0.667, worst 0.667; baseline 1.000, worst 1.000; tolerance 0.
cost per finished task: not worse; candidate 0.001000, worst 0.001000; baseline 0.001000, worst 0.001000; tolerance 0%.
human intervention rate: not worse; candidate 0.000, worst 0.000; baseline 0.000, worst 0.000; tolerance 0.
Blocked (claim_worse): The pass rate is worse than the baseline's, beyond the baseline's tolerance.
(trimmed)
Exit code 3: blocked.
```

Every reason has a code and a severity (`block`, `warn` or `note`), listed in [the protocol](PROTOCOL.md#release-gate-step-3). Add `--json` for the `tallylock.release-gate.v1` report and `--summary-md FILE` for a GitHub job summary.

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
