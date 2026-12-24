## TallyLock release check: passed, no clear change.

This check compared the claims in two receipt files under the locked rules. Nothing it tested was shown to be worse than the baseline by more than run-to-run noise and the tolerance. That is not proof that nothing got worse: read what the check could have seen. It treats the recorded runs as independent of each other.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | not worse | 86.0%, worst 80.0% | 86.0%, worst 80.0% | 0 |
| cost per finished task | not worse | 0.001163, worst 0.001250 | 0.001163, worst 0.001250 | 0 |
| human intervention rate | not worse | 0.0%, worst 0.0% | 0.0%, worst 0.0% | 0 |

- Note: `cases_added`. 2 cases are new in the candidate's lock and passed 2 of 10 times. The baseline does not have them, so they were not compared, and the numbers here are those of the other 30 cases.

No case broke. 21 of 30 cases passed every baseline run, and each of them passed every candidate run too.

What this check could see: it would usually notice if 1 case broke, out of the 21 that passed every baseline run, or if 1 case needed a human in every candidate run, out of the 30 that needed none in any baseline run, and a rise of the cost per finished task under 0.000227 USD would look like noise. A drop of the pass rate under 8.0 points can look like noise when it is spread over many cases. More runs find smaller drops: with 20 runs of each version the limit would be about 3.5 points. A rise of the human intervention rate under 6.0 points can look like noise when it is spread over many cases. More runs find smaller rises: with 20 runs of each version the limit would be about 1.5 points.

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 9a3f7a5e0198788cefa9b1cf15198a293c1ff0597360a7c73a084f42b4b104a2; plan 374375e3 at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.

Candidate: plan 6baa580a at commit c0c0c0c0, set `golden set`, lock f5654f34; 5 runs, 5 completed, 0 failed; file SHA-256 f2cfd73e46fee782a25d63d06374b7d7266b16fea42e05b4b79c452538e6f02f.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.819 mean ± 0.093 (95% CI), worst 0.750; 131 of 160 case runs passed, 0 errors, 0 missing; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock f5654f34 (32 cases); plan 6baa580a (1 of 1 in repo); ledger 94a97484; tallylock check | cost per finished task 0.001221 USD as declared, worst 0.001333 USD as declared; total 0.160000 USD as declared, 131 finished of 160 case runs, 0 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock f5654f34 (32 cases); plan 6baa580a (1 of 1 in repo); ledger 94a97484; tallylock check | human intervention rate 0.000 (0 of 160 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock f5654f34 (32 cases); plan 6baa580a (1 of 1 in repo); ledger 94a97484; tallylock check
```
