### TallyLock: no clear change, so the check passes

No average got worse.

No case broke. All 8 cases passed all 5 compared runs before, and each of them passed at least one of the 5 runs now.

1 run before failed, so it was not compared, and these numbers do not show it. In 1 of 6 runs before, the results file `export.json` had no result for any case in the lock.

A drop of the pass rate of less than 15.0 points can look like noise when it is spread over many cases. More runs find smaller drops: with 20 runs of each version the limit would be about 3.8 points. A rise of the human intervention rate of less than 22.5 points can look like noise when it is spread over many cases. More runs find smaller rises: with 20 runs of each version the limit would be about 5.7 points.

| | Result | Before | Now |
|---|---|---|---|
| pass rate | not worse | 100.0% | 100.0% |
| cost per finished task | not worse | 0.001000 | 0.001000 |
| human help | not worse | 0.0% | 0.0% |

<details><summary>More: the runs, what this check can see, the commits, and the receipt</summary>

5 runs before and 5 now, with 8 cases each.

5 runs now gave the same results as a run before, case by case. That is normal when most cases give the same answer every time. If it surprises you, check that the new version really ran and wrote a new results file.

This check would usually notice if 1 case broke, out of the 8 that passed all 5 compared runs before, or if 1 case needed a human in all 5 runs now, out of the 8 that needed none in the 5 compared runs before.

Before (the baseline): release `v1.3.0` at commit b0b0b0b0. Now (the candidate): plan bd2a95e2 at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
