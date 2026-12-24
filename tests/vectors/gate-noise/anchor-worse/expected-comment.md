### TallyLock: worse than the older release, so the check fails

Compared with the older release, the pass rate fell from 90.7% to 67.3%. That is more than noise: with nothing changed, a drop this large shows up at most 1 time in 10,000.

Compared with the older release, the cost per finished task rose from 0.001103 to 0.001485 USD. That is more than noise: with nothing changed, a rise this large shows up about 7 times in 10,000.

Broken cases (4). They passed all 5 runs in the older release and none of the 5 runs now:

- `case-001`
- `case-002`
- `case-003`
- `case-004`

6 other cases passed less often than in the older release.

Next: look for the cause in what changed since commit `a0a0a0a0`, or in something outside the code, such as the model itself.

No case broke against the baseline. 14 of 30 cases passed all 5 runs in the baseline, and each of them passed all 5 runs now.

Passed none of the 5 runs in the baseline and none of the 5 runs now: `case-001`, `case-002`, `case-003` and `case-004`.

| | Result | Baseline | Now |
|---|---|---|---|
| pass rate | not worse | 67.3% | 67.3% |
| cost per finished task | not worse | 0.001485 | 0.001485 |
| human help | not worse | 0.0% | 0.0% |

<details><summary>More: the runs, what this check can see, the commits, and the receipt</summary>

5 runs in the baseline and 5 now, with 30 cases each.

This check would usually notice if 1 case broke, out of the 14 that passed all 5 runs in the baseline, or if 1 case needed a human in all 5 runs now, out of the 30 that needed none in the 5 runs in the baseline. A drop of the pass rate of less than 9.4 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 4.2 points. A rise of the cost per finished task of less than 0.000264 USD can look like noise. A rise of the human intervention rate of less than 6.0 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 1.5 points.

The baseline: release `v1.3.0` at commit a0a0a0a0. Now (the candidate): plan d291afba at commit c0c0c0c0. The older release: plan e8d26778 at commit a0a0a0a0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
