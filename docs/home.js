'use strict';
// The start page: what /api/state says about the cases, in one line each.
const $ = id => document.getElementById(id);

async function refresh() {
  try {
    const reply = await fetch('/api/state'), state = await reply.json(), run = state.runs.find(r => r.state === 'RUNNING');
    const count = all => {  // by the last result of each
      const cases = all.filter(c => !c.unable), known = cases.filter(c => state.last[c.id]), passed = known.filter(c => state.last[c.id].state === 'PASS').length;
      return `${cases.length} 个用例：${passed} 个通过，${known.length - passed} 个没有通过，${cases.length - known.length} 个${globalThis.ONLINE ? '在这里没有结果' : '未运行'}${all.length > cases.length ? `；另有 ${all.length - cases.length} 个不能运行` : ''}`;
    };
    $('own').textContent = count(state.cases.filter(c => !c.thirdparty.length));
    $('external').textContent = count(state.cases.filter(c => c.thirdparty.length));
    if (globalThis.ONLINE) { $('machine').textContent = `测试在 GitHub 的电脑上运行 · 版本组合 ${state.combo.name}`; $('now').textContent = state.runs.filter(r => r.state === 'RUNNING').length ? `${state.runs.filter(r => r.state === 'RUNNING').length} 个用例正在运行` : '现在没有用例在运行'; return; }
    $('machine').textContent = `可用内存 ${(state.machine.memory_mb / 1000).toFixed(1)} GB · CPU 已用 ${state.machine.used.toFixed(1)} / ${state.machine.cpus} 核 · 版本组合 ${state.combo.name}`;
    $('now').textContent = run ? `正在运行 ${run.case}：${run.title}${state.waiting.length ? `，还有 ${state.waiting.length} 个在排队` : ''}` : state.waiting.length ? `${state.waiting.length} 个用例在排队` : '现在没有用例在运行';
    $('message').hidden = true;
  } catch {
    $('message').hidden = false;
    $('message').textContent = globalThis.ONLINE ? '网页的数据没有读到，请刷新再试' : '连不上 NRForge-Lab 服务，请在终端运行 ./lab web';
  }
}
refresh();
setInterval(refresh, 3000);
