### TallyLock (release): not enough runs, check blocked

This check is too weak to say that the cost per finished task held. That is not a finding that it got worse. The runs differ so much that a rise of 0.000921 USD would look like noise. Record more runs, or pass --allow-unknown cost when the cost is not something to block on.

The pass rate fell from 1.000 to 0.900. The drop is more than case noise explains, but only some of the runs show it.

The runs disagree with each other about the pass rate, even without the candidate's worst runs. Something such as an outage may have hit some of them. Run it again.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 1.000 | 0.900 | -0.100 | unclear |
| cost per finished task | 0.001000 | 0.001111 | +0.000111 | not enough runs |
| human intervention rate | 0.000 | 0.000 | 0.000 | not worse |

5 baseline runs and 5 candidate runs of 40 cases.

What this check could see: it would usually notice if 1 of 40 cases that always passed broke, or if 1 of 40 cases that never needed a human now always needed one, and a rise of the cost per finished task under 0.000921 USD would look like noise. A drop of the pass rate under 0.065 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.027. A rise of the human intervention rate under 0.045 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.012.

<details><summary>Cases that moved (20 passed less often). One case alone can move by chance.</summary>

Passed less often:

- `case-001`: 5 of 5 runs before, 4 of 5 now
- `case-002`: 5 of 5 runs before, 4 of 5 now
- `case-003`: 5 of 5 runs before, 4 of 5 now
- `case-004`: 5 of 5 runs before, 4 of 5 now
- `case-005`: 5 of 5 runs before, 4 of 5 now
- `case-006`: 5 of 5 runs before, 4 of 5 now
- `case-007`: 5 of 5 runs before, 4 of 5 now
- `case-008`: 5 of 5 runs before, 4 of 5 now
- `case-009`: 5 of 5 runs before, 4 of 5 now
- `case-010`: 5 of 5 runs before, 4 of 5 now
- and 10 more

</details>

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan 90c1f293 at commit c0c0c0c0
