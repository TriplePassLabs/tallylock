## TallyLock release check: blocked, not enough runs.

This check compared the claims in two receipt files under the locked rules. It could not tell whether at least one claim got worse.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | not worse | 80.0%, worst 50.0% | 100.0%, worst 100.0% | 0.25 \(25.0 points\) |
| cost per finished task | not enough runs | 0.001250, worst 0.002000 | 0.001000, worst 0.001000 | 0.5 \(50% of the cost\) |
| human intervention rate | not worse | 0.0%, worst 0.0% | 0.0%, worst 0.0% | 0 |

- Blocked: `too_few_runs`. This check is too weak to say that the cost per finished task held. That is not a finding that it got worse. The runs differ so much that a rise of 0.001128 USD would look like noise. Record more runs, or pass --allow-unknown cost when the cost is not something to block on.
- Note: `identical_case_results`. 3 candidate attempts have the same case results as an earlier attempt of the candidate plan.

No case broke. All 40 cases passed every baseline run, and each of them passed at least one candidate run.

What this check could see: it would usually notice if 1 case broke, out of the 40 that passed every baseline run, or if 1 case needed a human in every candidate run, out of the 40 that needed none in any baseline run, and a rise of the cost per finished task under 0.001128 USD would look like noise. A drop of the pass rate under 7.5 points can look like noise when it is spread over many cases. More runs find smaller drops: with 20 runs of each version the limit would be about 3.4 points. A rise of the human intervention rate under 4.5 points can look like noise when it is spread over many cases. More runs find smaller rises: with 20 runs of each version the limit would be about 1.2 points.

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 e53fd2a2e6e46b537f602e29beba9c45080f94f3b9f11a3e4315ad798e83ea2e; plan 6fb49581 at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.

Candidate: plan 2501ab39 at commit c0c0c0c0, set `golden set`, lock aec6c32f; 5 runs, 5 completed, 0 failed; file SHA-256 d513f7693b5441a7d3dd7ffc35d2e43a66fda3a8273526e28a95b351c42580db.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.800 mean ± 0.341 (95% CI), worst 0.500; 160 of 200 case runs passed, 0 errors, 0 missing; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock aec6c32f (40 cases); plan 2501ab39 (1 of 1 in repo); ledger a1ddef41; tallylock check | cost per finished task 0.001250 USD as declared, worst 0.002000 USD as declared; total 0.200000 USD as declared, 160 finished of 200 case runs, 0 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock aec6c32f (40 cases); plan 2501ab39 (1 of 1 in repo); ledger a1ddef41; tallylock check | human intervention rate 0.000 (0 of 200 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock aec6c32f (40 cases); plan 2501ab39 (1 of 1 in repo); ledger a1ddef41; tallylock check
```
