## TallyLock release check: blocked, half of the baseline results are errors (35 of 70).

One side has too few results that can be compared, so this check does not say whether anything got worse.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | not compared | 92.9%, worst 85.7% | 50.0%, worst 28.6% | 0 |
| cost per finished task | not compared | 0.001077, worst 0.001167 | 0.002000, worst 0.003500 | 0 |
| human intervention rate | not compared | 0.0%, worst 0.0% | 0.0%, worst 0.0% | 0 |

- Blocked: `baseline_mostly_errors`. 35 of 70 baseline results are errors, so there is nothing to compare with: the eval got no answer or no score there.

Next: record the baseline again, or compare with another one.

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 14c627c6a900c05ba0983aaba9b9c80bba7ed275040bc368d8f016873c063d20; plan f7f3454e at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.

Candidate: plan 463363fb at commit c0c0c0c0, set `golden set`, lock 842b2f6f; 5 runs, 5 completed, 0 failed; file SHA-256 0ebd98c598a1e8092bf2c3dc0c0e9b876275edb605f4519d454a2b0064189400.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.929 mean ± 0.063 (95% CI), worst 0.857; 65 of 70 case runs passed, 0 errors, 0 missing; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 842b2f6f (14 cases); plan 463363fb (1 of 1 in repo); ledger a28eed42; tallylock check | cost per finished task 0.001077 USD as declared, worst 0.001167 USD as declared; total 0.070000 USD as declared, 65 finished of 70 case runs, 0 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 842b2f6f (14 cases); plan 463363fb (1 of 1 in repo); ledger a28eed42; tallylock check | human intervention rate 0.000 (0 of 70 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 842b2f6f (14 cases); plan 463363fb (1 of 1 in repo); ledger a28eed42; tallylock check
```
