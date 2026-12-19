# Trust roots for the signed-label vectors

Both files are Sigstore `trusted_root.json` files fetched through Sigstore's TUF repositories with sigstore-python 4.6.0 on 2026-12-19 (`ClientTrustConfig.production()` and `ClientTrustConfig.staging()`), byte for byte.

| File | Instance | SHA-256 | TUF root / targets version |
|---|---|---|---|
| `production.json` | https://tuf-repo-cdn.sigstore.dev | `6494e21ea73fa7ee769f85f57d5a3e6a08725eae1e38c755fc3517c9e6bc0b66` | 16 / 14 |
| `staging.json` | https://tuf-repo-cdn.sigstage.dev | `44deb991d4bbf2150751ccee235d9810bce4434383c26d8898c1bcadbace6ed8` | 16 / 30 |

`production.json` is the same file as the bundled root, `src/tallylock/data/sigstore/trusted_root.json`. Cases that need a deliberately broken root (`root-without-current-fulcio`, `root-without-logs`) carry their own `root.json`, made from `production.json` by `make_label_vectors.py`.
