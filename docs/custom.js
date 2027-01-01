'use strict';
// A system with a preset: the visitor chooses it and the operations, GitHub runs them. Text goes in with textContent only.
const $ = id => document.getElementById(id);
const MOST = 16;  // operations, as in tools/systems.py
let state = null, picked = null, codes = [], open = location.hash.slice(1), detail = null;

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
async function get(path) {
  const reply = await fetch(path), data = await reply.json();
  if (!reply.ok) throw new Error(data.error);
  return data;
}

const LABELS = {access: '接入', 'ping-ul': 'Ping 上行', 'ping-dl': 'Ping 下行', 'session-2': '建立会话 2', 'ping-ul-2': 'Ping 上行（会话 2）', 'ping-dl-2': 'Ping 下行（会话 2）',
  'handover-1': '切换到小区 1', 'handover-2': '切换到小区 2', 'handover-3': '切换到小区 3', idle: '等待进入空闲', page: '寻呼', reconnect: '重新接入'};
const STATES = {RUNNING: '运行中', PASS: '成功', FAIL: '失败', 'NOT RUN': '没有运行'};
const CORES = {nrforge: 'NRForge-5GC', open5gs: 'Open5GS', free5gc: 'free5GC'};
const system = one => `${one.pair} ${one.real}`;
function systemName(one) {
  const [gnb, ue] = one.pair.split('+'), names = {nrforge: ['NRForge-RAN', 'NRForge-UE'], oai: ['OAI-gNB', 'OAI-UE'], ocudu: ['OCUDU'], ueransim: ['UERANSIM', 'UERANSIM']};
  return `${names[gnb][0]} + ${names[ue][1]}${ue !== 'nrforge' ? '' : one.real ? ' (PHY)' : ' (sim)'}`;
}

// The operations that make sense next: the same rules as allowed() in tools/systems.py, which has the last word.
function allowed(done, able) {
  if (!done.length) return ['access'];
  if (done.length >= MOST) return [];
  const since = done.slice(done.lastIndexOf('reconnect') + 1), last = done.at(-1);
  const second = since.includes('session-2') || !able.includes('session-2'), cell = done.findLast(code => code.startsWith('handover-')) || 'handover-1';
  return able.filter(code => code !== 'access' && code !== cell && (code !== 'page' || last === 'idle') && (code !== 'idle' || last !== 'idle')
    && !(code.startsWith('handover-') && last === 'idle') && (!code.endsWith('-2') || code === 'handover-2' || second !== (code === 'session-2')));
}

function pick(like) {  // the preset that differs least from this one
  const here = state.presets.filter(one => one.core === like.core);
  picked = [one => one.id === like.id && system(one) === like.system, one => one.id === like.id, one => system(one) === like.system, () => true].map(same => here.find(same)).find(Boolean) || state.presets[0];
  codes = [...picked.tried];
  draw();
}

function draw() {
  if (!picked) return $('presets').replaceChildren(el('p', {}, '现在没有可以在网上启动的系统。'));
  const unique = (list, key) => list.filter((one, i) => list.findIndex(other => key(other) === key(one)) === i);
  const here = state.presets.filter(one => one.core === picked.core), cells = here.filter(one => system(one) === system(picked));
  const select = (label, options, value, name) => el('label', {class: 'field'}, el('span', {}, label), el('select', {'data-preset': label, onchange: e => {
    const one = options[e.target.selectedIndex];
    pick({core: one.core, id: label === '5GC（核心网）' ? picked.id : one.id, system: label === '5GC（核心网）' ? system(picked) : system(one)});
    $('presets').querySelector(`[data-preset="${label}"]`).focus();
  }}, ...options.map(one => el('option', {selected: value(one) === value(picked)}, name(one)))));
  const change = (list, next) => { codes = list; draw(); ($('presets').querySelector(next) || $('presets').querySelector('.start-it')).focus(); };
  const next = allowed(codes, picked.able), minutes = Math.ceil((90 + 90 * picked.thirdparty.length + codes.length * (picked.real ? 20 : 5)) / 60);
  $('presets').replaceChildren(el('h3', {}, '系统'),
    el('div', {class: 'fields'}, select('5GC（核心网）', unique(state.presets, one => one.core), one => one.core, one => CORES[one.core]),
      select('RAN（基站）+ UE（终端）', unique(here, system), system, systemName), select('小区配置', cells, one => one.id, one => one.name)),
    el('p', {class: 'about'}, picked.note, ' ', el('span', {class: 'quiet'}, `${picked.ues} 个终端。`)),
    el('h4', {}, `操作：${codes.length} 个，最多 ${MOST} 个`),
    el('ol', {class: 'chosen'}, ...codes.map(code => el('li', {}, LABELS[code]))),
    el('div', {class: 'actions'}, el('button', {type: 'button', class: 'button', id: 'less', disabled: codes.length < 2, onclick: () => change(codes.slice(0, -1), '#less')}, '去掉最后一个'),
      el('button', {type: 'button', class: 'button', id: 'clear', disabled: codes.length < 2, onclick: () => change(['access'], '[data-code]:enabled')}, '只留接入'),
      el('button', {type: 'button', class: 'button', id: 'usual', onclick: () => change([...picked.tried], '#usual')}, '恢复默认操作')),
    el('h4', {}, '在后面加一个操作'),
    el('div', {class: 'actions'}, ...picked.able.filter(code => code !== 'access').map(code => el('button', {type: 'button', class: 'button', 'data-code': code, disabled: !next.includes(code), title: next.includes(code) || codes.length >= MOST ? '' : code === 'page' ? '请先加“等待进入空闲”' : '现在不能做这个操作',
      onclick: () => change([...codes, code], `[data-code="${code}"]:enabled`)}, LABELS[code]))),
    el('div', {class: 'actions'}, el('a', {class: 'button main start-it', href: ONLINE.system(`System ${picked.id} ${picked.core}: ${codes.join(' ')}`), target: '_blank', rel: 'noopener'}, '启动系统')),
    el('p', {}, '会打开 GitHub 上一个填好的申请：登录后按“Create”就开始运行。'),
    el('p', {class: 'quiet'}, `约 ${minutes} 分钟后在这里看到结果。申请和结果都是公开的；每人同时只能运行一个，24 小时内最多 ${ONLINE.limit} 个。`));
}

const badge = one => el('span', {class: `state ${one.state.replace(' ', '-')}`}, STATES[one.state]);
const title = one => `${CORES[one.preset.core]} · ${systemName(one.preset)} · ${one.preset.name}`;
const when = one => new Date(one.started * 1000).toLocaleString(LOCALE, {hour12: false, month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit'});
function show() {
  $('machine').textContent = `测试在 GitHub 的电脑上运行 · 版本组合 ${state.combo.name}`;
  $('message').hidden = !state.message;
  $('message').textContent = state.message;
  $('runs').replaceChildren(el('h3', {}, '最近的系统'), state.runs.length ? el('ul', {class: 'checks'}, ...state.runs.map(one => el('li', {}, badge(one), el('span', {}, el('a', {href: `#${one.id}`}, title(one)), el('span', {class: 'quiet'}, ` ${when(one)}`))))) : el('p', {class: 'quiet'}, '还没有人启动过系统。'));
  $('result').hidden = !detail;
  if (!detail) return;
  const steps = detail.checks.filter(c => c.status !== 'INFO');
  $('result').replaceChildren(...[el('div', {class: 'row'}, el('h3', {}, title(detail)), badge(detail)),
    el('p', {class: 'quiet'}, `${when(detail)} · RAN ${detail.combo.ran} · PHY ${detail.combo.phy} · 5GC ${detail.combo.fivegc}${(detail.thirdparty || []).map(p => ` · ${p}`).join('')}`),
    detail.state === 'RUNNING' ? el('p', {}, '正在运行，结束后这里显示每一步的结果。') : null,
    el('div', {class: 'actions'}, detail.capture ? el('a', {class: 'button main', href: detail.capture, target: '_blank', rel: 'noopener'}, '下载 pcap') : null,
      detail.capture ? el('a', {class: 'button', href: ONLINE.wireshark(ENGLISH)}, 'Wireshark 配置') : null, el('a', {class: 'button', href: detail.link, target: '_blank', rel: 'noopener'}, '在 GitHub 上看')),
    detail.capture ? el('p', {class: 'quiet'}, '下载 pcap 要先登录 GitHub；pcap 在运行后保存 30 天。') : null,
    el('h4', {}, steps.length ? '操作和结果' : '操作'),
    steps.length ? el('ul', {class: 'checks'}, ...steps.map(c => el('li', {}, el('span', {class: `state ${c.status}`}, STATES[c.status]), el('span', {}, c.text)))) : el('ol', {class: 'chosen'}, ...detail.codes.map(code => el('li', {}, LABELS[code] || code)))].filter(Boolean));
}

async function refresh() {
  try {
    const now = await get('/api/systems'), first = !state;
    state = now;
    if (first) pick({core: 'nrforge', id: 'SIM-FDD-20M'});
    detail = open ? await get(`/api/runs/${open}`) : null;
    if (detail && !detail.preset) detail = null;
  } catch (problem) {
    detail = null;
    if (state) state.message = problem instanceof TypeError ? '网页的数据没有读到，请刷新再试' : problem.message;
    else { $('message').hidden = false; $('message').textContent = '网页的数据没有读到，请刷新再试'; return; }
  }
  show();
}
addEventListener('hashchange', async () => { open = location.hash.slice(1); await refresh(); if (detail) $('result').scrollIntoView({block: 'start'}); });
refresh();
setInterval(() => { if (!document.hidden) refresh(); }, 20000);
