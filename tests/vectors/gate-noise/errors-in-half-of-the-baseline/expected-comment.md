### TallyLock: better, so the check passes

Warning: 35 of 70 results before are errors and count as failed, so that side may look worse than it was. Record it again before you trust this answer.

This check is too weak to say that the cost per finished task held. That is not a finding that it got worse. The runs differ so much that a rise of 0.002197 USD would look like noise. Record more runs.

The pass rate rose from 50.0% to 92.9%, more than noise explains.

No case broke. 4 of 14 cases passed every run before, and each of them passed at least one run now.

A drop of the pass rate of less than 20.0 points can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 8.6 points. A rise of the cost per finished task of less than 0.002197 USD can look like noise. A rise of the human intervention rate of less than 12.9 points can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 3.3 points.

| | Result | Before | Now | Change |
|---|---|---|---|---|
| pass rate | better | 50.0% | 92.9% | +42.9 points |
| cost per finished task | not enough runs | 0.002000 | 0.001077 | -0.000923 USD |
| human help | not worse | 0.0% | 0.0% | none |

<details><summary>More: the runs, cases that moved, what this check can see, the commits, and the receipt</summary>

5 runs before and 5 now, with 14 cases each.

5 cases had an error or no result in every run before and passed all 5 runs now.

Other cases that moved. One case alone can move by chance.

Passed less often:

- `case-011`: 5 of 5 runs before, 2 of 5 now
- `case-012`: 5 of 5 runs before, 3 of 5 now

Passed more often:

- `case-006`: 3 of 5 runs before, 5 of 5 now
- `case-007`: 3 of 5 runs before, 5 of 5 now
- `case-008`: 3 of 5 runs before, 5 of 5 now
- `case-009`: 3 of 5 runs before, 5 of 5 now
- `case-010`: 3 of 5 runs before, 5 of 5 now

This check would usually notice if 2 of 14 cases that always passed broke, or if 1 of 14 cases that never needed a human now always needed one.

Before (the baseline): release `v1.3.0` at commit b0b0b0b0. Now (the candidate): plan 463363fb at commit c0c0c0c0.

Receipt file: [download it from this run](https://github.com/example/agent/actions/runs/101/artifacts/7) while you are signed in to GitHub, then open it on [the check page](https://triplepasslabs.com/tallylock/verify/). The page uploads nothing.

[The run of this check](https://github.com/example/agent/actions/runs/101) has its log.

</details>
