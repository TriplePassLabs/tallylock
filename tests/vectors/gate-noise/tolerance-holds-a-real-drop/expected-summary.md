## TallyLock release check: passed, a real drop, inside your tolerance.

This check compared the claims in two receipt files under the locked rules. It found a real change for the worse, but not by more than the tolerance, and cases that got worse. Read the reasons, and what the check could have seen. It treats the recorded runs as independent of each other.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | not worse | 67.3%, worst 63.3% | 90.7%, worst 86.7% | 0.25 \(25.0 points\) |
| cost per finished task | not worse | 0.001485, worst 0.001579 | 0.001103, worst 0.001154 | 0.5 \(50% of the cost\) |
| human intervention rate | not worse | 0.0%, worst 0.0% | 0.0%, worst 0.0% | 0 |

- Warning: `cases_broken`. 4 of 30 cases passed every baseline run and no candidate run, more than chance explains. The pass rate fell by no more than the tolerance of 0.25 \(25.0 points\), so this is a warning and not a block. Look at these cases.
- Note: `drop_within_tolerance`. The pass rate fell from 90.7% to 67.3%. This is a real drop, more than chance explains, but inside the tolerance of 0.25 \(25.0 points\).
- Note: `drop_within_tolerance`. The cost per finished task rose from 0.001103 to 0.001485 USD. This is a real rise, more than chance explains, but inside the tolerance of 0.5 \(50% of the cost\).

Broken cases (4). They passed every baseline run and no candidate run:
- `case-001`
- `case-002`
- `case-003`
- `case-004`

What this check could see: it would usually notice if 1 case broke, out of the 24 that passed every baseline run, or if 1 case needed a human in every candidate run, out of the 30 that needed none in any baseline run, and a rise of the cost per finished task under 0.000239 USD would look like noise. A drop of the pass rate under 10.0 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 4.5 points. A rise of the human intervention rate under 6.0 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 1.5 points.

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 9198d5fb901e20f965bf2a6640d51fc46421a7505c02fd63b3e0761b82426f0d; plan be3eb684 at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.

Candidate: plan e8ab8558 at commit c0c0c0c0, set `golden set`, lock 227c031f; 5 runs, 5 completed, 0 failed; file SHA-256 e2053b6ab6018f09cda3027e9c18521519dc16bbc335c00246e4b7d0d3f82114.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.673 mean ± 0.075 (95% CI), worst 0.633; 101 of 150 case runs passed, 0 errors, 0 missing; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 227c031f (30 cases); plan e8ab8558 (1 of 1 in repo); ledger 5f684cd3; tallylock check | cost per finished task 0.001485 USD as declared, worst 0.001579 USD as declared; total 0.150000 USD as declared, 101 finished of 150 case runs, 0 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 227c031f (30 cases); plan e8ab8558 (1 of 1 in repo); ledger 5f684cd3; tallylock check | human intervention rate 0.000 (0 of 150 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 227c031f (30 cases); plan e8ab8558 (1 of 1 in repo); ledger 5f684cd3; tallylock check
```
