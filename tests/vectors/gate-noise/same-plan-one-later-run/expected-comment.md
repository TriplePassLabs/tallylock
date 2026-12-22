### TallyLock (release): not enough runs, check blocked

Too few runs to judge: the baseline has 5 completed runs and the candidate has 1, and each side needs at least 3. Both files hold the same plan, so only its runs after the baseline's last one count for the candidate. Record 5 runs a side.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 0.907 | 0.633 | -0.273 | unknown |
| cost per finished task | 0.001103 | 0.001579 | +0.000476 | unknown |
| human intervention rate | 0.000 | 0.000 | 0.000 | unknown |

5 baseline runs and 1 candidate run of 30 cases.

Broken cases (7). They passed every baseline run and no candidate run:

- `case-001`
- `case-002`
- `case-003`
- `case-004`
- `case-006`
- `case-008`
- `case-010`

- Warning: The baseline and the candidate are the same plan 137cb9af: the plan is compared with its own longer ledger.
- Warning: 2 candidate attempts have the same verdict, cost and intervention columns as a baseline attempt.
- Warning: 1 candidate attempt has the same case results as an earlier attempt of the candidate plan.

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit c0c0c0c0 · candidate plan 137cb9af at commit c0c0c0c0
