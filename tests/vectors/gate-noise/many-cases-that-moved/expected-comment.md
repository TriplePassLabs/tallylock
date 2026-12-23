### TallyLock (release): no clear change, check passed

This check is too weak to say that the cost per finished task held. That is not a finding that it got worse. The runs differ so much that a rise of 0.000407 USD would look like noise. Record more runs.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 0.940 | 0.940 | 0.000 | not worse |
| cost per finished task | 0.001064 | 0.001064 | 0.000000 | not enough runs |
| human intervention rate | 0.030 | 0.020 | -0.010 | not worse |

5 baseline runs and 5 candidate runs of 40 cases.

No case broke. 28 of 40 cases passed every baseline run, and each of them passed at least one candidate run.

What this check could see: it would usually notice if 1 of 40 cases that always passed broke, or if 1 of 40 cases that never needed a human now always needed one, and a rise of the cost per finished task under 0.000407 USD would look like noise. A drop of the pass rate under 0.065 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.029. A rise of the human intervention rate under 0.065 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.024.

<details><summary>Cases that moved (12 passed less often, 12 more often; 1 needed a human more often, 2 less often). One case alone can move by chance.</summary>

Passed less often:

- `case-001`: 5 of 5 runs before, 4 of 5 now
- `case-003`: 5 of 5 runs before, 4 of 5 now
- `case-005`: 5 of 5 runs before, 4 of 5 now
- `case-007`: 5 of 5 runs before, 4 of 5 now
- `case-009`: 5 of 5 runs before, 4 of 5 now
- `case-011`: 5 of 5 runs before, 4 of 5 now
- `case-013`: 5 of 5 runs before, 4 of 5 now
- `case-015`: 5 of 5 runs before, 4 of 5 now
- `case-017`: 5 of 5 runs before, 4 of 5 now
- `case-019`: 5 of 5 runs before, 4 of 5 now
- and 2 more

Passed more often:

- `case-002`: 4 of 5 runs before, 5 of 5 now
- `case-004`: 4 of 5 runs before, 5 of 5 now
- `case-006`: 4 of 5 runs before, 5 of 5 now
- `case-008`: 4 of 5 runs before, 5 of 5 now
- `case-010`: 4 of 5 runs before, 5 of 5 now
- `case-012`: 4 of 5 runs before, 5 of 5 now
- `case-014`: 4 of 5 runs before, 5 of 5 now
- `case-016`: 4 of 5 runs before, 5 of 5 now
- `case-018`: 4 of 5 runs before, 5 of 5 now
- `case-020`: 4 of 5 runs before, 5 of 5 now
- and 2 more

Needed a human more often:

- `case-032`: 0 of 5 runs before, 2 of 5 now

Needed a human less often:

- `case-030`: 3 of 5 runs before, 1 of 5 now
- `case-031`: 3 of 5 runs before, 1 of 5 now

</details>

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan 90c1f293 at commit c0c0c0c0
