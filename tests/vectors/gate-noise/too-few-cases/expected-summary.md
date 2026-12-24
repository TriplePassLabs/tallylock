## TallyLock release check: blocked, not enough runs.

This check compared the claims in two receipt files under the locked rules. It could not tell whether at least one claim got worse.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | not enough runs | 100.0%, worst 100.0% | 100.0%, worst 100.0% | 0 |
| cost per finished task | not worse | 0.001000, worst 0.001000 | 0.001000, worst 0.001000 | 0 |
| human intervention rate | not enough runs | 0.0%, worst 0.0% | 0.0%, worst 0.0% | 0 |

- Blocked: `too_few_runs`. This check is too weak to say that the pass rate held. That is not a finding that it got worse. If 1 of 10 cases broke outright, it might not notice, and the policy asks it to. Record at least 5 runs of each version to notice that.
- Blocked: `too_few_runs`. This check is too weak to say that the human intervention rate held. That is not a finding that it got worse. If 1 of 10 cases now always needed a human, it might not notice, and the policy asks it to. Record at least 5 runs of each version to notice that.
- Note: `identical_case_results`. 2 candidate attempts have the same case results as an earlier attempt of the candidate plan.

No case broke. All 10 cases passed every run on both sides.

What this check could see: it would usually notice if 2 cases broke, out of the 10 that passed every baseline run, or if 2 cases needed a human in every candidate run, out of the 10 that needed none in any baseline run. A drop of the pass rate under 20.0 points can look like noise when it is spread over many cases. More runs find smaller drops: with 12 runs of each version the limit would be about 5.0 points. A rise of the human intervention rate under 30.0 points can look like noise when it is spread over many cases. More runs find smaller rises: with 12 runs of each version the limit would be about 7.5 points.
Five runs of each version can see smaller changes than three.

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
