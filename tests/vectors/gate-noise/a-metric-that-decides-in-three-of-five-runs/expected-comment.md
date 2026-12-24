### TallyLock: better, so the check passes

Warning: The DeepEval metrics of the cases are not the same on both sides: `Correctness [GEval]` decided in 150 of 150 results before, in 118 of 150 now (30 cases). An easier metric can look like a better version, and a harder one like a worse version. Look at that change first. Is that change meant? To see what it does to the numbers, undo it and run the check again.

The pass rate rose from 77.3% to 90.7%, more than noise explains.

The cost per finished task fell from 0.001293 to 0.001103 USD, more than noise explains.

No case broke. 20 of 30 cases passed all 5 runs before, and each of them passed all 5 runs now.

4 cases passed none of the 5 runs before and all 5 runs now: `case-001`, `case-002`, `case-003` and `case-004`.

A drop of the pass rate of less than 8.7 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 3.9 points. A rise of the cost per finished task of less than 0.000146 USD can look like noise. A rise of the human intervention rate of less than 6.0 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 1.5 points.

| | Result | Before | Now |
|---|---|---|---|
| pass rate | better | 77.3% | 90.7% |
| cost per finished task | better | 0.001293 | 0.001103 |
| human help | not worse | 0.0% | 0.0% |

<details><summary>More: the runs, what this check can see, the commits, and the receipt</summary>

5 runs before and 5 now, with 30 cases each.

This check would usually notice if 2 cases broke, out of the 20 that passed all 5 runs before, or if 1 case needed a human in all 5 runs now, out of the 30 that needed none in the 5 runs before.

Before (the baseline): the receipt recorded by this repository's own run on `main` at b0b0b0b0. Now (the candidate): plan 0e67c68c at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
