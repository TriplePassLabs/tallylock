## TallyLock release check: passed, no clear change.

Warning: `anchor_errors`. 14 of 70 anchor results are errors and count as failed, so the anchor may look worse than it was.

This check compared the claims in two receipt files under the locked rules. Nothing it tested was shown to be worse than the baseline by more than run-to-run noise and the tolerance. That is not proof that nothing got worse: read what the check could have seen. It treats the recorded runs as independent of each other.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | not worse | 100.0%, worst 100.0% | 100.0%, worst 100.0% | 0 |
| cost per finished task | not worse | 0.001000, worst 0.001000 | 0.001000, worst 0.001000 | 0 |
| human intervention rate | not worse | 0.0%, worst 0.0% | 0.0%, worst 0.0% | 0 |

- Warning: `anchor_too_few_runs`. Compared with the anchor: This check is too weak to say that the cost per finished task held. That is not a finding that it got worse. The runs differ so much that a rise of 0.001128 USD would look like noise. Record more runs.
- Note: `identical_to_baseline`. 5 candidate runs gave the same results as a baseline run, case by case. That is normal when most cases give the same answer every time. If it surprises you, check that the new version really ran and wrote a new results file.
- Note: `identical_case_results`. 4 candidate attempts have the same case results as an earlier attempt of the candidate plan.

No case broke against the baseline. All 14 cases passed every run on both sides.

What this check could see: it would usually notice if 1 case broke, out of the 14 that passed every baseline run, or if 1 case needed a human in every candidate run, out of the 14 that needed none in any baseline run. A drop of the pass rate under 8.6 points can look like noise when it is spread over many cases. More runs find smaller drops: with 20 runs of each version the limit would be about 2.2 points. A rise of the human intervention rate under 12.9 points can look like noise when it is spread over many cases. More runs find smaller rises: with 20 runs of each version the limit would be about 3.3 points.

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 dff7bb4f9fd529260104ac0e8a2dd88a0d30ebc094f89f865b060505b78e4709; plan f7f3454e at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.

Candidate: plan 463363fb at commit c0c0c0c0, set `golden set`, lock 842b2f6f; 5 runs, 5 completed, 0 failed; file SHA-256 439b4685622877303efb55191a196c9d86efe41b5f356fdf466201161bdf1ac7.

0 earlier plans since the baseline, 0 blocked.

Anchor: the anchor release, plan 06a61824: pass rate not worse, cost per finished task not enough runs, human intervention rate not worse.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 1.000 mean ± 0.000 (95% CI), worst 1.000; 70 of 70 case runs passed, 0 errors, 0 missing; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 842b2f6f (14 cases); plan 463363fb (1 of 1 in repo); ledger 0609f228; tallylock check | cost per finished task 0.001000 USD as declared, worst 0.001000 USD as declared; total 0.070000 USD as declared, 70 finished of 70 case runs, 0 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 842b2f6f (14 cases); plan 463363fb (1 of 1 in repo); ledger 0609f228; tallylock check | human intervention rate 0.000 (0 of 70 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 842b2f6f (14 cases); plan 463363fb (1 of 1 in repo); ledger 0609f228; tallylock check
```
