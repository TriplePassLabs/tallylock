### TallyLock: not enough runs, so the check fails

This check is too weak to say that the pass rate held. That is not a finding that it got worse. If 1 of 10 cases broke outright, it might not notice, and this project asks it to. Record at least 5 runs of each version to notice that.

This check is too weak to say that the human intervention rate held. That is not a finding that it got worse. If 1 of 10 cases now always needed a human, it might not notice, and this project asks it to. Record at least 5 runs of each version to notice that.

No case broke. All 10 cases passed all 3 runs before and all 3 runs now.

A drop of the pass rate of less than 20.0 points can look like noise when it is spread over many cases. More runs find smaller drops: with 12 runs of each version the limit would be about 5.0 points. A rise of the human intervention rate of less than 30.0 points can look like noise when it is spread over many cases. More runs find smaller rises: with 12 runs of each version the limit would be about 7.5 points. Five runs of each version can see smaller changes than three.

| | Result | Before | Now |
|---|---|---|---|
| pass rate | not enough runs | 100.0% | 100.0% |
| cost per finished task | not worse | 0.001000 | 0.001000 |
| human help | not enough runs | 0.0% | 0.0% |

<details><summary>More: the runs, what this check can see, the commits, and the receipt</summary>

3 runs before and 3 now, with 10 cases each.

This check would usually notice if 2 cases broke, out of the 10 that passed all 3 runs before, or if 2 cases needed a human in all 3 runs now, out of the 10 that needed none in the 3 runs before.

Before (the baseline): release `v1.3.0` at commit b0b0b0b0. Now (the candidate): plan b97e5bc8 at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
