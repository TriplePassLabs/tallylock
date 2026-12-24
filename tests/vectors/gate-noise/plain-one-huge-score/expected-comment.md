### TallyLock: not enough runs, so the check fails

This check is too weak to say that the score held. That is not a finding that it got worse. The runs differ so much that a drop of 426.029 would look like noise. Record more runs.

A drop of less than 426.029 can look like noise. More runs find smaller drops: with four times as many runs the limit would be about 213.015. Five runs of each version can see smaller changes than three.

| | Result | Before | Now |
|---|---|---|---|
| score | not enough runs | 0.900 | 200.640 |

<details><summary>More: the runs, the commits, and the receipt</summary>

3 runs before and 5 now.

Before (the baseline): release `v1.3.0` at commit b0b0b0b0. Now (the candidate): plan 68447c3a at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
