### TallyLock (release): no clear change, check passed

The pass rate fell from 0.507 to 0.494. This check cannot tell it from noise: with nothing changed, a drop this large shows up more than 2.5% of the time.

The cost per finished task rose from 0.001973 to 0.002022 USD. This check cannot tell it from noise: with nothing changed, a rise this large shows up about 15% of the time.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 0.507 | 0.494 | -0.012 | unclear |
| cost per finished task | 0.001973 | 0.002022 | +0.000049 | unclear |
| human intervention rate | 0.000 | 0.000 | 0.000 | not worse |

5 baseline runs and 5 candidate runs of 470 cases.

No case broke. 66 of 470 cases passed every baseline run, and each of them passed at least one candidate run.

What this check could see: it would usually notice if 3 of 470 cases that always passed broke, or if 1 of 470 cases that never needed a human now always needed one, and a rise of the cost per finished task under 0.000202 USD would look like noise. A drop of the pass rate under 0.027 can look like noise when it is spread over many cases, and the drop here, 0.012, is under that. With 20 runs a side the limit would be about 0.013. A rise of the human intervention rate under 0.004 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.001.

<details><summary>Cases that moved (163 passed less often, 149 more often). One case alone can move by chance.</summary>

Passed less often:

- `case-402`: 5 of 5 runs before, 1 of 5 now
- `case-026`: 5 of 5 runs before, 2 of 5 now
- `case-029`: 4 of 5 runs before, 1 of 5 now
- `case-032`: 5 of 5 runs before, 2 of 5 now
- `case-074`: 3 of 5 runs before, 0 of 5 now
- `case-113`: 4 of 5 runs before, 1 of 5 now
- `case-304`: 3 of 5 runs before, 0 of 5 now
- `case-316`: 4 of 5 runs before, 1 of 5 now
- `case-322`: 5 of 5 runs before, 2 of 5 now
- `case-329`: 4 of 5 runs before, 1 of 5 now
- and 153 more

Passed more often:

- `case-299`: 0 of 5 runs before, 4 of 5 now
- `case-015`: 0 of 5 runs before, 3 of 5 now
- `case-066`: 2 of 5 runs before, 5 of 5 now
- `case-108`: 1 of 5 runs before, 4 of 5 now
- `case-347`: 2 of 5 runs before, 5 of 5 now
- `case-385`: 0 of 5 runs before, 3 of 5 now
- `case-465`: 1 of 5 runs before, 4 of 5 now
- `case-022`: 0 of 5 runs before, 2 of 5 now
- `case-027`: 0 of 5 runs before, 2 of 5 now
- `case-040`: 0 of 5 runs before, 2 of 5 now
- and 139 more

</details>

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan 6d7d9511 at commit c0c0c0c0
