## TallyLock release check: blocked, no results from any of the 5 baseline runs.

One side has too few results that can be compared, so this check does not say whether anything got worse.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | not compared | 98.8%, worst 93.8% | none, worst none | 0 |
| cost per finished task | not compared | 0.001013, worst 0.001067 | none, worst none | 0 |
| human intervention rate | not compared | 0.0%, worst 0.0% | none, worst none | 0 |

- Blocked: `baseline_no_results`. None of the 5 baseline runs gave results, so there is nothing to compare with. In 5 of 5 baseline runs, the results file `.latest_run_full.json` was missing, was older than the run, or could not be read.

Next: record the baseline again, or compare with another one.

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 eeb33da352bbb6a2d68ce08c1c95a6c04fc4cfe87273e3c0a3131be83c382e57; plan 0898a7d1 at commit b0b0b0b0; 5 runs, 0 completed, 5 failed.

Candidate: plan 3602af60 at commit c0c0c0c0, set `golden set`, lock 0c93914c; 5 runs, 5 completed, 0 failed; file SHA-256 b55c3c3abe86359f508682459c96c0f726635fd53a610c025aa4ab15aadfc6f7.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.988 mean ± 0.035 (95% CI), worst 0.938; 79 of 80 case runs passed, 0 errors, 0 missing; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 0c93914c (16 cases); plan 3602af60 (1 of 1 in repo); ledger ca974d69; tallylock check | cost per finished task 0.001013 USD as declared, worst 0.001067 USD as declared; total 0.080000 USD as declared, 79 finished of 80 case runs, 0 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 0c93914c (16 cases); plan 3602af60 (1 of 1 in repo); ledger ca974d69; tallylock check | human intervention rate 0.000 (0 of 80 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 0c93914c (16 cases); plan 3602af60 (1 of 1 in repo); ledger ca974d69; tallylock check
```
