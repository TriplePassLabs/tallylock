### TallyLock (release): the baseline runs disagree with each other, check passed

The pass rate rose from 0.866 to 0.902, but run 1 of the baseline pulls its average down.

Run 1 of the baseline is far below its other runs. Without it, this comparison would say that the pass rate got worse. Check that run, or record the baseline again.

This check is too weak to say that the cost per finished task held. That is not a finding that it got worse. The runs differ so much that a rise of 0.001871 USD would look like noise. Record more runs.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 0.866 | 0.902 | +0.036 | unclear |
| cost per finished task | 0.001155 | 0.001109 | -0.000046 | not enough runs |
| human intervention rate | 0.000 | 0.000 | 0.000 | not worse |

5 baseline runs and 5 candidate runs of 100 cases.

What this check could see: it would usually notice if 1 of 100 cases that always passed broke, or if 1 of 100 cases that never needed a human now always needed one, and a rise of the cost per finished task under 0.001871 USD would look like noise. A drop of the pass rate under 0.048 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.022. A rise of the human intervention rate under 0.018 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.005.

<details><summary>Cases that moved (21 passed less often, 50 more often). One case alone can move by chance.</summary>

Passed less often:

- `case-001`: 5 of 5 runs before, 2 of 5 now
- `case-010`: 5 of 5 runs before, 2 of 5 now
- `case-017`: 5 of 5 runs before, 2 of 5 now
- `case-009`: 5 of 5 runs before, 3 of 5 now
- `case-011`: 5 of 5 runs before, 3 of 5 now
- `case-013`: 5 of 5 runs before, 3 of 5 now
- `case-026`: 5 of 5 runs before, 3 of 5 now
- `case-030`: 4 of 5 runs before, 2 of 5 now
- `case-002`: 5 of 5 runs before, 4 of 5 now
- `case-005`: 4 of 5 runs before, 3 of 5 now
- and 11 more

Passed more often:

- `case-016`: 4 of 5 runs before, 5 of 5 now
- `case-029`: 4 of 5 runs before, 5 of 5 now
- `case-031`: 4 of 5 runs before, 5 of 5 now
- `case-032`: 4 of 5 runs before, 5 of 5 now
- `case-033`: 4 of 5 runs before, 5 of 5 now
- `case-034`: 4 of 5 runs before, 5 of 5 now
- `case-035`: 4 of 5 runs before, 5 of 5 now
- `case-037`: 4 of 5 runs before, 5 of 5 now
- `case-038`: 4 of 5 runs before, 5 of 5 now
- `case-040`: 4 of 5 runs before, 5 of 5 now
- and 40 more

</details>

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan 14a27673 at commit c0c0c0c0
