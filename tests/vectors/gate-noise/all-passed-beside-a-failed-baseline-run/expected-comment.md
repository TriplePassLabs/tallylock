### TallyLock (release): no clear change, check passed

No average got worse.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 1.000 | 1.000 | 0.000 | not worse |
| cost per finished task | 0.001000 | 0.001000 | 0.000000 | not worse |
| human intervention rate | 0.000 | 0.000 | 0.000 | not worse |

5 baseline runs and 5 candidate runs of 8 cases.

No case broke. All 8 cases passed every completed baseline run, and each of them passed at least one candidate run.

What this check could see: it would usually notice if 1 of 8 cases that always passed broke, or if 1 of 8 cases that never needed a human now always needed one. A drop of the pass rate under 0.150 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.038. A rise of the human intervention rate under 0.225 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.057.

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan bd2a95e2 at commit c0c0c0c0
