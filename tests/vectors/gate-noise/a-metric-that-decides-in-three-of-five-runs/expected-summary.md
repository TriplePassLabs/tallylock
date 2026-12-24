## TallyLock release check: passed, better.

Warning: `metrics_changed`. The DeepEval metrics of your cases are not the same on both sides: `Correctness [GEval]` decided in 150 of 150 results before, in 118 of 150 now \(30 cases\). An easier metric can look like a better version, and a harder one like a worse version. Look at that change first. Is that change meant? To see what it does to the numbers, undo it and run the check again.

This check compared the claims in two receipt files under the locked rules. Nothing it tested was shown to be worse than the baseline by more than run-to-run noise and the tolerance. That is not proof that nothing got worse: read what the check could have seen. It treats the recorded runs as independent of each other.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt recorded by this repository's own run on main at b0b0b0b0. TallyLock checked that it is intact. It cannot know whether that baseline was a fair one.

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

Baseline: the receipt recorded by this repository's own run on `main` at b0b0b0b0; file SHA-256 739301b90de817e1babf4aa24476955f0153ae0ffe5f0ac348cfb57a97e1ff2b; plan 429eace5 at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.

Candidate: plan 0e67c68c at commit c0c0c0c0, set `golden set`, lock c70d1bfb; 5 runs, 5 completed, 0 failed; file SHA-256 36bb976a9e451980f09c80819464349403f1c31892f303fc9e214e5e792f12e0.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `not used by this check`. This run was not stored. A re-run of this check in another workflow run would not see it.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.907 mean ± 0.075 (95% CI), worst 0.867; 136 of 150 case runs passed, 0 errors, 0 missing; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v2; lock c70d1bfb (30 cases); plan 0e67c68c (1 of 1 in repo); ledger 32982458; tallylock check | cost per finished task 0.001103 USD as declared, worst 0.001154 USD as declared; total 0.150000 USD as declared, 136 finished of 150 case runs, 0 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v2; lock c70d1bfb (30 cases); plan 0e67c68c (1 of 1 in repo); ledger 32982458; tallylock check | human intervention rate 0.000 (0 of 150 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v2; lock c70d1bfb (30 cases); plan 0e67c68c (1 of 1 in repo); ledger 32982458; tallylock check
```
