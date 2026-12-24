### TallyLock: no clear change, so the check passes

Warning: The dataset file that the runs recorded is not the same on both sides. The lock fixes which cases count, not what stands in that file, so an easier question or check there can look like a better version. Look at that change first.

No average got worse.

No case broke. 21 of 30 cases passed every run before, and each of them passed every run now.

A drop of the pass rate of less than 8.0 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 3.5 points. A rise of the cost per finished task of less than 0.000227 USD can look like noise. A rise of the human intervention rate of less than 6.0 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 1.5 points.

| | Result | Before | Now |
|---|---|---|---|
| pass rate | not worse | 86.0% | 86.0% |
| cost per finished task | not worse | 0.001163 | 0.001163 |
| human help | not worse | 0.0% | 0.0% |

1 case is new in the candidate's lock and passed 5 of 5 times. The baseline does not have it, so it was not compared, and the numbers here are those of the other 30 cases.

<details><summary>More: the runs, what this check can see, the commits, and the receipt</summary>

5 runs before and 5 now, with 30 cases each.

This check would usually notice if 1 of 30 cases that always passed broke, or if 1 of 30 cases that never needed a human now always needed one.

Before (the baseline): release `v1.3.0` at commit b0b0b0b0. Now (the candidate): plan e9155590 at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
