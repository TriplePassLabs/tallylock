# The board of plain plans, before plans with a lock

`registry/` is a copy of the public registry behind https://triplepasslabs.com/tallylock/board/ (github.com/TriplePassLabs/tallylock-board
at commit 1ec771d, four entries). `live.html` and `live.json` are the `index.html` and `entries.json` that commit 9231474 builds from it,
the last one before the board knew plans with a lock, with the style block of 0.3.1 in place of their own. `vectors.html` and `vectors.json` come from the same commit and the registry that
`plain_vectors` in `tests/test_board.py` makes: seven receipt vectors and one plan folder.

`tests/test_board.py` builds both boards again and compares every byte, apart from the version in the last line of the page. Write these
files anew only when the board of plain plans is meant to change.
