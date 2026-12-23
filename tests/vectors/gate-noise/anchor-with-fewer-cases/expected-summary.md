## TallyLock release check: passed, no clear change.

This check compared the claims in two receipt files under the locked rules. Nothing it tested was shown to be worse than the baseline by more than run-to-run noise and the tolerance. That is not proof that nothing got worse: read what the check could have seen. It treats the recorded runs as independent of each other.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | not worse | 0.865, worst 0.806 | 0.865, worst 0.806 | 0 |
| cost per finished task | not worse | 0.001157, worst 0.001240 | 0.001157, worst 0.001240 | 0% |
| human intervention rate | not worse | 0.000, worst 0.000 | 0.000, worst 0.000 | 0 |

- Note: `identical_to_baseline`. 4 candidate runs gave the same results as a baseline run, case by case. That is normal when most cases give the same answer every time. If it surprises you, check that the new version really ran and wrote a new results file.
- Note: `identical_case_results`. 1 candidate attempt has the same case results as an earlier attempt of the candidate plan.
- Note: `anchor_cases_added`. 1 case is new in the candidate's lock and passed 5 of 5 times. The anchor does not have it, so it was not compared there.
- Note: `anchor_identical_to_baseline`. 4 candidate runs gave the same results as an anchor run, case by case. That is normal when most cases give the same answer every time. If it surprises you, check that the new version really ran and wrote a new results file.

No case broke against the baseline. 22 of 31 cases passed every baseline run, and each of them passed every candidate run too.

What this check could see: it would usually notice if 1 of 31 cases that always passed broke, or if 1 of 31 cases that never needed a human now always needed one, and a rise of the cost per finished task under 0.000218 USD would look like noise.

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 8fff578ebefbd70d1c724d83ffd47a5005a4d7ea5bace2bfc8ca4017336002f7; plan 9639a60d at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.

Candidate: plan 1b2dae58 at commit c0c0c0c0, set `golden set`, lock 17dd3c78; 5 runs, 5 completed, 0 failed; file SHA-256 f3fec455cdd2233c0fe3c8ad267ab2ecc38c6e7ed5ba755c05ef7dac4a2e16b5.

0 earlier plans since the baseline, 0 blocked.

Anchor: the anchor release, plan e8d26778: pass rate not worse, cost per finished task not worse, human intervention rate not worse.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.865 mean ± 0.108 (95% CI), worst 0.806; 134 of 155 case runs passed, 0 errors, 0 missing; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 17dd3c78 (31 cases); plan 1b2dae58 (1 of 1 in repo); ledger 94e128f5; tallylock check | cost per finished task 0.001157 USD as declared, worst 0.001240 USD as declared; total 0.155000 USD as declared, 134 finished of 155 case runs, 0 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 17dd3c78 (31 cases); plan 1b2dae58 (1 of 1 in repo); ledger 94e128f5; tallylock check | human intervention rate 0.000 (0 of 155 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 17dd3c78 (31 cases); plan 1b2dae58 (1 of 1 in repo); ledger 94e128f5; tallylock check
```
