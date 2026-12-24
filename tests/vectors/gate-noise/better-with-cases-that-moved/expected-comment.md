### TallyLock: better, so the check passes

The pass rate rose from 74.5% to 97.0%, more than noise explains.

The cost per finished task fell from 0.001342 to 0.001031 USD, more than noise explains.

No case broke. 14 of 20 cases passed all 10 runs before, and each of them passed at least one of the 5 runs now.

4 cases passed none of the 10 runs before and all 5 runs now: `case-001`, `case-002`, `case-003` and `case-004`.

A drop of the pass rate of less than 8.0 points can look like noise when it is spread over many cases. With four times as many runs the limit would be about 3.5 points. A rise of the cost per finished task of less than 0.000054 USD can look like noise. A rise of the human intervention rate of less than 5.0 points can look like noise when it is spread over many cases. With four times as many runs the limit would be about 1.3 points.

| | Result | Before | Now |
|---|---|---|---|
| pass rate | better | 74.5% | 97.0% |
| cost per finished task | better | 0.001342 | 0.001031 |
| human help | not worse | 0.0% | 0.0% |

<details><summary>More: the runs, cases that moved, what this check can see, the commits, and the receipt</summary>

10 runs before and 5 now, with 20 cases each.

Other cases that moved. One case alone can move by chance.

Passed less often:

- `case-006`: 10 of 10 runs before, 4 of 5 now

Passed more often:

- `case-005`: 0 of 10 runs before, 3 of 5 now
- `case-007`: 9 of 10 runs before, 5 of 5 now

This check would usually notice if 1 case broke, out of the 14 that passed all 10 runs before, or if 1 case needed a human in all 5 runs now, out of the 20 that needed none in the 10 runs before.

Before (the baseline): release `v1.3.0` at commit b0b0b0b0. Now (the candidate): plan 6dde152a at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
