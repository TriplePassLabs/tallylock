## TallyLock release check: blocked, worse.

This check compared the claims in two receipt files under the locked rules. At least one claim was worse than the baseline by more than run-to-run noise.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | worse | 66.8%, worst 24.0% | 100.0%, worst 100.0% | 0 |
| cost per finished task | not enough runs | 0.001497, worst 0.004167 | 0.001000, worst 0.001000 | 0 |
| human intervention rate | not worse | 0.0%, worst 0.0% | 0.0%, worst 0.0% | 0 |

- Blocked: `claim_worse`. The pass rate fell from 100.0% to 66.8%. That is more than run-to-run noise: with nothing changed, a drop this large shows up at most 1 time in 10,000. 92 of 100 cases passed less often than before.
- Blocked: `too_few_runs`. This check is too weak to say that the cost per finished task held. That is not a finding that it got worse. The runs differ so much that a rise of 0.003034 USD would look like noise. Record more runs, or pass --allow-unknown cost when the cost is not something to block on.

No case broke. All 100 cases passed every baseline run, and each of them passed at least one candidate run.

Cases that passed less often (92). The largest moves come first, and one case alone can also move by chance:
- `case-008`: 5 of 5 runs before, 1 of 5 now
- `case-002`: 5 of 5 runs before, 2 of 5 now
- `case-004`: 5 of 5 runs before, 2 of 5 now
- `case-010`: 5 of 5 runs before, 2 of 5 now
- `case-012`: 5 of 5 runs before, 2 of 5 now
- `case-015`: 5 of 5 runs before, 2 of 5 now
- `case-016`: 5 of 5 runs before, 2 of 5 now
- `case-023`: 5 of 5 runs before, 2 of 5 now
- `case-024`: 5 of 5 runs before, 2 of 5 now
- `case-025`: 5 of 5 runs before, 2 of 5 now
- `case-003`: 5 of 5 runs before, 3 of 5 now
- `case-005`: 5 of 5 runs before, 3 of 5 now
- `case-006`: 5 of 5 runs before, 3 of 5 now
- `case-007`: 5 of 5 runs before, 3 of 5 now
- `case-009`: 5 of 5 runs before, 3 of 5 now
- `case-011`: 5 of 5 runs before, 3 of 5 now
- `case-013`: 5 of 5 runs before, 3 of 5 now
- `case-017`: 5 of 5 runs before, 3 of 5 now
- `case-018`: 5 of 5 runs before, 3 of 5 now
- `case-019`: 5 of 5 runs before, 3 of 5 now
- `case-022`: 5 of 5 runs before, 3 of 5 now
- `case-026`: 5 of 5 runs before, 3 of 5 now
- `case-027`: 5 of 5 runs before, 3 of 5 now
- `case-028`: 5 of 5 runs before, 3 of 5 now
- `case-029`: 5 of 5 runs before, 3 of 5 now
- `case-030`: 5 of 5 runs before, 3 of 5 now
- `case-031`: 5 of 5 runs before, 3 of 5 now
- `case-032`: 5 of 5 runs before, 3 of 5 now
- `case-033`: 5 of 5 runs before, 3 of 5 now
- `case-034`: 5 of 5 runs before, 3 of 5 now
- `case-035`: 5 of 5 runs before, 3 of 5 now
- `case-036`: 5 of 5 runs before, 3 of 5 now
- `case-038`: 5 of 5 runs before, 3 of 5 now
- `case-041`: 5 of 5 runs before, 3 of 5 now
- `case-043`: 5 of 5 runs before, 3 of 5 now
- `case-044`: 5 of 5 runs before, 3 of 5 now
- `case-045`: 5 of 5 runs before, 3 of 5 now
- `case-048`: 5 of 5 runs before, 3 of 5 now
- `case-049`: 5 of 5 runs before, 3 of 5 now
- `case-050`: 5 of 5 runs before, 3 of 5 now
- `case-051`: 5 of 5 runs before, 3 of 5 now
- `case-052`: 5 of 5 runs before, 3 of 5 now
- `case-053`: 5 of 5 runs before, 3 of 5 now
- `case-057`: 5 of 5 runs before, 3 of 5 now
- `case-059`: 5 of 5 runs before, 3 of 5 now
- `case-061`: 5 of 5 runs before, 3 of 5 now
- `case-063`: 5 of 5 runs before, 3 of 5 now
- `case-064`: 5 of 5 runs before, 3 of 5 now
- `case-066`: 5 of 5 runs before, 3 of 5 now
- `case-067`: 5 of 5 runs before, 3 of 5 now
- and 42 more

What this check could see: it would usually notice if 1 case broke, out of the 100 that passed every baseline run, or if 1 case needed a human in every candidate run, out of the 100 that needed none in any baseline run, and a rise of the cost per finished task under 0.003034 USD would look like noise. A drop of the pass rate under 5.4 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 2.6 points. A rise of the human intervention rate under 1.8 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 0.5 points.

Next: look for the cause in what changed since commit `b0b0b0b0`, or in something outside the code, such as the model itself.

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 fb31cc79b35557446b5ee4c2979ccc69a0047f01d58670bcc7ad420e1c28d05c; plan 4907ad8d at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.

Candidate: plan 14a27673 at commit c0c0c0c0, set `golden set`, lock 3f90e18b; 5 runs, 5 completed, 0 failed; file SHA-256 d251ce389eb685d08684fab59e4debabffbd88cbe3f72513f22a7f61a710fd38.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.668 mean ± 0.448 (95% CI), worst 0.240; 334 of 500 case runs passed, 0 errors, 0 missing; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 3f90e18b (100 cases); plan 14a27673 (1 of 1 in repo); ledger e70aa272; tallylock check | cost per finished task 0.001497 USD as declared, worst 0.004167 USD as declared; total 0.500000 USD as declared, 334 finished of 500 case runs, 0 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 3f90e18b (100 cases); plan 14a27673 (1 of 1 in repo); ledger e70aa272; tallylock check | human intervention rate 0.000 (0 of 500 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 3f90e18b (100 cases); plan 14a27673 (1 of 1 in repo); ledger e70aa272; tallylock check
```
