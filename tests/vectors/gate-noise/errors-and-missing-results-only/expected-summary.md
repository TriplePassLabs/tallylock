## TallyLock release check: blocked, no case passed or failed in any of the 5 candidate runs that finished.

One side has too few results that can be compared, so this check does not say whether anything got worse.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | not compared | 0.0%, worst 0.0% |  | none |
| cost per finished task | not compared | none, worst unbounded |  | none |
| human intervention rate | not compared | 40.0%, worst 100.0% |  | none |

- Blocked: `mostly_errors`. 80 of 80 candidate results are errors or missing, so there is nothing to compare. 48 are errors: the eval got no answer or no score there. That can be the key, the service, a version that stops at these cases, or a pass rule in the lock that asks for another score. 32 are missing: the results file had no result for these cases. That can be a run that stopped early or ran only some of the cases. If the others were taken out of the eval or have another name now, write a new lock.

5 of 6 candidate runs gave results. In 1 of 6 candidate runs, the results file `.latest_run_full.json` was missing, was older than the run, or could not be read.

Next: open the log of this check. It holds what your eval printed. Repair it and push again, or run the workflow again if it was an outage.

Candidate: plan d1dbbd38 at commit c0c0c0c0, set `golden set`, lock 0c93914c; 6 runs, 5 completed, 1 failed; file SHA-256 aee3b12177ed14e1cb2438dece7c2a72c31607d098d9b9e5bbfa8e545338adec.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `not used by this check`. This run was not stored. A re-run of this check in another workflow run would not see it.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 6 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.000 mean ± 0.000 (95% CI), worst 0.000; 0 of 80 case runs passed, 48 errors, 32 missing; 6 runs, 5 completed, 1 failed; via deepeval-test-run-v1; lock 0c93914c (16 cases); plan d1dbbd38 (1 of 1 in repo); ledger 87af60f1; tallylock check | cost per finished task none USD as declared, worst unbounded USD as declared; total at least 0.048000 USD as declared, 0 finished of 80 case runs, 32 with unknown cost; scope task; 6 runs, 5 completed, 1 failed; via deepeval-test-run-v1; lock 0c93914c (16 cases); plan d1dbbd38 (1 of 1 in repo); ledger 87af60f1; tallylock check | human intervention rate 0.400 (32 of 80 case runs, 32 of them missing, 0 interventions), worst 1.000; rule f021c164; 6 runs, 5 completed, 1 failed; via deepeval-test-run-v1; lock 0c93914c (16 cases); plan d1dbbd38 (1 of 1 in repo); ledger 87af60f1; tallylock check
```
