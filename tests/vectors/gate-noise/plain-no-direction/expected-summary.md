## TallyLock release check: blocked.

This check compared the claims in two receipt files under the locked rules: at least one was worse than the baseline by more than run-to-run noise, could not be compared, or the check did not complete.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| score | not compared |  |  | 0 |

- Blocked: `candidate_no_lock`. The candidate plan has no lock, so there is no rule for worse. Import the results under a lock \(tallylock lock new\), or pass --score-direction higher or lower to compare its plain score.

Candidate: plan afb5e1c6 at commit c0c0c0c0, no lock; 4 runs, 4 completed, 0 failed; file SHA-256 2f7a82d01eca17963b6a7c1ff6c4be3a1d092c3db1cf89df57b9807ac69b044a.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): branch, redacted.

Run 101, attempt 1 (declared).

Candidate claim set:

```text
0.710 best of 4 runs; adjusted 0.700 ± 0.013 (95% CI, 4 completed, 0 failed); plan afb5e1c6 (1 of 1 in repo); ledger f77752f2; tallylock check
```
