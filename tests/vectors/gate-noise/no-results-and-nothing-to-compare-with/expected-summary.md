## TallyLock release check: blocked, no results from any of the 5 candidate runs.

One side has too few results that can be compared, so this check does not say whether anything got worse.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | not compared | none, worst none |  | none |
| cost per finished task | not compared | none, worst none |  | none |
| human intervention rate | not compared | none, worst none |  | none |

- Blocked: `no_results`. None of the 5 candidate runs gave results, so there is nothing to compare. In 5 of 5 candidate runs, the results file `.latest_run_full.json` was missing, was older than the run, or could not be read.

Next: open the log of this check. It says for each run what was wrong. Repair it and push again, or run the workflow again if it was an outage.

Candidate: plan 3602af60 at commit c0c0c0c0, set `golden set`, lock 0c93914c; 5 runs, 0 completed, 5 failed; file SHA-256 ee355a1fe4f3c42e8efa2bee1812d07f238c24ec4cca0cefe142f2b59459a984.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `not used by this check`. This run was not stored. A re-run of this check in another workflow run would not see it.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate none mean (no interval), worst none; 0 of 0 case runs passed, 0 errors, 0 missing; 5 runs, 0 completed, 5 failed; via deepeval-test-run-v1; lock 0c93914c (16 cases); plan 3602af60 (1 of 1 in repo); ledger 81216b29; tallylock check | cost per finished task none USD as declared, worst none USD as declared; total 0.000000 USD as declared, 0 finished of 0 case runs, 0 with unknown cost; scope task; 5 runs, 0 completed, 5 failed; via deepeval-test-run-v1; lock 0c93914c (16 cases); plan 3602af60 (1 of 1 in repo); ledger 81216b29; tallylock check | human intervention rate none (0 of 0 case runs, 0 of them missing, 0 interventions), worst none; rule f021c164; 5 runs, 0 completed, 5 failed; via deepeval-test-run-v1; lock 0c93914c (16 cases); plan 3602af60 (1 of 1 in repo); ledger 81216b29; tallylock check
```
