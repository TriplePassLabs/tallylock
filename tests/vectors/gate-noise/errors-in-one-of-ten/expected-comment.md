### TallyLock: no clear change, so the check passes

Warning: 5 of 50 results before are errors and count as failed, so that side may look worse than it was. Record it again before you trust this answer.

This check is too weak to say that the cost per finished task held. That is not a finding that it got worse. The runs differ so much that a rise of 0.000892 USD would look like noise. Record more runs.

No case broke. 5 of 10 cases passed all 5 runs before, and each of them passed at least one of the 5 runs now.

A drop of the pass rate of less than 20.0 points can look like noise when it is spread over many cases. More runs find smaller drops: with 20 runs of each version the limit would be about 7.5 points. A rise of the human intervention rate of less than 18.0 points can look like noise when it is spread over many cases. More runs find smaller rises: with 20 runs of each version the limit would be about 4.5 points.

| | Result | Before | Now |
|---|---|---|---|
| pass rate | not worse | 90.0% | 92.0% |
| cost per finished task | not enough runs | 0.001111 | 0.001087 |
| human help | not worse | 0.0% | 0.0% |

<details><summary>More: the runs, cases that moved, what this check can see, the commits, and the receipt</summary>

5 runs before and 5 now, with 10 cases each.

4 of 50 results now are errors and count as failed.

Cases that moved. One case alone can move by chance.

Passed less often:

- `case-006`: 5 of 5 runs before, 4 of 5 now
- `case-007`: 5 of 5 runs before, 4 of 5 now
- `case-008`: 5 of 5 runs before, 4 of 5 now
- `case-009`: 5 of 5 runs before, 4 of 5 now

Passed more often:

- `case-001`: 4 of 5 runs before, 5 of 5 now
- `case-002`: 4 of 5 runs before, 5 of 5 now
- `case-003`: 4 of 5 runs before, 5 of 5 now
- `case-004`: 4 of 5 runs before, 5 of 5 now
- `case-005`: 4 of 5 runs before, 5 of 5 now

This check would usually notice if 1 case broke, out of the 5 that passed all 5 runs before, or if 1 case needed a human in all 5 runs now, out of the 10 that needed none in the 5 runs before.

Before (the baseline): release `v1.3.0` at commit b0b0b0b0. Now (the candidate): plan 0e90f142 at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
