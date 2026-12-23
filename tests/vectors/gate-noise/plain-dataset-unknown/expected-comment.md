### TallyLock (release): no clear change, check passed

No average got worse.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| score | 0.900 | 0.900 | 0.000 | not worse |

4 baseline runs and 4 candidate runs.

What this check could see: a drop of the score under 0.012 would look like noise. With 16 runs a side the limit would be about 0.006. Five runs a side can see smaller changes than three.

- Warning: TallyLock was not told which test set was used, so it cannot see if it changed. Record it with tallylock run --dataset FILE.

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan afb5e1c6 at commit c0c0c0c0
