// The verdict sentences that this page and `tallylock verify` share (tests/vectors/display/README.md).
import { readFileSync } from 'node:fs';

export const VERDICTS = JSON.parse(readFileSync(new URL('../../vectors/display/verdict.json', import.meta.url), 'utf8'));
export const SAID = VERDICTS.sentences;
// Broken files that are no receipt file at all, and some that are.
export const NO_RECEIPT = JSON.parse(readFileSync(new URL('../../vectors/display/no-receipt.json', import.meta.url), 'utf8'));
