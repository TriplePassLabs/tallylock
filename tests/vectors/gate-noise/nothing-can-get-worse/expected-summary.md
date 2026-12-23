## TallyLock release check: passed, no clear change.

This check compared the claims in two receipt files under the locked rules. Nothing it tested was shown to be worse than the baseline by more than run-to-run noise and the tolerance. That is not proof that nothing got worse: read what the check could have seen. It treats the recorded runs as independent of each other.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | not worse | 0.000, worst 0.000 | 0.000, worst 0.000 | 0 |
| cost per finished task | unknown | none, worst unbounded | none, worst unbounded | 0% |
| human intervention rate | not worse | 1.000, worst 1.000 | 1.000, worst 1.000 | 0 |

- Note: `identical_to_baseline`. 5 candidate runs gave the same results as a baseline run, case by case. That is normal when most cases give the same answer every time. If it surprises you, check that the new version really ran and wrote a new results file.
- Note: `identical_case_results`. 4 candidate attempts have the same case results as an earlier attempt of the candidate plan.
- Warning: `claim_unknown`. The cost per finished task could not be compared with the baseline's: no baseline run finished a task.

What this check could see: it would usually notice if 1 of 10 cases that always passed broke, or if 1 of 10 cases that never needed a human now always needed one.

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 607f96d396f8b99ecfc76ea5ec032fc068a26c04cf593e2ca3415d3a983d5221; plan 64ebf593 at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.

Candidate: plan 0e90f142 at commit c0c0c0c0, set `golden set`, lock dbb2868f; 5 runs, 5 completed, 0 failed; file SHA-256 2d90f764a5bfe8d3a3cbe864e562b4e75c927cdd4a1d296c889d79527ec12c43.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.000 mean ± 0.000 (95% CI), worst 0.000; 0 of 50 case runs passed, 0 errors, 0 missing; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock dbb2868f (10 cases); plan 0e90f142 (1 of 1 in repo); ledger b1bd7e6d; tallylock check | cost per finished task none USD as declared, worst unbounded USD as declared; total 0.050000 USD as declared, 0 finished of 50 case runs, 0 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock dbb2868f (10 cases); plan 0e90f142 (1 of 1 in repo); ledger b1bd7e6d; tallylock check | human intervention rate 1.000 (50 of 50 case runs, 0 of them missing, 50 interventions), worst 1.000; rule f021c164; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock dbb2868f (10 cases); plan 0e90f142 (1 of 1 in repo); ledger b1bd7e6d; tallylock check
```
