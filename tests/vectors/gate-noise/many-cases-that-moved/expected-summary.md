## TallyLock release check: passed, no clear change.

This check compared the claims in two receipt files under the locked rules. Nothing it tested was shown to be worse than the baseline by more than run-to-run noise and the tolerance. That is not proof that nothing got worse: read what the check could have seen. It treats the recorded runs as independent of each other.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | not worse | 94.0%, worst 70.0% | 94.0%, worst 70.0% | 0 |
| cost per finished task | not enough runs | 0.001064, worst 0.001429 | 0.001064, worst 0.001429 | 0 |
| human intervention rate | not worse | 2.0%, worst 5.0% | 3.0%, worst 5.0% | 0 |

- Warning: `too_few_runs`. This check is too weak to say that the cost per finished task held. That is not a finding that it got worse. The runs differ so much that a rise of 0.000407 USD would look like noise. Record more runs.

No case broke. 28 of 40 cases passed every baseline run, and each of them passed at least one candidate run.

What this check could see: it would usually notice if 1 case broke, out of the 28 that passed every baseline run, or if 1 case needed a human in every candidate run, out of the 38 that needed none in any baseline run, and a rise of the cost per finished task under 0.000407 USD would look like noise. A drop of the pass rate under 6.5 points can look like noise when it is spread over many cases. More runs find smaller drops: with 20 runs of each version the limit would be about 2.9 points. A rise of the human intervention rate under 6.5 points can look like noise when it is spread over many cases. More runs find smaller rises: with 20 runs of each version the limit would be about 2.4 points.

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 5855e2f387b17cc1a26b8cb5056a82a18429db986e950e3591299c71a3eeadee; plan a28e5219 at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.

Candidate: plan 90c1f293 at commit c0c0c0c0, set `golden set`, lock dceb180e; 5 runs, 5 completed, 0 failed; file SHA-256 df2582568c4722968b28428651cf159a0026f84e4d2f1ef7d87d6ca03f4b6f5b.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.940 mean ± 0.167 (95% CI), worst 0.700; 188 of 200 case runs passed, 0 errors, 0 missing; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock dceb180e (40 cases); plan 90c1f293 (1 of 1 in repo); ledger 29aefda9; tallylock check | cost per finished task 0.001064 USD as declared, worst 0.001429 USD as declared; total 0.200000 USD as declared, 188 finished of 200 case runs, 0 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock dceb180e (40 cases); plan 90c1f293 (1 of 1 in repo); ledger 29aefda9; tallylock check | human intervention rate 0.020 (4 of 200 case runs, 0 of them missing, 4 interventions), worst 0.050; rule f021c164; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock dceb180e (40 cases); plan 90c1f293 (1 of 1 in repo); ledger 29aefda9; tallylock check
```
