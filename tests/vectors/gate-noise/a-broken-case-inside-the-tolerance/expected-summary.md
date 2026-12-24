## TallyLock release check: blocked, worse.

This check compared the claims in two receipt files under the locked rules. At least one claim was worse than the baseline by more than run-to-run noise.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | not worse | 97.5%, worst 97.5% | 100.0%, worst 100.0% | 0.05 \(5.0 points\) |
| cost per finished task | worse | 0.001026, worst 0.001026 | 0.001000, worst 0.001000 | 0 |
| human intervention rate | not worse | 0.0%, worst 0.0% | 0.0%, worst 0.0% | 0 |

- Blocked: `claim_worse`. The cost per finished task rose from 0.001000 to 0.001026 USD. Every run on each side gave the same value, so run-to-run noise does not explain the rise.
- Warning: `cases_broken`. 1 of 40 cases passed every baseline run and no candidate run, more than chance explains. The pass rate fell by no more than the tolerance of 0.05 \(5.0 points\), so this is a warning and not a block. Look at these cases.
- Note: `identical_case_results`. 4 candidate attempts have the same case results as an earlier attempt of the candidate plan.
- Note: `drop_within_tolerance`. The pass rate fell from 100.0% to 97.5%. This is a real drop, more than chance explains, but inside the tolerance of 0.05 \(5.0 points\).

Broken case (1). It passed every baseline run and no candidate run:
- `case-001`

What this check could see: it would usually notice if 1 case broke, out of the 40 that passed every baseline run, or if 1 case needed a human in every candidate run, out of the 40 that needed none in any baseline run. A drop of the pass rate under 4.0 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 1.4 points. A rise of the human intervention rate under 4.5 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 1.2 points.

Next: look for the cause in what changed since commit `b0b0b0b0`, or in something outside the code, such as the model itself.

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 81ca8debbcfbc1e4ee68239f5e030543ad33ee5a0edfd183391d669b498f2cef; plan 5df3e649 at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.

Candidate: plan 1d91d337 at commit c0c0c0c0, set `golden set`, lock a581c8a0; 5 runs, 5 completed, 0 failed; file SHA-256 36966e550b7f3886e49346a9cc5543fe844a16bb5a00b5439c76d0217f757711.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.975 mean ± 0.000 (95% CI), worst 0.975; 195 of 200 case runs passed, 0 errors, 0 missing; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock a581c8a0 (40 cases); plan 1d91d337 (1 of 1 in repo); ledger 6795d181; tallylock check | cost per finished task 0.001026 USD as declared, worst 0.001026 USD as declared; total 0.200000 USD as declared, 195 finished of 200 case runs, 0 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock a581c8a0 (40 cases); plan 1d91d337 (1 of 1 in repo); ledger 6795d181; tallylock check | human intervention rate 0.000 (0 of 200 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock a581c8a0 (40 cases); plan 1d91d337 (1 of 1 in repo); ledger 6795d181; tallylock check
```
