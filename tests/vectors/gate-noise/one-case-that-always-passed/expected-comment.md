### TallyLock: no clear change, so the check passes

Not shown to be worse. The pass rate went from 54.3% to 52.9%, and this check cannot tell that from noise: with nothing changed, a drop this large shows up as often as 50 times in 100.

The cost per finished task went from 0.001842 to 0.001892 USD, and this check cannot tell that from noise: with nothing changed, a rise this large shows up about 29 times in 100.

No case broke. 1 of 14 cases passed all 5 runs before, and it passed all 5 runs now.

A drop of the pass rate of less than 22.9 points can look like noise when it is spread over many cases. More runs find smaller drops: with 20 runs of each version the limit would be about 9.7 points. A rise of the cost per finished task of less than 0.000291 USD can look like noise. A rise of the human intervention rate of less than 12.9 points can look like noise when it is spread over many cases. More runs find smaller rises: with 20 runs of each version the limit would be about 3.3 points. This check might not notice if 1 case broke, the only one that passed all 5 runs before.

| | Result | Before | Now |
|---|---|---|---|
| pass rate | unclear | 54.3% | 52.9% |
| cost per finished task | unclear | 0.001842 | 0.001892 |
| human help | not worse | 0.0% | 0.0% |

<details><summary>More: the runs, cases that moved, what this check can see, the commits, and the receipt</summary>

5 runs before and 5 now, with 14 cases each.

5 runs now gave the same results as a run before, case by case. That is normal when most cases give the same answer every time. If it surprises you, check that the new version really ran and wrote a new results file.

Cases that moved. One case alone can move by chance.

Passed less often:

- `case-002`: 3 of 5 runs before, 2 of 5 now
- `case-004`: 3 of 5 runs before, 2 of 5 now
- `case-006`: 3 of 5 runs before, 2 of 5 now
- `case-008`: 3 of 5 runs before, 2 of 5 now
- `case-010`: 3 of 5 runs before, 2 of 5 now
- `case-012`: 3 of 5 runs before, 2 of 5 now
- `case-014`: 3 of 5 runs before, 2 of 5 now

Passed more often:

- `case-003`: 2 of 5 runs before, 3 of 5 now
- `case-005`: 2 of 5 runs before, 3 of 5 now
- `case-007`: 2 of 5 runs before, 3 of 5 now
- `case-009`: 2 of 5 runs before, 3 of 5 now
- `case-011`: 2 of 5 runs before, 3 of 5 now
- `case-013`: 2 of 5 runs before, 3 of 5 now

This check would usually notice if 1 case needed a human in all 5 runs now, out of the 14 that needed none in the 5 runs before.

Before (the baseline): release `v1.3.0` at commit b0b0b0b0. Now (the candidate): plan 463363fb at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
