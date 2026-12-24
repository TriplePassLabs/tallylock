### TallyLock: not enough runs, so the check fails

This check is too weak to say that the pass rate held. That is not a finding that it got worse. If 1 of 10 cases broke outright, it might not notice, and this project asks it to. Record at least 7 runs of each version to notice that.

This check is too weak to say that the cost per finished task held. That is not a finding that it got worse. The runs differ so much that a rise of 0.001919 USD would look like noise. Record more runs.

A drop of the pass rate of less than 28.0 points can look like noise when it is spread over many cases. More runs find smaller drops: with 20 runs of each version the limit would be about 12.0 points. A rise of the human intervention rate of less than 18.0 points can look like noise when it is spread over many cases. More runs find smaller rises: with 20 runs of each version the limit would be about 4.5 points.

| | Result | Before | Now |
|---|---|---|---|
| pass rate | not enough runs | 50.0% | 50.0% |
| cost per finished task | not enough runs | 0.002000 | 0.002000 |
| human help | not worse | 0.0% | 0.0% |

<details><summary>More: the runs, cases that moved, what this check can see, the commits, and the receipt</summary>

5 runs before and 5 now, with 10 cases each.

Cases that moved. One case alone can move by chance.

Passed less often:

- `case-001`: 3 of 5 runs before, 2 of 5 now
- `case-003`: 3 of 5 runs before, 2 of 5 now
- `case-005`: 3 of 5 runs before, 2 of 5 now
- `case-007`: 3 of 5 runs before, 2 of 5 now
- `case-009`: 3 of 5 runs before, 2 of 5 now

Passed more often:

- `case-002`: 2 of 5 runs before, 3 of 5 now
- `case-004`: 2 of 5 runs before, 3 of 5 now
- `case-006`: 2 of 5 runs before, 3 of 5 now
- `case-008`: 2 of 5 runs before, 3 of 5 now
- `case-010`: 2 of 5 runs before, 3 of 5 now

This check would usually notice if 1 case needed a human in all 5 runs now, out of the 10 that needed none in the 5 runs before.

Before (the baseline): release `v1.3.0` at commit b0b0b0b0. Now (the candidate): plan 0e90f142 at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
