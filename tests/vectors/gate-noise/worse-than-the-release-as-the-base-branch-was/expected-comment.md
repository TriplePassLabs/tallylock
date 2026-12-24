### TallyLock: no clear change, so the check passes, but still worse than release `v1.0.1`, as `main` already was

The pass rate went from 78.7% to 78.0%, and this check cannot tell that from noise: with nothing changed, a drop this large shows up as often as 50 times in 100.

The cost per finished task went from 0.001271 to 0.001282 USD, and this check cannot tell that from noise: with nothing changed, a rise this large shows up about 29 times in 100.

No case broke against the baseline. 22 of 30 cases passed all 5 runs in the baseline, and each of them passed at least one of the 5 runs now.

`main` was already worse than release `v1.0.1` before this pull request: the pass rate fell from 98.7% to 78.7%. That is more than noise: with nothing changed, a drop this large shows up at most 1 time in 10,000. Now it is 78.0%.

On `main` the cost per finished task rose from 0.001014 to 0.001271 USD. That is more than noise: with nothing changed, a rise this large shows up about 1 time in 10,000. Now it is 0.001282 USD.

Broken cases on `main` (6). They passed all 5 runs in release `v1.0.1` and none of the 5 runs on `main`:

- `case-025`
- `case-026`
- `case-027`
- `case-028`
- `case-029`
- `case-030`

Look for the cause in what changed on `main` since commit `a0a0a0a0`, or in something outside the code, such as the model itself.

A drop of the pass rate of less than 6.0 points can look like noise when it is spread over many cases. More runs find smaller drops: with 20 runs of each version the limit would be about 2.0 points. A rise of the cost per finished task of less than 0.000064 USD can look like noise. A rise of the human intervention rate of less than 6.0 points can look like noise when it is spread over many cases. More runs find smaller rises: with 20 runs of each version the limit would be about 1.5 points.

| | Result | Baseline | Now |
|---|---|---|---|
| pass rate | unclear | 78.7% | 78.0% |
| cost per finished task | unclear | 0.001271 | 0.001282 |
| human help | not worse | 0.0% | 0.0% |

<details><summary>More: the runs, cases that moved, what this check can see, the commits, and the receipt</summary>

5 runs in the baseline and 5 now, with 30 cases each.

Cases that moved. One case alone can move by chance.

Passed less often:

- `case-022`: 5 of 5 runs in the baseline, 4 of 5 now
- `case-023`: 5 of 5 runs in the baseline, 4 of 5 now

Passed more often:

- `case-024`: 4 of 5 runs in the baseline, 5 of 5 now

This check would usually notice if 1 case broke, out of the 22 that passed all 5 runs in the baseline, or if 1 case needed a human in all 5 runs now, out of the 30 that needed none in the 5 runs in the baseline.

The baseline: the receipt recorded by this repository's own run on `main` at b0b0b0b0. Now (the candidate): plan d291afba at commit c0c0c0c0. The older release: `v1.0.1` at commit a0a0a0a0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
