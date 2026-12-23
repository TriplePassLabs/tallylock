### TallyLock (release): worse, check blocked

The pass rate fell from 1.000 to 0.929. That is more than run-to-run noise: with nothing changed, a drop this large shows up at most 0.4% of the time. 1 of 14 cases passed every baseline run and no candidate run. 1 case has no result in any candidate run. Was it taken out of the eval? Then write a new lock, but first check whether anything else got worse: a new lock would hide it.

The cost per finished task could not be compared with the baseline's: the candidate's cost is only a lower bound, because some tasks have no recorded cost.

The human intervention rate rose from 0.000 to 0.071. That is more than run-to-run noise: with nothing changed, a rise this large shows up at most 0.4% of the time. 1 of 14 cases needed a human in no baseline run and in every candidate run.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 1.000 | 0.929 | -0.071 | worse |
| cost per finished task | 0.001000 | at least 0.001000 | 0.000000 | unknown |
| human intervention rate | 0.000 | 0.071 | +0.071 | worse |

5 baseline runs and 5 candidate runs of 14 cases.

Broken case (1). It passed every baseline run and no candidate run:

- `case-001`: no result in any candidate run

Case that now always needs a human (1). It needed one in no baseline run and in every candidate run:

- `case-001`: no result in any candidate run

What this check could see: it would usually notice if 1 of 14 cases that always passed broke, or if 1 of 14 cases that never needed a human now always needed one. A drop of the pass rate under 0.115 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.040. A rise of the human intervention rate under 0.158 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.050.

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan 463363fb at commit c0c0c0c0
