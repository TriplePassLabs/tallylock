### TallyLock: a real drop, inside the tolerance, so the check passes

4 of 30 cases passed all 5 runs before and none of the 5 runs now, more than chance explains. The pass rate fell by no more than the tolerance of 0.25 (25.0 points), so this is only a warning. Look at these cases.

The pass rate fell from 90.7% to 67.3%. This is a real drop, more than chance explains, but inside the tolerance of 0.25 (25.0 points).

The cost per finished task rose from 0.001103 to 0.001485 USD. This is a real rise, more than chance explains, but inside the tolerance of 0.5 (50% of the cost).

Broken cases (4). They passed all 5 runs before and none of the 5 runs now:

- `case-001`
- `case-002`
- `case-003`
- `case-004`

A drop of the pass rate of less than 10.0 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 4.5 points. A rise of the cost per finished task of less than 0.000239 USD can look like noise. A rise of the human intervention rate of less than 6.0 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 1.5 points.

| | Result | Before | Now |
|---|---|---|---|
| pass rate | not worse | 90.7% | 67.3% |
| cost per finished task | not worse | 0.001103 | 0.001485 |
| human help | not worse | 0.0% | 0.0% |

<details><summary>More: the runs, cases that moved, what this check can see, the commits, and the receipt</summary>

5 runs before and 5 now, with 30 cases each.

Other cases that moved. One case alone can move by chance.

Passed less often:

- `case-005`: 5 of 5 runs before, 2 of 5 now
- `case-007`: 5 of 5 runs before, 2 of 5 now
- `case-009`: 5 of 5 runs before, 2 of 5 now
- `case-006`: 5 of 5 runs before, 3 of 5 now
- `case-008`: 5 of 5 runs before, 3 of 5 now
- `case-010`: 5 of 5 runs before, 3 of 5 now

This check would usually notice if 1 case broke, out of the 24 that passed all 5 runs before, or if 1 case needed a human in all 5 runs now, out of the 30 that needed none in the 5 runs before.

Before (the baseline): release `v1.3.0` at commit b0b0b0b0. Now (the candidate): plan e8ab8558 at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
