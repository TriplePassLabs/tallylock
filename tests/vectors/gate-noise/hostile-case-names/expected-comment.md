### TallyLock (release): worse, check blocked

The pass rate fell from 1.000 to 0.000. That is more than run-to-run noise: with nothing changed, a drop this large shows up at most 0.01% of the time. 10 of 10 cases passed every baseline run and no candidate run.

No candidate run finished a task, so the cost per finished task has no upper limit. The baseline runs finished some.

This check is too weak to say that the human intervention rate held. That is not a finding that it got worse. It would usually notice only if 2 of 10 cases that never needed a human now always needed one, and the policy asks it to notice 1 of 10. Record at least 5 runs a side to notice that.

| | Baseline | Candidate | Change | Result |
|---|---|---|---|---|
| pass rate | 1.000 | 0.000 | -1.000 | worse |
| cost per finished task | 0.001000 | none | none | worse |
| human intervention rate | 0.000 | 0.000 | 0.000 | not enough runs |

4 baseline runs and 4 candidate runs of 10 cases.

Broken cases (10). They passed every baseline run and no candidate run:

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

What this check could see: it would usually notice if 2 of 10 cases that always passed broke, or if 2 of 10 cases that never needed a human now always needed one. A drop of the pass rate under 0.325 can look like noise when it is spread over many cases. With 16 runs a side the limit would be about 0.138. A rise of the human intervention rate under 0.225 can look like noise when it is spread over many cases. With 16 runs a side the limit would be about 0.057. Five runs a side can see smaller changes than three.

[Receipt](https://github.com/example/agent/actions/runs/101/artifacts/7) · [Run](https://github.com/example/agent/actions/runs/101) · baseline `v1.3.0` at commit b0b0b0b0 · candidate plan 4f51cebf at commit c0c0c0c0
