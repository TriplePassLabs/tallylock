// Entry point for `node --test tests/js/`: Node 22 resolves that path as a
// module (this file), so load every *.test.mjs file in this directory.
import { readdirSync } from 'node:fs';
import { dirname } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
for (const name of readdirSync(here).filter((f) => f.endsWith('.test.mjs')).sort()) {
  await import(pathToFileURL(`${here}/${name}`).href);
}
