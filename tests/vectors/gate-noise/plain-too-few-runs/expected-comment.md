### TallyLock: not enough runs, so the check fails

Too few runs to judge: 4 scored runs before and 1 now, and each side needs at least 3. Record 5 runs of each version.

| | Result | Before | Now |
|---|---|---|---|
| score | not enough runs | 0.900 | 0.700 |

<details><summary>More: the runs, the commits, and the receipt</summary>

4 runs before and 1 now.

Before (the baseline): release `v1.3.0` at commit b0b0b0b0. Now (the candidate): plan 5493a733 at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
