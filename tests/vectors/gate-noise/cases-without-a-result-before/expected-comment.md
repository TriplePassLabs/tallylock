### TallyLock (release): better, check passed

The cost per finished task could not be compared with the baseline's: the baseline's cost is only a lower bound, because some tasks have no recorded cost.

The pass rate rose from 0.833 to 0.967, more than run-to-run noise explains.

The human intervention rate fell from 0.113 to 0.033, more than run-to-run noise explains.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 0.833 | 0.967 | +0.133 | better |
| cost per finished task | at least 0.001064 | at least 0.001000 | -0.000064 | unknown |
| human intervention rate | 0.113 | 0.033 | -0.080 | better |

5 baseline runs and 5 candidate runs of 30 cases.

No case broke. 25 of 30 cases passed every baseline run, and each of them passed every candidate run too.

2 cases failed every baseline run and passed every candidate run.

2 cases had no result in any baseline run and passed every candidate run.

2 cases had no result in any baseline run and needed a human in no candidate run.

What this check could see: it would usually notice if 2 of 30 cases that always passed broke, or if 2 of 30 cases that never needed a human now always needed one.

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan d291afba at commit c0c0c0c0
