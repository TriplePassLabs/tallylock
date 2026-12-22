### TallyLock (release): not enough runs, check blocked

The pass rate fell from 1.000 to 0.900, but the runs on each side differ from each other too much to call the drop real. One bad run can do this.

This check is too weak to say that the cost per finished task held. That is not a finding that it got worse. The runs differ so much that a rise of 0.000750 USD would look like noise. Record more runs.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 1.000 | 0.900 | -0.100 | unclear |
| cost per finished task | 0.001000 | 0.001111 | +0.000111 | unknown |
| human intervention rate | 0.000 | 0.000 | 0.000 | not worse |

5 baseline runs and 5 candidate runs of 40 cases.

What this check could see: it would notice if about 3 of 40 cases that always passed broke, or if the cost per finished task rose by more than 0.000750 USD, or if about 1 of 40 cases that never needed a human started to need one.

- Warning: 4 candidate attempts have the same verdict, cost and intervention columns as a baseline attempt.
- Warning: 3 candidate attempts have the same case results as an earlier attempt of the candidate plan.

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan 90c1f293 at commit c0c0c0c0
