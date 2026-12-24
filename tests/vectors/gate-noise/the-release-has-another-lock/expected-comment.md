### TallyLock: no clear change, but the check fails for another reason

- Fails the check: The lock changed since release `v1.0.1` \(1 case is gone\), so nothing was compared with it.

Case that is gone since release `v1.0.1` (1):

- `case-017`

If the change of the lock is meant, accept this lock and no other. For that, add this line:

```yaml
on-lock-change: accept:0c93914c097209cd18349be77af8d7e15289bbfc5d0476fc0be724b8996b960d
```

The line can stay in the file: it accepts this lock only, also later.

No average got worse.

No case broke against the baseline. All 16 cases passed all 5 runs in the baseline and all 5 runs now.

A drop of the pass rate of less than 7.5 points can look like noise when it is spread over many cases. More runs find smaller drops: with 20 runs of each version the limit would be about 1.9 points. A rise of the human intervention rate of less than 11.3 points can look like noise when it is spread over many cases. More runs find smaller rises: with 20 runs of each version the limit would be about 2.9 points.

| | Result | Baseline | Now |
|---|---|---|---|
| pass rate | not worse | 100.0% | 100.0% |
| cost per finished task | not worse | 0.001000 | 0.001000 |
| human help | not worse | 0.0% | 0.0% |

<details><summary>More: the runs, what this check can see, the commits, and the receipt</summary>

5 runs in the baseline and 5 now, with 16 cases each.

5 runs now gave the same results as a run in the baseline, case by case. That is normal when most cases give the same answer every time. If it surprises you, check that the new version really ran and wrote a new results file.

This check would usually notice if 1 case broke, out of the 16 that passed all 5 runs in the baseline, or if 1 case needed a human in all 5 runs now, out of the 16 that needed none in the 5 runs in the baseline.

The baseline: the receipt recorded by this repository's own run on `main` at b0b0b0b0. Now (the candidate): plan 3602af60 at commit c0c0c0c0. The older release: `v1.0.1` at commit a0a0a0a0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
