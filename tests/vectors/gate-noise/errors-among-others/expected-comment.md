### TallyLock (release): worse, check blocked

Warning: 18 of 145 candidate results are errors: the eval got no answer or no score there. They count as failed. Check the key, the service and its limits before you look at the cases.

The pass rate fell from 0.947 to 0.747. That is more than run-to-run noise: with nothing changed, a drop this large shows up at most 0.01% of the time. 7 of 30 cases passed less often than before. 5 of them passed every baseline run and no candidate run. 1 case has no result in any candidate run. Was it taken out of the eval? Then write a new lock, but first check whether anything else got worse: a new lock would hide it.

The cost per finished task rose from 0.001056 to at least 0.001294 USD. That is more than run-to-run noise: with nothing changed, a rise this large shows up about 0.01% of the time.

The human intervention rate rose from 0.027 to 0.087. That is more than run-to-run noise: with nothing changed, a rise this large shows up at most 0.49% of the time. 3 of 30 cases needed a human more often than before. 2 of them needed a human in no baseline run and in every candidate run.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 0.947 | 0.747 | -0.200 | worse |
| cost per finished task | 0.001056 | at least 0.001294 | +0.000238 | worse |
| human intervention rate | 0.027 | 0.087 | +0.060 | worse |

5 baseline runs and 5 candidate runs of 30 cases.

Broken cases (5). They passed every baseline run and no candidate run:

- `case-001`: an error or no result in every candidate run
- `case-003`
- `case-004`
- `case-005`
- `case-009`: no result in any candidate run

Cases that now always need a human (2). They needed one in no baseline run and in every candidate run:

- `case-001`: an error or no result in every candidate run
- `case-009`: no result in any candidate run

5 of 150 baseline results are errors and count as failed.

What this check could see: it would usually notice if 1 of 30 cases that always passed broke, or if 2 of 30 cases that never needed a human now always needed one, and a rise of the cost per finished task under 0.000062 USD would look like noise. A drop of the pass rate under 0.080 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.035. A rise of the human intervention rate under 0.094 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.037.

<details><summary>Other cases that moved (2 passed less often; 1 needed a human more often, 1 less often). One case alone can move by chance.</summary>

Passed less often:

- `case-002`: 3 of 5 runs before, 0 of 5 now (only errors or no result)
- `case-006`: 4 of 5 runs before, 2 of 5 now

Needed a human more often:

- `case-002`: 0 of 5 runs before, 2 of 5 now (only errors or no result)

Needed a human less often:

- `case-010`: 4 of 5 runs before, 1 of 5 now

</details>

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan d291afba at commit c0c0c0c0
