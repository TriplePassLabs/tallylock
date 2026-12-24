## TallyLock release check: blocked, worse than the anchor.

This check compared the claims in two receipt files under the locked rules. At least one claim was worse than the anchor by more than run-to-run noise.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt recorded by this repository's own run on main at b0b0b0b0. TallyLock checked that it is intact. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | unclear | 93.3%, worst 90.0% | 98.0%, worst 93.3% | 0 |
| cost per finished task | unclear | 0.001071, worst 0.001111 | 0.001020, worst 0.001071 | 0 |
| human intervention rate | not worse | 0.0%, worst 0.0% | 0.0%, worst 0.0% | 0 |

- Blocked: `anchor_claim_worse`. Compared with the anchor, release `v1.0.1`: The pass rate fell from 100.0% to 93.3%. That is more than run-to-run noise: with nothing changed, a drop this large shows up at most 6 times in 10,000. 5 of 30 cases passed less often than before. The baseline has 98.0%, which is not shown to be worse than the anchor.
- Warning: `claim_unclear`. The pass rate fell from 98.0% to 93.3%. This check cannot tell it from noise: with nothing changed, a drop this large shows up as often as 31 times in 1,000.
- Warning: `claim_unclear`. The cost per finished task rose from 0.001020 to 0.001071 USD. This check cannot tell it from noise: with nothing changed, a rise this large shows up about 28 times in 1,000.
- Warning: `anchor_claim_unclear`. Compared with the anchor, release `v1.0.1`: The cost per finished task rose from 0.001000 to 0.001071 USD. This check cannot tell it from noise: with nothing changed, a rise this large shows up about 67 times in 10,000.

No case broke against the baseline. 27 of 30 cases passed every baseline run, and each of them passed at least one candidate run.

Cases that passed less often (5). The largest moves come first, and one case alone can also move by chance:
- `case-029`: 5 of 5 runs before, 3 of 5 now
- `case-030`: 5 of 5 runs before, 3 of 5 now
- `case-026`: 4 of 5 runs before, 3 of 5 now
- `case-027`: 4 of 5 runs before, 3 of 5 now
- `case-028`: 4 of 5 runs before, 3 of 5 now

What this check could see: it would usually notice if 1 case broke, out of the 27 that passed every baseline run, or if 1 case needed a human in every candidate run, out of the 30 that needed none in any baseline run, and a rise of the cost per finished task under 0.000078 USD would look like noise. A drop of the pass rate under 6.7 points can look like noise when it is spread over many cases, and the drop here, 4.7 points, is under that. With 20 runs of each version the limit would be about 2.7 points. A rise of the human intervention rate under 6.0 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 1.5 points.

Next: look for the cause in what changed since commit `a0a0a0a0`, or in something outside the code, such as the model itself.

Baseline: the receipt recorded by this repository's own run on `main` at b0b0b0b0; file SHA-256 7cc722c2a22bf01ea1b0fdba7fdad8e0baa87f789f2a3894f429256128e1d416; plan 374375e3 at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.

Candidate: plan d291afba at commit c0c0c0c0, set `golden set`, lock 4bfa3ecc; 5 runs, 5 completed, 0 failed; file SHA-256 b0c903a714d31f5b7bd308d2d33be39a1b73fed64b96cbab363bb8d0c3b130ba.

0 earlier plans since the baseline, 0 blocked.

Anchor: release `v1.0.1`, plan e8d26778: pass rate worse, cost per finished task unclear, human intervention rate not worse.

Ledger store (declared): `not used by this check`. This run was not stored. A re-run of this check in another workflow run would not see it.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.933 mean ± 0.042 (95% CI), worst 0.900; 140 of 150 case runs passed, 0 errors, 0 missing; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 4bfa3ecc (30 cases); plan d291afba (1 of 1 in repo); ledger ab5c3847; tallylock check | cost per finished task 0.001071 USD as declared, worst 0.001111 USD as declared; total 0.150000 USD as declared, 140 finished of 150 case runs, 0 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 4bfa3ecc (30 cases); plan d291afba (1 of 1 in repo); ledger ab5c3847; tallylock check | human intervention rate 0.000 (0 of 150 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock 4bfa3ecc (30 cases); plan d291afba (1 of 1 in repo); ledger ab5c3847; tallylock check
```
