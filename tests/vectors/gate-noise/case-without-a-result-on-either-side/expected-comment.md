### TallyLock (release): worse, check blocked

The pass rate fell from 0.929 to 0.857. That is more than run-to-run noise: with nothing changed, a drop this large shows up at most 0.4% of the time. 1 of 14 cases passed every baseline run and no candidate run.

The cost per finished task could not be compared with the baseline's: the baseline's cost is only a lower bound, because some tasks have no recorded cost.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 0.929 | 0.857 | -0.071 | worse |
| cost per finished task | at least 0.001000 | at least 0.001083 | +0.000083 | unknown |
| human intervention rate | 0.071 | 0.071 | 0.000 | not worse |

5 baseline runs and 5 candidate runs of 14 cases.

Broken case (1). It passed every baseline run and no candidate run:

- `case-002`

What this check could see: it would usually notice if 1 of 14 cases that always passed broke, or if 1 of 14 cases that never needed a human now always needed one. A drop of the pass rate under 0.115 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.040. A rise of the human intervention rate under 0.129 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.033.

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan 463363fb at commit c0c0c0c0
