# Contributing to TallyLock

Bug reports, questions and small fixes are welcome.

## Report a bug

Open an issue with the version (`tallylock --version`), your system, the command you ran, what you expected and what you saw. `tallylock doctor` prints the facts we usually ask for. Remove anything private first: receipts can hold the full output of your eval.

For a security problem, do not open an issue. See [SECURITY.md](SECURITY.md).

## Change the code

```sh
git clone https://github.com/TriplePassLabs/tallylock
cd tallylock
python3 -m venv .venv && . .venv/bin/activate
pip install -e '.[dev]'
python -m pytest -q
```

The browser verifier in `web/verify/` has its own tests. They need Node 22 or later: `node --test tests/js/*.test.mjs`.

What we look for:

- A test that fails without your change.
- No new runtime dependency without a talk first. People audit this tool, so it stays small.
- Exact arithmetic for anything that decides a verdict.
- No change to a published format or a test vector. A new format gets a new version name.
- Plain words in messages and docs. Say what a result does not show.

The Python code and the browser code are written separately on purpose, so each can catch the other's mistakes. If they disagree on a file, that is a bug worth reporting even if you are not sure which one is wrong.

By contributing you agree that your work is licensed under [Apache-2.0](LICENSE).
