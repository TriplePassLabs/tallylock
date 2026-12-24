### TallyLock: no clear change, so the check passes

This check is too weak to say that the cost per finished task held. That is not a finding that it got worse. The runs differ so much that a rise of 0.000407 USD would look like noise. Record more runs.

No case broke. 28 of 40 cases passed all 5 runs before, and each of them passed at least one of the 5 runs now.

A drop of the pass rate of less than 6.5 points can look like noise when it is spread over many cases. More runs find smaller drops: with 20 runs of each version the limit would be about 2.9 points. A rise of the human intervention rate of less than 6.5 points can look like noise when it is spread over many cases. More runs find smaller rises: with 20 runs of each version the limit would be about 2.4 points.

| | Result | Before | Now |
|---|---|---|---|
| pass rate | not worse | 94.0% | 94.0% |
| cost per finished task | not enough runs | 0.001064 | 0.001064 |
| human help | not worse | 3.0% | 2.0% |

<details><summary>More: the runs, cases that moved, what this check can see, the commits, and the receipt</summary>

5 runs before and 5 now, with 40 cases each.

Cases that moved. One case alone can move by chance.

Passed less often:

- `case-001`: 5 of 5 runs before, 4 of 5 now
- `case-003`: 5 of 5 runs before, 4 of 5 now
- `case-005`: 5 of 5 runs before, 4 of 5 now
- `case-007`: 5 of 5 runs before, 4 of 5 now
- `case-009`: 5 of 5 runs before, 4 of 5 now
- `case-011`: 5 of 5 runs before, 4 of 5 now
- `case-013`: 5 of 5 runs before, 4 of 5 now
- `case-015`: 5 of 5 runs before, 4 of 5 now
- `case-017`: 5 of 5 runs before, 4 of 5 now
- `case-019`: 5 of 5 runs before, 4 of 5 now
- and 2 more

Passed more often:

- `case-002`: 4 of 5 runs before, 5 of 5 now
- `case-004`: 4 of 5 runs before, 5 of 5 now
- `case-006`: 4 of 5 runs before, 5 of 5 now
- `case-008`: 4 of 5 runs before, 5 of 5 now
- `case-010`: 4 of 5 runs before, 5 of 5 now
- `case-012`: 4 of 5 runs before, 5 of 5 now
- `case-014`: 4 of 5 runs before, 5 of 5 now
- `case-016`: 4 of 5 runs before, 5 of 5 now
- `case-018`: 4 of 5 runs before, 5 of 5 now
- `case-020`: 4 of 5 runs before, 5 of 5 now
- and 2 more

Needed a human more often:

- `case-032`: 0 of 5 runs before, 2 of 5 now

Needed a human less often:

- `case-030`: 3 of 5 runs before, 1 of 5 now
- `case-031`: 3 of 5 runs before, 1 of 5 now

This check would usually notice if 1 case broke, out of the 28 that passed all 5 runs before, or if 1 case needed a human in all 5 runs now, out of the 38 that needed none in the 5 runs before.

Before (the baseline): release `v1.3.0` at commit b0b0b0b0. Now (the candidate): plan 90c1f293 at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
