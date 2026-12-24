### TallyLock: better, so the check passes

The cost per finished task could not be compared: the cost before is only a lower bound, because some tasks have no recorded cost.

The pass rate rose from 80.7% to 93.3%, more than noise explains.

The human intervention rate fell from 14.0% to 6.7%, more than noise explains.

No case broke. 24 of 30 cases passed all 5 runs before, and each of them passed all 5 runs now.

4 cases passed none of the 5 runs before and all 5 runs now: `case-001` (no result before), `case-002` (no result before), `case-003` and `case-004`.

Passed none of the 5 runs before and none of the 5 runs now: `case-005`.

A drop of the pass rate of less than 7.4 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 2.9 points. A rise of the human intervention rate of less than 8.7 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 3.4 points.

| | Result | Before | Now |
|---|---|---|---|
| pass rate | better | 80.7% | 93.3% |
| cost per finished task | unknown | at least 0.001066 | at least 0.001000 |
| human help | better | 14.0% | 6.7% |

<details><summary>More: the runs, cases that moved, what this check can see, the commits, and the receipt</summary>

5 runs before and 5 now, with 30 cases each.

2 cases had no result in any of the 5 runs before and needed a human in none of the 5 runs now.

Other cases that moved. One case alone can move by chance.

Passed less often:

- `case-006`: 1 of 5 runs before, no result now

Needed a human more often:

- `case-006`: 4 of 5 runs before, no result now

Needed a human less often:

- `case-004`: 2 of 5 runs before, 0 of 5 now

This check would usually notice if 2 cases broke, out of the 24 that passed all 5 runs before, or if 2 cases needed a human in all 5 runs now, out of the 25 that needed none in the 5 runs before.

Before (the baseline): release `v1.3.0` at commit b0b0b0b0. Now (the candidate): plan d291afba at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
