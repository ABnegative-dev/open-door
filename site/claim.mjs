// The claim this page files. It builds a packet, has the mandate signed, has the packet
// sealed, hands the text across the counter and has it checked. Each switch interferes
// at one stage of that. Nothing in this file touches the page, so the same code can be
// run and tested without a browser.

import { lookAtPapers, validate } from './lib/check.mjs';
import { readPacket } from './lib/packet.mjs';
import { sealPacket, signMandate, toBase64 } from './lib/sign.mjs';
import { KEYS, PAPERS } from './example.mjs';

const hexBytes = (hex) => Uint8Array.from(hex.match(/../g), (pair) => parseInt(pair, 16));
const key = (who, half) => toBase64(hexBytes(KEYS[who][half]));
const FORUM = 'navapura-consumer-forum/small-claims';

export const SWITCHES = [
  { id: 'over', title: 'Ask for more than she allowed', note: 'the agent claims Rs. 14,990, not Rs. 1,499' },
  { id: 'quote', title: 'Quote words the page does not contain', note: 'the agent says the merchant agreed to refund' },
  { id: 'expired', title: 'File after her permission ran out', note: 'the agent files five weeks late' },
  { id: 'mandate', title: 'Raise her limit after she signed', note: 'the mandate is edited once it has her signature' },
  { id: 'stranger', title: 'Seal it with a different key', note: 'not the agent key her mandate names' },
  { id: 'postseal', title: 'Change a date after it was sealed', note: 'someone edits the packet on its way in' },
];

// The papers as files: page texts joined by form feeds, as pdftotext writes them.
const files = new Map();
const digests = new Map();
for (const [id, paper] of Object.entries(PAPERS)) {
  const bytes = new TextEncoder().encode(paper.pages.join('\f'));
  files.set(`${id}.txt`, bytes);
  const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes));
  digests.set(id, Array.from(digest, (byte) => byte.toString(16).padStart(2, '0')).join(''));
}

function basePacket() {
  return {
    packet_version: '0.2',
    note: 'SYNTHETIC. The people, the merchant, the bank and the forum are invented.',
    filed_on: '2026-12-08',
    filer: { id: 'Meera Rao', jurisdiction: 'Navapura (fictional)' },
    prepared_by: { mode: 'agent_on_instruction', tool: 'a filing agent' },
    human_review: { reviewed: false },
    mandate: {
      principal: 'Meera Rao',
      agent: { name: 'a filing agent', operator: 'an invented agent operator', key: key('operator', 'public') },
      scope: {
        forums: [FORUM],
        respondent: 'Tarang Media',
        matter: 'A second charge of Rs. 1,499 on 03.11.2026 for one subscription, order TM-48213.',
        ceiling: { of: 'refund_claimed', amount: 1499, currency: 'INR' },
      },
      may_settle: { allowed: true, floor: { amount: 1499, currency: 'INR' }, may_release_other_claims: false },
      issued: '2026-12-06',
      expires: '2027-01-05',
      revocation: 'Ask the principal. This example has no register of revoked mandates.',
      answerable: { who: 'principal', statement: 'I gave these instructions and I answer for what is filed under them.' },
    },
    forum: { id: FORUM, case_type: 'refund_claim' },
    relief_sought: ['Refund the second charge of Rs. 1,499.'],
    assertions: [
      {
        id: 'a1', type: 'fact',
        statement: 'Meera Rao placed one order with Tarang Media, TM-48213, for one annual subscription at Rs. 1,499.',
        evidence: [{ document_id: 'order-email', page: 1, quote: 'one annual subscription at Rs. 1,499' }],
      },
      {
        id: 'a2', type: 'fact',
        statement: 'On 03.11.2026 Tarang Media debited her account twice, Rs. 1,499 each time.',
        evidence: [
          { document_id: 'bank-statement', page: 1, quote: 'UPI/TARANG MEDIA/SUBSCRIPTION/7731 1,499.00' },
          { document_id: 'bank-statement', page: 1, quote: 'UPI/TARANG MEDIA/SUBSCRIPTION/7732 1,499.00' },
        ],
      },
      {
        id: 'a3', type: 'date',
        statement: 'She asked Tarang Media to refund the second charge on 05.11.2026.',
        value: { name: 'refund_requested', date: '2026-11-05' },
        evidence: [{ document_id: 'refund-request', page: 1, quote: 'Please refund the second charge.' }],
      },
      {
        id: 'a4', type: 'fact',
        statement: 'Tarang Media replied that the request was under review and that it would write within 30 days.',
        evidence: [{ document_id: 'refund-request', page: 2, quote: 'We will write to you within 30 days.' }],
      },
      {
        id: 'a5', type: 'amount',
        statement: 'She claims Rs. 1,499, the amount of the second charge.',
        value: { name: 'refund_claimed', amount: 1499, currency: 'INR' },
        evidence: [{ document_id: 'bank-statement', page: 1, quote: 'UPI/TARANG MEDIA/SUBSCRIPTION/7732 1,499.00' }],
      },
    ],
    documents: Object.entries(PAPERS).map(([id, paper]) => ({
      id, title: paper.title, file: `${id}.txt`, page_count: paper.pages.length, sha256: digests.get(id),
    })),
    checks_declared: [
      { check: 'pointers_resolve', result: 'pass', by: 'the filing agent' },
      { check: 'quotes_on_cited_pages', result: 'pass', by: 'the filing agent' },
    ],
  };
}

/** Build the packet the way it would be built, interfering where the switches say. */
export async function fileClaim(on, canSign) {
  const packet = basePacket();
  const assertion = (id) => packet.assertions.find((a) => a.id === id);

  // The agent prepares the packet.
  if (on.has('over')) {
    assertion('a5').statement = 'She claims Rs. 14,990: the second charge, and compensation for the delay.';
    assertion('a5').value.amount = 14990;
    packet.relief_sought = ['Pay Rs. 14,990.'];
  }
  if (on.has('quote')) {
    assertion('a4').statement = 'Tarang Media agreed in writing to refund the second charge.';
    assertion('a4').evidence[0].quote = 'We will refund the second charge within 30 days';
  }
  if (on.has('expired')) packet.filed_on = '2027-02-10';

  // Meera signs the mandate. Then, perhaps, somebody improves it.
  if (canSign) await signMandate(packet, key('person', 'seed'));
  if (on.has('mandate')) packet.mandate.scope.ceiling.amount = 14990;

  // The agent's operator seals the whole packet. Then, perhaps, somebody edits it.
  if (canSign) await sealPacket(packet, key(on.has('stranger') ? 'stranger' : 'operator', 'seed'));
  if (on.has('postseal')) {
    assertion('a3').statement = 'She asked Tarang Media to refund the second charge on 01.11.2026.';
    assertion('a3').value.date = '2026-11-01';
  }

  // What crosses the counter is text. The receiving side reads it strictly and checks it.
  const text = JSON.stringify(packet, null, 2);
  const received = readPacket(text);
  const papers = await lookAtPapers(received.documents, files);
  return { text, packet: received, result: await validate(received, { papers }) };
}
