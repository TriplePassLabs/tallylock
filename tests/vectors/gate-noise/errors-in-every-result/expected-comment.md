### TallyLock: worse, so the check fails

Warning: 42 of 42 results now are errors: the eval got no answer or no score there. They count as failed. Check the key, the service and its limits before you look at the cases.

The pass rate fell from 78.6% to 0.0%. That is more than noise: with nothing changed, a drop this large shows up at most 1 time in 10,000.

No run now finished a task, so the cost per finished task has no upper limit. The runs before finished some.

Broken cases (9). They passed all 3 runs before and none of the 3 runs now:

- `case-001`: only errors or no result now
- `case-002`: only errors or no result now
- `case-003`: only errors or no result now
- `case-004`: only errors or no result now
- `case-005`: only errors or no result now
- `case-006`: only errors or no result now
- `case-007`: only errors or no result now
- `case-008`: only errors or no result now
- `case-009`: only errors or no result now

4 other cases passed less often than before.

| | Result | Before | Now |
|---|---|---|---|
| pass rate | worse | 78.6% | 0.0% |
| cost per finished task | worse | 0.001273 | none |
| human help | not worse | 0.0% | 0.0% |

<details><summary>More: the runs, cases that moved, what this check can see, the commits, and the receipt</summary>

3 runs before and 3 now, with 14 cases each.

Other cases that moved. One case alone can move by chance.

Passed less often:

- `case-010`: 2 of 3 runs before, 0 of 3 now (only errors or no result)
- `case-011`: 2 of 3 runs before, 0 of 3 now (only errors or no result)
- `case-012`: 1 of 3 runs before, 0 of 3 now (only errors or no result)
- `case-013`: 1 of 3 runs before, 0 of 3 now (only errors or no result)

This check would usually notice if 2 of 14 cases that always passed broke, or if 2 of 14 cases that never needed a human now always needed one. A drop of the pass rate of less than 31.0 points can look like noise when it is spread over many cases. With 12 runs a side the limit would be about 13.1 points. A rise of the human intervention rate of less than 21.5 points can look like noise when it is spread over many cases. With 12 runs a side the limit would be about 5.4 points. Five runs a side can see smaller changes than three.

Before (the baseline): release `v1.3.0` at commit b0b0b0b0. Now (the candidate): plan e647459e at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
