### TallyLock: the baseline runs disagree with each other, but the check passes

The human intervention rate fell from 17.0% to 15.0%, but run 2 of the runs before pulls their average up.

Run 2 of the runs before is far above the others. Without it, this comparison would say that the human intervention rate got worse. Check that run, or record that side again.

No case broke. All 40 cases passed all 5 runs before and all 5 runs now.

A drop of the pass rate of less than 3.0 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 0.8 points. A rise of the human intervention rate of less than 12.0 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 5.4 points.

| | Result | Before | Now |
|---|---|---|---|
| pass rate | not worse | 100.0% | 100.0% |
| cost per finished task | not worse | 0.001000 | 0.001000 |
| human help | unclear | 17.0% | 15.0% |

<details><summary>More: the runs, cases that moved, what this check can see, the commits, and the receipt</summary>

5 runs before and 5 now, with 40 cases each.

Cases that moved. One case alone can move by chance.

Needed a human less often:

- `case-001`: 2 of 5 runs before, 1 of 5 now
- `case-003`: 2 of 5 runs before, 1 of 5 now
- `case-004`: 2 of 5 runs before, 1 of 5 now
- `case-005`: 2 of 5 runs before, 1 of 5 now

This check would usually notice if 1 case broke, out of the 40 that passed all 5 runs before, or if 1 case needed a human in all 5 runs now, out of the 10 that needed none in the 5 runs before.

Before (the baseline): release `v1.3.0` at commit b0b0b0b0. Now (the candidate): plan 90c1f293 at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
