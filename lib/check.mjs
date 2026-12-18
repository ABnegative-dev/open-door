// Structural checks on a well-formed packet: can each assertion be followed to a page?
//
// Eight kinds of finding, and nothing else. None of them says whether an assertion is
// true, and none is a ground for turning a filing away automatically. Findings are
// for a person to look at.

import { canonicalText } from './canonical.mjs';
import { AGENT_MODE, compareAmounts, money } from './packet.mjs';
import { NO_MATCH, NOT_NAMED, UNLISTED, checkSeal, checkSignature } from './sign.mjs';
import { squash, visible } from './text.mjs';

export const TOOL = 'opendoor-js';
export const VERSION = '0.2.0';

export const CANT_TRACE = 'cant_be_traced';
export const NOWHERE = 'points_nowhere';
export const QUOTE = 'quote_not_found';
export const INCONSISTENT = 'inconsistent';
export const MANDATE = 'outside_mandate';
export const CONTRADICTED = 'declared_check_contradicted';
export const SIGNATURE = 'mandate_signature';
export const SEAL = 'packet_seal';
export const HEADINGS = new Map([
  [CANT_TRACE, "Can't be traced"],
  [NOWHERE, "Points somewhere that doesn't exist"],
  [QUOTE, 'Quote not found on that page'],
  [INCONSISTENT, 'Internally inconsistent'],
  [MANDATE, 'Outside the mandate'],
  [CONTRADICTED, 'Declared check contradicted'],
  [SIGNATURE, 'Mandate signature'],
  [SEAL, 'Packet seal'],
]);
// Checks a preparer may declare that can be run again here, and the findings that fail them.
const RERUNNABLE = new Map([
  ['pointers_resolve', [CANT_TRACE, NOWHERE]],
  ['quotes_on_cited_pages', [QUOTE]],
  ['named_values_consistent', [INCONSISTENT]],
]);
export const DISCLAIMER = 'This is a check of structure only. It does not read the documents for meaning, '
  + "does not apply the forum's rules, and does not say whether any assertion is true. "
  + 'A packet with no findings can still be wrong, late or in the wrong place; '
  + 'that is for the institution to decide. Every finding is something for a person '
  + 'to look at. None is a ground for turning a filing away automatically.';

/** Pages are separated by form feeds, as `pdftotext` writes them. */
export function splitPages(text) {
  return (text.endsWith('\f') ? text.slice(0, -1) : text).split('\f');
}

const fileName = (document) => document.file || document.id;

/**
 * Look at the papers supplied with a packet. `files` maps a file name to its bytes.
 * For each document: is its file there, does its SHA-256 match the packet's, and what
 * is its text by page (the file itself if it is a .txt, otherwise NAME.txt beside it).
 */
export async function lookAtPapers(documents, files) {
  const papers = new Map();
  // Text is read as it was written: a byte order mark is kept, bad bytes become U+FFFD.
  const decoder = new TextDecoder('utf-8', { ignoreBOM: true });
  for (const document of documents) {
    const name = fileName(document);
    const bytes = files.get(name);
    const state = { present: bytes !== undefined, hashOk: null, pages: null };
    if (state.present && document.sha256) {
      const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes));
      const hex = Array.from(digest, (byte) => byte.toString(16).padStart(2, '0')).join('');
      state.hashOk = hex === document.sha256.toLowerCase();
    }
    const text = files.get(name.toLowerCase().endsWith('.txt') ? name : name + '.txt');
    if (text !== undefined) state.pages = splitPages(decoder.decode(text).replace(/\r\n?/g, '\n'));
    papers.set(document.id, state);
  }
  return papers;
}

/**
 * The same account of the papers, from page text already in hand. `pages` maps a
 * document id to the text of its pages; a listed document that is not in it was not
 * supplied. `digests` maps a document id to the SHA-256 the caller worked out.
 */
export function papersInHand(documents, pages, digests = new Map()) {
  const papers = new Map();
  for (const document of documents) {
    const state = { present: pages.has(document.id), hashOk: null, pages: null };
    if (state.present) {
      state.pages = [...pages.get(document.id)];
      if (document.sha256 && digests.has(document.id)) {
        state.hashOk = digests.get(document.id).toLowerCase() === document.sha256.toLowerCase();
      }
    }
    papers.set(document.id, state);
  }
  return papers;
}

const has = (object, key) => Object.hasOwn(object, key);
const plural = (count) => (count === 1 ? '' : 's');
const pageRange = (pointer) => (has(pointer, 'page') ? [pointer.page, pointer.page] : pointer.pages);
const pagesText = ([first, last]) => (first === last ? `page ${first}` : `pages ${first} to ${last}`);
const shown = (value) => (typeof value === 'string' ? value : canonicalText(value));

function byCodePoint(one, other) {
  const a = Array.from(one, (character) => character.codePointAt(0));
  const b = Array.from(other, (character) => character.codePointAt(0));
  for (let i = 0; i < Math.min(a.length, b.length); i++) {
    if (a[i] !== b[i]) return a[i] - b[i];
  }
  return a.length - b.length;
}

function checkMandate(packet, asOf, add, notChecked) {
  // Compare the packet with the mandate it carries. Nothing here asks whether the mandate is genuine.
  const mandate = packet.mandate;
  if (mandate === undefined) {
    if (packet.prepared_by.mode === AGENT_MODE) {
      add(MANDATE, 'The packet says an agent prepared it on instruction, but it carries no mandate saying what '
        + 'the agent was authorised to do.');
    }
    return;
  }
  if (mandate.principal !== packet.filer.id) {
    add(MANDATE, `The mandate was given by '${mandate.principal}', but the packet is filed for '${packet.filer.id}'.`);
  }
  const days = [['The packet was filed on', packet.filed_on], ['As of', asOf]];
  for (const [words, day] of days) {
    if (day && day < mandate.issued) add(MANDATE, `${words} ${day}, before the mandate was issued (${mandate.issued}).`);
    else if (day && day > mandate.expires) add(MANDATE, `${words} ${day}, after the mandate expired (${mandate.expires}).`);
  }
  if (!days.some(([, day]) => day)) notChecked.mandate_dates = 1;
  const scope = mandate.scope;
  if (!scope.forums.includes(packet.forum.id)) {
    add(MANDATE, `The packet is addressed to '${packet.forum.id}'. The mandate covers only: ${scope.forums.join(', ')}.`);
  }
  const ceiling = scope.ceiling;
  if (!ceiling) return;
  const claimed = []; // [amount as first written, [assertion ids]]
  let leftOut = false;
  for (const assertion of packet.assertions) {
    const value = assertion.value ?? {};
    if (value.name !== ceiling.of || !has(value, 'amount')) continue;
    if (ceiling.currency && value.currency !== undefined && value.currency !== null && value.currency !== ceiling.currency) {
      leftOut = true; // an amount in another currency is not compared
      continue;
    }
    const same = claimed.find(([amount]) => compareAmounts(amount, value.amount) === 0);
    if (same) same[1].push(assertion.id);
    else claimed.push([value.amount, [assertion.id]]);
  }
  if (leftOut || !claimed.length) notChecked.ceiling = 1;
  claimed.sort(([a], [b]) => compareAmounts(a, b));
  for (const [amount, ids] of claimed) {
    if (compareAmounts(amount, ceiling.amount) > 0) {
      add(MANDATE, `The packet claims ${money(amount, ceiling.currency)} as '${ceiling.of}' (in ${ids.join(', ')}). `
        + `The mandate allows no more than ${money(ceiling.amount, ceiling.currency)}.`);
    }
  }
}

function rerunDeclared(packet, findings, papersSupplied, quotesSkipped, add) {
  // Run again the declared checks that can be run here, and say where the answer differs.
  const outcomes = [];
  for (const entry of packet.checks_declared ?? []) {
    const outcome = { check: entry.check, declared: entry.result, by: entry.by ?? '', rerun: null };
    let failures = 0;
    if (RERUNNABLE.has(entry.check)) {
      const kinds = RERUNNABLE.get(entry.check);
      failures = findings.filter((finding) => kinds.includes(finding.kind)).length;
      if (failures) outcome.rerun = 'fail';
      else if (entry.check !== 'quotes_on_cited_pages' || (papersSupplied && !quotesSkipped)) outcome.rerun = 'pass';
    }
    if (outcome.rerun && outcome.rerun !== entry.result) {
      const by = entry.by ? ` by ${entry.by}` : '';
      const detail = failures ? `${failures} finding${plural(failures)} above` : 'no findings';
      add(CONTRADICTED, `The packet declares that the check '${entry.check}' was run${by} with the result `
        + `'${entry.result}'. Run again here, the result is '${outcome.rerun}' (${detail}).`);
    }
    outcomes.push(outcome);
  }
  return outcomes;
}

/**
 * The findings and the traceability score for a well-formed packet.
 *
 * `papers` is what lookAtPapers() or papersInHand() returned, or null when the papers
 * were not supplied.
 * `asOf` (YYYY-MM-DD) asks whether the mandate is in force on that day, in addition to
 * the day the packet says it was filed. `trustedKeys` is a list of base64 public keys
 * the forum accepts for signing mandates, or null. The seal is compared with the agent
 * key the mandate names, not with that list.
 */
export async function validate(packet, { papers = null, asOf = null, trustedKeys = null } = {}) {
  const documents = new Map(packet.documents.map((document) => [document.id, document]));
  const findings = [];
  // What could not be checked here. `quotes` and `hashes` count pointers and documents;
  // `mandate_dates` and `ceiling` are 1 when the mandate has one and it was not compared.
  const notChecked = { quotes: 0, hashes: 0, mandate_dates: 0, ceiling: 0 };

  // The identifiers are kept exactly as the packet wrote them, for a program to match.
  // The sentence is for a person, so nothing in it is left that a screen would act on.
  const add = (kind, message, ids = {}) => {
    findings.push({
      kind,
      assertion: ids.assertion ?? null,
      checklist_item: ids.checklist_item ?? null,
      document_id: ids.document_id ?? null,
      message: visible(message),
    });
  };

  const badDocuments = new Set();
  for (const [id, state] of papers ?? []) {
    const document = documents.get(id);
    const label = `Document '${id}' (${document.title})`;
    if (!state.present) {
      badDocuments.add(id);
      add(NOWHERE, `${label} is listed in the packet, but its file '${fileName(document)}' is not among the papers supplied.`,
        { document_id: id });
    } else if (state.hashOk === false) {
      badDocuments.add(id);
      add(NOWHERE, `${label}: the file '${fileName(document)}' supplied is not the file the packet lists (its SHA-256 differs).`,
        { document_id: id });
    } else if (state.hashOk === null) notChecked.hashes += 1;
  }
  if (!papers) notChecked.hashes = documents.size;

  const follow = (pointer, who, ids) => {
    // Check one pointer. True if it resolves.
    const id = pointer.document_id;
    const document = documents.get(id);
    if (document === undefined) {
      add(NOWHERE, `${who} points to document '${id}', which is not in the packet's list of documents.`,
        { ...ids, document_id: id });
      return false;
    }
    const [first, last] = pageRange(pointer);
    const where = `${pagesText([first, last])} of '${id}' (${document.title})`;
    if (last > document.page_count) {
      add(NOWHERE, `${who} points to ${where}, which has only ${document.page_count} page${plural(document.page_count)}.`,
        { ...ids, document_id: id });
      return false;
    }
    if (badDocuments.has(id)) return false;
    if (pointer.quote) {
      const pages = papers?.get(id)?.pages ?? null;
      if (pages === null || last > pages.length) notChecked.quotes += 1;
      else if (!squash(pages.slice(first - 1, last).join(' ')).includes(squash(pointer.quote))) {
        add(QUOTE, `${who} cites ${where} for the words "${squash(pointer.quote)}". Those words are not there.`,
          { ...ids, document_id: id });
        return false;
      }
    }
    return true;
  };

  const untraceable = [];
  for (const assertion of packet.assertions) {
    const who = `Assertion ${assertion.id}`;
    const evidence = assertion.evidence ?? [];
    if (!evidence.length) {
      add(CANT_TRACE, `${who} gives no pointer to any document: "${assertion.statement}"`, { assertion: assertion.id });
      untraceable.push(assertion.id);
      continue;
    }
    const results = evidence.map((pointer) => follow(pointer, who, { assertion: assertion.id }));
    if (!results.every(Boolean)) untraceable.push(assertion.id);
  }
  for (const claim of packet.checklist_claims ?? []) {
    for (const pointer of claim.evidence ?? []) follow(pointer, `Checklist item ${claim.item}`, { checklist_item: claim.item });
  }

  for (const id of [...badDocuments].sort(byCodePoint)) {
    const relying = packet.assertions
      .filter((assertion) => (assertion.evidence ?? []).some((pointer) => pointer.document_id === id))
      .map((assertion) => assertion.id);
    for (const finding of findings) {
      if (finding.document_id === id && finding.assertion === null && finding.checklist_item === null && relying.length) {
        finding.message += ` Assertions that rely on it: ${relying.join(', ')}.`;
      }
    }
  }

  // One named amount or date given two values.
  const named = new Map();
  for (const assertion of packet.assertions) {
    const value = assertion.value ?? {};
    if (!value.name) continue;
    for (const field of ['amount', 'currency', 'date', 'text']) {
      if (!has(value, field)) continue;
      const key = JSON.stringify([value.name, field]);
      if (!named.has(key)) named.set(key, { name: value.name, field, uses: [] });
      named.get(key).uses.push([assertion.id, value[field]]);
    }
  }
  const inOrder = [...named.values()].sort((a, b) => byCodePoint(a.name, b.name) || byCodePoint(a.field, b.field));
  for (const { name, field, uses } of inOrder) {
    // Amounts are compared as numbers, so 1499 and "1499.00" are the same amount.
    // Anything else is the same when its canonical form is the same.
    const [, firstValue] = uses[0];
    const differs = field === 'amount'
      ? uses.some(([, value]) => compareAmounts(value, firstValue) !== 0)
      : uses.some(([, value]) => canonicalText(value) !== canonicalText(firstValue));
    if (differs) {
      const given = uses.map(([id, value]) => `${shown(value)} in ${id}`).join('; ');
      add(INCONSISTENT, `The ${field} called '${name}' is not the same everywhere: ${given}.`);
    }
  }

  checkMandate(packet, asOf, add, notChecked);
  const declared = rerunDeclared(packet, [...findings], Boolean(papers), notChecked.quotes, add);
  let signature = null;
  if (has(packet, 'mandate')) {
    const { status, message } = await checkSignature(packet.mandate, trustedKeys);
    signature = { status, message: visible(message) };
    if (status === NO_MATCH || status === UNLISTED) add(SIGNATURE, message);
  }
  const sealed = await checkSeal(packet);
  const seal = { status: sealed.status, message: visible(sealed.message) };
  if (seal.status === NO_MATCH || seal.status === NOT_NAMED) add(SEAL, sealed.message);

  const total = packet.assertions.length;
  const traceable = total - untraceable.length;
  return {
    tool: TOOL,
    version: VERSION,
    packet_version: packet.packet_version,
    well_formed: true,
    papers_supplied: Boolean(papers),
    as_of: asOf,
    assertions: total,
    traceable,
    traceability: total ? traceable / total : null,
    untraceable,
    findings,
    counts: Object.fromEntries([...HEADINGS.keys()].map((kind) => [kind, findings.filter((f) => f.kind === kind).length])),
    mandate_signature: signature,
    seal,
    declared_checks: declared,
    not_checked: notChecked,
  };
}
