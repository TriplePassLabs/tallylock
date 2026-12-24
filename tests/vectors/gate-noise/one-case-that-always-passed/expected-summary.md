## TallyLock release check: passed, no clear change.

This check compared the claims in two receipt files under the locked rules. Nothing it tested was shown to be worse than the baseline by more than run-to-run noise and the tolerance. That is not proof that nothing got worse: read what the check could have seen. It treats the recorded runs as independent of each other.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | unclear | 52.9%, worst 50.0% | 54.3%, worst 50.0% | 0 |
| cost per finished task | unclear | 0.001892, worst 0.002000 | 0.001842, worst 0.002000 | 0 |
| human intervention rate | not worse | 0.0%, worst 0.0% | 0.0%, worst 0.0% | 0 |

- Warning: `claim_unclear`. The pass rate fell from 54.3% to 52.9%. This check cannot tell it from noise: with nothing changed, a drop this large shows up as often as 50 times in 100.
- Warning: `claim_unclear`. The cost per finished task rose from 0.001842 to 0.001892 USD. This check cannot tell it from noise: with nothing changed, a rise this large shows up about 29 times in 100.
- Note: `identical_to_baseline`. 5 candidate runs gave the same results as a baseline run, case by case. That is normal when most cases give the same answer every time. If it surprises you, check that the new version really ran and wrote a new results file.
- Note: `identical_case_results`. 3 candidate attempts have the same case results as an earlier attempt of the candidate plan.

No case broke. 1 of 14 cases passed every baseline run, and it passed every candidate run too.

Cases that passed less often (7). The largest moves come first, and one case alone can also move by chance:
- `case-002`: 3 of 5 runs before, 2 of 5 now
- `case-004`: 3 of 5 runs before, 2 of 5 now
- `case-006`: 3 of 5 runs before, 2 of 5 now
- `case-008`: 3 of 5 runs before, 2 of 5 now
- `case-010`: 3 of 5 runs before, 2 of 5 now
- `case-012`: 3 of 5 runs before, 2 of 5 now
- `case-014`: 3 of 5 runs before, 2 of 5 now

What this check could see: it would usually notice if 1 case needed a human in every candidate run, out of the 14 that needed none in any baseline run, but it might not notice if 1 case broke, the only one that passed every baseline run, and a rise of the cost per finished task under 0.000291 USD would look like noise. A drop of the pass rate under 22.9 points can look like noise when it is spread over many cases, and the drop here, 1.4 points, is under that. More runs find smaller drops: with 20 runs of each version the limit would be about 9.7 points. A rise of the human intervention rate under 12.9 points can look like noise when it is spread over many cases. More runs find smaller rises: with 20 runs of each version the limit would be about 3.3 points.

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 b180e5b3404c54b6a70684954182ccd3be037faff588624c7c1593f3306269b4; plan f7f3454e at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.

Candidate: plan 463363fb at commit c0c0c0c0, set `golden set`, lock 842b2f6f; 5 runs, 5 completed, 0 failed; file SHA-256 25bd050d9e4af3295e0da933601ec7a7ff4f8714e44c59dc2ffe5459d9c61daa.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.529 mean ± 0.049 (95% CI), worst 0.500; 37 of 70 case runs passed, 0 errors, 0 missing; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 842b2f6f (14 cases); plan 463363fb (1 of 1 in repo); ledger cec2af9a; tallylock check | cost per finished task 0.001892 USD as declared, worst 0.002000 USD as declared; total 0.070000 USD as declared, 37 finished of 70 case runs, 0 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 842b2f6f (14 cases); plan 463363fb (1 of 1 in repo); ledger cec2af9a; tallylock check | human intervention rate 0.000 (0 of 70 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 842b2f6f (14 cases); plan 463363fb (1 of 1 in repo); ledger cec2af9a; tallylock check
```
