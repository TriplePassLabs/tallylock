### TallyLock (release): no clear change, check passed

The pass rate fell from 0.507 to 0.494. This check cannot tell it from noise: with nothing changed, a drop this large shows up more than 2.5% of the time.

The cost per finished task rose from 0.001973 to 0.002022 USD. This check cannot tell it from noise: with nothing changed, a rise this large shows up as much as 15% of the time.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 0.507 | 0.494 | -0.012 | unclear |
| cost per finished task | 0.001973 | 0.002022 | +0.000049 | unclear |
| human intervention rate | 0.000 | 0.000 | 0.000 | not worse |

5 baseline runs and 5 candidate runs of 470 cases.

No case broke. 66 of 470 cases passed every baseline run, and each of them passed at least one candidate run.

What this check could see: it would usually notice if 3 of 470 cases that always passed broke, or if 1 of 470 cases that never needed a human now always needed one, and a rise of the cost per finished task under 0.000202 USD would look like noise.

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan 6d7d9511 at commit c0c0c0c0
