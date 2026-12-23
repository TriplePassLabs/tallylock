### TallyLock (release): a real drop, inside your tolerance, check passed

4 of 30 cases passed every baseline run and no candidate run, more than chance explains. The pass rate fell by no more than the tolerance of 0.25, so this is a warning and not a block. Look at these cases.

The pass rate fell from 0.907 to 0.673. This is a real drop, more than chance explains, but inside the tolerance of 0.25.

The cost per finished task rose from 0.001103 to 0.001485 USD. This is a real rise, more than chance explains, but inside the tolerance of 50%.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 0.907 | 0.673 | -0.233 | not worse |
| cost per finished task | 0.001103 | 0.001485 | +0.000382 | not worse |
| human intervention rate | 0.000 | 0.000 | 0.000 | not worse |

5 baseline runs and 5 candidate runs of 30 cases.

Broken cases (4). They passed every baseline run and no candidate run:

- `case-001`
- `case-002`
- `case-003`
- `case-004`

What this check could see: it would usually notice if 1 of 30 cases that always passed broke, or if 1 of 30 cases that never needed a human now always needed one, and a rise of the cost per finished task under 0.000239 USD would look like noise. A drop of the pass rate under 0.100 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.045. A rise of the human intervention rate under 0.060 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.015.

<details><summary>Other cases that moved (6 passed less often). One case alone can move by chance.</summary>

Passed less often:

- `case-005`: 5 of 5 runs before, 2 of 5 now
- `case-007`: 5 of 5 runs before, 2 of 5 now
- `case-009`: 5 of 5 runs before, 2 of 5 now
- `case-006`: 5 of 5 runs before, 3 of 5 now
- `case-008`: 5 of 5 runs before, 3 of 5 now
- `case-010`: 5 of 5 runs before, 3 of 5 now

</details>

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan e8ab8558 at commit c0c0c0c0
