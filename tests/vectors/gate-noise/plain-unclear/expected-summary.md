## TallyLock release check: passed, no clear change.

This check compared the plain scores in two receipt files with the direction and tolerance the policy sets. Nothing it tested was shown to be worse than the baseline by more than run-to-run noise and the tolerance. That is not proof that nothing got worse: read what the check could have seen. It treats the recorded runs as independent of each other.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| score | unclear | 0.892, worst 0.880 | 0.900, worst 0.890 | 0 |

- Warning: `claim_unclear`. The score fell from 0.900 to 0.892. This check cannot tell it from noise: with nothing changed, a drop this large shows up about 15 times in 100.
- Note: `setup_differs`. Also different, and taken as the change under test: code version.

What this check could see: a drop of the score under 0.013 would look like noise, and the drop here, 0.008, is under that. More runs find smaller drops: with 16 runs of each version the limit would be about 0.007.
Five runs of each version can see smaller changes than three.

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 981b7b7a25e7d44cde0498fb167502fd682a110dbe9c532eaa754a22ffd6a261; plan 5b30f9d8 at commit b0b0b0b0; 4 runs, 4 completed, 0 failed.

Candidate: plan afb5e1c6 at commit c0c0c0c0, no lock; 4 runs, 4 completed, 0 failed; file SHA-256 1ec1499d521e2913aa29b72ac3ffd2a59448e9f9bd312d5794112309cb077879.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

Candidate claim set:

```text
0.900 best of 4 runs; adjusted 0.892 ± 0.016 (95% CI, 4 completed, 0 failed); plan afb5e1c6 (1 of 1 in repo); ledger 1bcbb597; tallylock check
```
