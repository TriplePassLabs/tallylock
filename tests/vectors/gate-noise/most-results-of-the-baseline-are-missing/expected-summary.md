## TallyLock release check: blocked, most baseline results are missing (70 of 80).

One side has too few results that can be compared, so this check does not say whether anything got worse.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt recorded by this repository's own run on main at b0b0b0b0. TallyLock checked that it is intact. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | not compared | 98.8%, worst 93.8% | 11.2%, worst 6.2% | 0 |
| cost per finished task | not compared | 0.001013, worst 0.001067 | at least 0.001111, worst at least 0.002000 | 0 |
| human intervention rate | not compared | 0.0%, worst 0.0% | 87.5%, worst 87.5% | 0 |

- Blocked: `baseline_mostly_errors`. 70 of 80 baseline results are missing, so there is nothing to compare with: the results file had no result for these cases.

Next: run the workflow again on `main`. That records the baseline again.

Baseline: the receipt recorded by this repository's own run on `main` at b0b0b0b0; file SHA-256 f7e5668e3b5096d66ce909caccbc651854aaaf68ec253da059097d2685919f59; plan 0898a7d1 at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.

Candidate: plan 3602af60 at commit c0c0c0c0, set `golden set`, lock 0c93914c; 5 runs, 5 completed, 0 failed; file SHA-256 310b9a16ae44008322c58fb6d4bd9a9f71bd709bc0aa3f802d16be8f2f3306b1.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `not used by this check`. This run was not stored. A re-run of this check in another workflow run would not see it.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.988 mean ± 0.035 (95% CI), worst 0.938; 79 of 80 case runs passed, 0 errors, 0 missing; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 0c93914c (16 cases); plan 3602af60 (1 of 1 in repo); ledger 9c25ab6b; tallylock check | cost per finished task 0.001013 USD as declared, worst 0.001067 USD as declared; total 0.080000 USD as declared, 79 finished of 80 case runs, 0 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 0c93914c (16 cases); plan 3602af60 (1 of 1 in repo); ledger 9c25ab6b; tallylock check | human intervention rate 0.000 (0 of 80 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 0c93914c (16 cases); plan 3602af60 (1 of 1 in repo); ledger 9c25ab6b; tallylock check
```
