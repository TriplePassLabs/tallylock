## TallyLock release check: passed.

This check did not compare claims with a baseline, so it does not say whether any claim got worse.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| score | not compared | 0.988, worst 0.988 |  | 0 |

- Warning: `no_baseline`. There is no receipt recorded by this repository's own run on main for this gate, so nothing was compared.

Candidate: plan 68447c3a at commit c0c0c0c0, no lock; 5 runs, 5 completed, 0 failed; file SHA-256 d1b51981b6d44b558e4af3c7ae73767a4461b342bd10b3fcb0c57d97b87705d4.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `not used by this check`. This run was not stored. A re-run of this check in another workflow run would not see it.

Run `101`, attempt `1` (declared).

Candidate claim set:

```text
0.988 best of 5 runs; adjusted 0.988 ± 0.000 (95% CI, 5 completed, 0 failed); plan 68447c3a (1 of 1 in repo); ledger 269a775d; tallylock check
```
