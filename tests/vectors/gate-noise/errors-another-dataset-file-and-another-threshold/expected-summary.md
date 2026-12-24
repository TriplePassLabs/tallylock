## TallyLock release check: blocked, worse.

Warning: `errors`. 15 of 70 candidate results are errors: the eval got no answer or no score there. They count as failed. Check the key, the service and its limits before you look at the cases.

Warning: `dataset_changed`. The dataset file that the runs recorded is not the same on both sides. The lock fixes which cases count, not what stands in that file, so an easier question or check there can look like a better version. Look at that change first.

Warning: `metrics_changed`. The thresholds of your DeepEval metrics are not the same on both sides: `Correctness [GEval]` 0.7 before, 0.5 now \(14 cases\). An easier metric can look like a better version, and a harder one like a worse version. Look at that change first. Is that change meant? To see what it does to the numbers, undo it and run the check again.

This check compared the claims in two receipt files under the locked rules. At least one claim was worse than the baseline by more than run-to-run noise.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt recorded by this repository's own run on main at b0b0b0b0. TallyLock checked that it is intact. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | worse | 78.6%, worst 78.6% | 100.0%, worst 100.0% | 0 |
| cost per finished task | worse | 0.001273, worst 0.001273 | 0.001000, worst 0.001000 | 0 |
| human intervention rate | not worse | 0.0%, worst 0.0% | 0.0%, worst 0.0% | 0 |

- Blocked: `claim_worse`. The pass rate fell from 100.0% to 78.6%. That is more than run-to-run noise: with nothing changed, a drop this large shows up at most 1 time in 10,000. 3 of 14 cases passed every baseline run and no candidate run.
- Blocked: `claim_worse`. The cost per finished task rose from 0.001000 to 0.001273 USD. Every run on each side gave the same value, so run-to-run noise does not explain the rise.
- Note: `identical_case_results`. 4 candidate attempts have the same case results as an earlier attempt of the candidate plan.

Broken cases (3). They passed every baseline run and no candidate run:
- `case-012`: an error or no result in every candidate run
- `case-013`: an error or no result in every candidate run
- `case-014`: an error or no result in every candidate run

What this check could see: it would usually notice if 1 case broke, out of the 14 that passed every baseline run, or if 1 case needed a human in every candidate run, out of the 14 that needed none in any baseline run. A drop of the pass rate under 14.3 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 5.4 points. A rise of the human intervention rate under 12.9 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 3.3 points.

Baseline: the receipt recorded by this repository's own run on `main` at b0b0b0b0; file SHA-256 ccc253f5288d1cf10ccdd2b8147687c4a947db0ca45b0f45513f621a51c7ebc4; plan a5238528 at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.

Candidate: plan 92e1b2bd at commit c0c0c0c0, set `golden set`, lock 4e88797e; 5 runs, 5 completed, 0 failed; file SHA-256 b1c1bae8409c5d3e7086287949948ad8c3f02c269cab55ce05a84340d625e060.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `not used by this check`. This run was not stored. A re-run of this check in another workflow run would not see it.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.786 mean ± 0.000 (95% CI), worst 0.786; 55 of 70 case runs passed, 15 errors, 0 missing; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v2; lock 4e88797e (14 cases); plan 92e1b2bd (1 of 1 in repo); ledger c580fbf5; tallylock check | cost per finished task 0.001273 USD as declared, worst 0.001273 USD as declared; total 0.070000 USD as declared, 55 finished of 70 case runs, 0 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v2; lock 4e88797e (14 cases); plan 92e1b2bd (1 of 1 in repo); ledger c580fbf5; tallylock check | human intervention rate 0.000 (0 of 70 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v2; lock 4e88797e (14 cases); plan 92e1b2bd (1 of 1 in repo); ledger c580fbf5; tallylock check
```
