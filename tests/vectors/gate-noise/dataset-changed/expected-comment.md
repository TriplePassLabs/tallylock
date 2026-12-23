### TallyLock (release): better, check passed

The pass rate rose from 0.773 to 0.907, more than run-to-run noise explains.

The cost per finished task fell from 0.001293 to 0.001103 USD, more than run-to-run noise explains.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 0.773 | 0.907 | +0.133 | better |
| cost per finished task | 0.001293 | 0.001103 | -0.000190 | better |
| human intervention rate | 0.000 | 0.000 | 0.000 | not worse |

5 baseline runs and 5 candidate runs of 30 cases.

No case broke. 20 of 30 cases passed every baseline run, and each of them passed every candidate run too.

4 cases failed every baseline run and passed every candidate run.

What this check could see: it would usually notice if 2 of 30 cases that always passed broke, or if 1 of 30 cases that never needed a human now always needed one, and a rise of the cost per finished task under 0.000146 USD would look like noise. A drop of the pass rate under 0.087 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.039. A rise of the human intervention rate under 0.060 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.015.

- Warning: The dataset file that the runs recorded is not the same on both sides. The lock fixes which cases count, not what stands in that file, so an easier question or check there can look like a better version. Look at that change first.

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan 6f74d797 at commit c0c0c0c0
