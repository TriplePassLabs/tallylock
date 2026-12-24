### TallyLock: no clear change, so the check passes

Warning: 14 of 70 results in the older release are errors and count as failed, so that side may look worse than it was.

No average got worse.

No case broke against the baseline. All 14 cases passed all 5 runs in the baseline and all 5 runs now.

A drop of the pass rate of less than 8.6 points can look like noise when it is spread over many cases. More runs find smaller drops: with 20 runs of each version the limit would be about 2.2 points. A rise of the human intervention rate of less than 12.9 points can look like noise when it is spread over many cases. More runs find smaller rises: with 20 runs of each version the limit would be about 3.3 points.

- Warning: Compared with the older release: This check is too weak to say that the cost per finished task held. That is not a finding that it got worse. The runs differ so much that a rise of 0.001128 USD would look like noise. Record more runs.

| | Result | Baseline | Now |
|---|---|---|---|
| pass rate | not worse | 100.0% | 100.0% |
| cost per finished task | not worse | 0.001000 | 0.001000 |
| human help | not worse | 0.0% | 0.0% |

<details><summary>More: the runs, what this check can see, the commits, and the receipt</summary>

5 runs in the baseline and 5 now, with 14 cases each.

5 runs now gave the same results as a run in the baseline, case by case. That is normal when most cases give the same answer every time. If it surprises you, check that the new version really ran and wrote a new results file.

This check would usually notice if 1 case broke, out of the 14 that passed all 5 runs in the baseline, or if 1 case needed a human in all 5 runs now, out of the 14 that needed none in the 5 runs in the baseline.

The baseline: release `v1.3.0` at commit b0b0b0b0. Now (the candidate): plan 463363fb at commit c0c0c0c0. The older release: plan 06a61824 at commit a0a0a0a0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
