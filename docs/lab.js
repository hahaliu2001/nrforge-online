'use strict';
// The page shows what /api/state and /api/runs/<id> say. Text goes in with textContent only.
const STATES = {PASS: '通过', FAIL: '失败', INFO: '只显示', RUNNING: '正在运行', STOPPED: '已停止', DONE: '已结束', 'CUT OFF': '被中断', WAITING: '排队中', 'NOT RUN': '没能启动'};
const $ = id => document.getElementById(id);
let state = null, chosen = null, shown = '', log = {run: null, name: null, next: null, text: ''}, busy = false, error = '';
const PARTS = {core: '5GC', ue: 'UE（终端）', ran: 'RAN（基站）'};
const CHOICES = {...PARTS, simulator: '射频模拟器'};  // what the page asks for
const SIMULATORS = {none: '不加信道', nrforge: 'NRForge 射频模拟器', oai: 'OAI rfsimulator'};
const ONLINE = globalThis.ONLINE;  // set on the public site: the tests run at GitHub, one for each request; nothing of this computer
const interop = !!$('systems');  // interop.html: the same page, with the choice of the systems instead of the categories
const wantedSystem = Object.fromEntries(Object.keys(CHOICES).map(part => [part, new URLSearchParams(location.search).get(part) || '']));
// The RANs that a UE works with: UERANSIM has no real air interface, and the simulated PHY of our UE is that of our DU.
const WORKS = {simulated: ['ours'], ours: ['ours', 'ocudu', 'oai'], ueransim: ['ueransim'], oai: ['ours', 'ocudu', 'oai']};
let follows = null;  // the RAN is the only one for the core and the UE, not a choice of the user; null before the first cases came

const picked = new Set();  // the cases to run together; kept while the user looks at other categories

function el(tag, attributes = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) {
    if (name.startsWith('on')) node.addEventListener(name.slice(2), value);
    else if (value === true) node.setAttribute(name, '');
    else if (value !== false && value != null) node.setAttribute(name, value);
  }
  node.append(...children.filter(c => c != null));
  return node;
}
const badge = s => el('span', {class: `state ${s.replace(' ', '-')}`}, STATES[s] || s);
const time = t => new Date(t * 1000).toLocaleString(LOCALE, {month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit'});
const duration = s => s == null ? '' : s < 90 ? `${s} 秒` : s < 5400 ? `${Math.round(s / 60)} 分钟` : `${(s / 3600).toFixed(1)} 小时`;

async function get(path) {
  const reply = await fetch(path), data = await reply.json();
  if (!reply.ok) throw new Error(data.error);
  return data;
}
async function post(path, body) {
  try {
    const reply = await fetch(path, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
    const data = await reply.json();
    error = reply.ok ? '' : data.error;
  } catch { error = '连不上 NRForge-Lab 服务'; }
  await refresh();
}
// What is shown has an address of its own, after the #: `case=S1&from=all`, `run=...`, `category=...`. So it can be kept or sent, and the browser can go back.
const address = value => `#${new URLSearchParams(Object.entries(value).filter(([, v]) => v))}`;
function addressed() {
  const found = Object.fromEntries(['category', 'case', 'run', 'batch', 'from'].map(key => [key, new URLSearchParams(location.hash.slice(1)).get(key)]).filter(([, value]) => value));
  return found.category || found.case || found.run || found.batch ? found : null;
}
function choose(value) {
  if (address(value) !== location.hash) {
    history.replaceState({top: scrollY}, '');  // to come back to the same place of a list
    history.pushState(null, '', address(value));
  }
  chosen = value; shown = '';
  refresh().then(() => innerWidth <= 860 ? $('detail').scrollIntoView() : scrollTo(0, 0));
}
addEventListener('popstate', e => { chosen = addressed(); shown = ''; refresh().then(() => scrollTo(0, e.state?.top || 0)); });
const running = () => state.runs.find(r => r.state === 'RUNNING');

const real = c => c.uses.includes('phy');
const seconds = c => state.last[c.id]?.passed ?? c.seconds;  // of the last run that passed, else a guess
const result = c => state.waiting.includes(c.id) ? 'WAITING' : state.last[c.id]?.state;

const OURS = {core: 'NRForge-5GC', ran: 'NRForge-RAN', ue: 'NRForge-UE (PHY)'};
const MEANING = {simulated: '模拟 PHY：没有波形，跑得快', ours: '真实 PHY：处理真实的波形'};  // of the two short names of our UE
const maker = (part, name) => name === 'simulated' ? 'NRForge-UE (sim)' : name === 'ours' ? OURS[part] : name === 'oai' ? {ue: 'OAI-UE', ran: 'OAI-gNB'}[part] : state.products[name];
const systemOf = c => c.parts ??= {...c.system, ue: c.system.ue === 'ours' && !real(c) ? 'simulated' : c.system.ue};
const systemText = system => `5GC：${maker('core', system.core)} · UE：${maker('ue', system.ue)} · RAN：${maker('ran', system.ran)}`;
const fits = (c, wanted = wantedSystem) => Object.keys(PARTS).every(part => !wanted[part] || systemOf(c)[part] === wanted[part]) && (!wanted.simulator || c.simulator === wanted.simulator);
const external = () => state.external ??= state.cases.filter(c => c.thirdparty.length);
const kinds = () => state.kinds ??= [...new Map(external().map(c => [JSON.stringify([systemOf(c), c.simulator]), c])).values()];  // one case of each combination
const fewCases = 25;  // more of one combination show only after a 5GC is chosen
const here = c => interop === c.thirdparty.length > 0;  // the cases of this page

const total = cases => cases.reduce((sum, c) => sum + seconds(c), 0);
const byId = id => state.cases.find(c => c.id === id);

function remaining() {
  const run = running(), c = run && byId(run.case);
  return total(state.waiting.map(byId)) + (c ? Math.max(0, seconds(c) - (Date.now() / 1000 - run.started)) : 0);
}

const CLOSED = 'nrforge-closed-batch', batchName = items => items.map(i => `${i.case} ${i.run}`).join();  // the finished batch that the user does not want to see any more

function queueList() {
  const run = running(), waiting = state.waiting, items = localStorage.getItem(CLOSED) === batchName(state.batch) ? [] : state.batch, bad = items.filter(failed).length;
  const done = items.filter(i => !['WAITING', 'RUNNING'].includes(i.state)).length, over = done === items.length;
  return [
    state.paused ? el('h2', {}, `上次没跑完的排队（${waiting.length}）`) : run || waiting.length ? el('h2', {}, '正在运行和排队') : items.length ? el('h2', {}, '批量运行') : null,
    items.length && over ? el('div', {class: 'last'}, el('button', {class: 'item', 'aria-current': !!chosen.batch, onclick: () => choose({batch: true})},
      el('div', {class: 'row'}, el('span', {}, `上一批：${items.length} 个`), el('span', {class: `state ${bad ? 'FAIL' : 'PASS'}`}, bad ? `${bad} 个没有通过` : '全部通过'))),
      el('button', {class: 'close', 'aria-label': '不再显示这一批', title: '不再显示这一批', onclick: () => { localStorage.setItem(CLOSED, batchName(items)); lists(); }}, '×')) :
    items.length ? el('button', {class: 'item', 'aria-current': !!chosen.batch, onclick: () => choose({batch: true})},
      el('div', {class: 'row'}, el('span', {}, `这一批 ${done} / ${items.length}`), el('span', {class: bad ? 'state FAIL' : 'quiet'}, bad ? `${bad} 个没有通过` : '')),
      el('progress', {max: items.length, value: done, 'aria-label': '这一批的进度'})) : null,
    run ? el('button', {class: 'item', 'aria-current': chosen.run === run.id, onclick: () => choose({run: run.id})},
      el('div', {class: 'row'}, el('span', {}, run.case), badge('RUNNING'))) : null,
    ...waiting.slice(0, 5).map(id => el('button', {class: 'item', 'aria-current': chosen.case === id, onclick: () => choose({case: id})},
      el('div', {class: 'row'}, el('span', {}, id), badge('WAITING')))),
    waiting.length > 5 ? el('p', {class: 'quiet'}, `还有 ${waiting.length - 5} 个在排队`) : null,
    waiting.length ? el('p', {class: 'quiet'}, `全部跑完约还要 ${duration(Math.round(remaining()))}`) : null,
    state.paused || waiting.length ? el('div', {class: 'actions'}, ...queueButtons()) : null].filter(Boolean);
}

const queueButtons = () => state.paused
  ? [el('button', {class: 'button main', onclick: () => post('/api/resume', {})}, '继续'), el('button', {class: 'button', onclick: () => post('/api/clear', {})}, '放弃')]
  : [el('button', {class: 'button', onclick: () => post('/api/clear', {})}, '清空排队'),
    running() ? el('button', {class: 'button', onclick: async () => { await post('/api/clear', {}); if (!error) await post('/api/stop', {}); }}, '停止并清空') : null].filter(Boolean);

const ables = cases => cases.filter(c => !c.unable).length;

function lists() {
  const row = (name, category, cases) => el('button', {class: 'item', 'aria-current': chosen.category === category, onclick: () => choose({category})},
    el('div', {class: 'row'}, el('span', {}, name), el('span', {class: 'quiet'}, `${cases.filter(c => !c.unable && state.last[c.id]?.state === 'PASS').length} / ${ables(cases)} 通过`)));
  $('categories')?.replaceChildren(row('全部用例', 'all', state.cases.filter(here)), ...Object.entries(state.categories).flatMap(([id, name]) => {
    const cases = state.cases.filter(c => here(c) && c.category === id);
    return cases.length ? [row(name, id, cases)] : [];
  }));
  $('queue').replaceChildren(...queueList());
  const runs = state.runs.filter(r => byId(r.case) ? here(byId(r.case)) : !interop);
  $('runs').replaceChildren(...(runs.length ? runs.map(r =>
    el('button', {class: 'item', 'aria-current': chosen.run === r.id, onclick: () => choose({run: r.id})},
      el('div', {class: 'row'}, el('span', {}, `${r.case} · ${time(r.started)}`), badge(r.state)))) : [el('p', {class: 'quiet'}, state.runs.length ? interop ? '最近没有互通结果' : '最近没有这一页的结果' : '还没有运行过')]));
  const m = state.machine;
  $('machine').textContent = ONLINE ? `测试在 GitHub 的电脑上运行 · 版本组合 ${state.combo.name}` : `可用内存 ${(m.memory_mb / 1000).toFixed(1)} GB · CPU 已用 ${m.used.toFixed(1)} / ${m.cpus} 核 · 版本组合 ${state.combo.name}`;
  const message = error || state.message;
  $('message').hidden = !message;
  $('message').textContent = message;
}

const allOurs = system => system.core === 'ours' && ['ours', 'simulated'].includes(system.ue) && system.ran === 'ours';
const simulated = system => kinds().some(c => fits(c, system));  // there are cases for all four choices
const usable = system => allOurs(system) || simulated({...system, simulator: ''});

function noSimulator(value, {core, ue, ran}) {  // why this RF simulator can not be chosen with these systems
  if (allOurs({core, ue, ran})) return '这不是互通，用例在“NRForge 系统测试用例”页面';
  if (ue === 'simulated' || ue === 'ueransim' || ran === 'ueransim') return '没有射频信号：模拟 PHY 和 UERANSIM 都不生成波形';
  if (core && core !== 'ours' && value === 'nrforge') return '接第三方 5GC 时不测：核心网不影响空口';
  if (value === 'oai' && ran === 'ocudu') return 'OCUDU 用 ZeroMQ 收发信号，不经过 OAI rfsimulator';
  if (value === 'oai' && ran === 'ours' && ue === 'ours') return '它在 OAI 的程序里，这里的基站和终端都不是 OAI';
  if (value === 'nrforge' && ue === 'oai' && ran === 'oai') return '基站和终端都是 OAI 时，用 OAI 自己的';
  if (value === 'oai' && ue === 'oai' && ran === 'oai') return '核心网不影响空口，5GC 选 Open5GS 或 free5GC 时有这些用例';
  if (value === 'nrforge' && ue === 'oai' && ran === 'ocudu') return '这两家用 ZeroMQ 直接相连，中间还没有转接程序';
  return '这种组合还没有用例';
}
const rans = system => ['ours', ...Object.keys(state.products)].filter(ran => usable({...system, ran}));

function choice(part, value) {  // all four choices after this one, and whether the RAN follows from it
  if (part === 'simulator') return [{...wantedSystem, simulator: value}, follows];
  const [next, only] = systems(part, value);
  return [next.simulator && !simulated(next) ? {...next, simulator: ''} : next, only];
}

function systems(part, value) {
  const next = {...wantedSystem, [part]: value};
  if (part === 'ran') return [next, false];
  if (follows || (next.ran && !usable(next))) next.ran = '';
  const left = rans(next);
  if (next.ue && !next.ran && left.length === 1) return [{...next, ran: left[0]}, true];
  return [next, false];
}

function showSystems() {
  const cases = external(), order = ['simulated', 'ours', ...Object.keys(state.products)];
  if (!$('systems').children.length) {
    $('systems').append(...Object.entries(CHOICES).map(([part, name]) => el('fieldset', {}, el('legend', {}, name),
      ...['', ...(part === 'simulator' ? Object.keys(SIMULATORS) : order.filter(name => cases.some(c => systemOf(c)[part] === name)))].map(value => el('label', {},
        el('input', {type: 'radio', name: part, value}), !value ? '全部' : part === 'simulator' ? SIMULATORS[value] : maker(part, value), el('span', {class: 'quiet'}))))));
    if (!Object.hasOwn(SIMULATORS, wantedSystem.simulator)) wantedSystem.simulator = '';
    for (const part of Object.keys(PARTS)) if (!cases.some(c => systemOf(c)[part] === wantedSystem[part])) wantedSystem[part] = '';  // no such system
    const [next, only] = choice('ue', wantedSystem.ue);  // the address of the page may have a combination that does not exist
    Object.assign(wantedSystem, next);
    follows = only;
  }
  const able = cases.filter(c => !c.unable), {ue} = wantedSystem, left = rans(wantedSystem);
  for (const input of $('systems').querySelectorAll('input')) {  // how many cases this choice gives
    const {name, value} = input, [next] = choice(name, value), count = able.filter(c => fits(c, next)).length;
    input.checked = wantedSystem[name] === value;
    input.disabled = name === 'ran' && !input.checked && (value ? !left.includes(value) : ue !== '' && left.length < 2);
    input.parentElement.lastChild.textContent = input.disabled ? '' : count;
    if (name === 'simulator') input.disabled = value !== '' && !input.checked && !simulated({...wantedSystem, simulator: value});
    if (name === 'simulator' && input.disabled) input.parentElement.lastChild.textContent = '';
    input.parentElement.className = input.disabled || !count ? 'none' : '';
    input.parentElement.title = !input.disabled ? name === 'ue' ? MEANING[value] || '' : name === 'simulator' && value === 'none' ? '空口不加噪声和衰落，或者没有射频信号' : '' : name === 'simulator' ? noSimulator(value, wantedSystem) : !value ? '只有一种 RAN 可以选' : ue && !WORKS[ue].includes(value) ? '不能和所选的 UE 一起用' : '这种组合还没有用例';
  }
}

function pickSystem(system, only = false) {
  Object.assign(wantedSystem, system);
  if (wantedSystem.simulator && !simulated(wantedSystem)) wantedSystem.simulator = '';
  follows = only;
  const query = new URLSearchParams(Object.entries(wantedSystem).filter(([, value]) => value)).toString();
  history.replaceState(null, '', (query ? `?${query}` : location.pathname) + location.hash);
  redraw();
}

function combinations(cases) {
  const found = new Map();
  for (const c of cases) {
    const name = systemText(systemOf(c));
    found.set(name, [...(found.get(name) || []), c]);
  }
  return [...found];
}

function noCombination() {
  if (allOurs(wantedSystem)) {
    return [el('p', {}, `三个都选 NRForge 就不是互通：这 ${state.cases.length - external().length} 个用例在`, el('a', {href: '/nrforge-online/tests.html'}, 'NRForge 系统测试用例'), '页面。')];
  }
  const near = external().filter(c => Object.keys(PARTS).filter(part => wantedSystem[part] && systemOf(c)[part] !== wantedSystem[part]).length === 1);
  return [el('p', {}, '这种组合没有用例。改一项就有的组合：'),
    ...combinations(near.length ? near : external()).map(([name, cases]) => el('button', {class: 'item', onclick: () => pickSystem(systemOf(cases[0]))},
      el('div', {class: 'row'}, el('span', {}, name), el('span', {class: 'quiet'}, `${cases.filter(c => !c.unable).length} 个用例`))))];
}

const note = c => c.blocked[0] || (ONLINE ? '可以在网上运行' : '');

function whyNone(cases) {  // nothing in the list can be ticked: say so above it, with every reason
  const able = cases.filter(c => !c.unable), first = able[0];
  if (!first || able.some(c => !c.blocked.length)) return null;
  const reasons = [...new Set(able.flatMap(c => c.blocked.map(reason => reason.replaceAll(c.id, first.id))))];
  return el('div', {class: 'notice'}, el('strong', {}, ONLINE ? '下面的用例现在都不能在网上运行：' : '下面的用例现在都不能勾选：'), el('ul', {}, ...reasons.map(reason => el('li', {}, reason))));
}

function categoryView(category) {
  const text = $('text').value.trim().toLowerCase(), phy = $('phy').value, wanted = $('result').value, kind = $('category')?.value;
  let cases = state.cases.filter(c => here(c) && (category === 'all' || c.category === category) && (!interop || fits(c))
    && (!text || [c.id, ...[c.title, c.what, state.categories[c.category]].map(inEnglish)].join(' ').toLowerCase().includes(text))
    && (!kind || c.category === kind)
    && (!phy || (phy === 'real') === real(c))
    && (!wanted || (wanted === 'open' ? !c.blocked.length : wanted === 'none' ? !state.last[c.id] && !c.unable : (state.last[c.id] && (wanted === 'PASS') === (state.last[c.id].state === 'PASS')))));
  const row = c => el('div', {class: c.unable ? 'pick unable' : 'pick'}, ONLINE ? null : el('input', {type: 'checkbox', value: c.id, checked: picked.has(c.id), disabled: c.blocked.length > 0, 'aria-label': `选择 ${c.title}`,
    onchange: event => { picked[event.target.checked ? 'add' : 'delete'](c.id); showPicked(cases); }}),
  el('button', {class: 'item', onclick: () => choose({case: c.id, from: category})},
    el('div', {class: 'row'}, el('strong', {}, c.base && !byId(c.base).thirdparty.length ? byId(c.base).title : c.title), result(c) ? badge(result(c)) : el('span', {class: 'quiet'}, c.unable ? '不能运行' : ONLINE ? '没有结果' : '未运行')),
    el('div', {}, c.what), el('div', {class: 'quiet'}, `${c.id} · 约 ${duration(seconds(c))}${note(c) ? ` · ${note(c)}` : ''}`)));
  const byCategory = cases => Object.keys(state.categories).map(id => [id, cases.filter(c => c.category === id)]).filter(([, found]) => found.length);
  if (interop) {
    const many = wantedSystem.core ? [] : combinations(cases).filter(([, found]) => found.length > fewCases);
    cases = cases.filter(c => !many.some(([, found]) => found.includes(c)));
    const unable = cases.length - ables(cases);
    const inCategories = found => byCategory(found).flatMap(([id, some]) => [el('h3', {class: 'part'}, `${id === 'external' ? '专门的互通用例' : state.categories[id]}（${ables(some)}）`), ...some.map(row)]);
    return [...many.map(([name, found]) => el('button', {class: 'item', onclick: () => pickSystem(systemOf(found[0]))},
      el('div', {class: 'row'}, el('span', {}, name), el('span', {class: 'quiet'}, `${ables(found)} 个用例`)))),
      el('p', {class: 'quiet'}, `${many.length ? '其他组合：' : ''}${cases.length - unable} 个用例${unable ? `；另有 ${unable} 个不能运行，原因写在用例下面` : ''}`), whyNone(cases), cases.length || picked.size ? el('div', {class: 'actions', id: 'picked'}, ...pickedBar(cases)) : null,
      ...(external().some(c => fits(c)) ? combinations(cases).flatMap(([name, found]) => [el('h2', {}, `${name}（${ables(found)}）`), ...(found.some(c => c.base) ? inCategories(found) : found.map(row))]) : noCombination())];
  }
  return [el('h3', {}, category === 'all' ? '全部用例' : state.categories[category]), el('p', {class: 'quiet'}, `${ables(cases)} 个用例${ables(cases) < cases.length ? `；另有 ${cases.length - ables(cases)} 个不能运行，原因写在用例下面` : ''}`), whyNone(cases),
    cases.length || picked.size ? el('div', {class: 'actions', id: 'picked'}, ...pickedBar(cases)) : null,
    ...byCategory(cases).flatMap(([id, found]) => [category === 'all' ? el('h2', {}, `${state.categories[id]}（${ables(found)}）`) : null, ...found.map(row)])];
}

function pickedBar(listed) {
  if (ONLINE) return [];
  const cases = listed.filter(c => !c.blocked.length);
  const chosenCases = state.cases.filter(c => picked.has(c.id)), ticked = cases.filter(c => picked.has(c.id)).length;
  const all = el('input', {type: 'checkbox', id: 'all', checked: ticked > 0 && ticked === cases.length, disabled: !cases.length, onchange: event => {
    cases.forEach(c => picked[event.target.checked ? 'add' : 'delete'](c.id));
    document.querySelectorAll('.pick input').forEach(box => { box.checked = picked.has(box.value); });
    showPicked(cases);
  }});
  all.indeterminate = ticked > 0 && ticked < cases.length;
  return [el('label', {}, all, ` 全选这 ${cases.length} 个`),
    el('button', {class: 'button main', disabled: !picked.size, onclick: () => startAll(chosenCases.map(c => c.id))}, `运行所选（${picked.size}）`),
    picked.size ? el('button', {class: 'button', onclick: () => { picked.clear(); redraw(); }}, '清除选择') : null,
    picked.size ? el('span', {class: 'quiet'}, `约 ${duration(total(chosenCases))}${ticked < picked.size ? `，其中 ${picked.size - ticked} 个不在当前列表里` : ''}`) : null].filter(Boolean);
}

function showPicked(cases) {  // without drawing the list again, so the keyboard stays where it is
  const focus = document.activeElement?.id;
  $('picked').replaceChildren(...pickedBar(cases));
  if (focus === 'all') $('all').focus();
}

async function startAll(ids) {
  if (!confirm(`运行 ${ids.length} 个用例，一个接一个，约 ${duration(total(ids.map(byId)))}？`)) return;
  await post('/api/run', {cases: ids});
  if (error) return;
  picked.clear();
  choose({batch: true});
}

const failed = i => !['PASS', 'WAITING', 'RUNNING'].includes(i.state);

function batchView() {
  const items = state.batch, bad = items.filter(failed), of = (...states) => items.filter(i => states.includes(i.state));
  const row = i => el('button', {class: 'item', onclick: () => choose(i.run ? {run: i.run} : {case: i.case})},
    el('div', {class: 'row'}, el('span', {}, byId(i.case).title), badge(i.state)),
    el('div', {class: 'quiet'}, [i.case, i.seconds == null ? '' : `用了 ${duration(i.seconds)}`, i.reason].filter(Boolean).join(' · ')));
  const group = (name, found) => found.length ? [el('h2', {}, `${name}（${found.length}）`), ...found.map(row)] : [];
  const waiting = of('WAITING').length, done = items.length - waiting - of('RUNNING').length;
  return [el('h3', {}, '批量运行'),
    el('p', {}, `共 ${items.length} 个：${of('PASS').length} 个通过，${bad.length} 个没有通过，${items.length - done} 个还没跑完。`),
    el('progress', {max: items.length || 1, value: done, 'aria-label': '这一批的进度'}),
    el('div', {class: 'actions'}, ...(state.waiting.length ? queueButtons() : []),
      bad.length && !state.paused ? el('button', {class: 'button', onclick: () => startAll(bad.map(i => i.case))}, `重跑没有通过的（${bad.length}）`) : null),
    ...group('没有通过', bad), ...group('正在运行', of('RUNNING')), ...group('通过', of('PASS')), ...group('排队中', of('WAITING'))];
}

function caseView(c) {
  const waiting = state.waiting.includes(c.id), current = running();
  let last = state.runs.filter(r => r.case === c.id).slice(0, 5);
  if (!last.length && state.last[c.id]) last = [state.last[c.id]];  // older than the runs in the list
  return [el('p', {}, el('button', {class: 'link', onclick: () => choose({category: chosen.from || c.category})}, `← ${interop ? '互通用例' : chosen.from === 'all' ? '全部用例' : state.categories[c.category]}`)),
    el('h3', {}, c.title), c.thirdparty.length ? el('p', {class: 'quiet'}, systemText(systemOf(c))) : null, el('p', {}, c.what), el('h2', {}, '步骤'), el('ol', {}, ...c.steps.map(s => el('li', {}, s))),
    ...ONLINE ? [readyOnline(c), startOnline(c)] : [], ONLINE ? null : el('div', {class: 'actions'},
      waiting ? el('button', {class: 'button', onclick: () => post('/api/cancel', {case: c.id})}, '取消排队')
        : el('button', {class: 'button main', disabled: current?.case === c.id || c.blocked.length > 0, onclick: () => start(c.id)}, current ? '加入排队' : '开始测试'),
      current ? el('button', {class: 'button', onclick: () => choose({run: current.id})}, `看正在运行的 ${current.case}`) : null),
    ...c.blocked.map(reason => el('p', {}, `${c.unable ? '不能运行' : '不能在页面里运行'}：${reason}`)),
    c.known ? el('p', {}, `已知的结果：${c.known}`) : null,
    ONLINE ? null : el('p', {class: 'quiet'}, `${state.last[c.id]?.passed ? '上次用了' : '还没有通过，估计要'} ${duration(seconds(c))}。使用私有的核心网，不影响已经启动的 5GC。`),
    el('p', {}, el('a', {href: `/nrforge-online/docs/case-${c.base || c.id}.html`}, '用例说明')),
    ...(last.length ? [el('h2', {}, '最近的结果'), ...last.map(r => el('button', {class: 'item', onclick: () => choose({run: r.id})},
      el('div', {class: 'row'}, el('span', {}, [time(r.started), duration(r.seconds)].filter(Boolean).join(' · ')), badge(r.state))))] : [])];
}

const megabytes = size => size < 1e5 ? '< 0.1 MB' : `${(size / 1e6).toFixed(size < 1e7 ? 1 : 0)} MB`;

function readyOnline(c) {  // a result that is there already, with its capture: nobody has to run the case to see it
  if (!c.ready) return null;
  return el('div', {class: 'ready'}, el('div', {class: 'row'}, el('h2', {}, '现成的结果'), badge(c.ready.state)),
    el('p', {class: 'quiet'}, '不用运行，也不用登录。压缩包里是这次运行的全部抓包，用 Wireshark 打开。'),
    el('div', {class: 'actions'}, el('a', {class: 'button main', href: ONLINE.capture(c)}, `下载 pcap（${megabytes(c.ready.size)}）`),
      el('button', {class: 'button', onclick: () => choose({run: `ready-${c.id}`, from: chosen.from})}, '看检查结果')));
}

function startOnline(c) {  // GitHub shows a request that is filled in; the visitor sends it with the own account
  if (c.blocked.length) return null;
  return el('div', {}, c.ready ? el('h2', {}, '自己运行一次') : null, el('div', {class: 'actions'}, el('a', {class: c.ready ? 'button' : 'button main', href: ONLINE.request(c), target: '_blank', rel: 'noopener'}, '开始测试')),
    el('p', {}, '会打开 GitHub 上一个填好的申请：登录后按“Create”就开始运行。'),
    el('p', {class: 'quiet'}, `约 ${duration(ONLINE.wait(c, seconds(c)))}后在这里看到结果。申请和结果都是公开的；每人同时只能运行一个，24 小时内最多 ${ONLINE.limit} 个。`));
}

async function start(id) {
  const before = running()?.id;
  await post('/api/run', {case: id});
  if (error || before) return;
  for (let i = 0; i < 20; i++) {  // the run directory appears a moment later
    await new Promise(done => setTimeout(done, 300));
    await refresh();
    const run = running();
    if (run && run.case === id) return choose({run: run.id});
  }
}

function runView(r) {
  const c = state.cases.find(x => x.id === r.case), live = r.state === 'RUNNING';
  const wrong = r.checks?.filter(x => x.status === 'FAIL') || [], passed = r.checks?.filter(x => x.status === 'PASS').length || 0;
  return [c ? el('p', {}, el('button', {class: 'link', onclick: () => choose({case: c.id, from: chosen.from})}, '← 返回用例')) : null, el('div', {class: 'row'}, el('h3', {}, r.title), badge(r.state)),
    el('p', {class: 'quiet'}, `${time(r.started)} · 已用 ${duration(r.seconds)}${r.combo.name ? ` · NRForge ${r.combo.name}` : ''} · RAN ${r.combo.ran} · PHY ${r.combo.phy} · 5GC ${r.combo.fivegc}${(r.thirdparty || []).map(p => ` · ${p}`).join('')}`),
    live && c ? el('progress', {max: 100, value: Math.min(97, 100 * r.seconds / seconds(c)), 'aria-label': '进度，按预计时间'}) : null,
    ONLINE ? el('div', {class: 'actions'}, r.capture ? el('a', {class: 'button main', href: r.capture, target: '_blank', rel: 'noopener'}, '下载 pcap') : null,
      live ? null : el('a', {class: 'button', href: ONLINE.wireshark(ENGLISH)}, 'Wireshark 配置'), r.link ? el('a', {class: 'button', href: r.link, target: '_blank', rel: 'noopener'}, '在 GitHub 上看') : null,
      live || !c ? null : el('button', {class: 'button', onclick: () => choose({case: r.case})}, '再跑一次')) : el('div', {class: 'actions'},
      live ? el('button', {class: 'button', onclick: () => post('/api/stop', {})}, '停止') : null,
      ...(r.pcap || []).map((p, i) => el('a', {class: 'button main', href: `/files/${r.id}/pcap/${i}`}, '下载 pcap')),
      r.ciphered ? el('a', {class: 'button', href: `/files/${r.id}/clear.pcap`}, '下载解密后的 pcap') : null,
      r.phy ? el('a', {class: 'button', href: `/phy.html?run=${encodeURIComponent(r.id)}`}, '物理层') : null,
      live ? null : el('a', {class: 'button', href: `/files/${r.id}/logs${ENGLISH ? '-en' : ''}.zip`}, '下载全部日志'),
      live ? null : el('a', {class: 'button', href: `/files/wireshark${ENGLISH ? '-en' : ''}.zip`}, 'Wireshark 配置'),
      live || !c ? null : el('button', {class: 'button', onclick: () => choose({case: r.case})}, '再跑一次')),
    ONLINE && r.capture && r.link ? el('p', {class: 'quiet'}, '下载 pcap 要先登录 GitHub；pcap 在运行后保存 30 天。') : null,
    ...(r.notes || []).map(n => el('p', {}, `说明：${n}`)),
    ...(r.problems?.length ? [el('h2', {}, '原因'), el('ul', {}, ...r.problems.map(p => el('li', {}, p)))] : []),
    r.checks?.length ? el('h2', {}, `检查：${passed} 项通过${wrong.length ? `，${wrong.length} 项失败` : ''}`) : null,
    r.checks?.length ? el('ul', {class: 'checks'}, ...[...wrong, ...r.checks.filter(x => x.status !== 'FAIL')].map(x => el('li', {}, badge(x.status), el('span', {}, x.text)))) : null,
    ...ONLINE ? [] : [el('h2', {}, '日志'), el('pre', {id: 'log', tabindex: 0}, log.text || '等待日志…')]];
}

async function readLog(id) {
  if (log.run !== id) log = {run: id, name: null, next: null, text: ''};
  for (let i = 0; i < 5; i++) {
    const part = await get(`/api/runs/${id}/log?${new URLSearchParams({...(log.next == null ? {} : {from: log.next}), ...(ENGLISH ? {english: 1} : {})})}`);
    if (log.name != null && part.name !== log.name) { log = {run: id, name: null, next: null, text: ''}; continue; }
    log = {run: id, name: part.name, next: part.next, text: (log.text + part.text).slice(-300000)};
    if (part.text.length < 1000) return;
  }
}

function put(key, view) {
  if (key === shown) return;
  const old = $('log'), checks = document.querySelector('.checks')?.scrollTop, end = !old || old.scrollHeight - old.scrollTop - old.clientHeight < 40, top = old?.scrollTop;
  $('view').replaceChildren(...view().filter(Boolean));
  if ($('log')) $('log').scrollTop = end ? $('log').scrollHeight : top;
  if (checks) document.querySelector('.checks') && (document.querySelector('.checks').scrollTop = checks);
  shown = key;
}

function showList() {
  if (interop) showSystems();
  put(JSON.stringify([chosen, wantedSystem, state.last, state.waiting, state.cases.map(c => c.blocked.length), $('text').value, $('phy').value, $('result').value, $('category')?.value]), () => categoryView(chosen.category));
}

function redraw() {  // at once, with what is known; the server is asked every 1.5 s anyway
  shown = '';
  if (state && chosen?.category) showList(); else refresh();
}

let again = false;  // something was chosen while the server was asked
async function refresh() {
  if (busy) { again = true; return; }
  busy = true;
  try {
    state = await get('/api/state');
    const own = Object.fromEntries(state.cases.filter(c => !c.base).map(c => [c.id, c]));
    state.cases = state.cases.map(c => c.base ? {...own[c.base], parts: undefined, ...c} : c);  // ours with another core
    if ($('category')?.options.length === 1) $('category').append(...Object.entries(state.categories).map(([id, name]) => el('option', {value: id}, id === 'external' ? '专门的互通用例' : name)));
    chosen ||= addressed();
    if (chosen?.case && !byId(chosen.case) || chosen?.category && chosen.category !== 'all' && !state.categories[chosen.category]) chosen = null;  // an old or a wrong address
    chosen ||= interop || ONLINE ? {category: 'all'} : running() ? {run: running().id} : {category: 'all'};
    $('filters').hidden = !chosen.category;
    if (interop) $('systems').hidden = !chosen.category;
    lists();
    if (chosen.category) showList();
    else if (chosen.batch) put(JSON.stringify([state.batch, state.waiting, state.paused]), batchView);
    else if (chosen.run) {
      const id = chosen.run, r = await get(`/api/runs/${id}`);
      if (!ONLINE) await readLog(id);
      if (chosen.run === id) put(JSON.stringify([r, log.next]), () => runView(r));
    } else {
      const c = state.cases.find(x => x.id === chosen.case);
      put(JSON.stringify([c, state.waiting, state.runs, state.last[c.id]]), () => caseView(c));
    }
  } catch (problem) {
    $('message').hidden = false;
    $('message').textContent = problem instanceof TypeError ? ONLINE ? '网页的数据没有读到，请刷新再试' : '连不上 NRForge-Lab 服务，请在终端运行 ./lab web' : problem.message;
  } finally { busy = false; }
  if (again) { again = false; await refresh(); }
}
$('filters').addEventListener('input', redraw);
if (ONLINE) $('result').querySelector('[value=none]').textContent = '没有结果';  // it was run, but not here
if (ONLINE) $('result').append(el('option', {value: 'open'}, '可以在网上运行'));
$('systems')?.addEventListener('change', event => pickSystem(...choice(event.target.name, event.target.value)));
$('filters').addEventListener('submit', event => event.preventDefault());
refresh();
setInterval(() => busy || refresh(), 1500);
