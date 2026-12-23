## TallyLock release check: recorded, not compared.

Warning: `errors`. 42 of 42 candidate results are errors: the eval got no answer or no score there. They count as failed. Check the key, the service and its limits before you look at the cases. These runs stay in the stored record when the workflow runs again, so make a new commit.

This check did not compare claims with a baseline, so it does not say whether any claim got worse.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | not compared | 0.0%, worst 0.0% |  | none |
| cost per finished task | not compared | none, worst unbounded |  | none |
| human intervention rate | not compared | 0.0%, worst 0.0% |  | none |

Candidate: plan e647459e at commit c0c0c0c0, set `golden set`, lock 842b2f6f; 3 runs, 3 completed, 0 failed; file SHA-256 41ed9350599a0cb5fb808fd27c5993a3f9f03fc50262c5a8d211765fd5a3f2b2.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 3 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.000 mean ± 0.000 (95% CI), worst 0.000; 0 of 42 case runs passed, 42 errors, 0 missing; 3 runs, 3 completed, 0 failed; via deepeval-test-run-v1; lock 842b2f6f (14 cases); plan e647459e (1 of 1 in repo); ledger eea2260a; tallylock check | cost per finished task none USD as declared, worst unbounded USD as declared; total 0.042000 USD as declared, 0 finished of 42 case runs, 0 with unknown cost; scope task; 3 runs, 3 completed, 0 failed; via deepeval-test-run-v1; lock 842b2f6f (14 cases); plan e647459e (1 of 1 in repo); ledger eea2260a; tallylock check | human intervention rate 0.000 (0 of 42 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 3 runs, 3 completed, 0 failed; via deepeval-test-run-v1; lock 842b2f6f (14 cases); plan e647459e (1 of 1 in repo); ledger eea2260a; tallylock check
```
