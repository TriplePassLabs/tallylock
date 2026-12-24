## TallyLock release check: blocked, most baseline results are errors (54 of 80).

One side has too few results that can be compared, so this check does not say whether anything got worse.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | not compared | 100.0%, worst 100.0% | 32.5%, worst 25.0% | 0 |
| cost per finished task | not compared | 0.001000, worst 0.001000 | 0.003077, worst 0.004000 | 0 |
| human intervention rate | not compared | 0.0%, worst 0.0% | 0.0%, worst 0.0% | 0 |

- Blocked: `baseline_mostly_errors`. 54 of 80 baseline results are errors, so there is nothing to compare with: the eval got no answer or no score there.

Next: record the baseline again, or compare with another one.

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 da561c4bbcd1ddfa21560270da677147530d8342b476a7cd728d589ad6907899; plan 0898a7d1 at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.

Candidate: plan 3602af60 at commit c0c0c0c0, set `golden set`, lock 0c93914c; 5 runs, 5 completed, 0 failed; file SHA-256 bb1734fba5dd38d318d2f39366cdba4d2c14295dd7da931d52b157528252cf29.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 1.000 mean ± 0.000 (95% CI), worst 1.000; 80 of 80 case runs passed, 0 errors, 0 missing; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 0c93914c (16 cases); plan 3602af60 (1 of 1 in repo); ledger 0e47d81a; tallylock check | cost per finished task 0.001000 USD as declared, worst 0.001000 USD as declared; total 0.080000 USD as declared, 80 finished of 80 case runs, 0 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 0c93914c (16 cases); plan 3602af60 (1 of 1 in repo); ledger 0e47d81a; tallylock check | human intervention rate 0.000 (0 of 80 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 0c93914c (16 cases); plan 3602af60 (1 of 1 in repo); ledger 0e47d81a; tallylock check
```
