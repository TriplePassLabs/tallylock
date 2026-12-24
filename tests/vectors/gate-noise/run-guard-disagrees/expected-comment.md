### TallyLock: not enough runs, so the check fails

This check is too weak to say that the cost per finished task held. That is not a finding that it got worse. The runs differ so much that a rise of 0.000921 USD would look like noise. Record more runs, or pass --allow-unknown cost when the cost is not something to block on.

The pass rate fell from 100.0% to 90.0%. The drop is more than case noise explains, but only some of the runs show it.

The runs disagree with each other about the pass rate, even when the worst runs now are left out. Something such as an outage may have hit some of them. Run it again.

A drop of the pass rate of less than 6.5 points can look like noise when it is spread over many cases. More runs find smaller drops: with 20 runs of each version the limit would be about 2.7 points. A rise of the human intervention rate of less than 4.5 points can look like noise when it is spread over many cases. More runs find smaller rises: with 20 runs of each version the limit would be about 1.2 points.

| | Result | Before | Now |
|---|---|---|---|
| pass rate | unclear | 100.0% | 90.0% |
| cost per finished task | not enough runs | 0.001000 | 0.001111 |
| human help | not worse | 0.0% | 0.0% |

<details><summary>More: the runs, cases that moved, what this check can see, the commits, and the receipt</summary>

5 runs before and 5 now, with 40 cases each.

Cases that moved. One case alone can move by chance.

Passed less often:

- `case-001`: 5 of 5 runs before, 4 of 5 now
- `case-002`: 5 of 5 runs before, 4 of 5 now
- `case-003`: 5 of 5 runs before, 4 of 5 now
- `case-004`: 5 of 5 runs before, 4 of 5 now
- `case-005`: 5 of 5 runs before, 4 of 5 now
- `case-006`: 5 of 5 runs before, 4 of 5 now
- `case-007`: 5 of 5 runs before, 4 of 5 now
- `case-008`: 5 of 5 runs before, 4 of 5 now
- `case-009`: 5 of 5 runs before, 4 of 5 now
- `case-010`: 5 of 5 runs before, 4 of 5 now
- and 10 more

This check would usually notice if 1 case broke, out of the 40 that passed all 5 runs before, or if 1 case needed a human in all 5 runs now, out of the 40 that needed none in the 5 runs before.

Before (the baseline): release `v1.3.0` at commit b0b0b0b0. Now (the candidate): plan 90c1f293 at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
