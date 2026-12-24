### TallyLock: no clear change, so the check passes

Not shown to be worse. No average got worse.

No case broke. 20 of 32 cases passed all 5 runs before, and each of them passed all 5 runs now.

12 cases passed none of the 5 runs before and none of the 5 runs now.

A drop of the pass rate of less than 3.8 points can look like noise when it is spread over many cases. More runs find smaller drops: with 20 runs of each version the limit would be about 1.0 points. A rise of the human intervention rate of less than 5.7 points can look like noise when it is spread over many cases. More runs find smaller rises: with 20 runs of each version the limit would be about 1.5 points.

| | Result | Before | Now |
|---|---|---|---|
| pass rate | not worse | 62.5% | 62.5% |
| cost per finished task | not worse | 0.001600 | 0.001600 |
| human help | not worse | 0.0% | 0.0% |

<details><summary>More: the runs, cases that passed none of the runs, what this check can see, the commits, and the receipt</summary>

5 runs before and 5 now, with 32 cases each.

10 of 160 results now are errors and count as failed.

Cases that passed none of the runs, before or now (12):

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

This check would usually notice if 1 case broke, out of the 20 that passed all 5 runs before, or if 1 case needed a human in all 5 runs now, out of the 32 that needed none in the 5 runs before.

Before (the baseline): the receipt recorded by this repository's own run on `main` at b0b0b0b0. Now (the candidate): plan e85e52c6 at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
