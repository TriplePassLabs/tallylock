### TallyLock: no clear change, so the check passes

Not shown to be worse. No average got worse.

No case broke. 19 of 20 cases passed all 5 runs before, and each of them passed all 5 runs now.

Passed none of the 5 runs before and none of the 5 runs now: `case-001`.

A drop of the pass rate of less than 6.0 points can look like noise when it is spread over many cases. More runs find smaller drops: with 20 runs of each version the limit would be about 1.5 points. A rise of the human intervention rate of less than 9.0 points can look like noise when it is spread over many cases. More runs find smaller rises: with 20 runs of each version the limit would be about 2.3 points.

| | Result | Before | Now |
|---|---|---|---|
| pass rate | not worse | 95.0% | 95.0% |
| cost per finished task | not worse | 0.001053 | 0.001053 |
| human help | not worse | 0.0% | 0.0% |

<details><summary>More: the runs, what this check can see, the commits, and the receipt</summary>

5 runs before and 5 now, with 20 cases each.

5 runs now gave the same results as a run before, case by case. That is normal when most cases give the same answer every time. If it surprises you, check that the new version really ran and wrote a new results file.

This check would usually notice if 1 case broke, out of the 19 that passed all 5 runs before, or if 1 case needed a human in all 5 runs now, out of the 20 that needed none in the 5 runs before.

Before (the baseline): release `v1.3.0` at commit b0b0b0b0. Now (the candidate): plan 122d2ab2 at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
