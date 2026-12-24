## TallyLock release check: passed, better.

This check compared the claims in two receipt files under the locked rules. At least one claim is still worse than the anchor, as the baseline already was. Against the baseline, none was shown to be worse by more than run-to-run noise and the tolerance. Read the reasons, and what the check could have seen. It treats the recorded runs as independent of each other.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt recorded by this repository's own run on main at b0b0b0b0. TallyLock checked that it is intact. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | better | 84.9%, worst 83.8% | 63.8%, worst 62.2% | 0 |
| cost per finished task | better | 0.001178, worst 0.001194 | 0.001568, worst 0.001609 | 0 |
| human intervention rate | not worse | 0.0%, worst 0.0% | 0.0%, worst 0.0% | 0 |

- Warning: `anchor_claim_worse`. Compared with the anchor, release `v1.0.1`: The pass rate fell from 98.9% to 84.9%. That is more than run-to-run noise: with nothing changed, a drop this large shows up at most 1 time in 10,000. 6 of 37 cases passed less often than before. 5 of them passed every anchor run and no candidate run. The baseline is worse than the anchor too \(63.8%\), so this is a warning and not a block.
- Warning: `anchor_claim_worse`. Compared with the anchor, release `v1.0.1`: The cost per finished task rose from 0.001011 to 0.001178 USD. That is more than run-to-run noise: with nothing changed, a rise this large shows up about 1 time in 10,000. The baseline is worse than the anchor too \(0.001568 USD\), so this is a warning and not a block.
- Note: `identical_case_results`. 1 candidate attempt has the same case results as an earlier attempt of the candidate plan.

No case broke against the baseline. 22 of 37 cases passed every baseline run, and each of them passed at least one candidate run.

8 cases failed every baseline run and passed every candidate run:
- `case-025`
- `case-026`
- `case-027`
- `case-028`
- `case-029`
- `case-030`
- `case-031`
- `case-032`

Other case that passed more often (1). One case alone can also move by chance:
- `case-024`: 4 of 5 runs before, 5 of 5 now

What this check could see: it would usually notice if 2 cases broke, out of the 22 that passed every baseline run, or if 1 case needed a human in every candidate run, out of the 37 that needed none in any baseline run, and a rise of the cost per finished task under 0.000070 USD would look like noise. A drop of the pass rate under 7.6 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 3.3 points. A rise of the human intervention rate under 4.9 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 1.3 points.

Baseline: the receipt recorded by this repository's own run on `main` at b0b0b0b0; file SHA-256 8bb4e35f8816ff9b5e292fb2f709ea60fe3e5803717170a24d45d2f7dc660eaa; plan 01a2222a at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.

Candidate: plan dde95d38 at commit c0c0c0c0, set `golden set`, lock c3092941; 5 runs, 5 completed, 0 failed; file SHA-256 d1a8f7f6c2c97288d4ec753cc2f60d51b9f5cbeeac5ab458bbc2c07b2d8294c1.

0 earlier plans since the baseline, 0 blocked.

Anchor: release `v1.0.1`, plan 69182cb5: pass rate worse, cost per finished task worse, human intervention rate not worse.

Ledger store (declared): `not used by this check`. This run was not stored. A re-run of this check in another workflow run would not see it.

Run `101`, attempt `1` (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds all 5 attempts this plan allows. Runs made outside TallyLock can never be ruled out.

Candidate claim set:

```text
pass rate 0.849 mean ± 0.019 (95% CI), worst 0.838; 157 of 185 case runs passed, 0 errors, 0 missing; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock c3092941 (37 cases); plan dde95d38 (1 of 1 in repo); ledger 26a85a20; tallylock check | cost per finished task 0.001178 USD as declared, worst 0.001194 USD as declared; total 0.185000 USD as declared, 157 finished of 185 case runs, 0 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock c3092941 (37 cases); plan dde95d38 (1 of 1 in repo); ledger 26a85a20; tallylock check | human intervention rate 0.000 (0 of 185 case runs, 0 of them missing, 0 interventions), worst 0.000; rule f021c164; 5 runs, 5 completed, 0 failed; via deepeval-test-run-v1; lock c3092941 (37 cases); plan dde95d38 (1 of 1 in repo); ledger 26a85a20; tallylock check
```
