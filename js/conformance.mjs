#!/usr/bin/env node
// Run the conformance vectors against this checker.
//
//     node js/conformance.mjs [DIR]              every vector in DIR (default conformance/vectors)
//     node js/conformance.mjs --answer FILE      answer a file of cases, one JSON object per line
//                             [--sentences]      and say what a person would be shown
//
// A vector is one JSON file: a packet, the papers and options that go with it, and the
// result a conforming checker must reach. conformance/README.md says what is in a
// vector and exactly what is compared: the identifiers in the result, never the
// sentences. The second form is used by scripts/fuzz_checkers.py.
//
// Exit status: 0 when no vector differs, 1 when one does, 2 when there is nothing to run.

import { pathToFileURL } from 'node:url';

import { papersInHand, validate } from './check.mjs';
import { problemsIn } from './packet.mjs';
import { ReadError, readJson } from './read.mjs';
import { mandateBytes, sealBytes } from './sign.mjs';

const NOT_CHECKED = ['quotes', 'hashes', 'mandate_dates', 'ceiling'];
const status = (entry) => (entry === null || entry === undefined ? null : entry.status);

/** Reduce a result, expected or actual, to the part that is compared. */
export function comparable(result) {
  if (result.well_formed === false) return { well_formed: false };
  const findings = result.findings
    .map((f) => [f.kind, f.assertion ?? null, f.checklist_item ?? null, f.document_id ?? null])
    .map((finding) => [JSON.stringify(finding), finding])
    .sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0))
    .map(([, finding]) => finding);
  return {
    well_formed: true,
    assertions: result.assertions,
    traceable: result.traceable,
    untraceable: [...result.untraceable].sort(),
    findings,
    mandate_signature: status(result.mandate_signature),
    seal: status(result.seal),
    declared_checks: result.declared_checks.map((check) => [check.check, check.rerun]),
    not_checked: Object.fromEntries(NOT_CHECKED.map((name) => [name, result.not_checked[name] ?? 0])),
  };
}

/** The packet a vector carries, or null if its text cannot be read. */
export function packetOf(vector) {
  if (!Object.hasOwn(vector, 'packet_text')) return vector.packet;
  try {
    return readJson(vector.packet_text);
  } catch (error) {
    if (error instanceof ReadError) return null;
    throw error;
  }
}

/**
 * What this checker makes of a vector's packet, in the form comparable() gives. With
 * `sentences`, what it would say to a person about a well-formed packet is added. No
 * vector asks for that: the wording is each checker's own. The two checkers in this
 * repository share theirs, and scripts/fuzz_checkers.py holds them to it.
 */
export async function run(vector, { sentences = false } = {}) {
  const packet = packetOf(vector);
  if (packet === null || problemsIn(packet).length) return { well_formed: false };
  const options = vector.options ?? {};
  const papers = vector.documents
    ? papersInHand(packet.documents, new Map(Object.entries(vector.documents)), new Map(Object.entries(vector.digests ?? {})))
    : null;
  const result = await validate(packet, {
    papers, asOf: options.as_of ?? null, trustedKeys: options.trusted_keys ?? null,
  });
  const answer = comparable(result);
  if (sentences) {
    answer.sentences = [
      ...result.findings.map((finding) => finding.message),
      result.mandate_signature?.message ?? null,
      result.seal.message,
    ];
  }
  return answer;
}

function signedTextDifferences(vector) {
  const stated = vector.signed_text;
  const packet = packetOf(vector);
  if (!stated || packet === null) return [];
  const decode = (bytes) => new TextDecoder().decode(bytes);
  const lines = [];
  try {
    if (Object.hasOwn(stated, 'mandate') && decode(mandateBytes(packet.mandate)) !== stated.mandate) {
      lines.push('signed_text.mandate: this checker signs different bytes');
    }
    if (Object.hasOwn(stated, 'seal') && decode(sealBytes(packet)) !== stated.seal) {
      lines.push('signed_text.seal: this checker signs different bytes');
    }
  } catch {
    lines.push('signed_text: this checker cannot write the canonical form of this packet');
  }
  return lines;
}

/** Plain lines saying where this checker's result differs from the vector's; empty if nowhere. */
export async function differences(vector) {
  const expected = comparable(vector.expected);
  const actual = await run(vector);
  const lines = [];
  for (const part of [...new Set([...Object.keys(expected), ...Object.keys(actual)])].sort()) {
    const want = JSON.stringify(expected[part] ?? null);
    const got = JSON.stringify(actual[part] ?? null);
    if (want !== got) lines.push(`${part}: the vector expects ${want}, this checker gives ${got}`);
  }
  return lines.concat(signedTextDifferences(vector));
}

async function main(argv) {
  const { readFile, readdir } = await import('node:fs/promises');
  const { join } = await import('node:path');
  if (argv[0] === '--answer') {
    // Never let one case stop the rest: a crash is an answer too, and the worst one.
    const lines = (await readFile(argv[1], 'utf8')).split('\n').filter(Boolean);
    const sentences = argv.includes('--sentences');
    for (const line of lines) {
      let answer;
      try {
        answer = await run(JSON.parse(line), { sentences });
      } catch (error) {
        answer = { crashed: String(error?.stack ?? error).split('\n').slice(0, 3).join(' | ') };
      }
      console.log(JSON.stringify(answer));
    }
    return 0;
  }
  const folder = argv[0] ?? join('conformance', 'vectors');
  let names;
  try {
    names = (await readdir(folder)).filter((name) => name.endsWith('.json')).sort();
  } catch {
    names = [];
  }
  if (!names.length) {
    console.error(`conformance: there are no vectors in ${folder}`);
    return 2;
  }
  let differ = 0;
  for (const name of names) {
    const lines = await differences(JSON.parse(await readFile(join(folder, name), 'utf8')));
    if (lines.length) {
      differ += 1;
      console.log(`DIFFERS  ${name}`);
      for (const line of lines) console.log(`         ${line}`);
    }
  }
  console.log(`${names.length - differ} of ${names.length} vectors agree.`);
  return differ ? 1 : 0;
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  process.exit(await main(process.argv.slice(2)));
}
