## TallyLock release check: blocked, not enough runs.

This check compared the claims in two receipt files under the locked rules. It could not tell whether at least one claim got worse.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | not enough runs | 50.0%, worst 0.0% | 50.0%, worst 0.0% | 0 |
| cost per finished task | not enough runs | 0.002000, worst unbounded | 0.002000, worst unbounded | 0 |
| human intervention rate | not worse | 0.0%, worst 0.0% | 0.0%, worst 0.0% | 0 |

- Blocked: `too_few_runs`. This check is too weak to say that the pass rate held. That is not a finding that it got worse. If 1 of 10 cases broke outright, it might not notice, and the policy asks it to. Record at least 7 runs of each version to notice that.
- Blocked: `too_few_runs`. This check is too weak to say that the cost per finished task held. That is not a finding that it got worse. The runs differ so much that a rise of 0.001919 USD would look like noise. Record more runs.
- Note: `identical_case_results`. 1 candidate attempt has the same case results as an earlier attempt of the candidate plan.

What this check could see: it would usually notice if 1 case needed a human in every candidate run, out of the 10 that needed none in any baseline run, and a rise of the cost per finished task under 0.001919 USD would look like noise. A drop of the pass rate under 28.0 points can look like noise when it is spread over many cases. More runs find smaller drops: with 20 runs of each version the limit would be about 12.0 points. A rise of the human intervention rate under 18.0 points can look like noise when it is spread over many cases. More runs find smaller rises: with 20 runs of each version the limit would be about 4.5 points.

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 b1495ad69e9aa1a980a46501e7be8790cc91b6de315efe9366398dc23337935d; plan 64ebf593 at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.

Candidate: plan 0e90f142 at commit c0c0c0c0, set `golden set`, lock dbb2868f; 5 runs, 5 completed, 0 failed; file SHA-256 0615f38925aa7a8d70bfe1aa4aa7335ee9a0ac81800b2cf539501a2d29760a71.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.500 mean ± 0.439 (95% CI), worst 0.000; 25 of 50 case runs passed, 0 errors, 0 missing; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock dbb2868f (10 cases); plan 0e90f142 (1 of 1 in repo); ledger a11341d2; tallylock check | cost per finished task 0.002000 USD as declared, worst unbounded USD as declared; total 0.050000 USD as declared, 25 finished of 50 case runs, 0 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock dbb2868f (10 cases); plan 0e90f142 (1 of 1 in repo); ledger a11341d2; tallylock check | human intervention rate 0.000 (0 of 50 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock dbb2868f (10 cases); plan 0e90f142 (1 of 1 in repo); ledger a11341d2; tallylock check
```
