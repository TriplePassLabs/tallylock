### TallyLock (release): no clear change, check blocked

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 1.000 | 1.000 | 0.000 | not worse |
| cost per finished task | at least 0.001975 | 0.002000 | +0.000025 | unknown |
| human intervention rate | 0.000 | 0.000 | 0.000 | not worse |

4 baseline runs and 4 candidate runs of 20 cases.

What this check could see: it would notice if about 1 of 20 cases that always passed broke, or if the cost per finished task rose by more than 0.000322 USD, or if about 2 of 20 cases that never needed a human started to need one. Five runs a side can see smaller changes than three.

- Blocked: The cost per finished task could not be compared with the baseline's: the baseline's cost is only a lower bound, because some tasks have no recorded cost.
- Warning: 4 candidate attempts have the same verdict, cost and intervention columns as a baseline attempt.
- Warning: 1 candidate attempt has the same case results as an earlier attempt of the candidate plan.

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan 3ff0b35a at commit c0c0c0c0
