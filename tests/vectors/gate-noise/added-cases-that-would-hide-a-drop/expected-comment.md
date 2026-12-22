### TallyLock (release): worse, check blocked

The pass rate fell from 0.907 to 0.673. That is more than run-to-run noise: with nothing changed, a drop this large shows up at most 0.01% of the time. 10 of 30 cases passed less often than before. 4 of them passed every baseline run and no candidate run.

The cost per finished task rose from 0.001103 to 0.001485 USD. That is more than run-to-run noise: with nothing changed, a rise this large shows up at most 0.07% of the time.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 0.907 | 0.673 | -0.233 | worse |
| cost per finished task | 0.001103 | 0.001485 | +0.000382 | worse |
| human intervention rate | 0.000 | 0.000 | 0.000 | not worse |

5 baseline runs and 5 candidate runs of 30 cases. 60 cases are new in the candidate's lock and passed 300 of 300 times. The baseline does not have them, so they were not compared, and the numbers here are those of the other 30 cases.

Broken cases (4). They passed every baseline run and no candidate run:

- `case-001`
- `case-002`
- `case-003`
- `case-004`

What this check could see: it would usually notice if 1 of 30 cases that always passed broke, or if 1 of 30 cases that never needed a human now always needed one, and a rise of the cost per finished task under 0.000239 USD would look like noise.

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan 7c12aadc at commit c0c0c0c0
