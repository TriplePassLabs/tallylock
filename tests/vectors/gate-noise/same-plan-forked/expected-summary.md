## TallyLock release check: blocked.

This check compared the claims in two receipt files under the locked rules: at least one was worse than the baseline by more than run-to-run noise, could not be compared, or the check did not complete.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. It did not pass its own check, so this check blocked and compared nothing with it.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | not compared | 0.673, worst 0.633 | 0.907, worst 0.867 | 0 |
| cost per finished task | not compared | 0.001485, worst 0.001579 | 0.001103, worst 0.001154 | 0% |
| human intervention rate | not compared | 0.000, worst 0.000 | 0.000, worst 0.000 | 0 |

- Blocked: `baseline_not_valid`. The baseline's ledger is not an earlier copy of the candidate's ledger for the same plan, so nothing was compared with it.

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 25dd2b9b0600ff77bd2a8a8c1b47ffa211750bf4130f47cdde7383c9d849f1f4; plan 137cb9af at commit c0c0c0c0; 5 runs, 5 completed, 0 failed.

Candidate: plan 137cb9af at commit c0c0c0c0, set `golden set`, lock 4bfa3ecc; 5 runs, 5 completed, 0 failed; file SHA-256 3e7127369d0081a7d2310ba246cc274af7649428b475ef8413c03d6f54ddb967.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds 5 of the 10 attempts this plan allows. It cannot rule out later attempts left out of the file.

Candidate claim set:

```text
pass rate 0.673 mean ± 0.075 (95% CI), worst 0.633; 101 of 150 case runs passed, 0 errors, 0 missing; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 4bfa3ecc (30 cases); plan 137cb9af (1 of 1 in repo); ledger edb563ac; tallylock check | cost per finished task 0.001485 USD as declared, worst 0.001579 USD as declared; total 0.150000 USD as declared, 101 finished of 150 case runs, 0 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 4bfa3ecc (30 cases); plan 137cb9af (1 of 1 in repo); ledger edb563ac; tallylock check | human intervention rate 0.000 (0 of 150 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 4bfa3ecc (30 cases); plan 137cb9af (1 of 1 in repo); ledger edb563ac; tallylock check
```
