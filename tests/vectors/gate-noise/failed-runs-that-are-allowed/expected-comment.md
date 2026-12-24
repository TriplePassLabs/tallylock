### TallyLock: no clear change, so the check passes

No average got worse.

No case broke. 15 of 16 cases passed all 5 runs before, and each of them passed at least one of the 5 compared runs now.

5 runs now failed, so they were not compared, and these numbers do not show them. In 5 of 10 runs now, the results file `.latest_run_full.json` was missing, was older than the run, or could not be read.

A drop of the pass rate of less than 8.8 points can look like noise when it is spread over many cases. More runs find smaller drops: with 20 runs of each version the limit would be about 2.9 points. A rise of the cost per finished task of less than 0.000064 USD can look like noise. A rise of the human intervention rate of less than 11.3 points can look like noise when it is spread over many cases. More runs find smaller rises: with 20 runs of each version the limit would be about 2.9 points.

| | Result | Before | Now |
|---|---|---|---|
| pass rate | not worse | 98.8% | 98.8% |
| cost per finished task | not worse | 0.001013 | 0.001013 |
| human help | not worse | 0.0% | 0.0% |

<details><summary>More: the runs, what this check can see, the commits, and the receipt</summary>

5 runs before and 5 now, with 16 cases each.

5 runs now gave the same results as a run before, case by case. That is normal when most cases give the same answer every time. If it surprises you, check that the new version really ran and wrote a new results file.

This check would usually notice if 1 case broke, out of the 15 that passed all 5 runs before, or if 1 case needed a human in all 5 compared runs now, out of the 16 that needed none in the 5 runs before.

Before (the baseline): the receipt recorded by this repository's own run on `main` at b0b0b0b0. Now (the candidate): plan 033b3aa2 at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
