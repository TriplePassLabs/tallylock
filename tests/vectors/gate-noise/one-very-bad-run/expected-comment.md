### TallyLock (release): worse, check blocked

The pass rate fell from 1.000 to 0.802. That is more than run-to-run noise: with nothing changed, a drop this large shows up at most 0.01% of the time. 70 of 100 cases passed less often than before.

This check is too weak to say that the cost per finished task held. That is not a finding that it got worse. The runs differ so much that a rise of 0.001411 USD would look like noise. Record more runs, or pass --allow-unknown cost when the cost is not something to block on.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 1.000 | 0.802 | -0.198 | worse |
| cost per finished task | 0.001000 | 0.001247 | +0.000247 | not enough runs |
| human intervention rate | 0.000 | 0.000 | 0.000 | not worse |

5 baseline runs and 5 candidate runs of 100 cases.

No case broke. All 100 cases passed every baseline run, and each of them passed at least one candidate run.

Cases that passed less often (70). The largest moves come first, and one case alone can also move by chance:

- `case-002`: 5 of 5 runs before, 2 of 5 now
- `case-006`: 5 of 5 runs before, 2 of 5 now
- `case-008`: 5 of 5 runs before, 2 of 5 now
- `case-012`: 5 of 5 runs before, 2 of 5 now
- `case-013`: 5 of 5 runs before, 2 of 5 now
- and 65 more

What this check could see: it would usually notice if 1 of 100 cases that always passed broke, or if 1 of 100 cases that never needed a human now always needed one, and a rise of the cost per finished task under 0.001411 USD would look like noise. A drop of the pass rate under 0.044 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.021. A rise of the human intervention rate under 0.018 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.005.

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan 14a27673 at commit c0c0c0c0
