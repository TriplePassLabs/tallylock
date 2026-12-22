## TallyLock release check: blocked, not enough runs.

This check compared the claims in two receipt files under the locked rules: at least one was worse than the baseline by more than run-to-run noise, could not be compared, or the check did not complete.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | not enough runs | 0.850, worst 0.850 | 0.950, worst 0.950 | 0 |
| cost per finished task | not enough runs | 0.001176, worst 0.001176 | 0.001053, worst 0.001053 | 0% |
| human intervention rate | not enough runs | 0.000, worst 0.000 | 0.000, worst 0.000 | 0 |

- Blocked: `too_few_runs`. Too few runs to judge: the baseline has 1 completed run and the candidate has 1, and each side needs at least 3. Record 5 runs a side.

Possibly broken cases (3). They passed every baseline run and no candidate run, which chance can do with this many runs:
- `case-001`
- `case-002`
- `case-003`

1 case failed every baseline run and passed every candidate run:
- `case-004`

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 579bb86877d64326be3f8efcb6fefee6eabbe8a1e6bbffad970f9827efe22db4; plan d40621dc at commit b0b0b0b0; 1 run, 1 completed, 0 failed.

Candidate: plan fac8f9e6 at commit c0c0c0c0, set `golden set`, lock afd1da46; 1 run, 1 completed, 0 failed; file SHA-256 391fdfe9c9105fdc0d56b235e6cb5c41f455045fa31ffbcdf481c43e7538392a.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds the 1 attempt this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.850 mean (no interval), worst 0.850; 17 of 20 case runs passed, 0 errors, 0 missing; 1 runs, 1 completed, 0 failed; via deepeval-test-run-v1; lock afd1da46 (20 cases); plan fac8f9e6 (1 of 1 in repo); ledger 045e3e86; tallylock check | cost per finished task 0.001176 USD as declared, worst 0.001176 USD as declared; total 0.020000 USD as declared, 17 finished of 20 case runs, 0 with unknown cost; scope task; 1 runs, 1 completed, 0 failed; via deepeval-test-run-v1; lock afd1da46 (20 cases); plan fac8f9e6 (1 of 1 in repo); ledger 045e3e86; tallylock check | human intervention rate 0.000 (0 of 20 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 1 runs, 1 completed, 0 failed; via deepeval-test-run-v1; lock afd1da46 (20 cases); plan fac8f9e6 (1 of 1 in repo); ledger 045e3e86; tallylock check
```
