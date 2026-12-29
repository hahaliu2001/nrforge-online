'use strict';
// The tests of cases.json and the latest requests. Text goes in with textContent only.
const REPO = 'hahaliu2001/nrforge-online', $ = id => document.getElementById(id);
const el = (tag, set = {}, ...inside) => { const e = Object.assign(document.createElement(tag), set); e.append(...inside); return e; };

async function cases() {
  const list = await (await fetch('cases.json')).json();
  $('cases').replaceChildren(...list.map(c => {
    const ask = new URLSearchParams({title: `Run ${c.id}`, body: `Please run ${c.id}: ${c.title}. Press "Create" to start; the result is posted here.`});
    return el('div', {className: 'case'},
      el('div', {}, el('h3', {textContent: `${c.id}: ${c.title}`}), el('p', {textContent: c.text}), el('p', {className: 'quiet', textContent: `${c.parts.join(' · ')} · about ${c.minutes} minutes`})),
      el('a', {className: 'button', href: `https://github.com/${REPO}/issues/new?${ask}`, textContent: 'Run', ariaLabel: `Run ${c.id}`}));
  }));
}

async function runs() {
  const reply = await fetch(`https://api.github.com/repos/${REPO}/issues?state=all&labels=run&per_page=10`);
  if (!reply.ok) throw new Error(reply.status);
  const list = await reply.json();
  if (!list.length) return $('runs').replaceChildren(el('p', {className: 'quiet', textContent: 'No test has been run yet.'}));
  const rows = list.map(i => {
    const names = i.labels.map(l => l.name), state = i.state === 'open' ? 'Running' : names.includes('PASS') ? 'PASS' : names.includes('FAIL') ? 'FAIL' : 'Not run';
    return el('tr', {}, el('td', {textContent: i.title.replace(/^Run /, '')}), el('td', {className: state, textContent: state}),
      el('td', {textContent: new Date(i.created_at).toLocaleString()}), el('td', {}, el('a', {href: `https://github.com/${REPO}/issues/${Number(i.number)}`, textContent: 'Details'})));
  });
  $('runs').replaceChildren(el('table', {}, el('thead', {}, el('tr', {}, ...['Test', 'Result', 'Started', ''].map(t => el('th', {textContent: t})))), el('tbody', {}, ...rows)));
}

cases().catch(() => $('cases').replaceChildren(el('p', {textContent: 'The list of tests could not be loaded.'})));
runs().catch(() => $('runs').replaceChildren(el('p', {}, 'The results can not be shown here now. ', el('a', {href: `https://github.com/${REPO}/issues?q=label%3Arun`, textContent: 'See them on GitHub'}))));
