### TallyLock: the baseline runs disagree with each other, but the check passes

The pass rate rose from 86.6% to 90.2%, but run 1 of the runs before pulls their average down.

Run 1 of the runs before is far below the others. Without it, this comparison would say that the pass rate got worse. Check that run, or record that side again.

This check is too weak to say that the cost per finished task held. That is not a finding that it got worse. The runs differ so much that a rise of 0.001871 USD would look like noise. Record more runs.

A drop of the pass rate of less than 4.8 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 2.2 points. A rise of the human intervention rate of less than 1.8 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 0.5 points.

| | Result | Before | Now |
|---|---|---|---|
| pass rate | unclear | 86.6% | 90.2% |
| cost per finished task | not enough runs | 0.001155 | 0.001109 |
| human help | not worse | 0.0% | 0.0% |

<details><summary>More: the runs, cases that moved, what this check can see, the commits, and the receipt</summary>

5 runs before and 5 now, with 100 cases each.

Cases that moved. One case alone can move by chance.

Passed less often:

- `case-001`: 5 of 5 runs before, 2 of 5 now
- `case-010`: 5 of 5 runs before, 2 of 5 now
- `case-017`: 5 of 5 runs before, 2 of 5 now
- `case-009`: 5 of 5 runs before, 3 of 5 now
- `case-011`: 5 of 5 runs before, 3 of 5 now
- `case-013`: 5 of 5 runs before, 3 of 5 now
- `case-026`: 5 of 5 runs before, 3 of 5 now
- `case-030`: 4 of 5 runs before, 2 of 5 now
- `case-002`: 5 of 5 runs before, 4 of 5 now
- `case-005`: 4 of 5 runs before, 3 of 5 now
- and 11 more

Passed more often:

- `case-016`: 4 of 5 runs before, 5 of 5 now
- `case-029`: 4 of 5 runs before, 5 of 5 now
- `case-031`: 4 of 5 runs before, 5 of 5 now
- `case-032`: 4 of 5 runs before, 5 of 5 now
- `case-033`: 4 of 5 runs before, 5 of 5 now
- `case-034`: 4 of 5 runs before, 5 of 5 now
- `case-035`: 4 of 5 runs before, 5 of 5 now
- `case-037`: 4 of 5 runs before, 5 of 5 now
- `case-038`: 4 of 5 runs before, 5 of 5 now
- `case-040`: 4 of 5 runs before, 5 of 5 now
- and 40 more

This check would usually notice if 1 case broke, out of the 33 that passed all 5 runs before, or if 1 case needed a human in all 5 runs now, out of the 100 that needed none in the 5 runs before.

Before (the baseline): release `v1.3.0` at commit b0b0b0b0. Now (the candidate): plan 14a27673 at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
