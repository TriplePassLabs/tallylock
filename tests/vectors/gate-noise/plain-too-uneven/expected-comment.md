### TallyLock (release): not enough runs, check blocked

This check is too weak to say that the score held. That is not a finding that it got worse. The runs differ so much that a drop of 0.209 would look like noise. Record more runs.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| score | 0.900 | 0.860 | -0.040 | not enough runs |

4 baseline runs and 4 candidate runs.

What this check could see: a drop of the score under 0.209 would look like noise, and the drop here, 0.040, is under that. With 16 runs a side the limit would be about 0.105. Five runs a side can see smaller changes than three.

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan afb5e1c6 at commit c0c0c0c0
