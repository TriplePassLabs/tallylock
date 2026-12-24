### TallyLock: no clear change, so the check passes

Not shown to be worse. The pass rate went from 50.7% to 49.4%, and this check cannot tell that from noise: with nothing changed, a drop this large shows up more than 25 times in 1,000.

The cost per finished task went from 0.001973 to 0.002022 USD, and this check cannot tell that from noise: with nothing changed, a rise this large shows up about 15 times in 100.

No case broke. 66 of 470 cases passed all 5 runs before, and each of them passed at least one of the 5 runs now.

17 cases passed none of the 5 runs before and none of the 5 runs now.

A drop of the pass rate of less than 2.7 points can look like noise when it is spread over many cases. More runs find smaller drops: with 20 runs of each version the limit would be about 1.3 points. A rise of the cost per finished task of less than 0.000202 USD can look like noise. A rise of the human intervention rate of less than 0.4 points can look like noise when it is spread over many cases. More runs find smaller rises: with 20 runs of each version the limit would be about 0.1 points.

| | Result | Before | Now |
|---|---|---|---|
| pass rate | unclear | 50.7% | 49.4% |
| cost per finished task | unclear | 0.001973 | 0.002022 |
| human help | not worse | 0.0% | 0.0% |

<details><summary>More: the runs, cases that moved, cases that passed none of the runs, what this check can see, the commits, and the receipt</summary>

5 runs before and 5 now, with 470 cases each.

Cases that moved. One case alone can move by chance.

Passed less often:

- `case-402`: 5 of 5 runs before, 1 of 5 now
- `case-026`: 5 of 5 runs before, 2 of 5 now
- `case-029`: 4 of 5 runs before, 1 of 5 now
- `case-032`: 5 of 5 runs before, 2 of 5 now
- `case-074`: 3 of 5 runs before, 0 of 5 now
- `case-113`: 4 of 5 runs before, 1 of 5 now
- `case-304`: 3 of 5 runs before, 0 of 5 now
- `case-316`: 4 of 5 runs before, 1 of 5 now
- `case-322`: 5 of 5 runs before, 2 of 5 now
- `case-329`: 4 of 5 runs before, 1 of 5 now
- and 153 more

Passed more often:

- `case-299`: 0 of 5 runs before, 4 of 5 now
- `case-015`: 0 of 5 runs before, 3 of 5 now
- `case-066`: 2 of 5 runs before, 5 of 5 now
- `case-108`: 1 of 5 runs before, 4 of 5 now
- `case-347`: 2 of 5 runs before, 5 of 5 now
- `case-385`: 0 of 5 runs before, 3 of 5 now
- `case-465`: 1 of 5 runs before, 4 of 5 now
- `case-022`: 0 of 5 runs before, 2 of 5 now
- `case-027`: 0 of 5 runs before, 2 of 5 now
- `case-040`: 0 of 5 runs before, 2 of 5 now
- and 139 more

Cases that passed none of the runs, before or now (17):

- `case-007`
- `case-008`
- `case-031`
- `case-043`
- `case-070`
- `case-142`
- `case-154`
- `case-190`
- `case-256`
- `case-307`
- and 7 more

This check would usually notice if 3 cases broke, out of the 66 that passed all 5 runs before, or if 1 case needed a human in all 5 runs now, out of the 470 that needed none in the 5 runs before.

Before (the baseline): release `v1.3.0` at commit b0b0b0b0. Now (the candidate): plan 6d7d9511 at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
