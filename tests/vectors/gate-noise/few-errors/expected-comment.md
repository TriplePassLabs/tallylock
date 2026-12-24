### TallyLock: no clear change, so the check passes

Not shown to be worse. The pass rate went from 98.6% to 95.7%, and this check cannot tell that from noise: with nothing changed, a drop this large shows up as often as 32 times in 100.

The cost per finished task went from 0.001014 to 0.001045 USD, and this check cannot tell that from noise: with nothing changed, a rise this large shows up about 13 times in 100.

No case broke. 13 of 14 cases passed all 5 runs before, and each of them passed at least one of the 5 runs now.

A drop of the pass rate of less than 11.5 points can look like noise when it is spread over many cases. More runs find smaller drops: with 20 runs of each version the limit would be about 4.3 points. A rise of the cost per finished task of less than 0.000086 USD can look like noise. A rise of the human intervention rate of less than 12.9 points can look like noise when it is spread over many cases. More runs find smaller rises: with 20 runs of each version the limit would be about 3.3 points.

| | Result | Before | Now |
|---|---|---|---|
| pass rate | unclear | 98.6% | 95.7% |
| cost per finished task | unclear | 0.001014 | 0.001045 |
| human help | not worse | 0.0% | 0.0% |

<details><summary>More: the runs, cases that moved, what this check can see, the commits, and the receipt</summary>

5 runs before and 5 now, with 14 cases each.

1 of 70 results before is an error and counts as failed. 3 of 70 results now are errors and count as failed.

Cases that moved. One case alone can move by chance.

Passed less often:

- `case-002`: 5 of 5 runs before, 4 of 5 now
- `case-003`: 5 of 5 runs before, 4 of 5 now
- `case-004`: 5 of 5 runs before, 4 of 5 now

Passed more often:

- `case-001`: 4 of 5 runs before, 5 of 5 now

This check would usually notice if 1 case broke, out of the 13 that passed all 5 runs before, or if 1 case needed a human in all 5 runs now, out of the 14 that needed none in the 5 runs before.

Before (the baseline): release `v1.3.0` at commit b0b0b0b0. Now (the candidate): plan 463363fb at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
