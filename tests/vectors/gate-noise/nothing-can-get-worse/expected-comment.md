### TallyLock: no clear change, so the check passes

The cost per finished task could not be compared: none of the 5 runs before finished a task.

10 cases passed none of the 5 runs before and none of the 5 runs now.

| | Result | Before | Now |
|---|---|---|---|
| pass rate | not worse | 0.0% | 0.0% |
| cost per finished task | unknown | none | none |
| human help | not worse | 100.0% | 100.0% |

<details><summary>More: the runs, cases that passed none of the runs, the commits, and the receipt</summary>

5 runs before and 5 now, with 10 cases each.

5 runs now gave the same results as a run before, case by case. That is normal when most cases give the same answer every time. If it surprises you, check that the new version really ran and wrote a new results file.

Cases that passed none of the runs, before or now (10):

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

Before (the baseline): release `v1.3.0` at commit b0b0b0b0. Now (the candidate): plan 0e90f142 at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
