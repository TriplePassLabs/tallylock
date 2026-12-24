### TallyLock: not compared, so the check fails

- Fails the check: The baseline recorded its dataset and the candidate did not, so their scores cannot be compared.
- Warning: TallyLock was not told which test set was used, so it cannot see if it changed. Record it with tallylock run --dataset FILE.

The score was 0.900 on average over 4 runs.

<details><summary>More: the commits and the receipt</summary>

Before (the baseline): release `v1.3.0` at commit b0b0b0b0. Now (the candidate): plan d9887b6a at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
