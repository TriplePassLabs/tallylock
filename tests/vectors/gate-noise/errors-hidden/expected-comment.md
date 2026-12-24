### TallyLock: no clear change overall, but 1 case gave only errors or no result, and the check passes

1 of 20 cases passed all 5 runs before and none of the 5 runs now, more than chance explains. The pass rate did not fall, because other cases improved, so this is only a warning. Look at this case.

Broken case (1). It passed all 5 runs before and none of the 5 runs now:

- `case-001`: only errors or no result now

1 case passed none of the 5 runs before and all 5 runs now: `case-002`.

A drop of the pass rate of less than 9.0 points can look like noise when it is spread over many cases. More runs find smaller drops: with 20 runs of each version the limit would be about 3.3 points.

| | Result | Before | Now |
|---|---|---|---|
| pass rate | not worse | 95.0% | 95.0% |
| cost per finished task | not worse | 0.001053 | 0.001053 |

<details><summary>More: the runs, what this check can see, the commits, and the receipt</summary>

5 runs before and 5 now, with 20 cases each.

5 of 100 results now are errors and count as failed.

This check would usually notice if 1 case broke, out of the 19 that passed all 5 runs before.

Before (the baseline): release `v1.3.0` at commit b0b0b0b0. Now (the candidate): plan 79b5cfde at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
