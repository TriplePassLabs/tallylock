## TallyLock release check: blocked.

This check could not compare the two receipt files, so it does not say whether anything got worse.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| score | not compared |  |  | 0 |

- Blocked: `candidate_no_lock`. The candidate holds plain scores, and a plain score does not say which way is better. To compare it, pass --score-direction higher or lower. To see the cases that broke as well, record the results under a lock: tallylock lock new.

Candidate: plan afb5e1c6 at commit c0c0c0c0, no lock; 4 runs, 4 completed, 0 failed; file SHA-256 1441adccccc353dddefc723faa549f7d6ad9155bfedd221fef66bbf9bf0dcb96.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

Candidate claim set:

```text
0.710 best of 4 runs; adjusted 0.700 ± 0.013 (95% CI, 4 completed, 0 failed); plan afb5e1c6 (1 of 1 in repo); ledger f77752f2; tallylock check
```
