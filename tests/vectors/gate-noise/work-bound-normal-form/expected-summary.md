## TallyLock release check: passed, no clear change.

This check compared the claims in two receipt files under the locked rules. Nothing it tested was shown to be worse than the baseline by more than run-to-run noise and the tolerance. That is not proof that nothing got worse: read what the check could have seen. It treats the recorded runs as independent of each other.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | unclear | 49.4%, worst 47.0% | 50.7%, worst 49.6% | 0 |
| cost per finished task | unclear | 0.002022, worst 0.002127 | 0.001973, worst 0.002017 | 0 |
| human intervention rate | not worse | 0.0%, worst 0.0% | 0.0%, worst 0.0% | 0 |

- Warning: `claim_unclear`. The pass rate fell from 50.7% to 49.4%. This check cannot tell it from noise: with nothing changed, a drop this large shows up more than 25 times in 1,000.
- Warning: `claim_unclear`. The cost per finished task rose from 0.001973 to 0.002022 USD. This check cannot tell it from noise: with nothing changed, a rise this large shows up about 15 times in 100.

No case broke. 66 of 470 cases passed every baseline run, and each of them passed at least one candidate run.

Cases that passed less often (163). The largest moves come first, and one case alone can also move by chance:
- `case-402`: 5 of 5 runs before, 1 of 5 now
- `case-026`: 5 of 5 runs before, 2 of 5 now
- `case-029`: 4 of 5 runs before, 1 of 5 now
- `case-032`: 5 of 5 runs before, 2 of 5 now
- `case-074`: 3 of 5 runs before, 0 of 5 now
- `case-113`: 4 of 5 runs before, 1 of 5 now
- `case-304`: 3 of 5 runs before, 0 of 5 now
- `case-316`: 4 of 5 runs before, 1 of 5 now
- `case-322`: 5 of 5 runs before, 2 of 5 now
- `case-329`: 4 of 5 runs before, 1 of 5 now
- `case-374`: 3 of 5 runs before, 0 of 5 now
- `case-383`: 3 of 5 runs before, 0 of 5 now
- `case-442`: 3 of 5 runs before, 0 of 5 now
- `case-444`: 5 of 5 runs before, 2 of 5 now
- `case-468`: 4 of 5 runs before, 1 of 5 now
- `case-013`: 3 of 5 runs before, 1 of 5 now
- `case-020`: 3 of 5 runs before, 1 of 5 now
- `case-036`: 4 of 5 runs before, 2 of 5 now
- `case-058`: 2 of 5 runs before, 0 of 5 now
- `case-064`: 4 of 5 runs before, 2 of 5 now
- `case-065`: 2 of 5 runs before, 0 of 5 now
- `case-073`: 3 of 5 runs before, 1 of 5 now
- `case-084`: 4 of 5 runs before, 2 of 5 now
- `case-095`: 2 of 5 runs before, 0 of 5 now
- `case-096`: 5 of 5 runs before, 3 of 5 now
- `case-100`: 3 of 5 runs before, 1 of 5 now
- `case-103`: 5 of 5 runs before, 3 of 5 now
- `case-104`: 5 of 5 runs before, 3 of 5 now
- `case-112`: 2 of 5 runs before, 0 of 5 now
- `case-124`: 5 of 5 runs before, 3 of 5 now
- `case-132`: 2 of 5 runs before, 0 of 5 now
- `case-152`: 2 of 5 runs before, 0 of 5 now
- `case-155`: 4 of 5 runs before, 2 of 5 now
- `case-174`: 5 of 5 runs before, 3 of 5 now
- `case-176`: 5 of 5 runs before, 3 of 5 now
- `case-212`: 3 of 5 runs before, 1 of 5 now
- `case-222`: 5 of 5 runs before, 3 of 5 now
- `case-236`: 5 of 5 runs before, 3 of 5 now
- `case-239`: 4 of 5 runs before, 2 of 5 now
- `case-241`: 5 of 5 runs before, 3 of 5 now
- `case-263`: 3 of 5 runs before, 1 of 5 now
- `case-264`: 4 of 5 runs before, 2 of 5 now
- `case-270`: 4 of 5 runs before, 2 of 5 now
- `case-286`: 2 of 5 runs before, 0 of 5 now
- `case-308`: 3 of 5 runs before, 1 of 5 now
- `case-324`: 5 of 5 runs before, 3 of 5 now
- `case-342`: 5 of 5 runs before, 3 of 5 now
- `case-345`: 3 of 5 runs before, 1 of 5 now
- `case-354`: 4 of 5 runs before, 2 of 5 now
- `case-378`: 3 of 5 runs before, 1 of 5 now
- and 113 more

What this check could see: it would usually notice if 3 cases broke, out of the 66 that passed every baseline run, or if 1 case needed a human in every candidate run, out of the 470 that needed none in any baseline run, and a rise of the cost per finished task under 0.000202 USD would look like noise. A drop of the pass rate under 2.7 points can look like noise when it is spread over many cases, and the drop here, 1.2 points, is under that. More runs find smaller drops: with 20 runs of each version the limit would be about 1.3 points. A rise of the human intervention rate under 0.4 points can look like noise when it is spread over many cases. More runs find smaller rises: with 20 runs of each version the limit would be about 0.1 points.

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 5858730b9f4e0a53a4a4ad492fd233d50506b02240baa6caf6a581fe9653f7a7; plan 4632f964 at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.

Candidate: plan 6d7d9511 at commit c0c0c0c0, set `golden set`, lock 57b5ac01; 5 runs, 5 completed, 0 failed; file SHA-256 6beef3c347f0b366c7745e0a1b6deb8de207de30444139c88e67588a4725ad2e.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.494 mean ± 0.030 (95% CI), worst 0.470; 1162 of 2350 case runs passed, 0 errors, 0 missing; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 57b5ac01 (470 cases); plan 6d7d9511 (1 of 1 in repo); ledger 9b5b9e7f; tallylock check | cost per finished task 0.002022 USD as declared, worst 0.002127 USD as declared; total 2.350000 USD as declared, 1162 finished of 2350 case runs, 0 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 57b5ac01 (470 cases); plan 6d7d9511 (1 of 1 in repo); ledger 9b5b9e7f; tallylock check | human intervention rate 0.000 (0 of 2350 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 57b5ac01 (470 cases); plan 6d7d9511 (1 of 1 in repo); ledger 9b5b9e7f; tallylock check
```
