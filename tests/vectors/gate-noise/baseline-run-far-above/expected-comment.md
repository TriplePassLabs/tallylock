### TallyLock (release): the baseline runs disagree with each other, check passed

The human intervention rate fell from 0.170 to 0.150, but run 2 of the baseline pulls its average up.

Run 2 of the baseline is far above its other runs. Without it, this comparison would say that the human intervention rate got worse. Check that run, or record the baseline again.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 1.000 | 1.000 | 0.000 | not worse |
| cost per finished task | 0.001000 | 0.001000 | 0.000000 | not worse |
| human intervention rate | 0.170 | 0.150 | -0.020 | unclear |

5 baseline runs and 5 candidate runs of 40 cases.

No case broke. All 40 cases passed every baseline run, and each of them passed at least one candidate run.

What this check could see: it would usually notice if 1 of 40 cases that always passed broke, or if 1 of 40 cases that never needed a human now always needed one.

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan 90c1f293 at commit c0c0c0c0
