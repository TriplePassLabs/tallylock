# TallyLock

**Catch real AI regressions. Ignore the noise. Keep a receipt anyone can check.**

Run the same AI eval twice and you get two scores. So when a score drops, is the new version worse, or was it luck? TallyLock runs your eval, records every attempt, and answers with one of four words: better, worse, no clear change, or not enough runs. When something broke, it names the cases.

```text
TallyLock release check: blocked, worse.
The pass rate fell from 0.907 to 0.673. That is more than run-to-run noise: with nothing
changed, a drop this large shows up at most 0.01% of the time.
Broken cases (4). They passed every baseline run and no candidate run: ...
```

Free and open source (Apache-2.0), by [TriplePass Labs](https://triplepasslabs.com/tallylock/). Works with any eval that can print a number or write a file. Runs on Linux and macOS (Apple silicon) with Python 3.11 to 3.14. On Windows, use WSL.

## Try it

```sh
pipx install tallylock      # or: uv tool install tallylock
tallylock demo              # the whole flow on a toy eval, offline, in a few seconds
```

## Use it on your eval

Put `tallylock run` in front of your eval command, inside a git repository. Your eval prints a line like `tallylock: score=0.74`. All runs of one version of your code, command and config form a plan.

```sh
tallylock run --repeat 5 -- python eval.py --seed {seed}   # records every attempt, failures included
tallylock score                                            # the real score, its range, and a line to paste
tallylock check "<that line>"                              # anyone can recompute it from the record
```

`run` sends a hash, never your data, to two public timestamp services and to OpenTimestamps; `--no-anchor` turns that off.

This claim line says how many tries are behind the number, so a lucky best run cannot pass for the usual one:

```text
0.776 best of 5 runs; adjusted 0.735 ± 0.034 (95% CI, 5 completed, 0 failed); plan 2e43b0bd (1 of 1 in repo); ledger bd6a468b; tallylock check
```

## See which cases broke

Let your eval write one line for each case to `results.jsonl`, such as `{"case": "dates-07", "pass": true}`. Then lock the cases, so that every version answers the same questions:

```sh
python eval.py                                             # writes results.jsonl once, to name the cases
tallylock lock new --profile cases-jsonl-v1 --cases-from results.jsonl --name "my cases" --out lock.json
tallylock run --repeat 5 --lock lock.json --import cases-jsonl-v1:results.jsonl -- python eval.py
tallylock export PLAN_ID --format receipt --out new.json   # tallylock score shows the plan ID
tallylock gate new.json --baseline old.json                # old.json comes from the version before
```

A line can also hold `scores`, `cost_usd`, `error` and `human`. TallyLock reads Inspect AI, promptfoo, DeepEval, Phoenix, LangSmith, Braintrust and OpenTelemetry results too. See [Imports](https://github.com/TriplePassLabs/tallylock/blob/main/docs/IMPORTS.md).

## Check every pull request

The [GitHub Action](https://github.com/TriplePassLabs/tallylock-action) runs your eval on each pull request, compares it with your main branch and posts one comment. It can also hold back a release. See [Check a release or a pull request](https://github.com/TriplePassLabs/tallylock/blob/main/docs/RELEASE_CHECK.md).

How sure is it? If nothing changed and your runs do not affect each other, a check calls a result worse at most 5% of the time. In our simulations it was 1% to 2%, against 44% to 57% for a rule that blocks on any drop. When there are too few runs or cases to tell, it says that instead of passing. How the test works, and what it can miss: [Method](https://github.com/TriplePassLabs/tallylock/blob/main/docs/METHODS.md).

## Share a result people can check

```sh
tallylock export PLAN_ID --format receipt      # one file with the plan, every attempt and the timestamps
tallylock share FILE --badge badge.svg         # a link and a badge that open it, already checked
```

The link opens the [browser verifier](https://triplepasslabs.com/tallylock/verify/), which recomputes everything on the reader's own device and uploads nothing. [See results published this way](https://triplepasslabs.com/tallylock/board/).

## What a receipt shows, and what it does not

It shows that the plan, the attempts and their outputs existed by a stated time, were not changed later, and that the score counts every recorded attempt. Two public timestamp services and Bitcoin vouch for the time, not us.

It does not show that the eval ran honestly, that it measures the right thing, which model was used, or that nobody ran it somewhere else first. TallyLock records evidence. It does not certify results.

## Learn more

- [Quickstart](https://github.com/TriplePassLabs/tallylock/blob/main/docs/QUICKSTART.md), with offline installs from a wheel, and the [method](https://github.com/TriplePassLabs/tallylock/blob/main/docs/METHODS.md)
- [Receipt files](https://github.com/TriplePassLabs/tallylock/blob/main/docs/RECEIPT_FILES.md) and [signed labels](https://github.com/TriplePassLabs/tallylock/blob/main/docs/SIGNED_LABELS.md)
- [Protocol](https://github.com/TriplePassLabs/tallylock/blob/main/docs/PROTOCOL.md), [threat model](https://github.com/TriplePassLabs/tallylock/blob/main/docs/THREAT_MODEL.md) and [other tools](https://github.com/TriplePassLabs/tallylock/blob/main/docs/COMPARISON.md)
- For AI assistants: `tallylock capabilities --json` and `tallylock agent-guide`
- [Changelog](https://github.com/TriplePassLabs/tallylock/blob/main/CHANGELOG.md), [contributing](https://github.com/TriplePassLabs/tallylock/blob/main/CONTRIBUTING.md) and [security](https://github.com/TriplePassLabs/tallylock/blob/main/SECURITY.md)

TallyLock was named Prove until 2026-11-07. Some file formats keep the old `prove.` prefix so that old receipts stay valid. Created and maintained by [Christopher Ayers](https://github.com/BrianBoitano). [License](https://github.com/TriplePassLabs/tallylock/blob/main/LICENSE).
