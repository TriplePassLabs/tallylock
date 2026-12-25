# TallyLock receipt protocol v1

Naming note (2026-11-07): the product is now TallyLock. Protocol v1 format identifiers keep the historical `prove.` namespace and receipts keep the `.prove/` directory. These are wire names, not product names, and changing them would change receipt bytes and IDs.

Draft frozen for implementation review, 2026-11-06. Normative core version identifiers below are independent of package release numbers. The standalone CLI supports any producer of files and optional structured traces. No lab project or hosted TriplePass Labs service is part of this contract.

## Canonical data and identities

Protocol JSON is strict UTF-8 without a BOM, duplicate keys or lone surrogates. RFC8785 canonical bytes are used for core files and event leaves. Floats are rejected; safe integers are -9007199254740991 through 9007199254740991 inclusive, and counters/byte lengths are nonnegative. Decimal quantities belong in explicitly named decimal-string metadata fields. Boolean values are never accepted as integer counters. Maximum JSON depth is 64, core size 8MiB, one event 1MiB and total normalized records 64MiB. Proof parser input is capped at 16MiB with separate operation/depth limits. Exact limits are local parser policy; changing them does not change committed bytes.

The OTS timestamp-tree depth limit is 256 nodes, matching the pinned upstream decoder's default. Aggregate framing work is limited to100000 timestamp-node/attestation items. Framing, depth, work, byte and EOF checks precede operation evaluation. Calendar responses have a separate10000-byte cap. These timestamp-tree limits apply independently of JSON depth. The earlier64-node timestamp policy rejected standard live calendar replies and was corrected during interoperability testing.

Registration ID = lowercase SHA256 hex of canonical `manifest.json`. Receipt ID = lowercase SHA256 hex of canonical `result.json`. Cores must be stored in exact canonical bytes with no trailing newline. Detached OTS proofs timestamp those exact file bytes. Mutable proofs, local state, chain caches and verifier reports are excluded from receipt identity.

Unknown fields are rejected in every normative object. The explicitly non-normative `metadata` object may contain arbitrary values within the canonical profile. It is still hashed, but does not override protocol semantics. Required nullable fields must appear with JSON null when unknown; optional top-level normative fields are not used in v1.

## Manifest

All fields are required:

| Field | Type and meaning |
|---|---|
| `format` | Literal `prove.manifest.v1` |
| `nonce` | 16 random bytes as 32 lowercase hex characters; explicit fixed nonce is allowed only for conformance fixtures |
| `name` | Nonempty string, maximum 200 characters |
| `description` | String, maximum 4000 characters |
| `profile` | `artifacts-v1` or `trace-v1` |
| `attempts` | Nonempty array of `{id, sample_ids}`; unique attempt IDs and unique per-attempt sample IDs |
| `dataset` | `{name, sha256}`: string and nullable lowercase SHA256; digest pins exact bytes, not a remote URL |
| `model` | `{id, evidence, sha256}`: string identifier, one of self_declared/provider_metadata_recorded/weight_digest_recorded, nullable weight digest |
| `harness` | `{name, revision, config}`: two strings and canonical JSON object binding effective configuration |
| `generation` | `{prompt_sha256, parameters}`: nullable SHA256 and canonical JSON object |
| `scorer` | `{profile, revision}`: profile `recorded-only-v1` or `fixture-exact-v1`, revision string |
| `analysis` | `{revision, plan_sha256}`: string and nullable SHA256 |
| `budget` | `{max_calls, max_input_tokens, max_output_tokens}`: nonnegative safe integers or null |
| `stopping_rule` | String describing the declared rule, not independent evidence of enforcement |
| `metadata` | Explicit non-normative object |

Attempt, sample and call IDs match `[a-z0-9][a-z0-9_-]{0,63}`. Artifacts profile uses empty sample_ids. Trace profile requires at least one declared sample. The producer chooses whether to preregister multiple attempts; undeclared attempt IDs cannot be sealed against this manifest. This cannot reveal hidden evaluations. Model names and weight digests identify recorded claims/artifacts, not executed-model attestation.

Each selected attempt is sealed in its own receipt directory. Reuse the same frozen manifest bytes in separate directories to share a registration ID across attempts; do not overwrite one attempt's result with another. `pre-register MANIFEST --receipt RECEIPT` freezes one copy, and `seal RECEIPT --attempt ID` selects one of its declared attempts (the single declared ID may be the default). Directory names are user-chosen, not security identities. The CLI does not claim to enumerate every receipt issued for a registration.

`fixture-exact-v1` scoring is allowed only with trace-v1 and a non-null dataset digest. Artifacts-v1 uses recorded-only-v1. These are generic profile constraints, not a dependency on a named evaluation harness.

`weight_digest_recorded` requires a non-null model.sha256. All model evidence types remain operator-declared descriptions: a recorded digest does not prove execution with those weights, and a provider-metadata label does not authenticate a provider response.

`tallylock init` creates a domain-neutral manifest with one `run-1` attempt, artifacts-v1, recorded-only scoring, explicit unknown model/dataset digests and unknown budgets. The user edits/pins relevant evidence before `pre-register`. Defaults do not imply strong scientific preregistration; the report keeps unknowns visible.

## Layout and artifact inventory

Fixed normative files: `manifest.json`, `result.json` after sealing, and `records.jsonl` after sealing. Detached proofs live at `proofs/manifest.ots` and `proofs/result.ots`. Local non-normative state is confined to `.prove/`; that directory never supplies implicit trusted chain data or overrides core checks. Unknown receipt-root entries are rejected. Proof revision backups may exist only under `.prove/proof-history/`.

`artifacts/` holds exact input bytes under their original relative names. Result inventory keys are NFC-normalized Unicode POSIX paths; uppercase letters, interior spaces and Unicode names are supported, never silently lowercased or renamed. Reject empty/dot/parent components, repeated slashes, leading slash, backslash, NUL/control characters, trailing dot/space components, non-NFC input names, links, nonregular files and casefold/NFC collisions, including colliding directory prefixes such as A/x.txt versus a/y.txt. NFC and case folding follow Unicode 15.0.0 on every supported Python, as the Unicode version paragraph under "Protocol v1 result and path rules a verifier must apply" states. Reject a colon anywhere in a component, which also rules out Windows drive-like names, even on Linux. Maximum encoded path length is 1024 UTF8 bytes, with 255 bytes per component. Report rejected names explicitly so producers can choose an intentional export mapping; do not invent one. Each entry is `{sha256, bytes, media_type, role}`; strings for type/role, nonnegative byte count. The canonical mapping itself is embedded in the result. Full verification rejects unlisted or missing files beneath artifacts/. Inclusion verification never claims full availability.

Source artifacts are copied into a new immutable snapshot before finalization, not modified in place. Descriptor-relative no-follow access applies during both snapshot and verification, including parent directories. Compare file type/device/inode/size/time metadata before and after streaming and check exact count and digest. Core and proof reads have the same race protection. Fail closed on unsupported OS primitives; Linux and macOS are the supported runtimes.

## Records and tree

records.jsonl consists of canonical event JSON followed by LF for each record. No blank lines, BOM, CRLF or trailing data. Its raw SHA256 and byte count are in result.json. Every record contains `{format, registration_id, attempt_id, index, kind}`; format is `prove.event.v1`, indices are contiguous from zero. Each record's canonical bytes excluding LF are a leaf. The RFC9162 SHA256 construction uses 0x00 leaf/0x01 internal prefixes, largest-power-of-two split rule and SHA256(empty) for the empty tree. Do not duplicate odd leaves. Tree size, root, proof index and exact sibling consumption are checked.

### Artifacts profile

For every inventory entry sorted by its UTF8 path bytes, generate one event with kind `artifact` and additional required `{path, sha256, bytes}` matching that entry. Finish with one `attempt_end` event. Artifacts-profile records.count is exactly inventory entry count plus one; an artifact event's index is its sorted inventory rank. This is an artifact inventory record, not an execution trace. Completed attempts require at least one artifact. Failed/aborted/budget-exceeded attempts may have no artifacts, with a reason. The generated final event ensures a normal seal still has a nonempty tree.

### Optional trace profile

The producer supplies normalized events through a local JSONL file; the CLI validates them and copies canonical records. Four kinds are supported:

- `sample_start`: additional `{sample_id}`. Exactly one start per started sample, declared in the attempt.
- `call`: additional `{sample_id, call_id, retry_of, source, status, input, output, usage}`. IDs are unique per attempt; retry_of is null or an earlier call in the same sample. Source is a descriptive string. Status is succeeded/failed/timeout/refused. Input/output are nullable inventory paths. Usage is `{input_tokens, output_tokens, reasoning_tokens, cached_tokens, duration_ms}` with nullable nonnegative safe integers. Missing provider data is null, never zero by default.
- `sample_end`: additional `{sample_id, status}` where status is completed/failed/skipped; requires its prior start and closes the sample. No calls after its end.
- `attempt_end`: additional `{outcome, reason}` where outcome is completed/failed/aborted/budget_exceeded, reason is nullable string. It is the final event. Completed requires every expected sample to have a terminal event. Other outcomes allow incomplete coverage with a nonempty reason.

Every record's registration_id and attempt_id must match the selected manifest/result binding. Calls require a previously started sample that remains open. No unknown fields, kinds, dangling artifact references, duplicate starts/ends, cross-attempt events or records after attempt_end. The terminal attempt_end outcome and reason must equal result.json exactly. A completed trace closes every expected sample; failed/aborted/budget-exceeded traces may leave samples open but must report incomplete coverage explicitly. Every nonempty trace ends with attempt_end, including unsuccessful attempts. Zero records are allowed only for a declared non-completed outcome with a reason, representing failure before normalized logging began. These checks establish consistency of supplied records, not completeness of actual execution history.

## Result

Required fields: `format` literal prove.result.v1; `registration_id`; `attempt_id`; `profile` matching manifest; `outcome`; nullable `reason`; `inventory`; `records` object `{path, sha256, bytes, count, tree_algorithm, root}` with fixed path records.jsonl and tree_algorithm rfc9162-sha256; `resources`; `score`; and `metadata` object. No operator clock is treated as trusted timing evidence; optional reported times belong in metadata.

Resources is `{calls, input_tokens, output_tokens, reasoning_tokens, cached_tokens, duration_ms}`. Artifacts-only resources are all null: hashing arbitrary files does not measure a model run. Trace call count equals supplied call records. Each other total is the sum if every call has that usage field, otherwise null. Empty call sets yield zero in trace mode. Also derive known subtotal lower bounds for each usage field, even when its full total is null. A known count/lower bound above a declared ceiling establishes exceeded: the producer must explicitly select budget_exceeded as the terminal and result outcome. Sealing rejects contradictory outcomes instead of silently rewriting them; verification reports invalid evidence (exit 2) for those contradictions. A correctly declared budget_exceeded receipt remains structurally valid and reports exceeded. Unknown usage never erases a known violation. If incomplete usage stays below a ceiling, compliance is unknown; complete recorded usage within every declared ceiling is recorded_within, never proof of actual call completeness. Artifacts-only budgets are unknown when any ceiling is declared; no ceilings yields not_declared.

Score is null when unavailable, otherwise `{path, sha256, bytes, profile, aggregate}`. It resolves to exactly one inventory entry with role score; copied digest/length match, and its profile equals manifest.scorer.profile. Aggregate is null or `{numerator, denominator}` using nonnegative safe integers and positive denominator. A score can be honestly sealed and mathematically false. Recorded-only scores are not recomputed. Completed fixture-exact attempts require a non-null complete score. Failed/aborted/budget-exceeded fixture attempts may omit the score and report unavailable; a supplied fixture score still must cover every declared sample and pass recomputation. Incomplete fixture results use null score rather than claiming a denominator over unobserved samples.

When a fixture score is supplied, the deterministic fixture scoring profile requires an inventory dataset entry whose bytes match the non-null manifest dataset digest. An unsuccessful null-score receipt may contain no artifacts at all if work failed before logging; do not require a missing dataset artifact merely to seal that honest failure. Dataset JSON is `{format:"prove.fixture-dataset.v1", samples:[{id, expected}]}`, with expected a UTF8 string and sample IDs equal the declared attempt. Score artifact JSON is `{format:"prove.fixture-scores.v1", samples:[{id, observed}], aggregate:{numerator, denominator}}`, observed a UTF8 string. Recompute exact string equality, count every declared sample once, compare both declared aggregates to correct/total. Fixture denominator equals the declared sample count and numerator cannot exceed it; store exact counts rather than a reduced fraction. This restriction is specific to fixture accuracy, not arbitrary recorded-only rational metrics. This checks the declared deterministic rule and pinned dataset, not the real-world correctness of labels or honest model execution. Generic production scorers stay recorded-only until separately reviewed.

Both fixture JSON objects and their sample entries are closed shapes: no unknown or missing fields, duplicate IDs or non-string expected/observed values. Each payload is bounded at8MiB and uses the strict JSON value rules, but artifact whitespace/key order need not be canonical because the original bytes are hashed. Sample array order may differ; identity is the unique declared sample ID. Compare strings exactly without Unicode normalization or case conversion. These fixture-only restrictions do not limit arbitrary recorded-only score artifacts. Recomputed fixture labels/observations remain producer-supplied claims and need not establish a link to actual model outputs.

## Policy and report

Report format prove.verification.v1 includes receipt/registration IDs, scope full|inclusion, policy anchored|integrity-only, selected attempt and outcome, artifact_integrity, record_integrity, score evidence, manifest_anchor, result_anchor, chain_view, model evidence, issuer_identity unverified, execution unverified, coverage and budget-compliance state, errors and limitations. No bare verified evaluation badge. Full integrity checks score recomputation when fixture-exact-v1 is selected; failures cannot disappear behind an anchor status.

Reports include the selected minimum_confirmations threshold. A rejected policy/threshold is null in the report rather than reflecting an arbitrary invalid input. Independent failures use deterministic precedence invalid2, operational5, unsupported4, insufficient3, success0; the presentation cap on error messages never changes that precedence. Reports omit oversized cache source/exported_at strings (over2048 characters) as null and identify them in chain_view.omitted_fields. This affects presentation only, never cache validation or proof checking. Integrity-only leaves proofs and chain data not_checked. Inclusion success is membership_checked, never a full record-consistency verdict.

| Evidence and selected policy | Exit |
|---|---|
| Required hashes/structure/membership and optional built-in score checks pass; both completed anchors meet selected chain policy | 0 anchored |
| Same local checks pass under explicit integrity-only; anchors reported unchecked | 0 integrity-only |
| Malformed core, wrong binding/hash/membership, wrong recomputed fixture score or contradictory declared data | 2 invalid |
| Valid local evidence but required proof pending/missing, or no explicit trusted chain cache | 3 insufficient |
| Unsupported format/profile/algorithm | 4 unsupported |
| I/O, lock, network or other operational failure | 5 operational |

Failure of an evaluation does not itself invalidate its receipt. Inclusions bind a supplied event, index, tree size/root and result/manifest commitments; they report artifacts and coverage not_checked. Invalid evidence outranks insufficient anchors. Verifier code performs no network requests, artifact fetching, imports of producer code or scorer execution. `inspect` is inventory/status presentation, not verification.

## Inclusion interchange

`tallylock proof create RECEIPT --index N --out FILE` emits canonical JSON with closed fields `{format, registration_id, receipt_id, manifest, result, event, index, size, siblings, proofs}`. Format is prove.inclusion.v1. Manifest/result are embedded parsed core objects whose canonical bytes reproduce the declared IDs; event is the complete canonical leaf object. Index/size are nonnegative safe integers, size equals result.records.count, index equals event.index, and both event bindings match the cores. Siblings is an array of lowercase 32-byte SHA256 hex strings consumed exactly by the RFC9162 verifier. Proofs is `{manifest, result}`, each null or base64 detached OTS bytes for the corresponding canonical core. The default JSON operation limit is 8MiB including embedded material; unusually large cores/proofs may require a future explicitly bounded larger inclusion policy, not an unbounded parse.

`tallylock verify --inclusion FILE` checks closed core/event schemas, IDs, selected attempt/profile, inventory and score binding shapes, membership and requested anchor policy. Included attempt_end must have index size-1; an included artifacts-profile artifact must occupy its inventory rank and match its entry. These contradictions are checkable from embedded data even without the full trace. It does not need records.jsonl or artifact files. It must report full-tree, trace-state-machine, actual resource totals, coverage and score recomputation not_checked. Even when a single artifact event matches its inventory entry, availability and whole-run consistency are not established. An inclusion check never emits a full record-validation verdict. Embedded OTS bytes are untrusted bounded data and cannot supply chain trust.

Conversely, an inclusion for the final position of a nonempty tree must contain attempt_end. This directly visible terminal contradiction is rejected even when its membership path and all supplied commitments are correct.

For trace inclusions, reject impossible visible positions and record-count declarations. The first nonterminal record must be sample_start; a retry call needs at least two earlier positions (sample_start and a prior call). A supplied call requires declared calls at least one, or at least two when retry_of is non-null. A completed trace needs at least one terminal, one position per declared call, and two positions per declared sample; an unsuccessful trace with calls needs at least one sample_start as well as its calls and terminal. A completed trace's included sample_start or call needs room afterward for sample_end and attempt_end. These are necessary plausibility bounds only. They do not validate unseen history, actual totals, budget compliance or coverage; those report dimensions remain not_checked.

## Persistence and anchors

Each selected attempt has a new receipt directory; multiple copies of the same frozen manifest may share a registration ID. Finalization is single-writer under `.prove/lock`, created exclusively with an OS advisory lock held for the writer's lifetime. Recovery requires the caller's explicit expected SHA256 of the stale lock bytes and acquires the same OS lock nonblockingly; a live writer cannot be displaced by ordinary recovery. No automatic PID-based stale-lock deletion. Atomically write fsynced temporary files, fsync parent directories, and only publish complete state. Immutable destination publication is no-clobber even if another process creates the destination after an existence check. Retrying identical registration/seal operations may reuse identical bytes; conflicting immutable input requires a new receipt, never overwrite. Interrupted sealing is recoverable from local journal/staging. Partial result.json or records.jsonl must never look finalized. Reject overlapping source-artifact and receipt directory trees to prevent recursively ingesting receipt staging or overwriting source data.

Before publishing any normative files for a seal candidate, check an existing final result. A conflicting result rejects without adding candidate artifacts or changing the finalized tree. A pending local journal binds exactly one complete staged candidate; fresh sealing cannot replace its recovery pointer with another candidate. Identical reuse and explicit recovery revalidate staged/final bindings. Reusing visible hash-identical files after interruption also requires successful file and directory-chain fsyncs before finalization; a previous failed fsync is not repaired by hashing or syncing result.json alone. Publish result.json last. Local stage/journal fields never override actual core, artifact or record validation.

OTS submits exact frozen core file digests, with nonces and standard upstream proof operations. Upgrades atomically replace proof files and preserve old proof bytes; core identities stay fixed. Online calendar endpoints are explicit allowlisted HTTPS origins with request timeouts, backoff for 429/403/5xx, bounded retries and one active request per receipt. URLs embedded in untrusted proofs are not arbitrary outbound authority. Pending, failed submission and malformed proof are distinct.

Detached proofs are limited to16MiB, timestamp-tree depth256 and100000 structural timestamp-node/attestation items before operation evaluation. Use standard upstream SHA256 detached-file semantics and proof operations, with upstream framing/argument/height bounds. A checked Bitcoin witness is sufficient when its message matches an explicitly trusted cached header and its confirmations meet the selected threshold. Choose the earliest qualifying valid witness. Extra contradictory attestations do not erase a valid checked path; report their ignored count without calling those paths valid. If no cached witness is valid and a supplied cached witness contradicts its header, reject invalid evidence. No available header yields insufficient-chain status; checked witnesses below threshold yield insufficient-confirmation status. Pending and unsupported attestations never establish a completed anchor.

Offline anchoring requires an explicitly supplied verifier-controlled prove.chain.v1 cache. Its required fields are `{format, exported_at, source, tip, node, blocks}`, source a provenance string, tip `{height, hash}`, node `{chain, initialblockdownload, blocks, headers, verificationprogress}`, and blocks a mapping of decimal-string heights to `{hash, header, confirmations}`. Header is 80 bytes of lowercase hex; hash matches double-SHA256 reversed header hash; confirmations must equal tip.height-height+1. Source flags cannot authenticate the cache. A coherently fabricated explicitly trusted cache can pass internal checks; independent acquisition remains the auditor's responsibility. No implicit bundle cache is used. Default minimum confirmations six. Output reports the cached tip and never current-chain freshness.

The separate Bitcoin Core exporter uses local configuration/cookie credentials, rejects credentials in endpoint URLs, requires main chain, no IBD and synchronized blocks/headers, reads active-chain headers and tip before/after, and retries bounded snapshot attempts if the view changes. Its `verificationprogress` field is serialized as a canonical decimal string, not a JSON float. Height-map keys have canonical decimal spelling with no leading zeros. It does not deploy a node, validate new consensus or equate explorer data with a locally validated source.

## Compatibility and integration boundary

Package versions may change while protocol v1 stays stable. Unknown normative versions fail explicitly. Generic CLI defaults, examples and installed conformance vectors have no research-project dependency. Optional adapters preserve original logs and account for source semantics; unsupported mappings cannot acquire strict trace claims. External Colony/Ouroboros testing happens against installed versioned artifacts and produces documented feedback before public stable release.

## Receipt file: `tallylock.receipt-file.v1`

Added for TallyLock 0.2, release 1A. Source: docs/roadmap/V0.2_STEP1_RECEIPT_FILE.md (spec r5). Protocol v1 above is unchanged. A receipt file wraps the exact bytes of one TallyLock plan, its ledger and its attempt receipts in one JSON file, so a stranger can check it with one command or one web page.

### Scope

Receipt file v1 accepts only TallyLock plans: artifacts-v1 with recorded-only-v1 scoring, which is all `tallylock run` produces. Any other profile is `unsupported` (exit 4).

A valid plan can be too big for one file. Records alone may be up to 64 MiB, and the file limit is 16 MiB. Export then stops with reason `too_large` (exit 4), names the size and writes nothing. Directory export remains the path for such plans.

### Shape

```json
{
  "format": "tallylock.receipt-file.v1",
  "plan_id": "<64 hex>",
  "plan": "<exact canonical manifest bytes, as a string>",
  "ledger": ["<exact canonical line 1>", "..."],
  "attempts": [
    {
      "attempt_id": "run-1",
      "result": "<exact canonical result.json bytes, as a string>",
      "records": "<exact records.jsonl text>",
      "score_artifact": "<canonical base64, or null>",
      "outputs": null
    }
  ],
  "heads": [
    { "seq": 5, "ots": "<canonical base64 or null>", "tsr": ["<canonical base64>", "..."] }
  ],
  "claim": "<claim line as exported; display only>",
  "label": { "title": "...", "submitted_by": "...", "links": ["https://..."] }
}
```

Every embedded core is stored as a string of its exact bytes (plan, ledger lines, results). No verifier hashes a re-encoded object. Each string must parse under the strict rules and re-encode to itself; otherwise the file is invalid. The default file name is `<plan8>.tallylock.json`.

### Parsing rules

- The outer file is strict JSON: UTF-8, no BOM, no duplicate keys at any depth, no lone surrogates and no number tokens except safe integers (no fraction, exponent or `-0`). Depth: the root value is depth 0, and every value inside an array or object is one deeper than its container; a value at depth 64 is accepted and one at depth 65 is rejected. The outer file need not be canonical, so pretty-printed files are fine, but every embedded core string must be canonical.
- A JavaScript verifier must not trust `JSON.parse` for these rules. A byte-level lexer runs first. It rejects the BOM, malformed UTF-8, lone surrogate escapes, duplicate keys and any non-integer number token. Only then does it parse.
- Base64 is canonical RFC 4648 with padding and no whitespace. Decoding and re-encoding must reproduce the string.
- Limits: the outer file 16 MiB; each embedded core 8 MiB; each OTS proof the protocol v1 limits; each TSR token 128 KiB. Export refuses a score artifact over 1 MiB; that is an export rule, not a protocol rule.
- Number tokens are checked as text before conversion: an optional `-`, then `0` or `[1-9][0-9]*`, within the safe range, and never `-0`. Protocol v1 parsing (`canonical.loads`) applies the same rule from 0.2.
- Unknown fields are rejected everywhere, including inside `label`.

### Field types

| Field | Type and range |
|---|---|
| `format` | exactly `tallylock.receipt-file.v1` |
| `plan_id` | 64 lowercase hex |
| `plan` | string, at most 8 MiB as UTF-8, canonical |
| `ledger` | array of 1 to N strings, canonical. There is no per-line limit beyond the 16 MiB file limit |
| `attempts` | array the same length as `ledger` |
| `attempts[].attempt_id` | string matching `run-[1-9][0-9]{0,4}` |
| `attempts[].result` | string, at most 8 MiB, canonical |
| `attempts[].records` | string, protocol v1 records text, counted against the 16 MiB file limit |
| `attempts[].score_artifact` | canonical base64 of at most 1 MiB decoded, or null. It is null exactly when `result.score` is null |
| `attempts[].outputs` | object or null (stage 14). From 1B an object holds output bytes, checked at stage 18; in 1A anything but null was `unsupported` |
| `heads` | array, possibly empty, of objects with exactly `seq`, `ots`, `tsr` |
| `heads[].seq` | integer from 1 to M (M = ledger length), unique across `heads` |
| `heads[].ots` | canonical base64 of at most 16 MiB decoded, or null |
| `heads[].tsr` | array of 0 to 8 canonical base64 strings, each at most 128 KiB decoded. An entry with null `ots` and an empty `tsr` is invalid |
| `claim` | null, or a string of 1 to 1000 scalar values that passes the text rule, with no leading or trailing space |
| `label` | an object with exactly three fields. `title` is required, 1 to 200 scalar values. `submitted_by` is required, 1 to 100 scalar values. `links` is required, 0 to 10 strings, each matching `https?://[\x21-\x7E]{1,500}` minus the characters `<>"'` (ASCII only). `title` and `submitted_by` pass the text rule and have no leading or trailing space |

Text rule. Lengths count Unicode scalar values. A text field must not contain any of these code points:

- C0 and C1 controls: U+0000 to U+001F, and U+007F to U+009F.
- Invisible formatting characters: U+00AD, U+061C, U+180E, U+200B to U+200F, U+2028 to U+202E, U+2060 to U+206F, U+FEFF, U+FFF9 to U+FFFB, and U+E0000 to U+E007F.
- Any space other than U+0020: U+00A0, U+1680, U+2000 to U+200A, U+202F, U+205F and U+3000.
- Surrogates.

Everything else is allowed. The list is fixed and does not depend on a Unicode version.

Integer rule. An integer is a JSON number token, never `true` or `false`. Python checks `type(x) is int`; from 0.2 the ledger and tally checks do the same.

### Ledger line (closed; both formats have the same fields)

| Field | Type |
|---|---|
| `format` | `tallylock.ledger-entry.v1` or `tallylock.ledger-recovered-entry.v1` |
| `plan_id` | equal to the file's `plan_id` |
| `seq` | integer, 1 or more |
| `attempt_id` | exactly `run-<seq>` |
| `receipt_id` | 64 lowercase hex |
| `outcome` | `completed`, `failed`, `aborted` or `budget_exceeded` |
| `exit_code` | safe integer (it can be negative, which means a signal) |
| `duration_ms` | integer, 0 or more. Time that the computer sleeps is not counted |
| `score` | null, or exactly `{numerator, denominator}` with numerator ≥ 0 and denominator ≥ 1 |
| `argv` | nonempty array of nonempty strings |
| `prev_sha256` | null or 64 lowercase hex |

### Fields read from protocol v1 metadata

Protocol v1 `metadata` is an open object, and the unknown-field rule does not reach into it. The verifier reads only these fields and checks their types. Every other metadata field is committed by the hash and shown as text, never interpreted.

| Field | Type |
|---|---|
| `plan.metadata.tallylock_plan.format` | `tallylock.plan.v1` |
| `...tallylock_plan.plan_number` | integer, 1 or more |
| `...tallylock_plan.max_attempts` | integer from 1 to 10000, equal to `len(plan.attempts)` |
| `...tallylock_plan.argv` | nonempty array of nonempty strings |
| `result.metadata.tallylock_attempt.format` | `tallylock.attempt.v1` |
| `...tallylock_attempt.exit_code`, `duration_ms`, `score`, `argv` | the same types as the ledger line |

The unknown-field rule applies to receipt-file objects (the top level, `attempts[]`, `heads[]` and `label`) and to the ledger line. Inside the embedded cores, protocol v1 schema rules apply as they are. In 1A, `heads` gets structural checks only in the integrity stages: shape, unique `seq` in range, sizes and canonical base64.

### Protocol v1 result and path rules a verifier must apply

Stage 15 checks each embedded result against the plan with the protocol v1 rules. The Python reference is `schema.validate_result`, `paths.validate_paths` and `records.check`. A verifier must apply every rule below, and any failure is `receipt_invalid` at stage 15 for that attempt. Attempts are checked in order. For each one the order is: canonical form, these result rules, the records binding, then the `tallylock_attempt` table. Which rule fails inside one attempt does not change the reported stage or reason.

Result object:

- Exactly the fields `format`, `registration_id`, `attempt_id`, `profile`, `outcome`, `reason`, `inventory`, `records`, `resources`, `score` and `metadata`. `format` is `prove.result.v1`.
- `registration_id` equals `plan_id`. `attempt_id` matches `[a-z0-9][a-z0-9_-]{0,63}` and is declared in the plan. `profile` equals the plan's profile.
- `outcome` is `completed`, `failed`, `aborted` or `budget_exceeded`. A `completed` result has a null `reason`. Any other outcome has a nonempty string `reason`.
- `inventory` is an object. Each value has exactly `sha256` (64 lowercase hex), `bytes` (a counter), `media_type` (a string) and `role` (a string). Media types and roles are free text, except the role `score` below.
- `records` has exactly `path` (`records.jsonl`), `sha256`, `bytes`, `count`, `tree_algorithm` (`rfc9162-sha256`) and `root`. For artifacts-v1, `count` is the number of inventory entries plus one. A completed result has a `count` above 0.
- `resources` has exactly `calls`, `input_tokens`, `output_tokens`, `reasoning_tokens`, `cached_tokens` and `duration_ms`, each a counter or null. For artifacts-v1 every one is null.
- A completed artifacts-v1 result has at least one inventory entry.
- `score` is null or exactly `{path, sha256, bytes, profile, aggregate}`. When it is set, `path` names an inventory entry whose role is `score`, exactly one inventory entry has the role `score`, that entry's `sha256` and `bytes` equal the score's, `profile` equals the plan's scorer profile, and `aggregate` is null or `{numerator, denominator}` with numerator 0 or more and denominator 1 or more. When `score` is null, any number of entries may have the role `score`.
- `metadata` is an object.
- A counter is an integer from 0 to 9007199254740991.

Inventory paths. Each inventory key must be:

- a nonempty string of at most 1024 bytes as UTF-8, already in NFC;
- free of a leading `/`, any `\`, and any control character (U+0000 to U+001F and U+007F to U+009F);
- made of `/`-separated components that are each nonempty, not `.` or `..`, not ending in `.` or a space, free of `:` anywhere, and at most 255 bytes as UTF-8.

Path collisions. For each path, take every prefix of 1, 2, up to all of its components. The full path is a file; every shorter prefix is a directory. Fold each prefix as NFC of its full case folding. Two prefixes with the same fold are allowed only when they are spelled exactly alike and both are directories. So `A/x.txt` with `a/y.txt` collides (one directory spelled two ways), `stderr.log` with `stderr.log/x` collides (a file used as a directory), and `STRASSE.log` with `straße.log` collides (folding maps `ß` to `ss`). `ı.log` with `I.log` does not collide, because `I` folds to `i`, not `ı`.

Records binding:

- The records text is empty or ends with a line feed, and no line is empty. Each line is canonical JSON of at most 1 MiB.
- Its SHA256, byte length, line count and RFC 9162 root over the line bytes equal the result's `records` fields.
- With n inventory entries, line i (from 0) for i below n is exactly `{format, registration_id, attempt_id, index, kind, path, sha256, bytes}`: `prove.event.v1`, `plan_id`, the result's `attempt_id`, `i`, `artifact`, then the i-th inventory path in UTF-8 byte order with that entry's `sha256` and `bytes`.
- Line n, the last, is exactly `{format, registration_id, attempt_id, index, kind, outcome, reason}` with `index` n, `kind` `attempt_end`, and the result's `outcome` and `reason`.

Unicode version. NFC and case folding follow Unicode 15.0.0, the data of Python 3.12's `unicodedata` and `str.casefold`, in every verifier and on every supported Python, whatever Unicode version the runtime itself carries (Python 3.11 to 3.14 carry 14.0 to 16.0; a browser carries its own). Case folding is full case folding (the C and F mappings of CaseFolding.txt), one code point at a time with no context. A code point unassigned in Unicode 15.0.0 is left unchanged by both folding and NFC: it has no folding, no decomposition and combining class 0, and it composes with nothing, so normalization never reaches across it. So the Unicode 16.0 case pair U+10D50 and U+10D70 does not collide, and U+0316 (class 220) sorts before the Unicode 15.0 mark U+1E08F (class 230), so `x` U+1E08F U+0316 is not NFC. `tests/vectors/make_casefold_table.py` writes two tables from Python 3.12, and a test checks that both regenerate byte for byte. The Python reference (`src/tallylock/unicode15.py`) applies `src/tallylock/data/unicode15.json`, which holds the folding, the combining classes, the canonical decompositions and the primary composites; Hangul syllables are composed and decomposed by algorithm. The browser verifier (`web/verify/protocol.js`) applies `web/verify/casefold.js`, which holds the folding and the code points unassigned in 15.0.0, and normalizes each run of assigned code points between them with the engine's own NFC. That gives the 15.0.0 result on any engine with Unicode 15.0 or newer, because the combining class and decomposition of an assigned character never change and no later version adds a composition between characters that already exist. The 0.1 directory and inventory checks share the Python path rules, so they follow Unicode 15.0.0 too; before 0.2 they used the running Python's own data, which differs only for characters whose Unicode data changed between 14.0 and 16.0.

### Integrity rules

1. `sha256(plan) == plan_id`. `plan` is a valid protocol v1 manifest with a valid `metadata.tallylock_plan`.
2. `metadata.tallylock_plan.max_attempts == len(plan.attempts)`, and the attempt IDs are exactly `run-1` to `run-N` in order. The attempt array is the authority.
3. `ledger` is nonempty and each line is canonical in one of the two ledger formats. Every line has `plan_id`. `seq` runs 1, 2, 3 and so on. Line 1 has `prev_sha256: null`, and line k has `sha256(line k-1)`. There are at most N lines.
4. `attempts` has exactly one item per ledger line, in the same order, with the same `attempt_id`. Attempt IDs are unique.
5. For each line and its result, all of these must hold, matching directory ledger verification:
   - `sha256(result) == receipt_id`, `result.registration_id == plan_id`, and `result.attempt_id == attempt_id`.
   - `result.outcome == outcome`.
   - `result.metadata.tallylock_attempt.format == "tallylock.attempt.v1"`, and its `exit_code`, `duration_ms`, `score` and `argv` equal the line's.
   - `result.score.aggregate` (or null) equals the line's `score`.
   - The line's `argv` equals the plan's `tallylock_plan.argv`.
6. Records bind to the result as in protocol v1: raw SHA256, byte count, record count and the RFC 9162 root over the canonical leaves.
7. The `score_artifact` bytes match the result's score inventory entry (`sha256` and `bytes`). All other artifacts are reported as committed, bytes not included, never as checked.
8. Recovered lines are valid. They are shown as "recovered after a crash" with their seq.

### Reason codes and order

Checks run in this fixed order, and the first failing check ends integrity checking. Only that failure is reported, so two verifiers can never disagree about which error comes first. Within a stage, items are checked in array order. Each check is one predicate, and the stage it belongs to is the only place it runs.

| # | Predicate | Reason |
|---|---|---|
| 1 | The raw file is over 16 MiB. This is the only size check at this stage | `too_large` (exit 4) |
| 2 | Not strict JSON (lexical rules) | `malformed` |
| 3 | Top level is not an object with exactly the 8 fields, each of the right JSON kind (string, array, object or null). This check is shallow: values are checked at their own stage | `malformed` |
| 4 | `format` wrong, or `plan_id` not 64 hex | `malformed` |
| 5 | `plan` not canonical, `sha256(plan)` ≠ `plan_id`, not a valid v1 manifest, or `tallylock_plan` fails its table | `plan_invalid` |
| 6 | Plan profile is not artifacts-v1 with recorded-only-v1 | `unsupported` (exit 4) |
| 7 | Attempt array is not `run-1` to `run-N`, or `max_attempts` ≠ N | `plan_invalid` |
| 8 | `ledger` is empty, or any ledger string is not canonical or fails a ledger-line type (for `attempt_id`, only the pattern `run-[1-9][0-9]{0,4}`) | `malformed` |
| 9 | Two lines share a `seq` | `duplicated` |
| 10 | The set of `seq` values is not exactly 1 to M | `removed` |
| 11 | `seq` values are not in ascending order | `reordered` |
| 12 | A `prev_sha256` chain break, or `attempt_id` ≠ `run-<seq>` | `edited` |
| 13 | M > N | `too_many` |
| 14 | `attempts` length ≠ M; an item is not an object with exactly `attempt_id`, `result`, `records`, `score_artifact` and `outputs`, each of the right kind (checked in that field order); or an `attempt_id` ≠ its ledger line's | `malformed` |
| 15 | A result is not canonical; fails protocol v1 result validation against `plan` (this includes `registration_id` = `plan_id` and a declared `attempt_id`); its records do not bind; or `tallylock_attempt` fails its table | `receipt_invalid` |
| 16 | Only the comparisons that protocol validation does not do: `sha256(result)` ≠ `receipt_id`; `result.attempt_id` ≠ the line's; `outcome`; the four `tallylock_attempt` fields; the score aggregate; or the line's `argv` ≠ the plan's `argv`. They are checked in that order, and the report names the field | `edited` |
| 17 | A score artifact is not canonical base64, decodes to more than 1 MiB, does not match `result.score` being null, or does not match its digest and length (checked in that order) | `artifact_mismatch` |
| 18 | An attempt's `outputs` is not null and its key set differs from the expected path set (every inventory path except the score path), or a value is not canonical base64, or a decoded length differs from the inventory, or a SHA-256 differs (checked in that order, attempts in seq order, paths in UTF-8 byte order). Changed in 1B; 1A refused any non-null `outputs` as `unsupported` | `artifact_mismatch` |
| 19 | A head fails its row in the field table. Base64 is checked before decoded size, both under this reason | `head_invalid` |
| 20 | A `claim` that is not null fails its field row (type, length, text rule, or a leading or trailing space). Grammar and comparison are never checked here; they belong to the claim row only | `malformed` |
| 21 | `label` fails its field row | `label_invalid` |

Predicates 9 to 11 follow the order directory ledger verification uses: duplicated, then removed, then reordered. Decoded-size limits are checked at the stage of their field, never at stage 1.

Every failure is exit 2, except `unsupported` and `too_large`, which are exit 4. The report gives the reason code, the seq where there is one, and the field name. The kind names match `LedgerError` kinds wherever one exists.

### What a valid file proves about completeness

An intact receipt file shows that every hash in it agrees: the plan, attempts 1 to M in order, their results and records. On its own, that does not show when the file was made, or that it was not rebuilt from scratch. That needs a timestamp proof on head M or a digest obtained earlier. Without a checked proof, a result says only that the file is consistent with its own hashes. A shorter valid prefix is also a valid file, so every report states the limit in `completeness`:

- If M < N: "This file holds M of the N attempts this plan allows. It cannot rule out later attempts left out of the file."
- If M = N: "This file holds all N attempts this plan allows. Runs made outside TallyLock can never be ruled out." (The 0.3 gate report says "the 1 attempt" when N is 1. `tallylock score` reads a plan in its repository, not a file, and says "This plan holds M of the N attempts that it allows.") The text of `tallylock verify FILE` for a person has these sentences only when something is wrong with the file. Otherwise its first lines say the same.

The registry's rule that a claim must cover the latest head stays with the registry, because the registry holds the full directory.

### The first line

`tallylock verify FILE` and the page open with one sentence for the whole file (from 0.3). The first condition that holds chooses it, so a sentence never hides a worse one:

| When, in this order | The first line |
|---|---|
| The integrity is `broken`, and the field that failed is a `format` (its name is `format` or ends in `.format`) | `This file is damaged, or a later version of TallyLock made it: ` and the reason in words, with its code, attempt and field |
| It is `broken` with the reason `malformed`, `head_invalid` or `label_invalid` | `This file is damaged or not complete: ` and the same |
| It is `broken` with any other reason | `This file was changed after it was made: ` and the same |
| It is `unsupported` | `This version of TallyLock cannot check this file: ` and the same |
| The import row is `inconsistent` | `The recorded runs are intact, but the import check of this file failed.` |
| `--reimport` gives other case results | `The recorded runs are intact, but the case results do not follow from the export in this file.` |
| A token or an OTS proof does not match its ledger head, or an OTS proof cannot be read | `The recorded runs are intact, but a timestamp in this file is damaged or not genuine.` |
| The claim row is `mismatch` | `The recorded runs are intact, but the claim in this file does not match them.` |
| The claim is not a claim line | `The recorded runs are intact, but the claim in this file is not a TallyLock claim line.` |
| A token is damaged (see "Token kinds") | the timestamp sentence above |
| A proof row is `unsupported` | `The recorded runs are intact, but some of the proofs in this file could not be checked.` |
| The newest run has a checked time | `These M runs have not changed since D.` With M = N: `All M runs of this record are here, and they have not changed since D.` |
| Only an older run has one | `M runs that fit together, but the newest has no checked time.` With M = N: `All M runs of this record are here, but the newest has no checked time.` |
| No run has one | `M runs that fit together, but with no checked time.` With M = N: `All M runs of this record are here, but with no checked time.` |

M is the number of runs in the file and N the number that the plan allows. In the text for a person a record is one plan with its runs. A folder is what holds several of them: `.tallylock` in a repository. A checked time is the earliest verified RFC 3161 time of a run, or else the time of the Bitcoin block when its proof is `anchored`. It covers that run and all runs before it. D is its day in UTC. The time of a block is set by its miner and can be about two hours off. A proof that was not checked, that is not finished, or that comes from a service that the check does not trust, counts as no time. Anybody can make one for a file that was rewritten from start to end.

`export` checks every file before it writes it. So a file that does not pass is not as it was, and the words "changed after it was made" follow from that. A file that another program put together, and that never passed, gets the same words.

When nothing is wrong, these lines follow the first one:

1. What the date rests on. With a verified RFC 3161 time on the newest run: `Signed at 2026-11-08 04:16 UTC by www.freetsa.org. The date is that service's word.`, and when a Bitcoin block was checked for that run too, `A Bitcoin block of D holds a hash of these runs too.` With a block alone: `The date is that of Bitcoin block H, which holds a hash of these runs.` When only run K, an older one, has a checked time: `The first K runs have not changed since D. If somebody rewrote what came later, it would look the same.` Without any: `A file that somebody rewrote from start to end would look the same.`
2. Only when M < N: `This record has room for N runs, and M are in this file. Later runs may have been left out.`
3. Always: `This file does not show who ran this, what really ran, or how many other tries there were.`
4. `The claim in this file matches its runs.` or `This file makes no claim.`

`tests/vectors/display/verdict.json` holds these sentences, the words for each reason, and the first lines of every intact receipt file in the vectors, also after an online check. Its `examples` have the lines for every kind of file with nothing wrong, with the words for a single run. The page gives the reason for a broken file in its own row, and says "This page cannot check this file." for `unsupported`. A file that is `broken` and no receipt file at all, such as a lock, a results file or a web page, gets other words: `tallylock verify FILE` and the page say "This is not a receipt file", `gate`, `compare --claims` and the page's comparison say it of the baseline or the candidate, and each names the command that writes one. The reasons, the codes and the exit codes are those of a broken file. A file counts as a receipt file when it holds the name of the format, or the fields `plan`, `ledger` and `attempts` (`tests/vectors/display/no-receipt.json`). A Bitcoin check that was asked for and found no block does not change the first line. `tallylock verify FILE` then ends with a line that says why the exit code is 3.

When the check asked for Bitcoin, nothing is wrong and the proof of the newest attempt is still `pending` or has too few confirmations, a line after the words about the date says that this proof is not finished yet, and that this is normal for some hours after a run.

The numbers of the runs in the file come next, in the words of `tallylock score`. When the claim does not match them, a line says what it says instead. Then comes the label, with the words that nobody checked it: title and submitter are what the person who made the file wrote, and no hash covers them.

### Result levels

Each level gets its own row. There is no single "verified" badge.

| Level | Result words |
|---|---|
| Integrity | intact / broken, with the reason code and its attempt and field / unsupported |
| Claim | receipt fields match / do not match (naming each field) / not a TallyLock claim line / no claim. The command leaves this row out where one of the first lines says it. The report always has the note "Number of plans in the repository: not checkable from one file." In its place the text for a person says "This record is number P in the folder that it comes from, and a new folder starts at 1.", with the plan number P. When something is wrong with the file, no first line says what the file cannot show, so the text is "This file does not show how many other records were made. This one is number P in the folder that it comes from, and a new folder starts at 1." The claim row never changes the integrity result |
| Time (RFC 3161) | checked by `tallylock verify FILE` and, from 1B, by the page, offline in both. States in "Proof checks after 1B" |
| Bitcoin | `tallylock verify FILE` and the page check the proofs offline and name the blocks. The blocks are checked with `--chain-cache` or `--online`; the page checks them online only when the reader presses "Check Bitcoin online". States in "Proof checks after 1B" |

The claim is checked field by field against what the file recomputes: best, runs, mean, half width, completed, failed, unscored, plan prefix, plan number and ledger prefix. The plan number comes from the committed `tallylock_plan.plan_number`. The "of P plans in repo" count is never compared.

**N of P in repo.** A plan with its runs is called a record in the texts for people. N is its number, and it never changes. P is the highest number that the folder has ever given to a record, as far as it knows, or how many records it holds when that is more, as after a merge. So P is never below N. The next record gets the number P + 1. A record that was deleted leaves a gap, and its [local file](#the-local-file-beside-a-record-036) still knows the number. Nothing checks these files. So the number in one counts only for a record that is not here any more, and only when it is not more than 1000 above the highest number of the records here plus the count of such files. Until 0.3.5, P was how many records the folder held, and a bundle or a folder with a gap could say "10 of 1". A new folder, a fresh clone and an empty `.tallylock` start at 1: no line and no file can show the records of another folder. `tallylock check LINE` compares P in the folder where it runs: as many records with a number up to P have to be there as P says. So a line from a folder with a gap is a mismatch in `plans`. When that is the only one, the text for a person says that everything else matches.

**Several records of one version.** `run --new-record` and `import --new-record` start a new record with the same key: the same commit, changes, command, configs, limit of runs, setup and lock. Its manifest has no field that says so. A run without the option adds to the record with the highest number among those with the key. No file time counts. `score`, `export` and `share` say how many records of the same code and command the folder holds, and which of them this one is. They count records that differ only in `--max-attempts` as well.

Proof rows. The command reuses the protocol v1 checks on the embedded bytes: `rfc3161.verify` against the pinned roots for each token, and the OpenTimestamps checks against an explicit `--chain-cache`, or the `--online` header check. From 1B the page runs the same checks; "Proof checks after 1B" below gives the rules. A head entry must have a unique `seq` from 1 to M. A row is positive only for the latest head, seq M. If only an older head K has a proof, the row reads: "Attempts 1 to K signed at T (or in block H). Attempts K+1 to M have no proof in this file."

### Exit codes of `tallylock verify FILE`

| Result | Exit |
|---|---|
| Integrity intact, claim `match` or no claim, no damaged token, and no Bitcoin check requested or head M anchored | 0 |
| Integrity broken | 2 |
| Integrity intact but a token or OTS proof in the file does not match its ledger head, as in directory verification | 2 |
| Integrity intact but the claim row is `mismatch` or not a TallyLock claim line | 3 |
| Integrity intact but an RFC 3161 token in the file fails its check with `malformed`, `rejected`, `digest`, `binding`, `signature` or `expired` (from 0.3) | 3 |
| Integrity intact, `--chain-cache` or `--online` given, and head M is not anchored (this includes a failed online check) | 3 |
| `unsupported` or `too_large` | 4 |
| Integrity intact, no proof mismatch, and a proof row is `unsupported` because a check budget ran out (from 1B) | 4 |
| I/O or other operational failure | 5 |

`tallylock export PLAN --format receipt` exits 4 with `too_large` or `unsupported` and writes nothing.

### What `export` and `share` say about a file

The JSON reports of `tallylock export --format receipt` and `tallylock share` have a sentence in `missing_runs_note` when M < N, for the person who gives the file away: nobody can tell from it whether later runs were left out, and a plan that allows exactly the runs that are made closes that. It is null when the file holds all the runs that its plan allows. In a report of `share` for two files, `baseline` has one too.

`share` with `--baseline` has a sentence in `order` when both plans were recorded without uncommitted changes and the commit of the new receipt's plan is an ancestor of the commit of the baseline's plan, because then the two files may be the wrong way round. It is null when that is not so, when the repository of the file does not have both commits, and for one file. The link is the same with and without it: an old version can also be recorded again later.

### What `compare` says about its two sides

The JSON report of `tallylock compare`, with and without `--claims`, has two texts about what was compared. They stand first in the terminal. `sides` names the two records: `Before: record 6eb6436c, commit 1a2b3c4d. Now: record 91f0aa3e, commit 5e6f7a8b and changes.` "and changes" says that tracked files had changes that were in no commit, and two sets of changes at one commit get a digest each, `commit 5e6f7a8b and changes (1a3a311e)`. When the two commands differ, it shows both. When commit, command and changes look the same, it has what `tallylock score --all` shows to tell such plans apart. When both sides name one commit and one of them has changes, git knows nothing of the order, and `sides` says so. With `--claims` it is null when a file could not be read. `lock_changed` is there with `--claims` only, and only when the locks differ too much to compare, or when one of the two has none. It holds what a `lock_changed` reason of `tallylock gate` holds: in `detail` what changed and what to record for a comparison, and in `cases` the names of the cases that only one of two locks has. `metrics_changed` is there when the [DeepEval metrics](#other-deepeval-metrics) of the two sides differ, and `metrics_unknown` when those of a run are not on record. Both have `detail` and `parts` as in these reasons of `tallylock gate`. They stand in the terminal as warnings below the two records, behind those about errors and about another dataset file, as in the gate. `order` is a warning under the same condition as the one of `share`: git shows that the second side is the older version. It is null otherwise.

### Resolved in the 1A implementation

These points were open in spec r5 and are fixed here as built:

- `label` is always an object, never null. Export fills a missing title with `TallyLock plan <plan8>`, a missing submitter with `not stated`, and links with an empty list.
- At stage 14 the right kind for `outputs` is null or an object; stage 18 then rejects anything not null as `unsupported` (1A only; see stage 18 for 1B).
- Claim `best`, `mean` and `half` are compared as integer counts of thousandths, so `00.742` matches `0.742`. Counts are compared as integers. The 0.1 command `tallylock check` still compares those three as display text; receipt files follow the spec.
- A claim row of `mismatch` or not a claim line gives exit 3, as `tallylock check` does for a claim that does not match.

### Proof checks after 1B (short form)

Release 1B checks the proofs in a receipt file in the Python reference and in the browser page, and both give the same states, kinds and codes. The full contract is docs/roadmap/V0.2_STEP1B_PROOFS.md (spec r4 plus its "Build notes (r4.1)"). It gives every rule below in full, with the Python line it comes from, and a third implementation should code from it. This section names each rule with its limit or its failure kind. The RFC 3161 and OpenTimestamps rules also apply to directory verification, which uses the same code. Directory verification, `tallylock check` and protocol v1 are otherwise unchanged.

#### Flow and precedence (spec Part 1)

`tallylock verify FILE` always checks proofs. The page runs the same checks when a file is dropped, and makes no request for them.

1. Integrity runs first. If it fails, both rows are `not_checked`, with `tokens: []` and `heads: []`, and `seq`, `checked_against` and `providers` null.
2. Heads are taken in `seq` order. Each head's digest is the SHA-256 of the UTF-8 bytes of ledger line `seq`.
3. The time row checks every token of every head: heads in `seq` order, tokens in array order, with no nonce.
4. The Bitcoin row then checks every head that has an `ots`. Every proof is framed, budgeted and evaluated in `seq` order before any request and before any verification, offline and online alike.
5. A mismatch ends the proof check. It is an RFC 3161 `imprint` on any head, or any OpenTimestamps failure kind. The report gets code 2, `time` = `{"state": "mismatch", "text": <message>}`, `bitcoin` = `{"state": "not_checked"}`, `proof_mismatch` = the message, `proof_mismatch_kind` (`tsr_imprint`, `ots_digest` or `ots_unreadable`) and `proof_mismatch_seq`. The messages are "the timestamp token on head S does not match the ledger", "the OpenTimestamps proof on head S does not match the ledger" (a digest mismatch), and "the OpenTimestamps proof on head S could not be checked: <detail>". The detail differs between verifiers, so vectors compare the kind and seq only.

Precedence, in this order:

1. A mismatch wins over everything. Only checks that actually ran can raise one.
2. Otherwise, if either row is `unsupported` (a budget stop), the code becomes at least 4. The page's `roots_damaged` has the same effect. An `unsupported` row never sets the consistency line.
3. Otherwise, if the time row is `checked` or the Bitcoin row is `anchored`, the consistency line becomes "A timestamp proof on head M was checked, so attempts 1 to M existed by the time it shows."
4. Then, if the Bitcoin row was checked against something (`online` or `chain_cache`) and is not `anchored`, the code becomes at least 3.

The time row runs before the Bitcoin row. A stop in one row does not stop or undo the other.

#### RFC 3161 tokens (spec Part 2)

Limits:

| Item | Limit |
|---|---|
| Token (the whole TimeStampResp) | 128 KiB; larger is `malformed` |
| Tokens per head | 8 (stage 19) |
| DER long-form length | 1 to 4 length bytes |
| Certificates in one token | 32 |
| Chain | 8 rounds, so at most 7 intermediates |
| Counted signature checks per file | 4,000 |
| RSA keys | modulus 2048 to 4096 bits; exponent odd, 3 to 2^17 - 1 |
| EC keys | P-256 and P-384 only, uncompressed points |

DER subset (spec 2.2, rules R1 to R10). Every failure here is `malformed` unless named.

- The reader is not recursive and reads one element where the structure expects one. Bounds are checked before every read.
- The high-tag-number form is refused. Tags are compared as whole bytes.
- A length is one byte below `0x80`, or a long form of 1 to 4 bytes with no leading `00` and a value of at least 128. Indefinite length is refused. Content must fit.
- INTEGER: not empty and minimal two's complement, of any length (use big integers).
- OBJECT IDENTIFIER: not empty, last byte without the `0x80` bit, and no subidentifier starting with `0x80`. Every OID read is validated, including unknown ones.
- AlgorithmIdentifier: 1 or 2 items, the first an OID. A second item that is not exactly `05 00` is `unsupported`.
- Times: UTCTime `[0-9]{12}Z` and GeneralizedTime `[0-9]{14}(\.[0-9]{1,6})?Z`, with a real proleptic Gregorian date and no leap second. `genTime` must be GeneralizedTime. Certificate times follow RFC 5280: UTCTime through 2049, GeneralizedTime without a fraction from 2050. A fraction never ends in 0.
- Accepted although not DER: explicit DEFAULT values, unsorted SET OF, unused-bit counts in KeyUsage, and anything inside elements the checklist skips.

Certificates (spec 2.4, resolutions 2 and 3, build notes 13, 14 and 17):

- Exactly one SEQUENCE of `tbs`, `algorithm` and a BIT STRING signature whose first content byte is `00`.
- Version 3 only (`[0] EXPLICIT INTEGER 2`). A missing version element is malformed.
- Issuer, subject and SubjectPublicKeyInfo are SEQUENCEs. The inner TBS signature algorithm equals the outer one byte for byte.
- Extensions sit in `[3]` and have 2 or 3 items. A critical flag is present only as DER TRUE (`01 01 ff`). An extension name seen twice is malformed.
- A CA needs basicConstraints with cA TRUE and, when keyUsage is present, keyCertSign. The signer needs a critical extKeyUsage that includes id-kp-timeStamping. The extKeyUsage value is read even when it is not critical. An unknown critical extension anywhere on the chain is `untrusted`.
- The signer name is the first commonName, decoded by its string type. UTF8String and BMPString decode with replacement. PrintableString and IA5String map each byte above `0x7f` to U+FFFD. Any other type shows each byte outside `0x20` to `0x7e`, and the backslash, as lowercase `\xHH`. A missing or empty name reads "an unnamed signer".

Keys and signatures (spec 2.5, resolutions 4 and 5, build note 21):

- Keys are read only as SubjectPublicKeyInfo: one SEQUENCE of an AlgorithmIdentifier and a BIT STRING that starts with `00`. A grammar failure, or an import the crypto library refuses, makes the check false.
- RSA: the key OID is rsaEncryption with parameters exactly NULL (`unsupported` otherwise), and the key is a SEQUENCE of two positive INTEGERs. Out-of-range sizes or exponents are `unsupported`. The signature must be exactly k bytes and below n. The decoded block must equal PKCS#1 v1.5 with a DigestInfo that carries NULL parameters; no other form verifies.
- ECDSA: id-ecPublicKey with the P-256 or P-384 curve (another curve is `unsupported`). The signature is one SEQUENCE of two INTEGERs with 0 < r, s < n.
- Allowed digests: SHA-256, SHA-384 and SHA-512. Allowed signature algorithms: sha256, sha384 and sha512 WithRSAEncryption, rsaEncryption with the SignerInfo digest, and ecdsa-with-SHA256, SHA384 and SHA512. RSA-PSS, DSA, Ed25519, Ed448 and anything else are `unsupported`.

The checklist (spec 2.6, 31 steps, plus build notes 15 and 16). The first failure ends the check. In order:

1. Token size, then the TimeStampResp, PKIStatusInfo and ContentInfo shapes (`malformed`). A status other than 0 or 1 is `rejected`.
2. EncapsulatedContentInfo is id-ct-TSTInfo. TSTInfo version must be 1 (`unsupported` if it is another INTEGER).
3. The imprint algorithm must be SHA-256 and the imprint must equal the head digest, else `imprint`. A non-SHA-256 algorithm is `imprint` before the imprint value is read.
4. Serial, `genTime` and the stamped nonce are read. Receipt verification passes no nonce, so `nonce` cannot occur.
5. Every certificate in the token is parsed, and any parse failure is `malformed`, even for a certificate never used. CRLs are skipped.
6. Exactly one SignerInfo (`unsupported` otherwise). Its digest algorithm is SHA-256, SHA-384 or SHA-512.
7. SignedData version must be 1 or 3 (`unsupported`; `malformed` if not an INTEGER), and digestAlgorithms must list the SignerInfo digest (`malformed`).
8. Signed attributes have no duplicate types. contentType is id-ct-TSTInfo. messageDigest equals the SignerInfo hash of the TSTInfo DER, else `digest`.
9. The signer is found by subjectKeyIdentifier (SignerInfo version 3 with a `[0]` sid), or by issuer and serial. The sid serial is read before any certificate is compared. No signer is `untrusted`.
10. Binding (below).
11. A signature algorithm that names a hash must use the SignerInfo digest (`unsupported`). The signature over the signed attributes, with the first byte set to `0x31`, must verify (`signature`).
12. Chain (below), then the signer name.

Output: `time` as `YYYY-MM-DDTHH:MM:SS[.f]Z` with trailing fraction zeros removed, `tsa` (the signer name), `policy` as dotted text, `serial` as lowercase hex with `-` when negative, and `root_sha256`.

Binding (spec 2.7, resolution 8, build note 18):

- signingCertificateV2 wins over signingCertificate. Neither present is `binding`. The attribute used must hold exactly one value (more is `malformed`). Only the first ESSCertID is checked.
- The hash is SHA-1 for v1, and SHA-256 for v2 unless an AlgorithmIdentifier names SHA-384 or SHA-512 (another hash is `unsupported`).
- The certHash must equal the hash of the signer certificate (`binding`). It is compared before anything after it is read.
- After the certHash, at most one more item: an IssuerSerial of exactly 2 items. Its GeneralNames holds exactly one `[4]` directoryName, which must equal the signer's issuer (`binding`). Its serial must equal the signer's serial (`binding`). Any other shape is `malformed`.

Chain (spec 2.8):

- The signer must be allowed to stamp, else `untrusted`.
- Each round checks the current certificate. An unknown critical extension is `untrusted`. A `genTime` outside its validity, both ends inclusive, is `expired`.
- A root whose subject equals the current issuer, byte for byte, and whose key verifies the current signature ends the chain. It is `expired` if `genTime` is outside the root's validity.
- Otherwise the next certificate is the first one in the token, not yet used, that is a CA and signed the current one. None is `untrusted`. More than 8 rounds is `untrusted`.
- Validity is checked at `genTime`, never at the current time. Revocation (CRL or OCSP), name constraints, pathLenConstraint and EKU on intermediates are not checked. The page says "Revocation is not checked."

Signature budget (spec 2.8a). One counter per verified file. Each call of the signature check counts: step 11 above, and each chain check whose names match. A chain check refused as `unsupported` before the signature check does not count. A call with the same key, algorithm, message, signature and digest as an earlier call reuses that result and does not count. When the counter is at 4,000, the next counted call is not made. The time row becomes `unsupported` with reason `signature_budget`. Tokens checked so far stay listed, and later tokens are not read, not even their imprint.

Pinned roots (spec 2.9), in this order:

| Order | Name shown | File | Certificate SHA-256 |
|---|---|---|---|
| 1 | DigiCert Trusted Root G4 | `digicert-trusted-root-g4.crt` | `552f7bdcf1a7af9e6ce672017f4f12abf77240c78e761ac203d1d9d20ac89988` |
| 2 | FreeTSA Root CA | `freetsa-root.pem` | `a6379e7cecc05faa3cbf076013d745e327bbbaa38c0b9af22469d4701d18aabc` |

The page ships them in `web/verify/tsa-roots.js` and checks each digest at load. A failure is `roots_damaged` (page only, code at least 4). Adding a TSA is a page release. Only test vectors may replace the roots.

Token kinds: `malformed`, `rejected`, `unsupported`, `imprint`, `nonce`, `digest`, `untrusted`, `binding`, `signature` and `expired`. `imprint` is a mismatch for the whole report. Any other kind rejects only that token: `{seq, state: "rejected", time: null, signer: null, root_sha256: null, reason: <kind>}`. A token that passes is `{seq, state: "verified", time, signer, root_sha256, reason: null}`.

A token that fails with `malformed`, `rejected`, `digest`, `binding`, `signature` or `expired` is damaged or not genuine. It makes the exit code at least 3, also when another token is good (from 0.3; before, it did not count). TallyLock checks each reply before it stores it, so an honest run never leaves such a token. `untrusted` and `unsupported` do not change the exit code, because this check cannot judge such a token. So that a reader cannot miss one, `tallylock verify FILE` and the page name each rejected token in a sentence of its own before the time, five at most, and then say how many more there are.

Time row (spec 7.3). The row carries `tokens`, every item in order.

| State, chosen in this order | When | CLI text |
|---|---|---|
| `checked`, seq M | a verified token on head M | `Attempts 1 to M signed at T by CN.` |
| `older_head`, seq K | a verified token on an older head only; K is the largest | `Attempts 1 to K signed at T. Attempts K+1 to M have no checked proof in this file.`, or `Attempt M has` when it is one |
| `not_verified` | tokens, none verified | `No timestamp token in this file passed its check.` |
| `no_proof` | no tokens | `No RFC 3161 timestamp in this file.` |
| `unsupported`, reason `signature_budget` | the budget ran out | `Not checked: this file needs more than 4,000 signature checks, more than any real receipt. Tokens checked before the limit are listed.` |

T is the earliest verified time on that head, compared as parsed times, never as strings. It is shown as UTC text, never converted.

#### OpenTimestamps proofs (spec Part 3)

Grammar (spec 3.1; upstream `opentimestamps==0.5.0`):

```
proof        = magic major file_hash digest timestamp EOF
magic        = 00 "OpenTimestamps" 00 00 "Proof" 00 bf 89 e2 e8 84 e8 92 94    ; 31 bytes
major        = u8                       ; must be 1
file_hash    = u8                       ; 08 = SHA-256; 02 and 03 parse, then are refused
digest       = 32 bytes                 ; must equal the head digest
node         = *( ff entry ) entry
entry        = 00 attestation / op node
op           = unary_tag / binary_tag varbytes(1..4096)
unary_tag    = 02 SHA-1 / 03 RIPEMD-160 / 08 SHA-256 / 67 Keccak-256 / f2 reverse / f3 hexlify
binary_tag   = f0 append / f1 prepend
attestation  = tag8 varbytes(0..8192)
varuint      = 1 to 9 bytes, 7 bits each, least significant group first
```

- Header checks, in order: magic (`malformed`), major 1 (`unsupported`), a file-hash tag of `02`, `03` or `08` (`malformed` otherwise), SHA-256 only (`02` and `03` are `unsupported`), then the digest (`digest_mismatch`).
- Keccak-256 uses the original Keccak padding, not SHA3-256. Reverse and hexlify of an empty message are `malformed`. Any other op tag is `malformed`.
- Non-minimal varuints are accepted, as upstream does. Values can have 63 bits.
- Attestations: Bitcoin (`0588960d73d71901`) and Litecoin and Ethereum carry a height of at most 2^32 - 1. Pending (`83dfe30d2ef90c8e`) carries a URI of at most 1000 bytes from `A-Z a-z 0-9 - . _ / :`. The payload must be used up exactly, except for unknown tags. Litecoin, Ethereum and unknown tags are counted as unsupported attestations and never used.

Limits per proof: 16 MiB; node depth 256 (the root node is depth 1); 100,000 items (nodes plus attestations); op argument 1 to 4096 bytes; message in at most 4096 bytes (2048 for hexlify); message out at most 4096 bytes; attestation payload 8192 bytes.

Two passes (spec 3.3, resolution 12). Pass 1 frames the proof without computing any op. It reads the header, counts items, checks depth, parses every attestation, and refuses an op equal to an earlier op entry of the same node. It also tracks each message length and applies the message limits, so pass 2 can never fail on a length. It counts the proof's cost, and nothing may be left after the walk. Pass 2 evaluates the ops from the digest and records each attestation with its message. Pass 2 never starts after a pass 1 failure.

Evaluation budget (spec 3.3a, build note 22). Cost of one proof:

- `ops` = the op entries in the tree, with each Keccak-256 entry counted as 6.
- `bytes` = the sum of each op's input message length plus its argument length.

One pair of totals covers a run: one `tallylock verify FILE`, one page check after a drop, or one press of the button. For each proof in `seq` order, pass 1 runs first and its cost is added. If the totals pass 1,000,000 ops or 67,108,864 bytes (64 MiB), that proof is not evaluated, later proofs are not read, and no request is sent. The Bitcoin row is then `unsupported` with reason `ots_budget`. Directory verification applies the same budget across one plan's head proofs, with exit 4. Each proof is evaluated at most once per run.

Evaluation result (spec 3.4). Without a view of the chain, a proof that names a Bitcoin block is `insufficient_chain`, else one with a Pending attestation is `pending`. A proof with neither fails `no_witness` during evaluation, so offline and online give the same mismatch. With a view, a Bitcoin attestation is valid when its 32-byte message equals the block header's merkle root (header bytes 36 to 67). The lowest valid height with at least 6 confirmations wins (`anchored`); a valid one with fewer is `insufficient_confirmations`. When none is valid and a checked header contradicts one, the kind is `contradicted`.

OpenTimestamps kinds: `malformed`, `unsupported`, `digest_mismatch`, `no_witness` and `contradicted`. Inside a receipt file each one is a mismatch: `digest_mismatch` is `ots_digest`, and the rest are `ots_unreadable`.

#### The online Bitcoin check (spec Part 4)

Offline, neither verifier sends anything. `tallylock verify FILE --online` checks the blocks the proofs name against two public servers. The page does the same only when the reader presses "Check Bitcoin online".

Before any request:

- The heads are walked from the newest to the oldest, and the Bitcoin heights of their proofs are collected. A head is taken when the separate heights, its own included, are at most 16, and the ranges for them hold at most 303 headers. The ranges are built with no tip, each top = height + 100, and `top - start + 1` is summed over them.
- A head that does not fit is skipped, none of its heights is collected, and the walk goes on: an older head can name heights that are collected already. A proof that names no Bitcoin block takes nothing and is never skipped.
- The first head in the walk that names a block is always taken. When it does not fit alone, the check fails and sends nothing: more than 16 heights with kind `too_many_heights`, else more than 303 headers with kind `too_many_headers`.
- Within these limits a run makes at most 319 requests. Directory verification keeps only the 16-height rule, and it skips nothing. `--chain-cache` has no limit and skips nothing.

Requests (spec 4.2). Providers in order: `https://blockstream.info/api` (primary), then `https://mempool.space/api`. Requests are sent one at a time:

1. From each provider: `GET {p}/blocks/tip/height`, then `GET {p}/blocks/tip/hash`. A tip height above 2^53 - 1 fails `invalid_tip` at once.
2. `tip` = the lowest tip height. Ranges (spec 4.3): for each sorted height at or below `tip`, `top` = min(height + 100, tip); a height at most one above the previous top extends the previous range. A height above the tip makes no request and stays `insufficient_chain`.
3. From each provider, for each range: `GET {p}/block-height/{h}` for the start and the top.
4. From the primary only, walking down from the top's hash: `GET {primary}/block/{hash}/header`. The double SHA-256 of each 80-byte header must equal the hash asked for (`header_mismatch`).

Only block heights from the proofs, and block hashes the same provider returned, ever appear in a path. No digest, plan ID, file name or file byte is sent.

Each request: at most 3 attempts, a 10-second timeout, and a 120-second deadline for the run (`deadline`). No response, 403, 429 and 5xx are retried after 1 second, then 2 seconds, or later if a readable `Retry-After` asks (`still_failing` after 3 attempts, `wait_too_long` past the deadline). A redirect or any other status fails at once (`http_status`). A reply over 256 bytes is `unreadable`. A reply is trimmed of ASCII whitespace and must fully match its pattern (`malformed_reply`): height `0|[1-9][0-9]{0,15}`, hash `[0-9a-f]{64}`, header `[0-9a-f]{160}`.

Acceptance (spec 4.4), in this order:

- The segments must cover exactly the recomputed ranges (kind null).
- For each header from the lowest height up: the difficulty rule; proof of work against the compact target, which must be above 0 and at most 2^224 - 1 (`work`); and the link to the header below (`link`).
- Every provider's answer for every height must equal the recorded hash (`disagree`).
- The two tip heights may differ by at most 1 (`tips_apart`). Tip hashes are not compared.

Difficulty rule, with `period` = height div 2016. A period in the bundled table must use its nBits (`difficulty`). More than 26 periods past the table fails `table_too_old`. A period already seen in this run must repeat its nBits. A new later period may change the target by at most a factor of 4 per period from the last known one, and may never be more than 4 times easier than the table's last entry (`difficulty`). The spec gives the exact integer tests.

The bundled table is `src/tallylock/data/difficulty.json` (`tallylock.difficulty-table.v1`): the nBits of the first block of 483 periods, heights 0 to 971712, built 2026-11-07T21:57:45Z, SHA-256 `f1befb1f8be1dda7beaeb52c0338bf17f54d0e7245a4779471a2a1da1eeb5d51`. It is usable until period 508, height 1,026,143. Every page release refreshes it. The page ships it as `web/verify/difficulty.js` and shows the table line under every online result.

Online kinds: `deadline`, `unreadable`, `malformed_reply`, `http_status`, `still_failing`, `wait_too_long`, `header_mismatch`, `invalid_tip`, `work`, `link`, `difficulty`, `table_too_old`, `disagree`, `tips_apart`, `too_many_heights` and `too_many_headers`. The spec lists a code and message for each. Any one fails the whole check. There is no partial result and no fallback to one provider. In a receipt-file report the row is then `failed`, with "The online check failed: <message>", and the exit is at least 3. After a successful check, `providers` holds the acceptance summary, else it is null.

After a successful online check, every positive Bitcoin row text holds this sentence: "Two public servers agreed on this block. That is not the same as checking the chain yourself."

A skipped head (since 0.3.2) is not compared with the fetched headers at all, also when one of its blocks was fetched for another head. Its state is `skipped`, and its `height`, `confirmations` and `time` are null. It is neither a success nor a failure, so it changes neither the state of the row nor the exit code. Its proof was still read and evaluated before any request, so a damaged one is a mismatch as always. The row text then goes on: "3 older proofs were not checked, because one check can ask only for a limited number of blocks." With one: "1 older proof was not checked, because one check can ask only for a limited number of blocks." When the row is `anchored`, and only then, this follows: "The newest proof covers every run." The page uses the same words.

#### Bitcoin row (spec 1 and 7.4)

The row has `state`, `checked_against` (`online`, `chain_cache` or null), `providers`, `heads` and `text`. Each `heads` item is `{seq, state, height, confirmations, time}`, where `time` is the header nTime as an integer. Python also adds `required_heights`, which is not compared and not shown.

| State, chosen in this order | When | CLI text |
|---|---|---|
| `no_proof` | no head has an `ots` | `No OpenTimestamps proof in this file.` |
| `unsupported`, reason `ots_budget` | the evaluation budget ran out | `Not checked: proof too large to evaluate. The OpenTimestamps proofs in this file need more than 1,000,000 operations or 64 MiB of hashing.` |
| `failed` | the online check failed | `The online check failed: <message>` |
| `anchored`, seq M | head M is anchored | `Attempts 1 to M are in Bitcoin block H.` plus the sentence above when online |
| `older_head`, seq K | an older head K is anchored only; K is the largest | `Attempts 1 to K are in Bitcoin block H. Attempts K+1 to M have no checked proof in this file.`, or `Attempt M has`, plus the sentence when online |
| head M's state | not checked against anything | `The OpenTimestamps proof in this file was not checked, and a change in it would not show here.` and then what checks it. The rules above find a proof that belongs to another ledger head or cannot be read. Any other changed byte needs the Bitcoin blocks, or the calendars while the proof is `pending` |
| `pending`, head M's state | checked, head M has a proof that no block holds yet | `The proof on head M is not in a Bitcoin block yet (pending). This is normal for some hours after a run. Later, run tallylock refresh in the repository of the runs and export the file again.` |
| head M's other states | checked, head M has a proof | `The proof on head M is not anchored yet (<state>).` |
| `not_anchored` | checked, head M has no proof | `Head M has no Bitcoin proof.` |

The page keeps these states and uses its own sentences where the CLI names flags or raw states (spec 7.3 and 7.4). Vectors compare states and fields, never texts.

Exit precedence for proofs, in one place: a mismatch gives 2; else an `unsupported` row gives at least 4; else a damaged token (see "Token kinds"), or a Bitcoin row checked against something but not `anchored`, gives at least 3. Integrity and claim codes come first, as in "Exit codes" above.

#### Outputs: `--with-outputs` and stage 18 (spec Part 5)

- `tallylock export PLAN --format receipt --with-outputs` puts the bytes of every output file in `attempts[].outputs`. Output files are every inventory path except the score path when `result.score` is not null, so stdout and stderr count too. Keys are in UTF-8 byte order and values are canonical base64. `{}` means included with no output files; null means not included. Export never mixes the two. Every file is read through the no-follow directory reader, so a link anywhere on the path is refused.
- The file limit stays 16 MiB, with no limit per output. A file that would pass it exits 4 with `too_large` and writes nothing. `--with-outputs` without `--format receipt` exits 2.
- `tallylock verify FILE` checks outputs whenever they are present, at stage 18 (see "Reason codes and order"). A value that is not a JSON string fails as non-canonical base64.
- The report's `artifacts` row is `{score, other, other_count, other_checked}`. `other` is `checked` when all `other_count` output files were in the file and matched, `committed, bytes not included` when none were, and `K of N checked; the rest committed, bytes not included` otherwise. The page never displays, previews or offers the bytes.

#### Registry entries as receipt files (spec Part 6)

- `registry/entries/<plan_id>/` holds either exactly `entry.json` and `receipt.tallylock.json` (a receipt entry), or `entry.json` and `.tallylock/` (a plan-folder entry, verified as before). Both, neither, or any other file in a receipt entry fails: "the entry must hold either a receipt file or a plan folder".
- `registry add` stores a receipt entry, built as the board builds receipts: the label is the entry's title, submitter and links, the plan count comes from the claim, and it is never built with outputs. When the plan cannot be one file (exit 4), it stores a plan folder and says why under `stored`. Registry titles follow the receipt label text rule.
- `registry verify` checks a receipt entry offline with proofs. It requires integrity intact, no proof mismatch, a plan ID equal to the folder name, a claim and label equal to entry.json, and a matching claim row. Its `summary` is the tally of the file's ledger, and each entry result names its `kind`.
- `registry add` and `registry verify` also refuse an entry of either kind that the board could not read: the commit in the plan must be text or null, and a setup, when there is one, must be a valid `tallylock.setup.v1`. A receipt file passes its own checks with any commit and setup.
- Both also refuse an entry with a damaged or forged timestamp, as `verify` does (see "Token kinds"). A token of a service that TallyLock does not know, or no token, is no reason to refuse.
- An entry with a file that cannot be read, such as JSON nested thousands of levels deep, is named and left out like any other bad entry. In both kinds of entries a link may not hold a character that nobody can see.
- `board` reads receipt entries from the file and copies the stored bytes unchanged to `receipts/<plan8>.tallylock.json`. It sets `instant_timestamps[].tsa` to null and reads Bitcoin heights from the report, never evaluating a proof twice. The recheck command is `tallylock verify REGISTRY/entries/<plan_id>/receipt.tallylock.json`.
- "Check it in your browser" opens the check page with that receipt already checked when the registry is a clone from GitHub that holds the same bytes in a commit: the address is a share link to the file at the last commit that changed it. Else it opens the page alone. The clone's `origin` decides. So the board of a private repository names that repository, and its links open for nobody else. The report of `board` has the name in `check_links`, or null.
- The board shows the entry's `trust` under Times, in quotes, as the submitter's own word. What was checked stands under Record. An entry says "no checked time" beside its score when no RFC 3161 timestamp that the building machine verified is on any of its runs, and "newest run without a checked time" when one is only on an older run. When no entry has one, the board says that once at the top. Else "How to read this board" explains the words that an entry shows. The page also says whom the records name as their submitter, when that is one to three names, with the number of records for each. It counts names and not submitters, because two names can be two spellings of one (0.3.10).
- `registry/benchmarks.json` is optional: `{"format": "tallylock.registry-benchmarks.v1", "asks": {SHA256: SENTENCE}}`. It says in plain words what a benchmark asks. A key is the SHA-256 of the dataset file that the setup of the plans names, or of a lock. A sentence has 1 to 400 characters, no control characters and no characters that nobody can see. The board shows it in the description of that test as the words of the board's owner, because nothing checks it. `board` stops with exit 2 when the file has another form. `registry verify` does not read it.
- `registry/board.json` is optional too, see [The words of a board](#the-words-of-a-board).
- The scores of a test are in percent when every run recorded a count, such as 107 of 400, and under a lock. Any other number stays as it is, on a scale of its own, and the closed line of the test says "own scale": nobody knows whether a decimal is a share.
- `tallylock registry migrate REGISTRY [--dry-run]` turns every plan-folder entry that verifies into a receipt entry. It builds the receipt as `registry add` does and verifies it as `registry verify` does. It checks that the tally summary equals the folder's, keeps entry.json byte for byte, and swaps a staging copy into place. The old folder is removed only after the swap. Entries that cannot convert stay folders and are reported (exit 3). `--dry-run` writes nothing.
- A `migrate` that did not finish leaves `.migrating-*` or `.retired-*` folders in `entries/`. `registry verify` lists them under `leftovers` (exit 3 even when every entry verifies). `registry migrate`, also with `--dry-run`, lists them and refuses to run (exit 2) until they are removed.

Plans with a lock (0.3):

- The claim of the entry is the whole claim set that export writes into the receipt file (see "The three claim lines"). `registry add`, `verify` and `migrate` check it as `tallylock check` checks a claim set. Then it must equal the claim set of the plan at its latest ledger head. So one line of the set alone, a classic line, and a set in which any line names an older head or another plan are refused.
- The entry also fails when the `import` row is `inconsistent`, whatever its claim says.
- The board puts plans in one section only when their `lock_sha256` is equal, tolerances included. A lock that only adds cases is another section too, although the gate can compare it with the old one (see "A lock that only adds cases"): its pass rates count other cases. The section has one axis. In it, a plan is ranked only against plans with the same recorded dataset, harness, prompt template and decoding settings, by the exact mean of the pass rates. Plans that recorded no setup are ranked among themselves.
- With the profile `deepeval-test-run-v2` a plan has a rank only when its DeepEval metrics are on record, and when the same ones ran in every run in which a case passed or failed: the same names and thresholds (0.3.7). A metric that is marked `flaky` decides nothing and is left out. Each case needs at least one such run. The plan is ranked only against plans that have the same metrics in every case, because an easier metric gives a higher pass rate. The line above each ranking says what differs: `DeepEval metric “Correctness” 0.7 (20 cases)`. Every other plan stands below without a rank, in the order of the titles, and a sentence says why. [The gate](#the-profile-deepeval-test-run-v2) is less strict: there, one owner compares two versions, and on a board strangers compete. What the case results do not hold, such as what a metric asks, does not show on a board either.
- The ranking with the most plans stands first in its section. With equally many it is the one with the oldest verified timestamp, and without timestamps the one with the lower pass rate. An easier test gives a higher one, so the best score would put the easiest test on top. Until 0.3.6 it did.
- Sections are in the order of their oldest RFC 3161 timestamp, not of their scores. A timestamp counts only when the check on the building machine verified it, never because the entry claims it. Nobody can get a timestamp for the past, so a set that someone made up today does not come first. Sections without a verified timestamp come last, in the order of their name and then of their lock digest. From 0.3.10 on the rule holds on every board. The owner can put tests in front of the others with `board.json`, and then the board says so.
- A section shows the first 16 characters of the lock digest, and `entries.json` has all 64. When another section has the same name, or one that looks like it, both say so. A short name from `board.json` and the name on record both count. Two sections of plain plans say it only when `board.json` speaks for one of them alone. The comparison leaves out case, spaces, signs and accents. It takes 0 as o, and 1 and i as l. A letter that is not ASCII matches any ASCII letter or digit at the same place. That is a help for the reader and not a proof. Only the lock digest tells two sets apart.
- The board says for each two ranked plans whether their mean pass rates are clearly apart. It asks the run guard of the noise rule (test D in "The noise rule"), the plan with the higher mean first: `agrees` is clearly apart, `disagrees` is not clearly apart, and with fewer than 3 completed runs on a side there are not enough runs. The tests on single cases are not used. They answer whether any case got worse, and between two different models some case almost always did ([measured](METHODS.md#two-models-on-the-receipts-board)). Pairs that are not clearly apart are in `groups` of `entries.json` with the label "Averages not clearly apart".
- In `entries.json`, the row of such a plan has a `lock` object with `sha256`, `profile`, `pass_rule`, `name`, `case_count`, `tool_ref` and `content_sha256`. Its `score`, `range`, `best` and the `score` of each attempt are pass rates.

#### The page of a board

`board` writes one page with three levels (0.3.10): the tests, each a closed line with a dot for every model, then its models with a mark for every run, then one model with its average, its lowest and its highest run. "The full record" has everything else. The page has one inline script and asks no other site. Without the script, and on paper, everything can be read.

- A test is a lock, or the dataset that the setups of plain plans name. It has a list for each combination of settings, and buttons that say what differs. What stands in one list follows from the rules above. Entries without a rank stand below the lists, always in sight, with the reason.
- The places in a list have no numbers. Between two neighbours stands "These two are too close to call" or "Not enough runs to tell these two apart" when that is so.
- The link of an entry is `#` and a short form of its title, and a link from an older version opens the same entry. The link of a test is `#test:` and its name. No title gives a link with a colon, so nobody can take the link of a test with the title of an entry.

#### The words of a board

`registry/board.json` holds what only the owner of a board can say. Every part of it is optional, nothing checks it, and the page says so. It is a file of its own because a TallyLock before 0.3.10 stops at a key of `benchmarks.json` that it does not know. It never looks at this file, so both can read one registry.

```json
{
  "format": "tallylock.registry-board.v1",
  "tests": [
    {"sha256": "SHA256", "name": "GSM8K", "kind": "Grade school math", "about": "1,319 word problems.", "order": "Sorted by score, but not a ranking."}
  ],
  "owner": {
    "home": {"text": "MY::LAB", "accent": "::", "link": "https://example.org/"},
    "links": [{"text": "How to submit", "link": "https://example.org/submit"}],
    "note": "So far every record here is our own.",
    "font": "/assets/font.woff2",
    "icon": "/favicon.svg",
    "address": "https://example.org/board/"
  }
}
```

- `tests`: `sha256` is the SHA-256 of a dataset file or of a lock, as in `benchmarks.json`, and stands once. The digest of a lock that is on the board gives these words and this place to that lock alone, because a plain plan can name any digest as its dataset. `name` has at most 40 characters and stands in place of the long name, which moves to "About this test". `kind` has at most 60 and stands below the name. `about` has at most 400 and stands above the models. `order` has at most 300 and stands in place of "Sorted by score."
- Nothing on the page follows from a digest that no test has. The words stay when a record of somebody else comes to a test, so read `about`, `order` and `note` again then.
- The tests of the file come first, in its order. The others follow in the order of their oldest checked time.
- `owner`: `home` and up to 6 `links` stand above the title, with texts of at most 40 characters. `accent` is a part of the text in another colour. `note` has at most 400 characters and stands at the end of the page. `address` is the address of the page itself.
- A link begins with `https://`, or with one `/` for a path on the site of the board. `font` and `icon` can only be such a path, so that the page asks no other site.
- No text has control characters or characters that nobody can see. `board` stops with exit 2 when the file has another form or any other key. `registry verify` does not read it.

### Imports and claim types (step 2)

Added for TallyLock 0.2.0b1. Source: docs/roadmap/V0.2_STEP2_IMPORTS_CLAIMS.md (spec r3 plus its "Build notes (r3.1)", which win where they differ). This section is the short form. A third implementation should code from the spec. TallyLock 0.3 adds the profiles `cases-jsonl-v1`, `inspect-log-v1` and `promptfoo-results-v1`: docs/roadmap/V0.3_IMPORT_PROFILES.md. TallyLock 0.3.6 adds `deepeval-test-run-v2`, described below. Protocol v1 and the receipt-file v1 field tables are unchanged: an import plan is an artifacts-v1 plan with recorded-only-v1 scoring, the lock lives in open plan metadata, and the case results are an ordinary score artifact.

#### The lock: `tallylock.lock.v1`

The lock is closed (unknown fields are rejected at every level) and canonical JSON. `lock_sha256 = sha256(canonical(lock))`; claim lines show its first 8 hex as `lock`. It sits at `metadata.tallylock_plan.lock`, and the plan identity gains a `lock` field, so a new lock is a new plan. Plans without a lock keep their identity and key.

| Field | Rule |
|---|---|
| `format` | `tallylock.lock.v1` |
| `profile` | `phoenix-experiment-v1`, `langsmith-runs-v1`, `braintrust-events-v1`, `deepeval-test-run-v1` or `otlp-json-v1`; from 0.3 also `cases-jsonl-v1`, `inspect-log-v1` or `promptfoo-results-v1`; from 0.3.6 also `deepeval-test-run-v2` |
| `set.name` | text, 1 to 200 scalar values |
| `set.tool_ref`, `set.content_sha256` | null, or text up to 256 / 64 lowercase hex. Shown as declared, never checked |
| `set.case_count` | 1 to 10000, equal to the length of `case_ids` |
| `set.case_ids` | case IDs (1 to 128 UTF-8 bytes, text rule, no outer spaces), sorted by UTF-8 bytes, no duplicates, compared byte for byte |
| `pass_rule.conditions` | 1 to 16 conditions, all must hold. Score: `{name, source, test, value}` with `test` one of `>=`, `>`, `<=`, `<`, `==` and a signed decimal string. Label: `{name, source, label_in}` |
| `cost` | null, or `{currency: "USD", basis: "tool_docs" or "lock_declared", scope: "task" or "task_and_eval"}` |
| `interventions` | null, or `{matchers}`: 1 to 16 of `span_name`, `attribute`, `event_name`, `span_type`, `tag`, `metadata` |
| `options` | `{case_id_attribute, cost_attribute}` for `otlp-json-v1`, else `{}` |
| `tolerance` | `{pass_rate, cost_per_finished_task, intervention_rate}`, decimal strings, used only by `compare --claims` |

Decimal strings have one spelling: `(0|[1-9][0-9]{0,15})(\.[0-9]{0,17}[1-9])?`, with an optional `-` for signed values and never `-0`. Each profile allows only some condition sources, label conditions, matcher fields, `cost.basis` and `cost.scope` values (spec 1.3, summary table). A lock outside its profile's "Supports" line is refused by `lock new` (exit 2) and by verifiers (I1).

#### The case results: `tallylock.case-results.v1`

One canonical JSON object per completed import attempt, at inventory path `case-results.json`, role `score`. The ledger score is its `aggregate`. Export files are committed at `import/1-export.json` and `import/2-spans.json`, `import/2-feedback.json` or `import/2-logs.json`, role `import-source`, also for failed imports.

| Field | Rule |
|---|---|
| `format`, `lock_sha256`, `profile` | `tallylock.case-results.v1`, the lock's digest, `lock.profile` |
| `importer` | the TallyLock version that wrote it. Shown, never compared |
| `source` | `{files, declared, ignored_keys}`: the export files as `{path, sha256, bytes}`, the tool's declared `tool_version`, `run_ref` and `dataset_ref`, and up to 64 unknown row keys |
| `verdict` | one per locked case, in lock order: `pass`, `fail`, `error` or `missing` |
| `error` | null, or `task_error`, `score_missing`, `score_ambiguous`, `metric_error`, `score_not_numeric`, `label_missing`; non-null exactly where `verdict` is `error` |
| `human` | booleans: a deciding condition read a human-sourced value |
| `cost` | null when the lock has no cost; else per case null (unknown) or an unsigned decimal string |
| `interventions` | null when the lock has no matchers; else per case null (missing) or an integer from 0 to 1000000 |
| `extra_rows`, `tool_disagreements` | counts. Rows outside the lock are never used |
| `aggregate` | `{numerator: count of pass, denominator: case_count}` |
| `tool` | only with a lock of `deepeval-test-run-v2`, and always there: see [below](#the-profile-deepeval-test-run-v2) |

The importer is a pure function of the lock bytes and the export bytes. From 0.3, `run --import` fails with `import_unreadable` when the command did not write the export file (same device, inode, size, modification and change time before and after). It also puts one line in front of a `cases-jsonl-v1` file that names no run, `{"run":"START TIME-RANDOM"}`, so the committed export is that line plus the file, and two equal runs are two files. An import that fails records a failed attempt with reason `import <code>` and no case results. Importing the same primary export again in one plan (same bytes, same normalized form, or for LangSmith, Braintrust, Inspect AI and promptfoo the same tool-assigned run reference) fails with `import_duplicate_export`.

#### The profile `deepeval-test-run-v2`

New in 0.3.6, written against DeepEval 4.3.7. It reads the same file as `deepeval-test-run-v1` and adds one score: `success`, DeepEval's own verdict on the test case. So cases with different metrics fit under one rule. `deepeval-test-run-v1` keeps its rules. A TallyLock before 0.3.6 calls a lock of this profile not valid (`lock.profile`), and a receipt with one inconsistent.

**The lock.** Condition sources `any` and `automated`, no label conditions, matchers `tag` and `metadata`, cost basis `lock_declared`, cost scope `task` or `task_and_eval`. `lock new` without `--pass-rule` writes the one condition `{"name": "success", "source": "any", "test": "==", "value": "1"}`.

**The file.** The rules of [the 0.3 profiles](roadmap/V0.3_IMPORT_PROFILES.md), 1.3 to 1.7, hold for sizes, strict JSON, numbers, costs, booleans, declared values and ignored keys. The file is one object. These checks run in order:

1. `import_wrong_shape`: it is no object, or it has `testRunData`, the wrapper of `.deepeval/.latest_test_run.json`.
2. `import_unknown_version`: it has `test_cases`, `conversational_test_cases`, `metrics_data`, `metrics_scores` or `test_passed`, or a test case has `metrics_data`.
3. `import_wrong_shape`, for everything else: `testCases` or `conversationalTestCases` is there, and what is there is a list. Each test case is an object with the text `name`, its case ID. When they are there and not null, `trace` and `expectationsData` are objects, and lists of objects are `metricsData`, `classifications`, the lists of parts of a trace (`baseSpans`, `agentSpans`, `llmSpans`, `retrieverSpans`, `toolSpans`) and the `metricsData` of a part. Every metric and classification has the text `name`. In a case, a metric, a classification and `expectationsData`, `success` and `flaky` are true, false or null, and `error` is text or null. The `threshold` of a metric is a number or null.

**The metrics of a case** are its `metricsData` and those of the parts of its trace, without the parts whose `status` is `ERRORED`. DeepEval does not run the metrics of a part that raised, and what the file holds for them can be of another case.

**What decides.** A metric, a classification or `expectationsData` decides when its `flaky` is not true, and its `threshold` or its `success` is not null.

**The score `success`** is 1 or 0, the `success` of the test case.

| In the file | Result |
|---|---|
| A metric or `expectationsData` that decides has a nonempty `error`, or no `score` | `metric_error`. When a metric raises under `assert_test`, DeepEval writes `success: false`, no `score` and no `error` |
| A classification that decides has a nonempty `error` | `metric_error` |
| Nothing decides, or `success` is null | `score_missing`. DeepEval writes `success: true` before any metric runs, so without one it says nothing |

**Any other score name** means the entries of the case's own `metricsData` with that name. The value is `score`. An entry with a nonempty `error` or without a `score` is `metric_error`; `deepeval-test-run-v1` calls the second one `score_missing`. A metric that is itself called `success` decides like the others, and no condition can name it. There is no `task_error`.

**Cost** is `tokenCost`. With the scope `task_and_eval` it is the sum with the `evaluationCost` of the metrics, of the first classification of each name, and of `expectationsData`. When one of them is null or absent, the cost of the case is unknown. **Interventions** match the texts in `tags` and the values in `metadata`. **Declared** are `identifier` as `run_ref`, and `datasetAlias@datasetVersion` as `dataset_ref` when one of the two is filled. One of the three that is not text fails with `import_bad_value`. `tool_disagreements` counts the locked cases whose `success` is not null and is not what their verdict says. **Ignored keys** are the keys of a test case that are not among those of DeepEval 4.3.7: `name`, `input`, `actualOutput`, `expectedOutput`, `context`, `retrievalContext`, `toolsCalled`, `expectedTools`, `tokenCost`, `inputTokenCount`, `outputTokenCount`, `completionTime`, `tags`, `flaky`, `imagesMapping`, `success`, `metricsData`, `classifications`, `expectationsData`, `runDuration`, `evaluationCost`, `order`, `metadata`, `comments`, `trace`, `turns`, `scenario`, `expectedOutcome`, `userDescription`. The used strings are the names of the test cases and of all their metrics.

**`tool`** is what a receipt holds of DeepEval itself:

| Field | Rule |
|---|---|
| `tool.success` | one per locked case: the `success` of the test case, or null when there is none. Always null for a missing case |
| `tool.metrics` | the different metrics of the locked cases, `{name, threshold, flaky}`. `threshold` is null or its exact value as a decimal string, `-?(0\|[1-9][0-9]*)(\.[0-9]*[1-9])?`, of at most 40 characters. `flaky` is true when the file says true, else false. The order is by the UTF-8 bytes of `name`, then of `threshold` with null first, then `flaky` with false first, and nothing is there twice |
| `tool.case_metrics` | one per locked case: the places of its metrics in `tool.metrics`, from 0 on, ascending, each once. Null for a missing case |

`tool.metrics` and `tool.case_metrics` are both null when there are more than 64 different metrics, a name has more than 200 characters, a threshold has more than 40, or `tool.case_metrics` would have more than 20,000 places in all. Check I3 tests the part after every other field and names, in this order, `tool`, `tool.success`, `tool_disagreements`, `tool.metrics` or `tool.case_metrics`. `tests/vectors/evaltool/tool-part.json` pins it.

**Other metrics on the other side.** `gate`, `compare` and the page warn when the metrics that decide are not the same on both sides, because an easier metric can look like a better version. They compare what decided, for each case that both sides have a result for, over the completed runs of each side that are compared:

- The metrics of a case are all that ran in at least one of these runs, each with all its thresholds there and the number of the runs in which each of them decided. A metric that is marked flaky in all of them counts as not there. Only the runs in which the case passed or failed count, because an `error` counts as failed.
- Another threshold is always named: `Correctness 0.7 before, 0.5 now (12 cases)`.
- A metric is named when it decided in every run of one side, and in half of the runs of the other or fewer: `Correctness only before (12 cases)` when it is not there at all now, else `Correctness in 5 of 5 runs before, in 1 of 5 now (12 cases)`. With several thresholds, each one counts for itself. A smaller difference in one case says nothing, such as 5 of 5 and 3 of 5: the metrics of an agent's tools come and go with the path that it takes.
- So what no case shows by itself is counted together, for each threshold over the cases that have it in some run of one side or the other: `Correctness decided in 80 of 80 results before, in 56 of 80 now (16 cases)`. A result is a case that passed or failed in one run, and only cases with results on both sides count. Those that show a change of this metric by themselves are left out. The metric is named when its share of these results differs by 20 points or more, and by 5 results or more on the side with more of them. So 71 of 80 and 68 of 80 stay without a word. The noise rule calls no version better for fewer than 5 results.
- Since 0.3.10 a metric that the newer side has in none of these cases is always named, in however few results it decided: `Correctness decided in 1 of 5 results before, in 0 of 5 now (1 case)`. Somebody can have taken it out, and then an easier test looks like a better version. A metric that is new, or that only some cases have lost, needs one of the rules above.
- TallyLock 0.3.6 named a metric that only one side had, in however few runs, and did not look at the number of runs.
- A case that passed or failed without any metric, by an expectation for example, is one with no metric. So a metric that such a check replaced is named. TallyLock 0.3.6 left the case out and said nothing.
- A case that has no metric and is an `error` in every run, such as one that crashed before any metric ran, is left out. It counts as failed there.

When `tool.metrics` is null in one of these runs, nothing is compared, and they say so in the same place: `The DeepEval metrics of your cases did not fit into the record of these runs, so this cannot show whether they changed.` The record does not say which limit it was, so the sentence names them. `lock new` does say it, about the reference file. TallyLock 0.3.6 said nothing. No answer changes by any of this. `tests/vectors/evaltool/metrics-changed.json` pins the sentences.

**What this comparison cannot see**, because the case results do not hold it: an expectation, a classifier or its expected label; what a metric asks, and the model that judges; and a second metric of a case with the same name, threshold and mark. A change there shows only when it stands in the file of `--dataset`. DeepEval's strict mode does show, because it sets the threshold of most of its metrics to 1. A metric that decides a little less often than before is on record, but not named: when it decided in all 100 results of its cases, it can be missing in 19 of them now without a word, and so many can make a version look better.

#### The import row

`tallylock verify FILE` and the page run it when integrity is `intact` and the plan has a lock. Otherwise the row is `not an import plan`. Attempts are checked in seq order and the first failure ends the row with its reason, seq and field.

| # | Check | Reason |
|---|---|---|
| I1 | The lock fails the lock table or its profile's Supports line | `lock_invalid` |
| I2 | A completed attempt has no score artifact | `case_results_missing` |
| I3 | The artifact is not canonical JSON of at most 1 MiB, or fails the closed shape | `case_results_malformed` |
| I4 | `lock_sha256` or `profile` differs from the lock | `case_results_lock` |
| I5 | `aggregate` is not `{count of pass, K}` | `case_results_aggregate` |
| I6 | A cost string is not an unsigned decimal below 10^9 with at most 18 fractional digits, or `interventions` is non-null for a missing case or null for a case that is not missing | `case_results_malformed` |
| I7 | An attempt that is not completed has a score artifact | `case_results_unexpected` |
| I8 | `source.files` differs from the `import-source` inventory entries; or the first file's digest, or a LangSmith, Braintrust, Inspect AI or promptfoo `run_ref`, repeats an earlier completed attempt's | `case_results_source`, `case_results_duplicate_source` |

Stage 16 already binds the artifact's aggregate to the ledger score and stage 17 binds its bytes to their digest, so I5 binds the claim math to the ledger. An `inconsistent` row gives exit 2, and the claim row is `not_checked` (a claim that is one classic line is still checked). `identical_case_results` lists completed attempts whose `verdict`, `cost` and `interventions` columns equal an earlier one's. It is a disclosure, never a failure. `tallylock verify FILE --reimport` reruns the importer on export bytes included with `--with-outputs` and compares the result byte for byte. The page does the same with its own importers, for the profiles of 0.3 and `deepeval-test-run-v2`.

#### The three claim lines

A claim set is 1 to 4 lines joined by ` | `, in this order, each at most once: classic, pass rate, cost, intervention. Export writes pass rate, then cost and intervention when the lock enables them. Every line names its export format with `via <profile>`. Let K be `case_count`, C the completed attempts, and slots `K × |C|`. Failed attempts count in `runs` and `failed`, never in a value.

```
pass rate (?P<mean>none|[0-9]\.[0-9]{3}) mean (?:± (?P<half>[0-9]\.[0-9]{3}) \(95% CI\)|\(no interval\)), worst (?P<worst>none|[0-9]\.[0-9]{3}); (?P<passed>[0-9]{1,16}) of (?P<slots>[0-9]{1,16}) case runs passed, (?P<errors>[0-9]{1,16}) errors, (?P<missing>[0-9]{1,16}) missing; (?P<runs>[0-9]{1,16}) runs, (?P<completed>[0-9]{1,16}) completed, (?P<failed>[0-9]{1,16}) failed; via (?P<profile>phoenix-experiment-v1|langsmith-runs-v1|braintrust-events-v1|deepeval-test-run-v1|otlp-json-v1|cases-jsonl-v1|inspect-log-v1|promptfoo-results-v1|deepeval-test-run-v2); lock (?P<lock>[0-9a-f]{8}) \((?P<cases>[0-9]{1,16}) cases\); plan (?P<plan>[0-9a-f]{8}) \((?P<plan_number>[0-9]{1,16}) of (?P<plans>[0-9]{1,16}) in repo\); ledger (?P<ledger>[0-9a-f]{8}); tallylock check
```

```
cost per finished task (?:(?P<pbound>at least )?(?P<per>[0-9]{1,18}\.[0-9]{6})|(?P<pernone>none)) (?P<currency>USD|USD as declared), worst (?:(?P<wbound>at least )?(?P<worst>[0-9]{1,18}\.[0-9]{6})|(?P<wnone>none|unbounded)) (?P<currency3>USD|USD as declared); total (?P<tbound>at least )?(?P<total>[0-9]{1,18}\.[0-9]{6}) (?P<currency2>USD|USD as declared), (?P<finished>[0-9]{1,16}) finished of (?P<slots>[0-9]{1,16}) case runs, (?P<unknown>[0-9]{1,16}) with unknown cost; scope (?P<scope>task|task and eval); (?P<runs>[0-9]{1,16}) runs, (?P<completed>[0-9]{1,16}) completed, (?P<failed>[0-9]{1,16}) failed; via (?P<profile>phoenix-experiment-v1|langsmith-runs-v1|braintrust-events-v1|deepeval-test-run-v1|otlp-json-v1|cases-jsonl-v1|inspect-log-v1|promptfoo-results-v1|deepeval-test-run-v2); lock (?P<lock>[0-9a-f]{8}) \((?P<cases>[0-9]{1,16}) cases\); plan (?P<plan>[0-9a-f]{8}) \((?P<plan_number>[0-9]{1,16}) of (?P<plans>[0-9]{1,16}) in repo\); ledger (?P<ledger>[0-9a-f]{8}); tallylock check
```

```
human intervention rate (?P<rate>none|[0-9]\.[0-9]{3}) \((?P<needed>[0-9]{1,16}) of (?P<slots>[0-9]{1,16}) case runs, (?P<missing>[0-9]{1,16}) of them missing, (?P<events>[0-9]{1,16}) interventions\), worst (?P<worst>none|[0-9]\.[0-9]{3}); rule (?P<rule>[0-9a-f]{8}); (?P<runs>[0-9]{1,16}) runs, (?P<completed>[0-9]{1,16}) completed, (?P<failed>[0-9]{1,16}) failed; via (?P<profile>phoenix-experiment-v1|langsmith-runs-v1|braintrust-events-v1|deepeval-test-run-v1|otlp-json-v1|cases-jsonl-v1|inspect-log-v1|promptfoo-results-v1|deepeval-test-run-v2); lock (?P<lock>[0-9a-f]{8}) \((?P<cases>[0-9]{1,16}) cases\); plan (?P<plan>[0-9a-f]{8}) \((?P<plan_number>[0-9]{1,16}) of (?P<plans>[0-9]{1,16}) in repo\); ledger (?P<ledger>[0-9a-f]{8}); tallylock check
```

The math in brief:

- Pass rate. Per completed attempt, `r_i = pass_i / K`, exact. `mean` is their exact mean, `worst` the smallest, and the interval is the claim-math appendix below applied to the `r_i` (`(no interval)` below 2). Errors and missing cases are not passed.
- Cost per finished task. A finished task is a `pass`. Known costs are summed as integer counts of 10^-18 USD over all slots, failed and errored case runs included; a missing case is always unknown. `per = total / finished`, `none` when nothing finished. With any unknown cost, `per` and `total` are lower bounds, rounded down and printed with `at least`. `worst` is the largest per-attempt value: `unbounded` when a completed attempt finished nothing, `at least` when one had unknown cost. `USD` prints for `basis` `tool_docs`, `USD as declared` for `lock_declared`.
- Human intervention rate. A case run needed a human when its count is 1 or more, or the case is missing. `rate = needed / slots`, `worst` the largest per-attempt rate, `events` the sum of counts. `rule` is the first 8 hex of `sha256(canonical(lock.interventions))`.
- Display. Rates to 3 decimals and money to 6 decimals, half to even on the exact fraction, except lower bounds, which round down.
- Comparing. Integers as integers, rates and half widths as integer thousandths, money as integer millionths; `profile`, `lock`, `cases` and `rule` against the lock; every grammar group on its own. Segments out of order or repeated are `not_a_claim`. A new segment on a plan without a lock is a mismatch on `lock`.

`tallylock compare BASELINE CANDIDATE --claims --rule exact` (`tallylock.claim-compare.v1`) gives each claim `worse`, `not_worse`, `unknown` or `not_comparable`. Both files must verify with a consistent import row and have locks equal apart from `tolerance`. Each claim is tested on its headline value and its `worst`, with exact values and the baseline's tolerance (spec Part 4). Since 0.3 the default is [the noise rule](#the-noise-rule-03), which writes `tallylock.claim-compare.v2`.

#### What verifiers check and do not check

Verifiers check that the lock was committed in the plan before the first attempt, that each completed attempt's case results agree with the lock, the ledger and the committed export files, that no export is replayed by bytes or run reference inside the record, and that every number in each claim line follows from the case results by the math above. Since 0.3.6 an import is also refused when it repeats a completed run of another record in the folder with the same key. Older records that cannot be read are passed over, and a receipt file cannot show this. With `--reimport`, Python also checks, as the page does, that the case results follow from the committed export bytes under the frozen profile.

They do not check that the tool's scores, costs or human-intervention records are true, that the export is the tool's real output for that run, that the system under test is the one named, that no other runs happened, that the lock was not chosen after private runs, or that a "human" record came from a human. Imported values are called "recorded" or "declared", never "verified". Readers that predate 0.2.0b1 report such files as integrity `intact` and the claim as not a TallyLock claim line (exit 3).

### Release gate (step 3)

Added for TallyLock 0.2.0b2. Source: docs/roadmap/V0.2_STEP3_RELEASE_CHECK.md (Part 4 the ledger store, Part 5 the gate). This section is the short form; code a third implementation from the spec. The receipt file, protocol v1 and the Part 4 comparison of step 2 are unchanged: `tallylock gate` calls `claimcompare.compare` as it is, and adds policy around it.

`tallylock gate CANDIDATE` reads files only. It runs no git, no network and no eval. Whatever needs git or GitHub (which release is the baseline, ancestry, whether a release is immutable, which stored plans came since the baseline) is decided by the caller and passed in: `--baseline FILE`, `--candidate-commit`, `--baseline-commit`, `--releases FILE`, `--store DIR`, `--earlier-plans FILE`, `--context FILE`. The context is a closed object of declared strings, shown and never used as evidence that a run happened.

Steps and report below are the 0.2 form, which `--rule exact` still writes byte for byte. The default since 0.3 keeps every step and changes how a claim is judged: see [the noise rule](#the-noise-rule-03).

#### The report: `tallylock.release-gate.v1`

| Field | Value |
|---|---|
| `format` | `tallylock.release-gate.v1` |
| `code` | the exit code: 0 `pass` or `recorded`, 3 `blocked`; 2 invalid arguments and 5 an unreadable file come as the usual error report |
| `verdict` | `blocked` when any reason has severity `block`, else `pass` (`recorded` with `--record-only`) |
| `reasons` | `{code, severity, claim, detail}` in step order; severity `block`, `warn` or `note`; `detail` is a fixed sentence with numbers filled in. With the noise rule some have more keys: `cases`, `parts`, `accept` and `new_lock` (see "New reasons") |
| `tallylock_version`, `policy` | the version that ran and every option's effective value |
| `candidate`, `baseline` | `{file_sha256, plan_id, head, diff_clean, lock8, set_name, ledger8, runs, completed, failed, time, claim_set}`; the baseline adds `source` (`release` or `file`) |
| `compare` | null, or the whole `tallylock.claim-compare.v1` result |
| `anchor` | null, or `{file_sha256, plan_id, head, tag, lock8, compare, claims}` |
| `earlier_plans` | `{count, blocked, plans: [{plan_id, head, lock8, lock_differs, claims, stored_verdict}]}` |
| `store_tip` | null; only the release action's `attach` step sets it |
| `claims` | `pass_rate`, `cost`, `interventions`: `worse`, `not_worse`, `unknown`, `not_comparable`, `not_compared` or `disabled` |
| `tolerance` | `{baseline, candidate, widened, narrowed}` |
| `identical_to_baseline`, `identical_case_results` | `{seq, same_as: {side, seq}}` |
| `context`, `no_baseline`, `trust` | the declared context; null or `{value, ...}` with `first_adoption`, `not_found` or `not_requested`; the trust sentences in order |

#### Steps

Steps run in order; a step whose input failed adds nothing.

1. G-1: the candidate must verify with proofs: integrity `intact`, no proof mismatch, claim row `match`, and import row `consistent` when it has a lock. Else `candidate_not_valid` (or `candidate_unsupported`), block, in both modes, and nothing else runs.
2. G-2 to G-5: the plan head equals `--candidate-commit` (`candidate_wrong_commit`); the tracked diff is empty (`candidate_dirty`, warn with `--allow-dirty`); the newest head has a checked RFC 3161 token unless `--no-require-timestamp` (`no_timestamp`); failed attempts are at most `--max-failed-runs`, default 0 (`too_many_failed_runs`). With `--record-only` these warn and the gate stops here.
3. G-7 and G-8: a plan without a lock blocks (`candidate_no_lock`). Without a baseline file, `no_baseline` is `not_requested` (warn), `first_adoption` or `not_found`. `first_adoption` holds only when no release in `--releases` carries a receipt for this gate and no gate report for this gate's name in `--store` says `pass`. Under the default `--on-no-baseline first-only`, `first_adoption` warns and `not_found` blocks.
4. G-9 and G-10: the baseline verifies as in G-1 (`baseline_not_valid`, `baseline_unsupported`, `baseline_no_lock`); its plan head equals `--baseline-commit` (`baseline_wrong_commit`); the same plan on both sides warns (`same_plan`); a release the context marks not immutable warns, or blocks with `--require-immutable-baseline` (`baseline_mutable`).
5. G-11 and G-12: the Part 4 comparison runs unchanged. Its `different_lock` is `lock_changed`, block unless `--on-lock-change accept`, and claims are `not_compared`.
6. G-13 to G-16: a wider candidate tolerance blocks (`tolerance_widened`), a narrower one is a note; a candidate attempt whose primary export has the same SHA-256 as a baseline attempt's blocks (`replayed_baseline_export`); identical verdict, cost and intervention columns warn (`identical_to_baseline`, `identical_case_results`, block with `--on-identical block`); `worse` blocks (`claim_worse`); `unknown` blocks unless the claim is in `--allow-unknown` (`claim_unknown`).
7. G-17: with `--anchor FILE --anchor-commit SHA --anchor-ancestor`, steps 4 to 6 run again against the anchor, each reason prefixed `anchor_`. A head that differs, or no `--anchor-ancestor`, is `anchor_wrong_commit`.
8. G-18: each plan in `--earlier-plans` is built into a receipt file from `--store` and compared with the baseline, adding no reasons. It counts as blocked when a claim is `worse` (a plan under another lock only by its stored report) or its newest stored gate report says `blocked`. Any blocked plan adds `earlier_plans_blocked`, warn or block with `--on-earlier-blocked block`.

Since 0.3.7 both rules block a version whose runs gave [no usable results](#runs-without-results), whatever any option says. The steps above are otherwise as they were: with `--rule exact` the codes `no_results`, `mostly_errors`, `baseline_no_results` and `baseline_mostly_errors` are added only when nothing else blocks. Both rules also take [`--on-lock-change accept:DIGEST`](#accepting-one-changed-lock), and releases without results in `--releases`.

`--summary-md PATH` writes the GitHub job summary: at most 900 KiB, every string from a file or the context escaped (control and bidi characters as `\u` escapes, Markdown characters with a backslash, at most 200 characters), no raw HTML, and the claim set in a fence longer than any backtick run inside it.

### The noise rule (0.3)

Source: docs/roadmap/V0.3_FLAGSHIP.md, Part 1, Part 2.1 and A-5. It is the default of `tallylock gate` and `tallylock compare --claims`; `--rule exact` is the 0.2 rule. The vectors in `tests/vectors/noise/` give per-run results and every field that must come out, and their README fixes the order of the decision. They are enough to check a second implementation.

Both sides share one lock. `nA` and `nB` are the completed runs of the baseline and the candidate, and `n` is their sum. `x_i` and `y_i` count the runs in which case `i` passed; `m_i` is their sum. When both files hold the same plan, only the candidate's runs after the baseline's last ledger line count.

| Claim | Test | Level |
|---|---|---|
| Pass rate, test D | Given `m_i`, `y_i` is hypergeometric. The p value is the exact lower tail of the sum of `y_i` over cases with `0 < m_i < n`. The run guard must agree: a one-sided pooled t test on passes per run at 2.5%, over all runs or without the candidate's `j` lowest ones, for any `j` from 1 to `floor(nB / 2)` | 2.5% |
| Pass rate, test B | Among the cases with `m_i = nA`, the binomial tail of the cases that passed every baseline run and no candidate run, each with chance `1 / C(n, nB)` | 1% |
| Human intervention rate | Tests D and B, where a case that needed a human or is missing takes the place of one that did not pass. The guard stays at 2.5% | 0.5% each |
| Cost per finished task | One-sided Welch test on the cost per finished task of each usable run | 0.5% |
| Plain score | One-sided Welch test on the scores | 5% |

Everything that decides is an integer or an exact fraction. When the exact convolution of test D would be larger than 2^22 bits, a normal form with a continuity correction replaces it and `p` is null.

A claim is, in this order:

1. `unknown`, `too_few_runs`, with fewer than 3 completed runs on a side.
2. `worse`, when a test is significant (test D only when its guard agrees) and the headline moved the wrong way beyond the baseline's tolerance.
3. `unclear` with the warning `runs_disagree`, for the pass rate and the interventions, when a very bad baseline run hides that the claim would be `worse`, and the claim would not be `unknown` by step 5. See [below](#a-baseline-run-that-hides-a-drop).
4. `not_worse` and `better`, when the headline moved the right way and a test with the sides swapped is significant.
5. `unknown`, `too_few_runs`, when the check is too weak. `would_notice` is the smallest number `c` of broken cases that test B calls significant among `c` plus the cases with `m_i = nA` that did not break. The check is too weak when there is no such `c`, or when it is over `ceil(k * d)` for the `k` cases of the lock, where `d` is `--min-detectable` (default 0.10) or the tolerance when that is larger. For a cost the bound is a Welch half width of 25% of the baseline cost, or the tolerance when that is larger; it does not apply when the baseline cost is 0. For a score it is the tolerance or `--min-detectable` times the largest absolute score of the baseline, whichever is larger: a candidate cannot widen the bound it is judged by. For the first two claims the sentence of `too_few_runs` names the smallest equal number of runs a side that would do with the same cases.
6. `unclear` with the warning `runs_disagree`, when test D is significant, its guard does not agree and the headline moved beyond tolerance.
7. `unclear`, when the headline moved the wrong way beyond tolerance.
8. `not_worse`.

#### A baseline run that hides a drop

Sort the baseline's runs by their number of good cases, lowest first, equal ones in the order of the plan. For `j` from 1 to `floor(nA / 2)`, run `j` stands apart from the `m = nA - j` runs after it when both hold:

- Test D at 0.5%, with those `m` runs as the baseline and run `j` alone as the candidate, is significant.
- With `m` of 3 or more: `gap > 0` and `gap^2 >= t^2 * s^2 * (1 + 1/m)`, where `gap` is the mean of the `m` run totals minus the total of run `j`, `s^2` is their sample variance and `t` is the table value at 0.5% for `m - 1` degrees of freedom.

If run `j` stands apart, and next to the `m` runs the candidate would be `worse` by step 2, where two runs a side are enough, then the first `j` runs hide a drop. The smallest such `j` counts. For the interventions a good case is one that needed no human, so these are the runs with the most interventions, and the claim's own levels apply.

`runs_disagree` in the claim says whose runs disagree: `{side: "baseline", runs}` here, `{side: "candidate", runs: []}` in step 6, else null. `runs` holds the attempt numbers of the runs to look at, in rising order. The sentence of the warning names at most 10 of them.

Costs and plain scores have no such step.

#### Unknown costs

Unknown costs keep a cost `unknown` as in 0.2, with one change: a candidate whose cost is only a lower bound is `worse` only when at least 3 runs show it by the same Welch test on their known costs.

#### `tallylock.claim-compare.v2` and `tallylock.release-gate.v2`

`tallylock.claim-compare.v2` is `{format, reason, same_plan, added_cases, baseline, candidate, min_detectable, pass_rate, cost, interventions, score, setup}`, closed, and only where they apply `error_results` ([results that are errors](#results-that-are-errors)) and `dataset_changed` ([another dataset file](#another-dataset-file)). Each claim is null when it does not apply, else an object with its state and evidence: runs, observed values as exact fractions, worst runs, the test with `p`, up to 50 broken and 50 newly fixed case IDs, and in `fell` and `rose` up to 50 other cases that got worse and up to 50 that got better, with their counts. `fell` and `rose` decide nothing: one case alone can move by chance. `tests/vectors/noise/README.md` lists every field. When the scores of both sides have a least common denominator of more than 8,192 bits, `reason` is `scores_too_long` and nothing is compared. Since 0.3.7 `compare --claims` adds `failures`, with a list for each side, when runs failed. When half of a side's results or more are errors or missing, its `reason` is `mostly_errors`: it says nothing of the claims, as `gate` does, and `results` holds [the numbers](#runs-without-results) of each such side.

`tallylock.release-gate.v2` has the fields of v1 and one more, `earlier_verdicts`. `anchor` gains `diff_clean`, and `candidate` gains [`plan_number`](#making-a-run-again). `baseline_days_older` stands there only when something was compared, the time of the newest run was checked on both sides (`time` is `checked`), and the baseline's is more than 7 days before the candidate's. Then it is the number of whole days between the two, and [the texts say so](#an-old-baseline). `claims` gains `score`, states gain `unclear`, and `policy` gains `rule`, `min_detectable`, `on_unclear`, `score_direction`, `score_tolerance`, `on_command_change` and `on_dataset_unknown`. Since 0.3.7 `candidate`, `baseline` and `anchor` can have [`failures` and `results`](#runs-without-results), and `anchor` can have [`baseline`](#a-base-branch-that-was-worse-already). Since 0.3.8 the report itself can have [`never_passed`](#cases-that-passed-none-of-the-runs) and [`new_lock`](#a-lock-that-is-behind-its-eval). All of these stand there only when they have something to say. Readers of stored gate reports accept v1 and v2. `identical_to_baseline` and `identical_case_results` are notes by default, because a steady eval gives equal results; `--on-identical` takes `note`, `warn` or `block`, and `--rule exact` keeps the default `warn`.

New reasons:

| Code | Severity |
|---|---|
| `too_few_runs` | block, or warn when the claim is in `--allow-unknown` and both sides have 3 runs |
| `claim_unclear` | warn, or block with `--on-unclear block` |
| `runs_disagree` | warn, next to `claim_unclear`: test D is significant and its guard does not agree, or baseline runs far below the others hide a drop |
| `cases_broken` | warn: test B is significant and the average did not move beyond tolerance |
| `drop_within_tolerance` | note: the test (D with its guard, or Welch) is significant, and the headline moved the wrong way within tolerance |
| `errors` | warn: a tenth of the compared results of a side or more are errors, or, when nothing was compared, of the candidate's completed runs (see [below](#results-that-are-errors)). With the prefix `anchor_` it is about the anchor's results |
| `dataset_changed` | warn: both sides recorded the digest of their dataset file, and the two differ (see [below](#another-dataset-file)). With the prefix `anchor_`, a note |
| `metrics_changed` | warn: the DeepEval metrics that decide are not the same on both sides (see [below](#other-deepeval-metrics)). With the prefix `anchor_`, a note |
| `metrics_unknown` | warn, since 0.3.7: the DeepEval metrics of a compared run did not fit into its record, so nobody can see whether they changed (see [below](#other-deepeval-metrics)). With the prefix `anchor_`, a note |
| `tool_disagrees` | note: the lock and the eval tool do not agree whether some of the candidate's cases passed (see [below](#a-lock-and-its-eval-tool)) |
| `cases_not_locked` | warn: the candidate's results hold rows that the lock does not list, in at least one run. They were not compared (see [below](#a-lock-that-is-behind-its-eval)) |
| `cases_added` | note: the candidate's lock has cases that the baseline's does not have (see below). They were not compared |
| `no_results`, `mostly_errors` | block, since 0.3.7: the candidate has no usable results (see [below](#runs-without-results)). With the prefix `baseline_` it is the baseline, with `anchor_baseline_` the anchor |
| `few_results` | since 0.3.7: nothing was compared, and only 1 or 2 runs of the candidate gave results. Block when other runs failed and a comparison is wanted, else warn |
| `candidate_damaged_timestamp` | block, or warn with `--no-require-timestamp` or `--record-only`: an RFC 3161 token in the candidate fails its check, also when another one is good. `tallylock verify` gives such a file exit code 3 |
| `baseline_damaged_timestamp` | warn: the same in the baseline, or, with the prefix `anchor_`, in the anchor. The recorded runs do not depend on it |

`lock_changed` between two locks says what differs, such as "1 case is gone", and what to do about it. The reason then has one more key, `cases`, with the names of the cases that only one of the two locks has: `gone` and `new`, each with `count`, `cases` (at most 50 IDs in UTF-8 byte order) and `left_out`. The texts show at most five of each. `metrics_changed` and `tool_disagrees` speak of names inside a sentence. When they know them, the reason has one more key, `parts`: the sentence with the names, as a list in which text and name take turns, beginning with a text. So each writer can show a name in its own way. `detail` never holds a name. Two reasons have a key that is there to be pasted: `accept` in [`lock_changed`](#accepting-one-changed-lock) and `new_lock` in [`cases_not_locked`](#a-lock-that-is-behind-its-eval).

#### How small a change the check could have seen

A change can break a few cases outright, or make many cases fail a little more often. `would_notice` is about the first and decides whether the check is too weak. `half_width` in the `test` of `pass_rate` and `interventions` is about the second and decides nothing. It is a drop of the pass rate, or a rise of the intervention rate, spread as thin as it can be: in each of `d` cases that were good in every run, one more candidate run is not. With `V0` for the variance that test D gives the compared results, `z` for its level (1.959963984540054 at 2.5%, 2.5758293035489004 at 0.5%), `n = nA + nB` and `k` compared cases, `d` is the smallest whole number up to `nB * k` with

- `d * nA / n > 1/2`, and
- `(d * nA / n - 1/2)^2 >= z^2 * (V0 + d * nA * nB / n^2)`.

`half_width` is `d / (nB * k)` as text with 6 decimals, rounded up, and null when no such `d` exists. This is the normal form of test D, also where test D counts every way to deal the passes, so the real limit can be a little smaller. With 5 runs a side in which every case was good, `d` is 9 at 0.5% and the exact test already calls 8 significant.

`half_width_4x` is the same with `4 * V0`, `4 * nA` and `4 * nB`, also in the share: about what four times as many runs could see. For a plain score it is half of `half_width`, rounded up at the sixth decimal, because `half_width` there is a t value times the standard error. All of them are null when a side has fewer than 3 runs, except for a plain score with 2 runs or more. A cost has no `half_width_4x`.

The texts round these numbers up to a tenth of a point, and for a score to 3 decimals. On the terminal and in the summary they name the drop of this comparison beside the number when it is smaller and no test is significant. A pass rate cannot fall by more than it is, and an intervention rate cannot rise by more than 1 minus what it is. When `half_width` is null, or a millionth or more above that, the texts say that a drop of any size can look like noise when it is spread over many cases, but not beside `worse`. They then name `half_width_4x` only when it is below that. When the rate cannot get worse at all, they say nothing about a drop. About broken cases they say something only when some cases were good in every baseline run (`steady`). When there are fewer of these than `would_notice`, they say that the check might not notice if they broke.

#### A lock that only adds cases

Two locks are comparable when their canonical forms without `tolerance` are equal, or when they differ only in `set` and every case ID of the baseline's set is also in the candidate's, which has at least one more. Then the comparison runs on the baseline's cases only: from each candidate run it takes the verdict, the cost and the interventions of those cases, by case ID, and computes everything as if the run had been recorded with the baseline's lock. `added_cases` in the comparison is the number of the other cases, and 0 when the locks are equal. The gate names them in the note `cases_added`, with how often they passed. The anchor and earlier plans follow the same rule.

A case that is gone or renamed, and any other difference, stays `different_lock`, because leaving a case out can hide a drop. When both sets carry a `content_sha256` and the two differ, the note says that this check cannot see whether the old cases are still the same in the changed test data. `--rule exact` does not know this rule.

#### Accepting one changed lock

`--on-lock-change` is `block`, `accept`, or since 0.3.7 `accept:DIGEST` or `accept:none`. DIGEST is the SHA-256 of a lock in canonical JSON, which `tallylock lock new` prints. `accept:DIGEST` turns `lock_changed` and `anchor_lock_changed` into a warning when the candidate has exactly this lock, whatever lock the baseline or the anchor has. `accept:none` does the same for a candidate without a lock. So the option can stay in a workflow file: the next lock stops the check again. `accept` lets every change pass, as before.

DIGEST has all 64 characters, and the policy in the report holds it in lower case. A shorter one ends with exit code 2: another lock with the same first 8 characters is found in seconds, and the option would let it pass without a word. With the noise rule both reasons have the key `accept`, the value that accepts this candidate.

#### A lock that is behind its eval

When the results hold cases that the lock does not have, `cases_not_locked` has the key `new_lock`: `{cases, command, fill_in}`. `cases` is the number of them, in the run with the most. `command` is a whole `tallylock lock new --replace` that writes the lock again with the cases of the next results file. The profile, the name and the options for its rules follow from the lock in the receipt, and the two paths from the context, `import_path` and `lock_path`. Each value stands in single quotes. One that nobody gave has a word in capitals in its place, such as `COST_FILE`, and `fill_in` lists these words. So has one that begins with `-` or a space, is longer than 200 characters or holds anything else than letters and digits of ASCII, spaces and `_./+,:=@%-`, one with a space behind a colon, which would break a line `run: tallylock ...` of a workflow file, a path that is absolute or holds `..`, and a path of the lock that does not end in `.json`. When the candidate was exported with its outputs, `parts` holds the names of up to ten of the cases (five up to 0.3.9). Since 0.3.8 the reason also has `new_cases`. It is true when something was compared, no run of the baseline had a case outside the lock, and every run of the candidate had the same number of them, with the same names where the file holds the results files. A file without its outputs holds only the numbers, so there the cases of two runs can differ.

Since 0.3.8 the report has the same command in `new_lock`, `{command, fill_in}`, whenever the comment says to write a new lock: for these cases, for cases of the lock that [have no result now](#a-case-without-a-result), and when the lock can be that of another eval, because no run had a result for any case in it (`no_locked_case`) or because half of the results or more are missing. When a case is gone, a new lock ends the comparison, so since 0.3.10 the comment then has a second block: the line `on-lock-change: accept:DIGEST`, which `tallylock lock new --replace` prints with the digest of the lock that it wrote. It is left out with `--on-lock-change accept`.

`--replace` writes over the file at `--out` only when that is a lock, and over no other file. It looks at the file once more right before it writes. When the file has changed since, it stays as it is, and the exit code is 5. Since 0.3.8 it says which cases are gone and which are new, up to 50 of each, because an eval that stopped halfway makes a lock without the rest. The JSON report has them in `cases`, in the form that `lock_changed` has. `cases` is null when there was no old lock.

#### A case without a result

A case of the lock that a run has no result for has the verdict `missing`. It counts as not passed and as needing a human, so a case that was taken out of the eval looks like one that broke. When some cases have a result in at least one compared baseline run and in no compared candidate run, the claims `pass_rate` and `interventions` have one more key, `no_result`: `{count, broken, cases}`. `count` is the number of these cases, `broken` is how many of them are among the broken cases of the claim, and `cases` lists those that `broken`, `fell`, `rose` or `fixed` name. The texts say so beside each of these names, and once behind the first claim that looks worse. There they also say to check first whether anything else got worse, because nothing is compared across a new lock that leaves a case out. A case without a result on either side is not counted: it explains nothing. The other way round, `fixed` has the key `no_result`, `{count, cases}`, for its cases that no compared baseline run has a result for: they were not fixed, they were not run before. The texts list them apart. It decides nothing.

#### Results that are errors

A case whose verdict is `error` has no answer, or no score that can be read. It counts as not passed. When the compared runs of a side hold such results, the comparison has one more key, `error_results`: `{baseline: {errors, results}, candidate: {errors, results}}`, where `results` counts every compared case result that is not `missing`. When some cases have an error in at least one compared candidate run and no result in the others, so that no candidate run answered them, `pass_rate` and `interventions` have the key `errored`, with the same three fields as `no_result`. A case that no compared baseline run answered either is not counted. The texts write "an error or no result in every candidate run" beside these names, and the comment "only errors or no result now". The other way round, `fixed` has the key `errored`, `{count, cases}`, for its cases that have an error in at least one compared baseline run and no result in the others, and the texts list them apart.

When a tenth of a side's results or more are errors, the gate adds the reason `errors`, always a warning, and the texts say it [right under the answer](#the-order-of-the-reasons): a wrong key or a service that is down looks like a new version that lost everything, and errors in the baseline can make a worse version look better. Below a tenth the texts have one quiet line. With `--record-only`, or when nothing could be compared, the gate counts the errors of the candidate file alone. In the anchor the reason is `anchor_errors`. When half of a side's results or more are errors or missing, nothing is compared at all, as the next section says.

#### Runs without results

Added in 0.3.7. Before, a version whose runs had all failed could pass: `--max-failed-runs` or a missing baseline let it through, and a side with nothing but errors was compared.

A run gave results when it is `completed`, and for a plain score with `--score-direction` also has a score. A side has no usable results in two cases:

- `no_results`: none of its runs gave results.
- `mostly_errors`: half of all its results or more are errors or missing. Up to 0.3.9 it took more than half. All results are the cases of its lock times the runs that gave results.

The candidate then blocks whatever any option says, with and without a baseline and also with `--record-only`, and nothing is compared. The baseline blocks with `baseline_no_results` or `baseline_mostly_errors`. A caller that wants to know whether a file can be a baseline runs `tallylock gate FILE --record-only` and looks for `no_results`, `mostly_errors` and `few_results`.

`failures` says why runs of a side gave no results, as far as the record knows it: a list of `{reason, runs, exit_code, files, import, profile}`, the largest group first. `reason` is `results_file` (it was missing, older than the run or not readable, and the record does not say which), `results_file_too_large`, `results_file_refused`, `no_locked_case`, `repeated_file`, `exit_code`, `no_score`, `stopped`, `not_recorded` or `other`. `import` is the code of the import, and `files` has the name of each results file, or null when the runs of the group do not have the same one. `exit_code` is there when it is the reason, and beside a results file when it is neither 0 nor 1, because many eval tools end with 1 when a case fails. The texts have one sentence for each of the first three groups, and `tests/vectors/display/failures.json` holds them all. They never quote what a command printed, because that can hold a key.

`results` stands in `candidate` when nothing was compared with the baseline, and in a side with `mostly_errors`. Up to 0.3.7 a candidate had it only without a baseline or with `--record-only`. With a lock it is `{runs, cases, results, passed, errors, missing, error_codes}`, and for a plain score `{runs, mean}`. `runs` counts those that gave results, and `results` is `runs` times `cases`.

A receipt without results is no baseline that got lost. An entry of `--releases` can have one more key, `no_results`. When it is true, that release does not count as one that carries a receipt file. A stored gate report with the verdict `pass` whose `candidate.completed` is 0 does not count as a passing one.

#### Cases that passed none of the runs

Added in 0.3.8. A rate does not say which cases it is about. `never_passed` lists the cases that passed in no run: `{count, cases, left_out, unanswered}`, with at most 50 IDs in the order of the lock. With a comparison these are the cases of the baseline's lock that passed in no compared run of either side, and else those of the candidate's lock. `unanswered` is how many of them have only errors or no result in all runs of a side. The key is there only when there is such a case, when the candidate's results can be compared, and when each side that counts has at least 3 runs with results. It decides nothing, and only the comment shows it.

#### A base branch that was worse already

Added in 0.3.7. When the base branch is worse than the last release, every pull request after that is worse than the release too, whatever it changes. So the gate also compares the baseline with the anchor, by the same rule and with the same options. When a claim is worse there as well, `anchor_claim_worse` is a warning for that claim and does not block, and neither does `anchor_claim_unclear` with `--on-unclear block`.

This holds only when the context has `baseline_branch`, so that the baseline is the base branch's own run, and only when the claim of the baseline is still worse with each of its errors and missing results counted as passed. A failure of the service while the base branch recorded its runs opens nothing. In all other cases the check blocks as before: when the baseline has fewer than 3 runs or another lock, or when it is not shown to be worse. When the baseline has a number to name, the texts then name it too, because a slow decline can come in steps too small to see one by one.

`anchor.baseline` holds the comparison, `{compare, claims, already_worse}`, and `results` when the baseline has errors or missing results: `{results, errors, missing}`. It is there only when one of the two reasons would block. When the baseline is a later copy of the anchor's record, only the later runs are compared. Two records of the same plan that share no run are two samples.

This has a price. Once the base branch is worse than the release, only the comparison with the base branch guards it, until the next release. A check of a release has no base branch, and stays strict.

#### Another dataset file

A lock fixes the list of cases and the pass rule. It does not hold what a case asks or how the eval tool checks the answer. When both plans recorded the digest of a dataset file (`setup.dataset.sha256`, written by `tallylock run --dataset FILE`) and the two differ, the comparison with the noise rule has `dataset_changed: true`, and the gate adds the reason of that name, always a warning, and says it [right under the answer](#the-order-of-the-reasons). It changes no state: an easier question or check in that file can look like a better version, and only a person can tell. Nothing is said when only one side recorded a digest or when a recorded setup cannot be read. In an anchor it is a note, because nobody can change that before the next release. For plain scores a changed dataset blocks with `setup_changed`. `--rule exact` says nothing about either.

#### Other DeepEval metrics

A metric that asks for less can make a worse version look better. With the profile `deepeval-test-run-v2` the case results name the metrics that ran in each case, with the threshold and the `flaky` mark of each. When a metric that decides is not the same on both sides, by the rule of [the profile](#the-profile-deepeval-test-run-v2), the gate adds `metrics_changed`, always a warning, and says it [right under the answer](#the-order-of-the-reasons): `The thresholds of your DeepEval metrics are not the same on both sides: Correctness 0.7 before, 0.5 now (16 cases).` It names up to 5 changes, and then says how to see what the change does to the numbers. It changes no state. A metric that is marked `flaky` on both sides decides nothing, so nothing is said of it. When both files hold one plan, only the later runs count as now. In an anchor it is a note. The other profiles do not record thresholds, and `gate --rule exact` says nothing.

When the metrics of a compared run are more than its record holds, or their names or thresholds longer, the gate adds `metrics_unknown` in place of `metrics_changed`. It has the same severity and the same place, because a comparison that cannot see a change must not look like one that found none. [The profile](#the-profile-deepeval-test-run-v2) has the limits, the exact rule, and what no comparison of these files can see.

#### A lock and its eval tool

Some eval tools have a verdict of their own for each case. The pass rule of the lock decides, and `tool_disagreements` counts the cases of a run in which the two differ. When any completed run of the candidate has one, the gate adds the note `tool_disagrees`: `In 1 case your lock says fail and DeepEval says pass, in every candidate run: refund-2. The pass rule of your lock decides.` It names up to 5 cases when the file holds the tool's verdicts, which is so with `deepeval-test-run-v2`, or when it was exported with its outputs. Else it gives only the number of cases and, without a `run_id` in the context, the command that names them. The note stands on the terminal, in the summary and in the report. The comment leaves it out: its reader did not write the lock, and the note says nothing about the change. `--rule exact` does not have it.

#### The order of the reasons

The report lists the reasons in the order in which the checks ran. The terminal and the summary show them in this order: first `errors`, `anchor_errors`, `dataset_changed`, `metrics_changed` and `metrics_unknown`, right under the answer, because they can make all the rest worthless. Then what blocks, then the other warnings, then the notes. [The comment](#the-pull-request-comment) has an order of its own that begins the same way.

#### Plain scores

A plan without a lock is compared by its plain score when `--score-direction higher|lower` is given; without it, `candidate_no_lock` blocks. `--score-tolerance` is the largest move of the mean the wrong way that is accepted, default 0.

| Code | Meaning | Severity |
|---|---|---|
| `lock_changed` | one side has a lock and the other has none | block, or warn with `--on-lock-change` ([more](#accepting-one-changed-lock)) |
| `command_changed` | the command templates differ | block, or warn with `--on-command-change accept` |
| `setup_changed` | the recorded dataset, harness, prompt template or decoding settings differ, only the baseline recorded one of them, or a recorded setup cannot be read | block |
| `dataset_unknown` | a side did not record the SHA-256 of its dataset. `tallylock run --dataset FILE` records it, and checks before every repeat and after the last one that the file is still the same | warn, or block with `--on-dataset-unknown block` |
| `setup_differs` | the model, config files or commit differ: that is the change under test | note |
| `unscored_runs` | a completed run carries no score | block |
| `scores_too_long` | the exact average is too long to write down | block |
| `policy_changed` | with `--store`, the newest gate report of this name that has a score policy used another direction or a smaller tolerance | warn |

#### Numbers in the texts

A report holds rates as exact fractions and p values as text with 4 decimals, rounded up. With the noise rule the texts of `gate` and `compare --claims` say them like this:

- A pass rate and a human intervention rate are percentages with one decimal, rounded half to even. All rates that stand side by side get more decimals, up to 7, while two of them differ and look the same, or while one that is not all or nothing reads 100.0% or 0.0%.
- What a rate lost or gained is in points: from 96.7% to 85.0% is 11.7 points. A limit is rounded up.
- A p value is a count, "2 times in 10,000": the first of 100, 1,000 and 10,000 in which it is a whole number or at least 10, rounded up. "At most" stands before it when a test is significant and "as often as" when it is not. For Welch's test, which is an approximation, it is "about". Where the normal form decided and there is no p value, it is "less than" or "more than" the level of the test.
- A tolerance stands as it was typed, with its meaning behind it when it is not 0: "0.02 (2.0 points)" for a rate, "0.02 (2% of the cost)" for the cost.
- A cost has 6 decimals and a plain score 3, or more while two that differ look the same.

`tallylock compare` says how often chance gives a gap the same way. Claim lines and `tallylock score` keep their form, and so do all numbers in JSON.

#### Text a reader cannot see

Text from a file or from the context is shown with these code points as escapes, `\u{202E}` for U+202E: U+0000 to U+001F, U+007F to U+00A0, U+00AD, U+034F, U+061C, U+115F to U+1160, U+1680, U+17B4 to U+17B5, U+180B to U+180F, U+2000 to U+200F, U+2028 to U+202F, U+205F to U+206F, U+2800, U+3000, U+3164, U+D800 to U+DFFF, U+FE00 to U+FE0F, U+FEFF, U+FFA0, U+FFF0 to U+FFFB, U+1BCA0 to U+1BCA3, U+1D173 to U+1D17A, U+E0000 to U+E0FFF. The list is fixed. It is the text rule of 0.2, every `Default_Ignorable_Code_Point` of Unicode and the blank Braille pattern. `tests/vectors/display/invisible.json` holds it for the gate and for the verify page, and both are tested on every code point. `--rule exact` keeps the escapes of 0.2.

Nothing in such a text can seem to end the quotation marks around it, so that what follows reads as a sentence of TallyLock (0.3.7). `tests/vectors/display/quotation-marks.json` lists the characters that look like such a mark. On the page and on a board, between `“` and `”`, each run of them becomes one `'`, and the page slants the text. `tallylock score --all` does the same between `"` and `"`. Elsewhere on the terminal a name in quotes is escaped as Python writes a string. The other characters of the list are escaped there too, `’` as `\u2019`, but for one between two letters. In Markdown a name stands in a code span.

#### Text on the terminal

In all text for a person, every character that is not printable is written as an escape (`\x1b`, `\u202e`), and so is a line break inside a value, so a file name or a value can neither move the cursor nor make a line of its own. `##[` is written `##\x5b`, because a GitHub runner obeys `##[command]` wherever it stands in a log line. The summary and the comment do the same, and `--json` writes `##\u005b`, which is the same JSON value. What your own command prints is passed on unchanged.

#### Making a run again

A plain `tallylock run` adds to the record that is there, so a bad run stays in it. The sentences for `too_many_failed_runs`, `runs_disagree`, `errors` and `unscored_runs` name a way that works, and which one that is follows from `context`. Without a `run_id` somebody sits at a computer: `tallylock run --new-record`. With one it is a workflow, which begins a new record each time: run it again. When `ledger_store` begins with `branch`, the workflow goes on with the stored record of the commit, so only a new commit helps. `too_many_failed_runs` also names the limit that lets the runs pass, but only when 3 or more runs gave results: with fewer, no option helps. A new record leaves the old one in its folder, and the receipt holds the number that each record got there. So `candidate.plan_number` holds it, and when it is above 1 the texts say so: `Candidate: plan 5a81489e, number 4 in its folder, at commit 5e6f7a8b`. The records of other versions count too. The comment has a sentence of its own for runs that disagree. It is for pull requests, where running again is always right.

#### An old baseline

A model behind an API can change while the code stays as it is. A baseline of last month then loses or wins for a reason that is in no commit. So with `baseline_days_older` in the report, the texts have `The baseline's runs were timestamped 45 days before the new ones. A change outside the code since then, such as the model behind an API, can be in this comparison too.` Beside a claim that is worse this is a part of the line `Next:`, in fewer words. Otherwise it stands in the last lines of the terminal and of the summary, and in the fold of the comment. It ends with `To leave that out, record the baseline again now.`, where the terminal adds how to keep the old runs out of the new record. That sentence is left out when both files hold one plan, because its first runs cannot be made again. A timestamp says that a run had been made by then, and no more, so the sentence speaks of the timestamps only. Without a checked time on both sides nothing is said. The rule itself takes no notice of any time.

A side that was recorded with changes that were in no commit is `commit 5e6f7a8b and changes`, on the terminal, in the summary and in the fold of the comment.

#### The pull request comment

`--comment-md PATH` writes Markdown for somebody who typed no command and may hold a phone. So the runs of the baseline are the ones "before" and those of the candidate the ones "now"; the terminal and the summary keep the words that were typed. Only the runs that are compared are on record, and not what a case did before them. So since 0.3.9 the comment says how many runs it means, as in "passed all 5 runs before and none of the 5 runs now", where it said "always passed before and never pass now". With an anchor there are two older sides, and the comment says "in the baseline" and names the other one: ``in release `v1.0.1` `` with `anchor_tag` in the context, else "in the older release". Since 0.3.8 it never says "anchor", a word that its reader did not type. The terminal and the summary keep that word, and add the release behind it: `Compared with the anchor, release v1.0.1: The pass rate fell`.

Its first line is `### TallyLock: ANSWER, so the check fails` or `so the check passes`, with an empty line after it, so a caller that knows more can put its own first line there. When the check passes, up to two parts can follow. ``, but still worse than release `v1.0.1`, as `main` already was`` stands there when a claim is worse than the anchor. `, but 2 new cases are not in the lock` stands there when [`new_cases`](#a-lock-that-is-behind-its-eval) is true, unless a case of the lock lost its result, because that case can have another name now. Behind another `but` such a part begins with `and`. A policy with a name other than `release` stands in brackets, `### TallyLock (safety): `. `so` stands only where one follows from the other. Else it is `but the check passes`, or `but the check fails for another reason`, with `and` in place of `but` when ANSWER has a `but` of its own. ANSWER is the first of these that is true:

1. A side has [no usable results](#runs-without-results), or too few because runs failed: `no results from any of the 5 runs`, `every case ended in an error in all 5 runs`, `no case passed or failed in any of the 5 runs`, `most results are errors (48 of 80)`, or `missing`, or `errors or missing`, with `half of the` for `most` when it is exactly half, and `only 2 of the 5 runs gave results`. For the baseline it says `before`, or `in the baseline` beside an anchor
2. `nothing to compare with yet`, for a first version that nothing stops
3. `worse`
4. ``worse than release `v1.0.1` ``
5. `not compared`, or `recorded, not compared` with `--record-only`
6. `not enough runs`, when `too_few_runs` blocks or no claim is known
7. `the cost is not known`, when `claim_unknown` blocks
8. `the runs disagree with each other` for the candidate's; `the baseline runs disagree with each other`, or ``the runs of release `v1.0.1` disagree with each other``, when a very bad run there hides a drop
9. `a real drop, inside the tolerance`, or `a real rise` for a claim that should stay low
10. `better`, when a claim is better and none is unclear, else `no clear change`; with ` overall, but N cases broke` when test B is significant, or `have no result` or `gave only errors or no result` when that is true of all of them

When `--on-unclear block` stops the check, the comment says `it may be worse`, or ``it may be worse than release `v1.0.1` ``, in place of 9 and 10. The terminal and the summary have the same answers, without this one, with `the anchor` for the release and with `your tolerance`.

Below it stand, in this order and only where they apply:

1. The warnings about errors, about [another dataset file](#another-dataset-file) and about [other DeepEval metrics](#other-deepeval-metrics), whose names stand in code spans, or about metrics that are not on record.
2. What came out: the claims that are worse, or else a sentence for each claim that has something to say, also about a drop since the anchor that may be noise. Without results, what the record says about the runs that gave none. When nothing was compared, the numbers of the runs, with up to 5 cases that [passed none of them](#cases-that-passed-none-of-the-runs). `Not shown to be worse.` stands there only when nothing speaks against it: no reason that blocks or warns, except for a claim that is only unclear, no drop inside the tolerance and no run that failed.
3. Up to 10 broken cases for each claim, with how many runs were compared on each side. When a claim is worse and no case broke for sure, up to 5 cases that got worse. When no case broke, a sentence that says so and how many could have. Then, since 0.3.9, the cases that passed none of the runs before and all runs now, because somebody may have repaired them: up to 5 by name, and with more of them their number, and up to 10 names in the fold. One that had no result before, or only errors, says so. With fewer than 3 runs on a side only their number stands there, in the fold. Then up to 5 cases that [passed none of the runs](#cases-that-passed-none-of-the-runs), before or now. With more of them it is their number, and up to 10 names stand in the fold. In a pull request the comment adds that the pull request did not change that, unless the metrics, the test data or a tolerance changed, the metrics are not on record, or one of these cases had no answer on a side. Beside a claim that is worse both stand at the end of 5. It is left out when the list of what the base branch had lost before has all of these cases.
4. What to do: `Next:`, when a claim is worse and nothing above explains it yet, or when a side has too few results, or what to do about cases without a result, with the command for a new lock. A commit stands in a code span there, because GitHub makes a link to that one commit of a bare number, and not to what changed since. For a baseline with uncommitted changes the line says `what changed since the baseline (commit 5e6f7a8b and uncommitted changes)`, because a comparison of commits does not show those. The terminal and the summary have the same line, below the lists of cases.
5. How many runs failed and were not compared, and why. Then, beside a claim that is worse, what the others have to say. Then what [the base branch had lost before](#a-base-branch-that-was-worse-already), with its broken cases.
6. How small a loss can look like noise, unless the answer is worse. Beside `no clear change` and `not enough runs` it also says what more runs could see: `More runs find smaller drops: with 20 runs of each version the limit would be about 3.0 points.` Up to 0.3.9 that stood beside every answer.
7. Up to 5 other reasons that block (`Fails the check:`) or warn (`Warning:`), and the names when the lock changed: up to 5 cases that are gone and up to 5 that are new. When nothing was compared, or when the check fails for another reason than the answer, they stand before 2. Below them stands what can be pasted, each in a fence of its own: the line of an option that lets a changed lock or failed runs pass, and the commands for a new lock, the first of which installs TallyLock. A comment has these commands once. When nothing was compared, the numbers of 2 stand above what can be pasted.
8. A table with the result in the second column, where no phone cuts it off.
9. The note on new cases.
10. The earlier checks of the same commit.
11. One fold with all the rest: the number of runs, the note that a new version may never have run (`identical_to_baseline`), the cases that moved and that nothing above names, the names of the cases that passed none of the runs, or none before and all now, when they are more than 5, what the check would usually notice, the commits, and links from the declared `receipt_url` and `run_url`. When the first is a run of GitHub Actions, the text says how to get the file there.

The fold begins with a line such as `<details><summary>More: the runs, cases that moved, what this check can see, the commits, and the receipt</summary>`, with only the parts that apply and with nothing but these fixed words. `</details>` is then the last line of the text, so a caller can add lines before it. Nothing that blocks or warns stands in the fold, with one exception: `anchor_lock_changed` as a warning, when the candidate has the lock of its baseline. Then this version did not change the lock, and the fold says of the older release: `It has another lock, so nothing was compared with it.` The terminal and the summary call it a note and name no cases, and the JSON report keeps the severity `warn`. As a note, `identical_to_baseline` stands in all texts only when the answer is `no clear change` and every compared candidate run gave the results of some baseline run.

Text from a file or the context stands only inside code spans, so a case name cannot mention people or make links. A URL that is not a plain `https` address is left out. The tables of the comment and the summary show `not enough runs` for a claim that is `unknown` with the reason `too_few_runs`.

`--earlier-verdicts FILE` is a closed list of `{run_id, run_attempt, verdict}` for earlier checks of the same commit, where `verdict` is `pass`, `blocked`, `recorded` or `no_answer`. The comment keeps one line for each, and nothing else writes these lines.

With the noise rule `--context` also takes `receipt_url`, `baseline_branch`, `lock_path` and `import_path`. With `baseline_branch` the texts call the baseline "the receipt recorded by this repository's own run on BRANCH at COMMIT"; the caller took it from the artifact of that run.

#### The ledger store and `merge-ledger`

`tallylock merge-ledger --from DIR --into DIR` merges every plan under `DIR/.tallylock/plans/` append only. Both sides are checked with the ledger check first. A plan new to INTO is copied. A plan on both sides must have byte-identical manifests, INTO's `ledger.jsonl` must be a byte prefix of FROM's, and every file on both sides must be byte-identical; new attempts, new head proofs and new `gates/` reports are copied, the ledger last. Anything else exits 3 with reason `ledger_conflict`, the plan and the path, and nothing is written. `--check` writes nothing and also requires every plan and file of INTO to still be in FROM, which is how a later store commit is checked against an earlier one. `.tallylock/staging`, each plan's `run.lock` and each attempt's `.prove/` folder are never copied.

A redacted store keeps, for each attempt, `manifest.json`, `result.json`, `records.jsonl` and the score file, and leaves out every other artifact (stdout, stderr, export files). `merge-ledger --redact` writes `attempts/<id>/redacted.json`, `{format: "tallylock.redacted.v1", attempt_id, paths}`, once, when the attempt is first stored; a full plan merged into a redacted store stays redacted, and a redacted plan is never merged over the same plan in full. The ledger check accepts a redacted attempt when each listed path is in its committed inventory and is not the score file, and every unlisted inventory file is present. `export --format receipt` gives the same bytes as from the full plan; `export --with-outputs` refuses with exit 4, `redacted`. An import into a restored redacted plan uses each earlier attempt's stored normalized digest for the replay check, and without it refuses with exit 5, `replay_prior_unavailable`, recording nothing.

#### The local file beside a record (0.3.6)

`.tallylock/local/PLAN_ID.json` holds what only this folder knows about a record: `{"format": "tallylock.local.v1", "plan_id": ID, "plan_number": N, "new_record": BOOL, "runs": {"SEQ": RUN}}`. `new_record` says whether the record was begun with `--new-record`. RUN is `{"receipt_id": ID, "started_at": TIME, "asked": {"calendars": BOOL, "services": [HOST]}, "environment": NAMES}`:

- `started_at` is the start of the run in UTC, by the clock of the computer that ran it. Nothing checks this time.
- `asked` says which timestamps were asked for: the OpenTimestamps calendars, and the hosts of the timestamp services.
- `environment` has a fingerprint for each environment variable that the eval seems to read and that looks like a choice of version, or null for one that was not set. It is null as a whole when nobody looked. The fingerprint is the first 16 hex digits of the SHA-256 of the format name, the plan ID, the name and the value, with a zero byte between them. It is not the value, but whoever has the file can test a guess.

The file is no evidence, and no check reads it. No command needs it. When it is missing or damaged, when a link or anything else than a file stands in its place, or for a run that has no entry, the record works as before and these facts are not known. An entry counts only for the run whose `receipt_id` it names. Readers ignore fields that they do not know.

It stands outside `.tallylock/plans/`, because the merge and the history check of a ledger store refuse files there that they do not know. A receipt, a bundle and a registry entry never hold it. `merge-ledger` takes along the entries of the runs that it adds, and what INTO knows already stays; with `--redact` or `--check` it leaves these files alone. In a repository that has `.tallylock` in git it is committed with the rest, so a clone shows the times of the computer that made the runs.

### Signed labels (step 5)

Added for TallyLock 0.2.0b3. Source: docs/roadmap/V0.2_STEP5_SIGNED_LABELS.md (Part 1 the label file, Part 3 `label verify`). This section is the short form; code a third implementation from the spec. Protocol v1, the receipt file v1, the claim grammars, the comparison and `tallylock gate` are unchanged. A signed label is a separate file; old readers never see it.

#### The file

A signed label is a Sigstore bundle with `mediaType` exactly `application/vnd.dev.sigstore.bundle.v0.3+json`, named by convention like the receipt file with its final `.json` replaced by `.label.sigstore.json`. No check ever reads a file name. The bundle holds a `dsseEnvelope` with exactly one signature, one leaf `certificate` (not a public key or a chain), exactly one entry in `tlogEntries`, and zero or more RFC 3161 tokens in `timestampVerificationData`. The file is at most 256 KiB and its payload at most 64 KiB. It is parsed with the strict JSON rules of the receipt file before Sigstore sees it. Every object in it is closed to the names the Sigstore bundle format spells in camelCase: the log entry has exactly `logIndex`, `logId`, `kindVersion`, `inclusionProof` and `canonicalizedBody`, and optionally `integratedTime` and `inclusionPromise`, and so on down to the checkpoint and the signature. Sigstore's parser also accepts snake_case names, so a renamed field is `label_malformed` rather than a field one reader sees and another does not.

The DSSE `payloadType` is `application/vnd.in-toto+json` and the payload an in-toto Statement v1, closed at every level:

| Field | Rule |
|---|---|
| `_type` | `https://in-toto.io/Statement/v1` |
| `subject` | exactly one `{name, digest}`; `name` passes the text rule (1 to 255), shown, never compared; `digest` is exactly `{sha256: 64 lowercase hex}`, the SHA-256 of the receipt file's bytes |
| `predicateType` | `https://triplepasslabs.com/tallylock/label/v1` |
| `predicate.format` | `tallylock.label.v1` |
| `predicate.kind`, `predicate.statement` | `builder` with `tested by the builder`, or `independent` with `run independently` (reserved; never shown as checked in 0.2) |
| `predicate.receipt_format` | `tallylock.receipt-file.v1` |
| `predicate.plan_id`, `plan_head`, `ledger_head_sha256` | 64 hex; 40 or 64 hex or null (the plan's `head` when it is a commit ID); 64 hex, the SHA-256 of ledger line M |
| `predicate.attempts`, `max_attempts` | integers 1 to 10000: M and N |
| `predicate.claim` | null or the receipt's `claim` string |
| `predicate.git_tag` | null, or exactly `{ref, object, commit}`: `ref` matches `refs/tags/[\x21-\x7E]{1,200}`, `object` and `commit` 40 or 64 lowercase hex, `commit` equal to `plan_head`. The signer's statement that this tag ref named this object, which peels to that commit |
| `predicate.tallylock_version` | 1 to 64 of `[0-9A-Za-z.+-]`, shown, never compared |

`label sign` writes the statement as RFC 8785 canonical bytes. A reader does not require canonical bytes: the signature fixes them.

#### Checks of `tallylock label verify RECEIPT LABEL`, in order

Exactly one policy is required: `--identity ID --issuer ISSUER`, `--github OWNER/REPO` or `--any-identity`. The first failure ends the check.

| # | Failure | State | Exit |
|---|---|---|---|
| 1 | The `sign` extra is not installed | `sign_extra_missing` | 4 |
| 2 | The receipt file fails integrity | `receipt_broken` | 2 |
| 3 | The receipt is unsupported or too large | `receipt_unsupported` | 4 |
| 4 | The label file is over 256 KiB | `label_too_large` | 4 |
| 5 | Not strict JSON, or the bundle rules above fail | `label_malformed` | 2 |
| 6 | The trust root cannot be read, or names no Fulcio authority or no log | `trust_root_invalid` | 5 |
| 7 | The entry's log or the certificate's issuing authority is not in the trust root | `trust_root_outdated` | 4 |
| 8 | Sigstore verification with no identity policy fails: verified time, chain, SCT, key usage, inclusion proof and checkpoint, promise, validity at every verified time, DSSE signature, entry consistency | `signature_invalid` | 2 |
| 9 | `payloadType` is not in-toto | `statement_invalid` | 2 |
| 10 | The payload fails the strict rules or the table above | `statement_invalid`, naming the field | 2 |
| 11 | `kind` is `independent` | `kind_unsupported` | 4 |
| 12 | The subject digest is not the receipt file's SHA-256 | `label_mismatch`, field `subject` | 2 |
| 13 | `plan_id`, `plan_head`, `ledger_head_sha256`, `attempts`, `max_attempts`, `claim`, then `git_tag.commit`, differ from what the receipt recomputes | `label_mismatch`, naming the field | 2 |
| 14 | The certificate has more than one SAN value, or issuer extensions `.1.1` and `.1.8` that differ | `label_malformed` | 2 |
| 15 | The policy fails | `issuer_differs`, `identity_differs`, `github_repository_differs`, `github_workflow_differs`, `github_trigger_not_allowed`, `github_ref_not_tag`, `github_repository_id_differs`, `github_commit_unverified`, `github_commit_tag_declared` | 3 |
| | Everything holds | `signed`, or `signed_identity_not_checked` with `--any-identity` | 0 |

`--identity` compares the certificate's one SAN (email, URI or Sigstore username) and its issuer exactly. `--github OWNER/REPO` requires, in order: issuer `https://token.actions.githubusercontent.com`; Source Repository URI (`.1.12`) `https://github.com/OWNER/REPO` (ASCII case-insensitive); a SAN of the form `https://github.com/OWNER/REPO/.github/workflows/<file>@<ref>` whose `<ref>` equals Source Repository Ref (`.1.14`), and `<file>` equal to `--workflow` when given; Build Trigger (`.1.20`) in `--trigger` (default `push`; `pull_request` and `pull_request_target` are refused as arguments); a ref under `refs/tags/`; `.1.15` equal to `--repository-id` when given; and the commit binding. The binding is `matched` when Source Repository Digest (`.1.13`) is the plan head, `tag_declared` when it is not but `git_tag` names `.1.14` and `.1.13` as its ref and object, and otherwise `unverified`. `tag_declared` is exit 3 (`github_commit_tag_declared`) unless `--allow-declared-tag`, because the tag-to-commit step is only the signer's statement. `unverified` is exit 3 (`github_commit_unverified`) unless `--allow-commit-unverified`, which also accepts `tag_declared`. On GitHub today `.1.13` is the peeled commit for lightweight and annotated tags alike (spec build note, step 0).

The trust root is the production root bundled in the package (`src/tallylock/data/sigstore/trusted_root.json`, SHA-256 in its README), a reader's `--trusted-root FILE`, or `--tuf`, the only option that uses the network. sigstore-python's unverified offline cache is never used.

Time: the certificate's validity is always shown. The log's integrated time is shown only when the entry has an inclusion promise; otherwise one RFC 3161 token's `genTime` is shown when it is the only token, and with two or more tokens no time is shown. A timestamp authority's name is never shown.

The report is `tallylock.label-verify.v1`: `code`, `state`, `reason`, `field`, `receipt {file_sha256, plan_id, integrity, attempts, claim_included}`, `statement` (null before stage 10), `signer {identity, san_type, issuer, github}` (null before stage 8, and null when the certificate fails stage 14), `identity_checked`, `time {not_before, not_after, source, time, tokens}`, `log {log_id, log_index, kind_version}`, `policy`, `trusted_root {source, sha256}`, `trust` (the trust sentences in order), `notes` (the commit binding and GitHub sentences) and `tallylock_version`. For `kind_unsupported`, `signer`, `statement`, `time` and `log` are null and `trust` holds only "Independent label: not supported in this version."

`tallylock verify RECEIPT --signed-label LABEL` with one policy adds this report, without `format`, as `signed_label`. The receipt's own `label` key keeps its meaning. When the receipt's code is not 0 it stands; when it is 0, the label's code is used: 2 broken or mismatched, 3 not the signer named, 4 unsupported, 5 operational. Without `--signed-label`, a file with the conventional name next to the receipt is named in `signed_label_file` and never checked. `tallylock check` and `tallylock gate` never read labels.

### Appendix: claim math

- Eligible scores: attempts with outcome `completed` and a non-null score. Each score is the exact fraction numerator/denominator from its ledger line.
- runs is M. completed counts outcome `completed`. failed is M minus completed. unscored counts completed attempts with a null score, and it is printed only when it is above 0.
- best is the largest eligible score. mean is the exact mean of the eligible scores. Both are displayed as `round(value × 1000)` using round-half-to-even on the exact fraction, then printed as `int.fff`. With no eligible score, both print `unscored`.
- Half width, when n ≥ 2 (n = number of eligible scores):
  - variance = the exact sample variance (n - 1 in the denominator), as a fraction.
  - Then, using decimal arithmetic with 40 significant digits and round-half-even after every operation:
    1. v = variance numerator ÷ denominator.
    2. w = v ÷ n.
    3. s = √w, correctly rounded.
    4. h = t × s, where t = T[the largest table row ≤ n - 1].
  - It is displayed as h rounded up to 3 decimal places.
  - With n < 2 the claim says `(no interval`.
- T table, two-sided 95%:
  - df 1 to 10: 12.7062047, 4.3026527, 3.1824463, 2.7764451, 2.5705818, 2.4469119, 2.3646243, 2.3060041, 2.2621572, 2.2281389
  - df 11 to 20: 2.2009852, 2.1788128, 2.1603687, 2.1447867, 2.1314495, 2.1199053, 2.1098155, 2.1009220, 2.0930241, 2.0859634
  - df 21 to 30: 2.0796138, 2.0738731, 2.0686576, 2.0638986, 2.0595386, 2.0555294, 2.0518305, 2.0484071, 2.0452296, 2.0422725
  - df 40: 2.0210754; df 50: 2.0085591; df 60: 2.0002978; df 80: 1.9900634; df 100: 1.9839715; df 120: 1.9799304
- The decimal context is fixed in full. Every decimal operation in claim math uses one fresh context: `Context(prec=40, rounding=ROUND_HALF_EVEN, Emin=-999999, Emax=999999, clamp=0, traps=[InvalidOperation, DivisionByZero, Overflow])`, independent of the caller's context. A JavaScript implementation must give the same results.
- Claim grammar: the claim must fully match this pattern, with no trimming. The field rules already forbid leading and trailing space.

```
(?P<best>unscored|[0-9]{1,16}\.[0-9]{3}) best of (?P<runs>[0-9]{1,16}) runs; adjusted (?P<mean>unscored|[0-9]{1,16}\.[0-9]{3}) (?:± (?P<half>[0-9]{1,16}\.[0-9]{3}) \(95% CI|\(no interval), (?P<completed>[0-9]{1,16}) completed, (?P<failed>[0-9]{1,16}) failed(?:, (?P<unscored>[0-9]{1,16}) unscored)?\); plan (?P<plan>[0-9a-f]{8}) \((?P<plan_number>[0-9]{1,16}) of (?P<plans>[0-9]{1,16}) in repo\); ledger (?P<ledger>[0-9a-f]{8}); tallylock check
```

- Comparing the claim. `plan` must equal the first 8 hex of `plan_id`, and `ledger` the first 8 hex of `sha256(ledger[M-1])`. Numbers are compared as integers. A missing `unscored` group means 0, and `half` is absent when the claim says `(no interval`. `plans` is never compared. If the claim does not match the grammar, the row says "not a TallyLock claim line".

Conformance vectors live in `tests/vectors/receipt-file/`; their README defines `expected.json`.
