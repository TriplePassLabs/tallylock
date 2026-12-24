### TallyLock: worse than release `v1.0.1`, so the check fails

Compared with release `v1.0.1`, the pass rate fell from 100.0% to 93.3%. That is more than noise: with nothing changed, a drop this large shows up at most 6 times in 10,000. On `main` the pass rate was 98.0%, which is not shown to be worse than release `v1.0.1`. So this can be a slow decline, in steps too small to see one by one.

No case broke against release `v1.0.1`. All 30 cases passed all 5 runs in release `v1.0.1`, and each of them passed at least one of the 5 runs now.

Cases that passed less often (5). The largest moves come first, and one case alone can also move by chance:

- `case-026`: 5 of 5 runs in release `v1.0.1`, 3 of 5 now
- `case-027`: 5 of 5 runs in release `v1.0.1`, 3 of 5 now
- `case-028`: 5 of 5 runs in release `v1.0.1`, 3 of 5 now
- `case-029`: 5 of 5 runs in release `v1.0.1`, 3 of 5 now
- `case-030`: 5 of 5 runs in release `v1.0.1`, 3 of 5 now

Next: look for the cause in what changed since commit `a0a0a0a0`, or in something outside the code, such as the model itself.

The pass rate went from 98.0% to 93.3%, and this check cannot tell that from noise: with nothing changed, a drop this large shows up as often as 31 times in 1,000.

The cost per finished task went from 0.001020 to 0.001071 USD, and this check cannot tell that from noise: with nothing changed, a rise this large shows up about 28 times in 1,000.

Compared with release `v1.0.1`, the cost per finished task went from 0.001000 to 0.001071 USD, and this check cannot tell that from noise: with nothing changed, a rise this large shows up about 67 times in 10,000.

No case broke against the baseline. 27 of 30 cases passed all 5 runs in the baseline, and each of them passed at least one of the 5 runs now.

| | Result | Baseline | Now |
|---|---|---|---|
| pass rate | unclear | 98.0% | 93.3% |
| cost per finished task | unclear | 0.001020 | 0.001071 |
| human help | not worse | 0.0% | 0.0% |

<details><summary>More: the runs, cases that moved, what this check can see, the commits, and the receipt</summary>

5 runs in the baseline and 5 now, with 30 cases each.

Cases that moved. One case alone can move by chance.

Passed less often:

- `case-029`: 5 of 5 runs in the baseline, 3 of 5 now
- `case-030`: 5 of 5 runs in the baseline, 3 of 5 now
- `case-026`: 4 of 5 runs in the baseline, 3 of 5 now
- `case-027`: 4 of 5 runs in the baseline, 3 of 5 now
- `case-028`: 4 of 5 runs in the baseline, 3 of 5 now

This check would usually notice if 1 case broke, out of the 27 that passed all 5 runs in the baseline, or if 1 case needed a human in all 5 runs now, out of the 30 that needed none in the 5 runs in the baseline. A drop of the pass rate of less than 6.7 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 2.7 points. A rise of the cost per finished task of less than 0.000078 USD can look like noise. A rise of the human intervention rate of less than 6.0 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 1.5 points.

The baseline: the receipt recorded by this repository's own run on `main` at b0b0b0b0. Now (the candidate): plan d291afba at commit c0c0c0c0. The older release: `v1.0.1` at commit a0a0a0a0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
