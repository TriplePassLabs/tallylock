### TallyLock (release): not enough runs, check blocked

This check is too weak to say that the pass rate held. That is not a finding that it got worse. It would usually notice only if 2 of 10 cases that always passed broke, and the policy asks it to notice 1 of 10. Record at least 7 runs a side to notice that.

This check is too weak to say that the cost per finished task held. That is not a finding that it got worse. The runs differ so much that a rise of 0.001919 USD would look like noise. Record more runs.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 0.500 | 0.500 | 0.000 | not enough runs |
| cost per finished task | 0.002000 | 0.002000 | 0.000000 | not enough runs |
| human intervention rate | 0.000 | 0.000 | 0.000 | not worse |

5 baseline runs and 5 candidate runs of 10 cases.

What this check could see: it would usually notice if 2 of 10 cases that always passed broke, or if 1 of 10 cases that never needed a human now always needed one, and a rise of the cost per finished task under 0.001919 USD would look like noise. A drop of the pass rate under 0.280 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.120. A rise of the human intervention rate under 0.180 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.045.

<details><summary>Cases that moved (5 passed less often, 5 more often). One case alone can move by chance.</summary>

Passed less often:

- `case-001`: 3 of 5 runs before, 2 of 5 now
- `case-003`: 3 of 5 runs before, 2 of 5 now
- `case-005`: 3 of 5 runs before, 2 of 5 now
- `case-007`: 3 of 5 runs before, 2 of 5 now
- `case-009`: 3 of 5 runs before, 2 of 5 now

Passed more often:

- `case-002`: 2 of 5 runs before, 3 of 5 now
- `case-004`: 2 of 5 runs before, 3 of 5 now
- `case-006`: 2 of 5 runs before, 3 of 5 now
- `case-008`: 2 of 5 runs before, 3 of 5 now
- `case-010`: 2 of 5 runs before, 3 of 5 now

</details>

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan 0e90f142 at commit c0c0c0c0
