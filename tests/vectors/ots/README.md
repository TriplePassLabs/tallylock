# OpenTimestamps proof conformance vectors

These cases pin how a verifier reads and evaluates one detached OpenTimestamps proof (spec
docs/roadmap/V0.2_STEP1B_PROOFS.md, Part 3 and 8.3). The Python functions `tallylock.anchors.inspect` and
`tallylock.anchors.verify` are the reference.

Written by `tests/vectors/make_ots_vectors.py` with no network; it regenerates byte for byte
(`tests/test_vectors_1b.py`). `hello-world` is the public upstream example proof
(`tests/fixtures/headers/`); every other proof is synthetic.

## Files per case

- `proof.ots`: the proof bytes, exactly; or `proof.recipe.json` for proofs too large to commit:
  `{"prefix": HEX, "unit": HEX, "count": N, "suffix": HEX}` stands for prefix, then unit repeated N times,
  then suffix.
- `digest.hex`: the expected SHA-256 digest, lowercase hex, one line.
- `chain.json` (optional): a `prove.chain.v1` header cache (PROTOCOL.md) to verify against. Without it,
  verify runs with no headers, as the page does offline.
- `expected.json`: the results.

## expected.json

`{"inspect": RESULT or {"kind", "code"}, "verify": RESULT or {"kind", "code"}}`.

- inspect RESULT: `{format, sha256, bytes, bitcoin_heights, pending_count, unsupported_attestations}` (spec 3.4).
- verify RESULT: `{state, height, hash, time, confirmations, required_heights, ignored_invalid_attestations,
  unsupported_attestations}`, with minimum confirmations 6.
- A failure gives its kind (`malformed`, `unsupported`, `digest_mismatch`, `no_witness`, `contradicted`) and exit
  code (2, or 4 for `unsupported` and `no_witness`). Messages are not compared.

`pending_count` and `unsupported_attestations` count attestations after upstream's per-node de-duplication of
equal attestations; spec 3.4 lets a verifier skip that, so a verifier that does may compare these two fields,
and one that does not should skip them. No 1B result depends on them.
