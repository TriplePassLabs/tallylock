## TallyLock release check: blocked, not compared.

This check could not compare the two receipt files, so it does not say whether anything got worse.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt recorded by this repository's own run on main at b0b0b0b0. TallyLock checked that it is intact. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| score | not compared | 0.900, worst 0.900 |  | 0 |

- Blocked: `lock_changed`. The baseline has a lock and the candidate has none, so nothing was compared. That can hide a drop, so a person has to decide. If the pull request is meant to take away the lock, set on-lock-change: accept:none, which accepts a version without a lock and no other change, or let somebody who may bypass the check merge it. The next run of the base branch then records the new baseline.

Baseline: the receipt recorded by this repository's own run on `main` at b0b0b0b0; file SHA-256 5f683c9bf08d011a08ad1828ecc158d07cf6ef0a3ac36de47cbc877e78674c18; plan 0898a7d1 at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.

Candidate: plan 68447c3a at commit c0c0c0c0, no lock; 5 runs, 5 completed, 0 failed; file SHA-256 68628809dae402d1636a526e4838d426a35800ea845b5f36a60581922ab56fe6.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `not used by this check`. This run was not stored. A re-run of this check in another workflow run would not see it.

Run `101`, attempt `1` (declared).

Candidate claim set:

```text
0.900 best of 5 runs; adjusted 0.900 ± 0.000 (95% CI, 5 completed, 0 failed); plan 68447c3a (1 of 1 in repo); ledger 7c566999; tallylock check
```
