## TallyLock release check: passed, no clear change overall, but 3 cases broke.

This check compared the claims in two receipt files under the locked rules. It found cases that got worse, more than chance explains, but no average that was shown to be worse by more than run-to-run noise and the tolerance. Read the reasons, and what the check could have seen. It treats the recorded runs as independent of each other.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | not worse | 80.7%, worst 76.7% | 84.0%, worst 80.0% | 0.05 \(5.0 points\) |
| cost per finished task | unclear | 0.001240, worst 0.001304 | 0.001190, worst 0.001250 | 0 |
| human intervention rate | not worse | 0.0%, worst 0.0% | 0.0%, worst 0.0% | 0 |

- Warning: `cases_broken`. 3 of 30 cases passed every baseline run and no candidate run, more than chance explains. The pass rate fell by no more than the tolerance of 0.05 \(5.0 points\), so this is a warning and not a block. Look at these cases.
- Warning: `claim_unclear`. The cost per finished task rose from 0.001190 to 0.001240 USD. This check cannot tell it from noise: with nothing changed, a rise this large shows up about 15 times in 100.
- Note: `identical_case_results`. 1 candidate attempt has the same case results as an earlier attempt of the candidate plan.

Broken cases (3). They passed every baseline run and no candidate run:
- `case-001`
- `case-002`
- `case-003`

2 cases failed every baseline run and passed every candidate run:
- `case-004`
- `case-005`

What this check could see: it would usually notice if 2 cases broke, out of the 22 that passed every baseline run, or if 1 case needed a human in every candidate run, out of the 30 that needed none in any baseline run, and a rise of the cost per finished task under 0.000170 USD would look like noise. A drop of the pass rate under 9.4 points can look like noise when it is spread over many cases. More runs find smaller drops: with 20 runs of each version the limit would be about 4.0 points. A rise of the human intervention rate under 6.0 points can look like noise when it is spread over many cases. More runs find smaller rises: with 20 runs of each version the limit would be about 1.5 points.

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 27b106609a940201de4cdd6d369cd42fc738617bd8eda1f3d3e3e16303786565; plan c69f1684 at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.

Candidate: plan dcf5e445 at commit c0c0c0c0, set `golden set`, lock 2a6a1d6e; 5 runs, 5 completed, 0 failed; file SHA-256 b2303e31fc93321c137ed0b25474d3434f4e63dd1694ae5eae608ae4d7117a18.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.807 mean ± 0.075 (95% CI), worst 0.767; 121 of 150 case runs passed, 0 errors, 0 missing; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 2a6a1d6e (30 cases); plan dcf5e445 (1 of 1 in repo); ledger 4cfb460b; tallylock check | cost per finished task 0.001240 USD as declared, worst 0.001304 USD as declared; total 0.150000 USD as declared, 121 finished of 150 case runs, 0 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 2a6a1d6e (30 cases); plan dcf5e445 (1 of 1 in repo); ledger 4cfb460b; tallylock check | human intervention rate 0.000 (0 of 150 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 2a6a1d6e (30 cases); plan dcf5e445 (1 of 1 in repo); ledger 4cfb460b; tallylock check
```
