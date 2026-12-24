## TallyLock release check: blocked, not compared.

This check could not compare the two receipt files, so it does not say whether anything got worse.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt recorded by this repository's own run on main at b0b0b0b0. TallyLock checked that it is intact. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | not compared | 98.8%, worst 93.8% | 98.8%, worst 93.8% | 0 |
| cost per finished task | not compared | 0.001013, worst 0.001067 | 0.001013, worst 0.001067 | 0 |
| human intervention rate | not compared | 0.0%, worst 0.0% | 0.0%, worst 0.0% | 0 |

- Blocked: `lock_changed`. The lock changed since the baseline \(1 case is new, 1 case is gone\), so nothing was compared. That can hide a drop, so a person has to decide. The option on-lock-change accepts another lock than this one. If the pull request is meant to change the lock, set on-lock-change: accept:9e77ab5c8f77b3977bb627381f5a8ec01dfb034b32591fdf588a58ab2f8c54fa, which accepts this lock and no other, or let somebody who may bypass the check merge it. The next run of the base branch then records the new baseline.

Case that is gone since the baseline (1):
- `case-001`

Case that is new since the baseline (1):
- `case-017`

Baseline: the receipt recorded by this repository's own run on `main` at b0b0b0b0; file SHA-256 99ef97af1be5b23211bb9e951f12b6de8019b75dd2c806ea3b3bbe1adb1101dc; plan 0898a7d1 at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.

Candidate: plan 2c73d49f at commit c0c0c0c0, set `golden set`, lock 9e77ab5c; 5 runs, 5 completed, 0 failed; file SHA-256 a57e3c7e70125445126409970fd5764ceb03e7ad55cb036adaf8eac9fcab899a.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `not used by this check`. This run was not stored. A re-run of this check in another workflow run would not see it.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.988 mean ± 0.035 (95% CI), worst 0.938; 79 of 80 case runs passed, 0 errors, 0 missing; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 9e77ab5c (16 cases); plan 2c73d49f (1 of 1 in repo); ledger 93edf334; tallylock check | cost per finished task 0.001013 USD as declared, worst 0.001067 USD as declared; total 0.080000 USD as declared, 79 finished of 80 case runs, 0 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 9e77ab5c (16 cases); plan 2c73d49f (1 of 1 in repo); ledger 93edf334; tallylock check | human intervention rate 0.000 (0 of 80 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 9e77ab5c (16 cases); plan 2c73d49f (1 of 1 in repo); ledger 93edf334; tallylock check
```
