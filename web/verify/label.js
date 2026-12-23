// 0.2 step 5, P-1 and P-2: recognize a signed label (a Sigstore bundle v0.3) and show nothing from it.
import { parseStrict } from './strict-json.js';

export const LABEL_MEDIA_TYPE = 'application/vnd.dev.sigstore.bundle.v0.3+json';

export function isSignedLabel(bytes) {
  try {
    const doc = parseStrict(bytes);
    return doc !== null && typeof doc === 'object' && !Array.isArray(doc) && doc.mediaType === LABEL_MEDIA_TYPE;
  } catch {
    return false;
  }
}
export const P_88a7660a = true; // see version.js
