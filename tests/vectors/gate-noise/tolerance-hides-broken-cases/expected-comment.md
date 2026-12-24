### TallyLock: no clear change overall, but 3 cases broke, and the check passes

3 of 30 cases passed all 5 runs before and none of the 5 runs now, more than chance explains. The pass rate fell by no more than the tolerance of 0.05 (5.0 points), so this is only a warning. Look at these cases.

The cost per finished task went from 0.001190 to 0.001240 USD, and this check cannot tell that from noise: with nothing changed, a rise this large shows up about 15 times in 100.

Broken cases (3). They passed all 5 runs before and none of the 5 runs now:

- `case-001`
- `case-002`
- `case-003`

2 cases passed none of the 5 runs before and all 5 runs now: `case-004` and `case-005`.

A drop of the pass rate of less than 9.4 points can look like noise when it is spread over many cases. More runs find smaller drops: with 20 runs of each version the limit would be about 4.0 points. A rise of the cost per finished task of less than 0.000170 USD can look like noise. A rise of the human intervention rate of less than 6.0 points can look like noise when it is spread over many cases. More runs find smaller rises: with 20 runs of each version the limit would be about 1.5 points.

| | Result | Before | Now |
|---|---|---|---|
| pass rate | not worse | 84.0% | 80.7% |
| cost per finished task | unclear | 0.001190 | 0.001240 |
| human help | not worse | 0.0% | 0.0% |

<details><summary>More: the runs, what this check can see, the commits, and the receipt</summary>

5 runs before and 5 now, with 30 cases each.

This check would usually notice if 2 cases broke, out of the 22 that passed all 5 runs before, or if 1 case needed a human in all 5 runs now, out of the 30 that needed none in the 5 runs before.

Before (the baseline): release `v1.3.0` at commit b0b0b0b0. Now (the candidate): plan dcf5e445 at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
