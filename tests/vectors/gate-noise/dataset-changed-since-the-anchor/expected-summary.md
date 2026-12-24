## TallyLock release check: passed, no clear change.

This check compared the claims in two receipt files under the locked rules. Nothing it tested was shown to be worse than the baseline by more than run-to-run noise and the tolerance. That is not proof that nothing got worse: read what the check could have seen. It treats the recorded runs as independent of each other.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | not worse | 100.0%, worst 100.0% | 100.0%, worst 100.0% | 0 |
| cost per finished task | not worse | 0.001000, worst 0.001000 | 0.001000, worst 0.001000 | 0 |
| human intervention rate | not worse | 0.0%, worst 0.0% | 0.0%, worst 0.0% | 0 |

- Note: `identical_to_baseline`. 5 candidate runs gave the same results as a baseline run, case by case. That is normal when most cases give the same answer every time. If it surprises you, check that the new version really ran and wrote a new results file.
- Note: `identical_case_results`. 4 candidate attempts have the same case results as an earlier attempt of the candidate plan.
- Note: `anchor_dataset_changed`. The dataset file that the runs recorded is not the same in the anchor. The lock fixes which cases count, not what stands in that file.

No case broke against the baseline. All 14 cases passed every run on both sides.

What this check could see: it would usually notice if 1 case broke, out of the 14 that passed every baseline run, or if 1 case needed a human in every candidate run, out of the 14 that needed none in any baseline run. A drop of the pass rate under 8.6 points can look like noise when it is spread over many cases. More runs find smaller drops: with 20 runs of each version the limit would be about 2.2 points. A rise of the human intervention rate under 12.9 points can look like noise when it is spread over many cases. More runs find smaller rises: with 20 runs of each version the limit would be about 3.3 points.

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 687f081c848e73ff3fd76a9d232701033ed1b298649d2cc33090603a2a5aa87a; plan 23414039 at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.

Candidate: plan 697cdd97 at commit c0c0c0c0, set `golden set`, lock 842b2f6f; 5 runs, 5 completed, 0 failed; file SHA-256 261885264b9258b91031c972849d02943909e4c980e3ac1f9e49fe8d5bfe2499.

0 earlier plans since the baseline, 0 blocked.

Anchor: the anchor release, plan 76fecabc: pass rate not worse, cost per finished task not worse, human intervention rate not worse.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 1.000 mean ± 0.000 (95% CI), worst 1.000; 70 of 70 case runs passed, 0 errors, 0 missing; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 842b2f6f (14 cases); plan 697cdd97 (1 of 1 in repo); ledger e607fdb0; tallylock check | cost per finished task 0.001000 USD as declared, worst 0.001000 USD as declared; total 0.070000 USD as declared, 70 finished of 70 case runs, 0 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 842b2f6f (14 cases); plan 697cdd97 (1 of 1 in repo); ledger e607fdb0; tallylock check | human intervention rate 0.000 (0 of 70 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 842b2f6f (14 cases); plan 697cdd97 (1 of 1 in repo); ledger e607fdb0; tallylock check
```
