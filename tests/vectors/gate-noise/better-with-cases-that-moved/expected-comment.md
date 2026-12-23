### TallyLock (release): better, check passed

The pass rate rose from 0.745 to 0.970, more than run-to-run noise explains.

The cost per finished task fell from 0.001342 to 0.001031 USD, more than run-to-run noise explains.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 0.745 | 0.970 | +0.225 | better |
| cost per finished task | 0.001342 | 0.001031 | -0.000311 | better |
| human intervention rate | 0.000 | 0.000 | 0.000 | not worse |

10 baseline runs and 5 candidate runs of 20 cases.

No case broke. 14 of 20 cases passed every baseline run, and each of them passed at least one candidate run.

4 cases failed every baseline run and passed every candidate run.

What this check could see: it would usually notice if 1 of 20 cases that always passed broke, or if 1 of 20 cases that never needed a human now always needed one, and a rise of the cost per finished task under 0.000054 USD would look like noise. A drop of the pass rate under 0.080 can look like noise when it is spread over many cases. With four times as many runs the limit would be about 0.035. A rise of the human intervention rate under 0.050 can look like noise when it is spread over many cases. With four times as many runs the limit would be about 0.013.

<details><summary>Other cases that moved (1 passed less often, 2 more often). One case alone can move by chance.</summary>

Passed less often:

- `case-006`: 10 of 10 runs before, 4 of 5 now

Passed more often:

- `case-005`: 0 of 10 runs before, 3 of 5 now
- `case-007`: 9 of 10 runs before, 5 of 5 now

</details>

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan 6dde152a at commit c0c0c0c0
