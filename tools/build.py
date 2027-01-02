"""Write the site to docs/: the pages and the documentation of NRForge-Lab as they are, with web/online.js in place of its server.

    python3 tools/build.py LAB      LAB: a checkout of NRForge-Lab

What the site can not do is left out. The cases of open.txt and the presets of presets.txt can be run. A system that runs at GitHub takes no orders:
web/custom.* let the visitor choose a preset and the operations before the start.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import shutil
import subprocess
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path

HERE = Path(__file__).parent.parent
sys.path.insert(0, str(HERE / 'tools'))
import captures  # noqa: E402
import systems  # noqa: E402
from request import OPEN, PER_USER  # noqa: E402

REPO = 'hahaliu2001/nrforge-online'
BASE = '/nrforge-online'  # where GitHub Pages shows this repository
POLICY = "default-src 'self'; connect-src 'self' https://api.github.com"
LEFT_OUT = ('install', 'usage')  # pages of the documentation about the Lab on a computer of one's own
SCRIPTS = ('home.js', 'lab.js', 'lang.js')
# The texts of the start page that are different here: Chinese of the Lab, Chinese here, English here.
WORDS = [('在一台电脑上运行完整的 5G 系统', '在网上运行完整的 5G 系统', 'Run a complete 5G system online'),
         ('核心网、基站和终端都在这台电脑上运行，空口由软件模拟，不需要无线电设备。每个用例启动一套自己的系统，结束后给出检查结果、抓包和日志。',
          '核心网、基站和终端都在 GitHub 的一台电脑上运行，空口由软件模拟，不需要无线电设备。每次测试用一台新的电脑，互不影响，结束后给出检查结果和抓包。',
          'The core network, the base station and the UE all run on one of GitHub\'s computers; the radio is simulated in software. Each test gets a new computer, so tests do not affect each other, and ends with the results of its checks and a capture.'),
         ('系统介绍、安装、使用方法、每个用例的说明，以及怎样用 Wireshark 看抓包。', '系统介绍、功能、每个用例的说明，以及怎样用 Wireshark 看抓包。',
          'About the system, its features, a description of each case, and how to read the captures with Wireshark.')]
WORDS.append(('加载一个验证过的预设，或者自己设置核心网、终端和基站；启动后手动操作：接入、ping、切换、寻呼、重启基站等。', '选一个验证过的预设，再选要做的操作和顺序：接入、ping、切换、寻呼等。系统自动启动、逐个操作，然后给出结果和抓包。',
              'Choose a tested preset, then the operations and their order: connect, ping, handover, paging and so on. The system starts, does them one after the other and ends with the results and a capture.'))
CLOSED = '这个用例还没有在网上开放', 'This case cannot be run online yet'
SLOW = ('GitHub 的免费电脑太慢，这个用例常常超时失败，所以不在网上运行。可以直接看本机运行的结果，或者下载 pcap',
        'GitHub\'s free computers are too slow: this case often fails there because of its time limits, so it is not run online. See the result of a run on a faster computer, or download its pcap')
TIMES = dict(line.split() for line in (HERE / 'times.txt').read_text().splitlines())  # seconds at GitHub


# Sentences of the documentation that are different here.
SENTENCES = {
    'pcap.html': [('每次运行得到一个 <code>all.pcap</code>，', '在结果页面点“下载 pcap”，得到一个压缩包，里面的 <code>all.pcap</code> 是这次运行的抓包，'),
                  ('在测试页面打开任一结果，点“Wireshark 配置”，下载 <code>nrforge-wireshark.zip</code>。', f'下载 <a href="{BASE}/files/nrforge-wireshark.zip">nrforge-wireshark.zip</a>。'),
                  ('在结果页面点“下载解密后的 pcap”，用', '打开同一个压缩包里的 <code>all-clear.pcap</code>，它是解密后的，用'),
                  ('按钮的语言和下载配置时测试页面的语言相同。要换语言，先切换页面，再下载一次配置，覆盖原来的。', '这里下载的配置，按钮是中文。要英文按钮，把页面换成英文，再下载一次，覆盖原来的。')],
    'en/pcap.html': [('Open any result on the test page, click &quot;Wireshark profile&quot; and download <code>nrforge-wireshark.zip</code>.', f'Download <a href="{BASE}/files/en/nrforge-wireshark.zip">nrforge-wireshark.zip</a>.'),
                     ('click <strong>&quot;Download deciphered pcap&quot;</strong> on the result page and open the file', 'open <code>all-clear.pcap</code> of the same archive, which is deciphered,'),
                     ('The buttons are in the language that the test page had when you downloaded the profile. To change it, switch the page and download the profile again; the profile is replaced.',
                      'The profile from this page has English buttons. For Chinese ones, switch the page to Chinese and download the profile again; the profile is replaced.')]}


def once(text: str, old: str, new: str, times: int = 1) -> str:
    """The Lab changes too: a text that is no longer there must not be missed in silence."""
    if text.count(old) != times:
        sys.exit(f'{old!r} is {text.count(old)} times in the Lab, not {times}')
    return text.replace(old, new)


def html(text: str) -> str:
    text = once(text, '<script src="/lang.js"></script>', f'<meta http-equiv="Content-Security-Policy" content="{POLICY}">\n<script src="/online.js"></script>\n<script src="/lang.js"></script>')
    return re.sub(r'(href|src)="/', rf'\1="{BASE}/', text)


def script(name: str, text: str) -> str:
    if name == 'lang.js':
        text = once(text, "localStorage.getItem(KEPT) === 'en'", "localStorage.getItem(KEPT) !== 'zh'")  # English, unless the visitor has chosen Chinese
        text = once(text, 'link.slice(6)', f'link.slice({len(BASE) + 6})')
        text = once(text, "'/english.json'", f"'{BASE}/english.json'")
    if name == 'lab.js':
        text = once(text, "'/tests.html'", f"'{BASE}/tests.html'")
    return re.sub(r"(['`])/docs/", rf'\1{BASE}/docs/', text)


def documents(files: dict[str, bytes]) -> dict[str, bytes]:
    """Without the pages that are left out: not in the navigation, and a link to one of them is only its text."""
    names = '|'.join(LEFT_OUT)
    navigation = re.compile(r'(<nav .*?</nav>)', re.S)
    link = re.compile(rf'<a href="(?:\.\./|en/)?(?:{names})\.html[^"]*"[^>]*>(.*?)</a>', re.S)
    found = {}
    for name, data in files.items():
        if re.fullmatch(rf'(en/)?({names})\.html', name):
            continue
        if name.endswith('.html'):
            parts = navigation.split(data.decode(), maxsplit=1)
            data = ''.join(link.sub('' if part.startswith('<nav ') else r'\1', part) for part in parts).encode()
        for old, new in SENTENCES.get(name, []):
            data = once(data.decode(), old, new).encode()
        found[name] = data
    return found


def again(archive) -> bytes:
    """The same archive with fixed times: a new build is a new file only if the content is new."""
    file = io.BytesIO()
    with zipfile.ZipFile(archive) as old, zipfile.ZipFile(file, 'w', zipfile.ZIP_DEFLATED) as new:
        for name in old.namelist():
            info = zipfile.ZipInfo(name)
            info.compress_type, info.external_attr = zipfile.ZIP_DEFLATED, 0o644 << 16
            new.writestr(info, old.read(name))
    return file.getvalue()


def marked(files: dict[str, bytes]) -> None:
    """Browsers keep a file for 10 minutes. The address of a new one is new too, so that a new page does not take the old words or scripts."""
    def mark(name: str, used: str) -> None:
        digest = hashlib.sha256(files[used]).hexdigest()[:10]
        files[name] = re.sub(rf'(["\'`](?:{re.escape(BASE)}|\$\{{BASE\}})/{re.escape(used)})(?=["\'`])', rf'\1?{digest}', files[name].decode()).encode()
    for data in 'english.json', 'state.json', 'radio.json':  # first: they change the scripts
        for name in 'lang.js', 'online.js':
            mark(name, data)
    for name in [n for n in files if '/' not in n and n.endswith('.html')]:
        for used in [n for n in files if '/' not in n and n.endswith(('.js', '.css'))]:
            mark(name, used)


def choices(one: dict) -> dict:
    """What the visitor can change, with the values of the preset; `fixed`: what the preset decides about it."""
    from nrlab import custom_parts
    form, own = one['form'], custom_parts.own(one['form'])
    wave, offered = own and form['phy']['kind'] == 'real', None if own else custom_parts.PAIRS[custom_parts.pair(form)]
    return {'core': form['core'], 'phy': {k: v for k, v in form['phy'].items() if k != 'kind'} if wave else None, 'ues': [{k: ue[k] for k in ('msin', 'wrong_key')} for ue in form['ues']],
            'fixed': {'network': not own and not offered['network'], 'protection': not own or one['core'] == 'free5gc', 'inactive': not (one['core'] == 'nrforge' and (own or one['pair'] == 'ocudu+nrforge'))},
            'ran': {k: form['ran'][k] for k in systems.FIELDS['ran']} if own else None, 'other': form['other'] if not own and offered['security'] else None}


def pairs() -> dict:
    """What the gNB and the UE of a combination with third-party software offer, in words of the Lab."""
    from nrlab import custom_parts
    return {'+'.join(names): {k: what[k] for k in ('cells', 'channels', 'pci')} for names, what in custom_parts.PAIRS.items()}


def most(one: dict) -> int:
    """UEs: as problems() of custom_phy.py and custom_parts.py."""
    from nrlab import custom, custom_parts, custom_phy
    form = one['form']
    if not custom_parts.own(form):
        return custom_parts.PAIRS[custom_parts.pair(form)]['ues']
    return custom.USERS if form['phy']['kind'] != 'real' else custom_phy.UES  # one with more than one cell, as the page knows


def radio() -> dict:
    """What the Lab calculates for each band, bandwidth and TDD pattern: the page has no server to ask. Raster points and PRACH are those of the carrier that the Lab chooses."""
    from nrlab import custom
    from nrlab.config import load_local
    local = load_local()

    def ask(band: int, bandwidth: int, tdd: str) -> dict:
        form = json.loads(json.dumps(custom.DEFAULT))
        form['ran'] |= {'band': band, 'bandwidth_mhz': bandwidth, 'tdd': tdd, 'cells': 'one'}
        found = custom.check(form, local)
        if found['errors']:
            sys.exit(f"The Lab can not calculate the radio: {found['errors']}")
        return found['radio']
    bandwidths = {band: ask(band, 20, '7d2u')['bandwidths'] for band in systems.FIELDS['ran']['band']}
    every = [(band, mhz, tdd) for band, list_ in bandwidths.items() for mhz in list_ for tdd in (systems.FIELDS['ran']['tdd'] if band == 78 else ('7d2u',))]
    with ThreadPoolExecutor(4) as pool:
        answers = list(pool.map(lambda one: ask(*one), every))
    return {'bandwidths': bandwidths, 'carriers': {f'{band} {mhz} {tdd}': {'arfcn': a['arfcn'], 'auto': {k: a['chosen'][k] for k in ('arfcn', 'gscn', 'prach_config_index')}, 'gscn': [s['gscn'] for s in a['ssb']], 'prach': [[p['index'], p['format']] for p in a['prach']]}
                                                   for (band, mhz, tdd), a in zip(every, answers)}}


def ready() -> dict[str, dict]:
    """The results that are there already: what the lists show of them."""
    return {f.stem: {k: v for k, v in json.loads(f.read_text()).items() if k in ('state', 'started', 'seconds', 'size')} for f in captures.RESULTS.glob('*.json')}


def presets() -> list[dict]:
    from nrlab import custom_parts, custom_presets
    there = ready()
    return [({'ready': there[name]} if (name := captures.named(f"{one['id']} {one['core']}")) in there else {}) | {k: one[k] for k in ('id', 'core', 'pair', 'name', 'note')}
            | {'real': one['pair'] in ('ocudu+nrforge', 'oai+nrforge') or one['form']['phy']['kind'] == 'real', 'form': choices(one), 'most': most(one), 'thirdparty': custom_parts.products(one['form']),
               'tried': (tried := [custom_presets.code(step) for step in custom_presets.steps(one['form'])]), 'able': list(dict.fromkeys(tried)), 'open': f"{one['id']} {one['core']}" in systems.OPEN}
            for one in custom_presets.offer()]


def state(cases: dict, categories: dict, products: dict, combo: dict) -> dict:
    """What /api/state of the Lab says, without its computer and its runs."""
    slow = (HERE / 'slow.txt').read_text().split()

    def why(c) -> list[str]:
        return [c.unable] if c.unable else [] if c.id in OPEN else [SLOW[0] if c.id in slow else CLOSED[0]]
    there = ready()
    hidden = ('interop', 'chain', 'scenario', 'external', 'broken')
    return {'cases': [({k: getattr(c, k) for k in ('id', 'base', 'core', 'title', 'thirdparty', 'unable', 'known')} if c.base else {k: v for k, v in asdict(c).items() if k not in hidden})
                      | ({'ready': there[c.id]} if c.id in there else {}) | ({'online': int(TIMES[c.id])} if c.id in TIMES and c.id in OPEN else {}) | {'system': c.system, 'simulator': c.simulator, 'blocked': why(c)} for c in cases.values()],
            'presets': presets(), 'pairs': pairs(), 'categories': categories, 'products': products, 'machine': None, 'combo': {k: combo[k] for k in ('name', 'ran', 'phy', 'fivegc')}}


def build(lab: Path, site: Path) -> int:
    sys.path.insert(0, str(lab))
    from nrlab import docs, server
    from nrlab.config import CATEGORIES, PRODUCTS, load_cases, load_local
    from nrlab.language import english
    cases, web = load_cases(), lab / 'nrlab/web'
    if wrong := [c for c in OPEN if c not in cases or cases[c].unable]:
        sys.exit(f"open.txt has cases that can not be opened: {', '.join(wrong)}")
    files = {f'docs/{name}': data for name, data in documents(docs.build(cases, f'{BASE}/')).items()}
    pages = {name: (web / name).read_text() for name in ('index.html', 'tests.html', 'interop.html')}
    for old, new, _ in WORDS:
        pages['index.html'] = once(pages['index.html'], old, new)
    pages['index.html'], cards = re.subn(r'    <a class="card" href="/docs/thirdparty\.html">.*</a>\n', '', pages['index.html'])
    if cards != 1:
        sys.exit('The cards of the start page have changed.')
    files |= {name: html(text).encode() for name, text in pages.items()}
    files |= {'custom.html': html((HERE / 'web/custom.html').read_text()).encode(), 'custom.js': (HERE / 'web/custom.js').read_bytes()}
    files |= {name: script(name, (web / name).read_text()).encode() for name in SCRIPTS}
    files['lab.css'] = (web / 'lab.css').read_bytes() + (HERE / 'web/online.css').read_bytes()
    online = (HERE / 'web/online.js').read_text()
    for name, value in {'BASE': BASE, 'REPO': REPO, 'LIMIT': str(PER_USER)}.items():
        online = online.replace(f'{{{{{name}}}}}', value)
    files['online.js'] = online.encode()
    more = [line.split('\t') for line in (HERE / 'web/english.tsv').read_text().splitlines()]
    files['english.json'] = json.dumps(english() + more + [[new, text] for _, new, text in WORDS] + [list(CLOSED), list(SLOW)], ensure_ascii=False).encode()
    files['state.json'] = json.dumps(state(cases, CATEGORIES, {k: v[0] for k, v in PRODUCTS.items()}, load_local().combo), ensure_ascii=False).encode()
    files['radio.json'] = json.dumps(radio(), separators=(',', ':')).encode()
    for name, in_english in ('files/nrforge-wireshark.zip', False), ('files/en/nrforge-wireshark.zip', True):
        with server.wireshark(load_local(), in_english)[0] as archive:
            files[name] = again(archive)
    files['.nojekyll'] = b''
    files |= {f'results/{f.name}': f.read_bytes() for f in captures.RESULTS.glob('*.json') if f.stem in cases or f.stem.startswith('system-')}
    marked(files)
    if site.exists():
        shutil.rmtree(site)
    for name, data in files.items():
        (site / name).parent.mkdir(parents=True, exist_ok=True)
        (site / name).write_bytes(data)
    return len(files)


def version(lab: Path) -> str:
    """The commit of the Lab, for lab.txt: the runs at GitHub take the same one. Nothing if the checkout has changes."""
    def git(*args: str) -> str:
        return subprocess.run(['git', '-C', str(lab), *args], capture_output=True, text=True, check=True).stdout.strip()
    return '' if git('status', '--porcelain') else git('rev-parse', 'HEAD')


if __name__ == '__main__':
    if commit := version(Path(sys.argv[1])):
        (HERE / 'lab.txt').write_text(commit + '\n')
    else:
        print('The Lab has changes: lab.txt stays as it is. Only to look at, not to publish.')
    print(build(Path(sys.argv[1]).resolve(), HERE / 'docs'), 'files')
