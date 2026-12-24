## TallyLock release check: blocked, no clear change.

This check compared the claims in two receipt files under the locked rules. It could not compare the candidate with the anchor.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt recorded by this repository's own run on main at b0b0b0b0. TallyLock checked that it is intact. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | not worse | 100.0%, worst 100.0% | 100.0%, worst 100.0% | 0 |
| cost per finished task | not worse | 0.001000, worst 0.001000 | 0.001000, worst 0.001000 | 0 |
| human intervention rate | not worse | 0.0%, worst 0.0% | 0.0%, worst 0.0% | 0 |

- Blocked: `anchor_lock_changed`. The lock changed since the anchor, release `v1.0.1` \(1 case is gone\), so nothing was compared with it. To let the change pass without this comparison, use --on-lock-change accept:0c93914c097209cd18349be77af8d7e15289bbfc5d0476fc0be724b8996b960d, which accepts this lock and no other. In the action, the option on-lock-change takes the same value.
- Note: `identical_to_baseline`. 5 candidate runs gave the same results as a baseline run, case by case. That is normal when most cases give the same answer every time. If it surprises you, check that the new version really ran and wrote a new results file.
- Note: `identical_case_results`. 4 candidate attempts have the same case results as an earlier attempt of the candidate plan.

Case that is gone since the anchor, release `v1.0.1` (1):
- `case-017`

No case broke against the baseline. All 16 cases passed every run on both sides.

What this check could see: it would usually notice if 1 case broke, out of the 16 that passed every baseline run, or if 1 case needed a human in every candidate run, out of the 16 that needed none in any baseline run. A drop of the pass rate under 7.5 points can look like noise when it is spread over many cases. More runs find smaller drops: with 20 runs of each version the limit would be about 1.9 points. A rise of the human intervention rate under 11.3 points can look like noise when it is spread over many cases. More runs find smaller rises: with 20 runs of each version the limit would be about 2.9 points.

Baseline: the receipt recorded by this repository's own run on `main` at b0b0b0b0; file SHA-256 4c081a18e6b51ed75e62b0569387d248cbfc65ddd9a05785d3455cc873c4525c; plan 0898a7d1 at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.

Candidate: plan 3602af60 at commit c0c0c0c0, set `golden set`, lock 0c93914c; 5 runs, 5 completed, 0 failed; file SHA-256 dd3934372863139ae259bfc2f10e6588f77ca9fe07da4c5003ca2ea72f5a46e5.

0 earlier plans since the baseline, 0 blocked.

Anchor: release `v1.0.1`, plan 6c7172a2: pass rate not compared, cost per finished task not compared, human intervention rate not compared.

The anchor release `v1.0.1` used lock 25dd5c34; the candidate uses 0c93914c. A lock change blocks unless accepted.

Ledger store (declared): `not used by this check`. This run was not stored. A re-run of this check in another workflow run would not see it.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 1.000 mean ± 0.000 (95% CI), worst 1.000; 80 of 80 case runs passed, 0 errors, 0 missing; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 0c93914c (16 cases); plan 3602af60 (1 of 1 in repo); ledger 0e47d81a; tallylock check | cost per finished task 0.001000 USD as declared, worst 0.001000 USD as declared; total 0.080000 USD as declared, 80 finished of 80 case runs, 0 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 0c93914c (16 cases); plan 3602af60 (1 of 1 in repo); ledger 0e47d81a; tallylock check | human intervention rate 0.000 (0 of 80 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 0c93914c (16 cases); plan 3602af60 (1 of 1 in repo); ledger 0e47d81a; tallylock check
```
