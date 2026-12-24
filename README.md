# TallyLock

**Catch real AI regressions. Ignore the noise. Keep a receipt anyone can check.**

Run the same AI eval twice and you get two scores. So when a score drops, is the new version worse, or was it luck? TallyLock records every run and gives one of four answers: better, worse, no clear change, or not enough runs. It names the cases that got worse.

```text
TallyLock release check: blocked, worse.
The pass rate fell from 90.7% to 67.3%. That is more than run-to-run noise: with nothing
changed, a drop this large shows up at most 1 time in 10,000.
Broken cases (4). They passed every baseline run and no candidate run: ...
```

Free and open source (Apache-2.0), by [TriplePass Labs](https://triplepasslabs.com/tallylock/). It reads the results of promptfoo, Inspect AI and DeepEval, and works with any other eval that can print a number or write a file. Runs on Linux and macOS (Apple silicon) with Python 3.11 to 3.14. On Windows, use WSL.

Two things to know first. Your eval has to be in a git repository. And one run cannot show the noise, so TallyLock runs your eval several times: 5 runs cost five times the model calls of one.

## Try it

```sh
pipx install tallylock
tallylock demo
```

`uv tool install tallylock` works as well. The demo shows the whole flow on a toy eval, offline, in about 10 seconds.

**Do you work with an AI agent?** Give it this link and ask your question, such as "did my new prompt make the answers worse?":

```text
https://raw.githubusercontent.com/TriplePassLabs/tallylock/main/skills/tallylock/SKILL.md
```

The file is one page of plain Markdown. Agents that know skills can load the folder [skills/tallylock](https://github.com/TriplePassLabs/tallylock/tree/main/skills/tallylock), and any other agent can read the page.

## Use it on your eval

Choose first what your eval reports. The two kinds of record cannot be compared with each other.

- **promptfoo, Inspect AI or DeepEval:** TallyLock reads the results of each case from the file of your tool. On your computer, the whole way is in the section for [promptfoo](https://github.com/TriplePassLabs/tallylock/blob/main/docs/IMPORTS.md#promptfoo-promptfoo-results-v1), [Inspect AI](https://github.com/TriplePassLabs/tallylock/blob/main/docs/IMPORTS.md#inspect-ai-inspect-log-v1) or [DeepEval](https://github.com/TriplePassLabs/tallylock/blob/main/docs/IMPORTS.md#deepeval-deepeval-test-run-v2). On GitHub, a workflow does it for [every pull request](#check-every-pull-request).
- **One result for each case:** TallyLock can then name the cases that got worse. Begin with [the cases](#see-which-cases-got-worse).
- **One score for each run** is the quickest start, and the rest of this section shows it. A score has no cases, so nothing can be named.

Put `tallylock run` in front of your eval command, inside a git repository. Let your eval print its score on a line of its own. In Python: `print(f"tallylock: score={passed / total}")`.

```sh
tallylock run --repeat 5 -- python eval.py --seed {seed}
tallylock score
tallylock check "<that line>"
```

`run` records every attempt, failures included. `score` shows the real score, its range and a line to paste. `check` recomputes that line from the record. TallyLock fills in `{seed}` with the number of the run. Leave it out if your eval takes no seed. Your command starts in the top folder of the repository, wherever you stand.

All runs of one version form a **plan**. The version is your git commit, your changes since then to files that git tracks, and the command. A change to any other file makes no new version. If your eval reads such a file, add it to git or name it with `--config prompt.yaml`. But never name a file with secrets.

The line to paste shows how many tries are behind the number:

```text
0.776 best of 5 runs; adjusted 0.735 ± 0.034 (95% CI, 5 completed, 0 failed); plan 2e43b0bd (1 of 1 in repo); ledger bd6a468b; tallylock check
```

So the best run scored 0.776, but the average is 0.735. A failed run has no score: it is counted in the line, not averaged. `plan` and `ledger` are fingerprints of the version and of its list of runs.

The runs are kept in the folder `.tallylock` in your repository. It holds everything your eval printed, and `check` works only where that folder is. So commit it only if all of that may be public. If not, share a receipt instead (below). It leaves out what your eval printed, but whoever has it can read your command and the names of your cases.

`run` sends a hash, never your data, to two public timestamp services and to OpenTimestamps. They can later show that the runs existed by then. `--no-anchor` turns that off. In a CI log, `--human` gives you text instead of JSON.

## Compare two models or prompts

Each command is a version of its own. So run both, and ask if the gap is more than noise:

```sh
tallylock run --repeat 10 -- python eval.py --model small
tallylock run --repeat 10 -- python eval.py --model large
tallylock score --all
tallylock compare OLD_ID NEW_ID
```

`score --all` lists every record with its ID, the time of its last run, its score, its commit and its command. `compare` says which one is better, or that nobody can tell yet. To see which questions differ, record both with a lock, as below, and add `--claims`.

## See which cases got worse

Let your eval write one line for each case to `results.jsonl`, such as `{"case": "dates-07", "pass": true}`. It needs no score line then. A **lock** fixes the names of your cases and TallyLock's own rule for a pass, so no case can go missing without a word. Lock the cases once, commit the lock with your code, and record the version you have now:

```sh
python eval.py
tallylock lock new --profile cases-jsonl-v1 --cases-from results.jsonl --name "my cases" --out lock.json
tallylock run --repeat 5 --lock lock.json --import cases-jsonl-v1:results.jsonl -- python eval.py
tallylock export PLAN_ID --format receipt --out old.json
```

`tallylock score` shows the plan's ID. After a change, commit it, record the new version the same way, and compare the two files:

```sh
tallylock run --repeat 5 --lock lock.json --import cases-jsonl-v1:results.jsonl -- python eval.py
tallylock export PLAN_ID --format receipt --out new.json
tallylock gate new.json --baseline old.json
```

The gate names the cases that broke: they passed every run of the old version and none of the new one. When the pass rate fell, it also names those that passed less often.

**Adding and removing cases.** To add cases, write a new lock: the old ones are still compared. To take a case out or rename it, write a new lock as well. The gate then compares nothing, because leaving a case out can hide a drop. To compare, record the old version again with the new eval: keep the new test cases and the new lock, put back only what you are testing (the old prompt, model or code), and run it. With the old lock, a case that no longer runs counts as failed.

**What a lock does not see.** How your eval checks an answer is not in the lock. Make a check easier, such as an `assert` in promptfoo or a scorer in Inspect AI, and more cases pass with the same lock. So give the file that holds your test cases or checks to every run: `tallylock run --dataset FILE`. The gate then says when it changed.

The exported file is the **receipt**: the runs of one version in one file that others can check. Does your eval have a score and no cases? Then export both versions the same way, and tell the gate which way is better: `tallylock gate new.json --baseline old.json --score-direction higher`.

A line in `results.jsonl` can also hold `scores`, `cost_usd`, `error` and `human`. TallyLock reads Phoenix, LangSmith, Braintrust and OpenTelemetry results too. See [Imports](https://github.com/TriplePassLabs/tallylock/blob/main/docs/IMPORTS.md).

## How sure is it?

If nothing changed, your runs do not affect each other and both versions ran equally often, a check calls a result worse at most 5% of the time. In our simulations it was 1% to 2% with cases and 3% to 5% for a score without cases, against 44% to 57% for a rule that blocks on any drop.

A small drop can still hide in the noise. With enough runs, the answer says how small a drop it could have seen, and more runs or more cases make it sharper. 5 runs of each version are made for cases that break outright. A small drop over many cases needs more: [how many runs do I need?](https://github.com/TriplePassLabs/tallylock/blob/main/docs/METHODS.md#how-many-runs-do-i-need) The details are in the [method](https://github.com/TriplePassLabs/tallylock/blob/main/docs/METHODS.md).

**Tried on real models.** In [a study of 250 runs](https://github.com/TriplePassLabs/tallylock-noise-study), five small open models took two public tests again and again, with nothing changed. With 5 runs of each version, a check that blocks when the average or the worst run is lower at all stopped 61.7% of the releases in which nothing had changed. TallyLock called 2.0% of them worse. In 47.7% it warned that it cannot tell a loss from noise, and let the version pass. When a weaker model came in, it caught that every time.

## Check every pull request

The [GitHub Action](https://github.com/TriplePassLabs/tallylock-action) runs your eval on each pull request, compares it with your main branch and posts one comment. Each push to main records the next baseline by itself. It can also hold back a release. How to set it up: with [promptfoo](https://github.com/TriplePassLabs/tallylock-action/blob/v2/EVAL_TOOLS.md#promptfoo), [DeepEval](https://github.com/TriplePassLabs/tallylock-action/blob/v2/EVAL_TOOLS.md#deepeval), [Inspect AI](https://github.com/TriplePassLabs/tallylock-action/blob/v2/EVAL_TOOLS.md#inspect-ai), or with [any other eval](https://github.com/TriplePassLabs/tallylock/blob/main/docs/RELEASE_CHECK.md).

## Share a result people can check

```sh
git add new.json && git commit -m "Receipt"
tallylock share new.json --badge badge.svg
```

**Show that no run is missing.** The last runs of a plan can be cut off before a receipt is given away. The file then only says how many runs the plan allows, and that is 100 if you do not set it. So for every result that you publish, let the plan allow exactly the runs that you make: `tallylock run --repeat 5 --max-attempts 5 -- python eval.py`. Its receipt opens with "All 5 runs of this record are here", and one with fewer runs says that later ones may have been left out. Another plan can still hold other runs.

Commit first, because the link names the commit. `share` prints the link and a badge that opens it. The link opens the [browser verifier](https://triplepasslabs.com/tallylock/verify/), which recomputes everything on the reader's own device and uploads nothing. [See results published this way](https://triplepasslabs.com/tallylock/board/). This badge is a real one, so click it to check one of our own results:

[![TallyLock: score 0.246 ± 0.013 · 5 runs. Open the receipt to check it.](https://raw.githubusercontent.com/TriplePassLabs/tallylock/main/docs/images/receipt-badge.svg)](https://triplepasslabs.com/tallylock/verify/#gh=TriplePassLabs/tallylock/5aa511eb28ee13809c588365de2fedf5aeb33369/web/verify/sample.tallylock.json)

To show what changed, add the receipt of the older version: `tallylock share new.json --baseline old.json` prints a link that opens both and compares them. Both need a lock.

The link needs a public repository. From a private one, send the file: the reader opens it in the same verifier, or runs `uvx tallylock verify new.json`.

## What a receipt shows, and what it does not

It shows that the plan and the runs in the file, with their outputs, existed by a stated time and were not changed later. Failed runs are shown as failed. Others vouch for the time, not us.

It does not show that the eval ran honestly, that it measures the right thing, which model was used, or that nobody ran it somewhere else first. It shows that no run was cut off at the end only when the file holds all the runs that its plan allows. TallyLock records evidence. It does not certify results.

## Learn more

- [Quickstart](https://github.com/TriplePassLabs/tallylock/blob/main/docs/QUICKSTART.md), with offline installs from a wheel, and the [method](https://github.com/TriplePassLabs/tallylock/blob/main/docs/METHODS.md)
- [Receipt files](https://github.com/TriplePassLabs/tallylock/blob/main/docs/RECEIPT_FILES.md) and [signed labels](https://github.com/TriplePassLabs/tallylock/blob/main/docs/SIGNED_LABELS.md)
- [Protocol](https://github.com/TriplePassLabs/tallylock/blob/main/docs/PROTOCOL.md), [threat model](https://github.com/TriplePassLabs/tallylock/blob/main/docs/THREAT_MODEL.md) and [other tools](https://github.com/TriplePassLabs/tallylock/blob/main/docs/COMPARISON.md)
- For AI assistants: [the skill](https://github.com/TriplePassLabs/tallylock/blob/main/skills/tallylock/SKILL.md), `tallylock capabilities --json` and `tallylock agent-guide`
- [Changelog](https://github.com/TriplePassLabs/tallylock/blob/main/CHANGELOG.md) and [security](https://github.com/TriplePassLabs/tallylock/blob/main/SECURITY.md)

TallyLock was named Prove until 2026-11-07, so some file formats keep the `prove.` prefix. Created and maintained by [Christopher Ayers](https://github.com/BrianBoitano). [License](https://github.com/TriplePassLabs/tallylock/blob/main/LICENSE).
