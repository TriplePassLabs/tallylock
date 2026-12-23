### TallyLock: not compared, so the check fails

- Fails the check: The baseline recorded its dataset and the candidate did not, so their scores cannot be compared.
- Warning: TallyLock was not told which test set was used, so it cannot see if it changed. Record it with tallylock run --dataset FILE.

<details><summary>More: the commits and the receipt</summary>

Before (the baseline): release `v1.3.0` at commit b0b0b0b0. Now (the candidate): plan d9887b6a at commit c0c0c0c0.

Receipt file: [download it from this run](https://github.com/example/agent/actions/runs/101/artifacts/7) while you are signed in to GitHub, then open it on [the check page](https://triplepasslabs.com/tallylock/verify/). The page uploads nothing.

[The run of this check](https://github.com/example/agent/actions/runs/101) has its log.

</details>
