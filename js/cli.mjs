#!/usr/bin/env node
// Check one packet and print the result as JSON:
//
//     node js/cli.mjs PACKET.json [--docs DIR] [--as-of YYYY-MM-DD] [--trusted-keys FILE]
//
// Exit status: 0 when the packet is well formed, whatever was found; 2 when it is
// malformed or cannot be read. Findings are for a person to look at and are never
// an error: a packet is an aid, not a gate.

import { readFile, readdir } from 'node:fs/promises';
import { join } from 'node:path';
import { parseArgs } from 'node:util';

import { TOOL, VERSION, lookAtPapers, validate } from './check.mjs';
import { PacketError, readPacket } from './packet.mjs';
import { jsonSafe, visible } from './text.mjs';

const { values, positionals } = parseArgs({
  allowPositionals: true,
  options: { docs: { type: 'string' }, 'as-of': { type: 'string' }, 'trusted-keys': { type: 'string' } },
});
if (positionals.length !== 1) {
  console.error('usage: node js/cli.mjs PACKET.json [--docs DIR] [--as-of YYYY-MM-DD] [--trusted-keys FILE]');
  process.exit(2);
}

try {
  // "fatal" so that a file that is not UTF-8 is refused rather than quietly repaired.
  const text = new TextDecoder('utf-8', { fatal: true, ignoreBOM: true }).decode(await readFile(positionals[0]));
  const packet = readPacket(text);
  let papers = null;
  if (values.docs) {
    const files = new Map();
    for (const name of await readdir(values.docs)) files.set(name, await readFile(join(values.docs, name)));
    papers = await lookAtPapers(packet.documents, files);
  }
  let trustedKeys = null;
  if (values['trusted-keys']) {
    trustedKeys = (await readFile(values['trusted-keys'], 'utf8')).split('\n')
      .filter((line) => line.trim() && !line.startsWith('#')).map((line) => line.trim().split(/\s+/)[0]);
  }
  const result = await validate(packet, { papers, asOf: values['as-of'] ?? null, trustedKeys });
  console.log(jsonSafe(JSON.stringify(result, null, 2)));
  process.exit(0);
} catch (error) {
  if (error instanceof PacketError) {
    console.log(jsonSafe(JSON.stringify({ tool: TOOL, version: VERSION, well_formed: false, malformed: error.problems }, null, 2)));
  } else console.error(visible(error.message ?? error));
  process.exit(2);
}
