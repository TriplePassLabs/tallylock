## TallyLock release check: blocked, worse.

This check compared the plain scores in two receipt files with the direction and tolerance the policy sets. The candidate was worse than the baseline by more than run-to-run noise.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| score | worse | 0.700, worst 0.690 | 0.900, worst 0.890 | 0 |

- Blocked: `claim_worse`. The score fell from 0.900 to 0.700. That is more than run-to-run noise: with nothing changed, a drop this large shows up about 1 time in 10,000.
- Note: `setup_differs`. Also different, and taken as the change under test: code version.

What this check could see: a drop of the score under 0.012 would look like noise. With 16 runs of each version the limit would be about 0.006.
Five runs of each version can see smaller changes than three.

Next: look for the cause in what changed since commit `b0b0b0b0`, or in something outside the code, such as the model itself.

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 77ae8bea950ba1b3b9ce307fc5f14392b073db7d1cde90daa484c39c621c77e8; plan 5b30f9d8 at commit b0b0b0b0; 4 runs, 4 completed, 0 failed.

Candidate: plan afb5e1c6 at commit c0c0c0c0, no lock; 4 runs, 4 completed, 0 failed; file SHA-256 2f7a82d01eca17963b6a7c1ff6c4be3a1d092c3db1cf89df57b9807ac69b044a.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

Candidate claim set:

```text
0.710 best of 4 runs; adjusted 0.700 ± 0.013 (95% CI, 4 completed, 0 failed); plan afb5e1c6 (1 of 1 in repo); ledger f77752f2; tallylock check
```
