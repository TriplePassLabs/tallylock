### TallyLock: worse, so the check fails

The cost per finished task rose from 0.001000 to 0.001026 USD. Every run on each side gave the same value, so noise does not explain the rise.

Next: look for the cause in what changed since commit `b0b0b0b0`, or in something outside the code, such as the model itself.

1 of 40 cases passed all 5 runs before and none of the 5 runs now, more than chance explains. The pass rate fell by no more than the tolerance of 0.05 (5.0 points), so this is only a warning. Look at this case.

The pass rate fell from 100.0% to 97.5%. This is a real drop, more than chance explains, but inside the tolerance of 0.05 (5.0 points).

Broken case (1). It passed all 5 runs before and none of the 5 runs now:

- `case-001`

| | Result | Before | Now |
|---|---|---|---|
| pass rate | not worse | 100.0% | 97.5% |
| cost per finished task | worse | 0.001000 | 0.001026 |
| human help | not worse | 0.0% | 0.0% |

<details><summary>More: the runs, what this check can see, the commits, and the receipt</summary>

5 runs before and 5 now, with 40 cases each.

This check would usually notice if 1 case broke, out of the 40 that passed all 5 runs before, or if 1 case needed a human in all 5 runs now, out of the 40 that needed none in the 5 runs before. A drop of the pass rate of less than 4.0 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 1.4 points. A rise of the human intervention rate of less than 4.5 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 1.2 points.

Before (the baseline): release `v1.3.0` at commit b0b0b0b0. Now (the candidate): plan 1d91d337 at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
