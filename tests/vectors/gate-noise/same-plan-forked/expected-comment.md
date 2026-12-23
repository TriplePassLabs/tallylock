### TallyLock: not compared, so the check fails

- Fails the check: The baseline's ledger is not an earlier copy of the candidate's ledger for the same plan, so nothing was compared with it.

<details><summary>More: the commits and the receipt</summary>

Before (the baseline): release `v1.3.0` at commit c0c0c0c0. Now (the candidate): plan 137cb9af at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
