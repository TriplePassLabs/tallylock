## TallyLock release check: blocked, worse.

Warning: `errors`. 18 of 145 candidate results are errors: the eval got no answer or no score there. They count as failed. Check the key, the service and its limits before you look at the cases. These runs stay in the stored record when the workflow runs again, so make a new commit.

This check compared the claims in two receipt files under the locked rules. At least one claim was worse than the baseline by more than run-to-run noise.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | worse | 74.7%, worst 73.3% | 94.7%, worst 93.3% | 0 |
| cost per finished task | worse | at least 0.001294, worst at least 0.001318 | 0.001056, worst 0.001071 | 0 |
| human intervention rate | worse | 8.7%, worst 10.0% | 2.7%, worst 3.3% | 0 |

- Blocked: `claim_worse`. The pass rate fell from 94.7% to 74.7%. That is more than run-to-run noise: with nothing changed, a drop this large shows up at most 1 time in 10,000. 7 of 30 cases passed less often than before. 5 of them passed every baseline run and no candidate run. 1 case has no result in any candidate run. Was it taken out of the eval? Then write a new lock, but first check whether anything else got worse: a new lock would hide it.
- Blocked: `claim_worse`. The cost per finished task rose from 0.001056 to at least 0.001294 USD. That is more than run-to-run noise: with nothing changed, a rise this large shows up about 1 time in 10,000.
- Blocked: `claim_worse`. The human intervention rate rose from 2.7% to 8.7%. That is more than run-to-run noise: with nothing changed, a rise this large shows up at most 49 times in 10,000. 3 of 30 cases needed a human more often than before. 2 of them needed a human in no baseline run and in every candidate run.

Broken cases (5). They passed every baseline run and no candidate run:
- `case-001`: an error or no result in every candidate run
- `case-003`
- `case-004`
- `case-005`
- `case-009`: no result in any candidate run

Other cases that passed less often (2). The largest moves come first, and one case alone can also move by chance:
- `case-002`: 3 of 5 runs before, 0 of 5 now (only errors or no result)
- `case-006`: 4 of 5 runs before, 2 of 5 now

Cases that now always need a human (2). They needed one in no baseline run and in every candidate run:
- `case-001`: an error or no result in every candidate run
- `case-009`: no result in any candidate run

Other case that needed a human more often (1). One case alone can also move by chance:
- `case-002`: 0 of 5 runs before, 2 of 5 now (only errors or no result)

5 of 150 baseline results are errors and count as failed.

What this check could see: it would usually notice if 1 case broke, out of the 27 that passed every baseline run, or if 2 cases needed a human in every candidate run, out of the 29 that needed none in any baseline run, and a rise of the cost per finished task under 0.000062 USD would look like noise. A drop of the pass rate under 8.0 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 3.5 points. A rise of the human intervention rate under 9.4 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 3.7 points.

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 d3e9a067baee1fe907c46cb026da437a6c6569d9dd86b6b4ec8bd426f98baf93; plan 374375e3 at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.

Candidate: plan d291afba at commit c0c0c0c0, set `golden set`, lock 4bfa3ecc; 5 runs, 5 completed, 0 failed; file SHA-256 15d7a925706e91a0efec4dfb00d3167ea6b24d29f3d742d9214b4e82a54ea6bc.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.747 mean ± 0.023 (95% CI), worst 0.733; 112 of 150 case runs passed, 18 errors, 5 missing; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 4bfa3ecc (30 cases); plan d291afba (1 of 1 in repo); ledger 62e15e5c; tallylock check | cost per finished task at least 0.001294 USD as declared, worst at least 0.001318 USD as declared; total at least 0.145000 USD as declared, 112 finished of 150 case runs, 5 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 4bfa3ecc (30 cases); plan d291afba (1 of 1 in repo); ledger 62e15e5c; tallylock check | human intervention rate 0.087 (13 of 150 case runs, 5 of them missing, 8 interventions), worst 0.100; rule f021c164; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 4bfa3ecc (30 cases); plan d291afba (1 of 1 in repo); ledger 62e15e5c; tallylock check
```
