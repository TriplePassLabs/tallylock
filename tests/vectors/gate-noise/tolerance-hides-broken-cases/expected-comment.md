### TallyLock (release): no clear change overall, but 3 cases broke, check passed

3 of 30 cases passed every baseline run and no candidate run, more than chance explains. The pass rate fell by no more than the tolerance of 0.05, so this is a warning and not a block. Look at these cases.

The cost per finished task rose from 0.001190 to 0.001240 USD. This check cannot tell it from noise: with nothing changed, a rise this large shows up about 15% of the time.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 0.840 | 0.807 | -0.033 | not worse |
| cost per finished task | 0.001190 | 0.001240 | +0.000049 | unclear |
| human intervention rate | 0.000 | 0.000 | 0.000 | not worse |

5 baseline runs and 5 candidate runs of 30 cases.

Broken cases (3). They passed every baseline run and no candidate run:

- `case-001`
- `case-002`
- `case-003`

2 cases failed every baseline run and passed every candidate run.

What this check could see: it would usually notice if 2 of 30 cases that always passed broke, or if 1 of 30 cases that never needed a human now always needed one, and a rise of the cost per finished task under 0.000170 USD would look like noise. A drop of the pass rate under 0.094 can look like noise when it is spread over many cases, and the drop here, 0.033, is under that. With 20 runs a side the limit would be about 0.040. A rise of the human intervention rate under 0.060 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.015.

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan dcf5e445 at commit c0c0c0c0
