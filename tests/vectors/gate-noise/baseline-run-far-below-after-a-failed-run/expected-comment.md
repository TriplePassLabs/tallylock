### TallyLock (release): the baseline runs disagree with each other, check passed

The pass rate rose from 0.848 to 0.918, but run 3 of the baseline pulls its average down.

Run 3 of the baseline is far below its other runs. Without it, this comparison would say that the pass rate got worse. Check that run, or record the baseline again.

This check is too weak to say that the cost per finished task held. That is not a finding that it got worse. The runs differ so much that a rise of 0.002918 USD would look like noise. Record more runs.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 0.848 | 0.918 | +0.070 | unclear |
| cost per finished task | 0.001179 | 0.001089 | -0.000090 | not enough runs |
| human intervention rate | 0.000 | 0.000 | 0.000 | not worse |

5 baseline runs and 5 candidate runs of 100 cases.

No case went from passing every run to passing none.

What this check could see: it would usually notice if 1 of 100 cases that always passed broke, or if 1 of 100 cases that never needed a human now always needed one, and a rise of the cost per finished task under 0.002918 USD would look like noise.

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan 14a27673 at commit c0c0c0c0
