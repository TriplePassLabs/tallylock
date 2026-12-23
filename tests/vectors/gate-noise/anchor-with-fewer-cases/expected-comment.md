### TallyLock (release): no clear change, check passed

No average got worse.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 0.865 | 0.865 | 0.000 | not worse |
| cost per finished task | 0.001157 | 0.001157 | 0.000000 | not worse |
| human intervention rate | 0.000 | 0.000 | 0.000 | not worse |

5 baseline runs and 5 candidate runs of 31 cases.

No case broke against the baseline. 22 of 31 cases passed every baseline run, and each of them passed every candidate run too.

What this check could see: it would usually notice if 1 of 31 cases that always passed broke, or if 1 of 31 cases that never needed a human now always needed one, and a rise of the cost per finished task under 0.000218 USD would look like noise. A drop of the pass rate under 0.078 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.034. A rise of the human intervention rate under 0.059 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.015.

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan 1b2dae58 at commit c0c0c0c0 · anchor plan e8d26778
