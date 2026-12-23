### TallyLock (release): no clear change, check passed

Warning: 14 of 70 anchor results are errors and count as failed, so the anchor may look worse than it was.

No average got worse.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 1.000 | 1.000 | 0.000 | not worse |
| cost per finished task | 0.001000 | 0.001000 | 0.000000 | not worse |
| human intervention rate | 0.000 | 0.000 | 0.000 | not worse |

5 baseline runs and 5 candidate runs of 14 cases.

No case broke against the baseline. All 14 cases passed every run on both sides.

What this check could see: it would usually notice if 1 of 14 cases that always passed broke, or if 1 of 14 cases that never needed a human now always needed one. A drop of the pass rate under 0.086 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.022. A rise of the human intervention rate under 0.129 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.033.

- Warning: Compared with the anchor: This check is too weak to say that the cost per finished task held. That is not a finding that it got worse. The runs differ so much that a rise of 0.001128 USD would look like noise. Record more runs.

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan 463363fb at commit c0c0c0c0 · anchor plan 06a61824
