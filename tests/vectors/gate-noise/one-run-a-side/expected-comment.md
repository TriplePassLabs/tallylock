### TallyLock (release): not enough runs, check blocked

Too few runs to judge: the baseline has 1 completed run and the candidate has 1, and each side needs at least 3. Record 5 runs a side.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 0.950 | 0.850 | -0.100 | unknown |
| cost per finished task | 0.001053 | 0.001176 | +0.000124 | unknown |
| human intervention rate | 0.000 | 0.000 | 0.000 | unknown |

1 baseline run and 1 candidate run of 20 cases.

Possibly broken cases (3), passed every baseline run and no candidate run, which chance can do with this many runs:

- `case-001`
- `case-002`
- `case-003`

1 case went the other way: no baseline pass, every candidate run passed.

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan fac8f9e6 at commit c0c0c0c0
