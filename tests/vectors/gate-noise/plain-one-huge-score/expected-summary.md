## TallyLock release check: blocked, not enough runs.

This check compared the plain scores in two receipt files with the direction and tolerance the policy sets. It could not tell whether the candidate got worse.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| score | not enough runs | 200.640, worst 0.800 | 0.900, worst 0.900 | 0 |

- Blocked: `too_few_runs`. This check is too weak to say that the score held. That is not a finding that it got worse. The runs differ so much that a drop of 426.029 would look like noise. Record more runs.
- Note: `setup_differs`. Also different, and taken as the change under test: code version.

What this check could see: a drop of the score under 426.029 would look like noise. More runs find smaller drops: with four times as many runs the limit would be about 213.015.
Five runs of each version can see smaller changes than three.

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 0bdcd3206d80404b82826d5c3eaac20d56428e9b0995ef7ce4106e38f9ad750a; plan 032f024e at commit b0b0b0b0; 3 runs, 3 completed, 0 failed.

Candidate: plan 68447c3a at commit c0c0c0c0, no lock; 5 runs, 5 completed, 0 failed; file SHA-256 544e8230e1e8822d52c6076e8381d1055f5ab5e67e2e360a83d3297d31c51a18.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

Candidate claim set:

```text
1000.000 best of 5 runs; adjusted 200.640 ± 554.845 (95% CI, 5 completed, 0 failed); plan 68447c3a (1 of 1 in repo); ledger 5c5d0a53; tallylock check
```
