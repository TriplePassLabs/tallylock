### TallyLock: no clear change, but the check fails for another reason

- Fails the check: 1 of the 6 runs of this version failed, and none may fail. If that was an outage, run the workflow again.

To let 1 failed run pass, add this line:

```yaml
max-failed-runs: 1
```

Then one failed run passes in every later pull request too.

No average got worse.

No case broke. 21 of 30 cases passed all 5 runs before, and each of them passed at least one of the 5 compared runs now.

1 run now failed, so it was not compared, and these numbers do not show it. In 1 of 6 runs now, the results file `export.json` had no result for any case in the lock.

A drop of the pass rate of less than 8.0 points can look like noise when it is spread over many cases. More runs find smaller drops: with 20 runs of each version the limit would be about 3.5 points. A rise of the cost per finished task of less than 0.000227 USD can look like noise. A rise of the human intervention rate of less than 6.0 points can look like noise when it is spread over many cases. More runs find smaller rises: with 20 runs of each version the limit would be about 1.5 points.

| | Result | Before | Now |
|---|---|---|---|
| pass rate | not worse | 86.0% | 86.0% |
| cost per finished task | not worse | 0.001163 | 0.001163 |
| human help | not worse | 0.0% | 0.0% |

<details><summary>More: the runs, what this check can see, the commits, and the receipt</summary>

5 runs before and 5 now, with 30 cases each.

This check would usually notice if 1 case broke, out of the 21 that passed all 5 runs before, or if 1 case needed a human in all 5 compared runs now, out of the 30 that needed none in the 5 runs before.

Before (the baseline): the receipt recorded by this repository's own run on `main` at b0b0b0b0. Now (the candidate): plan 606a5b9a at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
