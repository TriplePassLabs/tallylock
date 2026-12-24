### TallyLock: better, so the check passes

Warning: 35 of 70 results before are errors and count as failed, so that side may look worse than it was. Record it again before you trust this answer.

This check is too weak to say that the cost per finished task held. That is not a finding that it got worse. The runs differ so much that a rise of 0.002197 USD would look like noise. Record more runs.

The pass rate rose from 50.0% to 92.9%, more than noise explains.

No case broke. 4 of 14 cases passed all 5 runs before, and each of them passed at least one of the 5 runs now.

5 cases passed none of the 5 runs before and all 5 runs now: `case-001`, `case-002`, `case-003`, `case-004` and `case-005`. They had only errors or no result before.

A drop of the pass rate of less than 20.0 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 8.6 points. A rise of the human intervention rate of less than 12.9 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 3.3 points.

| | Result | Before | Now |
|---|---|---|---|
| pass rate | better | 50.0% | 92.9% |
| cost per finished task | not enough runs | 0.002000 | 0.001077 |
| human help | not worse | 0.0% | 0.0% |

<details><summary>More: the runs, cases that moved, what this check can see, the commits, and the receipt</summary>

5 runs before and 5 now, with 14 cases each.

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

This check would usually notice if 2 cases broke, out of the 4 that passed all 5 runs before, or if 1 case needed a human in all 5 runs now, out of the 14 that needed none in the 5 runs before.

Before (the baseline): release `v1.3.0` at commit b0b0b0b0. Now (the candidate): plan 463363fb at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
