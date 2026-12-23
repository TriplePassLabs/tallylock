// tests/vectors/import/<profile>/<case>/ for the profiles that the page reads again:
// the page's own importer must give the committed bytes or the same reason code. The replay checks
// need the plan's earlier attempts, which a page does not have, so those cases are counted and skipped.

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, readFileSync, readdirSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { caseResults } from '../../web/verify/reimport.js';
import { lockError } from '../../web/verify/imports.js';
import { canonicalize } from '../../web/verify/canonical.js';
import { parseStrict } from '../../web/verify/strict-json.js';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', 'vectors', 'import');
const FILE = '1-export.json';
const counts = {};

// README.md there: expand one marker, or pad with spaces.
function input(dir) {
  const bytes = readFileSync(join(dir, FILE));
  if (!existsSync(join(dir, 'recipe.json'))) return new Uint8Array(bytes);
  const recipe = JSON.parse(readFileSync(join(dir, 'recipe.json'), 'utf8'));
  assert.equal(recipe.file, FILE);
  if (recipe.pad_spaces_to) return new Uint8Array(Buffer.concat([bytes, Buffer.alloc(recipe.pad_spaces_to - bytes.length, 0x20)]));
  const [marker, char, count] = recipe.expand;
  return new Uint8Array(Buffer.from(bytes.toString('utf8').replace(marker, () => char.repeat(count))));
}

for (const profile of ['cases-jsonl-v1', 'inspect-log-v1', 'promptfoo-results-v1', 'deepeval-test-run-v2']) {
  const root = join(ROOT, profile);
  counts[profile] = { ran: 0, replay: 0 };
  for (const name of existsSync(root) ? readdirSync(root).sort() : []) {
    const dir = join(root, name);
    const want = JSON.parse(readFileSync(join(dir, 'expected.json'), 'utf8'));
    if (want.reason === 'import_duplicate_export') {
      counts[profile].replay += 1;
      continue;
    }
    test(`import vector ${profile}/${name}`, async () => {
      const lock = parseStrict(new Uint8Array(readFileSync(join(dir, 'lock.json'))));
      assert.equal(lockError(lock) !== null, want.outcome === 'lock_refused');
      if (want.outcome === 'lock_refused') return;
      const committed = want.outcome === 'completed' ? readFileSync(join(dir, 'case-results.json'), 'utf8') : null;
      const got = await caseResults(lock, input(dir), committed === null ? 'x' : JSON.parse(committed).importer);
      assert.equal(got.reason ?? null, want.reason);
      if (committed !== null) assert.equal(canonicalize(got.results), committed);
      counts[profile].ran += 1;
    });
  }
}

test('import vector summary', () => {
  const text = JSON.stringify(counts);
  console.log(`import vectors: ${text}`);
  // Where the document of the profiles is, their vectors must be too.
  if (existsSync(join(ROOT, '..', '..', '..', 'docs', 'roadmap', 'V0.3_IMPORT_PROFILES.md'))) assert.ok(Object.values(counts).every((c) => c.ran > 0), text);
});
