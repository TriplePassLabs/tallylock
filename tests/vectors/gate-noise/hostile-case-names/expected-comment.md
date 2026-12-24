### TallyLock: worse, so the check fails

The pass rate fell from 100.0% to 0.0%. That is more than noise: with nothing changed, a drop this large shows up at most 1 time in 10,000.

None of the 4 runs now finished a task, so the cost per finished task has no upper limit. The runs before finished some.

Broken cases (10). They passed all 4 runs before and none of the 4 runs now:

- `#1`
- `<img src=x>`
- `@org/team`
- `[x](http://e)`
- ``` `` ```
- `` `tick` ``
- `a|b`
- `https://example.com/x`
- `plain name`
- `xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx`

Next: look for the cause in what changed since commit `b0b0b0b0`, or in something outside the code, such as the model itself.

This check is too weak to say that the human intervention rate held. That is not a finding that it got worse. If 1 of 10 cases now always needed a human, it might not notice, and this project asks it to. Record at least 5 runs of each version to notice that.

| | Result | Before | Now |
|---|---|---|---|
| pass rate | worse | 100.0% | 0.0% |
| cost per finished task | worse | 0.001000 | none |
| human help | not enough runs | 0.0% | 0.0% |

<details><summary>More: the runs, what this check can see, the commits, and the receipt</summary>

4 runs before and 4 now, with 10 cases each.

This check would usually notice if 2 cases broke, out of the 10 that passed all 4 runs before, or if 2 cases needed a human in all 4 runs now, out of the 10 that needed none in the 4 runs before. A drop of the pass rate of less than 32.5 points can look like noise when it is spread over many cases. With 16 runs of each version the limit would be about 13.8 points. A rise of the human intervention rate of less than 22.5 points can look like noise when it is spread over many cases. With 16 runs of each version the limit would be about 5.7 points. Five runs of each version can see smaller changes than three.

Before (the baseline): release `v1.3.0` at commit b0b0b0b0. Now (the candidate): plan 4f51cebf at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
