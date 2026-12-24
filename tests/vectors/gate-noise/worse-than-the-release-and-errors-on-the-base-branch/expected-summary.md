## TallyLock release check: blocked, worse than the anchor.

Warning: `errors`. 30 of 150 baseline results are errors and count as failed, so the baseline may look worse than it was. Record it again before you trust this answer.

This check compared the claims in two receipt files under the locked rules. At least one claim was worse than the anchor by more than run-to-run noise.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt recorded by this repository's own run on main at b0b0b0b0. TallyLock checked that it is intact. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | unclear | 78.0%, worst 76.7% | 78.7%, worst 76.7% | 0 |
| cost per finished task | unclear | 0.001282, worst 0.001304 | 0.001271, worst 0.001304 | 0 |
| human intervention rate | not worse | 0.0%, worst 0.0% | 0.0%, worst 0.0% | 0 |

- Blocked: `anchor_claim_worse`. Compared with the anchor, release `v1.0.1`: The pass rate fell from 98.7% to 78.0%. That is more than run-to-run noise: with nothing changed, a drop this large shows up at most 1 time in 10,000. 7 of 30 cases passed less often than before. 6 of them passed every anchor run and no candidate run. The baseline has 78.7%, but 30 of its 150 results are errors, so it is not shown to be worse than the anchor.
- Blocked: `anchor_claim_worse`. Compared with the anchor, release `v1.0.1`: The cost per finished task rose from 0.001014 to 0.001282 USD. That is more than run-to-run noise: with nothing changed, a rise this large shows up about 1 time in 10,000. The baseline has 0.001271 USD, but 30 of its 150 results are errors, so it is not shown to be worse than the anchor.
- Warning: `claim_unclear`. The pass rate fell from 78.7% to 78.0%. This check cannot tell it from noise: with nothing changed, a drop this large shows up as often as 50 times in 100.
- Warning: `claim_unclear`. The cost per finished task rose from 0.001271 to 0.001282 USD. This check cannot tell it from noise: with nothing changed, a rise this large shows up about 29 times in 100.
- Note: `identical_case_results`. 1 candidate attempt has the same case results as an earlier attempt of the candidate plan.

No case broke against the baseline. 22 of 30 cases passed every baseline run, and each of them passed at least one candidate run.

Cases that passed less often (2). The largest moves come first, and one case alone can also move by chance:
- `case-022`: 5 of 5 runs before, 4 of 5 now
- `case-023`: 5 of 5 runs before, 4 of 5 now

What this check could see: it would usually notice if 1 case broke, out of the 22 that passed every baseline run, or if 1 case needed a human in every candidate run, out of the 30 that needed none in any baseline run, and a rise of the cost per finished task under 0.000064 USD would look like noise. A drop of the pass rate under 6.0 points can look like noise when it is spread over many cases, and the drop here, 0.7 points, is under that. With 20 runs of each version the limit would be about 2.0 points. A rise of the human intervention rate under 6.0 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 1.5 points.

Next: look for the cause in what changed since commit `a0a0a0a0`, or in something outside the code, such as the model itself.

Baseline: the receipt recorded by this repository's own run on `main` at b0b0b0b0; file SHA-256 1f97b3da1dd136487211928c7ba8c4669c89f43e7753d95e082a22af1247afd1; plan 374375e3 at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.

Candidate: plan d291afba at commit c0c0c0c0, set `golden set`, lock 4bfa3ecc; 5 runs, 5 completed, 0 failed; file SHA-256 5e70f499cc15d1515b4481fe6a3992c04c74f88a64ec5f26954da8952c7f0f17.

0 earlier plans since the baseline, 0 blocked.

Anchor: release `v1.0.1`, plan e8d26778: pass rate worse, cost per finished task worse, human intervention rate not worse.

Ledger store (declared): `not used by this check`. This run was not stored. A re-run of this check in another workflow run would not see it.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.780 mean ± 0.023 (95% CI), worst 0.767; 117 of 150 case runs passed, 0 errors, 0 missing; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 4bfa3ecc (30 cases); plan d291afba (1 of 1 in repo); ledger 1aec501c; tallylock check | cost per finished task 0.001282 USD as declared, worst 0.001304 USD as declared; total 0.150000 USD as declared, 117 finished of 150 case runs, 0 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 4bfa3ecc (30 cases); plan d291afba (1 of 1 in repo); ledger 1aec501c; tallylock check | human intervention rate 0.000 (0 of 150 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 4bfa3ecc (30 cases); plan d291afba (1 of 1 in repo); ledger 1aec501c; tallylock check
```
