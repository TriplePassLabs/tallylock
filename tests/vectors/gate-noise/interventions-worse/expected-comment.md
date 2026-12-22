### TallyLock (release): worse, check blocked

The human intervention rate rose from 0.000 to 0.478. That is more than run-to-run noise: with nothing changed, a rise this large shows up at most 0.01% of the time.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 1.000 | 1.000 | 0.000 | not worse |
| cost per finished task | 0.001000 | 0.001000 | 0.000000 | not worse |
| human intervention rate | 0.000 | 0.478 | +0.478 | worse |

3 baseline runs and 3 candidate runs of 30 cases.

What this check could see: it would notice if about 2 of 30 cases that always passed broke, or if about 6 of 30 cases that never needed a human started to need one. Five runs a side can see smaller changes than three.

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan b651717f at commit c0c0c0c0
