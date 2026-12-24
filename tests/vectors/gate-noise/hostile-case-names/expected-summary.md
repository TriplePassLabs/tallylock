## TallyLock release check: blocked, worse.

This check compared the claims in two receipt files under the locked rules. At least one claim was worse than the baseline by more than run-to-run noise.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | worse | 0.0%, worst 0.0% | 100.0%, worst 100.0% | 0 |
| cost per finished task | worse | none, worst unbounded | 0.001000, worst 0.001000 | 0 |
| human intervention rate | not enough runs | 0.0%, worst 0.0% | 0.0%, worst 0.0% | 0 |

- Blocked: `claim_worse`. The pass rate fell from 100.0% to 0.0%. That is more than run-to-run noise: with nothing changed, a drop this large shows up at most 1 time in 10,000. 10 of 10 cases passed every baseline run and no candidate run.
- Blocked: `claim_worse`. No candidate run finished a task, so the cost per finished task has no upper limit. The baseline runs finished some.
- Blocked: `too_few_runs`. This check is too weak to say that the human intervention rate held. That is not a finding that it got worse. If 1 of 10 cases now always needed a human, it might not notice, and the policy asks it to. Record at least 5 runs of each version to notice that.
- Note: `identical_case_results`. 3 candidate attempts have the same case results as an earlier attempt of the candidate plan.

Broken cases (10). They passed every baseline run and no candidate run:
- `#1`
- `<img src=x>`
- `@org/team`
- `[x](http://e)`
- ``` `` ```
- `` `tick` ``
- `a|b`
- `https://example.com/x`
- `plain name`
- `xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx`

What this check could see: it would usually notice if 2 cases broke, out of the 10 that passed every baseline run, or if 2 cases needed a human in every candidate run, out of the 10 that needed none in any baseline run. A drop of the pass rate under 32.5 points can look like noise when it is spread over many cases. With 16 runs of each version the limit would be about 13.8 points. A rise of the human intervention rate under 22.5 points can look like noise when it is spread over many cases. With 16 runs of each version the limit would be about 5.7 points.
Five runs of each version can see smaller changes than three.

Next: look for the cause in what changed since commit `b0b0b0b0`, or in something outside the code, such as the model itself.

Baseline: receipt file from release `v1.3.0`, immutable; file SHA-256 392d3ffc005f770275efa1396ba4335deccf4712231cf37042ee8e1f5c176b96; plan c495b642 at commit b0b0b0b0; 4 runs, 4 completed, 0 failed.

Candidate: plan 4f51cebf at commit c0c0c0c0, set `golden set`, lock 3313002c; 4 runs, 4 completed, 0 failed; file SHA-256 29d804a6cd0667a1d5c4c45d36dbca991f780e6a3afdf98bdff0986cc36955e2.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): `branch, redacted`.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 4 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.000 mean ± 0.000 (95% CI), worst 0.000; 0 of 40 case runs passed, 0 errors, 0 missing; 4 runs, 4 completed, 0 failed; via deepeval-test-run-v1; lock 3313002c (10 cases); plan 4f51cebf (1 of 1 in repo); ledger e05b3df0; tallylock check | cost per finished task none USD as declared, worst unbounded USD as declared; total 0.040000 USD as declared, 0 finished of 40 case runs, 0 with unknown cost; scope task; 4 runs, 4 completed, 0 failed; via deepeval-test-run-v1; lock 3313002c (10 cases); plan 4f51cebf (1 of 1 in repo); ledger e05b3df0; tallylock check | human intervention rate 0.000 (0 of 40 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 4 runs, 4 completed, 0 failed; via deepeval-test-run-v1; lock 3313002c (10 cases); plan 4f51cebf (1 of 1 in repo); ledger e05b3df0; tallylock check
```
