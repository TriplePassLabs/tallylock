### TallyLock (release): not enough runs, check blocked

This check is too weak to say that the pass rate held. That is not a finding that it got worse. It would usually notice only if 2 of 10 cases that always passed broke, and the policy asks it to notice 1 of 10. Record at least 5 runs a side to notice that.

This check is too weak to say that the human intervention rate held. That is not a finding that it got worse. It would usually notice only if 2 of 10 cases that never needed a human now always needed one, and the policy asks it to notice 1 of 10. Record at least 5 runs a side to notice that.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 1.000 | 1.000 | 0.000 | not enough runs |
| cost per finished task | 0.001000 | 0.001000 | 0.000000 | not worse |
| human intervention rate | 0.000 | 0.000 | 0.000 | not enough runs |

3 baseline runs and 3 candidate runs of 10 cases.

No case broke. All 10 cases passed every run on both sides.

What this check could see: it would usually notice if 2 of 10 cases that always passed broke, or if 2 of 10 cases that never needed a human now always needed one. A drop of the pass rate under 0.200 can look like noise when it is spread over many cases. With 12 runs a side the limit would be about 0.050. A rise of the human intervention rate under 0.300 can look like noise when it is spread over many cases. With 12 runs a side the limit would be about 0.075. Five runs a side can see smaller changes than three.

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan b97e5bc8 at commit c0c0c0c0
