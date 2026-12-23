### TallyLock (release): no clear change overall, but 1 case gave only errors or no result, check passed

1 of 20 cases passed every baseline run and no candidate run, more than chance explains. The pass rate did not fall, because other cases improved, so this is a warning and not a block. Look at these cases.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 0.950 | 0.950 | 0.000 | not worse |
| cost per finished task | 0.001053 | 0.001053 | 0.000000 | not worse |

5 baseline runs and 5 candidate runs of 20 cases.

Broken case (1). It passed every baseline run and no candidate run:

- `case-001`: an error or no result in every candidate run

1 case failed every baseline run and passed every candidate run.

5 of 100 candidate results are errors and count as failed.

What this check could see: it would usually notice if 1 of 20 cases that always passed broke. A drop of the pass rate under 0.090 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.033.

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan 79b5cfde at commit c0c0c0c0
