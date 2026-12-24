## TallyLock release check: blocked, only 2 of the 5 candidate runs gave results.

This check compared the claims in two receipt files under the locked rules. It could not tell whether at least one claim got worse.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt recorded by this repository's own run on main at b0b0b0b0. TallyLock checked that it is intact. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | not enough runs | 96.9%, worst 93.8% | 98.8%, worst 93.8% | 0 |
| cost per finished task | not enough runs | 0.001032, worst 0.001067 | 0.001013, worst 0.001067 | 0 |
| human intervention rate | not enough runs | 0.0%, worst 0.0% | 0.0%, worst 0.0% | 0 |

- Blocked: `too_many_failed_runs`. The candidate plan holds 3 failed attempts; at most 0 are allowed. If they failed for a reason outside the version, such as an outage, run the workflow again.
- Blocked: `too_few_runs`. Only 2 of the 5 candidate runs gave results, and an answer needs at least 3 on each side. In 3 of 5 candidate runs, the results file `.latest_run_full.json` was missing, was older than the run, or could not be read.

Next: open the log of this check. It says for each run what was wrong. Repair it and push again, or run the workflow again if it was an outage.

Baseline: the receipt recorded by this repository's own run on `main` at b0b0b0b0; file SHA-256 23cbe9737f58accc740197469731d73bbae90a614eee2d45b9b1e14eb341fbdb; plan 0898a7d1 at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.

Candidate: plan 3602af60 at commit c0c0c0c0, set `golden set`, lock 0c93914c; 5 runs, 2 completed, 3 failed; file SHA-256 1f4d02cae1fc299fbbd0ee41aa892abc6ec17b8c0b6d44815bd4abf0156e759c.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `not used by this check`. This run was not stored. A re-run of this check in another workflow run would not see it.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.969 mean ± 0.398 (95% CI), worst 0.938; 31 of 32 case runs passed, 0 errors, 0 missing; 5 runs, 2 completed, 3 failed; via deepeval-test-run-v1; lock 0c93914c (16 cases); plan 3602af60 (1 of 1 in repo); ledger f97cddd1; tallylock check | cost per finished task 0.001032 USD as declared, worst 0.001067 USD as declared; total 0.032000 USD as declared, 31 finished of 32 case runs, 0 with unknown cost; scope task; 5 runs, 2 completed, 3 failed; via deepeval-test-run-v1; lock 0c93914c (16 cases); plan 3602af60 (1 of 1 in repo); ledger f97cddd1; tallylock check | human intervention rate 0.000 (0 of 32 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 5 runs, 2 completed, 3 failed; via deepeval-test-run-v1; lock 0c93914c (16 cases); plan 3602af60 (1 of 1 in repo); ledger f97cddd1; tallylock check
```
