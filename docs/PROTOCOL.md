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

Source artifacts are copied into a new immutable snapshot before finalization, not modified in place. Descriptor-relative no-follow access applies during both snapshot and verification, including parent directories. Compare file type/device/inode/size/time metadata before and after streaming and check exact count and digest. Core and proof reads have the same race protection. Fail closed on unsupported OS primitives; Linux is the initial supported runtime.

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
| `attempts[].outputs` | object or null (stage 14). In 1A anything but null is `unsupported` (stage 18) |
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
| `duration_ms` | integer, 0 or more |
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

An intact receipt file shows that every hash in it agrees: the plan, attempts 1 to M in order, their results and records. On its own, that does not show when the file was made, or that it was not rebuilt from scratch. That needs a timestamp proof on head M or a digest obtained earlier. Without a checked proof, a result says only that the file is consistent with its own hashes. A shorter valid prefix is also a valid file, so every result states the limit:

- If M < N: "This file holds M of the N attempts this plan allows. It cannot rule out later attempts left out of the file."
- If M = N: "This file holds all N attempts this plan allows. Runs made outside TallyLock can never be ruled out."

The registry's rule that a claim must cover the latest head stays with the registry, because the registry holds the full directory.

### Result levels

Each level gets its own row. There is no single "verified" badge.

| Level | Result words |
|---|---|
| Integrity | intact / broken: `<reason>` at `<seq, field>` / unsupported |
| Claim | receipt fields match / do not match (naming the field) / not a TallyLock claim line / no claim. A second line always reads "Number of plans in the repository: not checkable from one file." The claim row never changes the integrity result |
| Time (RFC 3161) | checked by `tallylock verify FILE` in 1A; a browser page in 1A says "Not checked in this page yet" |
| Bitcoin | checked by `tallylock verify FILE` with `--chain-cache` or `--online` in 1A; a browser page in 1A says "Not checked in this page yet" |

The claim is checked field by field against what the file recomputes: best, runs, mean, half width, completed, failed, unscored, plan prefix, plan number and ledger prefix. The plan number comes from the committed `tallylock_plan.plan_number`. The "of P plans in repo" count is never compared.

Proof rows. The command reuses the protocol v1 checks on the embedded bytes: `rfc3161.verify` against the pinned roots for each token, and the OpenTimestamps checks against an explicit `--chain-cache`, or the `--online` header check. A head entry must have a unique `seq` from 1 to M. A row is positive only for the latest head, seq M. If only an older head K has a proof, the row reads: "Attempts 1 to K signed at T (or in block H). Attempts K+1 to M have no proof in this file."

### Exit codes of `tallylock verify FILE`

| Result | Exit |
|---|---|
| Integrity intact, claim `match` or no claim, and no Bitcoin check requested or head M anchored | 0 |
| Integrity broken | 2 |
| Integrity intact but a token or OTS proof in the file does not match its ledger head, as in directory verification | 2 |
| Integrity intact but the claim row is `mismatch` or not a TallyLock claim line | 3 |
| Integrity intact, `--chain-cache` or `--online` given, and head M is not anchored | 3 |
| `unsupported` or `too_large` | 4 |
| I/O or other operational failure | 5 |

`tallylock export PLAN --format receipt` exits 4 with `too_large` or `unsupported` and writes nothing.

### Resolved in the 1A implementation

These points were open in spec r5 and are fixed here as built:

- `label` is always an object, never null. Export fills a missing title with `TallyLock plan <plan8>`, a missing submitter with `not stated`, and links with an empty list.
- At stage 14 the right kind for `outputs` is null or an object; stage 18 then rejects anything not null as `unsupported` (1A only; see stage 18 for 1B).
- Claim `best`, `mean` and `half` are compared as integer counts of thousandths, so `00.742` matches `0.742`. Counts are compared as integers. The 0.1 command `tallylock check` still compares those three as display text; receipt files follow the spec.
- A claim row of `mismatch` or not a claim line gives exit 3, as `tallylock check` does for a claim that does not match.

### Proof checks after 1B (short form)

Release 1B (spec docs/roadmap/V0.2_STEP1B_PROOFS.md, r4) changes these Python rules. They also apply to
directory verification, which uses the same RFC 3161 and OpenTimestamps code. The full rules will be written
out here in build step 12.

RFC 3161 tokens:

- Certificates must be version 3 (`[0] EXPLICIT INTEGER 2`), with SEQUENCE issuer, subject and key, and the
  inner TBS signature algorithm equal to the outer one, byte for byte. A critical flag is present only as DER
  TRUE (`01 01 ff`); an extension has 2 or 3 items. At most 32 certificates per token. Anything else is
  `malformed`.
- `genTime` must be GeneralizedTime. Certificate times follow RFC 5280: UTCTime through 2049,
  GeneralizedTime without a fraction from 2050. A fraction never ends in 0. Otherwise `malformed`.
- The signer name is the first common name, decoded by its string type: UTF8String as UTF-8 with
  replacement, PrintableString and IA5String as ASCII (other bytes become U+FFFD), BMPString as UTF-16BE with
  replacement. Any other string type is shown with every byte outside printable ASCII, and the backslash,
  written as `\xHH`. A missing or empty name is shown as "an unnamed signer".
- SignedData version must be 1 or 3 (`unsupported` otherwise), and its digestAlgorithms must list the
  SignerInfo digest algorithm by OID (`malformed`). These are checked right after the SignerInfo digest
  algorithm. A signature algorithm that names a hash must use that same digest (`unsupported`).
- Keys are read only as SubjectPublicKeyInfo. RSA moduli must have 2048 to 8192 bits and exponents must be
  odd from 3 to 2^17 - 1 (`unsupported`). An RSA signature must be exactly the PKCS#1 v1.5 encoding with a
  DigestInfo that carries NULL parameters; no other form verifies. ECDSA keys must be uncompressed P-256 or
  P-384 points, and signatures need 0 < r, s < n.
- The binding attribute (signingCertificateV2, else signingCertificate) must hold exactly one value. After
  the certHash, its first ESSCertID may hold only an IssuerSerial: one `[4]` directoryName equal to the
  signer's issuer and the signer's serial (`binding` when they differ, `malformed` for any other shape). The
  certHash is checked before the IssuerSerial.
- Signature budget per receipt file: at most 4,000 counted signature checks across all tokens, with repeated
  identical checks counted once. Over the budget the time row is `unsupported` (reason `signature_budget`),
  the tokens checked so far are listed and later tokens are not read.
- The time row picks the earliest token time by parsed time, not by string.

OpenTimestamps proofs:

- The framing pass also tracks every message length and applies the 4096-byte (2048 for hexlify) limits, so
  evaluation can no longer fail on a length. It counts the proof's ops and the bytes those ops read.
- One evaluation budget per run, over proofs in seq order: 1,000,000 ops and 64 MiB. Over it the Bitcoin row
  is `unsupported` (reason `ots_budget`), later proofs are not read and no request is sent. Directory
  verification applies the same budget across one plan's head proofs (exit 4 when exceeded).
- Each proof is evaluated once. Online, every proof is evaluated first, including the check that it has a
  Bitcoin or pending witness, so a proof with no supported witness is the same mismatch offline and online.
- Online, a receipt file whose proofs need more than 303 headers (ranges counted with no tip, top = height +
  100) fails at once with kind `too_many_headers`, code 3, and sends nothing.

Report and errors:

- A proof mismatch also gives `proof_mismatch_kind` (`tsr_imprint`, `ots_digest` or `ots_unreadable`) and
  `proof_mismatch_seq`. Online check errors carry a `kind` (Part 4 and 7.2 of the spec).
- Precedence: a proof mismatch wins; otherwise an `unsupported` row makes the exit at least 4.

Outputs:

- `tallylock export PLAN --format receipt --with-outputs` puts the bytes of every output file (every inventory
  path but the score file, so stdout and stderr too) in `attempts[].outputs`, keys in UTF-8 byte order, values
  canonical base64. `{}` means included with no output files; null means not included. Export never mixes them.
  A file that would pass 16 MiB exits 4 with `too_large` and writes nothing. `--with-outputs` without
  `--format receipt` exits 2.
- `tallylock verify FILE` checks outputs whenever they are present (stage 18). The report's `artifacts` row
  is `{score, other, other_count, other_checked}`; `other` is `checked` when all `other_count` output files were
  in the file and matched, `committed, bytes not included` when none were, and `K of N checked; the rest
  committed, bytes not included` otherwise.

Registry entries as receipt files:

- `registry/entries/<plan_id>/` holds either exactly `entry.json` and `receipt.tallylock.json` (a receipt
  entry) or `entry.json` and `.tallylock/` (a plan-folder entry, verified as before). Both, neither, or any
  other file in a receipt entry fails: "the entry must hold either a receipt file or a plan folder".
- `registry add` stores a receipt entry, built as the board builds receipts (label = the entry's title,
  submitter and links; plan count from the claim; never with outputs), and falls back to a plan folder when the
  plan cannot be one file (exit 4), saying why under `stored`.
- `registry verify` checks a receipt entry offline with proofs: integrity intact, no proof mismatch, the plan
  ID equals the folder name, the file's claim and label equal entry.json, and the claim row matches. Its
  `summary` is the tally of the file's ledger. Each entry result names its `kind`.
- `board` reads receipt entries from the file, copies the stored bytes unchanged to
  `receipts/<plan8>.tallylock.json`, sets `instant_timestamps[].tsa` to null, and rechecks with
  `tallylock verify REGISTRY/entries/<plan_id>/receipt.tallylock.json`.
- `tallylock registry migrate REGISTRY [--dry-run]` turns every plan-folder entry that verifies into a receipt
  entry: it builds the receipt as `registry add` does, verifies it as `registry verify` does, checks the tally
  summary equals the folder's, keeps entry.json byte for byte, and swaps a staging copy into place; the old
  folder is removed only after the swap. Entries that cannot convert stay folders and are reported (exit 3).
  `--dry-run` writes nothing.

Other:

- Export reads artifact files through the no-follow directory reader, so a link anywhere on the path is
  refused.
- Registry titles follow the receipt label text rule.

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
