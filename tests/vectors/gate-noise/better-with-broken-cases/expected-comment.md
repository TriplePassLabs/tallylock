### TallyLock: better overall, but 3 cases broke, and the check passes

3 of 30 cases passed all 5 runs before and none of the 5 runs now, more than chance explains. The pass rate did not fall, because other cases improved, so this is only a warning. Look at these cases.

The pass rate rose from 66.7% to 90.0%, more than noise explains.

The cost per finished task fell from 0.001500 to 0.001111 USD, more than noise explains.

Broken cases (3). They passed all 5 runs before and none of the 5 runs now:

- `case-001`
- `case-002`
- `case-003`

10 cases passed none of the 5 runs before and all 5 runs now.

A drop of the pass rate of less than 10.7 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 4.5 points. A rise of the human intervention rate of less than 6.0 points can look like noise when it is spread over many cases. With 20 runs of each version the limit would be about 1.5 points.

| | Result | Before | Now |
|---|---|---|---|
| pass rate | better | 66.7% | 90.0% |
| cost per finished task | better | 0.001500 | 0.001111 |
| human help | not worse | 0.0% | 0.0% |

<details><summary>More: the runs, cases that moved, what this check can see, the commits, and the receipt</summary>

5 runs before and 5 now, with 30 cases each.

Cases that passed none of the 5 runs before and all 5 runs now (10):

- `case-004`
- `case-005`
- `case-006`
- `case-007`
- `case-008`
- `case-009`
- `case-010`
- `case-011`
- `case-012`
- `case-013`

This check would usually notice if 2 cases broke, out of the 20 that passed all 5 runs before, or if 1 case needed a human in all 5 runs now, out of the 30 that needed none in the 5 runs before.

Before (the baseline): release `v1.3.0` at commit b0b0b0b0. Now (the candidate): plan d291afba at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
