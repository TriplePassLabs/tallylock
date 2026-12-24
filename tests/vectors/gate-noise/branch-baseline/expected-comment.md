### TallyLock: no clear change, so the check passes

Not shown to be worse. The pass rate went from 86.0% to 84.7%, and this check cannot tell that from noise: with nothing changed, a drop this large shows up as often as 42 times in 100.

The cost per finished task went from 0.001163 to 0.001181 USD, and this check cannot tell that from noise: with nothing changed, a rise this large shows up about 36 times in 100.

No case broke. 21 of 30 cases passed all 5 runs before, and each of them passed at least one of the 5 runs now.

A drop of the pass rate of less than 8.7 points can look like noise when it is spread over many cases. More runs find smaller drops: with 20 runs of each version the limit would be about 3.5 points. A rise of the cost per finished task of less than 0.000236 USD can look like noise. A rise of the human intervention rate of less than 6.0 points can look like noise when it is spread over many cases. More runs find smaller rises: with 20 runs of each version the limit would be about 1.5 points.

| | Result | Before | Now |
|---|---|---|---|
| pass rate | unclear | 86.0% | 84.7% |
| cost per finished task | unclear | 0.001163 | 0.001181 |
| human help | not worse | 0.0% | 0.0% |

<details><summary>More: the runs, cases that moved, what this check can see, the commits, and the receipt</summary>

5 runs before and 5 now, with 30 cases each.

Cases that moved. One case alone can move by chance.

Passed less often:

- `case-001`: 5 of 5 runs before, 4 of 5 now
- `case-002`: 5 of 5 runs before, 4 of 5 now

This check would usually notice if 1 case broke, out of the 21 that passed all 5 runs before, or if 1 case needed a human in all 5 runs now, out of the 30 that needed none in the 5 runs before.

Before (the baseline): the receipt recorded by this repository's own run on `main` at b0b0b0b0. Now (the candidate): plan d291afba at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
