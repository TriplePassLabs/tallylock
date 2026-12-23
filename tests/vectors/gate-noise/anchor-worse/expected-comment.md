### TallyLock (release): worse than the anchor, check blocked

Compared with the anchor: The pass rate fell from 0.907 to 0.673. That is more than run-to-run noise: with nothing changed, a drop this large shows up at most 0.01% of the time. 10 of 30 cases passed less often than before. 4 of them passed every anchor run and no candidate run.

Compared with the anchor: The cost per finished task rose from 0.001103 to 0.001485 USD. That is more than run-to-run noise: with nothing changed, a rise this large shows up about 0.07% of the time.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 0.673 | 0.673 | 0.000 | not worse |
| cost per finished task | 0.001485 | 0.001485 | 0.000000 | not worse |
| human intervention rate | 0.000 | 0.000 | 0.000 | not worse |

5 baseline runs and 5 candidate runs of 30 cases.

No case broke against the baseline. 14 of 30 cases passed every baseline run, and each of them passed every candidate run too.

What this check could see: it would usually notice if 1 of 30 cases that always passed broke, or if 1 of 30 cases that never needed a human now always needed one, and a rise of the cost per finished task under 0.000264 USD would look like noise. A drop of the pass rate under 0.094 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.042. A rise of the human intervention rate under 0.060 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.015.

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit a0a0a0a0 · candidate plan d291afba at commit c0c0c0c0 · anchor plan e8d26778
