## TallyLock release check: blocked, worse.

Warning: `errors`. 42 of 42 candidate results are errors: the eval got no answer or no score there. They count as failed. Check the key, the service and its limits before you look at the cases. These runs stay in the stored record when the workflow runs again, so make a new commit.

This check compared the claims in two receipt files under the locked rules. At least one claim was worse than the baseline by more than run-to-run noise.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | worse | 0.0%, worst 0.0% | 78.6%, worst 71.4% | 0 |
| cost per finished task | worse | none, worst unbounded | 0.001273, worst 0.001400 | 0 |
| human intervention rate | not worse | 0.0%, worst 0.0% | 0.0%, worst 0.0% | 0 |

- Blocked: `claim_worse`. The pass rate fell from 78.6% to 0.0%. That is more than run-to-run noise: with nothing changed, a drop this large shows up at most 1 time in 10,000. 13 of 14 cases passed less often than before. 9 of them passed every baseline run and no candidate run.
- Blocked: `claim_worse`. No candidate run finished a task, so the cost per finished task has no upper limit. The baseline runs finished some.
- Note: `identical_case_results`. 2 candidate attempts have the same case results as an earlier attempt of the candidate plan.

Broken cases (9). They passed every baseline run and no candidate run:
- `case-001`: an error or no result in every candidate run
- `case-002`: an error or no result in every candidate run
- `case-003`: an error or no result in every candidate run
- `case-004`: an error or no result in every candidate run
- `case-005`: an error or no result in every candidate run
- `case-006`: an error or no result in every candidate run
- `case-007`: an error or no result in every candidate run
- `case-008`: an error or no result in every candidate run
- `case-009`: an error or no result in every candidate run

Other cases that passed less often (4). The largest moves come first, and one case alone can also move by chance:
- `case-010`: 2 of 3 runs before, 0 of 3 now (only errors or no result)
- `case-011`: 2 of 3 runs before, 0 of 3 now (only errors or no result)
- `case-012`: 1 of 3 runs before, 0 of 3 now (only errors or no result)
- `case-013`: 1 of 3 runs before, 0 of 3 now (only errors or no result)

What this check could see: it would usually notice if 2 of 14 cases that always passed broke, or if 2 of 14 cases that never needed a human now always needed one. A drop of the pass rate under 31.0 points can look like noise when it is spread over many cases. With 12 runs a side the limit would be about 13.1 points. A rise of the human intervention rate under 21.5 points can look like noise when it is spread over many cases. With 12 runs a side the limit would be about 5.4 points.
Five runs a side can see smaller changes than three.

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 5110ffa6bf93c8229beb3f48920e586ca54b6527b95bcd83a3305ae91de3de9e; plan cd90ba7d at commit b0b0b0b0; 3 runs, 3 completed, 0 failed.

Candidate: plan e647459e at commit c0c0c0c0, set `golden set`, lock 842b2f6f; 3 runs, 3 completed, 0 failed; file SHA-256 41ed9350599a0cb5fb808fd27c5993a3f9f03fc50262c5a8d211765fd5a3f2b2.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 3 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.000 mean ± 0.000 (95% CI), worst 0.000; 0 of 42 case runs passed, 42 errors, 0 missing; 3 runs, 3 completed, 0 failed; via deepeval-test-run-v1; lock 842b2f6f (14 cases); plan e647459e (1 of 1 in repo); ledger eea2260a; tallylock check | cost per finished task none USD as declared, worst unbounded USD as declared; total 0.042000 USD as declared, 0 finished of 42 case runs, 0 with unknown cost; scope task; 3 runs, 3 completed, 0 failed; via deepeval-test-run-v1; lock 842b2f6f (14 cases); plan e647459e (1 of 1 in repo); ledger eea2260a; tallylock check | human intervention rate 0.000 (0 of 42 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 3 runs, 3 completed, 0 failed; via deepeval-test-run-v1; lock 842b2f6f (14 cases); plan e647459e (1 of 1 in repo); ledger eea2260a; tallylock check
```
