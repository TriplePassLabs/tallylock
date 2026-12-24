### TallyLock: not compared, so the check fails

- Fails the check: The lock changed since the baseline \(1 case is new, 1 case is gone\), so nothing was compared. That can hide a drop, so a person has to decide.

Case that is gone since the baseline (1):

- `case-001`

Case that is new since the baseline (1):

- `case-017`

Your 16 cases ran 5 times: 98.8% passed.

The option on-lock-change accepts another lock than this one. If the change of the lock is meant, accept this lock and no other. For that, change the line with `on-lock-change` to this one:

```yaml
on-lock-change: accept:9e77ab5c8f77b3977bb627381f5a8ec01dfb034b32591fdf588a58ab2f8c54fa
```

The line can stay in the file: it accepts this lock only, also later. Or let somebody who may bypass the check merge it. The next run of the base branch then records the new baseline.

<details><summary>More: the commits and the receipt</summary>

Before (the baseline): the receipt recorded by this repository's own run on `main` at b0b0b0b0. Now (the candidate): plan 2c73d49f at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
