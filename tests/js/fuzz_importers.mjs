// node tests/js/fuzz_importers.mjs DIR: the page's own importers against the changed exports and the results that
// tests/vectors/fuzz_importers.py --dump DIR wrote. The case results must be the same byte for byte, or the reason must be.

import { createReadStream, readFileSync } from 'node:fs';
import { createInterface } from 'node:readline';
import { join } from 'node:path';
import { caseResults } from '../../web/verify/reimport.js';
import { canonicalize } from '../../web/verify/canonical.js';

const folder = process.argv[2];
const locks = JSON.parse(readFileSync(join(folder, 'locks.json'), 'utf8'));
const counts = {};
const bad = [];
for await (const line of createInterface({ input: createReadStream(join(folder, 'exports.jsonl')) })) {
  const { index, target, export: data, reason, results } = JSON.parse(line);
  const importer = results && JSON.parse(results).importer;
  let got;
  try {
    got = await caseResults(locks[target], new Uint8Array(Buffer.from(data, 'base64')), importer ?? '0');
  } catch (e) {
    got = { reason: `it threw ${e}` };
  }
  const mine = got.reason ?? canonicalize(got.results);
  if (mine !== (reason ?? results)) bad.push({ index, target, python: (reason ?? results).slice(0, 2000), page: mine.slice(0, 2000) });
  const key = `${target} ${reason ?? 'completed'}`;
  counts[key] = (counts[key] ?? 0) + 1;
}
console.log(JSON.stringify(counts));
for (const one of bad.slice(0, 20)) console.log(JSON.stringify(one));
console.log(bad.length ? `${bad.length} not the same` : 'the page and Python agree on every export');
process.exit(bad.length || !Object.keys(counts).length ? 1 : 0);
