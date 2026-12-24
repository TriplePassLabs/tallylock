### TallyLock: not compared, so the check fails

- Fails the check: The baseline has a lock and the candidate has none, so nothing was compared. That can hide a drop, so a person has to decide.

The score was 0.900 on average over 5 runs.

If the change of the lock is meant, accept that there is no lock any more. For that, add this line:

```yaml
on-lock-change: accept:none
```

The line can stay in the file: it does not accept another lock. Or let somebody who may bypass the check merge it. The next run of the base branch then records the new baseline.

<details><summary>More: the commits and the receipt</summary>

Before (the baseline): the receipt recorded by this repository's own run on `main` at b0b0b0b0. Now (the candidate): plan 68447c3a at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
