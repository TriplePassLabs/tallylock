## TallyLock release check: passed, no clear change.

Warning: `errors`. 5 of 50 baseline results are errors and count as failed, so the baseline may look worse than it was. Record it again before you trust this answer.

This check compared the claims in two receipt files under the locked rules. Nothing it tested was shown to be worse than the baseline by more than run-to-run noise and the tolerance. That is not proof that nothing got worse: read what the check could have seen. It treats the recorded runs as independent of each other.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | not worse | 92.0%, worst 60.0% | 90.0%, worst 50.0% | 0 |
| cost per finished task | not enough runs | 0.001087, worst 0.001667 | 0.001111, worst 0.002000 | 0 |
| human intervention rate | not worse | 0.0%, worst 0.0% | 0.0%, worst 0.0% | 0 |

- Warning: `too_few_runs`. This check is too weak to say that the cost per finished task held. That is not a finding that it got worse. The runs differ so much that a rise of 0.000892 USD would look like noise. Record more runs.
- Note: `identical_case_results`. 3 candidate attempts have the same case results as an earlier attempt of the candidate plan.

No case broke. 5 of 10 cases passed every baseline run, and each of them passed at least one candidate run.

4 of 50 candidate results are errors and count as failed.

What this check could see: it would usually notice if 1 case broke, out of the 5 that passed every baseline run, or if 1 case needed a human in every candidate run, out of the 10 that needed none in any baseline run, and a rise of the cost per finished task under 0.000892 USD would look like noise. A drop of the pass rate under 20.0 points can look like noise when it is spread over many cases. More runs find smaller drops: with 20 runs of each version the limit would be about 7.5 points. A rise of the human intervention rate under 18.0 points can look like noise when it is spread over many cases. More runs find smaller rises: with 20 runs of each version the limit would be about 4.5 points.

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 466cd9908fc2a555bb7248ecc86396b0be8841ae0849892e631d692bc0ed70d9; plan 64ebf593 at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.

Candidate: plan 0e90f142 at commit c0c0c0c0, set `golden set`, lock dbb2868f; 5 runs, 5 completed, 0 failed; file SHA-256 b9d0407371e2c401bc6b2ae56d2dcf77ec90812755d40786aa201128b0b253e9.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.920 mean ± 0.223 (95% CI), worst 0.600; 46 of 50 case runs passed, 4 errors, 0 missing; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock dbb2868f (10 cases); plan 0e90f142 (1 of 1 in repo); ledger f874596f; tallylock check | cost per finished task 0.001087 USD as declared, worst 0.001667 USD as declared; total 0.050000 USD as declared, 46 finished of 50 case runs, 0 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock dbb2868f (10 cases); plan 0e90f142 (1 of 1 in repo); ledger f874596f; tallylock check | human intervention rate 0.000 (0 of 50 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock dbb2868f (10 cases); plan 0e90f142 (1 of 1 in repo); ledger f874596f; tallylock check
```
