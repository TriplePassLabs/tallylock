## TallyLock release check: blocked, worse.

This check compared the claims in two receipt files under the locked rules. At least one claim was worse than the baseline by more than run-to-run noise.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | worse | 67.3%, worst 63.3% | 90.7%, worst 86.7% | 0 |
| cost per finished task | worse | 0.001485, worst 0.001579 | 0.001103, worst 0.001154 | 0 |
| human intervention rate | not worse | 0.0%, worst 0.0% | 0.0%, worst 0.0% | 0 |

- Blocked: `claim_worse`. The pass rate fell from 90.7% to 67.3%. That is more than run-to-run noise: with nothing changed, a drop this large shows up at most 1 time in 10,000. 10 of 30 cases passed less often than before. 4 of them passed every baseline run and no candidate run.
- Blocked: `claim_worse`. The cost per finished task rose from 0.001103 to 0.001485 USD. That is more than run-to-run noise: with nothing changed, a rise this large shows up about 7 times in 10,000.
- Warning: `same_plan`. The baseline and the candidate are the same plan 137cb9af: the plan is compared with its own longer ledger.
- Note: `identical_case_results`. 1 candidate attempt has the same case results as an earlier attempt of the candidate plan.

Broken cases (4). They passed every baseline run and no candidate run:
- `case-001`
- `case-002`
- `case-003`
- `case-004`

Other cases that passed less often (6). The largest moves come first, and one case alone can also move by chance:
- `case-005`: 5 of 5 runs before, 2 of 5 now
- `case-007`: 5 of 5 runs before, 2 of 5 now
- `case-009`: 5 of 5 runs before, 2 of 5 now
- `case-006`: 5 of 5 runs before, 3 of 5 now
- `case-008`: 5 of 5 runs before, 3 of 5 now
- `case-010`: 5 of 5 runs before, 3 of 5 now

What this check could see: it would usually notice if 1 case broke, out of the 24 that passed every baseline run, or if 1 case needed a human in every candidate run, out of the 30 that needed none in any baseline run, and a rise of the cost per finished task under 0.000239 USD would look like noise. A drop of the pass rate under 10.0 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 4.5 points. A rise of the human intervention rate under 6.0 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 1.5 points.

Next: the code is the same on both sides, so look for the cause outside the code, such as the model itself.

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 25dd2b9b0600ff77bd2a8a8c1b47ffa211750bf4130f47cdde7383c9d849f1f4; plan 137cb9af at commit c0c0c0c0; 5 runs, 5 completed, 0 failed.

Candidate: plan 137cb9af at commit c0c0c0c0, set `golden set`, lock 4bfa3ecc; 10 runs, 10 completed, 0 failed; file SHA-256 34af7d9d2ad55575bbd388e0b792da244fb310b91f15ba4da38ac447d65696d2.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 10 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.790 mean ± 0.095 (95% CI), worst 0.633; 237 of 300 case runs passed, 0 errors, 0 missing; 10 runs, 10 completed, 0 failed; via deepeval-test-run-v1; lock 4bfa3ecc (30 cases); plan 137cb9af (1 of 1 in repo); ledger c16148e6; tallylock check | cost per finished task 0.001266 USD as declared, worst 0.001579 USD as declared; total 0.300000 USD as declared, 237 finished of 300 case runs, 0 with unknown cost; scope task; 10 runs, 10 completed, 0 failed; via deepeval-test-run-v1; lock 4bfa3ecc (30 cases); plan 137cb9af (1 of 1 in repo); ledger c16148e6; tallylock check | human intervention rate 0.000 (0 of 300 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 10 runs, 10 completed, 0 failed; via deepeval-test-run-v1; lock 4bfa3ecc (30 cases); plan 137cb9af (1 of 1 in repo); ledger c16148e6; tallylock check
```
