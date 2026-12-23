### TallyLock (release): no clear change, check passed

The pass rate fell from 0.543 to 0.529. This check cannot tell it from noise: with nothing changed, a drop this large shows up as much as 50% of the time.

The cost per finished task rose from 0.001842 to 0.001892 USD. This check cannot tell it from noise: with nothing changed, a rise this large shows up about 29% of the time.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 0.543 | 0.529 | -0.014 | unclear |
| cost per finished task | 0.001842 | 0.001892 | +0.000050 | unclear |
| human intervention rate | 0.000 | 0.000 | 0.000 | not worse |

5 baseline runs and 5 candidate runs of 14 cases.

No case broke. 1 of 14 cases passed every baseline run, and it passed every candidate run too.

What this check could see: it would usually notice if 1 of 14 cases that never needed a human now always needed one, but it might not notice if the 1 case that always passed broke, and a rise of the cost per finished task under 0.000291 USD would look like noise. A drop of the pass rate under 0.229 can look like noise when it is spread over many cases, and the drop here, 0.014, is under that. With 20 runs a side the limit would be about 0.097. A rise of the human intervention rate under 0.129 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.033.

<details><summary>Cases that moved (7 passed less often, 6 more often). One case alone can move by chance.</summary>

Passed less often:

- `case-002`: 3 of 5 runs before, 2 of 5 now
- `case-004`: 3 of 5 runs before, 2 of 5 now
- `case-006`: 3 of 5 runs before, 2 of 5 now
- `case-008`: 3 of 5 runs before, 2 of 5 now
- `case-010`: 3 of 5 runs before, 2 of 5 now
- `case-012`: 3 of 5 runs before, 2 of 5 now
- `case-014`: 3 of 5 runs before, 2 of 5 now

Passed more often:

- `case-003`: 2 of 5 runs before, 3 of 5 now
- `case-005`: 2 of 5 runs before, 3 of 5 now
- `case-007`: 2 of 5 runs before, 3 of 5 now
- `case-009`: 2 of 5 runs before, 3 of 5 now
- `case-011`: 2 of 5 runs before, 3 of 5 now
- `case-013`: 2 of 5 runs before, 3 of 5 now

</details>

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan 463363fb at commit c0c0c0c0
