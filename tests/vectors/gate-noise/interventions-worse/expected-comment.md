### TallyLock (release): worse, check blocked

The human intervention rate rose from 0.000 to 0.478. That is more than run-to-run noise: with nothing changed, a rise this large shows up at most 0.01% of the time. 20 of 30 cases needed a human more often than before. 9 of them needed a human in no baseline run and in every candidate run.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 1.000 | 1.000 | 0.000 | not worse |
| cost per finished task | 0.001000 | 0.001000 | 0.000000 | not worse |
| human intervention rate | 0.000 | 0.478 | +0.478 | worse |

3 baseline runs and 3 candidate runs of 30 cases.

All 30 cases passed every baseline run, and each of them passed at least one candidate run.

Cases that now always need a human (9). They needed one in no baseline run and in every candidate run:

- `case-001`
- `case-002`
- `case-003`
- `case-008`
- `case-009`
- `case-010`
- `case-015`
- `case-016`
- `case-017`

What this check could see: it would usually notice if 2 of 30 cases that always passed broke, or if 2 of 30 cases that never needed a human now always needed one. Five runs a side can see smaller changes than three.

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan b651717f at commit c0c0c0c0
