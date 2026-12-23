### TallyLock: worse, so the check fails

The score fell from 0.900 to 0.700. That is more than noise: with nothing changed, a drop this large shows up about 1 time in 10,000.

Next: look for the cause in what changed since commit b0b0b0b0, or in something outside the code, such as the model itself.

| | Result | Before | Now | Change |
|---|---|---|---|---|
| score | worse | 0.900 | 0.700 | -0.200 |

<details><summary>More: the runs, what this check can see, the commits, and the receipt</summary>

4 runs before and 4 now.

A drop of less than 0.012 can look like noise. With 16 runs a side the limit would be about 0.006. Five runs a side can see smaller changes than three.

Before (the baseline): release `v1.3.0` at commit b0b0b0b0. Now (the candidate): plan afb5e1c6 at commit c0c0c0c0.

Receipt file: [download it from this run](https://github.com/example/agent/actions/runs/101/artifacts/7) while you are signed in to GitHub, then open it on [the check page](https://triplepasslabs.com/tallylock/verify/). The page uploads nothing.

[The run of this check](https://github.com/example/agent/actions/runs/101) has its log.

</details>
