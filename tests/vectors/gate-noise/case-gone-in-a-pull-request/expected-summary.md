## TallyLock release check: blocked, not compared.

This check could not compare the two receipt files, so it does not say whether anything got worse.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt recorded by this repository's own run on main at b0b0b0b0. TallyLock checked that it is intact. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | not compared | 85.5%, worst 79.3% | 86.0%, worst 80.0% | 0 |
| cost per finished task | not compared | 0.001169, worst 0.001261 | 0.001163, worst 0.001250 | 0 |
| human intervention rate | not compared | 0.0%, worst 0.0% | 0.0%, worst 0.0% | 0 |

- Blocked: `lock_changed`. The lock changed since the baseline \(1 case is gone\), so nothing was compared. That can hide a drop, so a person has to decide. If the pull request is meant to change the lock, set on-lock-change: accept:050dfc7092c08e5e6aa7d6d06089afc6567139318b021b2d1e5e432abd7e9623, which accepts this lock and no other, or let somebody who may bypass the check merge it. The next run of the base branch then records the new baseline.

Case that is gone since the baseline (1):
- `case-001`

Baseline: the receipt recorded by this repository's own run on `main` at b0b0b0b0; file SHA-256 a2dfcf61816abe0271a78b565340ad1f9af99c62f91774b6b210c47e9f17be96; plan 374375e3 at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.

Candidate: plan 5f0e1bc4 at commit c0c0c0c0, set `golden set`, lock 050dfc70; 5 runs, 5 completed, 0 failed; file SHA-256 e48198f0dd01542780b1bae7a985c7a8ff7aa7bc5b0bbc844c66db6306448f97.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`. This run was not stored. A re-run of this check in another workflow run would not see it.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.855 mean ± 0.115 (95% CI), worst 0.793; 124 of 145 case runs passed, 0 errors, 0 missing; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 050dfc70 (29 cases); plan 5f0e1bc4 (1 of 1 in repo); ledger 15e96d83; tallylock check | cost per finished task 0.001169 USD as declared, worst 0.001261 USD as declared; total 0.145000 USD as declared, 124 finished of 145 case runs, 0 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 050dfc70 (29 cases); plan 5f0e1bc4 (1 of 1 in repo); ledger 15e96d83; tallylock check | human intervention rate 0.000 (0 of 145 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 050dfc70 (29 cases); plan 5f0e1bc4 (1 of 1 in repo); ledger 15e96d83; tallylock check
```
