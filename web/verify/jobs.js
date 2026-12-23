// The two long jobs of the page, run in worker.js or, without a worker, on the page itself.

import { verifyReceiptBytes } from './verify.js';
import { compareReceipts } from './noise.js';
import { isSignedLabel } from './label.js';

async function check([bytes], progress) {
  const res = await verifyReceiptBytes(bytes, { progress });
  // Only a file that is no receipt at all can be a signed label (step 5, P-1).
  res.signed_label = res.integrity === 'broken' && res.stage <= 3 && isSignedLabel(bytes);
  res.evidence = null;
  return res;
}

async function compare([a, b], progress) {
  const base = await verifyReceiptBytes(a, { progress: (x) => progress(x * 0.45) });
  const cand = await verifyReceiptBytes(b, { progress: (x) => progress(0.45 + x * 0.45) });
  return compareReceipts(base, cand);
}

export const JOBS = { check, compare };
export const P_fb722786 = true; // see version.js
