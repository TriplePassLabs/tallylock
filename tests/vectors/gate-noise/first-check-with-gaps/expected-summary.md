## TallyLock release check: passed.

This check did not compare claims with a baseline, so it does not say whether any claim got worse.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | not compared | 92.5%, worst 87.5% |  | none |
| cost per finished task | not compared | at least 0.001027, worst at least 0.001071 |  | none |
| human intervention rate | not compared | 5.0%, worst 12.5% |  | none |

- Warning: `no_baseline`. There is no receipt recorded by this repository's own run on main for this gate, so nothing was compared.

5 of 6 candidate runs gave results. In 1 of 6 candidate runs, the results file `.latest_run_full.json` was missing, was older than the run, or could not be read.

Candidate: plan d1dbbd38 at commit c0c0c0c0, set `golden set`, lock 0c93914c; 6 runs, 5 completed, 1 failed; file SHA-256 b7c930365a858e20cf1935359ff817691f846f0cc1c146d8d23f180b5f1bb39d.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `not used by this check`. This run was not stored. A re-run of this check in another workflow run would not see it.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 6 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.925 mean ± 0.065 (95% CI), worst 0.875; 74 of 80 case runs passed, 1 errors, 4 missing; 6 runs, 5 completed, 1 failed; via deepeval-test-run-v1; lock 0c93914c (16 cases); plan d1dbbd38 (1 of 1 in repo); ledger ea73d264; tallylock check | cost per finished task at least 0.001027 USD as declared, worst at least 0.001071 USD as declared; total at least 0.076000 USD as declared, 74 finished of 80 case runs, 4 with unknown cost; scope task; 6 runs, 5 completed, 1 failed; via deepeval-test-run-v1; lock 0c93914c (16 cases); plan d1dbbd38 (1 of 1 in repo); ledger ea73d264; tallylock check | human intervention rate 0.050 (4 of 80 case runs, 4 of them missing, 0 interventions), worst 0.125; rule f021c164; 6 runs, 5 completed, 1 failed; via deepeval-test-run-v1; lock 0c93914c (16 cases); plan d1dbbd38 (1 of 1 in repo); ledger ea73d264; tallylock check
```
