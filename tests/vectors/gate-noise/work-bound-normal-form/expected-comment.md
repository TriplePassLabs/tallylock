### TallyLock (release): no clear change, check passed

The pass rate fell from 0.507 to 0.494. That is within run-to-run noise: with nothing changed, a drop this large shows up more than 2.5% of the time.

The cost per finished task rose from 0.001973 to 0.002022 USD. That is within run-to-run noise: with nothing changed, a rise this large shows up as much as 15% of the time.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 0.507 | 0.494 | -0.012 | unclear |
| cost per finished task | 0.001973 | 0.002022 | +0.000049 | unclear |
| human intervention rate | 0.000 | 0.000 | 0.000 | not worse |

5 baseline runs and 5 candidate runs of 470 cases.

What this check could see: it would notice if about 12 of 470 cases that always passed broke, or if the cost per finished task rose by more than 0.000165 USD, or if about 1 of 470 cases that never needed a human started to need one.

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan 6d7d9511 at commit c0c0c0c0
