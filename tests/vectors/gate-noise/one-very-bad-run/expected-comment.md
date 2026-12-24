### TallyLock: worse, so the check fails

The pass rate fell from 100.0% to 80.2%. That is more than noise: with nothing changed, a drop this large shows up at most 1 time in 10,000.

No case broke. All 100 cases passed all 5 runs before, and each of them passed at least one of the 5 runs now.

Cases that passed less often (70). The largest moves come first, and one case alone can also move by chance:

- `case-002`: 5 of 5 runs before, 2 of 5 now
- `case-006`: 5 of 5 runs before, 2 of 5 now
- `case-008`: 5 of 5 runs before, 2 of 5 now
- `case-012`: 5 of 5 runs before, 2 of 5 now
- `case-013`: 5 of 5 runs before, 2 of 5 now
- and 65 more

Next: look for the cause in what changed since commit `b0b0b0b0`, or in something outside the code, such as the model itself.

This check is too weak to say that the cost per finished task held. That is not a finding that it got worse. The runs differ so much that a rise of 0.001411 USD would look like noise. Record more runs, or pass --allow-unknown cost when the cost is not something to block on.

| | Result | Before | Now |
|---|---|---|---|
| pass rate | worse | 100.0% | 80.2% |
| cost per finished task | not enough runs | 0.001000 | 0.001247 |
| human help | not worse | 0.0% | 0.0% |

<details><summary>More: the runs, what this check can see, the commits, and the receipt</summary>

5 runs before and 5 now, with 100 cases each.

This check would usually notice if 1 case broke, out of the 100 that passed all 5 runs before, or if 1 case needed a human in all 5 runs now, out of the 100 that needed none in the 5 runs before. A drop of the pass rate of less than 4.4 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 2.1 points. A rise of the human intervention rate of less than 1.8 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 0.5 points.

Before (the baseline): release `v1.3.0` at commit b0b0b0b0. Now (the candidate): plan 14a27673 at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
