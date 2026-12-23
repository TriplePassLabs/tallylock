### TallyLock (release): the baseline runs disagree with each other, check passed

The human intervention rate fell from 0.170 to 0.150, but run 2 of the baseline pulls its average up.

Run 2 of the baseline is far above its other runs. Without it, this comparison would say that the human intervention rate got worse. Check that run, or record the baseline again.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 1.000 | 1.000 | 0.000 | not worse |
| cost per finished task | 0.001000 | 0.001000 | 0.000000 | not worse |
| human intervention rate | 0.170 | 0.150 | -0.020 | unclear |

5 baseline runs and 5 candidate runs of 40 cases.

No case broke. All 40 cases passed every run on both sides.

What this check could see: it would usually notice if 1 of 40 cases that always passed broke, or if 1 of 40 cases that never needed a human now always needed one. A drop of the pass rate under 0.030 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.008. A rise of the human intervention rate under 0.120 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.054.

<details><summary>Cases that moved (4 needed a human less often). One case alone can move by chance.</summary>

Needed a human less often:

- `case-001`: 2 of 5 runs before, 1 of 5 now
- `case-003`: 2 of 5 runs before, 1 of 5 now
- `case-004`: 2 of 5 runs before, 1 of 5 now
- `case-005`: 2 of 5 runs before, 1 of 5 now

</details>

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan 90c1f293 at commit c0c0c0c0
