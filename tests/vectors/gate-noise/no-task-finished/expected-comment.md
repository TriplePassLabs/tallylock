### TallyLock: worse, so the check fails

The pass rate fell from 100.0% to 0.0%. That is more than noise: with nothing changed, a drop this large shows up at most 1 time in 10,000.

None of the 5 runs now finished a task, so the cost per finished task has no upper limit. The runs before finished some.

Broken cases (16). They passed all 5 runs before and none of the 5 runs now:

- `case-001`
- `case-002`
- `case-003`
- `case-004`
- `case-005`
- `case-006`
- `case-007`
- `case-008`
- `case-009`
- `case-010`
- and 6 more

Next: look for the cause in what changed since commit `b0b0b0b0`, or in something outside the code, such as the model itself.

| | Result | Before | Now |
|---|---|---|---|
| pass rate | worse | 100.0% | 0.0% |
| cost per finished task | worse | 0.001000 | none |
| human help | not worse | 0.0% | 0.0% |

<details><summary>More: the runs, what this check can see, the commits, and the receipt</summary>

5 runs before and 5 now, with 16 cases each.

This check would usually notice if 1 case broke, out of the 16 that passed all 5 runs before, or if 1 case needed a human in all 5 runs now, out of the 16 that needed none in the 5 runs before. A drop of the pass rate of less than 21.3 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 9.4 points. A rise of the human intervention rate of less than 11.3 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 2.9 points.

Before (the baseline): release `v1.3.0` at commit b0b0b0b0. Now (the candidate): plan 3602af60 at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
