### TallyLock (release): better overall, but 3 cases broke, check passed

3 of 30 cases passed every baseline run and no candidate run, more than chance explains. The pass rate did not fall, because other cases improved, so this is a warning and not a block. Look at these cases.

The pass rate rose from 0.667 to 0.900, more than run-to-run noise explains.

The cost per finished task fell from 0.001500 to 0.001111 USD, more than run-to-run noise explains.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 0.667 | 0.900 | +0.233 | better |
| cost per finished task | 0.001500 | 0.001111 | -0.000389 | better |
| human intervention rate | 0.000 | 0.000 | 0.000 | not worse |

5 baseline runs and 5 candidate runs of 30 cases.

Broken cases (3). They passed every baseline run and no candidate run:

- `case-001`
- `case-002`
- `case-003`

10 cases failed every baseline run and passed every candidate run.

What this check could see: it would usually notice if 2 of 30 cases that always passed broke, or if 1 of 30 cases that never needed a human now always needed one. A drop of the pass rate under 0.107 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.045. A rise of the human intervention rate under 0.060 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.015.

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan d291afba at commit c0c0c0c0
