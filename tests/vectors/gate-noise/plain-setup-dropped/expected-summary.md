## TallyLock release check: blocked, not compared.

This check compared the plain scores in two receipt files with the direction and tolerance the policy sets: at least one was worse than the baseline by more than run-to-run noise, could not be compared, or the check did not complete.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| score | not comparable | 0.900, worst 0.890 | 0.900, worst 0.890 | 0 |

- Blocked: `setup_changed`. The baseline recorded its dataset and the candidate did not, so their scores cannot be compared.
- Warning: `dataset_unknown`. TallyLock was not told which test set was used, so it cannot see if it changed. Record it with tallylock run --dataset FILE.
- Note: `setup_differs`. Also different, and taken as the change under test: code version.

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 e1be123f39b7446def0ca13e14c68e30169d77c4aaa849be89da5254dcd4721f; plan 5b30f9d8 at commit b0b0b0b0; 4 runs, 4 completed, 0 failed.

Candidate: plan d9887b6a at commit c0c0c0c0, no lock; 4 runs, 4 completed, 0 failed; file SHA-256 c962e8f0b5e7ed8f5d8c6d686625213aa93cb6210e1d6e68fd7b9083f7864721.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

Candidate claim set:

```text
0.910 best of 4 runs; adjusted 0.900 ± 0.013 (95% CI, 4 completed, 0 failed); plan d9887b6a (1 of 1 in repo); ledger d398e8b0; tallylock check
```
