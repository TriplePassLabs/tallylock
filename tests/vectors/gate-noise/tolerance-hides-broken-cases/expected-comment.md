### TallyLock (release): no clear change, check passed

3 of 30 cases passed every baseline run and no candidate run, more than chance explains. The pass rate fell by no more than the tolerance of 0.05, so this is a warning and not a block. Look at these cases.

The cost per finished task rose from 0.001190 to 0.001240 USD. That is within run-to-run noise: with nothing changed, a rise this large shows up as much as 15% of the time.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 0.840 | 0.807 | -0.033 | not worse |
| cost per finished task | 0.001190 | 0.001240 | +0.000049 | unclear |
| human intervention rate | 0.000 | 0.000 | 0.000 | not worse |

5 baseline runs and 5 candidate runs of 30 cases.

Broken cases (3), passed every baseline run and no candidate run:

- `case-001`
- `case-002`
- `case-003`

2 cases went the other way: no baseline pass, every candidate run passed.

What this check could see: it would notice if about 3 of 30 cases that always passed broke, or if the cost per finished task rose by more than 0.000144 USD, or if about 1 of 30 cases that never needed a human started to need one.

- Warning: 1 candidate attempt has the same case results as an earlier attempt of the candidate plan.

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan dcf5e445 at commit c0c0c0c0
