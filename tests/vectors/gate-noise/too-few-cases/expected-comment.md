### TallyLock (release): not enough runs, check blocked

This check is too weak to say that the pass rate held. That is not a finding that it got worse. It would only notice if about 2 of 12 cases that always passed broke, and the policy wants it to notice a loss of 10%. Record more runs or add cases.

This check is too weak to say that the human intervention rate held. That is not a finding that it got worse. It would only notice if about 2 of 12 cases that never needed a human started to need one, and the policy wants it to notice a loss of 10%. Record more runs or add cases.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 1.000 | 1.000 | 0.000 | unknown |
| cost per finished task | 0.001000 | 0.001000 | 0.000000 | not worse |
| human intervention rate | 0.000 | 0.000 | 0.000 | unknown |

3 baseline runs and 3 candidate runs of 12 cases.

What this check could see: it would notice if about 2 of 12 cases that always passed broke, or if about 2 of 12 cases that never needed a human started to need one. Five runs a side can see smaller changes than three.

- Warning: 3 candidate attempts have the same verdict, cost and intervention columns as a baseline attempt.
- Warning: 2 candidate attempts have the same case results as an earlier attempt of the candidate plan.

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan cc1fe784 at commit c0c0c0c0
