## TallyLock release check: blocked, the cost is not known.

This check compared the claims in two receipt files under the locked rules. It could not tell whether at least one claim got worse.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | better | 86.7%, worst 86.7% | 85.3%, worst 83.3% | 0 |
| cost per finished task | unknown | at least 0.001061, worst at least 0.001115 | at least 0.001109, worst at least 0.001160 | 0 |
| human intervention rate | unclear | 8.0%, worst 10.0% | 5.3%, worst 6.7% | 0 |

- Blocked: `claim_unknown`. The cost per finished task could not be compared with the baseline's: the baseline's cost is only a lower bound, because some tasks have no recorded cost.
- Warning: `claim_unclear`. The human intervention rate rose from 5.3% to 8.0%. This check cannot tell it from noise: with nothing changed, a rise this large shows up as often as 20 times in 100. 1 case has no result in any candidate run. Was it taken out of the eval? Then write a new lock, but first check whether anything else got worse: a new lock would hide it.
- Note: `identical_case_results`. 2 candidate attempts have the same case results as an earlier attempt of the candidate plan.

Possibly broken case (1). It passed every baseline run and no candidate run, which chance can do with this many runs:
- `case-002`: an error or no result in every candidate run

1 case failed every baseline run and passed every candidate run:
- `case-006`

1 case had an error or no result in every baseline run and passed every candidate run:
- `case-001`

Case that now always needs a human (1). It needed one in no baseline run and in every candidate run, which chance can do with this many runs:
- `case-005`: no result in any candidate run

Other cases that needed a human more often (2). The largest moves come first, and one case alone can also move by chance:
- `case-003`: 0 of 5 runs before, 4 of 5 now (only errors or no result)
- `case-002`: 0 of 5 runs before, 3 of 5 now (only errors or no result)

1 case had no result in any baseline run and needed a human in no candidate run:
- `case-004`

7 of 142 baseline results are errors and count as failed.
8 of 138 candidate results are errors and count as failed.

What this check could see: it would usually notice if 2 cases broke, out of the 25 that passed every baseline run, or if 2 cases needed a human in every candidate run, out of the 28 that needed none in any baseline run. A drop of the pass rate under 6.7 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 2.9 points. A rise of the human intervention rate under 10.0 points can look like noise when it is spread over many cases, and the rise here, 2.7 points, is under that. With 20 runs of each version the limit would be about 4.0 points.

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 6d817cafae6e6d103169462acca7eee98e659f217306bc59e888e48d37fad93d; plan 374375e3 at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.

Candidate: plan d291afba at commit c0c0c0c0, set `golden set`, lock 4bfa3ecc; 5 runs, 5 completed, 0 failed; file SHA-256 ec29ce581ce316eb227b4ab97483f6a967414846f0280b37b062c82bec3b2d8d.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.867 mean ± 0.000 (95% CI), worst 0.867; 130 of 150 case runs passed, 8 errors, 12 missing; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 4bfa3ecc (30 cases); plan d291afba (1 of 1 in repo); ledger 3b4667f5; tallylock check | cost per finished task at least 0.001061 USD as declared, worst at least 0.001115 USD as declared; total at least 0.138000 USD as declared, 130 finished of 150 case runs, 12 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 4bfa3ecc (30 cases); plan d291afba (1 of 1 in repo); ledger 3b4667f5; tallylock check | human intervention rate 0.080 (12 of 150 case runs, 12 of them missing, 0 interventions), worst 0.100; rule f021c164; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 4bfa3ecc (30 cases); plan d291afba (1 of 1 in repo); ledger 3b4667f5; tallylock check
```
