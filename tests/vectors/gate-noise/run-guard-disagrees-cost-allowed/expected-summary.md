## TallyLock release check: passed, the runs disagree with each other.

This check compared the claims in two receipt files under the locked rules. Nothing it tested was shown to be worse than the baseline by more than run-to-run noise and the tolerance. That is not proof that nothing got worse: read what the check could have seen. It treats the recorded runs as independent of each other.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | unclear | 90.0%, worst 50.0% | 100.0%, worst 100.0% | 0 |
| cost per finished task | not enough runs | 0.001111, worst 0.002000 | 0.001000, worst 0.001000 | 0 |
| human intervention rate | not worse | 0.0%, worst 0.0% | 0.0%, worst 0.0% | 0 |

- Warning: `claim_unclear`. The pass rate fell from 100.0% to 90.0%. The drop is more than case noise explains, but only some of the runs show it.
- Warning: `runs_disagree`. The runs disagree with each other about the pass rate, even without the candidate's worst runs. Something such as an outage may have hit some of them. They stay in the stored record when the workflow runs again, so make a new commit.
- Warning: `too_few_runs`. This check is too weak to say that the cost per finished task held. That is not a finding that it got worse. The runs differ so much that a rise of 0.000921 USD would look like noise. Record more runs.
- Note: `identical_case_results`. 3 candidate attempts have the same case results as an earlier attempt of the candidate plan.

Cases that passed less often (20). The largest moves come first, and one case alone can also move by chance:
- `case-001`: 5 of 5 runs before, 4 of 5 now
- `case-002`: 5 of 5 runs before, 4 of 5 now
- `case-003`: 5 of 5 runs before, 4 of 5 now
- `case-004`: 5 of 5 runs before, 4 of 5 now
- `case-005`: 5 of 5 runs before, 4 of 5 now
- `case-006`: 5 of 5 runs before, 4 of 5 now
- `case-007`: 5 of 5 runs before, 4 of 5 now
- `case-008`: 5 of 5 runs before, 4 of 5 now
- `case-009`: 5 of 5 runs before, 4 of 5 now
- `case-010`: 5 of 5 runs before, 4 of 5 now
- `case-011`: 5 of 5 runs before, 4 of 5 now
- `case-012`: 5 of 5 runs before, 4 of 5 now
- `case-013`: 5 of 5 runs before, 4 of 5 now
- `case-014`: 5 of 5 runs before, 4 of 5 now
- `case-015`: 5 of 5 runs before, 4 of 5 now
- `case-016`: 5 of 5 runs before, 4 of 5 now
- `case-017`: 5 of 5 runs before, 4 of 5 now
- `case-018`: 5 of 5 runs before, 4 of 5 now
- `case-019`: 5 of 5 runs before, 4 of 5 now
- `case-020`: 5 of 5 runs before, 4 of 5 now

What this check could see: it would usually notice if 1 case broke, out of the 40 that passed every baseline run, or if 1 case needed a human in every candidate run, out of the 40 that needed none in any baseline run, and a rise of the cost per finished task under 0.000921 USD would look like noise. A drop of the pass rate under 6.5 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 2.7 points. A rise of the human intervention rate under 4.5 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 1.2 points.

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 53162e12921b58cdfc4f05b1636d6addf5c7916ec4cfc13e826155c9c09c280e; plan a28e5219 at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.

Candidate: plan 90c1f293 at commit c0c0c0c0, set `golden set`, lock dceb180e; 5 runs, 5 completed, 0 failed; file SHA-256 fe0e09455219640d7f4f15430cf2cf11bd7d1f45bf30933588bf3fba49f65b4d.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.900 mean ± 0.278 (95% CI), worst 0.500; 180 of 200 case runs passed, 0 errors, 0 missing; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock dceb180e (40 cases); plan 90c1f293 (1 of 1 in repo); ledger a4f89411; tallylock check | cost per finished task 0.001111 USD as declared, worst 0.002000 USD as declared; total 0.200000 USD as declared, 180 finished of 200 case runs, 0 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock dceb180e (40 cases); plan 90c1f293 (1 of 1 in repo); ledger a4f89411; tallylock check | human intervention rate 0.000 (0 of 200 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock dceb180e (40 cases); plan 90c1f293 (1 of 1 in repo); ledger a4f89411; tallylock check
```
