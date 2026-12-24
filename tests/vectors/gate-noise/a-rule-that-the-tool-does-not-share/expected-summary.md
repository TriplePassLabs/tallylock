## TallyLock release check: passed, no clear change.

This check compared the claims in two receipt files under the locked rules. Nothing it tested was shown to be worse than the baseline by more than run-to-run noise and the tolerance. That is not proof that nothing got worse: read what the check could have seen. It treats the recorded runs as independent of each other.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | not worse | 95.0%, worst 95.0% | 95.0%, worst 95.0% | 0 |
| cost per finished task | not worse | 0.001053, worst 0.001053 | 0.001053, worst 0.001053 | 0 |
| human intervention rate | not worse | 0.0%, worst 0.0% | 0.0%, worst 0.0% | 0 |

- Note: `tool_disagrees`. In 1 case your lock says fail and DeepEval says pass, in every candidate run: `case-001`. The pass rule of your lock decides. A new lock without --pass-rule takes DeepEval's own verdict.
- Note: `identical_to_baseline`. 5 candidate runs gave the same results as a baseline run, case by case. That is normal when most cases give the same answer every time. If it surprises you, check that the new version really ran and wrote a new results file.
- Note: `identical_case_results`. 4 candidate attempts have the same case results as an earlier attempt of the candidate plan.

No case broke. 19 of 20 cases passed every baseline run, and each of them passed every candidate run too.

What this check could see: it would usually notice if 1 case broke, out of the 19 that passed every baseline run, or if 1 case needed a human in every candidate run, out of the 20 that needed none in any baseline run. A drop of the pass rate under 6.0 points can look like noise when it is spread over many cases. More runs find smaller drops: with 20 runs of each version the limit would be about 1.5 points. A rise of the human intervention rate under 9.0 points can look like noise when it is spread over many cases. More runs find smaller rises: with 20 runs of each version the limit would be about 2.3 points.

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 1b92264f7b96a4e86565326446283438913f0acdf9ab36adf19827edb1cf3079; plan 8ea8260f at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.

Candidate: plan 122d2ab2 at commit c0c0c0c0, set `golden set`, lock 5942b853; 5 runs, 5 completed, 0 failed; file SHA-256 d306b9c208e7256df5383281c52bb8da780d27a32189b0be137f8997ea80c4c4.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.950 mean ± 0.000 (95% CI), worst 0.950; 95 of 100 case runs passed, 0 errors, 0 missing; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v2; lock 5942b853 (20 cases); plan 122d2ab2 (1 of 1 in repo); ledger 631d4182; tallylock check | cost per finished task 0.001053 USD as declared, worst 0.001053 USD as declared; total 0.100000 USD as declared, 95 finished of 100 case runs, 0 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v2; lock 5942b853 (20 cases); plan 122d2ab2 (1 of 1 in repo); ledger 631d4182; tallylock check | human intervention rate 0.000 (0 of 100 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v2; lock 5942b853 (20 cases); plan 122d2ab2 (1 of 1 in repo); ledger 631d4182; tallylock check
```
