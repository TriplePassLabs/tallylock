# Check a pull request or a release

The check compares the runs of a new version with the runs of an earlier one, the baseline. It blocks when the pass rate, the cost per finished task or the human intervention rate got worse by more than run-to-run noise explains ([how it decides](METHODS.md#when-is-a-new-result-worse)). By default it also blocks on too few runs to tell, a claim that cannot be compared, a lock change other than new cases, a wider tolerance, a dirty tree and a failed attempt, and on a release also on a missing or damaged timestamp. When the eval gave no results, no option makes it pass. A passed check means "not shown to be worse than the baseline", never "good".

On GitHub, the action [`TriplePassLabs/tallylock-action`](https://github.com/TriplePassLabs/tallylock-action) does this for [every pull request](#check-every-pull-request) and for [every release](#check-a-release). Anywhere else, [`tallylock gate`](#check-two-receipt-files-yourself) does it on two receipt files.

The current release of the action is [v2.1.7](https://github.com/TriplePassLabs/tallylock-action/releases/tag/v2.1.7), an immutable release that installs TallyLock 0.3.10. Its README has the workflow file for pull requests, ready to copy. [Another page](https://github.com/TriplePassLabs/tallylock-action/blob/v2/docs/RELEASES.md) has the one for releases, and a third [every option](https://github.com/TriplePassLabs/tallylock-action/blob/v2/docs/INPUTS.md).

## Check every pull request

The action runs your eval 5 times when a pull request opens or changes, also when only its title or text does. It compares the runs with those of your main branch, and writes one comment.

1. Let your eval write `results.jsonl`, one line for each case. Lock the cases once, and commit the lock as `evals/lock.json`: [how to do both](IMPORTS.md#any-eval-cases-jsonl-v1). For [promptfoo](https://github.com/TriplePassLabs/tallylock-action/blob/v2/EVAL_TOOLS.md#promptfoo), [DeepEval](https://github.com/TriplePassLabs/tallylock-action/blob/v2/EVAL_TOOLS.md#deepeval) and [Inspect AI](https://github.com/TriplePassLabs/tallylock-action/blob/v2/EVAL_TOOLS.md#inspect-ai) the action has a workflow file of its own, with all steps: take that in place of steps 1 and 2. The files of [other tools](IMPORTS.md) work too. An eval that prints only a score needs no lock and [other options](https://github.com/TriplePassLabs/tallylock-action#an-eval-that-prints-one-number).
2. Copy [the workflow file](https://github.com/TriplePassLabs/tallylock-action#check-every-pull-request) to `.github/workflows/tallylock.yml`, and change the lines that install and run your eval.
3. Merge it into `main`. That push records the first baseline. The pull request that brings the workflow has nothing to compare with. It passes when your eval gives results, and its comment has the numbers.
4. Go through [what you have to set](#what-you-have-to-set). Until the check is a required one, a red check stops nothing.

This is the part about your eval:

```yaml
      - run: python -m pip install -r evals/requirements.txt
      - uses: TriplePassLabs/tallylock-action@278f0da18b11f25fab6db7cec4fc3ed7b9d242b6 # v2.1.7
        with:
          lock: evals/lock.json
          command: '["python", "evals/run_eval.py"]'
          import: cases-jsonl-v1:results.jsonl
          baseline: branch
```

`command` is your eval as a JSON list, and no shell reads it. `import` names the format and the file that your eval writes. `repeat` changes the number of runs. 5 are made for cases that break outright, and fewer than 3 are refused. A small drop that is spread over many cases takes more ([how many runs do I need?](METHODS.md#how-many-runs-do-i-need)). The comment job compares again on its own. So give `lock`, `baseline` and every option of the rule, such as `on-unclear`, the same value in both jobs.

### What the comment says

The first line is the answer, and it says whether the check is red or green. Below it stand the cases that broke, what to do next, and the numbers:

> **TallyLock: worse, so this check is red**
>
> The pass rate fell from 96.7% to 85.0%. That is more than noise: with nothing changed, a drop this large shows up at most 2 times in 10,000.
>
> Broken cases (3). They passed all 5 runs before and none of the 5 runs now:
>
> - `date-launch`
> - `date-outage`
> - `date-renewal`
>
> Next: look for the cause in what changed since commit 7ce5758c, or in something outside the code, such as the model itself.
>
> | | Result | Before | Now |
> |---|---|---|---|
> | pass rate | worse | 96.7% | 85.0% |
>
> ▸ More: the runs, cases that moved, what this check can see, the commits, and the receipt
>
> This is for commit 79aa8cfb, as it would be after the merge into `example`. The check ran this pull request's own code, so it cannot tell whether the eval itself got easier.

[This comment](https://github.com/TriplePassLabs/tallylock-action-demo/pull/41) is from a pull request that stays open in the demo repository, shown here without its links. "Before" are the runs of the baseline, "now" those of the pull request. The line with the arrow opens when you click it. The base branch is called `example` there. [Another pull request](https://github.com/TriplePassLabs/tallylock-action-demo/pull/42) breaks nothing, and its check is green.

Red means that the check failed, and green that it passed. Red stops a merge only when your repository [requires the check](#what-you-have-to-set).

| First line | What it means | The check is |
|---|---|---|
| worse | A loss that noise does not explain. The comment names the cases that broke, or else those that passed less often | red |
| no clear change | No loss beyond noise. If the numbers went down a little, the comment says so | green |
| better | Something got better by more than noise explains, and no average got worse by more than your tolerance. Single cases can still break, and the first line then says so: "better overall, but 3 cases broke" | green |
| not enough runs | The check is too weak: a side has fewer than 3 runs, or 10% of your cases could break outright and it might not notice (`min-detectable` sets this share), or the costs differ too much from run to run. It does not say that something got worse | red |
| the runs disagree with each other | The numbers fell, but one run does not look like the next. Run it again | green, unless you set `on-unclear: block` |
| nothing to compare with yet | The first check of a repository. The comment has the numbers of your runs | green |
| not compared | There was nothing to compare with, and the comment says why | red, unless an option [accepts that](#when-your-cases-change) |
| no results from any of the 5 runs | Your eval ran and left nothing that can be compared. The comment says what is on record about each run, such as a missing results file or an exit code | red, whatever any option says |
| most results are errors, or are missing, or exactly half of them | Half of all results or more are no answer. The key can be wrong, the service was down, or a run stopped early | red, whatever any option says |
| only 2 of the 5 runs gave results | An answer needs at least 3 on each side. The comment says why the others gave none | red |

The first line can also say what limits the answer, for example "but this pull request may change the test itself", "but this pull request changes the check itself" or "against the baseline at 57a8b38c, started by hand". An easier test looks like a better version, so look at such a change first. The comment names the files and links to each change. A check with a `name` of its own has it in brackets: "TallyLock (safety)". [What the comment means](https://github.com/TriplePassLabs/tallylock-action/blob/v2/COMMENT.md) explains every first line to somebody who did not install the check, and every comment links to it.

When a tenth of the results on one side are errors, or more, a warning stands right under the answer. An error is no wrong answer: the key can be wrong, or the service was down. It counts as failed all the same, so look there before you look at the cases. The line "More" opens everything that can wait, such as the other cases that passed less often or more often. What fails the check, and every warning, stands above it.

There is one comment, and every new check updates it. Each earlier check of the same commit stays in it as a line, and one line counts the answers for earlier commits. So running a red check again hides nothing. The comment is there to read. The required check decides.

### Where the baseline comes from

With `baseline: branch`, the baseline comes from the same workflow on the base branch. Each push to `main` runs the eval too, and the run keeps its receipt file as an artifact. Such a run is recorded and compared with nothing. It is red only when fewer than 3 runs of your eval gave results, or when most of them are errors or missing, and then it is no baseline. The check takes the receipt file of the commit of `main` that your pull request would be merged onto. If there is none, it takes the nearest older one, and the first line says how many commits older it is.

GitHub deletes artifacts, usually after 90 days, so the workflow also runs once a month, on your default branch. In a public repository, GitHub turns that schedule off after 60 days without activity. When no baseline is left, the check blocks and says so. Then open Actions, choose the workflow, press "Run workflow" on `main`, and run the check again.

A person can repeat a run until it suits. So at one commit, a run that a push or the schedule started counts before one that a person started, with one exception. The first line says when the baseline was started by hand. The action's README has [the exact rules](https://github.com/TriplePassLabs/tallylock-action#baseline-branch) and says what to do after a bad run of `main`.

If a release has a receipt file of the same check, the newest one is a second baseline. The comment calls it by its tag, such as "release v1.0.1". On the terminal and in the summary it is "the anchor". The check also blocks when the pull request is worse than that, so many small steps down cannot add up unseen.

When `main` itself was already worse than that release, a pull request that is no worse than `main` passes. The first line then ends with "but still worse than release v1.0.1, as main already was". The comment has the numbers of the release, of `main` and of the pull request, and the cases that broke on `main`. This has a price: from then on, only the comparison with `main` guards it, until your next release. The check of a release makes no such exception.

### When your cases change

To add cases, put them into your eval and write a new lock in the same pull request. The check compares all the old cases, and the comment says how many are new and how often they passed. From the next run of `main` on, every case counts. If you forget the lock, a warning says how many cases do not count, and the comment has the whole command that writes a new one.

The lock fixes which cases count, not what your dataset file or your eval's config says about them. Give that file to the check as `dataset`, on the command line as `--dataset`, and a warning says when it is not the same on both sides. An easier check in it can look like a better version. With DeepEval and `--profile deepeval-test-run-v2` the check also sees the thresholds of your metrics, without that file. When they are not the same on both sides, a warning under the answer names them.

Taking a case out or renaming one is different, because that can hide a drop. The check then blocks with "not compared" and names the cases, up to five that are gone and five that are new. A person has to decide. When the change is meant, the comment has the line to paste into your workflow file: `on-lock-change: accept:` with the digest of the new lock. It accepts this lock and no other, so it can stay there. Both changes fit into one commit: `tallylock lock new --replace` prints this line when a case is gone. The action's README has [the commands and the ways to merge such a change](https://github.com/TriplePassLabs/tallylock-action#when-your-cases-change).

### What you have to set

- In the rules of your repository, make the job `check` a required status check for `main`. Do not put an `if:` on that job, because GitHub counts a skipped job as a success.
- Keep the permissions that the file gives each job. `check` runs your code with `contents: read` and `actions: read`, and it needs the second to find the baseline. `comment` also has `pull-requests: write`. It checks out nothing and runs none of your code. Neither job can push to your repository, and the default permissions of your repository can be read-only.
- If your eval calls a model, give the key to the check step only, with `env:`. Pull requests from forks and from Dependabot get no secrets: [what happens then](https://github.com/TriplePassLabs/tallylock-action#forks).
- If your base branch is not called `main`, change `branches: [main]`. If it has a merge queue, add [`merge_group:`](https://github.com/TriplePassLabs/tallylock-action#merge-queue).
- Name a code owner for `.github/`. A pull request can change the workflow that checks it, and even take the comment job out. A person has to read such a change.

### When the baseline is old

A model behind an API can change while your code stays as it is. When the baseline's last run is more than a week older than yours, the comment says by how many days, because such a change can be in the comparison too. Beside a loss it says so in the line "Next:". Otherwise it is one of the lines that "More" opens. `tallylock gate` has it on the terminal too. That takes a checked timestamp in both receipt files, and without one nothing is said.

## Check a release

When you push a tag, the action runs the eval, compares it with the receipt file attached to the previous release, and creates the release only when the check passed. Copy [the release workflow](https://github.com/TriplePassLabs/tallylock-action/blob/v2/docs/RELEASES.md) to `.github/workflows/release.yml`, and change the lines that install and run your eval. If the eval or the lock is not the one of your pull requests, give the check, `store` and `attach` a `name` of their own. The workflow has four jobs:

| Job | What it does | Permissions |
|---|---|---|
| `check` | Runs your eval and compares it with the previous release | `contents: read` |
| `store` | Keeps every attempt in [the ledger store](#the-ledger-store), also when the check blocked | `contents: write` |
| `release` | Needs the check to pass. Compares again without your code, creates the release, and attaches the receipt file and the gate report | `contents: write` |
| `publish` | Needs the release. Your own steps go here, such as publishing a package | what your steps need |

The baseline is the newest earlier release with a receipt file (`baseline: release`, the default). The first release has none and passes with a warning. With `sign: 'true'` on `attach`, the release job also [signs the receipt file](SIGNED_LABELS.md). It then needs `id-token: write`.

Rules that make the gate hold: never gate on `release: published` (the release is already public by then); push one tag at a time; turn on immutable releases, so a baseline receipt cannot be replaced; protect `v*` tags and the `tallylock-ledger` branch with rulesets; keep release secrets in an environment that only the release job uses. The action's README has [the commands for these settings](https://github.com/TriplePassLabs/tallylock-action#repository-settings).

If you use v1 of the action: the tag `v1` stays on v1.2.0, so nothing changes until you change the pins. v1 blocked any drop. v2 blocks a drop that noise does not explain, and it needs more runs for that. If your file says `repeat: '3'`, take the line out, and v2 runs the eval 5 times. If the first release with v2 blocks with `too_few_runs`, because the last one was made with too few, set `rule: exact` on the check and on `attach` for that release only. [Everything that changed](https://github.com/TriplePassLabs/tallylock-action#what-changed-from-v1).

## Check two receipt files yourself

`tallylock gate` reads files only. It runs no git, no network and no eval, so anyone can rerun it on the two receipt files of a release. Record 5 runs of each version; under 3 it does not judge at all. Here it runs on two receipt files from the test vectors (`tests/vectors/gate-noise/not-worse/`), renamed. They carry test timestamps, so the example turns the timestamp rule off:

```text
$ tallylock gate v1.4.0.tallylock.json --baseline v1.3.0.tallylock.json --no-require-timestamp --human
TallyLock release check: passed, no clear change.
pass rate: not worse; candidate 86.0%, worst 80.0%; baseline 86.0%, worst 80.0%; tolerance 0.
cost per finished task: not worse; candidate 0.001163, worst 0.001250; baseline 0.001163, worst 0.001250; tolerance 0.
human intervention rate: not worse; candidate 0.0%, worst 0.0%; baseline 0.0%, worst 0.0%; tolerance 0.
Note (identical_case_results): 1 candidate attempt has the same case results as an earlier attempt of the candidate plan.
No case broke. 21 of 30 cases passed every baseline run, and each of them passed every candidate run too.
What this check could see: it would usually notice if 1 case broke, out of the 21 that passed every baseline run, or if 1 case needed a human in every candidate run, out of the 30 that needed none in any baseline run, and a rise of the cost per finished task under 0.000227 USD would look like noise. A drop of the pass rate under 8.0 points can look like noise when it is spread over many cases. More runs find smaller drops: with 20 runs of each version the limit would be about 3.5 points. A rise of the human intervention rate under 6.0 points can look like noise when it is spread over many cases. More runs find smaller rises: with 20 runs of each version the limit would be about 1.5 points.
Baseline: a receipt file that was given to this check; whether it is the right one was not checked; file SHA-256 4c05c7d25bc904ab1a15ffe2e8703d3c0b04c7d7b831590b2a3bc6be9d3e4a56; plan 374375e3 at commit b0b0b0b0; 5 runs, 5 completed, 0 failed.
Candidate: plan d291afba at commit c0c0c0c0, set golden set, lock 4bfa3ecc; 5 runs, 5 completed, 0 failed; file SHA-256 633a3afbb465e7fc89aeafd19908568a77583f81cfa8034663407c6183737a4a.
This check compared the claims in two receipt files under the locked rules. Nothing it tested was shown to be worse than the baseline by more than run-to-run noise and the tolerance. That is not proof that nothing got worse: read what the check could have seen. It treats the recorded runs as independent of each other. It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened. It cannot know whether the baseline was a fair one.
Exit code 0: passed.
```

The same check on a candidate that broke some cases blocks with exit 3 (`tests/vectors/gate-noise/broken-cases-only/`):

```text
$ tallylock gate v2.1.0.tallylock.json --baseline v2.0.0.tallylock.json --no-require-timestamp --human
TallyLock release check: blocked, worse.
pass rate: worse; candidate 80.7%, worst 76.7%; baseline 84.0%, worst 80.0%; tolerance 0.
cost per finished task: unclear; candidate 0.001240, worst 0.001304; baseline 0.001190, worst 0.001250; tolerance 0.
human intervention rate: not worse; candidate 0.0%, worst 0.0%; baseline 0.0%, worst 0.0%; tolerance 0.
Blocked (claim_worse): The pass rate fell from 84.0% to 80.7%. 3 of 30 cases passed every baseline run and no candidate run, more than chance explains: with nothing changed, that many show up at most 1 time in 10,000.
Warning (claim_unclear): The cost per finished task rose from 0.001190 to 0.001240 USD. This check cannot tell it from noise: with nothing changed, a rise this large shows up about 15 times in 100.
Broken cases (3). They passed every baseline run and no candidate run:
- case-001
- case-002
- case-003
2 cases failed every baseline run and passed every candidate run:
- case-004
- case-005
What this check could see: it would usually notice if 2 cases broke, out of the 22 that passed every baseline run, or if 1 case needed a human in every candidate run, out of the 30 that needed none in any baseline run, and a rise of the cost per finished task under 0.000170 USD would look like noise. A drop of the pass rate under 9.4 points can look like noise when it is spread over many cases. A rise of the human intervention rate under 6.0 points can look like noise when it is spread over many cases.
(trimmed)
Exit code 3: blocked.
```

A run that failed stays in its record, and so does a finished one that an outage hit. So when you run again with the same line, the check gives the same answer. If the cause was not your version, begin a new record: `tallylock run --new-record` with the rest of the line as before. For a failed run there is a second way, `--max-failed-runs 1`. The run is then left out of the numbers, and the answer says that it was. This needs 3 runs with results on each side. When no run gave results, or when half of the results or more are errors or missing, no option makes the check pass, because there is nothing to compare. A pull request check begins a new record each time, so there you run the workflow again.

An eval without a lock can be gated by its plain score. Let it print the score on a line of its own, in Python `print(f"tallylock: score={passed / total}")`. For each version, use `tallylock run --dataset FILE --repeat 5 -- YOUR_COMMAND` and `tallylock export PLAN --format receipt`; `tallylock score` shows the plan's ID. Then run `tallylock gate` with `--score-direction higher` or `lower`.

`--rule exact` brings back the 0.2 rule, where any drop blocks.

Read the first line of the answer, also when the check passed. `the baseline runs disagree with each other` means that a baseline run is far below the others and that without it the check would say `worse`. The text names the run. Look at it, or record the baseline again.

Every reason has a code and a severity (`block`, `warn` or `note`), listed in [the protocol](PROTOCOL.md#release-gate-step-3). Add `--json` for the `tallylock.release-gate.v2` report, `--summary-md FILE` for a GitHub job summary and `--comment-md FILE` for a short pull request comment.

## The ledger store

For releases, the action keeps every attempt in a branch of your repository, `tallylock-ledger`, so that a re-run cannot hide a bad one. In a public repository it stores each attempt redacted, without stdout, stderr or export files. In a private one it stores them in full. Checks of pull requests do not use the store.

`tallylock merge-ledger --from DIR --into DIR` merges ledger plans append only. The action uses it to restore the store before a run and to write it after, so a re-run of a failed check adds attempts instead of starting a fresh ledger. A changed, removed or reordered ledger line, or a changed or deleted stored file, exits 3 with `ledger_conflict` and writes nothing. `--redact` stores new attempts without their output files, and `--check` checks that a later store only adds to an earlier one:

```text
$ tallylock merge-ledger --from tree --into store --redact --human
Plan 58a7b62b: appended, 1 new attempt, stored redacted.
Merged append-only. Exit code 0.
$ tallylock merge-ledger --check --from store --into store-before --human
Plan 58a7b62b: appended, 1 new attempt, stored redacted.
Check passed: the later store only adds to the earlier one. Nothing was written.
```

A redacted plan still verifies and still exports the same receipt file, because a receipt file never holds stdout, stderr or exports unless you ask with `--with-outputs`, which a redacted plan refuses.

## Limits

- With nothing changed, independent runs and equally many on both sides, one comparison says `worse` at most 5 times in 100. The comparison with the last release is a second one, and so is every re-run ([the numbers](METHODS.md#when-is-a-new-result-worse)).
- A passed check can miss a small loss. The answer says how small ("A drop of less than 7.5 points can look like noise"), and [the tables](METHODS.md#how-many-runs-do-i-need) say how many runs find it.
- Losses smaller than noise add up over many merges. The comparison with the last release limits that, against this one release only.
- The receipt file of a pull request is made by a job that ran the pull request's code. It is only as honest as that code. Every comment says that the check ran it.
- TallyLock sees only the runs it recorded, and it cannot tell whether your eval measures the right thing ([what else it cannot tell you](METHODS.md#what-it-cannot-tell-you)).
- The action needs Linux runners and does not support GitHub Enterprise Server. Its README lists [its other limits](https://github.com/TriplePassLabs/tallylock-action#limits) and [what someone with write access can still do](https://github.com/TriplePassLabs/tallylock-action#security).
