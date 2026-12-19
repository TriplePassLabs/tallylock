## TallyLock release check: blocked.

This check compared the claims in two receipt files under the locked rules: at least one gated claim was worse than the baseline's, could not be compared, or the check did not complete.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | not worse | 0.833, worst 0.667 | 0.833, worst 0.667 | 0 |
| cost per finished task | not worse | 0.001200, worst 0.001500 | 0.001200, worst 0.001500 | 0% |
| human intervention rate | not worse | 0.167, worst 0.333 | 0.167, worst 0.333 | 0 |

- Blocked: `anchor_lock_changed`. The candidate's lock 671bab74 differs from the anchor's lock 55c1b209, so no claim was compared.

Baseline: receipt file from release v1.3.0, immutable; file SHA-256 54a537d328badd37a68a60b9ba7e7b8dafe96fd67b73d442ad0247b912a1bcd8; plan 23633542 at commit b0b0b0b0; 2 runs, 2 completed, 0 failed.

Candidate: plan 6f0b3554 at commit c0c0c0c0, set golden set, lock 671bab74; 2 runs, 2 completed, 0 failed; file SHA-256 c78f60995664b78f9ff345ef77566e8df49749a695bd94b971af77bcca4a9764.

0 earlier plans since the baseline, 0 blocked.

Anchor: release v1.0.0, plan 85c5a8a2: pass rate not compared, cost per finished task not compared, human intervention rate not compared.

The anchor release v1.0.0 used lock 55c1b209; the candidate uses 671bab74. A lock change blocks unless accepted.

Ledger store (declared): branch, redacted.

Run 101, attempt 1 (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds 2 of the 3 attempts this plan allows. It cannot rule out later attempts left out of the file.

Candidate claim set:

```text
pass rate 0.833 mean ± 2.118 (95% CI), worst 0.667; 5 of 6 case runs passed, 0 errors, 0 missing; 2 runs, 2 completed, 0 failed; via deepeval-test-run-v1; lock 671bab74 (3 cases); plan 6f0b3554 (1 of 1 in repo); ledger c796e205; tallylock check | cost per finished task 0.001200 USD as declared, worst 0.001500 USD as declared; total 0.006000 USD as declared, 5 finished of 6 case runs, 0 with unknown cost; scope task; 2 runs, 2 completed, 0 failed; via deepeval-test-run-v1; lock 671bab74 (3 cases); plan 6f0b3554 (1 of 1 in repo); ledger c796e205; tallylock check | human intervention rate 0.167 (1 of 6 case runs, 0 of them missing, 1 interventions), worst 0.333; rule f021c164; 2 runs, 2 completed, 0 failed; via deepeval-test-run-v1; lock 671bab74 (3 cases); plan 6f0b3554 (1 of 1 in repo); ledger c796e205; tallylock check
```
