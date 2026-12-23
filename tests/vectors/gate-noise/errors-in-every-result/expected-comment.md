### TallyLock (release): worse, check blocked

Warning: 42 of 42 candidate results are errors: the eval got no answer or no score there. They count as failed. Check the key, the service and its limits before you look at the cases.

The pass rate fell from 0.786 to 0.000. That is more than run-to-run noise: with nothing changed, a drop this large shows up at most 0.01% of the time. 13 of 14 cases passed less often than before. 9 of them passed every baseline run and no candidate run.

No candidate run finished a task, so the cost per finished task has no upper limit. The baseline runs finished some.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 0.786 | 0.000 | -0.786 | worse |
| cost per finished task | 0.001273 | none | none | worse |
| human intervention rate | 0.000 | 0.000 | 0.000 | not worse |

3 baseline runs and 3 candidate runs of 14 cases.

Broken cases (9). They passed every baseline run and no candidate run:

- `case-001`: an error or no result in every candidate run
- `case-002`: an error or no result in every candidate run
- `case-003`: an error or no result in every candidate run
- `case-004`: an error or no result in every candidate run
- `case-005`: an error or no result in every candidate run
- `case-006`: an error or no result in every candidate run
- `case-007`: an error or no result in every candidate run
- `case-008`: an error or no result in every candidate run
- `case-009`: an error or no result in every candidate run

What this check could see: it would usually notice if 2 of 14 cases that always passed broke, or if 2 of 14 cases that never needed a human now always needed one. A drop of the pass rate under 0.310 can look like noise when it is spread over many cases. With 12 runs a side the limit would be about 0.131. A rise of the human intervention rate under 0.215 can look like noise when it is spread over many cases. With 12 runs a side the limit would be about 0.054. Five runs a side can see smaller changes than three.

<details><summary>Other cases that moved (4 passed less often). One case alone can move by chance.</summary>

Passed less often:

- `case-010`: 2 of 3 runs before, 0 of 3 now (only errors or no result)
- `case-011`: 2 of 3 runs before, 0 of 3 now (only errors or no result)
- `case-012`: 1 of 3 runs before, 0 of 3 now (only errors or no result)
- `case-013`: 1 of 3 runs before, 0 of 3 now (only errors or no result)

</details>

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan e647459e at commit c0c0c0c0
