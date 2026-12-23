### TallyLock (release): no clear change, check passed

The cost per finished task could not be compared with the baseline's: no baseline run finished a task.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 0.000 | 0.000 | 0.000 | not worse |
| cost per finished task | none | none | none | unknown |
| human intervention rate | 1.000 | 1.000 | 0.000 | not worse |

5 baseline runs and 5 candidate runs of 10 cases.

What this check could see: it would usually notice if 1 of 10 cases that always passed broke, or if 1 of 10 cases that never needed a human now always needed one.

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan 0e90f142 at commit c0c0c0c0
