# Receipt files

de3de50a.tallylock.json is the README sample receipt: the receipt the 0.2.0a1 board builds for
registry entry de3de50a in TriplePassLabs/tallylock-board (commit 95de0c4), 134081 bytes,
SHA-256 428c11448aeaba69... Its five heads carry real FreeTSA and DigiCert tokens and real
OpenTimestamps proofs naming Bitcoin blocks 975020, 975023 and 975026. It backs the
proofs-sample-real receipt-file vector with tests/fixtures/headers/sample-replies.json.

deepeval-0.2.0b1.tallylock.json is a real receipt file written by the TallyLock 0.2.0b1 command line (commit bb9f983)
on 2026-12-19, 11054 bytes, SHA-256 6c3fa8bbd554cb34... It locks tests/fixtures/imports/deepeval/test_run_llm.json
as docs/IMPORTS.md does (lock 9c38f5b6), imports it once with --no-tsa --no-anchor and exports the receipt file.
make_deepeval_0_2_0b1.py is the script that made it; it only runs at 0.2.0b1, and git there is the fixed fake of
tests/test_ledger.py (head a1a1...), because the worker image has no git. It is the baseline of the gate vector
baseline-written-by-0.2.0b1.
