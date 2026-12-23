### TallyLock (release): worse, check blocked

The cost per finished task rose from 0.001000 to 0.001026 USD. Every run on each side gave the same value, so run-to-run noise does not explain the rise.

1 of 40 cases passed every baseline run and no candidate run, more than chance explains. The pass rate fell by no more than the tolerance of 0.05, so this is a warning and not a block. Look at these cases.

The pass rate fell from 1.000 to 0.975. This is a real drop, more than chance explains, but inside the tolerance of 0.05.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 1.000 | 0.975 | -0.025 | not worse |
| cost per finished task | 0.001000 | 0.001026 | +0.000026 | worse |
| human intervention rate | 0.000 | 0.000 | 0.000 | not worse |

5 baseline runs and 5 candidate runs of 40 cases.

Broken case (1). It passed every baseline run and no candidate run:

- `case-001`

What this check could see: it would usually notice if 1 of 40 cases that always passed broke, or if 1 of 40 cases that never needed a human now always needed one. A drop of the pass rate under 0.040 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.014. A rise of the human intervention rate under 0.045 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.012.

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan 1d91d337 at commit c0c0c0c0
