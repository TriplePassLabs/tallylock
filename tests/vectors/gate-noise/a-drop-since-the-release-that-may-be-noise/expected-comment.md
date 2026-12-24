### TallyLock: no clear change, so the check passes

Not shown to be worse. Compared with release `v1.0.1`, the pass rate went from 100.0% to 98.7%, and this check cannot tell that from noise: with nothing changed, a drop this large shows up as often as 25 times in 100.

Compared with release `v1.0.1`, the cost per finished task went from 0.001000 to 0.001014 USD, and this check cannot tell that from noise: with nothing changed, a rise this large shows up about 19 times in 100.

Compared with the baseline, no average got worse.

No case broke against the baseline. 28 of 30 cases passed all 5 runs in the baseline, and each of them passed all 5 runs now.

A drop of the pass rate of less than 5.4 points can look like noise when it is spread over many cases. More runs find smaller drops: with 20 runs of each version the limit would be about 1.9 points. A rise of the cost per finished task of less than 0.000068 USD can look like noise. A rise of the human intervention rate of less than 6.0 points can look like noise when it is spread over many cases. More runs find smaller rises: with 20 runs of each version the limit would be about 1.5 points.

| | Result | Baseline | Now |
|---|---|---|---|
| pass rate | not worse | 98.7% | 98.7% |
| cost per finished task | not worse | 0.001014 | 0.001014 |
| human help | not worse | 0.0% | 0.0% |

<details><summary>More: the runs, what this check can see, the commits, and the receipt</summary>

5 runs in the baseline and 5 now, with 30 cases each.

5 runs now gave the same results as a run in the baseline, case by case. That is normal when most cases give the same answer every time. If it surprises you, check that the new version really ran and wrote a new results file.

This check would usually notice if 1 case broke, out of the 28 that passed all 5 runs in the baseline, or if 1 case needed a human in all 5 runs now, out of the 30 that needed none in the 5 runs in the baseline.

The baseline: the receipt recorded by this repository's own run on `main` at b0b0b0b0. Now (the candidate): plan d291afba at commit c0c0c0c0. The older release: `v1.0.1` at commit a0a0a0a0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
