## TallyLock release check: blocked, no clear change.

This check compared the claims in two receipt files under the locked rules: at least one was worse than the baseline by more than run-to-run noise, could not be compared, or the check did not complete.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | not worse | 1.000, worst 1.000 | 1.000, worst 1.000 | 0 |
| cost per finished task | unknown | 0.002000, worst 0.002100 | at least 0.001975, worst at least 0.002100 | 0% |
| human intervention rate | not worse | 0.000, worst 0.000 | 0.000, worst 0.000 | 0 |

- Warning: `identical_to_baseline`. 4 candidate attempts have the same verdict, cost and intervention columns as a baseline attempt.
- Warning: `identical_case_results`. 1 candidate attempt has the same case results as an earlier attempt of the candidate plan.
- Blocked: `claim_unknown`. The cost per finished task could not be compared with the baseline's: the baseline's cost is only a lower bound, because some tasks have no recorded cost.

What this check could see: it would notice if about 1 of 20 cases that always passed broke, or if the cost per finished task rose by more than 0.000322 USD, or if about 2 of 20 cases that never needed a human started to need one.
Five runs a side can see smaller changes than three.

Baseline: receipt file from release v1.3.0, immutable; file SHA-256 3811d122daaacaf96bc7074d21d60997bf1a5d3c22b2d2b4dcb84dde7dfc8aa5; plan 4943309e at commit b0b0b0b0; 4 runs, 4 completed, 0 failed.

Candidate: plan 3ff0b35a at commit c0c0c0c0, set golden set, lock afd1da46; 4 runs, 4 completed, 0 failed; file SHA-256 15d082d1a55726c6e095a4cf0878381eb4e2b82f53e188e3c6ebc2a1f54d0dac.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): branch, redacted.

Run 101, attempt 1 (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 4 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 1.000 mean ± 0.000 (95% CI), worst 1.000; 80 of 80 case runs passed, 0 errors, 0 missing; 4 runs, 4 completed, 0 failed; via deepeval-test-run-v1; lock afd1da46 (20 cases); plan 3ff0b35a (1 of 1 in repo); ledger 06e9df0b; tallylock check | cost per finished task 0.002000 USD as declared, worst 0.002100 USD as declared; total 0.160000 USD as declared, 80 finished of 80 case runs, 0 with unknown cost; scope task; 4 runs, 4 completed, 0 failed; via deepeval-test-run-v1; lock afd1da46 (20 cases); plan 3ff0b35a (1 of 1 in repo); ledger 06e9df0b; tallylock check | human intervention rate 0.000 (0 of 80 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 4 runs, 4 completed, 0 failed; via deepeval-test-run-v1; lock afd1da46 (20 cases); plan 3ff0b35a (1 of 1 in repo); ledger 06e9df0b; tallylock check
```
