## TallyLock release check: blocked, worse.

This check compared the claims in two receipt files under the locked rules. At least one claim was worse than the baseline by more than run-to-run noise.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | worse | 92.9%, worst 92.9% | 100.0%, worst 100.0% | 0 |
| cost per finished task | unknown | at least 0.001000, worst at least 0.001000 | 0.001000, worst 0.001000 | 0 |
| human intervention rate | worse | 7.1%, worst 7.1% | 0.0%, worst 0.0% | 0 |

- Blocked: `claim_worse`. The pass rate fell from 100.0% to 92.9%. That is more than run-to-run noise: with nothing changed, a drop this large shows up at most 4 times in 1,000. 1 of 14 cases passed every baseline run and no candidate run. 1 case has no result in any candidate run. Was it taken out of the eval? Then write a new lock, but first check whether anything else got worse: a new lock would hide it.
- Blocked: `claim_unknown`. The cost per finished task could not be compared with the baseline's: the candidate's cost is only a lower bound, because some tasks have no recorded cost.
- Blocked: `claim_worse`. The human intervention rate rose from 0.0% to 7.1%. That is more than run-to-run noise: with nothing changed, a rise this large shows up at most 4 times in 1,000. 1 of 14 cases needed a human in no baseline run and in every candidate run.
- Note: `identical_case_results`. 4 candidate attempts have the same case results as an earlier attempt of the candidate plan.

Broken case (1). It passed every baseline run and no candidate run:
- `case-001`: no result in any candidate run

Case that now always needs a human (1). It needed one in no baseline run and in every candidate run:
- `case-001`: no result in any candidate run

What this check could see: it would usually notice if 1 case broke, out of the 14 that passed every baseline run, or if 1 case needed a human in every candidate run, out of the 14 that needed none in any baseline run. A drop of the pass rate under 11.5 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 4.0 points. A rise of the human intervention rate under 15.8 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 5.0 points.

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 6a48d5d86642e5971e53c26790924115fbc93f2145567d71ea37b76f3c925320; plan f7f3454e at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.

Candidate: plan 463363fb at commit c0c0c0c0, set `golden set`, lock 842b2f6f; 5 runs, 5 completed, 0 failed; file SHA-256 f5610ec1db688fd1cede1cf098e8625121947c30526e79c532950b7913340cc7.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.929 mean ± 0.000 (95% CI), worst 0.929; 65 of 70 case runs passed, 0 errors, 5 missing; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 842b2f6f (14 cases); plan 463363fb (1 of 1 in repo); ledger 7dd5602a; tallylock check | cost per finished task at least 0.001000 USD as declared, worst at least 0.001000 USD as declared; total at least 0.065000 USD as declared, 65 finished of 70 case runs, 5 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 842b2f6f (14 cases); plan 463363fb (1 of 1 in repo); ledger 7dd5602a; tallylock check | human intervention rate 0.071 (5 of 70 case runs, 5 of them missing, 0 interventions), worst 0.071; rule f021c164; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 842b2f6f (14 cases); plan 463363fb (1 of 1 in repo); ledger 7dd5602a; tallylock check
```
