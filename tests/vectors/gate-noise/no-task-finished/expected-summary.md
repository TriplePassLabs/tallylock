## TallyLock release check: blocked, worse.

This check compared the claims in two receipt files under the locked rules. At least one claim was worse than the baseline by more than run-to-run noise.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | worse | 0.0%, worst 0.0% | 100.0%, worst 100.0% | 0 |
| cost per finished task | worse | none, worst unbounded | 0.001000, worst 0.001000 | 0 |
| human intervention rate | not worse | 0.0%, worst 0.0% | 0.0%, worst 0.0% | 0 |

- Blocked: `claim_worse`. The pass rate fell from 100.0% to 0.0%. That is more than run-to-run noise: with nothing changed, a drop this large shows up at most 1 time in 10,000. 16 of 16 cases passed every baseline run and no candidate run.
- Blocked: `claim_worse`. No candidate run finished a task, so the cost per finished task has no upper limit. The baseline runs finished some.
- Note: `identical_case_results`. 4 candidate attempts have the same case results as an earlier attempt of the candidate plan.

Broken cases (16). They passed every baseline run and no candidate run:
- `case-001`
- `case-002`
- `case-003`
- `case-004`
- `case-005`
- `case-006`
- `case-007`
- `case-008`
- `case-009`
- `case-010`
- `case-011`
- `case-012`
- `case-013`
- `case-014`
- `case-015`
- `case-016`

What this check could see: it would usually notice if 1 case broke, out of the 16 that passed every baseline run, or if 1 case needed a human in every candidate run, out of the 16 that needed none in any baseline run. A drop of the pass rate under 21.3 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 9.4 points. A rise of the human intervention rate under 11.3 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 2.9 points.

Next: look for the cause in what changed since commit `b0b0b0b0`, or in something outside the code, such as the model itself.

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 a511a4d2afc37567032b5a95e1f21004cba556acd730b243b41fa7826facbf97; plan 0898a7d1 at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.

Candidate: plan 3602af60 at commit c0c0c0c0, set `golden set`, lock 0c93914c; 5 runs, 5 completed, 0 failed; file SHA-256 cdfb630cb5bd09aeab319322e728c77655cd66c91784c917d2d29e9217499cc0.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.000 mean ± 0.000 (95% CI), worst 0.000; 0 of 80 case runs passed, 0 errors, 0 missing; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 0c93914c (16 cases); plan 3602af60 (1 of 1 in repo); ledger ae6c4a1a; tallylock check | cost per finished task none USD as declared, worst unbounded USD as declared; total 0.080000 USD as declared, 0 finished of 80 case runs, 0 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 0c93914c (16 cases); plan 3602af60 (1 of 1 in repo); ledger ae6c4a1a; tallylock check | human intervention rate 0.000 (0 of 80 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 0c93914c (16 cases); plan 3602af60 (1 of 1 in repo); ledger ae6c4a1a; tallylock check
```
