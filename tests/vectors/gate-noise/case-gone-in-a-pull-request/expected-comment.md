### TallyLock: not compared, so the check fails

- Fails the check: The lock changed since the baseline \(1 case is gone\), so nothing was compared. That can hide a drop, so a person has to decide. If the pull request is meant to change the lock, set on-lock-change: accept for it, or let somebody who may bypass the check merge it. The next run of the base branch then records the new baseline.

Case that is gone since the baseline (1):

- `case-001`

<details><summary>More: the commits and the receipt</summary>

Before (the baseline): the receipt recorded by this repository's own run on `main` at b0b0b0b0. Now (the candidate): plan 5f0e1bc4 at commit c0c0c0c0.

Receipt file: [download it from this run](https://github.com/example/agent/actions/runs/101/artifacts/7) while you are signed in to GitHub, then open it on [the check page](https://triplepasslabs.com/tallylock/verify/). The page uploads nothing.

[The run of this check](https://github.com/example/agent/actions/runs/101) has its log.

</details>
