### TallyLock: worse, so the check fails

The cost per finished task rose from 0.001000 to 0.002000 USD. That is more than noise: with nothing changed, a rise this large shows up about 1 time in 10,000.

Next: look for the cause in what changed since commit `b0b0b0b0`, or in something outside the code, such as the model itself.

No case broke. All 20 cases passed all 4 runs before and all 4 runs now.

| | Result | Before | Now |
|---|---|---|---|
| pass rate | not worse | 100.0% | 100.0% |
| cost per finished task | worse | 0.001000 | 0.002000 |
| human help | not worse | 0.0% | 0.0% |

<details><summary>More: the runs, what this check can see, the commits, and the receipt</summary>

4 runs before and 4 now, with 20 cases each.

This check would usually notice if 2 cases broke, out of the 20 that passed all 4 runs before, or if 2 cases needed a human in all 4 runs now, out of the 20 that needed none in the 4 runs before. A drop of the pass rate of less than 7.5 points can look like noise when it is spread over many cases. With 16 runs of each version the limit would be about 1.9 points. A rise of the cost per finished task of less than 0.000215 USD can look like noise. A rise of the human intervention rate of less than 11.3 points can look like noise when it is spread over many cases. With 16 runs of each version the limit would be about 2.9 points. Five runs of each version can see smaller changes than three.

Before (the baseline): release `v1.3.0` at commit b0b0b0b0. Now (the candidate): plan 3ff0b35a at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
