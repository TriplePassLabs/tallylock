### TallyLock (release): better, check passed

The cost per finished task could not be compared with the baseline's: the baseline's cost is only a lower bound, because some tasks have no recorded cost.

The pass rate rose from 0.807 to 0.933, more than run-to-run noise explains.

The human intervention rate fell from 0.140 to 0.067, more than run-to-run noise explains.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 0.807 | 0.933 | +0.127 | better |
| cost per finished task | at least 0.001066 | at least 0.001000 | -0.000066 | unknown |
| human intervention rate | 0.140 | 0.067 | -0.073 | better |

5 baseline runs and 5 candidate runs of 30 cases.

No case broke. 24 of 30 cases passed every baseline run, and each of them passed every candidate run too.

2 cases failed every baseline run and passed every candidate run.

2 cases had no result in any baseline run and passed every candidate run.

2 cases had no result in any baseline run and needed a human in no candidate run.

What this check could see: it would usually notice if 2 of 30 cases that always passed broke, or if 2 of 30 cases that never needed a human now always needed one. A drop of the pass rate under 0.074 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.029. A rise of the human intervention rate under 0.087 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.034.

<details><summary>Other cases that moved (1 passed less often; 1 needed a human more often, 1 less often). One case alone can move by chance.</summary>

Passed less often:

- `case-006`: 1 of 5 runs before, no result now

Needed a human more often:

- `case-006`: 4 of 5 runs before, no result now

Needed a human less often:

- `case-004`: 2 of 5 runs before, 0 of 5 now

</details>

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan d291afba at commit c0c0c0c0
