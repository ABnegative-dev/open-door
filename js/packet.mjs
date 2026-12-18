// Is a packet well formed? This is about shape only: the right fields of the right
// kind (SPEC.md). Whether the pointers lead anywhere is for check.mjs, and whether
// the claim is true is nobody's business here.

import { faults } from './canonical.mjs';
import { BadNumber, ReadError, readJson } from './read.mjs';
import { isPublicKey } from './sign.mjs';
import { hasText as isText, visible } from './text.mjs';

export const PACKET_VERSION = '0.2';
export const READABLE_VERSIONS = ['0.1', '0.2'];

export const PREPARED_BY = new Map([
  ['person', 'a person'],
  ['person_with_ai_assistance', 'a person with AI assistance'],
  ['agent_on_instruction', "an AI agent acting on the filer's instruction"],
]);
export const AGENT_MODE = 'agent_on_instruction';
export const ASSERTION_TYPES = ['fact', 'date', 'amount', 'legal_ground', 'procedural'];
export const ANSWERABLE = new Map([
  ['principal', 'the person who gave the mandate'],
  ['operator', 'the operator of the agent'],
  ['named_person', 'a named person'],
]);
export const CHECK_RESULTS = ['pass', 'fail'];

const AMOUNT_RULE = 'a whole number, or a decimal written as text such as "1499.50"';
const SHA256 = /^[0-9a-fA-F]{64}$/;
const FILE_NAME = /^[^/\\]+$/;
const DECIMAL = /^(-?)(0|[1-9][0-9]*)(?:\.([0-9]+))?$/;
const DATE = /^([0-9]{4})-([0-9]{2})-([0-9]{2})$/;

/**
 * Thrown when a packet is malformed. `problems` lists every fault found. A fault often
 * quotes the packet (an id, a member name), so each is made safe to show here, once.
 */
export class PacketError extends Error {
  constructor(problems) {
    const shown = problems.map(visible);
    super(shown.join('; '));
    this.name = 'PacketError';
    this.problems = shown;
  }
}

const has = (object, key) => Object.hasOwn(object, key);
const isObject = (value) => typeof value === 'object' && value !== null && !Array.isArray(value) && !(value instanceof BadNumber);
const isWhole = (value) => Number.isInteger(value);

/** True for a real day written YYYY-MM-DD, years 0001 to 9999. Dates then compare as text. */
export function isDate(value) {
  const match = typeof value === 'string' ? DATE.exec(value) : null;
  if (!match) return false;
  const [year, month, day] = match.slice(1).map(Number);
  if (year < 1 || month < 1 || month > 12 || day < 1) return false;
  const leap = (year % 4 === 0 && year % 100 !== 0) || year % 400 === 0;
  return day <= [31, leap ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][month - 1];
}

/** True for a whole number, or text holding a decimal such as "1499.50". */
export function isAmount(value) {
  if (typeof value === 'string') return DECIMAL.test(value);
  // A number with a fraction has already been reported once, with the rule about numbers.
  return typeof value === 'number' || value instanceof BadNumber;
}

function unscaled(value) {
  const [, sign, whole, fraction = ''] = DECIMAL.exec(String(value));
  return { digits: BigInt(sign + whole + fraction), scale: fraction.length };
}

/** Compare two amounts exactly, so that 1499, "1499" and "1499.00" are the same amount. */
export function compareAmounts(one, other) {
  const a = unscaled(one);
  const b = unscaled(other);
  const scale = Math.max(a.scale, b.scale);
  const left = a.digits * 10n ** BigInt(scale - a.scale);
  const right = b.digits * 10n ** BigInt(scale - b.scale);
  return left < right ? -1 : left > right ? 1 : 0;
}

/** An amount as it is shown to a reader: 357,000 INR. */
export function money(amount, currency = '') {
  const [whole, fraction] = String(amount).split('.');
  const grouped = whole.replace(/\B(?=(?:[0-9]{3})+$)/g, ',');
  return `${grouped}${fraction === undefined ? '' : '.' + fraction} ${currency ?? ''}`.trim();
}

/** An optional field of free text may be empty, but when it is given it must be a string. */
function freeText(holder, fields, where, problems) {
  if (!isObject(holder)) return;
  for (const field of fields) {
    if (has(holder, field) && typeof holder[field] !== 'string') problems.push(`${where}'${field}', when given, must be text`);
  }
}

function checkSignatureShape(signature, where, problems) {
  // Shape only. Whether the signature holds is for check.mjs, and is never a malformation.
  if (!(isObject(signature) && ['alg', 'public_key', 'value'].every((field) => isText(signature[field])))) {
    problems.push(`'${where}' needs 'alg', 'public_key' and 'value'`);
  }
}

function checkMandate(mandate, problems) {
  if (!isObject(mandate)) {
    problems.push("'mandate', when given, must be an object");
    return;
  }
  if (!isText(mandate.principal)) problems.push("'mandate.principal' is missing");
  const agent = mandate.agent;
  if (!isObject(agent) || !isText(agent.name) || !isText(agent.operator)) {
    problems.push("'mandate.agent' needs a 'name' and an 'operator'");
  } else if (has(agent, 'key') && !isPublicKey(agent.key)) {
    problems.push("'mandate.agent.key', when given, must be an Ed25519 public key (32 bytes in base64)");
  }
  const scope = mandate.scope;
  if (!isObject(scope)) problems.push("'mandate.scope' is missing or is not an object");
  else {
    const forums = scope.forums;
    if (!(Array.isArray(forums) && forums.length && forums.every(isText))) {
      problems.push("'mandate.scope.forums' must list at least one forum id");
    }
    for (const field of ['respondent', 'matter']) {
      if (!isText(scope[field])) problems.push(`'mandate.scope.${field}' is missing`);
    }
    if (has(scope, 'ceiling')) {
      const ceiling = scope.ceiling;
      if (!(isObject(ceiling) && isAmount(ceiling.amount) && isText(ceiling.of)
          && (!has(ceiling, 'currency') || isText(ceiling.currency)))) {
        problems.push(`'mandate.scope.ceiling' needs an 'amount' (${AMOUNT_RULE}) and 'of' (the name of the amount it limits)`);
      }
    }
  }
  const settle = mandate.may_settle;
  if (!isObject(settle) || typeof settle.allowed !== 'boolean') {
    problems.push("'mandate.may_settle.allowed' is missing or is not true/false");
  } else {
    const release = has(settle, 'may_release_other_claims') ? settle.may_release_other_claims : false;
    if (typeof release !== 'boolean') problems.push("'mandate.may_settle.may_release_other_claims' must be true/false");
    else if (release && !settle.allowed) {
      problems.push("'mandate.may_settle' cannot release other claims when settling is not allowed");
    }
    if (has(settle, 'floor') && !(isObject(settle.floor) && isAmount(settle.floor.amount)
        && (!has(settle.floor, 'currency') || isText(settle.floor.currency)))) {
      problems.push(`'mandate.may_settle.floor' needs an 'amount' (${AMOUNT_RULE})`);
    }
    freeText(settle, ['note'], "'mandate.may_settle': ", problems);
  }
  let datesAreDates = true;
  for (const field of ['issued', 'expires']) {
    if (!isDate(mandate[field])) {
      problems.push(`'mandate.${field}' must be a date written YYYY-MM-DD`);
      datesAreDates = false;
    }
  }
  if (datesAreDates && mandate.issued > mandate.expires) {
    problems.push("'mandate.expires' is earlier than 'mandate.issued'");
  }
  if (!isText(mandate.revocation)) {
    problems.push("'mandate.revocation' is missing (say how to check the mandate is still in force)");
  }
  if (has(mandate, 'signature')) checkSignatureShape(mandate.signature, 'mandate.signature', problems);
  const answerable = mandate.answerable;
  if (!isObject(answerable) || !ANSWERABLE.has(answerable.who)) {
    problems.push("'mandate.answerable.who' must be one of: " + [...ANSWERABLE.keys()].join(', '));
  } else if (has(answerable, 'name') && !isText(answerable.name)) {
    problems.push("'mandate.answerable.name', when given, must be some text");
  } else if (answerable.who === 'named_person' && !has(answerable, 'name')) {
    problems.push("'mandate.answerable.name' is needed when a named person answers");
  }
  freeText(answerable, ['statement'], "'mandate.answerable': ", problems);
}

function checkPointer(pointer, where, problems) {
  if (!isObject(pointer)) {
    problems.push(`${where}: an evidence pointer must be an object`);
    return;
  }
  if (!isText(pointer.document_id)) problems.push(`${where}: an evidence pointer has no 'document_id'`);
  const hasPage = has(pointer, 'page');
  const hasPages = has(pointer, 'pages');
  if (hasPage === hasPages) problems.push(`${where}: an evidence pointer needs either 'page' or 'pages', not both`);
  else if (hasPage && !(isWhole(pointer.page) && pointer.page >= 1)) {
    problems.push(`${where}: 'page' must be a whole number, 1 or more`);
  } else if (hasPages) {
    const pages = pointer.pages;
    if (!(Array.isArray(pages) && pages.length === 2 && pages.every(isWhole) && pages[0] >= 1 && pages[0] <= pages[1])) {
      problems.push(`${where}: 'pages' must be [first, last] with first no greater than last`);
    }
  }
  if (has(pointer, 'quote') && !isText(pointer.quote)) problems.push(`${where}: 'quote', when given, must be some text`);
  if (has(pointer, 'paragraph') && !(isText(pointer.paragraph) || isWhole(pointer.paragraph))) {
    problems.push(`${where}: 'paragraph', when given, must be a number or text`);
  }
}

function checkEvidence(item, where, problems) {
  const evidence = has(item, 'evidence') ? item.evidence : [];
  if (!Array.isArray(evidence)) {
    problems.push(`${where}: 'evidence' must be a list of pointers`);
    return;
  }
  for (const pointer of evidence) checkPointer(pointer, where, problems);
}

function checkValue(value, where, problems) {
  if (!isObject(value)) {
    problems.push(`${where}: 'value' must be an object`);
    return;
  }
  if (has(value, 'name') && !isText(value.name)) problems.push(`${where}: 'value.name' must be some text`);
  if (has(value, 'amount') && !isAmount(value.amount)) problems.push(`${where}: 'value.amount' must be ${AMOUNT_RULE}`);
  if (has(value, 'date') && !isDate(value.date)) problems.push(`${where}: 'value.date' must be a date written YYYY-MM-DD`);
  freeText(value, ['currency', 'text'], `${where}, 'value': `, problems);
}

function checkSection(packet, name, fields, problems) {
  const section = packet[name];
  if (!isObject(section)) {
    problems.push(`'${name}' is missing or is not an object`);
    return null;
  }
  for (const field of fields) {
    if (!isText(section[field])) problems.push(`'${name}.${field}' is missing`);
  }
  return section;
}

function checkUnique(items, what, problems) {
  const seen = new Set();
  for (const item of items) {
    if (isObject(item) && isText(item.id)) {
      if (seen.has(item.id)) problems.push(`${what} id '${item.id}' is used twice`);
      seen.add(item.id);
    }
  }
}

/** Plain-language faults in a packet; empty when it is well formed. */
export function problemsIn(packet) {
  if (!isObject(packet)) return ['the packet must be a JSON object'];
  // Numbers with a fraction, numbers too large to carry exactly, and text that is not
  // Unicode: none of these has a canonical form, so none can be signed or sealed.
  const problems = faults(packet);
  if (!READABLE_VERSIONS.includes(packet.packet_version)) {
    problems.push(`'packet_version' must be "${PACKET_VERSION}" (this tool reads drafts ${READABLE_VERSIONS.join(' and ')})`);
  }
  if (has(packet, 'filed_on') && !isDate(packet.filed_on)) {
    problems.push("'filed_on', when given, must be a date written YYYY-MM-DD");
  }
  if (has(packet, 'mandate')) checkMandate(packet.mandate, problems);
  if (has(packet, 'seal')) checkSignatureShape(packet.seal, 'seal', problems);
  const declared = has(packet, 'checks_declared') ? packet.checks_declared : [];
  if (!Array.isArray(declared)) problems.push("'checks_declared', when given, must be a list");
  else {
    declared.forEach((entry, index) => {
      if (!(isObject(entry) && isText(entry.check) && CHECK_RESULTS.includes(entry.result)
          && (!has(entry, 'by') || isText(entry.by)))) {
        problems.push(`declared check ${index + 1} needs a 'check' name and a 'result' of ${CHECK_RESULTS.join(' or ')}`);
      }
    });
  }
  freeText(packet, ['note'], '', problems);
  checkSection(packet, 'filer', ['id', 'jurisdiction'], problems);
  const forum = checkSection(packet, 'forum', ['id', 'case_type'], problems);
  freeText(forum, ['checklist'], "'forum': ", problems);
  const prepared = checkSection(packet, 'prepared_by', ['mode'], problems);
  if (prepared && isText(prepared.mode) && !PREPARED_BY.has(prepared.mode)) {
    problems.push("'prepared_by.mode' must be one of: " + [...PREPARED_BY.keys()].join(', '));
  }
  freeText(prepared, ['tool'], "'prepared_by': ", problems);
  const review = packet.human_review;
  if (!isObject(review) || typeof review.reviewed !== 'boolean') {
    problems.push("'human_review.reviewed' is missing or is not true/false");
  }
  freeText(review, ['statement'], "'human_review': ", problems);
  const relief = packet.relief_sought;
  if (!Array.isArray(relief) || !relief.every(isText)) {
    problems.push("'relief_sought' is missing or is not a list of plain sentences");
  }

  const assertions = packet.assertions;
  if (!Array.isArray(assertions)) problems.push("'assertions' is missing or is not a list");
  else {
    checkUnique(assertions, 'assertion', problems);
    assertions.forEach((assertion, index) => {
      if (!isObject(assertion)) {
        problems.push(`assertion ${index + 1} must be an object`);
        return;
      }
      const where = `assertion ${isText(assertion.id) ? assertion.id : index + 1}`;
      if (!isText(assertion.id)) problems.push(`assertion ${index + 1} has no 'id'`);
      if (!isText(assertion.statement)) problems.push(`${where} has no 'statement'`);
      if (!ASSERTION_TYPES.includes(assertion.type)) {
        problems.push(`${where}: 'type' must be one of: ${ASSERTION_TYPES.join(', ')}`);
      }
      if (has(assertion, 'value')) checkValue(assertion.value, where, problems);
      checkEvidence(assertion, where, problems);
    });
  }

  const documents = packet.documents;
  if (!Array.isArray(documents)) problems.push("'documents' is missing or is not a list");
  else {
    checkUnique(documents, 'document', problems);
    documents.forEach((document, index) => {
      if (!isObject(document)) {
        problems.push(`document ${index + 1} must be an object`);
        return;
      }
      const where = `document ${isText(document.id) ? document.id : index + 1}`;
      if (!isText(document.id)) problems.push(`document ${index + 1} has no 'id'`);
      if (!isText(document.title)) problems.push(`${where} has no 'title'`);
      if (!(isWhole(document.page_count) && document.page_count >= 1)) {
        problems.push(`${where}: 'page_count' must be a whole number, 1 or more`);
      }
      if (document.sha256 !== undefined && document.sha256 !== null
          && !(typeof document.sha256 === 'string' && SHA256.test(document.sha256))) {
        problems.push(`${where}: 'sha256' must be 64 hexadecimal characters`);
      }
      if (has(document, 'file') && !(isText(document.file) && FILE_NAME.test(document.file)
          && document.file !== '.' && document.file !== '..')) {
        problems.push(`${where}: 'file' must be a plain file name, with no folder`);
      }
    });
  }

  const claims = has(packet, 'checklist_claims') ? packet.checklist_claims : [];
  if (!Array.isArray(claims)) problems.push("'checklist_claims', when given, must be a list");
  else {
    claims.forEach((claim, index) => {
      if (!isObject(claim)) {
        problems.push(`checklist claim ${index + 1} must be an object`);
        return;
      }
      const where = `checklist claim ${has(claim, 'item') ? claim.item : index + 1}`;
      if (!(isText(claim.item) || isWhole(claim.item))) problems.push(`checklist claim ${index + 1} has no 'item'`);
      if (!isText(claim.answer)) problems.push(`${where} has no 'answer'`);
      checkEvidence(claim, where, problems);
      freeText(claim, ['note'], `${where}: `, problems);
    });
  }
  return problems;
}

/** Return the packet if it is well formed; otherwise throw a PacketError listing every fault. */
export function wellFormed(packet) {
  const problems = problemsIn(packet);
  if (problems.length) throw new PacketError(problems);
  return packet;
}

/** Read the text of a packet strictly and shape-check it. Throws a PacketError if it is malformed. */
export function readPacket(text) {
  let packet;
  try {
    packet = readJson(text);
  } catch (error) {
    if (!(error instanceof ReadError)) throw error;
    throw new PacketError([`the file is not valid JSON (${error.message})`]);
  }
  return wellFormed(packet);
}
