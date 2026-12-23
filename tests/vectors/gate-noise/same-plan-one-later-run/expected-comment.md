### TallyLock: not enough runs, so the check fails

Too few runs to judge: 5 completed runs before and 1 now, and each side needs at least 3. Both sides are one plan, so only its later runs count as now. Record 5 runs a side.

Broken cases (7). They passed all 5 runs before and not the one run now:

- `case-001`
- `case-002`
- `case-003`
- `case-004`
- `case-006`
- `case-008`
- `case-010`

- Warning: The baseline and the candidate are the same plan 137cb9af: the plan is compared with its own longer ledger.

| | Result | Before | Now | Change |
|---|---|---|---|---|
| pass rate | not enough runs | 90.7% | 63.3% | -27.3 points |
| cost per finished task | not enough runs | 0.001103 | 0.001579 | +0.000476 USD |
| human help | not enough runs | 0.0% | 0.0% | none |

<details><summary>More: the runs, cases that moved, the commits, and the receipt</summary>

5 runs before and 1 now, with 30 cases each.

Other cases that moved. One case alone can move by chance.

Passed less often:

- `case-012`: 3 of 5 runs before, 0 of 1 now
- `case-016`: 3 of 5 runs before, 0 of 1 now
- `case-014`: 1 of 5 runs before, 0 of 1 now
- `case-018`: 1 of 5 runs before, 0 of 1 now

Passed more often:

- `case-013`: 4 of 5 runs before, 1 of 1 now
- `case-017`: 4 of 5 runs before, 1 of 1 now

Before (the baseline): release `v1.3.0` at commit c0c0c0c0. Now (the candidate): plan 137cb9af at commit c0c0c0c0.

Receipt file: [download it from this run](https://github.com/example/agent/actions/runs/101/artifacts/7) while you are signed in to GitHub, then open it on [the check page](https://triplepasslabs.com/tallylock/verify/). The page uploads nothing.

[The run of this check](https://github.com/example/agent/actions/runs/101) has its log.

</details>
