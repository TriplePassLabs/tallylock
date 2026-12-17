# Recorded RFC 3161 replies

Real replies recorded once on 2026-11-07 at 21:32 UTC by POSTing the
`.tsq` request beside each `.tsr` reply. Nothing here is synthetic.

- Message imprint: SHA-256 of the 27 bytes `TallyLock RFC 3161 fixture\n`,
  3a4230a4dee322d76b3fa58b94e9cd4baa912c77d19bb044e78c95993d965740.
- Requests ask for certificates (certReq true) and carry a nonce.

| File | Service | Nonce | Signer |
| --- | --- | --- | --- |
| freetsa.tsr | https://freetsa.org/tsr | 37777802110563428264632080986 | ECDSA P-384, ecdsa-with-SHA512, under the FreeTSA root |
| digicert.tsr | http://timestamp.digicert.com | 37777802110563709739608810917 | RSA 4096 PKCS#1 v1.5 SHA-256, under DigiCert Trusted Root G4 |

Both replies passed `openssl ts -verify -queryfile <name>.tsq` against the
roots in src/tallylock/data/tsa/ when recorded. Negative cases in
tests/test_rfc3161.py either alter these bytes or build an explicitly
synthetic test CA in memory.

## keys/: synthetic test keys, not secrets

`keys/*.pem` are RSA private keys made once with pycryptodome for the synthetic test TSA
in tests/test_rfc3161.py and tests/vectors/make_rfc3161_vectors.py. They sign nothing real
and no real service trusts them. They are committed only because generating an 8192-bit
key takes about a minute, and the vectors must regenerate byte for byte.

| File | Bits | Exponent | Used for |
| --- | --- | --- | --- |
| rsa2048-a.pem | 2048 | 65537 | `synthetic-rsa2048` and RSA negative cases |
| rsa2048-b.pem | 2048 | 65537 | a second RSA certificate where a case needs two |
| rsa4096.pem | 4096 | 65537 | an RSA root |
| rsa8192-e131071.pem | 8192 | 131071 (2^17 - 1) | `rsa-largest-allowed-key` |
