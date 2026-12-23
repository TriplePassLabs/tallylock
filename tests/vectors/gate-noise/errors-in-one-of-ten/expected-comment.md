### TallyLock (release): no clear change, check passed

Warning: 5 of 50 baseline results are errors and count as failed, so the baseline may look worse than it was. Record it again before you trust this answer.

This check is too weak to say that the cost per finished task held. That is not a finding that it got worse. The runs differ so much that a rise of 0.000892 USD would look like noise. Record more runs.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 0.900 | 0.920 | +0.020 | not worse |
| cost per finished task | 0.001111 | 0.001087 | -0.000024 | not enough runs |
| human intervention rate | 0.000 | 0.000 | 0.000 | not worse |

5 baseline runs and 5 candidate runs of 10 cases.

No case broke. 5 of 10 cases passed every baseline run, and each of them passed at least one candidate run.

4 of 50 candidate results are errors and count as failed.

What this check could see: it would usually notice if 1 of 10 cases that always passed broke, or if 1 of 10 cases that never needed a human now always needed one, and a rise of the cost per finished task under 0.000892 USD would look like noise. A drop of the pass rate under 0.200 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.075. A rise of the human intervention rate under 0.180 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.045.

<details><summary>Cases that moved (4 passed less often, 5 more often). One case alone can move by chance.</summary>

Passed less often:

- `case-006`: 5 of 5 runs before, 4 of 5 now
- `case-007`: 5 of 5 runs before, 4 of 5 now
- `case-008`: 5 of 5 runs before, 4 of 5 now
- `case-009`: 5 of 5 runs before, 4 of 5 now

Passed more often:

- `case-001`: 4 of 5 runs before, 5 of 5 now
- `case-002`: 4 of 5 runs before, 5 of 5 now
- `case-003`: 4 of 5 runs before, 5 of 5 now
- `case-004`: 4 of 5 runs before, 5 of 5 now
- `case-005`: 4 of 5 runs before, 5 of 5 now

</details>

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan 0e90f142 at commit c0c0c0c0
