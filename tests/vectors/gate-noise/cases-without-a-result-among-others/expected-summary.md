## TallyLock release check: blocked, worse.

This check compared the claims in two receipt files under the locked rules. At least one claim was worse than the baseline by more than run-to-run noise.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | worse | 78.0%, worst 76.7% | 94.7%, worst 93.3% | 0 |
| cost per finished task | worse | at least 0.001128, worst at least 0.001173 | 0.001056, worst 0.001071 | 0 |
| human intervention rate | worse | 12.0%, worst 16.7% | 0.0%, worst 0.0% | 0 |

- Blocked: `claim_worse`. The pass rate fell from 94.7% to 78.0%. That is more than run-to-run noise: with nothing changed, a drop this large shows up at most 1 time in 10,000. 6 of 30 cases passed less often than before. 4 of them passed every baseline run and no candidate run. 3 cases have no result in any candidate run. Were they taken out of the eval? Then write a new lock, but first check whether anything else got worse: a new lock would hide it.
- Blocked: `claim_worse`. The cost per finished task rose from 0.001056 to at least 0.001128 USD. That is more than run-to-run noise: with nothing changed, a rise this large shows up about 25 times in 10,000.
- Blocked: `claim_worse`. The human intervention rate rose from 0.0% to 12.0%. That is more than run-to-run noise: with nothing changed, a rise this large shows up at most 1 time in 10,000. 5 of 30 cases needed a human more often than before. 3 of them needed a human in no baseline run and in every candidate run.
- Note: `identical_case_results`. 1 candidate attempt has the same case results as an earlier attempt of the candidate plan.

Broken cases (4). They passed every baseline run and no candidate run:
- `case-001`: no result in any candidate run
- `case-004`
- `case-005`
- `case-006`

Other cases that passed less often (2). The largest moves come first, and one case alone can also move by chance:
- `case-002`: 3 of 5 runs before, no result now
- `case-007`: 4 of 5 runs before, 2 of 5 now

Cases that now always need a human (3). They needed one in no baseline run and in every candidate run:
- `case-001`: no result in any candidate run
- `case-002`: no result in any candidate run
- `case-003`: no result in any candidate run

Other cases that needed a human more often (2). The largest moves come first, and one case alone can also move by chance:
- `case-004`: 0 of 5 runs before, 2 of 5 now
- `case-007`: 0 of 5 runs before, 1 of 5 now

What this check could see: it would usually notice if 1 case broke, out of the 27 that passed every baseline run, or if 1 case needed a human in every candidate run, out of the 30 that needed none in any baseline run, and a rise of the cost per finished task under 0.000062 USD would look like noise. A drop of the pass rate under 8.0 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 3.2 points. A rise of the human intervention rate under 9.4 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 3.7 points.

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 2ff65b5c928cf5a7b2b4625b8e77fcd769dd5eb185ee0ae213bafc949f3016f6; plan 374375e3 at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.

Candidate: plan d291afba at commit c0c0c0c0, set `golden set`, lock 4bfa3ecc; 5 runs, 5 completed, 0 failed; file SHA-256 6d0fe61116fd5353335383c12eda3db022b096627752725666c7307480704eee.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.780 mean ± 0.023 (95% CI), worst 0.767; 117 of 150 case runs passed, 0 errors, 18 missing; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 4bfa3ecc (30 cases); plan d291afba (1 of 1 in repo); ledger 0b531f7a; tallylock check | cost per finished task at least 0.001128 USD as declared, worst at least 0.001173 USD as declared; total at least 0.132000 USD as declared, 117 finished of 150 case runs, 18 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 4bfa3ecc (30 cases); plan d291afba (1 of 1 in repo); ledger 0b531f7a; tallylock check | human intervention rate 0.120 (18 of 150 case runs, 18 of them missing, 0 interventions), worst 0.167; rule f021c164; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 4bfa3ecc (30 cases); plan d291afba (1 of 1 in repo); ledger 0b531f7a; tallylock check
```
