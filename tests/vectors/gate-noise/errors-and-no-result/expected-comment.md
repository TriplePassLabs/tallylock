### TallyLock (release): the cost is not known, check blocked

The cost per finished task could not be compared with the baseline's: the baseline's cost is only a lower bound, because some tasks have no recorded cost.

The human intervention rate rose from 0.053 to 0.080. This check cannot tell it from noise: with nothing changed, a rise this large shows up as much as 20% of the time. 1 case has no result in any candidate run. Was it taken out of the eval? Then write a new lock, but first check whether anything else got worse: a new lock would hide it.

The pass rate rose from 0.853 to 0.867, more than run-to-run noise explains.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 0.853 | 0.867 | +0.013 | better |
| cost per finished task | at least 0.001109 | at least 0.001061 | -0.000048 | unknown |
| human intervention rate | 0.053 | 0.080 | +0.027 | unclear |

5 baseline runs and 5 candidate runs of 30 cases.

Possibly broken case (1). It passed every baseline run and no candidate run, which chance can do with this many runs:

- `case-002`: an error or no result in every candidate run

1 case failed every baseline run and passed every candidate run.

1 case had an error or no result in every baseline run and passed every candidate run.

Case that now always needs a human (1). It needed one in no baseline run and in every candidate run, which chance can do with this many runs:

- `case-005`: no result in any candidate run

1 case had no result in any baseline run and needed a human in no candidate run.

7 of 142 baseline results are errors and count as failed. 8 of 138 candidate results are errors and count as failed.

What this check could see: it would usually notice if 2 of 30 cases that always passed broke, or if 2 of 30 cases that never needed a human now always needed one. A drop of the pass rate under 0.067 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.029. A rise of the human intervention rate under 0.100 can look like noise when it is spread over many cases, and the rise here, 0.027, is under that. With 20 runs a side the limit would be about 0.040.

<details><summary>Other cases that moved (1 passed less often; 2 needed a human more often, 1 less often). One case alone can move by chance.</summary>

Passed less often:

- `case-003`: 3 of 5 runs before, 0 of 5 now (only errors or no result)

Needed a human more often:

- `case-003`: 0 of 5 runs before, 4 of 5 now (only errors or no result)
- `case-002`: 0 of 5 runs before, 3 of 5 now (only errors or no result)

Needed a human less often:

- `case-001`: 3 of 5 runs before, 0 of 5 now

</details>

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan d291afba at commit c0c0c0c0
