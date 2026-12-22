### TallyLock (release): no clear change, check passed

No claim got worse.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 0.860 | 0.860 | 0.000 | not worse |
| cost per finished task | 0.001163 | 0.001163 | 0.000000 | not worse |
| human intervention rate | 0.000 | 0.000 | 0.000 | not worse |

5 baseline runs and 5 candidate runs of 30 cases.

What this check could see: it would notice if about 3 of 30 cases that always passed broke, or if the cost per finished task rose by more than 0.000193 USD, or if about 1 of 30 cases that never needed a human started to need one.

- Warning: 4 candidate attempts have the same verdict, cost and intervention columns as a baseline attempt.
- Warning: 1 candidate attempt has the same case results as an earlier attempt of the candidate plan.

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan d291afba at commit c0c0c0c0

Earlier checks of this commit:

- run 99, attempt 1: **blocked**
- run 99, attempt 2: passed
