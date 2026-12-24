## TallyLock release check: passed, the baseline runs disagree with each other.

This check compared the claims in two receipt files under the locked rules. Nothing it tested was shown to be worse than the baseline by more than run-to-run noise and the tolerance. That is not proof that nothing got worse: read what the check could have seen. It treats the recorded runs as independent of each other.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | unclear | 91.8%, worst 87.0% | 84.8%, worst 24.0% | 0 |
| cost per finished task | not enough runs | 0.001089, worst 0.001149 | 0.001179, worst 0.004167 | 0 |
| human intervention rate | not worse | 0.0%, worst 0.0% | 0.0%, worst 0.0% | 0 |

- Warning: `claim_unclear`. The pass rate rose from 84.8% to 91.8%, but run 3 of the baseline pulls its average down.
- Warning: `runs_disagree`. Run 3 of the baseline is far below its other runs. Without it, this comparison would say that the pass rate got worse. Check that run, or record the baseline again.
- Warning: `too_few_runs`. This check is too weak to say that the cost per finished task held. That is not a finding that it got worse. The runs differ so much that a rise of 0.002918 USD would look like noise. Record more runs.

5 of 6 baseline runs gave results. In 1 of 6 baseline runs, the results file `export.json` had no result for any case in the lock.

Cases that passed less often (15). The largest moves come first, and one case alone can also move by chance:
- `case-007`: 5 of 5 runs before, 2 of 5 now
- `case-030`: 4 of 5 runs before, 1 of 5 now
- `case-008`: 5 of 5 runs before, 3 of 5 now
- `case-009`: 5 of 5 runs before, 3 of 5 now
- `case-016`: 4 of 5 runs before, 2 of 5 now
- `case-022`: 4 of 5 runs before, 2 of 5 now
- `case-024`: 4 of 5 runs before, 2 of 5 now
- `case-028`: 4 of 5 runs before, 2 of 5 now
- `case-001`: 4 of 5 runs before, 3 of 5 now
- `case-006`: 5 of 5 runs before, 4 of 5 now
- `case-010`: 5 of 5 runs before, 4 of 5 now
- `case-013`: 4 of 5 runs before, 3 of 5 now
- `case-017`: 5 of 5 runs before, 4 of 5 now
- `case-018`: 4 of 5 runs before, 3 of 5 now
- `case-023`: 4 of 5 runs before, 3 of 5 now

What this check could see: it would usually notice if 1 case broke, out of the 24 that passed every baseline run, or if 1 case needed a human in every candidate run, out of the 100 that needed none in any baseline run, and a rise of the cost per finished task under 0.002918 USD would look like noise. A drop of the pass rate under 4.8 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 2.2 points. A rise of the human intervention rate under 1.8 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 0.5 points.

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 d713aa0e5a3ca36f28a84b9da085d32979ab3ff10ca63195726eb584e02e9bda; plan cbac73c6 at commit b0b0b0b0; 6 runs, 5 completed, 1 failed.

Candidate: plan 14a27673 at commit c0c0c0c0, set `golden set`, lock 3f90e18b; 5 runs, 5 completed, 0 failed; file SHA-256 3fa83fe205cc6cca8aca71ff0c54c2182910a143c0bc99e4cd46752ff8b60a94.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.918 mean ± 0.045 (95% CI), worst 0.870; 459 of 500 case runs passed, 0 errors, 0 missing; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 3f90e18b (100 cases); plan 14a27673 (1 of 1 in repo); ledger f841e035; tallylock check | cost per finished task 0.001089 USD as declared, worst 0.001149 USD as declared; total 0.500000 USD as declared, 459 finished of 500 case runs, 0 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 3f90e18b (100 cases); plan 14a27673 (1 of 1 in repo); ledger f841e035; tallylock check | human intervention rate 0.000 (0 of 500 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 3f90e18b (100 cases); plan 14a27673 (1 of 1 in repo); ledger f841e035; tallylock check
```
