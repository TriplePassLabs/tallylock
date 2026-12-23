### TallyLock (release): not enough runs, check blocked

This check is too weak to say that the score held. That is not a finding that it got worse. The runs differ so much that a drop of 426.029 would look like noise. Record more runs.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| score | 0.900 | 200.640 | +199.740 | not enough runs |

3 baseline runs and 5 candidate runs.

What this check could see: a drop of the score under 426.029 would look like noise. With four times as many runs the limit would be about 213.015. Five runs a side can see smaller changes than three.

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan 68447c3a at commit c0c0c0c0
