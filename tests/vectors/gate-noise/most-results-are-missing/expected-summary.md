## TallyLock release check: blocked, most candidate results are missing (70 of 80).

One side has too few results that can be compared, so this check does not say whether anything got worse.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | not compared | 11.2%, worst 6.2% |  | none |
| cost per finished task | not compared | at least 0.001111, worst at least 0.002000 |  | none |
| human intervention rate | not compared | 87.5%, worst 87.5% |  | none |

- Blocked: `mostly_errors`. 70 of 80 candidate results are missing, so there is nothing to compare: the results file had no result for these cases. That can be a run that stopped early or ran only some of the cases. If the others were taken out of the eval or have another name now, write a new lock.

Next: open the log of this check. It holds what your eval printed. Repair it and push again, or run the workflow again if it was an outage.

Candidate: plan 3602af60 at commit c0c0c0c0, set `golden set`, lock 0c93914c; 5 runs, 5 completed, 0 failed; file SHA-256 4f58a62455067d7da11b1dca0156f655fe86cb69914f663ee867ad49f6d97d1f.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `not used by this check`. This run was not stored. A re-run of this check in another workflow run would not see it.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.112 mean ± 0.035 (95% CI), worst 0.062; 9 of 80 case runs passed, 0 errors, 70 missing; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 0c93914c (16 cases); plan 3602af60 (1 of 1 in repo); ledger ff0b35d3; tallylock check | cost per finished task at least 0.001111 USD as declared, worst at least 0.002000 USD as declared; total at least 0.010000 USD as declared, 9 finished of 80 case runs, 70 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 0c93914c (16 cases); plan 3602af60 (1 of 1 in repo); ledger ff0b35d3; tallylock check | human intervention rate 0.875 (70 of 80 case runs, 70 of them missing, 0 interventions), worst 0.875; rule f021c164; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 0c93914c (16 cases); plan 3602af60 (1 of 1 in repo); ledger ff0b35d3; tallylock check
```
