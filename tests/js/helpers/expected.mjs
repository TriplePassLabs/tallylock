// A result of verifyReceiptBytes in the names of the shared vectors' expected.json.

import { differs } from '../../../web/verify/reimport.js';

const pick = (o, keys) => Object.fromEntries(keys.map((k) => [k, o[k] ?? null]));

// Part 8.1: the proof fields vectors compare, in the shape of expected.json `proofs`. A row that
// was not reached (integrity failed, or a mismatch ended the check) has no tokens or heads.
export function proofsExpected(result) {
  const p = result.proofs ?? { code: result.exit_code, time: { state: 'not_checked' }, bitcoin: { state: 'not_checked' } };
  const tokens = (p.time.tokens ?? []).map((t) => pick(t, ['seq', 'state', 'time', 'signer', 'root_sha256', 'reason']));
  const heads = (p.bitcoin.heads ?? []).map((h) => pick(h, ['seq', 'state', 'height', 'confirmations', 'time']));
  return {
    code: p.code,
    time: { ...pick(p.time, ['state', 'seq']), tokens },
    bitcoin: { ...pick(p.bitcoin, ['state', 'seq', 'checked_against']), heads, providers: p.bitcoin.providers ?? null },
    proof_mismatch_kind: p.proof_mismatch_kind ?? null,
    proof_mismatch_seq: p.proof_mismatch_seq ?? null,
    artifacts: result.artifacts,
  };
}

// The single place that maps a result to the corpus expected.json names.
export function toExpected(result) {
  return {
    integrity: result.integrity,
    reason: result.reason,
    stage: result.stage,
    exit_code: result.exit_code,
    claim: result.claim,
    // One classic line keeps the 1A field names; any other claim lists {segment, field} objects.
    claim_fields: result.claim_segments.length === 1 && result.claim_segments[0].type === 'classic' ? result.claim_fields
      : result.claim_segments.flatMap((s) => s.fields.map((field) => ({ segment: s.segment, field }))),
    completeness: result.completeness,
    attempts_in_file: result.attempts_in_file,
    max_attempts: result.max_attempts,
    recovered: result.recovered,
    seq: result.seq,
    field: result.field,
    proofs: proofsExpected(result),
    import: result.import === null ? null : result.import.state.replaceAll(' ', '_'),
    import_reason: result.import === null ? null : result.import.reason,
    import_seq: result.import === null ? null : result.import.seq,
    import_field: result.import === null ? null : result.import.field,
    claim_segments: result.claim_segments,
    identical_case_results: result.identical_case_results,
    // `tallylock verify --reimport`, for the profiles this page derives again.
    ...(result.reimport === null ? {} : {
      reimport: result.reimport.map(({ seq, state }) => ({ seq, state })),
      reimport_exit_code: differs(result.reimport) ? 2 : result.exit_code,
    }),
  };
}
