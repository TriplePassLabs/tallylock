### TallyLock: not compared, so the check fails

- Fails the check: The candidate holds plain scores, and a plain score does not say which way is better. To compare it, pass --score-direction higher or lower. To see the cases that broke as well, record the results under a lock: tallylock lock new.

<details><summary>More: the commits and the receipt</summary>

The candidate: plan afb5e1c6 at commit c0c0c0c0.

Receipt file: sign in to GitHub, open [this run](https://github.com/example/agent/actions/runs/101/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing. GitHub deletes the file, usually after 90 days.

[The run of this check](https://github.com/example/agent/actions/runs/101/attempts/1) has its log.

</details>
