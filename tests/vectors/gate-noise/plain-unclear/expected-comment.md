### TallyLock (release): no clear change, check passed

The score fell from 0.900 to 0.892. This check cannot tell it from noise: with nothing changed, a drop this large shows up as much as 15% of the time.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| score | 0.900 | 0.892 | -0.008 | unclear |

4 baseline runs and 4 candidate runs.

What this check could see: a drop of the score under 0.013 would look like noise. Five runs a side can see smaller changes than three.

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan afb5e1c6 at commit c0c0c0c0
