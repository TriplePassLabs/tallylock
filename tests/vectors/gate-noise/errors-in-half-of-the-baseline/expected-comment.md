### TallyLock (release): better, check passed

Warning: 35 of 70 baseline results are errors and count as failed, so the baseline may look worse than it was. Record it again before you trust this answer.

This check is too weak to say that the cost per finished task held. That is not a finding that it got worse. The runs differ so much that a rise of 0.002197 USD would look like noise. Record more runs.

The pass rate rose from 0.500 to 0.929, more than run-to-run noise explains.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 0.500 | 0.929 | +0.429 | better |
| cost per finished task | 0.002000 | 0.001077 | -0.000923 | not enough runs |
| human intervention rate | 0.000 | 0.000 | 0.000 | not worse |

5 baseline runs and 5 candidate runs of 14 cases.

No case broke. 4 of 14 cases passed every baseline run, and each of them passed at least one candidate run.

5 cases had an error or no result in every baseline run and passed every candidate run.

What this check could see: it would usually notice if 2 of 14 cases that always passed broke, or if 1 of 14 cases that never needed a human now always needed one, and a rise of the cost per finished task under 0.002197 USD would look like noise. A drop of the pass rate under 0.200 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.086. A rise of the human intervention rate under 0.129 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.033.

<details><summary>Other cases that moved (2 passed less often, 5 more often). One case alone can move by chance.</summary>

Passed less often:

- `case-011`: 5 of 5 runs before, 2 of 5 now
- `case-012`: 5 of 5 runs before, 3 of 5 now

Passed more often:

- `case-006`: 3 of 5 runs before, 5 of 5 now
- `case-007`: 3 of 5 runs before, 5 of 5 now
- `case-008`: 3 of 5 runs before, 5 of 5 now
- `case-009`: 3 of 5 runs before, 5 of 5 now
- `case-010`: 3 of 5 runs before, 5 of 5 now

</details>

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan 463363fb at commit c0c0c0c0
