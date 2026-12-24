## TallyLock release check: passed, no clear change.

This check compared the claims in two receipt files under the locked rules. Nothing it tested was shown to be worse than the baseline by more than run-to-run noise and the tolerance. That is not proof that nothing got worse: read what the check could have seen. It treats the recorded runs as independent of each other.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | not worse | 100.0%, worst 100.0% | 100.0%, worst 100.0% | 0 |
| cost per finished task | not worse | 0.001000, worst 0.001100 | 0.001000, worst 0.001100 | 0 |
| human intervention rate | not worse | 0.0%, worst 0.0% | 0.0%, worst 0.0% | 0 |

- Note: `cases_added`. 1 case is new in the candidate's lock and passed 4 of 4 times. The baseline does not have it, so it was not compared, and the numbers here are those of the other 20 cases.
- Note: `identical_to_baseline`. 4 candidate runs gave the same results as a baseline run, case by case. That is normal when most cases give the same answer every time. If it surprises you, check that the new version really ran and wrote a new results file.
- Note: `identical_case_results`. 1 candidate attempt has the same case results as an earlier attempt of the candidate plan.

No case broke. All 20 cases passed every run on both sides.

What this check could see: it would usually notice if 2 cases broke, out of the 20 that passed every baseline run, or if 2 cases needed a human in every candidate run, out of the 20 that needed none in any baseline run, and a rise of the cost per finished task under 0.000215 USD would look like noise. A drop of the pass rate under 7.5 points can look like noise when it is spread over many cases. More runs find smaller drops: with 16 runs of each version the limit would be about 1.9 points. A rise of the human intervention rate under 11.3 points can look like noise when it is spread over many cases. More runs find smaller rises: with 16 runs of each version the limit would be about 2.9 points.
Five runs of each version can see smaller changes than three.

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 327ca1c313843926d42caf83f72c6f36502f129fbe6e84e9c7c98a00acf9155b; plan 4943309e at commit b0b0b0b0; 4 runs, 4 completed, 0 failed.

Candidate: plan 22f91fae at commit c0c0c0c0, set `golden set`, lock f915bae0; 4 runs, 4 completed, 0 failed; file SHA-256 9c6f10fd318d32c1fc92cd1954fb81b40e9a61c1fb5e067e28e3fdaad810c6fe.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 4 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 1.000 mean ± 0.000 (95% CI), worst 1.000; 84 of 84 case runs passed, 0 errors, 0 missing; 4 runs, 4 completed, 0 failed; via deepeval-test-run-v1; lock f915bae0 (21 cases); plan 22f91fae (1 of 1 in repo); ledger f25ef0a6; tallylock check | cost per finished task 0.429524 USD as declared, worst 0.429619 USD as declared; total 36.080000 USD as declared, 84 finished of 84 case runs, 0 with unknown cost; scope task; 4 runs, 4 completed, 0 failed; via deepeval-test-run-v1; lock f915bae0 (21 cases); plan 22f91fae (1 of 1 in repo); ledger f25ef0a6; tallylock check | human intervention rate 0.000 (0 of 84 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 4 runs, 4 completed, 0 failed; via deepeval-test-run-v1; lock f915bae0 (21 cases); plan 22f91fae (1 of 1 in repo); ledger f25ef0a6; tallylock check
```
