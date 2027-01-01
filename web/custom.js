'use strict';
// A system with a preset: the visitor chooses it and the operations, GitHub runs them. Text goes in with textContent only.
const $ = id => document.getElementById(id);
const MOST = 16;  // operations, as in tools/systems.py
let state = null, radio = null, picked = null, form = null, codes = [], open = location.hash.slice(1), detail = null;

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

// The operations of the preset with these changes, as able() in tools/systems.py.
const SECOND = {one: [], du: [2, 1], xn: [3, 1], ng: [3, 1], three: [2, 1, 3]};  // the cells to which UE 1 goes
function ableOf(one, {core, ran}) {
  const second = [...(one.pair.endsWith('+oai') ? [] : ['session-2']), 'ping-ul-2', 'ping-dl-2'], found = one.able.filter(code => !second.includes(code));
  if (core.dnn2) found.splice(3, 0, ...second);
  if (!ran) return found;
  const here = found.filter(code => !code.startsWith('handover-'));
  here.splice(here.indexOf('idle'), 0, ...SECOND[ran.cells].map(n => `handover-${n}`));
  return here;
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
  form = structuredClone(picked.form);
  codes = [...picked.tried];
  drawPresets();
  drawFields();
  drawOperations();
}

function drawPresets() {
  if (!picked) return $('presets').replaceChildren(el('p', {}, '现在没有可以在网上启动的系统。'));
  const unique = (list, key) => list.filter((one, i) => list.findIndex(other => key(other) === key(one)) === i);
  const here = state.presets.filter(one => one.core === picked.core), cells = here.filter(one => system(one) === system(picked));
  const select = (label, options, value, name) => el('label', {class: 'field'}, el('span', {}, label), el('select', {'data-preset': label, onchange: e => {
    const one = options[e.target.selectedIndex];
    pick({core: one.core, id: label === '5GC（核心网）' ? picked.id : one.id, system: label === '5GC（核心网）' ? system(picked) : system(one)});
    $('presets').querySelector(`[data-preset="${label}"]`).focus();
  }}, ...options.map(one => el('option', {selected: value(one) === value(picked)}, name(one)))));
  $('presets').replaceChildren(el('h3', {}, '系统'),
    el('div', {class: 'fields'}, select('5GC（核心网）', unique(state.presets, one => one.core), one => one.core, one => CORES[one.core]),
      select('RAN（基站）+ UE（终端）', unique(here, system), system, systemName), select('小区配置', cells, one => one.id, one => one.name)),
    el('p', {class: 'about'}, picked.note, ' ', el('span', {class: 'quiet'}, `${picked.form.ues.length} 个终端。`)),
    picked.ready ? el('div', {class: 'ready'}, el('h4', {}, '现成的结果'), el('p', {class: 'quiet'}, '按预设的配置和默认操作运行过一次。不用运行，也不用登录；压缩包里是全部抓包，用 Wireshark 打开。'),
      el('div', {class: 'actions'}, el('a', {class: 'button main', href: ONLINE.captureOf(picked)}, `下载 pcap（${(picked.ready.size / 1e6).toFixed(1)} MB）`), el('a', {class: 'button', href: ONLINE.result(picked)}, '看检查结果'))) : '');
}

// What differs from the preset goes into the text of the request. The names of the fields are also those of a request that is shown.
const POLICY = [['not_needed', '不要求'], ['preferred', '尽量'], ['required', '必须']];
const TDL = [['', '没有'], ['A', 'TDL-A（没有直射径）'], ['B', 'TDL-B（没有直射径）'], ['C', 'TDL-C（没有直射径）'], ['D', 'TDL-D（有直射径）'], ['E', 'TDL-E（有直射径）']];
const FIELDS = {
  phy: {layers: '天线（基站 × 终端）', ul_layers: '上行最多层数', snr_db: '信噪比（dB）', delay_us: '传播时延（µs）', tdl: '多径衰落', delay_spread_ns: '时延扩展（ns）', doppler_hz: '最大多普勒频移（Hz）', correlation: '天线相关性'},
  core: {mcc: 'MCC', mnc: 'MNC', tac: 'TAC', sst: '切片 SST', dnn: '数据网（DNN）', dnn2: '第二个数据网', ambr_dl: '下行会话速率上限（Mbit/s）', ambr_ul: '上行会话速率上限（Mbit/s）', up_integrity: '用户数据完整性保护', up_ciphering: '用户数据加密', inactive: '终端没有数据约 10 秒后'},
  ran: {band: '频段', bandwidth_mhz: '带宽', arfcn: '频点（NR-ARFCN）', tdd: 'TDD 图案', ssb_periodicity_ms: 'SSB 周期', ssb_index: 'SSB 序号', gscn: 'SSB 频率位置（GSCN）', prach_config_index: 'PRACH 配置序号', prach_root: 'PRACH 根序列',
    cells: '小区组成', pci: '小区 1 的 PCI', du2_pci: '小区 2 的 PCI', gnb2_pci: '小区 3 的 PCI', integrity_algorithms: '空口完整性算法', ciphering_algorithms: '空口加密算法', max_pdu_sessions: '每个终端的会话数上限',
    link_adaptation: '链路自适应', dl_256qam: '下行 256QAM', ul_256qam: '上行 256QAM', drb_rlc_um: '数据用 RLC UM（不重传）', rohc: '包头压缩 ROHC'},
  other: {cell: '小区', pci: '小区的 PCI', simulator: '射频模拟器', channel: '信道', integrity: '空口完整性算法', ciphering: '空口加密算法', up_integrity: '用户数据也做完整性保护'}};
const NAMED = {layers: [[1, '1 × 1'], [2, '2 × 2，下行最多 2 层'], [4, '4 × 4，下行最多 4 层']], ul_layers: [[1, '1 层'], [2, '2 层']], tdl: TDL, correlation: [['none', '没有'], ['low', '低'], ['medium', '中'], ['medium-a', '中 A'], ['high', '高']],
  up_integrity: POLICY, up_ciphering: POLICY, inactive: [[true, '进入 RRC_INACTIVE'], [false, '进入 RRC_IDLE']],
  band: [[1, 'n1 · FDD · 15 kHz'], [3, 'n3 · FDD · 15 kHz'], [78, 'n78 · TDD · 30 kHz']], tdd: [['7d2u', '5 ms：7 个下行、1 个特殊、2 个上行'], ['4ul', '同上，特殊时隙有 4 个上行符号'], ['5+5', '两段图案，5 + 5 ms'], ['10+10', '两段图案，10 + 10 ms']],
  ssb_periodicity_ms: [5, 10, 20, 40, 80, 160].map(v => [v, `${v} ms`]), ssb_index: [0, 1, 2, 3, 4, 5, 6, 7].map(v => [v, String(v)]), max_pdu_sessions: [1, 2, 3, 4].map(v => [v, String(v)]),
  cells: [['one', '1 个小区'], ['du', '2 个小区：同一基站的两个 DU'], ['xn', '2 个小区：两个基站，用 Xn 切换'], ['ng', '2 个小区：两个基站，经核心网切换'], ['three', '3 个小区：两个 DU，加另一个基站（Xn）']],
  integrity_algorithms: [['', '不保护'], ['nia1', 'NIA1'], ['nia2', 'NIA2'], ['nia2,nia1', 'NIA2，其次 NIA1']], ciphering_algorithms: [['', '不加密'], ['nea1', 'NEA1'], ['nea2', 'NEA2'], ['nea2,nea1', 'NEA2，其次 NEA1']],
  simulator: [['', '理想信道（不加噪声和衰落）'], ['nrforge', 'NRForge 射频模拟器'], ['oai', 'OAI rfsimulator']], integrity: [['nia1', 'NIA1'], ['nia2', 'NIA2']], ciphering: [['nea0', '不加密'], ['nea1', 'NEA1'], ['nea2', 'NEA2']]};
const TICKS = ['link_adaptation', 'dl_256qam', 'ul_256qam', 'drb_rlc_um', 'rohc'];
const RANGES = {tac: [1, 16777215], sst: [1, 255], ambr_dl: [1, 10000], ambr_ul: [1, 10000], snr_db: [0, 50], delay_us: [0, 5], delay_spread_ns: [1, 1000], doppler_hz: [0, 300], prach_root: [0, 837], pci: [0, 1007], du2_pci: [0, 1007], gnb2_pci: [0, 1007]};
const HINTS = {mcc: '3 位数字', mnc: '2 或 3 位数字', tac: '1 到 16777215', sst: '1 是 eMBB', dnn2: '留空就没有', snr_db: '约值；33 很好，低于 10 可能接入不了', delay_us: '单程；1 µs 约 300 米', doppler_hz: '越大变化越快', ssb_index: '一个小区只发一个 SSB', du2_pci: '同一基站的另一个 DU', gnb2_pci: '另一个基站'};
const carrier = ran => radio?.carriers[`${ran.band} ${ran.bandwidth_mhz} ${ran.band === 78 && NAMED.tdd.some(([v]) => v === ran.tdd) ? ran.tdd : '7d2u'}`];
const mostOf = (one, {phy, ran}) => phy && ran.cells !== 'one' ? 1 : one.most;

function changes() {
  const found = {};
  for (const part of ['core', 'phy', 'ran', 'other']) {
    const other = Object.entries(form[part] || {}).filter(([key, value]) => value !== picked.form[part][key]);
    if (other.length) found[part] = Object.fromEntries(other);
  }
  if (JSON.stringify(form.ues) !== JSON.stringify(picked.form.ues)) found.ues = form.ues;
  return found;
}

// What can not start: the form of each value, and the rules of the Lab between them. The Lab checks everything again before the start.
function problems(one, form) {
  const {core, phy, ues, ran, other} = form, fixed = one.form.fixed, found = [], name = /^[A-Za-z0-9]([A-Za-z0-9-]{0,30}[A-Za-z0-9])?$/;
  if (!/^[0-9]{3}$/.test(core.mcc)) found.push('MCC 要 3 位数字');
  if (!/^[0-9]{2,3}$/.test(core.mnc)) found.push('MNC 要 2 或 3 位数字');
  for (const [key, [low, high]] of Object.entries(RANGES)) {
    const part = ['core', 'phy', 'ran', 'other'].find(name => form[name] && Object.hasOwn(form[name], key)), value = form[part]?.[key];
    if (part && !(Number.isInteger(value) && value >= low && value <= high)) found.push(`${FIELDS[part][key]} 要在 ${low} 到 ${high} 之间`);
  }
  if (core.tac === 0xFFFFFE) found.push('TAC 不能是 16777214');
  if (!name.test(core.dnn) || core.dnn2 && !name.test(core.dnn2)) found.push('数据网名称只能用字母、数字和连字符，最多 32 个字符');
  if (core.dnn === core.dnn2) found.push('两个数据网的名称相同');
  if (!ues.every(ue => /^[0-9]+$/.test(ue.msin) && (core.mcc + core.mnc + ue.msin).length === 15)) found.push(`IMSI 一共要 15 位：MNC 是 ${core.mnc.length} 位时，后半段要 ${12 - core.mnc.length} 位`);
  if (new Set(ues.map(ue => ue.msin)).size < ues.length) found.push('两个终端的 IMSI 相同');
  if (ues.length > mostOf(one, form)) found.push(`这个系统最多 ${mostOf(one, form)} 个终端`);
  if (!fixed.protection && [core.up_integrity, core.up_ciphering].includes('required') && !ran.integrity_algorithms) found.push('核心网要求保护用户数据时，基站要选空口完整性算法');
  else if (!fixed.protection && core.up_ciphering === 'required' && !ran.ciphering_algorithms) found.push('核心网要求加密用户数据时，基站要选空口加密算法');
  if (phy?.layers > 1 && ues.length > 1) found.push('MIMO 只能有 1 个终端');
  if (phy?.ul_layers > 1 && phy.layers === 1) found.push('上行 2 层要先选 2×2 或 4×4 天线');
  if (phy?.layers > 1 && !ran.link_adaptation) found.push('MIMO 要打开链路自适应');
  if (phy && ran.cells === 'three') found.push('真实 PHY 最多 2 个小区');
  if (ran?.ciphering_algorithms && !ran.integrity_algorithms) found.push('空口加密要先选完整性算法');
  if (ran && (ran.band !== 78 ? ran.ssb_index > 3 : ran.ssb_index > 6 && ran.tdd !== '10+10')) found.push('这个频段和 TDD 图案不能用这个 SSB 序号');
  if (ran && radio && !radio.bandwidths[ran.band].includes(ran.bandwidth_mhz)) found.push('这个频段不能用这个带宽');
  const range = ran && ran.arfcn !== null && carrier(ran)?.arfcn;
  if (range && !(Number.isInteger(ran.arfcn) && ran.arfcn >= range[0] && ran.arfcn <= range[1] && (ran.arfcn - range[0]) % range[2] === 0)) found.push(`频点要在 ${range[0]} 到 ${range[1]} 之间，步长 ${range[2]}`);
  if (ran && ran.cells !== 'one') {
    const ids = [ran.pci, ...(['du', 'three'].includes(ran.cells) ? [ran.du2_pci] : []), ...(['xn', 'ng', 'three'].includes(ran.cells) ? [ran.gnb2_pci] : [])];
    if (new Set(ids).size < ids.length) found.push('两个小区的 PCI 相同');
  }
  if (other?.simulator && other.cell) found.push('加信道时只能用默认的小区');
  return found;
}

// The choices of a field, [value, name, whether it can not be chosen now]. Some depend on others and on what the Lab has calculated.
function options(part, key) {
  const {phy, ran, other} = form, offered = state.pairs[picked.pair], at = ran && carrier(ran), auto = value => [null, at ? `自动（${value}）` : '自动'];
  const found = {ul_layers: () => NAMED.ul_layers.map(([v, name]) => [v, name, v > 1 && phy.layers === 1]),
    cells: () => NAMED.cells.map(([v, name]) => [v, name, v === 'three' && !!phy]),
    bandwidth_mhz: () => (radio?.bandwidths[ran.band] || [ran.bandwidth_mhz]).map(v => [v, `${v} MHz`]),
    ssb_index: () => NAMED.ssb_index.slice(0, ran.band === 78 ? 8 : 4),
    gscn: () => [auto(at?.auto.gscn), ...(ran.arfcn === null && at?.gscn || []).map(v => [v, String(v)])],
    prach_config_index: () => [auto(at?.auto.prach_config_index), ...(ran.tdd !== 'custom' && at?.prach || []).map(([v, format]) => [v, `${v} · 格式 ${format}`])],
    ciphering_algorithms: () => NAMED.ciphering_algorithms.map(([v, name]) => [v, name, v && !ran.integrity_algorithms]),
    cell: () => offered.cells.map(([v, name]) => [v, name, v && other.simulator]), simulator: () => NAMED.simulator.filter(([v]) => !v || offered.channels[v]), channel: () => offered.channels[other.simulator]}[key]?.() || NAMED[key];
  const now = form[part][key];
  return !found || found.some(([v]) => v === now) ? found : [...found, [now, key === 'tdd' ? '预设的图案' : String(now), true]];
}
function follow(part, key) {  // what the change of one field means for others
  const {phy, ran, other} = form;
  if (key === 'layers' && phy.layers === 1) phy.ul_layers = 1;
  if (key === 'band') Object.assign(ran, {bandwidth_mhz: ran.band === 78 ? 40 : 20, arfcn: null, gscn: null, prach_config_index: null, ssb_index: 0});
  if (key === 'bandwidth_mhz') Object.assign(ran, {arfcn: null, gscn: null, prach_config_index: null});
  if (key === 'tdd') ran.prach_config_index = null;
  if (key === 'arfcn' && ran.arfcn !== null) ran.gscn = null;
  if (key === 'integrity_algorithms' && !ran.integrity_algorithms) ran.ciphering_algorithms = '';
  if (key === 'simulator') { other.channel = other.simulator ? state.pairs[picked.pair].channels[other.simulator][0][0] : ''; if (other.simulator) other.cell = ''; }
}

function drawFields() {
  $('changes').hidden = !picked;
  if (!picked) return;
  const {core, phy, ues, ran, other} = form, fixed = picked.form.fixed, again = (redraw, key) => { if (redraw) { drawFields(); $('fields').querySelector(`[data-key="${key}"]`)?.focus(); } drawOperations(); };
  const input = (part, key) => {
    const off = part === 'core' && fixed.network && ['mcc', 'mnc', 'tac', 'sst', 'dnn2'].includes(key), values = form[part], list = options(part, key), at = key === 'arfcn' && carrier(ran);
    const field = list ? el('select', {'data-key': key, disabled: off, onchange: e => { values[key] = list[e.target.selectedIndex][0]; follow(part, key); again(true, key); }}, ...list.map(([value, text, not]) => el('option', {selected: value === values[key], disabled: !!not}, text)))
      : RANGES[key] || key === 'arfcn' ? el('input', {'data-key': key, type: 'number', step: 1, min: (RANGES[key] || at?.arfcn)?.[0], max: (RANGES[key] || at?.arfcn)?.[1], placeholder: at ? `自动（${at.auto.arfcn}）` : null, disabled: off, oninput: e => { values[key] = e.target.value === '' ? null : Number(e.target.value); follow(part, key); again(); }, onchange: () => key === 'arfcn' && again(true, '')})
      : el('input', {'data-key': key, maxlength: key.startsWith('m') ? 3 : 32, disabled: off, oninput: e => { values[key] = e.target.value.trim(); again(); }, onchange: () => key.startsWith('m') && again(true, '')});
    if (!list) field.value = values[key] ?? '';
    const hint = off ? '这个组合不能改' : at ? `${at.arfcn[0]} 到 ${at.arfcn[1]}，步长 ${at.arfcn[2]}` : key === 'gscn' && ran.arfcn !== null ? '自己填了频点时自动选' : key === 'pci' && part === 'ran' ? '' : HINTS[key];
    return el('label', {class: 'field'}, el('span', {}, FIELDS[part][key]), field, hint ? el('span', {class: 'quiet'}, hint) : null);
  };
  const inputs = (part, keys) => el('div', {class: 'fields'}, ...keys.filter(Boolean).map(key => input(part, key)));
  const tick = (part, key) => el('label', {class: 'inline'}, el('input', {type: 'checkbox', 'data-key': key, checked: form[part][key], onchange: e => { form[part][key] = e.target.checked; again(); }}), ` ${FIELDS[part][key]}`);
  const room = Math.max(0, 15 - core.mcc.length - core.mnc.length), next = () => { const used = new Set(ues.map(u => Number(u.msin))); let n = 1; while (used.has(n)) n++; return String(n).padStart(room, '0'); };
  const row = (u, i) => {
    const imsi = el('input', {maxlength: 10, inputmode: 'numeric', oninput: e => { u.msin = e.target.value.trim(); again(); }});
    imsi.value = u.msin;
    const wrong = el('input', {type: 'checkbox', checked: u.wrong_key, onchange: e => { u.wrong_key = e.target.checked; again(); }});
    return el('div', {class: 'one-ue'}, el('strong', {}, `UE${i + 1}`), el('label', {class: 'field'}, el('span', {}, `IMSI：${core.mcc}${core.mnc} 后面的 ${room} 位`), imsi), el('label', {class: 'inline'}, wrong, ' 终端里的密钥是错的'),
      el('button', {type: 'button', class: 'button', disabled: ues.length === 1, onclick: () => { ues.splice(i, 1); again(true, 'add'); }}, '删除'));
  };
  const waves = ran && !phy && state.presets.find(one => one.core === picked.core && one.form.phy && one.form.ran.band === ran.band && one.form.ran.cells === 'one') || ran && !phy && state.presets.find(one => one.core === picked.core && one.form.phy);
  const channel = phy ? [inputs('phy', ['layers', 'ul_layers', 'snr_db', 'delay_us', 'tdl', ...(phy.tdl ? ['delay_spread_ns', 'doppler_hz', phy.layers > 1 && 'correlation'] : [])])]
    : other && Object.keys(state.pairs[picked.pair].channels).length ? [inputs('other', ['simulator', other.simulator && 'channel'])]
    : ran ? [el('p', {class: 'quiet'}, '现在选的终端用模拟 PHY，没有波形，所以没有信道和天线。换成带物理层的 NRForge-UE (PHY) 就可以设置。'),
        waves ? el('div', {class: 'actions'}, el('button', {type: 'button', class: 'button', onclick: () => { pick({core: waves.core, id: waves.id, system: system(waves)}); $('fields').querySelector('[data-key="layers"]').focus(); }}, '换成 NRForge-UE (PHY)')) : null]
    : [el('p', {class: 'quiet'}, '这个组合不能设置信道和天线；天线数由“小区”决定。')];
  const station = ran ? [inputs('ran', ['band', 'bandwidth_mhz', 'arfcn', ran.band === 78 && 'tdd', 'ssb_periodicity_ms', 'ssb_index', 'gscn', 'prach_config_index', 'prach_root', 'cells', 'pci', ['du', 'three'].includes(ran.cells) && 'du2_pci', ['xn', 'ng', 'three'].includes(ran.cells) && 'gnb2_pci',
      'integrity_algorithms', 'ciphering_algorithms', 'max_pdu_sessions']), el('div', {class: 'ticks'}, ...TICKS.map(key => tick('ran', key)))]
    : other ? [inputs('other', ['cell', state.pairs[picked.pair].pci && 'pci', 'integrity', 'ciphering']), el('div', {class: 'ticks'}, tick('other', 'up_integrity'))] : [el('p', {class: 'quiet'}, 'UERANSIM 基站没有无线参数，网络参数和核心网一样。')];
  $('fields').replaceChildren(...[el('p', {class: 'quiet'}, '改过的配置没有实际跑过，可能失败。'),
    el('h4', {}, '信道和天线'), ...channel,
    el('h4', {}, '核心网参数'), inputs('core', ['mcc', 'mnc', 'tac', 'sst', 'dnn', 'dnn2', 'ambr_dl', 'ambr_ul', ...(fixed.protection ? [] : ['up_integrity', 'up_ciphering']), !fixed.inactive && 'inactive']),
    el('h4', {}, '终端列表'), ...ues.map(row), el('div', {class: 'actions'}, el('button', {type: 'button', class: 'button', 'data-key': 'add', disabled: ues.length >= mostOf(picked, form), onclick: () => { ues.push({msin: next(), wrong_key: false}); again(true, 'add'); }}, '添加终端')),
    el('p', {class: 'quiet'}, `最多 ${mostOf(picked, form)} 个终端。申请是公开的，所以这里不能填密钥，一律用内置的测试密钥。密钥错的终端会被核心网拒绝，接入显示失败是正常的。`),
    el('h4', {}, '基站参数'), ...station,
    el('div', {class: 'actions'}, el('button', {type: 'button', class: 'button', 'data-key': 'back', onclick: () => { form = structuredClone(picked.form); again(true, 'back'); }}, '恢复预设的配置'))].filter(Boolean));
}

function words(other) {  // of changes, also those of a request: a stranger has written it, so only known fields are shown
  const found = [];
  for (const part of ['phy', 'core', 'ran', 'other']) for (const [key, value] of Object.entries(other?.[part] || {})) if (Object.hasOwn(FIELDS[part], key)) found.push([FIELDS[part][key], NAMED[key]?.find(([v]) => v === value)?.[1] ?? (value === '' ? '没有' : value === null ? '自动' : value === true ? '打开' : value === false ? '关闭' : String(value).slice(0, 40))]);
  if (Array.isArray(other?.ues)) found.push(['终端个数', String(other.ues.length)], ...other.ues.slice(0, 8).filter(ue => ue?.wrong_key === true).map(ue => ['密钥错的终端', String(ue.msin).slice(0, 10)]));
  return el('ul', {class: 'chosen plain'}, ...found.map(([name, value]) => el('li', {}, el('span', {class: 'quiet'}, name), ' ', el('span', {}, value))));
}

function drawOperations() {
  $('operations').hidden = !picked;
  if (!picked) return;
  const able = ableOf(picked, form), kept = [];
  for (const code of codes) if (allowed(kept, able).includes(code)) kept.push(code);  // without a second data network there is no session 2
  codes = kept;
  const change = (list, next) => { codes = list; drawOperations(); ($('operations').querySelector(next) || $('operations').querySelector('.button.main')).focus(); };
  const next = allowed(codes, able), minutes = Math.ceil((90 + 90 * picked.thirdparty.length + codes.length * (picked.real ? 20 : 5)) / 60), other = changes(), wrong = problems(picked, form);
  const body = Object.keys(other).length ? `Changes: ${JSON.stringify(other)}` : '';
  $('operations').replaceChildren(...[el('h3', {}, `操作：${codes.length} 个，最多 ${MOST} 个`),
    el('ol', {class: 'chosen'}, ...codes.map(code => el('li', {}, LABELS[code]))),
    el('div', {class: 'actions'}, el('button', {type: 'button', class: 'button', id: 'less', disabled: codes.length < 2, onclick: () => change(codes.slice(0, -1), '#less:enabled')}, '去掉最后一个'),
      el('button', {type: 'button', class: 'button', id: 'clear', disabled: codes.length < 2, onclick: () => change(['access'], '[data-code]:enabled')}, '只留接入'),
      el('button', {type: 'button', class: 'button', id: 'usual', onclick: () => change([...picked.tried], '#usual')}, '恢复默认操作')),
    el('h4', {}, '在后面加一个操作'),
    el('div', {class: 'actions'}, ...able.filter(code => code !== 'access').map(code => el('button', {type: 'button', class: 'button', 'data-code': code, disabled: !next.includes(code), title: next.includes(code) || codes.length >= MOST ? '' : code === 'page' ? '请先加“等待进入空闲”' : '现在不能做这个操作',
      onclick: () => change([...codes, code], `[data-code="${code}"]:enabled`)}, LABELS[code]))),
    body ? el('h4', {}, '改过的配置') : null, body ? words(other) : null,
    wrong.length ? el('div', {role: 'alert'}, el('strong', {class: 'FAIL'}, '现在的配置不能启动：'), el('ul', {}, ...wrong.map(text => el('li', {}, text)))) : null,
    !picked.open ? el('p', {class: 'quiet'}, '这个系统还没有在网上开放运行，可以看上面现成的结果。') : el('div', {class: 'actions'}, wrong.length ? el('button', {type: 'button', class: 'button main', disabled: true}, '启动系统') : el('a', {class: 'button main', href: ONLINE.system(`System ${picked.id} ${picked.core}: ${codes.join(' ')}`, body), target: '_blank', rel: 'noopener'}, '启动系统')),
    !picked.open ? null : el('p', {}, '会打开 GitHub 上一个填好的申请：登录后按“Create”就开始运行。'),
    !picked.open ? null : el('p', {class: 'quiet'}, `约 ${minutes} 分钟后在这里看到结果。申请和结果都是公开的；每人同时只能运行一个，24 小时内最多 ${ONLINE.limit} 个。`)].filter(Boolean));
}

const badge = one => el('span', {class: `state ${one.state.replace(' ', '-')}`}, STATES[one.state]);
const title = one => `${CORES[one.preset.core]} · ${systemName(one.preset)} · ${one.preset.name}`;
const when = one => new Date(one.started * 1000).toLocaleString(LOCALE, {hour12: false, month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit'});
let shown = '';
function show() {
  const key = JSON.stringify([state, detail]);
  if (key === shown) return;  // a list keeps its place while it is read
  shown = key;
  $('machine').textContent = `测试在 GitHub 的电脑上运行 · 版本组合 ${state.combo.name}`;
  $('message').hidden = !state.message;
  $('message').textContent = state.message;
  $('runs').replaceChildren(el('h3', {}, '最近的系统'), state.runs.length ? el('ul', {class: 'checks'}, ...state.runs.map(one => el('li', {}, badge(one), el('span', {}, el('a', {href: `#${one.id}`}, title(one)), el('span', {class: 'quiet'}, ` ${when(one)}${one.changes ? ' · 改过配置' : ''}`))))) : el('p', {class: 'quiet'}, '还没有人启动过系统。'));
  $('result').hidden = !detail;
  if (!detail) return;
  const steps = detail.checks.filter(c => c.status !== 'INFO');
  $('result').replaceChildren(...[el('p', {}, el('a', {href: '#'}, '← 返回选择系统')), el('div', {class: 'row'}, el('h3', {}, title(detail)), badge(detail)),
    el('p', {class: 'quiet'}, `${when(detail)} · RAN ${detail.combo.ran} · PHY ${detail.combo.phy} · 5GC ${detail.combo.fivegc}${(detail.thirdparty || []).map(p => ` · ${p}`).join('')}`),
    detail.state === 'RUNNING' ? el('p', {}, '正在运行，结束后这里显示每一步的结果。') : null,
    el('div', {class: 'actions'}, detail.capture ? el('a', {class: 'button main', href: detail.capture, target: '_blank', rel: 'noopener'}, '下载 pcap') : null,
      detail.capture ? el('a', {class: 'button', href: ONLINE.wireshark(ENGLISH)}, 'Wireshark 配置') : null, detail.link && el('a', {class: 'button', href: detail.link, target: '_blank', rel: 'noopener'}, '在 GitHub 上看')),
    detail.capture && detail.link ? el('p', {class: 'quiet'}, '下载 pcap 要先登录 GitHub；pcap 在运行后保存 30 天。') : null,
    detail.changes ? el('h4', {}, '改过的配置') : null, detail.changes ? words(detail.changes) : null,
    el('h4', {}, !steps.length ? '操作' : detail.state === 'NOT RUN' ? '没有启动的原因' : '操作和结果'),
    steps.length ? el('ul', {class: 'checks'}, ...steps.map(c => el('li', {}, el('span', {class: `state ${c.status}`}, STATES[c.status]), el('span', {}, c.text)))) : el('ol', {class: 'chosen'}, ...detail.codes.map(code => el('li', {}, LABELS[code] || code)))].filter(Boolean));
}

async function refresh() {
  try {
    const now = await get('/api/systems'), first = !state;
    state = now;
    if (first) {
      pick({core: 'nrforge', id: 'SIM-FDD-20M'});
      get('/api/radio').then(found => { radio = found; drawFields(); drawOperations(); }).catch(() => {});  // without it these fields keep the values of the preset
    }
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
setInterval(() => { if (!document.hidden) refresh(); }, 5000);  // GitHub is asked less often: look() in online.js
document.addEventListener('visibilitychange', () => { if (!document.hidden) refresh(); });
