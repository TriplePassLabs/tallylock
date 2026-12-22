### TallyLock (release): not enough runs, check blocked

Too few runs to judge: the baseline has 5 completed runs and the candidate has 0, and each side needs at least 3. Both files hold the same plan, so only its runs after the baseline's last one count for the candidate. Record 5 runs a side.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 0.907 | none | none | unknown |
| cost per finished task | 0.001103 | none | none | unknown |
| human intervention rate | 0.000 | none | none | unknown |

5 baseline runs and 0 candidate runs of 30 cases.

- Warning: The baseline and the candidate are the same plan 137cb9af: the plan is compared with its own longer ledger.
- Warning: 2 candidate attempts have the same verdict, cost and intervention columns as a baseline attempt.
- Warning: 1 candidate attempt has the same case results as an earlier attempt of the candidate plan.

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit c0c0c0c0 · candidate plan 137cb9af at commit c0c0c0c0
