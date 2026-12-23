### TallyLock (release): worse, check blocked

The pass rate fell from 0.947 to 0.780. That is more than run-to-run noise: with nothing changed, a drop this large shows up at most 0.01% of the time. 6 of 30 cases passed less often than before. 4 of them passed every baseline run and no candidate run. 3 cases have no result in any candidate run. Were they taken out of the eval? Then write a new lock, but first check whether anything else got worse: a new lock would hide it.

The cost per finished task rose from 0.001056 to at least 0.001128 USD. That is more than run-to-run noise: with nothing changed, a rise this large shows up about 0.25% of the time.

The human intervention rate rose from 0.000 to 0.120. That is more than run-to-run noise: with nothing changed, a rise this large shows up at most 0.01% of the time. 5 of 30 cases needed a human more often than before. 3 of them needed a human in no baseline run and in every candidate run.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 0.947 | 0.780 | -0.167 | worse |
| cost per finished task | 0.001056 | at least 0.001128 | +0.000072 | worse |
| human intervention rate | 0.000 | 0.120 | +0.120 | worse |

5 baseline runs and 5 candidate runs of 30 cases.

Broken cases (4). They passed every baseline run and no candidate run:

- `case-001`: no result in any candidate run
- `case-004`
- `case-005`
- `case-006`

Cases that now always need a human (3). They needed one in no baseline run and in every candidate run:

- `case-001`: no result in any candidate run
- `case-002`: no result in any candidate run
- `case-003`: no result in any candidate run

What this check could see: it would usually notice if 1 of 30 cases that always passed broke, or if 1 of 30 cases that never needed a human now always needed one, and a rise of the cost per finished task under 0.000062 USD would look like noise. A drop of the pass rate under 0.080 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.032. A rise of the human intervention rate under 0.094 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.037.

<details><summary>Other cases that moved (2 passed less often; 2 needed a human more often). One case alone can move by chance.</summary>

Passed less often:

- `case-002`: 3 of 5 runs before, no result now
- `case-007`: 4 of 5 runs before, 2 of 5 now

Needed a human more often:

- `case-004`: 0 of 5 runs before, 2 of 5 now
- `case-007`: 0 of 5 runs before, 1 of 5 now

</details>

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan d291afba at commit c0c0c0c0
