'use strict';
// The English page. The pages, the server and the cases write Chinese; this replaces it in the document with the text of nrlab/english/*.tsv.
// A line there is Chinese, TAB, English. `{}` in the Chinese stands for anything, `{0}`, `{1}` … in the English for its translation,
// and `{0:case|cases}` for one of two words, by whether that number is 1.
const CHINESE = /[\u3000-\u303f\u4e00-\u9fff\uff00-\uffef]/, HAN = /[\u4e00-\u9fff]/;
const PARTS_OF_TEXT = [['；', '; '], ['。', '. '], ['：', ': '], ['，', ', '], ['、', ', ']];
const MARKS = {'，': ', ', '。': '. ', '：': ': ', '；': '; ', '（': ' (', '）': ')', '、': ', ', '“': '"', '”': '"'};

function translator(lines) {
  const exact = new Map(), patterns = [], known = new Map();
  for (const [chinese, english] of lines) {
    if (!chinese.includes('{}')) { exact.set(chinese, english); continue; }
    const pieces = chinese.split('{}');
    patterns.push({size: pieces.join('').length, english, first: pieces[0], last: pieces.at(-1),
      form: new RegExp(`^${pieces.map(p => p.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('([^]+?)')}$`)});
  }
  patterns.sort((a, b) => b.size - a.size);  // the one that says most comes first
  const fill = (english, found) => english.replace(/\{(\d)(?::([^|}]*)\|([^}]*))?\}/g, (_, n, one, more) => one === undefined ? found[n] : found[n] === '1' ? one : more);

  function translate(text) {
    if (!CHINESE.test(text)) return text;
    if (exact.has(text)) return exact.get(text);
    if (known.has(text)) return known.get(text);
    known.set(text, text);
    let best = null;
    const good = found => { best ??= found; if (HAN.test(found)) return false; best = found; return true; };
    const look = () => {
      if (!HAN.test(text)) return good(text.replace(/[，。：；（）、“”]/g, c => MARKS[c]).replace(/  +/g, ' ').trim());
      if (text.includes(' · ') && good(text.split(' · ').map(translate).join(' · '))) return true;  // before the patterns: these parts have nothing to do with each other
      for (const p of patterns) {
        if (!text.startsWith(p.first) || !text.endsWith(p.last)) continue;
        const m = p.form.exec(text);
        if (m && good(fill(p.english, m.slice(1).map(translate)))) return true;
      }
      for (const [mark, english] of PARTS_OF_TEXT) {
        if (!text.includes(mark)) continue;
        if (good(text.split(mark).map(part => translate(part.trim())).join(english).trim())) return true;
        const at = text.indexOf(mark), rest = at + mark.length;  // or only at the first one
        if (good(`${translate(text.slice(0, at).trim())}${english}${translate(text.slice(rest).trim())}`.trim())) return true;
      }
      return false;
    };
    look();
    if (known.size > 20000) known.clear();
    known.set(text, best ?? text);
    return best ?? text;
  }
  return text => { const [, before, middle, after] = /^(\s*)([^]*?)(\s*)$/.exec(text); return before + translate(middle) + after; };
}

if (typeof module !== 'undefined') module.exports = {translator};  // for the tests
else {
  const KEPT = 'nrforge-language';
  globalThis.ENGLISH = localStorage.getItem(KEPT) !== 'zh';
  globalThis.LOCALE = ENGLISH ? 'en-GB' : 'zh-CN';
  // Seconds since 1970 as `Jan 1, 2027, 15:19` or `2027年1月1日 15:19`.
  globalThis.dated = t => new Date(t * 1000).toLocaleString(ENGLISH ? 'en-US' : 'zh-CN', {year: 'numeric', month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit', hourCycle: 'h23'});
  globalThis.inEnglish = text => text;
  const button = () => {
    const b = document.createElement('button');
    b.type = 'button'; b.id = 'language'; b.lang = ENGLISH ? 'zh-CN' : 'en'; b.textContent = ENGLISH ? '中文' : 'English';
    b.addEventListener('click', () => { localStorage.setItem(KEPT, ENGLISH ? 'zh' : 'en'); location.reload(); });
    document.querySelector('header').append(b);
  };
  const NAMES = ['title', 'aria-label', 'placeholder', 'alt'];
  const attributes = node => { for (const name of NAMES) { const old = node.getAttribute(name); if (old && CHINESE.test(old)) node.setAttribute(name, inEnglish(old)); } };
  function rewrite(node) {
    if (node.nodeType === Node.TEXT_NODE) { if (CHINESE.test(node.data) && !node.parentElement?.closest('pre, #language')) node.data = inEnglish(node.data); return; }
    if (node.nodeType !== Node.ELEMENT_NODE || node.matches('pre, script, #language')) return;
    attributes(node);
    for (const name of ['href', 'src']) {
      const link = node.getAttribute(name);
      if (link?.startsWith('/nrforge-online/docs/') && !link.startsWith('/nrforge-online/docs/en/')) node.setAttribute(name, `/nrforge-online/docs/en/${link.slice(21)}`);
    }
    node.childNodes.forEach(rewrite);
  }
  const ready = document.readyState === 'loading' ? new Promise(done => addEventListener('DOMContentLoaded', done)) : Promise.resolve();
  ready.then(button);
  if (ENGLISH) {
    const root = document.documentElement, ask = window.confirm.bind(window);
    root.lang = 'en';
    root.style.visibility = 'hidden';  // until the words are here, so the page does not change under the eyes of the reader
    window.confirm = text => ask(inEnglish(text));
    Promise.all([fetch('/nrforge-online/english.json?c1babc3286').then(reply => reply.json()), ready]).then(([lines]) => {
      globalThis.inEnglish = translator(lines);
      rewrite(root);
      new MutationObserver(changes => changes.forEach(c => c.type === 'attributes' ? attributes(c.target) : c.addedNodes.forEach(rewrite)))
        .observe(root, {childList: true, subtree: true, attributes: true, attributeFilter: NAMES});
    }).finally(() => { root.style.visibility = ''; });
  }
}
