## TallyLock release check: passed, no clear change.

This check compared the claims in two receipt files under the locked rules. Nothing it tested was shown to be worse than the baseline by more than run-to-run noise and the tolerance. That is not proof that nothing got worse: read what the check could have seen. It treats the recorded runs as independent of each other.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt recorded by this repository's own run on main at b0b0b0b0. TallyLock checked that it is intact. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | not worse | 62.5%, worst 62.5% | 62.5%, worst 62.5% | 0 |
| cost per finished task | not worse | 0.001600, worst 0.001600 | 0.001600, worst 0.001600 | 0 |
| human intervention rate | not worse | 0.0%, worst 0.0% | 0.0%, worst 0.0% | 0 |

- Note: `identical_case_results`. 4 candidate attempts have the same case results as an earlier attempt of the candidate plan.

No case broke. 20 of 32 cases passed every baseline run, and each of them passed every candidate run too.

10 of 160 candidate results are errors and count as failed.

What this check could see: it would usually notice if 1 case broke, out of the 20 that passed every baseline run, or if 1 case needed a human in every candidate run, out of the 32 that needed none in any baseline run. A drop of the pass rate under 3.8 points can look like noise when it is spread over many cases. More runs find smaller drops: with 20 runs of each version the limit would be about 1.0 points. A rise of the human intervention rate under 5.7 points can look like noise when it is spread over many cases. More runs find smaller rises: with 20 runs of each version the limit would be about 1.5 points.

Baseline: the receipt recorded by this repository's own run on `main` at b0b0b0b0; file SHA-256 d0cb832b6dbb9336e104d02612037ce2bea0b375aae94021c932aa350c62f1ef; plan 65a07c3b at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.

Candidate: plan e85e52c6 at commit c0c0c0c0, set `golden set`, lock 28aa7f2e; 5 runs, 5 completed, 0 failed; file SHA-256 654c8b1c052d0d334bd455fddf0abfceb7f9b0e4cbd7887ac9f3205518b70136.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `not used by this check`. This run was not stored. A re-run of this check in another workflow run would not see it.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.625 mean ± 0.000 (95% CI), worst 0.625; 100 of 160 case runs passed, 10 errors, 0 missing; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 28aa7f2e (32 cases); plan e85e52c6 (1 of 1 in repo); ledger cb337a3e; tallylock check | cost per finished task 0.001600 USD as declared, worst 0.001600 USD as declared; total 0.160000 USD as declared, 100 finished of 160 case runs, 0 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 28aa7f2e (32 cases); plan e85e52c6 (1 of 1 in repo); ledger cb337a3e; tallylock check | human intervention rate 0.000 (0 of 160 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 28aa7f2e (32 cases); plan e85e52c6 (1 of 1 in repo); ledger cb337a3e; tallylock check
```
