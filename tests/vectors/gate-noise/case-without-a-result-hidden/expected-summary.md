## TallyLock release check: passed, no clear change overall, but 1 case has no result.

This check compared the claims in two receipt files under the locked rules. It found cases that got worse, more than chance explains, but no average that was shown to be worse by more than run-to-run noise and the tolerance. Read the reasons, and what the check could have seen. It treats the recorded runs as independent of each other.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | not worse | 95.0%, worst 95.0% | 95.0%, worst 95.0% | 0 |
| cost per finished task | unknown | at least 0.001000, worst at least 0.001000 | 0.001053, worst 0.001053 | 0 |

- Warning: `cases_broken`. 1 of 20 cases passed every baseline run and no candidate run, more than chance explains. The pass rate did not fall, because other cases improved, so this is a warning and not a block. Look at these cases. 1 case has no result in any candidate run. Was it taken out of the eval? Then write a new lock, but first check whether anything else got worse: a new lock would hide it.
- Warning: `claim_unknown`. The cost per finished task could not be compared with the baseline's: the candidate's cost is only a lower bound, because some tasks have no recorded cost.
- Note: `identical_case_results`. 4 candidate attempts have the same case results as an earlier attempt of the candidate plan.

Broken case (1). It passed every baseline run and no candidate run:
- `case-001`: no result in any candidate run

1 case failed every baseline run and passed every candidate run:
- `case-002`

What this check could see: it would usually notice if 1 case broke, out of the 19 that passed every baseline run. A drop of the pass rate under 9.0 points can look like noise when it is spread over many cases. More runs find smaller drops: with 20 runs of each version the limit would be about 3.3 points.

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 676b7f3fd3a43316adb6d53b5aaee4a479203e07a60be634edaeca5893eb5fb7; plan 08e68129 at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.

Candidate: plan 79b5cfde at commit c0c0c0c0, set `golden set`, lock 81a99e65; 5 runs, 5 completed, 0 failed; file SHA-256 171bd866659fd2aeab1ab4a32faa7af0b9bd47cc851c9fbbbe9016ec9a47c546.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.950 mean ± 0.000 (95% CI), worst 0.950; 95 of 100 case runs passed, 0 errors, 5 missing; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 81a99e65 (20 cases); plan 79b5cfde (1 of 1 in repo); ledger 1c861238; tallylock check | cost per finished task at least 0.001000 USD as declared, worst at least 0.001000 USD as declared; total at least 0.095000 USD as declared, 95 finished of 100 case runs, 5 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 81a99e65 (20 cases); plan 79b5cfde (1 of 1 in repo); ledger 1c861238; tallylock check
```
