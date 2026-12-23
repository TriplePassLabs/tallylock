# Changelog

Dates are UTC. Every version is on [PyPI](https://pypi.org/project/tallylock/#history) with signed provenance.

## 0.3.4 (not released yet)

- **The answer says how small a drop it could have seen, also with cases.** It named only how many cases would have to break outright, and with 5 or 50 runs a side the sentence was the same. Now it also says "A drop of the pass rate under 0.114 can look like noise when it is spread over many cases", names the drop of this comparison beside it, and says how small the number gets with four times as many runs. The same for the human intervention rate and for a plain score. [How many runs do I need?](docs/METHODS.md#how-many-runs-do-i-need) has tables for it.
- **Errors no longer look like wrong answers.** When a key is wrong or the service is down, every result is an error and counts as failed. `gate` and `compare --claims` named broken cases and did not say why. Now a warning stands right under the answer when a tenth of a side's results or more are errors, also when they are in the baseline, where they can make a worse version look better. Beside the names stands "an error or no result in every candidate run", and a case that had only errors before no longer counts as one that failed and was fixed. The report has the reason `errors` and new fields.
- **A changed dataset file is named.** A lock fixes which cases count, not what stands in your dataset file or in the config of your eval tool. With an easier check there, a worse version came out as "passed, better". When you record the file with `tallylock run --dataset FILE`, `gate` and `compare --claims` now warn right under the answer that it is not the same on both sides. The answer stays the same.
- **The advice after a changed test case gives a fair comparison.** It said to run the old commit with the new lock. That commit asks the old question, so the changed case failed there and a real drop looked like progress. Now it says to keep the new test cases and the new lock, and to put back only what you are testing: the old prompt, model or code.
- **`--min-detectable` says what it is.** It is the share of the cases that may break outright without the check usually noticing. The help called it the largest loss that you accept missing, but a loss that is spread over many cases takes more runs. "Record at least 7 runs a side" now says what those runs are for.
- **The pull request comment shows which cases moved.** One closed line at the end opens the cases that passed less often and more often and that the comment does not name above, up to 10 each, with their counts. On the terminal, `better` now lists the cases that passed more often.
- **The note about equal runs comes only when it can mean something.** That is when nothing changed and every new run gave the results of a baseline run. The JSON report has it as before.
- **What blocks stands first.** With a tolerance, a comment could say "worse, check blocked", and then begin with a reason that "is a warning and not a block". The report keeps its order.
- **The check page has the changes of `gate` and `verify` too.** A comparison there says how small a drop it could have seen, warns when many results are errors or when the dataset file is another one, and names the cases that passed more often beside those that passed less often. When the locks differ, it says what to record. It said "though other cases improved" also where nothing improved and the drop was only inside the tolerance. When a block server limits how often you may ask, it says that.
- The gate no longer says that it would notice a broken case when no case passed every baseline run.
- `--rule exact` has none of this and stays as it was.
- No verdict and no exit code changes. The new reasons `errors` and `dataset_changed` are only warnings.
- **You are told what others can read in a receipt.** A promptfoo test without a description is named after its variables, which are often a customer's own words. Such names stand in the lock and in every receipt file, and nobody said so. Now `lock new` warns about them, shows one, and says how to give the tests other names. `export` and `share` say what a reader of the file can read: the names of the cases, the results, the command, the names of your files and the title. They also say what is not in it.
- **`run --repeat 5` stops when run 1 shows that no run can work.** When no result named a case of the lock, all five runs were made and paid for, and all five failed. Now TallyLock stops after the first, says why, and shows one name of the file and one of the lock. It does the same when your command succeeded and left no file at the `--import` path, and when the file is not of the format you named. When your command itself fails, the other runs still start, because the next one can be different. An exit code that only says that a test failed, such as promptfoo's 100, is no such failure.
- **promptfoo, Inspect AI and DeepEval are recognised.** `tallylock run -- promptfoo eval` called good runs failed, because promptfoo ends with exit code 100 when not every test passed. Without that code, TallyLock advised a score line made from the number of passed tests. Now it says that it reads the results file of these tools, and shows the two commands for it, after the first run and in `tallylock score`. An imported run that ends with 100 counts as finished, as before, and the summary now says what the 100 means.
- **`import` asks when the results are older than the commit.** Five files of the day before, made with the old prompt, were recorded as runs of today's commit, and nobody was told. Now a note says when the eval started and when the commit was made, and asks whether the results are of this version. The time comes from the file where the format has one, and else from the time the file was last changed. Nothing else changes, and `import --check` asks before anything is recorded.
- **Errors are named when they are many.** With a wrong key, 42 of 42 results were errors, and `run` said "3 finished, 0 failed". From a tenth of the results on, `run` and `import` now end with a warning: how many are errors, that they count as failed, and where to look. With `--repeat` it also comes after the first run.
- **A wrong name for a format gets the list.** `lock new --profile promptfoo` said that the value "is missing or cannot be used". Now it names the formats, and the one that was probably meant. `--import` does the same, and so does every other option with a fixed list. `import --check` counts errors too; it said "0 of 14 cases passing ()".
- **Names look like names.** `{"question"\x3a"I forgot my password"}` is `{"question":"I forgot my password"}` now.
- **A block server that limits you is not called broken.** `--online` asks two public servers for Bitcoin block headers. When one of them had enough of your questions, the text said "is still failing after 3 attempts", which sounds like an outage. Now it says "limits how often you may ask, and refused. Try again later." For a receipt folder, `verify --online` gave only "https" as the reason. Now it gives the whole sentence.

## 0.3.3 (2026-12-23)

- **A case without a result is no longer only called broken.** When you take a case out of the eval and keep the old lock, it counts as failed, as before. Now `run` and `import` name it and say what to do, and `gate` and `compare --claims` say "no result in any candidate run" beside its name. They also say to check first whether anything else got worse, because a new lock would hide it. The JSON report has a new field for such cases, `no_result`.
- **`compare` says when `gate` would block the new version.** `compare` could say "tied" for a version that `gate` then blocks. `gate` asks only whether the new version is worse, and that takes less evidence. Or the runs differ too much to say that the score held. Now `compare` says so. It also says how often chance alone gives a gap this large, where it used to say "about 1 of 20" for every gap.
- **The advice after a first, a changed or a dropped lock says what to do.** To compare, record the old version again with the new lock, and the text says how. Or let the change pass without a comparison. The option is spelled as you type it, and as the action takes it.
- **`verify` says near the top that nobody checked the label.** Title and submitter are free text, no hash covers them, and the line about it came last. Now it stands right after the numbers.
- **A fresh Bitcoin proof no longer looks like a failed one.** `verify --online` on a new receipt says in its second line that the proof is not finished yet, and that this is normal for some hours. The exit code stays 3.
- **The check page does the same.** It marks a case without a result, shows the label right under the claim, and does not let a fresh Bitcoin proof look like a failed one. It also tells a file that is no receipt file from a damaged one.
- **Errors say where and what.** A broken line in a results file is named: "Line 2 is not valid JSON". A file that is no receipt file is called that, and the text says which command writes one. It used to read as if somebody had changed a receipt. And when a command cannot do its work while its report goes to a pipe as JSON, the reason also goes to standard error, as one line of plain text.
- **`tallylock score PLAN_ID` shows one plan.** The first characters of the ID are enough, as for `compare`. `--plan` still works.
- **`gate` says less on the terminal.** Lines that say nothing are gone, and what the answer rests on is one short paragraph at the end. Equal runs are named in plain words, with what to check. A list that ends in "and 2 more" says how to see the rest. The JSON report and the summary have everything, as before.
- **Two scored runs get no range any more.** For 0.9 and 0.1 `score` said "0.500 ± 5.083". Now it says that two runs are too few to tell how far the score moves. The claim line keeps its format.
- **A timestamp that never comes can be let go.** After a refresh, and with a service of your own, the reminder says which file to delete to go without it. No score depends on it, but `gate` asks for a timestamp unless you pass `--no-require-timestamp`, and the reminder says that too.
- **A proof that is not finished yet is not called missing.** When only older runs have a finished one, `verify` says that the newest run "has no checked proof in this file". It said "no proof".
- No verdict, code or exit code changes.

## 0.3.2 (2026-12-23)

- **`--wait SECONDS` for `run`, `import` and `refresh`.** It sets the longest time they wait for timestamps, from 1 to 600 seconds. Until now, one timestamp service that did not answer held up every CI run for 30 seconds. Without the option nothing changes.
- **Ctrl-C while a run only waits for timestamps is no failure.** It says "Stopped waiting", and that every finished run is recorded. It said "Failed". The exit code stays 130.
- **`tallylock verify FILE --online` takes a file with many Bitcoin blocks.** One online check asks for only so many block headers. A plan that gets one run a night passes that limit after a few nights, and then the file was refused. Now the check starts with the newest proof, which covers every run, and says how many older ones it left out.
- **A changed lock names its cases.** "1 case is gone" did not say which one. Now `gate` names up to five cases that are gone and five that are new, in the terminal, the summary and the pull request comment. The JSON report holds up to 50 of each.
- **The advice after a changed lock can be followed.** It told people to record the baseline again, which nobody can do in a pull request that is compared with the base branch's own run. There it now names the two ways that exist: `on-lock-change: accept` for the pull request, or somebody who may bypass the check. It also no longer asks for a new recording of an old release that serves as the anchor.
- **Clearer sentences in the answers of the gate.** "No average got worse." and not "No claim got worse.", because no comment explains what a claim is. "All 40 cases passed every run on both sides." where that is so, and not "at least one candidate run". "The policy asks it to notice 1 of 40", without a percentage that looked wrong. No verdict, code or exit code changes.
- **From this version on, the receipt check page never runs files of two versions.** A browser can keep old files of a page, or load it at the moment a new version goes online. Now nothing runs in that case. The page says at the top when its code did not start and what to do, also without JavaScript, and its buttons stay off until then.
- The check page has the changes of `verify` and `gate` too: its online check takes a file with many Bitcoin blocks, and a comparison says when every case passed every run on both sides.
- In Firefox, a reload of the check page left "Tamper with it" on although no file was open. Now it starts over.

## 0.3.1 (2026-12-23)

- **A timestamp service that you name is asked.** `tallylock run --no-anchor --tsa URL` and `tallylock import` with these options asked nobody, and did not say so. Now they ask that service, and nothing goes to OpenTimestamps. When a stamp of your own service is missing, the text says which one, because a plain `tallylock refresh` does not ask it.
- The line `Timestamp:` now covers both kinds of timestamp. It said "could not be requested" when OpenTimestamps did not answer, also when the other services had.
- **The receipt check page and the Receipts Board look like the rest of the site.** Both are dark for everyone now. They are light on paper, and for a reader whose system asks for light with more contrast. The checks, their words and the file formats did not change.
- The check page has two links back to the site at the top. The installed app does not show them, because it has no Back button.
- On the Receipts Board, the entries next to an open one stay readable, "Copy" and the two receipt links are large enough for a finger, and the charts keep their marks when the system shows its own high-contrast colours.
- [How to check a pull request or a release](docs/RELEASE_CHECK.md) is written again, for version 2 of the action.

## 0.3.0 (2026-12-23)

- **The gate understands noise.** `tallylock gate` and `tallylock compare --claims` now ask whether a drop is more than run-to-run noise, name the cases that broke and those that passed less often, say when no case broke, and say how small a drop they could have seen. A very bad baseline run that hides a drop is named too. The old rule is still there as `--rule exact`.
- **Gate any eval.** Plain `tallylock run` scores can be gated with `--score-direction`. New imports: a simple JSON Lines file any eval can write, Inspect AI logs and promptfoo results.
- **Comparing two models or prompts is easy.** `tallylock score --all` lists every plan with its command, commit and score. `compare` prints the `gate` command that fits the two plans, or says why a gate would refuse them.
- **macOS is supported**, and tested in CI next to Linux.
- **The browser verifier works well on iPhone and iPad**, can be installed and used offline, compares two receipts, and opens share links.
- **`tallylock share`** prints a link and a badge that open a receipt already checked.
- **The Receipts Board shows plans with a lock.** `tallylock registry add` and `tallylock board` take them. A card gives the pass rate with its range, a mark for every run, failed and aborted runs by name, what counts as a pass, and the cost per finished task and the human intervention rate where the lock has them. Plans under the same lock share one section and one axis, and the board says when the averages of two of them are not clearly apart. The sections are in the order of their oldest verified timestamp, not of their scores, and two sets whose names look the same both say so. The board of plain plans is the same as before.
- **One bad entry no longer stops the whole board.** A receipt file made by hand could hold a commit or a setup that `tallylock board` cannot read, and an `entry.json` with thousands of nested brackets stopped it too. `tallylock registry verify` now names such an entry with the reason, and the board is built without it. An entry with a damaged or forged timestamp, or with hidden characters in a link, is left out too.
- **`tallylock demo`** shows the whole flow offline, in about 10 seconds on a small two-core machine. One new version is only unlucky and passes, one is worse and is stopped.
- Timestamps no longer hold up the next run.
- **An attempt is no longer lost after its command ran.** Outputs that a receipt cannot hold, an unreadable score file, a reader that went away (`| head`) or a kill while sealing used to leave no record. Now the attempt is recorded, as failed where something is missing.
- `tallylock run --import` counts only an export that the command wrote during that run. An old file that is still there, or was moved in place, fails the attempt.
- Importing a large export takes less than half of the memory it took.
- **Stopping TallyLock stops the eval.** SIGINT, SIGTERM and SIGHUP reach the command and everything it started, and the attempt is recorded as `aborted`.
- **`kill -9` no longer hides a run.** A note is on the drive before the command starts. The next run counts an attempt that was started and never recorded as `aborted`, and `score` names it until then.
- **A kill in the last moment of saving a run no longer blocks its plan.** In 0.2.0 every later run of that plan was refused. TallyLock is now tested with a kill before each change it makes on the drive, about 200 in one run.
- Runs that start at the same moment in a new repository share one plan. `score` names plans that were split that way before.
- A run whose score was not found now says so clearly, and with `--repeat` already after the first run.
- **A score is read as your eval prints it.** Python prints 5/6 as 0.8333333333333334, one decimal more than TallyLock took. Most scores printed with `print(f"tallylock: score={passed / total}")` were not read, and those runs were recorded without a score. Now they are, rounded to 15 decimals. `1e-05` and a space after the `=` work too.
- The docs were split up and the README rewritten.
- **Clearer messages.** When a recorded file was changed, `check` and `score` name the run and the file. After a typing mistake, TallyLock suggests the command or option you probably meant. Such a hint never repeats what you typed, because that can be a secret. A blocked `gate` says which answer it is: worse, not comparable, no answer or not complete. `compare` speaks of the newer plan by its ID. `check` says when more runs were recorded after a line was written. When a line cannot be checked in this repository, it says where it can. A `--repeat` that went to a failed command is named. A wrong file name gets "There is no file NAME", and `registry verify` and `board` no longer pass on a folder that is no registry. A second `export` to the same file says that the file exists already. `run` shows a decimal score as a decimal. `tallylock help COMMAND` works.
- **`tallylock verify FILE` opens with one plain sentence** for the whole file, the same as on the page, and then gives the numbers of its runs. A claim that does not match them stands next to them. An OpenTimestamps proof that was not checked no longer reads like a success.
- **A damaged or forged timestamp fails the check.** `tallylock verify` and the page name every timestamp that does not check out. When it is damaged or not genuine, the exit code is now 3, also when another one in the file is good. Before, it was 0. A timestamp from a service that TallyLock does not know is named and does not fail the check. The gate blocks a candidate with such a timestamp, and warns about one in the baseline.
- **Names from a stranger's folder or file cannot act on your terminal.** A control character in a file name could wipe a failure off the screen and write a success in its place. All text for people now goes through one filter, and `##[`, which a GitHub runner can take as a command, is escaped too.
- **New cases no longer stop a comparison.** When a lock only adds cases, the gate compares all the old ones, and says how many are new and how often they passed. Taking a case out still blocks, because that can hide a drop.
- **Cases that the lock does not list are named.** When an eval grows and its lock does not, the new cases do not count. `run`, `gate` and the pull request comment now say so. When a lock changed in another way, `gate` says what changed, such as "1 case is gone", and what to do.
- **`{seed}` works in the names of results files too**, in `--import`, `--score-file` and `--outputs`, so each run can write a file of its own.
- A command starts in the top folder of the repository. From another folder, `run` now says so, and it stops before it records anything when your script would not be found there.
- **`run` names files that git does not see.** A prompt that git ignores could change between two runs of one version, and nobody said so. Now `run` names a file of your command that is not in git, a text file that is not in git and changed after the last run, and changes that are not committed. `--config .env` still works, but now warns: a receipt holds the SHA-256 of that file, and a short secret can be guessed from it.
- **An option of TallyLock behind the command is refused.** `tallylock run python eval.py --repeat 5` gave `--repeat` to the eval, and the failed run stayed on record. If you leave out the `--` and your eval has an option with such a name, put `--` in front of the command now.
- `verify` and `export` say which one takes a file and which a plan ID. `gate` says what to give it as a baseline, and no longer calls a file committed when nobody looked. A `--repeat` that was stopped says what is left. A range from fewer than 5 runs says so.
- `run --repeat` says why runs failed. An empty results file, a case name that is too long and a lock that exists already get a plain message.
- `tallylock run` looks for the program first. A typing mistake in its name no longer leaves a plan behind.

Pre-release: 0.3.0b1 (2026-12-22).

## 0.2.0 (2026-12-21)

- One receipt file per plan, checked by `tallylock verify` or in the browser, timestamp proofs included.
- Imports from Phoenix, LangSmith, Braintrust, DeepEval and OpenTelemetry, with claims for pass rate, cost per finished task and human intervention rate.
- `tallylock gate` and `tallylock merge-ledger`, used by the GitHub Action.
- Signed builder labels with Sigstore: `tallylock label sign` and `tallylock label verify`.

Pre-releases: 0.2.0a1 and a2 (2026-12-17), 0.2.0b1 and b2 (2026-12-19), 0.2.0b3 (2026-12-20).

## 0.1 (alphas, 2026-11-07 to 2026-11-12)

- `tallylock run`, `score` and `check`: a locked plan, a ledger of every attempt and a claim line.
- Instant RFC 3161 timestamps and Bitcoin timestamps through OpenTimestamps, checked without running a node.
- `compare`, `export`, `registry` and the static Receipts Board.
