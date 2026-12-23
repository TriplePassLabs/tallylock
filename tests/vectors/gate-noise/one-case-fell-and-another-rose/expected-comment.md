### TallyLock (release): no clear change, check passed

No average got worse.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 0.960 | 0.960 | 0.000 | not worse |
| cost per finished task | 0.001042 | 0.001042 | 0.000000 | not worse |
| human intervention rate | 0.000 | 0.000 | 0.000 | not worse |

5 baseline runs and 5 candidate runs of 20 cases.

No case broke. 19 of 20 cases passed every baseline run, and each of them passed at least one candidate run.

What this check could see: it would usually notice if 1 of 20 cases that always passed broke, or if 1 of 20 cases that never needed a human now always needed one, and a rise of the cost per finished task under 0.000050 USD would look like noise. A drop of the pass rate under 0.090 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.033. A rise of the human intervention rate under 0.090 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.023.

<details><summary>Cases that moved (1 passed less often, 1 more often). One case alone can move by chance.</summary>

Passed less often:

- `case-001`: 5 of 5 runs before, 1 of 5 now

Passed more often:

- `case-002`: 1 of 5 runs before, 5 of 5 now

</details>

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan 6dde152a at commit c0c0c0c0
