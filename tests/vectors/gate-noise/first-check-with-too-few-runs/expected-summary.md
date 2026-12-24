## TallyLock release check: passed.

This check did not compare claims with a baseline, so it does not say whether any claim got worse.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | not compared | 96.9%, worst 93.8% |  | none |
| cost per finished task | not compared | 0.001032, worst 0.001067 |  | none |
| human intervention rate | not compared | 0.0%, worst 0.0% |  | none |

- Warning: `no_baseline`. There is no receipt recorded by this repository's own run on main for this gate, so nothing was compared.
- Warning: `few_results`. There are only 2 candidate runs, and an answer needs at least 3 on each side. Record 5 runs of each version.

Candidate: plan feb0eea5 at commit c0c0c0c0, set `golden set`, lock 0c93914c; 2 runs, 2 completed, 0 failed; file SHA-256 e9068d55204a91c0ee23bb98c6b798db6383b8c761e0425ae8f191bc34882457.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `not used by this check`. This run was not stored. A re-run of this check in another workflow run would not see it.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 2 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.969 mean ± 0.398 (95% CI), worst 0.938; 31 of 32 case runs passed, 0 errors, 0 missing; 2 runs, 2 completed, 0 failed; via deepeval-test-run-v1; lock 0c93914c (16 cases); plan feb0eea5 (1 of 1 in repo); ledger fb98a22b; tallylock check | cost per finished task 0.001032 USD as declared, worst 0.001067 USD as declared; total 0.032000 USD as declared, 31 finished of 32 case runs, 0 with unknown cost; scope task; 2 runs, 2 completed, 0 failed; via deepeval-test-run-v1; lock 0c93914c (16 cases); plan feb0eea5 (1 of 1 in repo); ledger fb98a22b; tallylock check | human intervention rate 0.000 (0 of 32 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 2 runs, 2 completed, 0 failed; via deepeval-test-run-v1; lock 0c93914c (16 cases); plan feb0eea5 (1 of 1 in repo); ledger fb98a22b; tallylock check
```
