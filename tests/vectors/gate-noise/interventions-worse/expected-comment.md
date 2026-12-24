### TallyLock: worse, so the check fails

The human intervention rate rose from 0.0% to 47.8%. That is more than noise: with nothing changed, a rise this large shows up at most 1 time in 10,000.

Cases that now always need a human (9). They needed one in all 3 runs now and in none of the 3 runs before:

- `case-001`
- `case-002`
- `case-003`
- `case-008`
- `case-009`
- `case-010`
- `case-015`
- `case-016`
- `case-017`

11 other cases needed a human more often than before.

Next: look for the cause in what changed since commit `b0b0b0b0`, or in something outside the code, such as the model itself.

All 30 cases passed all 3 runs before and all 3 runs now.

| | Result | Before | Now |
|---|---|---|---|
| pass rate | not worse | 100.0% | 100.0% |
| cost per finished task | not worse | 0.001000 | 0.001000 |
| human help | worse | 0.0% | 47.8% |

<details><summary>More: the runs, cases that moved, what this check can see, the commits, and the receipt</summary>

3 runs before and 3 now, with 30 cases each.

Other cases that moved. One case alone can move by chance.

Needed a human more often:

- `case-004`: 0 of 3 runs before, 2 of 3 now
- `case-007`: 0 of 3 runs before, 2 of 3 now
- `case-011`: 0 of 3 runs before, 2 of 3 now
- `case-014`: 0 of 3 runs before, 2 of 3 now
- `case-018`: 0 of 3 runs before, 2 of 3 now
- `case-005`: 0 of 3 runs before, 1 of 3 now
- `case-006`: 0 of 3 runs before, 1 of 3 now
- `case-012`: 0 of 3 runs before, 1 of 3 now
- `case-013`: 0 of 3 runs before, 1 of 3 now
- `case-019`: 0 of 3 runs before, 1 of 3 now
- and 1 more

This check would usually notice if 2 cases broke, out of the 30 that passed all 3 runs before, or if 2 cases needed a human in all 3 runs now, out of the 30 that needed none in the 3 runs before. A drop of the pass rate of less than 6.7 points can look like noise when it is spread over many cases. With 12 runs of each version the limit would be about 1.7 points. A rise of the human intervention rate of less than 22.3 points can look like noise when it is spread over many cases. With 12 runs of each version the limit would be about 9.2 points. Five runs of each version can see smaller changes than three.

Before (the baseline): release `v1.3.0` at commit b0b0b0b0. Now (the candidate): plan b651717f at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
