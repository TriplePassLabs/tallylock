### TallyLock: worse, so the check fails

The pass rate fell from 92.9% to 85.7%. That is more than noise: with nothing changed, a drop this large shows up at most 4 times in 1,000.

Broken case (1). It passed all 5 runs before and none of the 5 runs now:

- `case-002`

Next: look for the cause in what changed since commit `b0b0b0b0`, or in something outside the code, such as the model itself.

The cost per finished task could not be compared: the cost before is only a lower bound, because some tasks have no recorded cost.

Passed none of the 5 runs before and none of the 5 runs now: `case-001`.

| | Result | Before | Now |
|---|---|---|---|
| pass rate | worse | 92.9% | 85.7% |
| cost per finished task | unknown | at least 0.001000 | at least 0.001083 |
| human help | not worse | 7.1% | 7.1% |

<details><summary>More: the runs, what this check can see, the commits, and the receipt</summary>

5 runs before and 5 now, with 14 cases each.

This check would usually notice if 1 case broke, out of the 13 that passed all 5 runs before, or if 1 case needed a human in all 5 runs now, out of the 13 that needed none in the 5 runs before. A drop of the pass rate of less than 11.5 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 4.0 points. A rise of the human intervention rate of less than 12.9 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 3.3 points.

Before (the baseline): release `v1.3.0` at commit b0b0b0b0. Now (the candidate): plan 463363fb at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
