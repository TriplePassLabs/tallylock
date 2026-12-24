## TallyLock release check: blocked, worse.

This check compared the claims in two receipt files under the locked rules. At least one claim was worse than the baseline by more than run-to-run noise.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | worse | 0.0%, worst 0.0% | 8.0%, worst 0.0% | 0 |
| cost per finished task | worse | none, worst unbounded | 0.012500, worst unbounded | 0 |
| human intervention rate | not worse | 0.0%, worst 0.0% | 0.0%, worst 0.0% | 0 |

- Blocked: `claim_worse`. The pass rate fell from 8.0% to 0.0%. That is more than run-to-run noise: with nothing changed, a drop this large shows up at most 24 times in 1,000. 1 of 10 cases passed less often than before.
- Blocked: `claim_worse`. No candidate run finished a task, so the cost per finished task has no upper limit. The baseline runs finished some.
- Note: `identical_case_results`. 4 candidate attempts have the same case results as an earlier attempt of the candidate plan.

Case that passed less often (1). One case alone can also move by chance:
- `case-001`: 4 of 5 runs before, 0 of 5 now

What this check could see: it would usually notice if 1 case needed a human in every candidate run, out of the 10 that needed none in any baseline run. A rise of the human intervention rate under 18.0 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 4.5 points.

Next: look for the cause in what changed since commit `b0b0b0b0`, or in something outside the code, such as the model itself.

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 60b94418b14472023bdffe8eb00c02bb6df22dcae895934c8a083380d20789a8; plan 64ebf593 at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.

Candidate: plan 0e90f142 at commit c0c0c0c0, set `golden set`, lock dbb2868f; 5 runs, 5 completed, 0 failed; file SHA-256 0d7538a1721855bb155e5c2e1deed8568c744c197eb22eb423694d710acb8acd.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.000 mean ± 0.000 (95% CI), worst 0.000; 0 of 50 case runs passed, 0 errors, 0 missing; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock dbb2868f (10 cases); plan 0e90f142 (1 of 1 in repo); ledger d0194ffa; tallylock check | cost per finished task none USD as declared, worst unbounded USD as declared; total 0.050000 USD as declared, 0 finished of 50 case runs, 0 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock dbb2868f (10 cases); plan 0e90f142 (1 of 1 in repo); ledger d0194ffa; tallylock check | human intervention rate 0.000 (0 of 50 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock dbb2868f (10 cases); plan 0e90f142 (1 of 1 in repo); ledger d0194ffa; tallylock check
```
