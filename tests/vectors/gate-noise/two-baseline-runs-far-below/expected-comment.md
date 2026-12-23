### TallyLock (release): the baseline runs disagree with each other, check passed

The pass rate rose from 0.702 to 0.918, but runs 2 and 4 of the baseline pull its average down.

Runs 2 and 4 of the baseline are far below its other runs. Without them, this comparison would say that the pass rate got worse. Check those runs, or record the baseline again.

This check is too weak to say that the cost per finished task held. That is not a finding that it got worse. The runs differ so much that a rise of 0.003329 USD would look like noise. Record more runs.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 0.702 | 0.918 | +0.216 | unclear |
| cost per finished task | 0.001425 | 0.001089 | -0.000335 | not enough runs |
| human intervention rate | 0.000 | 0.000 | 0.000 | not worse |

5 baseline runs and 5 candidate runs of 100 cases.

What this check could see: it would usually notice if 2 of 100 cases that always passed broke, or if 1 of 100 cases that never needed a human now always needed one, and a rise of the cost per finished task under 0.003329 USD would look like noise. A drop of the pass rate under 0.056 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.027. A rise of the human intervention rate under 0.018 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.005.

<details><summary>Cases that moved (9 passed less often, 78 more often). One case alone can move by chance.</summary>

Passed less often:

- `case-007`: 5 of 5 runs before, 2 of 5 now
- `case-024`: 4 of 5 runs before, 2 of 5 now
- `case-030`: 3 of 5 runs before, 1 of 5 now
- `case-001`: 4 of 5 runs before, 3 of 5 now
- `case-008`: 4 of 5 runs before, 3 of 5 now
- `case-009`: 4 of 5 runs before, 3 of 5 now
- `case-016`: 3 of 5 runs before, 2 of 5 now
- `case-022`: 3 of 5 runs before, 2 of 5 now
- `case-028`: 3 of 5 runs before, 2 of 5 now

Passed more often:

- `case-002`: 3 of 5 runs before, 5 of 5 now
- `case-015`: 3 of 5 runs before, 5 of 5 now
- `case-029`: 3 of 5 runs before, 5 of 5 now
- `case-033`: 3 of 5 runs before, 5 of 5 now
- `case-035`: 3 of 5 runs before, 5 of 5 now
- `case-036`: 3 of 5 runs before, 5 of 5 now
- `case-038`: 3 of 5 runs before, 5 of 5 now
- `case-041`: 3 of 5 runs before, 5 of 5 now
- `case-042`: 3 of 5 runs before, 5 of 5 now
- `case-043`: 3 of 5 runs before, 5 of 5 now
- and 68 more

</details>

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan 14a27673 at commit c0c0c0c0
