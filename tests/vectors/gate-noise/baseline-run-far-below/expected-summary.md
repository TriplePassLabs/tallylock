## TallyLock release check: passed, the baseline runs disagree with each other.

This check compared the claims in two receipt files under the locked rules. Nothing it tested was shown to be worse than the baseline by more than run-to-run noise and the tolerance. That is not proof that nothing got worse: read what the check could have seen. It treats the recorded runs as independent of each other.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | unclear | 90.2%, worst 87.0% | 86.6%, worst 33.0% | 0 |
| cost per finished task | not enough runs | 0.001109, worst 0.001149 | 0.001155, worst 0.003030 | 0 |
| human intervention rate | not worse | 0.0%, worst 0.0% | 0.0%, worst 0.0% | 0 |

- Warning: `claim_unclear`. The pass rate rose from 86.6% to 90.2%, but run 1 of the baseline pulls its average down.
- Warning: `runs_disagree`. Run 1 of the baseline is far below its other runs. Without it, this comparison would say that the pass rate got worse. Check that run, or record the baseline again.
- Warning: `too_few_runs`. This check is too weak to say that the cost per finished task held. That is not a finding that it got worse. The runs differ so much that a rise of 0.001871 USD would look like noise. Record more runs.

Cases that passed less often (21). The largest moves come first, and one case alone can also move by chance:
- `case-001`: 5 of 5 runs before, 2 of 5 now
- `case-010`: 5 of 5 runs before, 2 of 5 now
- `case-017`: 5 of 5 runs before, 2 of 5 now
- `case-009`: 5 of 5 runs before, 3 of 5 now
- `case-011`: 5 of 5 runs before, 3 of 5 now
- `case-013`: 5 of 5 runs before, 3 of 5 now
- `case-026`: 5 of 5 runs before, 3 of 5 now
- `case-030`: 4 of 5 runs before, 2 of 5 now
- `case-002`: 5 of 5 runs before, 4 of 5 now
- `case-005`: 4 of 5 runs before, 3 of 5 now
- `case-006`: 4 of 5 runs before, 3 of 5 now
- `case-007`: 4 of 5 runs before, 3 of 5 now
- `case-008`: 5 of 5 runs before, 4 of 5 now
- `case-012`: 4 of 5 runs before, 3 of 5 now
- `case-014`: 4 of 5 runs before, 3 of 5 now
- `case-015`: 4 of 5 runs before, 3 of 5 now
- `case-021`: 4 of 5 runs before, 3 of 5 now
- `case-022`: 4 of 5 runs before, 3 of 5 now
- `case-023`: 4 of 5 runs before, 3 of 5 now
- `case-024`: 4 of 5 runs before, 3 of 5 now
- `case-027`: 5 of 5 runs before, 4 of 5 now

What this check could see: it would usually notice if 1 case broke, out of the 33 that passed every baseline run, or if 1 case needed a human in every candidate run, out of the 100 that needed none in any baseline run, and a rise of the cost per finished task under 0.001871 USD would look like noise. A drop of the pass rate under 4.8 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 2.2 points. A rise of the human intervention rate under 1.8 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 0.5 points.

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 1d3368497db1994f2b3381f0ba10e819c256578fd59309bfc666ed8976e9d189; plan 4907ad8d at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.

Candidate: plan 14a27673 at commit c0c0c0c0, set `golden set`, lock 3f90e18b; 5 runs, 5 completed, 0 failed; file SHA-256 331deadc6db079abbe7893aaaa2f4bf178904f7dbcccd9c8eb881491d33300b8.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.902 mean ± 0.027 (95% CI), worst 0.870; 451 of 500 case runs passed, 0 errors, 0 missing; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 3f90e18b (100 cases); plan 14a27673 (1 of 1 in repo); ledger 09d589c3; tallylock check | cost per finished task 0.001109 USD as declared, worst 0.001149 USD as declared; total 0.500000 USD as declared, 451 finished of 500 case runs, 0 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 3f90e18b (100 cases); plan 14a27673 (1 of 1 in repo); ledger 09d589c3; tallylock check | human intervention rate 0.000 (0 of 500 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 3f90e18b (100 cases); plan 14a27673 (1 of 1 in repo); ledger 09d589c3; tallylock check
```
