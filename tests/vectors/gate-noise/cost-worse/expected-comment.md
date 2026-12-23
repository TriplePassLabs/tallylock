### TallyLock (release): worse, check blocked

The cost per finished task rose from 0.001000 to 0.002000 USD. That is more than run-to-run noise: with nothing changed, a rise this large shows up about 0.01% of the time.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 1.000 | 1.000 | 0.000 | not worse |
| cost per finished task | 0.001000 | 0.002000 | +0.001000 | worse |
| human intervention rate | 0.000 | 0.000 | 0.000 | not worse |

4 baseline runs and 4 candidate runs of 20 cases.

No case broke. All 20 cases passed every run on both sides.

What this check could see: it would usually notice if 2 of 20 cases that always passed broke, or if 2 of 20 cases that never needed a human now always needed one, and a rise of the cost per finished task under 0.000215 USD would look like noise. A drop of the pass rate under 0.075 can look like noise when it is spread over many cases. With 16 runs a side the limit would be about 0.019. A rise of the human intervention rate under 0.113 can look like noise when it is spread over many cases. With 16 runs a side the limit would be about 0.029. Five runs a side can see smaller changes than three.

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan 3ff0b35a at commit c0c0c0c0
