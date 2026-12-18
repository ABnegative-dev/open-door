// Draws the filing and the check slip, and runs the claim again whenever a switch is
// thrown. What is filed, and how it is interfered with, is in claim.mjs.

import { HEADINGS, MANDATE } from './lib/check.mjs';
import { money } from './lib/packet.mjs';
import { available, short } from './lib/sign.mjs';
import { squash } from './lib/text.mjs';
import { SWITCHES, fileClaim } from './claim.mjs';
import { PAPERS } from './example.mjs';

const day = (iso) => iso.split('-').reverse().join('.');

// --- drawing -----------------------------------------------------------------------

function h(tag, attributes = {}, ...children) {
  const element = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) {
    if (name === 'class') element.className = value;
    else if (name.startsWith('on')) element.addEventListener(name.slice(2), value);
    else if (value !== false && value !== null && value !== undefined) element.setAttribute(name, value);
  }
  element.append(...children.flat().filter((child) => child !== null && child !== false));
  return element;
}

const changed = (isChanged, text) => (isChanged ? h('span', { class: 'changed' }, text) : text);

/** Where `quote` sits in the raw page text once white space is collapsed, or null. */
function locate(page, quote) {
  const map = [];
  let flat = '';
  for (let i = 0; i < page.length; i++) {
    const one = squash(`x${page[i]}x`);
    if (one === 'x x') {
      if (flat && !flat.endsWith(' ')) {
        flat += ' ';
        map.push(i);
      }
    } else {
      flat += page[i];
      map.push(i);
    }
  }
  const start = flat.indexOf(squash(quote));
  if (start < 0) return null;
  return [map[start], map[start + squash(quote).length - 1] + 1];
}

const open = new Set(['a2/1']);

function pointerView(pointer, id, rerender) {
  const paper = PAPERS[pointer.document_id];
  const isOpen = open.has(id);
  const button = h('button', {
    class: 'ptr', type: 'button', 'aria-expanded': String(isOpen),
    onclick: () => {
      if (isOpen) open.delete(id);
      else open.add(id);
      rerender();
    },
  }, `${paper.label}, p. ${pointer.page}`);
  if (!isOpen) return [button];
  const text = paper.pages[pointer.page - 1];
  const found = locate(text, pointer.quote);
  const body = found
    ? h('pre', {}, text.slice(0, found[0]), h('mark', {}, text.slice(found[0], found[1])), text.slice(found[1]))
    : h('pre', {}, text);
  return [button, h('div', { class: 'page' },
    h('div', { class: 'ph' }, h('span', {}, paper.title), h('span', {}, `page ${pointer.page} of ${paper.pages.length}`)),
    body,
    found ? null : h('div', { class: 'miss' }, `Not on this page: “${pointer.quote}”`))];
}

function drawFiling({ packet }, on, rerender) {
  const mandate = packet.mandate;
  const { ceiling } = mandate.scope;
  const { floor } = mandate.may_settle;
  const signature = mandate.signature;
  const seal = packet.seal;
  const filing = document.getElementById('filing');
  filing.replaceChildren(
    h('div', { class: 'cause' },
      h('strong', {}, 'NAVAPURA CONSUMER FORUM · SMALL CLAIMS'),
      `${packet.filer.id} v. ${mandate.scope.respondent}`, h('br'),
      'Refund claim, filed ', changed(on.has('expired'), day(packet.filed_on)),
      ' by an AI agent on her instruction'),
    h('div', { class: 'part mandate' },
      h('h3', {}, 'Mandate · what she allowed'),
      h('p', {}, `${mandate.principal} authorises ${mandate.agent.name} to claim against ${mandate.scope.respondent} `
        + 'before this forum, for no more than ', changed(on.has('mandate'), money(ceiling.amount, ceiling.currency)),
        `. It may settle for not less than ${money(floor.amount, floor.currency)} and may not give up any other claim. `
        + `In force from ${day(mandate.issued)} to ${day(mandate.expires)}. If the filing is wrong, she answers for it.`),
      signature
        ? h('span', { class: 'chip sign' }, `signed · her key ${short(signature.public_key)}`)
        : h('span', { class: 'chip' }, 'not signed')),
    h('div', { class: 'part' },
      h('h3', {}, 'Asks for'),
      h('p', {}, changed(on.has('over'), packet.relief_sought[0]))),
    h('div', { class: 'part' },
      h('h3', {}, 'Says, and where to look'),
      h('ol', { class: 'assertions' }, packet.assertions.map((assertion) => {
        const touched = (assertion.id === 'a5' && on.has('over')) || (assertion.id === 'a4' && on.has('quote'))
          || (assertion.id === 'a3' && on.has('postseal'));
        const pointers = assertion.evidence.map((pointer, n) => pointerView(pointer, `${assertion.id}/${n}`, rerender));
        const buttons = pointers.map(([button]) => button);
        const pages = pointers.map(([, page]) => page).filter(Boolean);
        return h('li', {},
          h('div', {}, h('span', { class: 's' }, changed(touched, assertion.statement)), ' ',
            buttons.flatMap((button, n) => (n ? [' · ', button] : [button]))),
          pages);
      }))),
    h('div', { class: 'part' },
      h('h3', {}, 'Declares'),
      h('p', {}, 'The agent says it checked, before filing, that every pointer leads to a page and that every quoted '
        + 'passage is on the page cited.')),
    h('div', { class: 'part sealrow' },
      h('h3', {}, 'Seal · over everything above'),
      seal
        ? h('span', { class: 'chip seal' }, 'sealed · ', changed(on.has('stranger'), `key ${short(seal.public_key)}`))
        : h('span', { class: 'chip' }, 'not sealed')),
  );
}

function status(label, state, words, why) {
  return [h('dt', {}, label), h('dd', {}, h('span', { class: `st ${state}` }, words), why ? h('span', { class: 'why' }, why) : null)];
}

const GOOD_WORDS = { valid: 'unchanged since signing', unsigned: 'not signed', unsealed: 'not sealed', not_checked: 'not checked' };

function drawSlip({ result }, canSign) {
  const { findings } = result;
  const outside = findings.filter((finding) => finding.kind === MANDATE).length;
  const signature = result.mandate_signature;
  const seal = result.seal;
  const contradicted = result.declared_checks.filter((check) => check.rerun && check.rerun !== check.declared);
  const state = (entry) => (entry.status === 'valid' ? 'good' : ['unsigned', 'unsealed', 'not_checked'].includes(entry.status) ? 'none' : 'bad');
  const words = (entry, bad) => GOOD_WORDS[entry.status] ?? bad;
  const slip = document.getElementById('slip');
  slip.replaceChildren(...[
    h('dl', { class: 'status' },
      status('pointers', result.traceable === result.assertions ? 'good' : 'bad',
        `${result.traceable} of ${result.assertions} assertions lead to the page cited`),
      status('mandate', state(signature), words(signature, 'changed since she signed it'),
        signature.status === 'valid' ? 'This does not show who holds the key.' : null),
      status('limits', outside ? 'bad' : 'good', outside ? 'the filing steps outside the mandate' : 'the filing stays inside the mandate'),
      status('seal', state(seal), seal.status === 'key_not_named' ? 'sealed by a key the mandate does not name'
        : seal.status === 'valid' ? 'unchanged since sealing' : words(seal, 'changed since it was sealed'),
        seal.status === 'valid' ? 'Sealed with the agent key the mandate names.' : null),
      status('declared', contradicted.length ? 'bad' : 'good',
        contradicted.length ? 'a check the agent says it passed fails here' : 'checks run again here, same answers')),
    canSign ? null : h('p', { class: 'small' }, 'This browser cannot do Ed25519, so the page could not sign or seal. '
      + 'The other checks ran.'),
    h('div', { class: 'findings' },
      h('h3', {}, findings.length ? `For the officer to look at · ${findings.length}` : 'For the officer to look at'),
      findings.length
        ? h('ul', {}, findings.map((finding) => h('li', {}, h('b', {}, HEADINGS.get(finding.kind)), h('span', {}, finding.message))))
        : h('p', { class: 'none' }, 'Nothing. Every assertion can be followed to a page, and the filing is the one '
          + 'she authorised and the agent sealed.')),
    h('div', { class: 'slipfoot small' }, findings.length
      ? 'Findings are for a person to look at. None of them turns the filing away, and none says whether she is owed the money.'
      : 'This is not a ruling. Whether she is owed the money is for the forum to decide.'),
  ].filter(Boolean));
}

// --- the page ----------------------------------------------------------------------

const on = new Set();
const canSign = await available();
const switches = document.getElementById('switches');
const reset = document.getElementById('reset');
let turn = 0;

async function run() {
  const mine = ++turn;
  const outcome = await fileClaim(on, canSign);
  if (mine !== turn) return; // a later change has overtaken this one
  const rerender = () => drawFiling(outcome, on, rerender);
  rerender();
  drawSlip(outcome, canSign);
  document.getElementById('raw').textContent = outcome.text;
  reset.disabled = on.size === 0;
  for (const button of switches.querySelectorAll('button')) {
    button.setAttribute('aria-pressed', String(on.has(button.dataset.id)));
  }
}

switches.replaceChildren(...SWITCHES.map((item) => h('li', {}, h('button', {
  class: 'switch', type: 'button', 'data-id': item.id, 'aria-pressed': 'false',
  onclick: () => {
    if (on.has(item.id)) on.delete(item.id);
    else {
      on.add(item.id);
      if (item.id === 'quote') open.add('a4/0');
    }
    run();
  },
}, h('b', {}, item.title), h('span', {}, item.note)))));

reset.addEventListener('click', () => {
  on.clear();
  run();
});

run();
