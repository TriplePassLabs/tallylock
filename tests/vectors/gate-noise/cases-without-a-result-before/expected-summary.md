## TallyLock release check: passed, better.

This check compared the claims in two receipt files under the locked rules. Nothing it tested was shown to be worse than the baseline by more than run-to-run noise and the tolerance. That is not proof that nothing got worse: read what the check could have seen. It treats the recorded runs as independent of each other.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | better | 93.3%, worst 93.3% | 80.7%, worst 80.0% | 0 |
| cost per finished task | unknown | at least 0.001000, worst at least 0.001000 | at least 0.001066, worst at least 0.001083 | 0 |
| human intervention rate | better | 6.7%, worst 6.7% | 14.0%, worst 16.7% | 0 |

- Warning: `claim_unknown`. The cost per finished task could not be compared with the baseline's: the baseline's cost is only a lower bound, because some tasks have no recorded cost.
- Note: `identical_case_results`. 4 candidate attempts have the same case results as an earlier attempt of the candidate plan.

No case broke. 24 of 30 cases passed every baseline run, and each of them passed every candidate run too.

2 cases failed every baseline run and passed every candidate run:
- `case-003`
- `case-004`

2 cases had no result in any baseline run and passed every candidate run:
- `case-001`
- `case-002`

2 cases had no result in any baseline run and needed a human in no candidate run:
- `case-001`
- `case-002`

Other case that needed a human less often (1). One case alone can also move by chance:
- `case-004`: 2 of 5 runs before, 0 of 5 now

What this check could see: it would usually notice if 2 cases broke, out of the 24 that passed every baseline run, or if 2 cases needed a human in every candidate run, out of the 25 that needed none in any baseline run. A drop of the pass rate under 7.4 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 2.9 points. A rise of the human intervention rate under 8.7 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 3.4 points.

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 390cace816ae837c43eb5222de473b7a7151d64af04ecb7f1be1a0f2a1472f32; plan 374375e3 at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.

Candidate: plan d291afba at commit c0c0c0c0, set `golden set`, lock 4bfa3ecc; 5 runs, 5 completed, 0 failed; file SHA-256 41c33bc6efd2ae7975e7a2c1f44fa95cf55ec0a4d80e2c9233037c28b30d7979.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.933 mean ± 0.000 (95% CI), worst 0.933; 140 of 150 case runs passed, 0 errors, 10 missing; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 4bfa3ecc (30 cases); plan d291afba (1 of 1 in repo); ledger 77cb26dc; tallylock check | cost per finished task at least 0.001000 USD as declared, worst at least 0.001000 USD as declared; total at least 0.140000 USD as declared, 140 finished of 150 case runs, 10 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 4bfa3ecc (30 cases); plan d291afba (1 of 1 in repo); ledger 77cb26dc; tallylock check | human intervention rate 0.067 (10 of 150 case runs, 10 of them missing, 0 interventions), worst 0.067; rule f021c164; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 4bfa3ecc (30 cases); plan d291afba (1 of 1 in repo); ledger 77cb26dc; tallylock check
```
