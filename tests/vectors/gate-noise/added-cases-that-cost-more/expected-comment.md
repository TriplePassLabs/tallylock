### TallyLock: no clear change, so the check passes

Not shown to be worse. No average got worse.

No case broke. All 20 cases passed all 4 runs before and all 4 runs now.

A drop of the pass rate of less than 7.5 points can look like noise when it is spread over many cases. More runs find smaller drops: with 16 runs of each version the limit would be about 1.9 points. A rise of the cost per finished task of less than 0.000215 USD can look like noise. A rise of the human intervention rate of less than 11.3 points can look like noise when it is spread over many cases. More runs find smaller rises: with 16 runs of each version the limit would be about 2.9 points. Five runs of each version can see smaller changes than three.

| | Result | Before | Now |
|---|---|---|---|
| pass rate | not worse | 100.0% | 100.0% |
| cost per finished task | not worse | 0.001000 | 0.001000 |
| human help | not worse | 0.0% | 0.0% |

1 case is new in the candidate's lock and passed 4 of 4 times. The baseline does not have it, so it was not compared, and the numbers here are those of the other 20 cases.

<details><summary>More: the runs, what this check can see, the commits, and the receipt</summary>

4 runs before and 4 now, with 20 cases each.

4 runs now gave the same results as a run before, case by case. That is normal when most cases give the same answer every time. If it surprises you, check that the new version really ran and wrote a new results file.

This check would usually notice if 2 cases broke, out of the 20 that passed all 4 runs before, or if 2 cases needed a human in all 4 runs now, out of the 20 that needed none in the 4 runs before.

Before (the baseline): release `v1.3.0` at commit b0b0b0b0. Now (the candidate): plan 22f91fae at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
