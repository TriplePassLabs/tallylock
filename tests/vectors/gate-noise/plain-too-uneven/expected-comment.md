### TallyLock: not enough runs, so the check fails

This check is too weak to say that the score held. That is not a finding that it got worse. The runs differ so much that a drop of 0.209 would look like noise. Record more runs.

A drop of less than 0.209 can look like noise. More runs find smaller drops: with 16 runs of each version the limit would be about 0.105. Five runs of each version can see smaller changes than three.

| | Result | Before | Now |
|---|---|---|---|
| score | not enough runs | 0.900 | 0.860 |

<details><summary>More: the runs, the commits, and the receipt</summary>

4 runs before and 4 now.

Before (the baseline): release `v1.3.0` at commit b0b0b0b0. Now (the candidate): plan afb5e1c6 at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
