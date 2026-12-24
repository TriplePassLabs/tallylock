### TallyLock: worse, so the check fails

Warning: 15 of 70 results now are errors: the eval got no answer or no score there. They count as failed. Check the key, the service and its limits before you look at the cases.

Warning: The dataset file that the runs recorded is not the same on both sides. The lock fixes which cases count, not what stands in that file, so an easier question or check there can look like a better version. Look at that change first.

Warning: The thresholds of the DeepEval metrics are not the same on both sides: `Correctness [GEval]` 0.7 before, 0.5 now (14 cases). An easier metric can look like a better version, and a harder one like a worse version. Look at that change first. Is that change meant? To see what it does to the numbers, undo it and run the check again.

The pass rate fell from 100.0% to 78.6%. That is more than noise: with nothing changed, a drop this large shows up at most 1 time in 10,000.

The cost per finished task rose from 0.001000 to 0.001273 USD. Every run on each side gave the same value, so noise does not explain the rise.

Broken cases (3). They passed all 5 runs before and none of the 5 runs now:

- `case-012`: only errors or no result now
- `case-013`: only errors or no result now
- `case-014`: only errors or no result now

| | Result | Before | Now |
|---|---|---|---|
| pass rate | worse | 100.0% | 78.6% |
| cost per finished task | worse | 0.001000 | 0.001273 |
| human help | not worse | 0.0% | 0.0% |

<details><summary>More: the runs, what this check can see, the commits, and the receipt</summary>

5 runs before and 5 now, with 14 cases each.

This check would usually notice if 1 case broke, out of the 14 that passed all 5 runs before, or if 1 case needed a human in all 5 runs now, out of the 14 that needed none in the 5 runs before. A drop of the pass rate of less than 14.3 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 5.4 points. A rise of the human intervention rate of less than 12.9 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 3.3 points.

Before (the baseline): the receipt recorded by this repository's own run on `main` at b0b0b0b0. Now (the candidate): plan 92e1b2bd at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
