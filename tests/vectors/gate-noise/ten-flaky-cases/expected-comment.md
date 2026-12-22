### TallyLock (release): not enough runs, check blocked

This check is too weak to say that the pass rate held. That is not a finding that it got worse. It would usually notice only if 2 of 10 cases that always passed broke, and the policy wants it to notice a loss of 1 case (10% of the set). Record at least 7 runs a side: for cases like these that should be enough.

This check is too weak to say that the cost per finished task held. That is not a finding that it got worse. The runs differ so much that a rise of 0.001919 USD would look like noise. Record more runs.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 0.500 | 0.500 | 0.000 | not enough runs |
| cost per finished task | 0.002000 | 0.002000 | 0.000000 | not enough runs |
| human intervention rate | 0.000 | 0.000 | 0.000 | not worse |

5 baseline runs and 5 candidate runs of 10 cases.

No case went from passing every run to passing none.

What this check could see: it would usually notice if 2 of 10 cases that always passed broke, or if 1 of 10 cases that never needed a human now always needed one, and a rise of the cost per finished task under 0.001919 USD would look like noise.

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan 0e90f142 at commit c0c0c0c0
