## TallyLock release check: blocked, not enough runs.

This check compared the plain scores in two receipt files with the direction and tolerance the policy sets: at least one was worse than the baseline by more than run-to-run noise, could not be compared, or the check did not complete.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| score | not enough runs | 0.700, worst 0.700 | 0.900, worst 0.890 | 0 |

- Note: `setup_differs`. Also different, and taken as the change under test: code version.
- Blocked: `too_few_runs`. Too few runs to judge: the baseline has 4 scored runs and the candidate has 1, and each side needs at least 3. Record 5 runs a side.

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 2eb93feef4efc5cf7878b5960d0b917e021f64f73a3e98a2a1c0f83a5b14afd0; plan 5b30f9d8 at commit b0b0b0b0; 4 runs, 4 completed, 0 failed.

Candidate: plan 5493a733 at commit c0c0c0c0, no lock; 1 run, 1 completed, 0 failed; file SHA-256 af965cfd9750159b9d7f3e6d1a1735d09a4e6a71e3f30071563b4dbe21444de3.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

Candidate claim set:

```text
0.700 best of 1 runs; adjusted 0.700 (no interval, 1 completed, 0 failed); plan 5493a733 (1 of 1 in repo); ledger 4bb75e9c; tallylock check
```
