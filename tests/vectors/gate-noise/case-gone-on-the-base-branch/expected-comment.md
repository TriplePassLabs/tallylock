### TallyLock: not compared, so the check fails

- Fails the check: The lock changed since the baseline \(1 case is gone\), so nothing was compared. To compare, record the old version again with the new eval: keep the new test cases and the new lock, put back only what you are testing \(the old prompt, model or code\), and run it. To let the change pass without a comparison, use --on-lock-change accept \(in the action, on-lock-change: accept\).

Case that is gone since the baseline (1):

- `case-001`

<details><summary>More: the commits and the receipt</summary>

Before (the baseline): the receipt recorded by this repository's own run on `main` at b0b0b0b0. Now (the candidate): plan 5f0e1bc4 at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
