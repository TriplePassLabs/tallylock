# RFC 3161 token conformance vectors

These cases pin how a verifier checks one RFC 3161 TimeStampResp offline (spec
docs/roadmap/V0.2_STEP1B_PROOFS.md, Part 2 and 8.2). The Python verifier (`tallylock.rfc3161.verify`, no nonce)
is the reference; the browser verifier must reproduce every `expected.json` from the same bytes.

Written by `tests/vectors/make_rfc3161_vectors.py` with fixed keys (P-256, P-384 and P-521 keys derived from the
case name, RSA keys from `tests/fixtures/tsa/keys/`), RFC 6979 ECDSA and no network, so it regenerates byte for
byte. `tests/test_vectors_1b.py` checks both.

Real cases start from the two recorded replies in `tests/fixtures/tsa/` (FreeTSA and DigiCert, 2026-11-07).
`synthetic-...` and most negative cases come from an explicitly synthetic test TSA.

## Files per case

- `reply.tsr`: the TimeStampResp bytes, exactly. Some are deliberately not DER.
- `digest.hex`: the expected 32-byte message imprint, lowercase hex, one line.
- `roots/` (optional): replaces the pinned roots. `roots/ROOTS` holds the count N on one line and the roots are
  `roots/1.der` to `roots/N.der`, in that order. N may be 0, which means "no roots at all". Without a `roots/`
  folder, use the two pinned roots in the order of spec 2.9.
- `expected.json`: the result.

## expected.json

| Field | Meaning |
|---|---|
| `ok` | true when the token verified |
| `kind` | null when ok; else the failure kind of spec 2.6: `malformed`, `rejected`, `unsupported`, `imprint`, `digest`, `untrusted`, `binding`, `signature` or `expired` |
| `time` | the genTime text of spec 2.6 (`YYYY-MM-DDTHH:MM:SS[.f]Z`), or null |
| `tsa` | the signer name (first CN, decoded by string type; "an unnamed signer" when missing or empty), or null |
| `policy` | dotted policy OID, or null |
| `serial` | lowercase hex of the TSTInfo serial, `-` first when negative, or null |
| `root_sha256` | SHA-256 of the root certificate that ended the chain, or null |

Python messages are not compared.

## Rules where the spec was silent, as the reference does them

- Certificate version: a missing `[0]` version element, or any version but 3, is `malformed`.
- Name strings: PrintableString and IA5String bytes above 0x7f become U+FFFD one byte each; a string type other
  than UTF8String, PrintableString, IA5String and BMPString is shown with each byte outside 0x20 to 0x7e, and
  the backslash, written as `\xHH` (lowercase), other bytes as themselves (`name-other-string-type`).
- SignedData version and digestAlgorithms (r2 resolution 11) are checked right after the SignerInfo
  digestAlgorithm (step 20): version not an INTEGER is `malformed`, not 1 or 3 is `unsupported`; the
  SignerInfo digest OID missing from digestAlgorithms is `malformed`. After step 27 reads the signature
  algorithm, one that names a hash other than the step-20 digest is `unsupported`.
- IssuerSerial (B5): the certHash is checked before the IssuerSerial, so a wrong hash is `binding` whatever
  follows it. More than one item after the certHash is `malformed`.
- Certificate GeneralizedTime from 2050 must have no fraction (RFC 5280), else `malformed`.
