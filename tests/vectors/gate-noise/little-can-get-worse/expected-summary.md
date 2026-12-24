## TallyLock release check: passed, no clear change.

This check compared the claims in two receipt files under the locked rules. Nothing it tested was shown to be worse than the baseline by more than run-to-run noise and the tolerance. That is not proof that nothing got worse: read what the check could have seen. It treats the recorded runs as independent of each other.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | not worse | 10.0%, worst 10.0% | 10.0%, worst 10.0% | 0 |
| cost per finished task | not worse | 0.010000, worst 0.010000 | 0.010000, worst 0.010000 | 0 |
| human intervention rate | not worse | 90.0%, worst 90.0% | 90.0%, worst 90.0% | 0 |

- Note: `identical_to_baseline`. 5 candidate runs gave the same results as a baseline run, case by case. That is normal when most cases give the same answer every time. If it surprises you, check that the new version really ran and wrote a new results file.
- Note: `identical_case_results`. 4 candidate attempts have the same case results as an earlier attempt of the candidate plan.

No case broke. 1 of 10 cases passed every baseline run, and it passed every candidate run too.

What this check could see: it would usually notice if 1 case broke, the only one that passed every baseline run, or if 1 case needed a human in every candidate run, the only one that needed none in any baseline run. Spread over many cases, a drop of the pass rate of any size can look like noise. More runs help: with 20 runs of each version, only one under about 3.0 points could. Spread over many cases, a rise of the human intervention rate of any size can look like noise. More runs help: with 20 runs of each version, only one under about 4.5 points could.

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 72fed4c3f3d42a7baadd2ac36fff52427d33902d19388f52862496f4cbce9296; plan 64ebf593 at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.

Candidate: plan 0e90f142 at commit c0c0c0c0, set `golden set`, lock dbb2868f; 5 runs, 5 completed, 0 failed; file SHA-256 f9ed59f87bd1c13f67a5c1d210d3db014e369801b177fd962a81ef6ae05aa41e.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.100 mean ± 0.000 (95% CI), worst 0.100; 5 of 50 case runs passed, 0 errors, 0 missing; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock dbb2868f (10 cases); plan 0e90f142 (1 of 1 in repo); ledger ac929687; tallylock check | cost per finished task 0.010000 USD as declared, worst 0.010000 USD as declared; total 0.050000 USD as declared, 5 finished of 50 case runs, 0 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock dbb2868f (10 cases); plan 0e90f142 (1 of 1 in repo); ledger ac929687; tallylock check | human intervention rate 0.900 (45 of 50 case runs, 0 of them missing, 45 interventions), worst 0.900; rule f021c164; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock dbb2868f (10 cases); plan 0e90f142 (1 of 1 in repo); ledger ac929687; tallylock check
```
