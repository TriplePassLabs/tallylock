### TallyLock (release): better, check passed

The pass rate rose from 0.773 to 0.907, more than run-to-run noise explains.

The cost per finished task fell from 0.001293 to 0.001103 USD, more than run-to-run noise explains.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 0.773 | 0.907 | +0.133 | better |
| cost per finished task | 0.001293 | 0.001103 | -0.000190 | better |
| human intervention rate | 0.000 | 0.000 | 0.000 | not worse |

5 baseline runs and 5 candidate runs of 30 cases.

4 cases went the other way: no baseline pass, every candidate run passed.

What this check could see: it would notice if about 3 of 30 cases that always passed broke, or if the cost per finished task rose by more than 0.000126 USD, or if about 1 of 30 cases that never needed a human started to need one.

- Warning: 1 candidate attempt has the same case results as an earlier attempt of the candidate plan.

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan d291afba at commit c0c0c0c0
