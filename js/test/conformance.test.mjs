import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { differences } from '../conformance.mjs';

const folder = join(dirname(fileURLToPath(import.meta.url)), '..', '..', 'conformance', 'vectors');
const names = readdirSync(folder).filter((name) => name.endsWith('.json')).sort();

test('there are vectors to run', () => {
  assert.ok(names.length >= 40, `${names.length} vectors found in ${folder}`);
});

for (const name of names) {
  test(`vector ${name.replace(/\.json$/, '')}`, async () => {
    const vector = JSON.parse(readFileSync(join(folder, name), 'utf8'));
    assert.deepEqual(await differences(vector), []);
  });
}
