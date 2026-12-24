### TallyLock: no clear change, so the check passes

Not shown to be worse. The score went from 0.900 to 0.892, and this check cannot tell that from noise: with nothing changed, a drop this large shows up about 15 times in 100.

A drop of less than 0.013 can look like noise. More runs find smaller drops: with 16 runs of each version the limit would be about 0.007. Five runs of each version can see smaller changes than three.

| | Result | Before | Now |
|---|---|---|---|
| score | unclear | 0.900 | 0.892 |

<details><summary>More: the runs, the commits, and the receipt</summary>

4 runs before and 4 now.

Before (the baseline): release `v1.3.0` at commit b0b0b0b0. Now (the candidate): plan afb5e1c6 at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
