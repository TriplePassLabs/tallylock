### TallyLock: not compared, so the check fails

- Fails the check: The lock changed since the baseline \(1 case is gone\), so nothing was compared. To compare, record the old version again with the new eval: keep the new test cases and the new lock, put back only what you are testing \(the old prompt, model or code\), and run it.

Case that is gone since the baseline (1):

- `case-001`

Your 29 cases ran 5 times: 85.5% passed.

If the change of the lock is meant, accept this lock and no other. For that, add this line:

```yaml
on-lock-change: accept:050dfc7092c08e5e6aa7d6d06089afc6567139318b021b2d1e5e432abd7e9623
```

The line can stay in the file: it accepts this lock only, also later.

<details><summary>More: the commits and the receipt</summary>

Before (the baseline): the receipt recorded by this repository's own run on `main` at b0b0b0b0. Now (the candidate): plan 5f0e1bc4 at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
