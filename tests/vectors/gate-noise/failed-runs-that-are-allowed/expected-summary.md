## TallyLock release check: passed, no clear change.

This check compared the claims in two receipt files under the locked rules. Nothing it tested was shown to be worse than the baseline by more than run-to-run noise and the tolerance. That is not proof that nothing got worse: read what the check could have seen. It treats the recorded runs as independent of each other.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt recorded by this repository's own run on main at b0b0b0b0. TallyLock checked that it is intact. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | not worse | 98.8%, worst 93.8% | 98.8%, worst 93.8% | 0 |
| cost per finished task | not worse | 0.001013, worst 0.001067 | 0.001013, worst 0.001067 | 0 |
| human intervention rate | not worse | 0.0%, worst 0.0% | 0.0%, worst 0.0% | 0 |

- Note: `identical_to_baseline`. 5 candidate runs gave the same results as a baseline run, case by case. That is normal when most cases give the same answer every time. If it surprises you, check that the new version really ran and wrote a new results file.
- Note: `identical_case_results`. 3 candidate attempts have the same case results as an earlier attempt of the candidate plan.

5 of 10 candidate runs gave results. In 5 of 10 candidate runs, the results file `.latest_run_full.json` was missing, was older than the run, or could not be read.

No case broke. 15 of 16 cases passed every baseline run, and each of them passed at least one candidate run.

What this check could see: it would usually notice if 1 case broke, out of the 15 that passed every baseline run, or if 1 case needed a human in every candidate run, out of the 16 that needed none in any baseline run, and a rise of the cost per finished task under 0.000064 USD would look like noise. A drop of the pass rate under 8.8 points can look like noise when it is spread over many cases. More runs find smaller drops: with 20 runs of each version the limit would be about 2.9 points. A rise of the human intervention rate under 11.3 points can look like noise when it is spread over many cases. More runs find smaller rises: with 20 runs of each version the limit would be about 2.9 points.

Baseline: the receipt recorded by this repository's own run on `main` at b0b0b0b0; file SHA-256 31bd1b3f13d8245fbf0af16b607cdc175820d83fac4865d186445cbb121c49cf; plan 0898a7d1 at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.

Candidate: plan 033b3aa2 at commit c0c0c0c0, set `golden set`, lock 0c93914c; 10 runs, 5 completed, 5 failed; file SHA-256 91f7ad6a9bf5205bb15b9106822e1e9913120f5b3976ad9a922ba8402e2fb0e2.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `not used by this check`. This run was not stored. A re-run of this check in another workflow run would not see it.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 10 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.988 mean ± 0.035 (95% CI), worst 0.938; 79 of 80 case runs passed, 0 errors, 0 missing; 10 runs, 5 completed, 5 failed; via deepeval-test-run-v1; lock 0c93914c (16 cases); plan 033b3aa2 (1 of 1 in repo); ledger 208f14dc; tallylock check | cost per finished task 0.001013 USD as declared, worst 0.001067 USD as declared; total 0.080000 USD as declared, 79 finished of 80 case runs, 0 with unknown cost; scope task; 10 runs, 5 completed, 5 failed; via deepeval-test-run-v1; lock 0c93914c (16 cases); plan 033b3aa2 (1 of 1 in repo); ledger 208f14dc; tallylock check | human intervention rate 0.000 (0 of 80 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 10 runs, 5 completed, 5 failed; via deepeval-test-run-v1; lock 0c93914c (16 cases); plan 033b3aa2 (1 of 1 in repo); ledger 208f14dc; tallylock check
```
