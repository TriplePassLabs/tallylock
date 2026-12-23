### TallyLock (release): no clear change, check passed

No average got worse.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 1.000 | 1.000 | 0.000 | not worse |
| cost per finished task | 0.001000 | 0.001000 | 0.000000 | not worse |
| human intervention rate | 0.000 | 0.000 | 0.000 | not worse |

4 baseline runs and 4 candidate runs of 20 cases. 1 case is new in the candidate's lock and passed 4 of 4 times. The baseline does not have it, so it was not compared, and the numbers here are those of the other 20 cases.

No case broke. All 20 cases passed every run on both sides.

What this check could see: it would usually notice if 2 of 20 cases that always passed broke, or if 2 of 20 cases that never needed a human now always needed one, and a rise of the cost per finished task under 0.000215 USD would look like noise. A drop of the pass rate under 0.075 can look like noise when it is spread over many cases. With 16 runs a side the limit would be about 0.019. A rise of the human intervention rate under 0.113 can look like noise when it is spread over many cases. With 16 runs a side the limit would be about 0.029. Five runs a side can see smaller changes than three.

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan 22f91fae at commit c0c0c0c0
