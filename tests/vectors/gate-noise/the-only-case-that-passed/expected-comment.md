### TallyLock: worse, so the check fails

The pass rate fell from 8.0% to 0.0%. That is more than noise: with nothing changed, a drop this large shows up at most 24 times in 1,000.

None of the 5 runs now finished a task, so the cost per finished task has no upper limit. The runs before finished some.

Case that passed less often (1). One case alone can also move by chance:

- `case-001`: 4 of 5 runs before, 0 of 5 now

Next: look for the cause in what changed since commit `b0b0b0b0`, or in something outside the code, such as the model itself.

9 cases passed none of the 5 runs before and none of the 5 runs now.

| | Result | Before | Now |
|---|---|---|---|
| pass rate | worse | 8.0% | 0.0% |
| cost per finished task | worse | 0.012500 | none |
| human help | not worse | 0.0% | 0.0% |

<details><summary>More: the runs, cases that passed none of the runs, what this check can see, the commits, and the receipt</summary>

5 runs before and 5 now, with 10 cases each.

Cases that passed none of the runs, before or now (9):

- `case-002`
- `case-003`
- `case-004`
- `case-005`
- `case-006`
- `case-007`
- `case-008`
- `case-009`
- `case-010`

This check would usually notice if 1 case needed a human in all 5 runs now, out of the 10 that needed none in the 5 runs before. A rise of the human intervention rate of less than 18.0 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 4.5 points.

Before (the baseline): release `v1.3.0` at commit b0b0b0b0. Now (the candidate): plan 0e90f142 at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
