## TallyLock release check: passed, better.

Warning: `dataset_changed`. The dataset file that the runs recorded is not the same on both sides. The lock fixes which cases count, not what stands in that file, so an easier question or check there can look like a better version. Look at that change first.

This check compared the claims in two receipt files under the locked rules. Nothing it tested was shown to be worse than the baseline by more than run-to-run noise and the tolerance. That is not proof that nothing got worse: read what the check could have seen. It treats the recorded runs as independent of each other.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | better | 90.7%, worst 86.7% | 77.3%, worst 73.3% | 0 |
| cost per finished task | better | 0.001103, worst 0.001154 | 0.001293, worst 0.001364 | 0 |
| human intervention rate | not worse | 0.0%, worst 0.0% | 0.0%, worst 0.0% | 0 |

- Note: `identical_case_results`. 1 candidate attempt has the same case results as an earlier attempt of the candidate plan.

No case broke. 20 of 30 cases passed every baseline run, and each of them passed every candidate run too.

4 cases failed every baseline run and passed every candidate run:
- `case-001`
- `case-002`
- `case-003`
- `case-004`

What this check could see: it would usually notice if 2 cases broke, out of the 20 that passed every baseline run, or if 1 case needed a human in every candidate run, out of the 30 that needed none in any baseline run, and a rise of the cost per finished task under 0.000146 USD would look like noise. A drop of the pass rate under 8.7 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 3.9 points. A rise of the human intervention rate under 6.0 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 1.5 points.

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 90f14b3590c4abf0d45c88f838b517538f0f34b88f369356c00bf038a3e69421; plan 4c18e2e6 at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.

Candidate: plan 6f74d797 at commit c0c0c0c0, set `golden set`, lock 4bfa3ecc; 5 runs, 5 completed, 0 failed; file SHA-256 731484e294eb58189feb7d5c889e4a52781524d7327a759b26df692f4cf84ffa.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.907 mean ± 0.075 (95% CI), worst 0.867; 136 of 150 case runs passed, 0 errors, 0 missing; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 4bfa3ecc (30 cases); plan 6f74d797 (1 of 1 in repo); ledger 44ab0c3a; tallylock check | cost per finished task 0.001103 USD as declared, worst 0.001154 USD as declared; total 0.150000 USD as declared, 136 finished of 150 case runs, 0 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 4bfa3ecc (30 cases); plan 6f74d797 (1 of 1 in repo); ledger 44ab0c3a; tallylock check | human intervention rate 0.000 (0 of 150 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 4bfa3ecc (30 cases); plan 6f74d797 (1 of 1 in repo); ledger 44ab0c3a; tallylock check
```
