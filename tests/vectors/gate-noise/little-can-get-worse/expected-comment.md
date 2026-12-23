### TallyLock (release): no clear change, check passed

No average got worse.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 0.100 | 0.100 | 0.000 | not worse |
| cost per finished task | 0.010000 | 0.010000 | 0.000000 | not worse |
| human intervention rate | 0.900 | 0.900 | 0.000 | not worse |

5 baseline runs and 5 candidate runs of 10 cases.

No case broke. 1 of 10 cases passed every baseline run, and it passed every candidate run too.

What this check could see: it would usually notice if 1 of 10 cases that always passed broke, or if 1 of 10 cases that never needed a human now always needed one. Spread over many cases, a drop of the pass rate of any size can look like noise. With 20 runs a side, only one under about 0.030 could. Spread over many cases, a rise of the human intervention rate of any size can look like noise. With 20 runs a side, only one under about 0.045 could.

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan 0e90f142 at commit c0c0c0c0
