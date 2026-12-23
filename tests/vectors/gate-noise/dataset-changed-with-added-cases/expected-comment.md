### TallyLock (release): no clear change, check passed

No average got worse.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 0.860 | 0.860 | 0.000 | not worse |
| cost per finished task | 0.001163 | 0.001163 | 0.000000 | not worse |
| human intervention rate | 0.000 | 0.000 | 0.000 | not worse |

5 baseline runs and 5 candidate runs of 30 cases. 1 case is new in the candidate's lock and passed 5 of 5 times. The baseline does not have it, so it was not compared, and the numbers here are those of the other 30 cases.

No case broke. 21 of 30 cases passed every baseline run, and each of them passed every candidate run too.

What this check could see: it would usually notice if 1 of 30 cases that always passed broke, or if 1 of 30 cases that never needed a human now always needed one, and a rise of the cost per finished task under 0.000227 USD would look like noise. A drop of the pass rate under 0.080 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.035. A rise of the human intervention rate under 0.060 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.015.

- Warning: The dataset file that the runs recorded is not the same on both sides. The lock fixes which cases count, not what stands in that file, so an easier question or check there can look like a better version. Look at that change first.

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan e9155590 at commit c0c0c0c0
