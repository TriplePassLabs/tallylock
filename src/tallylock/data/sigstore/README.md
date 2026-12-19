# Bundled Sigstore trust root

`trusted_root.json` is the production `trusted_root.json` of Sigstore's public instance, as served by its TUF
repository at https://tuf-repo-cdn.sigstore.dev and verified through TUF (`ClientTrustConfig.production()`,
sigstore-python 4.6.0) when this release was built. `tallylock label verify` checks signed labels against it offline
by default (spec V0.2_STEP5_SIGNED_LABELS.md, D-6 and V-4).

| Field | Value |
|---|---|
| SHA-256 | `6494e21ea73fa7ee769f85f57d5a3e6a08725eae1e38c755fc3517c9e6bc0b66` |
| Bytes | 6787 |
| Fetched | 2026-12-19 |
| TUF root version | 16 |
| TUF targets version | 14 (expires 2036-05-09) |
| TUF timestamp version | 865 |
| Root date (latest `validFor.start` in the file) | 2025-09-23 |

What it holds: the logs `https://rekor.sigstore.dev` (ECDSA P-256, from 2021-01-12) and
`https://log2025-1.rekor.sigstore.dev` (Ed25519, from 2025-09-23), two Fulcio authorities (2021-03-07 to
2022-12-31, and from 2022-04-13), two CT logs and the timestamp authority `https://timestamp.sigstore.dev` (from
2025-07-04).

Never edit this file by hand. A new root ships in a TallyLock release (D-9): fetch it through TUF, replace the
file, update this table and the release notes, and rerun every label vector. A test checks the file against the
SHA-256 above.
