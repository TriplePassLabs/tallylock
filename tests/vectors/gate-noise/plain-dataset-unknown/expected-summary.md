## TallyLock release check: passed, no clear change.

This check compared the plain scores in two receipt files with the direction and tolerance the policy sets. Nothing it tested was shown to be worse than the baseline by more than run-to-run noise and the tolerance. That is not proof that nothing got worse: read what the check could have seen. It treats the recorded runs as independent of each other.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| score | not worse | 0.900, worst 0.890 | 0.900, worst 0.890 | 0 |

- Warning: `dataset_unknown`. TallyLock was not told which test set was used, so it cannot see if it changed. Record it with tallylock run --dataset FILE.
- Note: `setup_differs`. Also different, and taken as the change under test: code version.

What this check could see: it would notice if the score fell by more than 0.012.
Five runs a side can see smaller changes than three.

Baseline: receipt file from release v1.3.0, immutable; file SHA-256 10b31d1afe4b943647a2b04822baca7022036a205db980afc0e8c119a410d2c1; plan 5b30f9d8 at commit b0b0b0b0; 4 runs, 4 completed, 0 failed.

Candidate: plan 8002fa33 at commit c0c0c0c0, no lock; 4 runs, 4 completed, 0 failed; file SHA-256 4f28870f704584ad89adb7c82c2d4f13f3cefc29c544d67d07b8b2f8f69c75c5.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): branch, redacted.

Run 101, attempt 1 (declared).

Candidate claim set:

```text
0.910 best of 4 runs; adjusted 0.900 ± 0.013 (95% CI, 4 completed, 0 failed); plan 8002fa33 (1 of 1 in repo); ledger 84b38fc9; tallylock check
```
