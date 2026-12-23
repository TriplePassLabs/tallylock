### TallyLock: worse, so the check fails

The pass rate fell from 100.0% to 66.8%. That is more than noise: with nothing changed, a drop this large shows up at most 1 time in 10,000.

This check is too weak to say that the cost per finished task held. That is not a finding that it got worse. The runs differ so much that a rise of 0.003034 USD would look like noise. Record more runs, or pass --allow-unknown cost when the cost is not something to block on.

No case broke. All 100 cases passed every run before, and each of them passed at least one run now.

Cases that passed less often (92). The largest moves come first, and one case alone can also move by chance:

- `case-008`: 5 of 5 runs before, 1 of 5 now
- `case-002`: 5 of 5 runs before, 2 of 5 now
- `case-004`: 5 of 5 runs before, 2 of 5 now
- `case-010`: 5 of 5 runs before, 2 of 5 now
- `case-012`: 5 of 5 runs before, 2 of 5 now
- and 87 more

Next: look for the cause in what changed since commit b0b0b0b0, or in something outside the code, such as the model itself.

| | Result | Before | Now | Change |
|---|---|---|---|---|
| pass rate | worse | 100.0% | 66.8% | -33.2 points |
| cost per finished task | not enough runs | 0.001000 | 0.001497 | +0.000497 USD |
| human help | not worse | 0.0% | 0.0% | none |

<details><summary>More: the runs, what this check can see, the commits, and the receipt</summary>

5 runs before and 5 now, with 100 cases each.

This check would usually notice if 1 of 100 cases that always passed broke, or if 1 of 100 cases that never needed a human now always needed one. A drop of the pass rate of less than 5.4 points can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 2.6 points. A rise of the cost per finished task of less than 0.003034 USD can look like noise. A rise of the human intervention rate of less than 1.8 points can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.5 points.

Before (the baseline): release `v1.3.0` at commit b0b0b0b0. Now (the candidate): plan 14a27673 at commit c0c0c0c0.

Receipt file: [download it from this run](https://github.com/example/agent/actions/runs/101/artifacts/7) while you are signed in to GitHub, then open it on [the check page](https://triplepasslabs.com/tallylock/verify/). The page uploads nothing.

[The run of this check](https://github.com/example/agent/actions/runs/101) has its log.

</details>
