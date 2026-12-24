## TallyLock release check: blocked, no results from any of the 5 candidate runs.

One side has too few results that can be compared, so this check does not say whether anything got worse.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| score | not compared |  |  | 0 |

- Blocked: `no_results`. None of the 5 candidate runs gave results, so there is nothing to compare. In 5 of 5 candidate runs, the command gave no score that TallyLock can read.

Let your eval print its score on a line of its own, for example `tallylock: score=0.74`. A score is 0 or more.

Next: open the log of this check. It says for each run what was wrong. Repair it and push again, or run the workflow again if it was an outage.

Candidate: plan 68447c3a at commit c0c0c0c0, no lock; 5 runs, 5 completed, 0 failed; file SHA-256 92d5cea2da3ae792ab1afa4839d2f388f9a9a01923de2b23e041ea6cdd3d953b.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `not used by this check`. This run was not stored. A re-run of this check in another workflow run would not see it.

Run `101`, attempt `1` (declared).

Candidate claim set:

```text
unscored best of 5 runs; adjusted unscored (no interval, 5 completed, 0 failed, 5 unscored); plan 68447c3a (1 of 1 in repo); ledger eca43e0e; tallylock check
```
