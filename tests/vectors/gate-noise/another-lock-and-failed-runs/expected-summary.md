## TallyLock release check: blocked, not compared.

This check could not compare the two receipt files, so it does not say whether anything got worse.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt recorded by this repository's own run on main at b0b0b0b0. TallyLock checked that it is intact. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | not compared | 100.0%, worst 100.0% | 98.8%, worst 93.8% | 0 |
| cost per finished task | not compared | 0.001000, worst 0.001000 | 0.001013, worst 0.001067 | 0 |
| human intervention rate | not compared | 0.0%, worst 0.0% | 0.0%, worst 0.0% | 0 |

- Blocked: `too_many_failed_runs`. The candidate plan holds 2 failed attempts; at most 0 are allowed. In 2 of 7 candidate runs, the results file `.latest_run_full.json` was missing, was older than the run, or could not be read. If they failed for a reason outside the version, such as an outage, run the workflow again, or set max-failed-runs: 2 \(on the command line, --max-failed-runs 2\).
- Blocked: `lock_changed`. The lock changed since the baseline \(1 case is gone\), so nothing was compared. That can hide a drop, so a person has to decide. If the pull request is meant to change the lock, set on-lock-change: accept:92c05f36da08062d92f0cf7d43958041d24dd5c37dacbc2224b2fd371cbc0e85, which accepts this lock and no other, or let somebody who may bypass the check merge it. The next run of the base branch then records the new baseline.

Case that is gone since the baseline (1):
- `case-016`

Baseline: the receipt recorded by this repository's own run on `main` at b0b0b0b0; file SHA-256 d87e0d9e5f1459d43b615a8b4e39c94a2ff7260fc10e4bcbc8627033abbc0f20; plan 0898a7d1 at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.

Candidate: plan a48e3984 at commit c0c0c0c0, set `golden set`, lock 92c05f36; 7 runs, 5 completed, 2 failed; file SHA-256 4425e9a17da2116a7bd783683f964bba33680ba6bfcdc815b6ba72e1b45c6833.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `not used by this check`. This run was not stored. A re-run of this check in another workflow run would not see it.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 7 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 1.000 mean ± 0.000 (95% CI), worst 1.000; 75 of 75 case runs passed, 0 errors, 0 missing; 7 runs, 5 completed, 2 failed; via deepeval-test-run-v1; lock 92c05f36 (15 cases); plan a48e3984 (1 of 1 in repo); ledger 56ffb00a; tallylock check | cost per finished task 0.001000 USD as declared, worst 0.001000 USD as declared; total 0.075000 USD as declared, 75 finished of 75 case runs, 0 with unknown cost; scope task; 7 runs, 5 completed, 2 failed; via deepeval-test-run-v1; lock 92c05f36 (15 cases); plan a48e3984 (1 of 1 in repo); ledger 56ffb00a; tallylock check | human intervention rate 0.000 (0 of 75 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 7 runs, 5 completed, 2 failed; via deepeval-test-run-v1; lock 92c05f36 (15 cases); plan a48e3984 (1 of 1 in repo); ledger 56ffb00a; tallylock check
```
