### TallyLock (release): worse, check blocked

The pass rate fell from 0.907 to 0.673. That is more than run-to-run noise: with nothing changed, a drop this large shows up at most 0.01% of the time. 4 of 30 cases passed every baseline run and no candidate run.

The cost per finished task rose from 0.001103 to 0.001485 USD. That is more than run-to-run noise: with nothing changed, a rise this large shows up at most 0.07% of the time.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 0.907 | 0.673 | -0.233 | worse |
| cost per finished task | 0.001103 | 0.001485 | +0.000382 | worse |
| human intervention rate | 0.000 | 0.000 | 0.000 | not worse |

5 baseline runs and 5 candidate runs of 30 cases.

Broken cases (4). They passed every baseline run and no candidate run:

- `case-001`
- `case-002`
- `case-003`
- `case-004`

What this check could see: it would notice if about 3 of 30 cases that always passed broke, or if the cost per finished task rose by more than 0.000200 USD, or if about 1 of 30 cases that never needed a human started to need one.

- Warning: The baseline and the candidate are the same plan 137cb9af: the plan is compared with its own longer ledger.
- Warning: 2 candidate attempts have the same verdict, cost and intervention columns as a baseline attempt.
- Warning: 1 candidate attempt has the same case results as an earlier attempt of the candidate plan.

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit c0c0c0c0 · candidate plan 137cb9af at commit c0c0c0c0
