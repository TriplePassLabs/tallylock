## TallyLock release check: blocked, worse.

This check compared the claims in two receipt files under the locked rules. At least one claim was worse than the baseline by more than run-to-run noise.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | not worse | 100.0%, worst 100.0% | 100.0%, worst 100.0% | 0 |
| cost per finished task | not worse | 0.001000, worst 0.001000 | 0.001000, worst 0.001000 | 0 |
| human intervention rate | worse | 47.8%, worst 50.0% | 0.0%, worst 0.0% | 0 |

- Blocked: `claim_worse`. The human intervention rate rose from 0.0% to 47.8%. That is more than run-to-run noise: with nothing changed, a rise this large shows up at most 1 time in 10,000. 20 of 30 cases needed a human more often than before. 9 of them needed a human in no baseline run and in every candidate run.

All 30 cases passed every run on both sides.

Cases that now always need a human (9). They needed one in no baseline run and in every candidate run:
- `case-001`
- `case-002`
- `case-003`
- `case-008`
- `case-009`
- `case-010`
- `case-015`
- `case-016`
- `case-017`

Other cases that needed a human more often (11). The largest moves come first, and one case alone can also move by chance:
- `case-004`: 0 of 3 runs before, 2 of 3 now
- `case-007`: 0 of 3 runs before, 2 of 3 now
- `case-011`: 0 of 3 runs before, 2 of 3 now
- `case-014`: 0 of 3 runs before, 2 of 3 now
- `case-018`: 0 of 3 runs before, 2 of 3 now
- `case-005`: 0 of 3 runs before, 1 of 3 now
- `case-006`: 0 of 3 runs before, 1 of 3 now
- `case-012`: 0 of 3 runs before, 1 of 3 now
- `case-013`: 0 of 3 runs before, 1 of 3 now
- `case-019`: 0 of 3 runs before, 1 of 3 now
- `case-020`: 0 of 3 runs before, 1 of 3 now

What this check could see: it would usually notice if 2 cases broke, out of the 30 that passed every baseline run, or if 2 cases needed a human in every candidate run, out of the 30 that needed none in any baseline run. A drop of the pass rate under 6.7 points can look like noise when it is spread over many cases. With 12 runs of each version the limit would be about 1.7 points. A rise of the human intervention rate under 22.3 points can look like noise when it is spread over many cases. With 12 runs of each version the limit would be about 9.2 points.
Five runs of each version can see smaller changes than three.

Next: look for the cause in what changed since commit `b0b0b0b0`, or in something outside the code, such as the model itself.

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 456180bca699c7cf7acfb493d3918f1080edd9e315f1dafe8d996cb3aa33b3f5; plan 7fcef799 at commit b0b0b0b0; 3 runs, 3 completed, 0 failed.

Candidate: plan b651717f at commit c0c0c0c0, set `golden set`, lock 4bfa3ecc; 3 runs, 3 completed, 0 failed; file SHA-256 42e13487f90c1e31551c1c7c17a52a0e55346233808ca3f575d38796cc698c22.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 3 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 1.000 mean ± 0.000 (95% CI), worst 1.000; 90 of 90 case runs passed, 0 errors, 0 missing; 3 runs, 3 completed, 0 failed; via deepeval-test-run-v1; lock 4bfa3ecc (30 cases); plan b651717f (1 of 1 in repo); ledger f5c98f83; tallylock check | cost per finished task 0.001000 USD as declared, worst 0.001000 USD as declared; total 0.090000 USD as declared, 90 finished of 90 case runs, 0 with unknown cost; scope task; 3 runs, 3 completed, 0 failed; via deepeval-test-run-v1; lock 4bfa3ecc (30 cases); plan b651717f (1 of 1 in repo); ledger f5c98f83; tallylock check | human intervention rate 0.478 (43 of 90 case runs, 0 of them missing, 43 interventions), worst 0.500; rule f021c164; 3 runs, 3 completed, 0 failed; via deepeval-test-run-v1; lock 4bfa3ecc (30 cases); plan b651717f (1 of 1 in repo); ledger f5c98f83; tallylock check
```
