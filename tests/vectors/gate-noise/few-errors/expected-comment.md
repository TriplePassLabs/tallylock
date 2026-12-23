### TallyLock (release): no clear change, check passed

The pass rate fell from 0.986 to 0.957. This check cannot tell it from noise: with nothing changed, a drop this large shows up as much as 32% of the time.

The cost per finished task rose from 0.001014 to 0.001045 USD. This check cannot tell it from noise: with nothing changed, a rise this large shows up about 13% of the time.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 0.986 | 0.957 | -0.029 | unclear |
| cost per finished task | 0.001014 | 0.001045 | +0.000030 | unclear |
| human intervention rate | 0.000 | 0.000 | 0.000 | not worse |

5 baseline runs and 5 candidate runs of 14 cases.

No case broke. 13 of 14 cases passed every baseline run, and each of them passed at least one candidate run.

1 of 70 baseline results is an error and counts as failed. 3 of 70 candidate results are errors and count as failed.

What this check could see: it would usually notice if 1 of 14 cases that always passed broke, or if 1 of 14 cases that never needed a human now always needed one, and a rise of the cost per finished task under 0.000086 USD would look like noise. A drop of the pass rate under 0.115 can look like noise when it is spread over many cases, and the drop here, 0.029, is under that. With 20 runs a side the limit would be about 0.043. A rise of the human intervention rate under 0.129 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.033.

<details><summary>Cases that moved (3 passed less often, 1 more often). One case alone can move by chance.</summary>

Passed less often:

- `case-002`: 5 of 5 runs before, 4 of 5 now
- `case-003`: 5 of 5 runs before, 4 of 5 now
- `case-004`: 5 of 5 runs before, 4 of 5 now

Passed more often:

- `case-001`: 4 of 5 runs before, 5 of 5 now

</details>

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan 463363fb at commit c0c0c0c0
