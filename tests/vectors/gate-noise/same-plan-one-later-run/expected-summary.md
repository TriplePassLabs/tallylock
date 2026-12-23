## TallyLock release check: blocked, not enough runs.

This check compared the claims in two receipt files under the locked rules. It could not tell whether at least one claim got worse.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | not enough runs | 0.633, worst 0.633 | 0.907, worst 0.867 | 0 |
| cost per finished task | not enough runs | 0.001579, worst 0.001579 | 0.001103, worst 0.001154 | 0% |
| human intervention rate | not enough runs | 0.000, worst 0.000 | 0.000, worst 0.000 | 0 |

- Warning: `same_plan`. The baseline and the candidate are the same plan 137cb9af: the plan is compared with its own longer ledger.
- Note: `identical_to_baseline`. 2 candidate runs gave the same results as a baseline run, case by case. That is normal when most cases give the same answer every time. If it surprises you, check that the new version really ran and wrote a new results file.
- Note: `identical_case_results`. 1 candidate attempt has the same case results as an earlier attempt of the candidate plan.
- Blocked: `too_few_runs`. Too few runs to judge: the baseline has 5 completed runs and the candidate has 1, and each side needs at least 3. Both files hold the same plan, so only its runs after the baseline's last one count for the candidate. Record 5 runs a side.

Broken cases (7). They passed every baseline run and no candidate run:
- `case-001`
- `case-002`
- `case-003`
- `case-004`
- `case-006`
- `case-008`
- `case-010`

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 25dd2b9b0600ff77bd2a8a8c1b47ffa211750bf4130f47cdde7383c9d849f1f4; plan 137cb9af at commit c0c0c0c0; 5 runs, 5 completed, 0 failed.

Candidate: plan 137cb9af at commit c0c0c0c0, set `golden set`, lock 4bfa3ecc; 6 runs, 6 completed, 0 failed; file SHA-256 f00a42edb77c75b289af476b3ac462abbaa4f840a56ba63517e8e9bfcf72d499.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds 6 of the 10 attempts this plan allows. It cannot rule out later attempts left out of the file.

Candidate claim set:

```text
pass rate 0.861 mean ± 0.123 (95% CI), worst 0.633; 155 of 180 case runs passed, 0 errors, 0 missing; 6 runs, 6 completed, 0 failed; via deepeval-test-run-v1; lock 4bfa3ecc (30 cases); plan 137cb9af (1 of 1 in repo); ledger 8156e361; tallylock check | cost per finished task 0.001161 USD as declared, worst 0.001579 USD as declared; total 0.180000 USD as declared, 155 finished of 180 case runs, 0 with unknown cost; scope task; 6 runs, 6 completed, 0 failed; via deepeval-test-run-v1; lock 4bfa3ecc (30 cases); plan 137cb9af (1 of 1 in repo); ledger 8156e361; tallylock check | human intervention rate 0.000 (0 of 180 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 6 runs, 6 completed, 0 failed; via deepeval-test-run-v1; lock 4bfa3ecc (30 cases); plan 137cb9af (1 of 1 in repo); ledger 8156e361; tallylock check
```
