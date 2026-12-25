# Quickstart

The [README](../README.md) shows the shortest way. This page has the details: what counts as a new version, how to stop a run, how to gate any eval, and what is different on a Mac.

## Install

```sh
pipx install tallylock
tallylock demo
tallylock doctor
```

`uv tool install tallylock` works as well. `demo` shows the whole flow on a toy eval, offline, in about 10 seconds. `doctor` checks the Python version, the PATH and the packaged data. It writes nothing and uses no network.

TallyLock runs on Linux and macOS (Apple silicon) with Python 3.11 to 3.14. Intel Macs are not tested. On Windows, use WSL. Every version on PyPI is published with trusted publishing and signed provenance.

[On a Mac](#on-a-mac) lists what is different there. To review the package first, or to install it without a network, see [Install a wheel](#install-a-wheel). To freeze a folder of results without git, see [Seal a folder of results](#seal-a-folder-of-results).

## Record every run and get the real score

Inside a git repository, put `tallylock run --` in front of your eval command. Print a line like `tallylock: score=0.74` from your eval so TallyLock can read the score. Write `{seed}` where your command takes a seed: TallyLock fills in the attempt number and also sets `TALLYLOCK_SEED`. TallyLock's own options, such as `--repeat`, stand in front of the `--`.

Your command starts in the top folder of the repository, wherever you stand, so write its paths from there: `python evals/eval.py`. If the eval must run in its own folder, let a shell go there first: `tallylock run -- sh -c 'cd evals && python eval.py'`. The paths in TallyLock's own options, such as `--lock` and `--import`, count from where you stand.

```sh
tallylock run --repeat 5 --config eval.cfg -- python eval.py --seed {seed}
tallylock score
tallylock check "PASTE THE CLAIM LINE HERE"
```

`score` prints the best score, the real score (the mean of completed runs with a 95% range) and a claim line: one line with the numbers and the count of runs behind them, to paste into a paper or README. Failed runs are counted and shown, never averaged in: they have no score. All runs of one version of your code, command and config are a plan. Each change of one of them starts a new plan, and older plans stay visible: `tallylock score --all` lists them with their commands and scores, and `tallylock score PLAN_ID` shows one of them. `check` recomputes every number in a claim line from the recorded runs. It needs the folder `.tallylock`, so commit that folder if you want others to check your line. It holds everything that your eval printed. If that must stay private, give them a receipt file: `tallylock export PLAN --format receipt` leaves the printed output out, and `tallylock verify FILE` checks it anywhere. `export` says what a reader of the file can still read, such as your command and the names of your cases. See [the method](METHODS.md) for what the real score does and does not tell you.

A finished run without a score line gets a warning. It names the line in your output that looks like a score, if there is one, and shows the exact line to print. With `--repeat` it comes after the first run, so that you can stop before the others. For promptfoo, Inspect AI and DeepEval the warning says something else: TallyLock reads their results files, so no score line is needed. It shows the two commands.

### What makes a new version

A version is the commit, your uncommitted changes in files that git tracks, the command, and the files you name with `--config`. TallyLock cannot know what else your eval reads. So `run` names what can change without a new version, before the first run and once more at the end:

- A file of your command that is not in git. Commit it, or name it with `--config`.
- A text file that is not in git and that changed after the last run of this version, such as a prompt that `.gitignore` lists. If your eval reads it, stop, and run again with `--config prompt.yaml`.
- Changes that you have not committed. They do make a new version, but it is known only by their hash, and no commit shows what they were.

Do not name a file with secrets, such as `.env`, with `--config`. A receipt holds the SHA-256 of every file that you name, and a short secret can be guessed from it. If your eval reads the model or another setting from such a file, keep that setting in a file of its own and name that one. `run` warns when you name a file whose name starts with `.env` or has `secret` or `credential` in it.

Left out are files that an eval or TallyLock wrote, files that you gave in an option, and folders that git ignores as a whole, such as `.venv`. The list is a help and no proof. It goes by the times of the files and looks at 5,000 of them at most. It never stops a run.

In the JSON report of `run` this is `unversioned`. `command` and `changed` hold the names, at most 20 of the changed ones, and `changed_count` is their number. `uncommitted` stands for the last point. `complete` is false when git took more than 5 seconds or there were too many files to look at.

### What comes from the environment

TallyLock records the command and the code, not the variables of your shell. When your eval reads its model from a variable such as `SUPPORT_MODEL`, two versions can stand in one record. So when a record starts, `run` names such variables and says where they are read. Put the value into the command, and every value gets a record of its own:

```sh
tallylock run --repeat 5 -- env SUPPORT_MODEL=small python eval.py
```

The command is part of every receipt, so never put a secret there.

When the value changes between two runs of a record, `run` says so before the next run and at the end, and `tallylock score` says it too. For this TallyLock keeps a fingerprint of the value in `.tallylock/local`, never the value itself. Who can read that folder can still test a guess, because the right value has the same fingerprint. Nothing is stopped.

- **What it sees:** variables with `MODEL`, `PROVIDER`, `TEMPERATURE`, `PROMPT` or `VARIANT` in their name, written as `os.environ["X"]`, `os.environ.get("X")`, `os.getenv("X")`, `process.env.X` or, for promptfoo, `{{env.X}}`. It looks into the files that the command names and the code files beside them, at most 200 files of up to 1 MB. A name that looks like a secret, such as one with `KEY` or `TOKEN`, is left out.
- **What it does not see:** a module in another folder, a settings class, a `.env` file that a library reads, a shell script that uses `$X`, and the `env:` of a workflow.

In the JSON report of `run` this is `environment`, with `name`, `path` and `line`. `changed_after` is the run after which the value was first another one, or null.

A record can also go on after a long time. When its last run is more than a day old, `run` says when that was, because the model behind an API can change while the code stays the same. [`--new-record`](#begin-again-after-a-bad-run) starts a new one.

### Timestamps

Every ledger head gets its own stamps: a token from each of two RFC 3161 services, and one OpenTimestamps proof from four calendars. Each service is asked in the background while the next run works, one request at a time, newest head first. Every token is checked before it is written. After the last run, `run` waits for the stamps still on the way, 30 seconds at most in all. `--wait SECONDS` sets another limit, from 1 to 600. With `--wait 10`, a service that does not answer costs a CI job 10 seconds and not 30, and every stamp that comes in time is kept. Press Ctrl-C to stop waiting at once: every finished run is already recorded.

A stamp that did not arrive is pending. The JSON report says `pending`, and the plan folder holds a small list, `stamps-pending.json`, of the service names still missing. `tallylock refresh` asks those again and removes the list when it is done. It asks for no timestamp for a record that was made with `--no-anchor`, and names it. `tallylock refresh --plan ID` asks for one for the last run of that record. If you named your own services with `run --tsa URL`, name them again: `tallylock refresh --tsa URL`. `refresh` waits up to 120 seconds for the missing stamps of a plan. With `--wait SECONDS`, everything it asks for one plan shares that time. Text output says which ones are missing. The list never holds an address, because it may be committed with the plan. A newer head covers every head before it, so one missing stamp does not break the record. When a service never answers, you can go without its stamp: delete `stamps-pending.json` in the plan's folder, and the reminder stops. No score depends on it, but `tallylock gate` asks for a timestamp unless you pass `--no-require-timestamp`.

TallyLock asks these services directly. It does not use the variables `HTTP_PROXY` and `HTTPS_PROXY`. Where every request has to go through a proxy, no stamp arrives, but the runs are recorded and compared all the same. `--wait 1` keeps such a run from waiting. Later, `tallylock refresh` gets the stamps, in the same repository and from a network without a proxy. If you do without timestamps, use `--no-anchor` for the runs and `--no-require-timestamp` for `tallylock gate`.

With `--no-anchor` alone, nobody is asked. The run stays checkable, but nothing outside your computer shows when it happened. Add `--tsa URL` to ask only a service of your own.

### Stopping a run

Press Ctrl-C, or send TallyLock SIGTERM or SIGHUP. Your command and everything it started get the same signal and 5 seconds to finish. Then what is left is killed. A second signal skips the wait if it comes at least one second after the first. The first one is acted on at once, so pressing Ctrl-C twice quickly does no harm.

The attempt is recorded as `aborted`, with what it printed so far. It counts like a failed run. An `--outputs` folder is not stored for it. With `--repeat`, the last line says how many runs were not started and how to do them. The exit code is 128 plus the signal number: 130 for Ctrl-C, 143 for SIGTERM. If the signal comes while a finished run is being recorded, TallyLock records it first and then stops.

After the last run, TallyLock only waits for timestamps. Ctrl-C ends that wait, and every run stays on record as it was. To wait less every time, use [`--wait SECONDS`](#timestamps).

In a terminal, Ctrl-C goes to your command directly, as with any program. TallyLock passes it on only if the command still runs 2 seconds later. If the command changed the settings of the terminal, for example switched the echo off, TallyLock puts them back.

A program that your command started may outlive it and hold its output open. TallyLock waits for that program, and says so after about 10 seconds. Ctrl-C ends the wait and records the run as `aborted`.

`kill -9` on TallyLock cannot be passed on, so your command keeps running. The attempt still counts: the next `tallylock run` of the plan, or `tallylock refresh`, records it as `aborted`. Until then `tallylock score` says that it is missing, and `tallylock export` refuses to write the plan out.

### When something cannot be stored

Once your command has run, its attempt goes on record. If the `--outputs` folder holds something a receipt cannot hold, the attempt is recorded as failed with the reason `outputs refused`, the report says which file and why, and `run` exits with 3. A link, an unreadable file, a name with a backslash or a colon, and a name whose accents are separate characters (Unicode NFD) are examples. What the command printed is kept, and nothing from the folder is. If a full disk or a similar failure stops even that, the error says so, and the next run records the attempt as `aborted`.

### On a Mac

- Install with `pipx install tallylock` or `uv tool install tallylock`. Homebrew's Python refuses a plain `pip install`, and the `python3` that comes with macOS is 3.9, which is too old.
- `git` comes with Apple's command line tools. If it is missing, run `xcode-select --install`.
- Writes are flushed to the drive itself (`F_FULLFSYNC`), as they are on Linux. A drive or network volume without that call gets a plain `fsync`.
- The Finder writes a `.DS_Store` file into folders it has shown. `run --outputs` leaves those files out. If you open a recorded run's folder in the Finder, checks of that run fail and say why. Delete the file and check again: `find .tallylock -name .DS_Store -delete`.
- macOS treats `A.txt` and `a.txt` as one file. A receipt never holds two names that differ only by case, on any system.
- Some Mac programs write accented names in a split form (NFD). TallyLock refuses such a name instead of renaming it. Rename the file, or let your eval write plain names.
- To pass a run to someone else, send the single file from `tallylock export PLAN --format receipt`, not a folder. Mac archives can add hidden `._` files, and a folder with extra files does not verify.

## Gate any eval

Have your eval write one line for each test case:

```python
import json

with open("results.jsonl", "w") as out:
    for case in cases:
        answer = ask_my_model(case["question"])
        out.write(json.dumps({"case": case["id"], "pass": answer == case["expected"]}) + "\n")
```

Run it once and lock the case names. The lock is a file that says which cases count and which value is a pass. Put `results.jsonl` in `.gitignore`, commit the lock, then record five runs. `score` shows the ID of the plan for `export`:

```sh
python eval.py
tallylock lock new --profile cases-jsonl-v1 --cases-from results.jsonl --name "my cases" --out lock.json
git add eval.py lock.json && git commit -m "Lock the cases"
tallylock run --lock lock.json --import cases-jsonl-v1:results.jsonl --repeat 5 -- python eval.py
tallylock score
tallylock export PLAN --format receipt --out before.tallylock.json
```

After a change, commit it, record the new version the same way, and compare the two receipt files:

```sh
tallylock run --lock lock.json --import cases-jsonl-v1:results.jsonl --repeat 5 -- python eval.py
tallylock score
tallylock export PLAN --format receipt --out after.tallylock.json
tallylock gate after.tallylock.json --baseline before.tallylock.json
```

Exit code 0 means not worse, and 3 means blocked. The gate says whether the change is more than run-to-run noise. It names the cases that broke, which passed every run of the old version and none of the new one. When the pass rate fell, it also names those that passed less often. Scores instead of `pass`, costs and the other fields: [IMPORTS.md](IMPORTS.md#any-eval-cases-jsonl-v1).

An eval that has only a score, and no cases, needs no lock. Export both versions, and say which way is better: `tallylock gate after.tallylock.json --baseline before.tallylock.json --score-direction higher`. Give your test set to every run with `--dataset FILE`. Then the gate sees when it changed, and blocks. With a lock it only warns, because the lock says which cases count.

What to use when you have two versions:

| You have | Use |
|---|---|
| Two plans in this repository, recorded with a lock | `tallylock compare OLD_ID NEW_ID --claims` |
| Two plans in this repository with a score only | `tallylock compare OLD_ID NEW_ID` |
| Two receipt files, or a script that must stop when the new version is worse | `tallylock gate NEW.json --baseline OLD.json` |
| A pull request on GitHub | [the Action](RELEASE_CHECK.md), with a workflow for [promptfoo](https://github.com/TriplePassLabs/tallylock-action/blob/v2/EVAL_TOOLS.md#promptfoo), [Inspect AI](https://github.com/TriplePassLabs/tallylock-action/blob/v2/EVAL_TOOLS.md#inspect-ai) and [DeepEval](https://github.com/TriplePassLabs/tallylock-action/blob/v2/EVAL_TOOLS.md#deepeval) |

`tallylock score --all` shows the IDs, when each record last ran, and the title of its commit. Records with another lock stand in a group of their own, because their scores count other cases. It ends with a ready `compare` command when git shows which of two versions is the older one. A commit works in place of an ID too, as in `tallylock compare 1a2b3c4 5e6f7a8 --claims`, when exactly one record was made from it without changes.

`compare` without `--claims` only informs: its exit code is 0 whatever the scores say, and it prints the `gate` command that fits the two plans. `gate` also blocks for reasons that `compare` does not look at, such as a failed run, changes that were not committed, or a missing timestamp.

To compare two models, name the model in the command: `python eval.py --model small` and `python eval.py --model large` make two plans. The gate of plain scores blocks when the commands differ, because the two scores may not measure the same thing. If the model is the difference that you want to see, add `--on-command-change accept`.

### When your cases change

Add as many cases as you like: run the eval once, and write a new lock beside the old one.

```sh
python eval.py
tallylock lock new --profile cases-jsonl-v1 --cases-from results.jsonl --name "my cases" --out lock-2.json
```

If the lock has to keep its name, because a workflow names it, write `--out lock.json --replace`. That writes over a lock, and over no other file, and says which cases are gone and which are new.

Record the next version with the new lock, and compare it with the receipt you have. The gate compares the old cases, and says how many are new and how often they passed.

A case that is gone or renamed blocks the gate, because leaving a case out can hide a drop. If you meant it, record the old version again with the new eval: keep the new test cases and the new lock, put back only what you are testing (the old prompt, model or code), and run it. With the prompt and the test cases in two files:

```sh
git checkout OLD_COMMIT -- prompt.txt
tallylock run --repeat 5 --lock lock-2.json --import cases-jsonl-v1:results.jsonl -- python eval.py
git checkout HEAD -- prompt.txt
```

If both are in one file, such as a promptfoo config, change only the prompt back by hand. Do not check out the whole old commit: it asks the old questions.

Or let the change pass without a comparison. The gate that blocks prints the option for that: `--on-lock-change accept:` with the digest of the new lock. It accepts this lock and no other.

Without a new lock, a case that you took out of the eval counts as failed. `run` and the gate say that it has no result.

## Import results from your eval tool

For [promptfoo](IMPORTS.md#promptfoo-promptfoo-results-v1), [Inspect AI](IMPORTS.md#inspect-ai-inspect-log-v1) and [DeepEval](IMPORTS.md#deepeval-deepeval-test-run-v2), the whole way from the first run to the answer is on another page, ready to copy. On GitHub, the action checks every pull request, with a workflow for [promptfoo](https://github.com/TriplePassLabs/tallylock-action/blob/v2/EVAL_TOOLS.md#promptfoo), [Inspect AI](https://github.com/TriplePassLabs/tallylock-action/blob/v2/EVAL_TOOLS.md#inspect-ai) and [DeepEval](https://github.com/TriplePassLabs/tallylock-action/blob/v2/EVAL_TOOLS.md#deepeval).

Phoenix, LangSmith, Braintrust and OpenTelemetry exports can be recorded as attempts too. Lock the regression set and its rules first, then record each export. With a DeepEval file, a cost rule and an intervention rule it looks like this:

```sh
tallylock lock new --profile deepeval-test-run-v2 --cases-from exports/test_run_llm.json --name "arith regression set" --cost rules/cost.json --interventions rules/interventions.json --out lock.json
tallylock import deepeval-test-run-v2 exports/test_run_llm.json --lock lock.json --check
tallylock import deepeval-test-run-v2 exports/test_run_llm.json --lock lock.json
tallylock run --lock lock.json --import deepeval-test-run-v2:.deepeval/.latest_run_full.json -- sh eval.sh
tallylock score
tallylock check "PASTE THE CLAIM SET HERE"
tallylock compare BASELINE.tallylock.json CANDIDATE.tallylock.json --claims
```

With `--check`, `import` tries the file and records nothing. `run --import` runs your eval first and then records its export; use it when you can. `score` prints the claim lines for the pass rate, the cost and the interventions. `compare --claims` says whether any of them got worse.

`lock new` freezes the case IDs, the pass rule, the cost rule and the intervention rule. The lock is part of the plan, so a new lock is a new plan. Every locked case counts: a case missing from an export is not passed, has unknown cost and counts as needing a human. `run` and `import` name such cases in a warning. A broken or replayed export is recorded as a failed attempt. `score` prints the claim set after the classic line. `compare --claims` exits 0 only when every claim is `not_worse`. TallyLock checks that each export was committed with its attempt and that the claim math is right. It does not check that the tool's numbers are true. Rule files, profiles and real output for every tool: [IMPORTS.md](IMPORTS.md).

## Publish a result

The last runs of a plan can be cut off before a receipt is given away, and the file cannot show that. It only says how many runs the plan allows, and that is 100 if you do not set it. So for every result that you publish, let the plan allow exactly the runs that you make:

```sh
tallylock run --repeat 5 --max-attempts 5 -- python eval.py
tallylock export PLAN_ID --format receipt --out new.json
tallylock verify new.json
```

The answer then opens with "All 5 runs of this record are here". A receipt with fewer runs says that later ones may have been left out.

A failed run takes one of the five places and stays in the record. When fewer places are left than the runs you ask for, `run` makes those that fit and says so. When none is left, it starts nothing.

### Begin again after a bad run

A crash, an outage or a typo stays in the record, and that is the point of a record. But it does not have to spoil the next five runs:

```sh
tallylock run --new-record --repeat 5 --max-attempts 5 -- python eval.py
```

`--new-record` starts a new record for the same code and command. The old one stays, with its number and its runs. The next `tallylock run` without the option adds to the new one. Use one version of TallyLock for this: 0.3.5 in the same folder adds such a run to the first record of a version, and 0.3.6 to the newest. The receipt says which number this record has in its folder, and `score`, `export` and `share` say how many records of this code and command the folder holds. For exports that you import, `tallylock import --new-record` does the same. An export that an older record of the same version holds already is refused there too.

A new commit, another command, another lock or another `--max-attempts` starts a new record by itself.

TallyLock deletes nothing. A record is the folder `.tallylock/plans/ID`, with the whole ID that `tallylock score --json` prints. When you delete one, the others keep their numbers, so there is a gap, and that is right. A small file in `.tallylock/local` remembers the number of the deleted one, so that no new record gets it. A line to paste from a folder with a gap still has the right numbers, but `tallylock check` says that the count of records differs.

When `.tallylock` is not in git, a fresh clone starts at number 1 again. TallyLock cannot see the records of another folder, and a receipt does not show them.

[Share a result people can check](../README.md#share-a-result-people-can-check) has the link and the badge.

## In a team

Keep the eval, its test cases and `lock.json` in git, and leave the folder `.tallylock` out of it. The folder holds everything that your runs printed. And a commit with new runs in it is a new commit, so TallyLock would take your next run for a new version. What you give to others is a receipt file. It holds one record, which is a version with its runs:

```sh
tallylock score --all
tallylock export RECORD_ID --format receipt --label-title "Support assistant, shorter prompt, recorded by Ana" --out ana.tallylock.json
```

`score --all` shows the IDs of your records. TallyLock records no names of people, so the title is the place to say who made the runs. It is free text, and no check covers it.

Somebody else compares that file with a record of their own, the version from before first:

```sh
tallylock compare ana.tallylock.json RECORD_ID --claims
```

Both need the same lock, which is why `lock.json` is in git. Without a lock there are no cases to compare, only scores. Then export both records, and let `tallylock gate NEW.json --baseline OLD.json --score-direction higher` compare the two files. Anyone without TallyLock can open both files on the [check page](https://triplepasslabs.com/tallylock/verify/).

In place of an ID you can write a commit, with 7 characters or more. TallyLock takes it when exactly one record was made from that commit without uncommitted changes. Otherwise it lists the records of that commit.

**Which version was the best?** `tallylock score --all` lists your records, those with the same lock in one group. Only numbers of one group can be compared. The best number can also be luck, so ask `compare` about the two that matter to you.

**Two folders into one.** `tallylock merge-ledger --from THEIR_REPO --into MY_REPO` adds their records to yours. Both are folders that hold a `.tallylock`. Your own records stay as they are, and doing it twice changes nothing. Two records of the same version stay two: no command moves runs from one into the other.

It refuses with `ledger_conflict`, and writes nothing, when one record is in both folders with different runs. That happens when a folder was copied and both copies went on with that record. The two copies cannot be put together, and they cannot be compared with each other. Take the other records one at a time: `tallylock export RECORD_ID --out one` in their folder, then `tallylock merge-ledger --from one --into MY_REPO`.

**When `.tallylock` is in git all the same,** make all runs of a version before you commit them. Two people who record the same version get a record each, and git brings the two together without a conflict. Do not use `merge-ledger` between such clones: a record that grows after it was copied is a conflict in git.

To delete an old record, see [Begin again after a bad run](#begin-again-after-a-bad-run).

## Check timestamps, compare results and publish a board

| Command | What it does |
|---|---|
| `tallylock verify RECEIPT --online --save-evidence evidence.json` | Asks two public services for the Bitcoin blocks and checks their work here |
| `tallylock verify RECEIPT --evidence evidence.json` | Checks the saved evidence again, offline |
| `tallylock run --setup setup.json --repeat 5 -- python eval.py --seed {seed}` | Records the dataset, harness, model and decoding settings with the runs |
| `tallylock compare OLD_PLAN NEW_PLAN` | Same setup? Is the gap just noise? It informs and never blocks |
| `tallylock refresh` | Finishes pending timestamps |
| `tallylock export PLAN --out bundle/` | One plan in a folder that verifies on its own |
| `tallylock registry add registry/ bundle/ PLAN --title "My eval" --trust declared --submitted-by me` | Verifies a plan and adds it to a registry folder |
| `tallylock board registry/ --out site/` | A static Receipts Board page. [Your own words for it](PROTOCOL.md#the-words-of-a-board) |
| `tallylock adapters import inspect logs/run.eval` | Inspect AI logs as declared attempts |
| `tallylock export PLAN --format intoto --out statement.json` | A statement to sign with cosign attest-blob |

Anyone can write an evidence file, so a saved one counts only the block headers it carries and only for blocks from height 840,000 on. Check a receipt someone else sent you with `--online`.

`--online` checks the block that holds your timestamp and the 100 blocks after it against the real difficulty of the network, and requires two public services to agree. It does not validate full network consensus. A setup file records the dataset, harness, model and decoding settings so `compare` can tell whether two results are comparable. The board shows every run that is in the receipt, failed ones too. A reader does not know your benchmark: put one plain sentence about it into `registry/benchmarks.json`, and the board shows it under the title ([its form](PROTOCOL.md#registry-entries-as-receipt-files-spec-part-6)). When the registry is a public repository on GitHub, commit and push the entries before you build the board: then "Check it in your browser" opens each receipt already checked. A plan with a lock appears with its pass rate, next to other plans under the same lock. Plans are ranked only when they also recorded the same settings, so give a setup file to every plan you want to rank. Bundles include the full output of every run: read them before you publish. See [COMPARISON.md](COMPARISON.md) for how TallyLock relates to other tools and [RECEIPT_REQUEST.md](RECEIPT_REQUEST.md) for text reviewers can paste into a review. `tallylock capabilities` lists every command for AI assistants, and `tallylock agent-guide` prints their guide.

## Install a wheel

Select a supported interpreter explicitly. The system default may be older or newer. On Ubuntu or Debian, install the matching venv package first. For example, Ubuntu 24.04 users selecting Python 3.12 need `python3.12-venv`:

```sh
sudo apt install python3.12-venv
```

This installs venv support for that interpreter. It does not replace the system Python or install TallyLock into it. See the [Ubuntu Python setup guide](https://ubuntu.com/developers/docs/howto/python-setup/) and the [Ubuntu `python3.12-venv` package record](https://packages.ubuntu.com/noble/python3.12-venv) for the matching-package relationship.

With a supported interpreter and its venv support, create an isolated environment and install the reviewed wheel:

```sh
/usr/bin/python3.12 -m venv .venv-tallylock
. .venv-tallylock/bin/activate
python -m pip install /absolute/path/to/tallylock-0.3.11-py3-none-any.whl
tallylock --version
```

If [`uv`](https://docs.astral.sh/uv/pip/environments/) is already installed, it is an optional fallback, not a TallyLock runtime dependency. It can create an environment without `ensurepip`, then install the wheel without needing `pip` inside that environment:

```sh
uv venv --python /absolute/path/to/supported/python .venv-tallylock
uv pip install --python .venv-tallylock/bin/python /absolute/path/to/tallylock-0.3.11-py3-none-any.whl
uv pip check --python .venv-tallylock/bin/python
. .venv-tallylock/bin/activate
tallylock --version
```

The console command works after activation even if the environment has no `pip` command. Do not use `sudo pip`.

Alternatively install a reviewed source checkout with `python -m pip install /absolute/path/to/tallylock`. Installation may fetch dependencies. A fully offline installation needs a separately prepared wheelhouse containing TallyLock and all dependencies, then `python -m pip install --no-index --find-links /absolute/path/to/wheelhouse tallylock==0.3.11`.

## Seal a folder of results

This is the older half of TallyLock. It freezes any folder of finished results in a receipt folder, without git and without running a command.

Try it in a new folder, outside of any repository. It uses no model, API key or private service. `python -m tallylock` can replace `tallylock` in every command.

```sh
mkdir my-receipt-demo
cd my-receipt-demo
tallylock --version
tallylock init --out manifest.json --name "Ordinary output demo"
```

`init` writes a fresh nonce and editable manifest. Review and edit its model, dataset, harness, attempts and budgets before freezing it. This demo keeps the explicit unspecified/self-declared values. `init` does not preregister anything or execute an evaluation.

```sh
tallylock pre-register manifest.json --receipt receipt
mkdir outputs
printf 'ordinary external output\n' > outputs/result.txt
tallylock seal receipt --artifacts outputs
tallylock inspect receipt
tallylock verify receipt
```

`receipt` is created as a single final directory in its existing parent. Output parents must already exist. `seal` snapshots the external outputs without rewriting them. Reports contain `registration_id` and, after sealing, `receipt_id`. `inspect` is a bounded local presentation and explicitly performs no verification.

Verification checks the copied files under `receipt/artifacts`, not the original `outputs` directory. Editing the original outputs after sealing does not invalidate the receipt; editing its frozen copy does. The retained root `.prove/staging` files are producer recovery checkpoints. They are unnecessary in a read-only sharing copy. See [integration guidance](INTEGRATION.md) for disk usage, portable contents and retrospective sealing of existing results.

Plain `verify` returns 0 here, checking frozen artifacts and records. The report says the timestamp was not checked (`timestamp_checked` is false in JSON). Output is a short summary on a terminal and one JSON line when piped; `--human` and `--json` force either. When a command cannot do its work and its report is JSON, the reason also goes to standard error, as one line of plain text. A failed run or a receipt that does not pass is an answer, and stands in the report alone. No score was selected, so scoring is `unavailable`. Explicit recorded-only scores remain `recorded_only`; their meaning or accuracy is not recomputed. Verification does not establish honest execution or model identity.

```sh
tallylock proof create receipt --index 0 --out inclusion.json --without-proofs
tallylock verify --inclusion inclusion.json --offline --policy integrity-only
```

The inclusion package is self-contained, including after the original receipt disappears. It proves only the selected record's membership in the ordered tree. It does not scan artifacts or verify the entire history or scoring. Keep outputs outside the receipt. TallyLock rejects destinations within the operated receipt, including aliases. Immutable output files never overwrite an existing file; choose a fresh filename for another package.

```sh
tallylock verify receipt --offline --policy anchored
```

This intentionally returns 3, insufficient evidence: the strict `anchored` policy requires anchored evidence. No timestamp was requested. With no `--policy`, `verify` runs the anchored check only when you pass `--chain-cache`, and otherwise checks integrity and reports the timestamp as not checked. `--offline` makes the existing behavior explicit; verification always stays offline. Under `--policy integrity-only`, even an explicitly named chain cache is ignored without opening it.

Optional timestamping is a separate network action:

```sh
tallylock anchor receipt
tallylock upgrade receipt
tallylock verify receipt --chain-cache independently-selected-chain.json --offline
```

The last command requires an independently selected local `prove.chain.v1` cache with matching headers and at least six confirmations by default. `--min-confirmations N` selects a positive threshold. TallyLock never obtains that cache implicitly. Pending proofs, submission and an attestation's presence do not establish completed anchoring. Header time is not trusted execution time. Cache freshness and external provenance remain your responsibility.

`pre-register ... --anchor ots` and `seal ... --anchor ots` finish locally before timestamping. If that phase fails or is interrupted, reports retain completed local state and IDs with `anchor_action` failed/interrupted. Retry with `anchor`/`upgrade`; no reseal or original outputs are required. `recover-seal` is for an interrupted local checkpoint. `recover-lock --observed-sha256 SHA` requires the exact observed abandoned lock digest. Neither runs automatically.

Read static generic examples from the installed package without repository files:

```python
from importlib.resources import files

basic = files("tallylock").joinpath("data/examples/basic")
manifest_bytes = basic.joinpath("manifest.json").read_bytes()
metrics_bytes = basic.joinpath("outputs/metrics.json").read_bytes()
```

The static manifest has a fixed demonstration nonce. Use `tallylock init` for real registrations.
