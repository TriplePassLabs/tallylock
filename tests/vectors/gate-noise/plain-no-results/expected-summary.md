## TallyLock release check: blocked, no results from any of the 5 candidate runs.

One side has too few results that can be compared, so this check does not say whether anything got worse.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| score | not compared |  |  | 0 |

- Blocked: `no_results`. None of the 5 candidate runs gave results, so there is nothing to compare. In 5 of 5 candidate runs, the command ended with exit code 1.

An eval that prints its score must end with exit code 0, also when cases fail.

Next: open the log of this check. It says what was wrong in each run that it made. These runs stay in the stored record when the workflow runs again, so repair it and make a new commit.

Candidate: plan 68447c3a at commit c0c0c0c0, no lock; 5 runs, 0 completed, 5 failed; file SHA-256 45114b5ad17c2e8539fd3ee74bd51ada3ca999c7c483f21fa22c6607ffd8fa86.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

Candidate claim set:

```text
unscored best of 5 runs; adjusted unscored (no interval, 0 completed, 5 failed); plan 68447c3a (1 of 1 in repo); ledger 83a7be0a; tallylock check
```
