### TallyLock (release): no clear change, check passed

The pass rate fell from 0.860 to 0.847. This check cannot tell it from noise: with nothing changed, a drop this large shows up as much as 42% of the time.

The cost per finished task rose from 0.001163 to 0.001181 USD. This check cannot tell it from noise: with nothing changed, a rise this large shows up about 36% of the time.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 0.860 | 0.847 | -0.013 | unclear |
| cost per finished task | 0.001163 | 0.001181 | +0.000018 | unclear |
| human intervention rate | 0.000 | 0.000 | 0.000 | not worse |

5 baseline runs and 5 candidate runs of 30 cases.

No case broke. 21 of 30 cases passed every baseline run, and each of them passed at least one candidate run.

What this check could see: it would usually notice if 1 of 30 cases that always passed broke, or if 1 of 30 cases that never needed a human now always needed one, and a rise of the cost per finished task under 0.000236 USD would look like noise. A drop of the pass rate under 0.087 can look like noise when it is spread over many cases, and the drop here, 0.013, is under that. With 20 runs a side the limit would be about 0.035. A rise of the human intervention rate under 0.060 can look like noise when it is spread over many cases. With 20 runs a side the limit would be about 0.015.

<details><summary>Cases that moved (2 passed less often). One case alone can move by chance.</summary>

Passed less often:

- `case-001`: 5 of 5 runs before, 4 of 5 now
- `case-002`: 5 of 5 runs before, 4 of 5 now

</details>

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline: the receipt recorded by this repository's own run on `main` at b0b0b0b0 · candidate plan d291afba at commit c0c0c0c0
