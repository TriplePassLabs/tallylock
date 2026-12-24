### TallyLock: no clear change, so the check passes

Not shown to be worse. No average got worse.

No case broke. 20 of 32 cases passed every run before, and each of them passed every run now.

12 cases had no result or never passed, before or now.

A drop of the pass rate of less than 3.8 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 1.0 points. A rise of the human intervention rate of less than 5.7 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 1.5 points.

| | Result | Before | Now |
|---|---|---|---|
| pass rate | not worse | 62.5% | 62.5% |
| cost per finished task | not worse | 0.001600 | 0.001600 |
| human help | not worse | 0.0% | 0.0% |

<details><summary>More: the runs, cases that never passed, what this check can see, the commits, and the receipt</summary>

5 runs before and 5 now, with 32 cases each.

10 of 160 results now are errors and count as failed.

Cases that had no result or never passed, before or now (12):

- `case-021`
- `case-022`
- `case-023`
- `case-024`
- `case-025`
- `case-026`
- `case-027`
- `case-028`
- `case-029`
- `case-030`
- and 2 more

This check would usually notice if 1 of 32 cases that always passed broke, or if 1 of 32 cases that never needed a human now always needed one.

Before (the baseline): the receipt recorded by this repository's own run on `main` at b0b0b0b0. Now (the candidate): plan e85e52c6 at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
