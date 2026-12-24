## TallyLock release check: recorded, not compared.

Warning: `errors`. 15 of 80 candidate results are errors: the eval got no answer or no score there. They count as failed. Check the key, the service and its limits before you look at the cases.

This check did not compare claims with a baseline, so it does not say whether any claim got worse.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | not compared | 81.2%, worst 81.2% |  | none |
| cost per finished task | not compared | 0.001231, worst 0.001231 |  | none |
| human intervention rate | not compared | 0.0%, worst 0.0% |  | none |

Candidate: plan 3602af60 at commit c0c0c0c0, set `golden set`, lock 0c93914c; 5 runs, 5 completed, 0 failed; file SHA-256 b182b8933f31fda552f003c254176225dad3224eada02b2b41c7f716a4e163e9.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `none`.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.812 mean ± 0.000 (95% CI), worst 0.812; 65 of 80 case runs passed, 15 errors, 0 missing; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 0c93914c (16 cases); plan 3602af60 (1 of 1 in repo); ledger 5a18d4f1; tallylock check | cost per finished task 0.001231 USD as declared, worst 0.001231 USD as declared; total 0.080000 USD as declared, 65 finished of 80 case runs, 0 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 0c93914c (16 cases); plan 3602af60 (1 of 1 in repo); ledger 5a18d4f1; tallylock check | human intervention rate 0.000 (0 of 80 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 0c93914c (16 cases); plan 3602af60 (1 of 1 in repo); ledger 5a18d4f1; tallylock check
```
