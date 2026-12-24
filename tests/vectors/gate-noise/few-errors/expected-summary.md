## TallyLock release check: passed, no clear change.

This check compared the claims in two receipt files under the locked rules. Nothing it tested was shown to be worse than the baseline by more than run-to-run noise and the tolerance. That is not proof that nothing got worse: read what the check could have seen. It treats the recorded runs as independent of each other.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | unclear | 95.7%, worst 92.9% | 98.6%, worst 92.9% | 0 |
| cost per finished task | unclear | 0.001045, worst 0.001077 | 0.001014, worst 0.001077 | 0 |
| human intervention rate | not worse | 0.0%, worst 0.0% | 0.0%, worst 0.0% | 0 |

- Warning: `claim_unclear`. The pass rate fell from 98.6% to 95.7%. This check cannot tell it from noise: with nothing changed, a drop this large shows up as often as 32 times in 100.
- Warning: `claim_unclear`. The cost per finished task rose from 0.001014 to 0.001045 USD. This check cannot tell it from noise: with nothing changed, a rise this large shows up about 13 times in 100.
- Note: `identical_case_results`. 1 candidate attempt has the same case results as an earlier attempt of the candidate plan.

No case broke. 13 of 14 cases passed every baseline run, and each of them passed at least one candidate run.

Cases that passed less often (3). The largest moves come first, and one case alone can also move by chance:
- `case-002`: 5 of 5 runs before, 4 of 5 now
- `case-003`: 5 of 5 runs before, 4 of 5 now
- `case-004`: 5 of 5 runs before, 4 of 5 now

1 of 70 baseline results is an error and counts as failed.
3 of 70 candidate results are errors and count as failed.

What this check could see: it would usually notice if 1 case broke, out of the 13 that passed every baseline run, or if 1 case needed a human in every candidate run, out of the 14 that needed none in any baseline run, and a rise of the cost per finished task under 0.000086 USD would look like noise. A drop of the pass rate under 11.5 points can look like noise when it is spread over many cases, and the drop here, 2.9 points, is under that. More runs find smaller drops: with 20 runs of each version the limit would be about 4.3 points. A rise of the human intervention rate under 12.9 points can look like noise when it is spread over many cases. More runs find smaller rises: with 20 runs of each version the limit would be about 3.3 points.

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 12a60a07f6a55290ae236a50a14a32841bb49635659ab0968b4da428d6ac2f74; plan f7f3454e at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.

Candidate: plan 463363fb at commit c0c0c0c0, set `golden set`, lock 842b2f6f; 5 runs, 5 completed, 0 failed; file SHA-256 2ea73e4b9cfddea3cf32a04428bc731dceb681c2ae10d74245c5ab08153180b9.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.957 mean ± 0.049 (95% CI), worst 0.929; 67 of 70 case runs passed, 3 errors, 0 missing; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 842b2f6f (14 cases); plan 463363fb (1 of 1 in repo); ledger 045fb1fb; tallylock check | cost per finished task 0.001045 USD as declared, worst 0.001077 USD as declared; total 0.070000 USD as declared, 67 finished of 70 case runs, 0 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 842b2f6f (14 cases); plan 463363fb (1 of 1 in repo); ledger 045fb1fb; tallylock check | human intervention rate 0.000 (0 of 70 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 842b2f6f (14 cases); plan 463363fb (1 of 1 in repo); ledger 045fb1fb; tallylock check
```
