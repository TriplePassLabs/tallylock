## TallyLock release check: blocked, not enough runs.

This check compared the plain scores in two receipt files with the direction and tolerance the policy sets. It could not tell whether the candidate got worse.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| score | not enough runs | 0.860, worst 0.600 | 0.900, worst 0.890 | 0 |

- Blocked: `too_few_runs`. This check is too weak to say that the score held. That is not a finding that it got worse. The runs differ so much that a drop of 0.209 would look like noise. Record more runs.
- Note: `setup_differs`. Also different, and taken as the change under test: code version.

What this check could see: a drop of the score under 0.209 would look like noise, and the drop here, 0.040, is under that. More runs find smaller drops: with 16 runs of each version the limit would be about 0.105.
Five runs of each version can see smaller changes than three.

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 21dd44373c8dcfc73fcb1c41f83ff8ad5edbce8fae6174c9dcbe20ca502def54; plan 5b30f9d8 at commit b0b0b0b0; 4 runs, 4 completed, 0 failed.

Candidate: plan afb5e1c6 at commit c0c0c0c0, no lock; 4 runs, 4 completed, 0 failed; file SHA-256 81bbae6d1d09774e016539b477ab6c6d6edac0ba4eb461a090748e256e84a04d.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

Candidate claim set:

```text
0.990 best of 4 runs; adjusted 0.860 ± 0.282 (95% CI, 4 completed, 0 failed); plan afb5e1c6 (1 of 1 in repo); ledger 16227099; tallylock check
```
