### TallyLock (release): not enough runs, check blocked

This check is too weak to say that the cost per finished task held. That is not a finding that it got worse. The runs differ so much that a rise of 0.001128 USD would look like noise. Record more runs, or pass --allow-unknown cost when the cost is not something to block on.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 1.000 | 0.800 | -0.200 | not worse |
| cost per finished task | 0.001000 | 0.001250 | +0.000250 | not enough runs |
| human intervention rate | 0.000 | 0.000 | 0.000 | not worse |

5 baseline runs and 5 candidate runs of 40 cases.

No case broke. All 40 cases passed every baseline run, and each of them passed at least one candidate run.

What this check could see: it would usually notice if 1 of 40 cases that always passed broke, or if 1 of 40 cases that never needed a human now always needed one, and a rise of the cost per finished task under 0.001128 USD would look like noise.

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan 2501ab39 at commit c0c0c0c0
