## TallyLock release check: passed, no clear change.

This check compared the claims in two receipt files under the locked rules. Nothing it tested was shown to be worse than the baseline by more than run-to-run noise and the tolerance. That is not proof that nothing got worse: read what the check could have seen. It treats the recorded runs as independent of each other.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt recorded by this repository's own run on main at b0b0b0b0. TallyLock checked that it is intact. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | not worse | 98.7%, worst 93.3% | 98.7%, worst 93.3% | 0 |
| cost per finished task | not worse | 0.001014, worst 0.001071 | 0.001014, worst 0.001071 | 0 |
| human intervention rate | not worse | 0.0%, worst 0.0% | 0.0%, worst 0.0% | 0 |

- Warning: `anchor_claim_unclear`. Compared with the anchor, release `v1.0.1`: The pass rate fell from 100.0% to 98.7%. This check cannot tell it from noise: with nothing changed, a drop this large shows up as often as 25 times in 100.
- Warning: `anchor_claim_unclear`. Compared with the anchor, release `v1.0.1`: The cost per finished task rose from 0.001000 to 0.001014 USD. This check cannot tell it from noise: with nothing changed, a rise this large shows up about 19 times in 100.
- Note: `identical_to_baseline`. 5 candidate runs gave the same results as a baseline run, case by case. That is normal when most cases give the same answer every time. If it surprises you, check that the new version really ran and wrote a new results file.
- Note: `identical_case_results`. 3 candidate attempts have the same case results as an earlier attempt of the candidate plan.

No case broke against the baseline. 28 of 30 cases passed every baseline run, and each of them passed every candidate run too.

What this check could see: it would usually notice if 1 case broke, out of the 28 that passed every baseline run, or if 1 case needed a human in every candidate run, out of the 30 that needed none in any baseline run, and a rise of the cost per finished task under 0.000068 USD would look like noise. A drop of the pass rate under 5.4 points can look like noise when it is spread over many cases. More runs find smaller drops: with 20 runs of each version the limit would be about 1.9 points. A rise of the human intervention rate under 6.0 points can look like noise when it is spread over many cases. More runs find smaller rises: with 20 runs of each version the limit would be about 1.5 points.

Baseline: the receipt recorded by this repository's own run on `main` at b0b0b0b0; file SHA-256 a34ed0396ff7bb81c4b465ab008dfaeda328acf55005690f4f3bf3c0dbcb20d4; plan 374375e3 at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.

Candidate: plan d291afba at commit c0c0c0c0, set `golden set`, lock 4bfa3ecc; 5 runs, 5 completed, 0 failed; file SHA-256 33750fc9788c4004be41d5cbadb1026514cb799fc0cca5de4eb67d7566927017.

0 earlier plans since the baseline, 0 blocked.

Anchor: release `v1.0.1`, plan e8d26778: pass rate unclear, cost per finished task unclear, human intervention rate not worse.

Ledger store (declared): `not used by this check`. This run was not stored. A re-run of this check in another workflow run would not see it.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.987 mean ± 0.038 (95% CI), worst 0.933; 148 of 150 case runs passed, 0 errors, 0 missing; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 4bfa3ecc (30 cases); plan d291afba (1 of 1 in repo); ledger 690b2e66; tallylock check | cost per finished task 0.001014 USD as declared, worst 0.001071 USD as declared; total 0.150000 USD as declared, 148 finished of 150 case runs, 0 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 4bfa3ecc (30 cases); plan d291afba (1 of 1 in repo); ledger 690b2e66; tallylock check | human intervention rate 0.000 (0 of 150 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 4bfa3ecc (30 cases); plan d291afba (1 of 1 in repo); ledger 690b2e66; tallylock check
```
