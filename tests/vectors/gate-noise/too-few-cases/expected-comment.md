### TallyLock (release): not enough runs, check blocked

This check is too weak to say that the pass rate held. That is not a finding that it got worse. It would usually notice only if 2 of 10 cases that always passed broke, and the policy wants it to notice a loss of 1 case (10% of the set). Record at least 5 runs a side: for cases like these that should be enough.

This check is too weak to say that the human intervention rate held. That is not a finding that it got worse. It would usually notice only if 2 of 10 cases that never needed a human now always needed one, and the policy wants it to notice a loss of 1 case (10% of the set). Record at least 5 runs a side: for cases like these that should be enough.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 1.000 | 1.000 | 0.000 | not enough runs |
| cost per finished task | 0.001000 | 0.001000 | 0.000000 | not worse |
| human intervention rate | 0.000 | 0.000 | 0.000 | not enough runs |

3 baseline runs and 3 candidate runs of 10 cases.

No case broke. All 10 cases passed every baseline run, and each of them passed at least one candidate run.

What this check could see: it would usually notice if 2 of 10 cases that always passed broke, or if 2 of 10 cases that never needed a human now always needed one. Five runs a side can see smaller changes than three.

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan b97e5bc8 at commit c0c0c0c0
