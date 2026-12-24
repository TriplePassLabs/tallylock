### TallyLock: no clear change, so the check passes

Not shown to be worse. No average got worse.

No case broke. 1 of 10 cases passed all 5 runs before, and it passed all 5 runs now.

9 cases passed none of the 5 runs before and none of the 5 runs now.

Spread over many cases, a drop of the pass rate of any size can look like noise. More runs help: with 20 runs of each version, only one of less than about 3.0 points could. Spread over many cases, a rise of the human intervention rate of any size can look like noise. More runs help: with 20 runs of each version, only one of less than about 4.5 points could.

| | Result | Before | Now |
|---|---|---|---|
| pass rate | not worse | 10.0% | 10.0% |
| cost per finished task | not worse | 0.010000 | 0.010000 |
| human help | not worse | 90.0% | 90.0% |

<details><summary>More: the runs, cases that passed none of the runs, what this check can see, the commits, and the receipt</summary>

5 runs before and 5 now, with 10 cases each.

5 runs now gave the same results as a run before, case by case. That is normal when most cases give the same answer every time. If it surprises you, check that the new version really ran and wrote a new results file.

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

This check would usually notice if 1 case broke, the only one that passed all 5 runs before, or if 1 case needed a human in all 5 runs now, the only one that needed none in the 5 runs before.

Before (the baseline): release `v1.3.0` at commit b0b0b0b0. Now (the candidate): plan 0e90f142 at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
