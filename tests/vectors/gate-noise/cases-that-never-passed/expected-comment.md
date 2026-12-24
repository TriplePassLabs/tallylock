### TallyLock: no clear change, so the check passes

Not shown to be worse. No average got worse.

No case broke. 14 of 16 cases passed all 5 runs before, and each of them passed all 5 runs now.

Passed none of the 5 runs before and none of the 5 runs now: `case-015` and `case-016`. This pull request did not change that.

A drop of the pass rate of less than 7.5 points can look like noise when it is spread over many cases. More runs find smaller drops: with 20 runs of each version the limit would be about 1.9 points. A rise of the human intervention rate of less than 11.3 points can look like noise when it is spread over many cases. More runs find smaller rises: with 20 runs of each version the limit would be about 2.9 points.

| | Result | Before | Now |
|---|---|---|---|
| pass rate | not worse | 87.5% | 87.5% |
| cost per finished task | not worse | 0.001143 | 0.001143 |
| human help | not worse | 0.0% | 0.0% |

<details><summary>More: the runs, what this check can see, the commits, and the receipt</summary>

5 runs before and 5 now, with 16 cases each.

5 runs now gave the same results as a run before, case by case. That is normal when most cases give the same answer every time. If it surprises you, check that the new version really ran and wrote a new results file.

1 of 80 results before is an error and counts as failed. 1 of 80 results now is an error and counts as failed.

This check would usually notice if 1 case broke, out of the 14 that passed all 5 runs before, or if 1 case needed a human in all 5 runs now, out of the 16 that needed none in the 5 runs before.

Before (the baseline): the receipt recorded by this repository's own run on `main` at b0b0b0b0. Now (the candidate): plan 3602af60 at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
