### TallyLock (release): worse, check blocked

The pass rate fell from 0.080 to 0.000. That is more than run-to-run noise: with nothing changed, a drop this large shows up at most 2.4% of the time. 1 of 10 cases passed less often than before.

No candidate run finished a task, so the cost per finished task has no upper limit. The baseline runs finished some.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 0.080 | 0.000 | -0.080 | worse |
| cost per finished task | 0.012500 | none | none | worse |
| human intervention rate | 0.000 | 0.000 | 0.000 | not worse |

5 baseline runs and 5 candidate runs of 10 cases.

Case that passed less often (1). One case alone can also move by chance:

- `case-001`: 4 of 5 runs before, 0 of 5 now

What this check could see: it would usually notice if 1 of 10 cases that never needed a human now always needed one. Any drop of the pass rate can look like noise when it is spread over many cases. With 20 runs a side, only one under about 0.050 could. A rise of the human intervention rate under 0.180 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.045.

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan 0e90f142 at commit c0c0c0c0
