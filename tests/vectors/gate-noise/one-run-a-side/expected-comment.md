### TallyLock: not enough runs, so the check fails

Too few runs to judge: 1 completed run before and 1 now, and each side needs at least 3. Record 5 runs a side.

Possibly broken cases (3). They passed the one run before and not the one run now, which chance can do with this many runs:

- `case-001`
- `case-002`
- `case-003`

| | Result | Before | Now | Change |
|---|---|---|---|---|
| pass rate | not enough runs | 95.0% | 85.0% | -10.0 points |
| cost per finished task | not enough runs | 0.001053 | 0.001176 | +0.000124 USD |
| human help | not enough runs | 0.0% | 0.0% | none |

<details><summary>More: the runs, cases that moved, the commits, and the receipt</summary>

1 run before and 1 now, with 20 cases each.

1 case failed the one run before and passed the one run now.

Before (the baseline): release `v1.3.0` at commit b0b0b0b0. Now (the candidate): plan fac8f9e6 at commit c0c0c0c0.

Receipt file: [download it from this run](https://github.com/example/agent/actions/runs/101/artifacts/7) while you are signed in to GitHub, then open it on [the check page](https://triplepasslabs.com/tallylock/verify/). The page uploads nothing.

[The run of this check](https://github.com/example/agent/actions/runs/101) has its log.

</details>
