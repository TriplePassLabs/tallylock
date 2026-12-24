## TallyLock release check: passed, better.

This check compared the claims in two receipt files under the locked rules. Nothing it tested was shown to be worse than the baseline by more than run-to-run noise and the tolerance. That is not proof that nothing got worse: read what the check could have seen. It treats the recorded runs as independent of each other.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | better | 97.0%, worst 95.0% | 74.5%, worst 70.0% | 0 |
| cost per finished task | better | 0.001031, worst 0.001053 | 0.001342, worst 0.001429 | 0 |
| human intervention rate | not worse | 0.0%, worst 0.0% | 0.0%, worst 0.0% | 0 |

- Note: `identical_case_results`. 2 candidate attempts have the same case results as an earlier attempt of the candidate plan.

No case broke. 14 of 20 cases passed every baseline run, and each of them passed at least one candidate run.

4 cases failed every baseline run and passed every candidate run:
- `case-001`
- `case-002`
- `case-003`
- `case-004`

Other cases that passed more often (2). The largest moves come first, and one case alone can also move by chance:
- `case-005`: 0 of 10 runs before, 3 of 5 now
- `case-007`: 9 of 10 runs before, 5 of 5 now

What this check could see: it would usually notice if 1 case broke, out of the 14 that passed every baseline run, or if 1 case needed a human in every candidate run, out of the 20 that needed none in any baseline run, and a rise of the cost per finished task under 0.000054 USD would look like noise. A drop of the pass rate under 8.0 points can look like noise when it is spread over many cases. With four times as many runs the limit would be about 3.5 points. A rise of the human intervention rate under 5.0 points can look like noise when it is spread over many cases. With four times as many runs the limit would be about 1.3 points.

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 54c092d14636700907d3379ff59b7fda07c0df9d61eeb423b8c838472da436d5; plan 50f573d8 at commit b0b0b0b0; 10 runs, 10 completed, 0 failed.

Candidate: plan 6dde152a at commit c0c0c0c0, set `golden set`, lock afd1da46; 5 runs, 5 completed, 0 failed; file SHA-256 bbd2e4f2acdfcf33f1bd53b91b4c5fba2d517c062f1ff8c6c0ab95c0e3d23bd0.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.970 mean ± 0.035 (95% CI), worst 0.950; 97 of 100 case runs passed, 0 errors, 0 missing; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock afd1da46 (20 cases); plan 6dde152a (1 of 1 in repo); ledger 9f0652b8; tallylock check | cost per finished task 0.001031 USD as declared, worst 0.001053 USD as declared; total 0.100000 USD as declared, 97 finished of 100 case runs, 0 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock afd1da46 (20 cases); plan 6dde152a (1 of 1 in repo); ledger 9f0652b8; tallylock check | human intervention rate 0.000 (0 of 100 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock afd1da46 (20 cases); plan 6dde152a (1 of 1 in repo); ledger 9f0652b8; tallylock check
```
