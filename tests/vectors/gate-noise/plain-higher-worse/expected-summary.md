## TallyLock release check: blocked, worse.

This check compared the plain scores in two receipt files with the direction and tolerance the policy sets: at least one was worse than the baseline by more than run-to-run noise, could not be compared, or the check did not complete.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| score | worse | 0.700, worst 0.690 | 0.900, worst 0.890 | 0 |

- Note: `setup_differs`. Also different, and taken as the change under test: code version.
- Blocked: `claim_worse`. The score fell from 0.900 to 0.700. That is more than run-to-run noise: with nothing changed, a drop this large shows up at most 0.01% of the time.

What this check could see: a drop of the score under 0.012 would look like noise.
Five runs a side can see smaller changes than three.

Baseline: receipt file from release v1.3.0, immutable; file SHA-256 dc52e3869599693daf353c0faa669d941b00c6159c1fefbb12ea683bfadb23eb; plan 5b30f9d8 at commit b0b0b0b0; 4 runs, 4 completed, 0 failed.

Candidate: plan afb5e1c6 at commit c0c0c0c0, no lock; 4 runs, 4 completed, 0 failed; file SHA-256 371509a9a82b675f013f3a6653e050d3c3e63e8bd8b32985511765af18703683.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): branch, redacted.

Run 101, attempt 1 (declared).

Candidate claim set:

```text
0.710 best of 4 runs; adjusted 0.700 ± 0.013 (95% CI, 4 completed, 0 failed); plan afb5e1c6 (1 of 1 in repo); ledger f77752f2; tallylock check
```
