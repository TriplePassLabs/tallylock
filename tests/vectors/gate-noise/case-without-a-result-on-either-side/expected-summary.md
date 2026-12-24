## TallyLock release check: blocked, worse.

This check compared the claims in two receipt files under the locked rules. At least one claim was worse than the baseline by more than run-to-run noise.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | worse | 85.7%, worst 85.7% | 92.9%, worst 92.9% | 0 |
| cost per finished task | unknown | at least 0.001083, worst at least 0.001083 | at least 0.001000, worst at least 0.001000 | 0 |
| human intervention rate | not worse | 7.1%, worst 7.1% | 7.1%, worst 7.1% | 0 |

- Blocked: `claim_worse`. The pass rate fell from 92.9% to 85.7%. That is more than run-to-run noise: with nothing changed, a drop this large shows up at most 4 times in 1,000. 1 of 14 cases passed every baseline run and no candidate run.
- Blocked: `claim_unknown`. The cost per finished task could not be compared with the baseline's: the baseline's cost is only a lower bound, because some tasks have no recorded cost.
- Note: `identical_case_results`. 4 candidate attempts have the same case results as an earlier attempt of the candidate plan.

Broken case (1). It passed every baseline run and no candidate run:
- `case-002`

What this check could see: it would usually notice if 1 case broke, out of the 13 that passed every baseline run, or if 1 case needed a human in every candidate run, out of the 13 that needed none in any baseline run. A drop of the pass rate under 11.5 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 4.0 points. A rise of the human intervention rate under 12.9 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 3.3 points.

Next: look for the cause in what changed since commit `b0b0b0b0`, or in something outside the code, such as the model itself.

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 7b74b5715257bdba9254ea593dc052a10661bd5d5b5233773de6aff9b4223221; plan f7f3454e at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.

Candidate: plan 463363fb at commit c0c0c0c0, set `golden set`, lock 842b2f6f; 5 runs, 5 completed, 0 failed; file SHA-256 5a33cf3008655cb12dcac871e64d4699afb1ac62f654a36ba49852e80b6a6f96.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.857 mean ± 0.000 (95% CI), worst 0.857; 60 of 70 case runs passed, 0 errors, 5 missing; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 842b2f6f (14 cases); plan 463363fb (1 of 1 in repo); ledger ff0a623a; tallylock check | cost per finished task at least 0.001083 USD as declared, worst at least 0.001083 USD as declared; total at least 0.065000 USD as declared, 60 finished of 70 case runs, 5 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 842b2f6f (14 cases); plan 463363fb (1 of 1 in repo); ledger ff0a623a; tallylock check | human intervention rate 0.071 (5 of 70 case runs, 5 of them missing, 0 interventions), worst 0.071; rule f021c164; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 842b2f6f (14 cases); plan 463363fb (1 of 1 in repo); ledger ff0a623a; tallylock check
```
