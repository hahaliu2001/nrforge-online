'use strict';
// The pages of NRForge-Lab ask a server on the same computer. Here the answers come from a file and from the requests at GitHub:
// an issue with the label `run` is a run, and a comment of the bot below it has the result. Text of an issue is only ever shown as text.
(() => {
  const BASE = '/nrforge-online', REPO = 'hahaliu2001/nrforge-online', API = `https://api.github.com/repos/${REPO}/issues`;
  const EVERY = 180000, KEPT = 'nrforge-online-runs', ASKED = 'nrforge-online-asked', BOT = 'github-actions[bot]', real = window.fetch.bind(window);  // GitHub answers 60 questions an hour without an account
  let fixed = null, issues = [], asked = 0, message = '';
  const results = new Map();  // of the runs that have ended

  const kept = () => { try { return JSON.parse(sessionStorage.getItem(KEPT)) || {}; } catch { return {}; } };
  async function github(url) {
    const reply = await real(url, {headers: {Accept: 'application/vnd.github+json'}});
    if (!reply.ok) throw new Error([403, 429].includes(reply.status) ? 'GitHub 限制了查询次数，结果要晚一些才能更新' : '读不到 GitHub 上的结果，请稍后再试');
    return reply.json();
  }

  async function look() {
    const old = kept();  // another page of this site has just asked
    if (old.asked > asked) ({asked, issues} = old);
    const waits = Date.now() - Number(localStorage.getItem(ASKED));  // of this visitor for a result: most come between 1 and 5 minutes
    if (Date.now() - asked < (waits < 300000 ? 14000 : waits < 900000 ? 40000 : EVERY)) return;
    asked = Date.now();
    try {
      issues = (await github(`${API}?state=all&labels=run&per_page=100`)).map(i => ({number: i.number, title: i.title, ...(i.title.startsWith('System ') ? {body: (i.body || '').slice(0, 2500)} : {}), state: i.state, labels: i.labels.map(l => l.name), created: i.created_at, closed: i.closed_at}));
      message = '';
    } catch (problem) { message = problem instanceof TypeError ? '读不到 GitHub 上的结果，请稍后再试' : problem.message; }
    sessionStorage.setItem(KEPT, JSON.stringify({asked, issues}));
  }

  const capture = c => `https://github.com/${REPO}/releases/download/captures-${c.thirdparty.length ? `interop-${c.core}` : 'nrforge'}/${c.id}.zip`;  // as tools/captures.py

  const named = p => `system-${p.id}-${p.core}`, captureOf = p => `https://github.com/${REPO}/releases/download/captures-systems/${named(p)}.zip`;  // as tools/captures.py

  function run(i) {
    const id = i.title.replace(/^Run /, ''), one = fixed.cases.find(c => c.id === id);
    return one ? {...base(i), case: id, title: one.title} : null;
  }
  function base(i) {
    const started = Date.parse(i.created) / 1000;
    return {id: String(i.number), started, state: i.state === 'open' ? 'RUNNING' : i.labels.includes('PASS') ? 'PASS' : i.labels.includes('FAIL') ? 'FAIL' : 'NOT RUN',
      seconds: Math.round((i.state === 'open' ? Date.now() : Date.parse(i.closed)) / 1000 - started), link: `https://github.com/${REPO}/issues/${Number(i.number)}`, combo: fixed.combo, checks: []};
  }

  function system(i) {
    const [, id, core, codes] = /^System (\S+) (\S+): (.+)$/.exec(i.title) || [], preset = fixed.presets.find(p => p.id === id && p.core === core);
    let changes = null;
    try { changes = JSON.parse(/^Changes: (.+)$/m.exec(i.body)?.[1] ?? 'null'); } catch { /* not by the page */ }
    return preset ? {...base(i), preset, codes: codes.split(' '), changes} : null;
  }

  function read(text) {  // what tools/request.py writes; of a system also in Chinese, which the page translates itself
    text = text.replace(/<details><summary>All checks<[^]*(?=<details><summary>中文<)/, '');
    const combo = /NRForge ([\w.-]+) \(RAN (\w+), PHY (\w+), 5GC (\w+)\)/.exec(text), others = /5GC \w+\)((?:, [\w .()-]+)*)\.$/m.exec(text)?.[1], seconds = /checks passed, (\d+) s/.exec(text);
    const capture = new RegExp(`\\((https://github\\.com/${REPO}/actions/runs/\\d+/artifacts/\\d+)\\)`).exec(text);
    return {...(capture ? {capture: capture[1]} : {}), combo: combo ? {name: combo[1], ran: combo[2], phy: combo[3], fivegc: combo[4]} : {ran: '?', phy: '?', fivegc: '?'}, ...(others ? {thirdparty: others.slice(2).split(', ')} : {}), ...(seconds ? {seconds: Number(seconds[1])} : {}),
      checks: [...text.matchAll(/^(PASS|FAIL|INFO)  (.*)$/gm)].map(m => ({status: m[1], text: m[2]}))};
  }

  async function answer(path) {
    fixed ??= await (await real(`${BASE}/state.json?e20e4ee580`)).json();
    if (path === '/api/state') {
      await look();
      const runs = issues.map(run).filter(Boolean), last = {};
      for (const r of runs) if (r.state !== 'NOT RUN') last[r.case] ??= {id: r.id, state: r.state, started: r.started};
      for (const c of fixed.cases) if (c.ready) last[c.id] ??= {id: `ready-${c.id}`, ...c.ready};
      return {...fixed, runs: runs.slice(0, 30), last, waiting: [], batch: [], paused: false, message};
    }
    if (path === '/api/systems') {
      await look();
      return {presets: fixed.presets.filter(p => p.open || p.ready), pairs: fixed.pairs, combo: fixed.combo, runs: issues.map(system).filter(Boolean).slice(0, 30), message};
    }
    if (path === '/api/radio') return (await real(`${BASE}/radio.json?9c03bb0db8`)).json();
    const ready = fixed.cases.find(c => c.ready && path === `/api/runs/ready-${c.id}`);
    if (ready) return {...await (await real(`${BASE}/results/${ready.id}.json`)).json(), id: `ready-${ready.id}`, title: ready.title, capture: capture(ready)};
    const tried = fixed.presets.find(p => p.ready && path === `/api/runs/ready-${named(p)}`);
    if (tried) return {...await (await real(`${BASE}/results/${named(tried)}.json`)).json(), id: `ready-${named(tried)}`, preset: tried, codes: tried.tried, capture: captureOf(tried)};
    const number = /^\/api\/runs\/(\d+)$/.exec(path)?.[1], issue = issues.find(i => String(i.number) === number), one = issue && (run(issue) || system(issue));
    if (!one) throw new Error('没有这个结果');
    if (one.state === 'RUNNING') return one;
    if (!results.has(number)) {
      const found = (await github(`${API}/${number}/comments?per_page=100`)).filter(c => c.user.login === BOT).map(c => read(c.body)).filter(r => r.checks.length);
      results.set(number, found.at(-1) || {});
    }
    const all = {...one, ...results.get(number)};
    if (Date.now() / 1000 - one.started > 30 * 86400) delete all.capture;  // GitHub has deleted it
    return all;
  }

  document.addEventListener('click', e => { if (e.target.closest?.(`a[href^="https://github.com/${REPO}/issues/new"]`)) localStorage.setItem(ASKED, Date.now()); });
  window.fetch = async (path, options) => {
    if (typeof path !== 'string' || !path.startsWith('/api/')) return real(path, options);
    try {
      const data = await answer(path);
      return {ok: true, json: async () => data};
    } catch (problem) {
      if (problem instanceof TypeError) throw problem;
      return {ok: false, json: async () => ({error: problem.message})};
    }
  };
  globalThis.ONLINE = {capture, captureOf, result: p => `#ready-${named(p)}`, wait: (c, seconds) => (c.online || seconds) + 60 + 90 * c.thirdparty.length, wireshark: english => `${BASE}/files/${english ? 'en/' : ''}nrforge-wireshark.zip`, limit: 10, system: (title, more) => `https://github.com/${REPO}/issues/new?${new URLSearchParams({title, body: `Press "Create" to start this system. The result is posted here and on the page.${more ? `\n\n${more}` : ''}`})}`, request: c => `https://github.com/${REPO}/issues/new?${new URLSearchParams({title: `Run ${c.id}`, body: `Press "Create" to run ${c.id}. The result is posted here and on the page.`})}`};
})();
