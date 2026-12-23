## TallyLock release check: blocked, not enough runs.

This check compared the claims in two receipt files under the locked rules. It could not tell whether at least one claim got worse.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | not enough runs | 1.000, worst 1.000 | 1.000, worst 1.000 | 0 |
| cost per finished task | not worse | 0.001000, worst 0.001000 | 0.001000, worst 0.001000 | 0% |
| human intervention rate | not enough runs | 0.000, worst 0.000 | 0.000, worst 0.000 | 0 |

- Note: `identical_to_baseline`. 3 candidate runs gave the same results as a baseline run, case by case. That is normal when most cases give the same answer every time. If it surprises you, check that the new version really ran and wrote a new results file.
- Note: `identical_case_results`. 2 candidate attempts have the same case results as an earlier attempt of the candidate plan.
- Blocked: `too_few_runs`. This check is too weak to say that the pass rate held. That is not a finding that it got worse. It would usually notice only if 2 of 10 cases that always passed broke, and the policy asks it to notice 1 of 10. Record at least 5 runs a side: for cases like these that should be enough.
- Blocked: `too_few_runs`. This check is too weak to say that the human intervention rate held. That is not a finding that it got worse. It would usually notice only if 2 of 10 cases that never needed a human now always needed one, and the policy asks it to notice 1 of 10. Record at least 5 runs a side: for cases like these that should be enough.

No case broke. All 10 cases passed every run on both sides.

What this check could see: it would usually notice if 2 of 10 cases that always passed broke, or if 2 of 10 cases that never needed a human now always needed one.
Five runs a side can see smaller changes than three.

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 edd16c5fa55b9929d1f2f360919468e773e6e14abb52dade28490b2e9ce20584; plan bc079808 at commit b0b0b0b0; 3 runs, 3 completed, 0 failed.

Candidate: plan b97e5bc8 at commit c0c0c0c0, set `golden set`, lock dbb2868f; 3 runs, 3 completed, 0 failed; file SHA-256 12f688988fa4b52612cfe1f335c6a545722cef6a036835f309e0878b62558ab0.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 3 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 1.000 mean ± 0.000 (95% CI), worst 1.000; 30 of 30 case runs passed, 0 errors, 0 missing; 3 runs, 3 completed, 0 failed; via deepeval-test-run-v1; lock dbb2868f (10 cases); plan b97e5bc8 (1 of 1 in repo); ledger e464069f; tallylock check | cost per finished task 0.001000 USD as declared, worst 0.001000 USD as declared; total 0.030000 USD as declared, 30 finished of 30 case runs, 0 with unknown cost; scope task; 3 runs, 3 completed, 0 failed; via deepeval-test-run-v1; lock dbb2868f (10 cases); plan b97e5bc8 (1 of 1 in repo); ledger e464069f; tallylock check | human intervention rate 0.000 (0 of 30 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 3 runs, 3 completed, 0 failed; via deepeval-test-run-v1; lock dbb2868f (10 cases); plan b97e5bc8 (1 of 1 in repo); ledger e464069f; tallylock check
```
