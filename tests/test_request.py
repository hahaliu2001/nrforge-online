import json
import re
import subprocess
import sys
import unittest
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
from thirdparty import key
from trial import load, split
import systems
from request import OPEN, PER_DAY, PER_USER, captures, decide, summary


def runs(count, user='a', state='closed'):
    return [{'number': n, 'user': user, 'state': state} for n in range(1, count + 1)]


class Request(unittest.TestCase):
    def test_only_known_titles(self):
        self.assertEqual(decide('Run S1', 'a', 99, []), ('S1', ''))
        for title in ('S1', 'Run', 'Run ', 'run S1', 'Run S1 ', 'Run S1\nx', 'Run S9', 'Run $(id)', 'Run S1; id', 'Run Run S1'):
            self.assertEqual(decide(title, 'a', 99, [])[0], '', title)

    def test_limits(self):
        self.assertTrue(decide('Run S1', 'a', 99, runs(1, state='open'))[1])
        self.assertEqual(decide('Run S1', 'b', 99, runs(1, state='open'))[0], 'S1')
        self.assertEqual(decide('Run S1', 'a', 1, runs(1, state='open'))[0], 'S1')  # itself
        self.assertEqual(decide('Run S1', 'a', 99, runs(PER_USER - 1))[0], 'S1')
        self.assertFalse(decide('Run S1', 'a', 99, runs(PER_USER))[0])
        self.assertFalse(decide('Run S1', 'z', 999, runs(PER_DAY))[0])

    def test_a_system(self):
        with patch('systems.OPEN', ['SIM-FDD-20M nrforge', 'SIM-HO-XN nrforge']):
            good = 'System SIM-HO-XN nrforge: access ping-ul handover-3 handover-1 idle page reconnect'
            self.assertEqual(decide(good, 'a', 99, []), (good, ''))
            self.assertEqual(decide('Run S1', 'a', 99, []), ('S1', ''))
            for title in ('System SIM-HO-XN nrforge', 'System SIM-HO-XN nrforge:', 'System SIM-HO-XN nrforge: ', 'System SIM-HO-XN open5gs: access', 'System SIM-HO-XN nrforge: ping-ul', 'System SIM-HO-XN nrforge: access access',
                          'System SIM-HO-XN nrforge: access  idle', 'System SIM-HO-XN nrforge: access page', 'System SIM-HO-XN nrforge: access handover-1', 'System SIM-HO-XN nrforge: access handover-2', 'System SIM-HO-XN nrforge: access $(id)',
                          'System SIM-HO-XN nrforge: access\nidle', 'System SIM-HO-XN nrforge: access ' + 'ping-ul ' * 15 + 'ping-ul', 'Run System SIM-HO-XN nrforge: access', 'system SIM-HO-XN nrforge: access', 'Run ', 'System '):
                self.assertEqual(decide(title, 'a', 99, [])[0], '', title)
            self.assertEqual(systems.command(*systems.read('System SIM-FDD-20M nrforge: access idle'))[1:], ['./lab', 'preset', 'SIM-FDD-20M', '--core', 'nrforge', '--do', 'access', 'idle'])

    def test_the_default_operations_of_each_preset_are_allowed(self):
        for name, one in systems.load().items():
            for n, code in enumerate(one['tried']):
                self.assertIn(code, systems.allowed(one['tried'][:n], one['able']), name)
            title = f"System {name}: {' '.join([max(one['able'], key=len)] * systems.MOST)}"
            self.assertLess(len(title), 256, 'the most that GitHub takes')
        self.assertLessEqual(set(systems.OPEN), set(systems.load()))

    def test_the_page_has_the_same_rules(self):
        able = list(dict.fromkeys(code for one in systems.load().values() for code in one['able']))
        lists = [[], ['access']] + [['access', a, b, c] for a in able for b in able for c in able] + [['access'] * 16]
        source = (ROOT / 'web/custom.js').read_text()
        function = source[source.index('function allowed('):source.index('function pick(')]
        ask = [[done, some] for done in lists for some in (able, [code for code in able if code != 'session-2'])]
        answer = subprocess.run(['node', '-e', f"const MOST = {systems.MOST}; {function}; console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(a => allowed(...a))))"], input=json.dumps(ask), capture_output=True, text=True, check=True).stdout
        self.assertEqual(json.loads(answer), [systems.allowed(*one) for one in ask])

    def test_the_verdict_of_a_system(self):
        with TemporaryDirectory() as home:
            for state, replay, wanted in (('DONE', 'DONE', 'PASS'), ('FAIL', 'DONE', 'FAIL'), ('DONE', 'RUNNING', 'FAIL'), ('STOPPED', 'RUNNING', '')):
                (Path(home) / 'run.json').write_text(json.dumps({'state': state}))
                (Path(home) / 'live.json').write_text(json.dumps({'replay': {'state': replay}}))
                self.assertEqual(systems.verdict(Path(home)), wanted)

    def test_the_page_reads_the_chinese_result(self):
        text = summary({'case': 'SIM-FDD-20M nrforge', 'state': 'PASS', 'seconds': 31, 'combo': {'name': '1.0.3', 'ran': 'a1', 'phy': 'b2', 'fivegc': 'c3'}, 'checks': [{'status': 'PASS', 'text': '接入'}]}, ['Connect'])
        source = (ROOT / 'web/online.js').read_text()
        function = source[source.index('  function read(text)'):source.index('  async function answer')]
        answer = subprocess.run(['node', '-e', f'const REPO = "x"; {function}; console.log(JSON.stringify(read(process.argv[1]).checks))', text], capture_output=True, text=True, check=True).stdout
        self.assertEqual(json.loads(answer), [{'status': 'PASS', 'text': '接入'}])
        self.assertLess(text.index('Connect'), text.index('接入'))

    def test_summary(self):
        text = summary({'case': 'S1', 'state': 'FAIL', 'seconds': 5, 'combo': {'name': '1', 'ran': 'a1', 'phy': 'b2', 'fivegc': 'c3'}, 'checks': [
            {'status': 'PASS', 'text': 'a ``` b'}, {'status': 'FAIL', 'text': 'see /home/me/secret/x.log now'}]})
        self.assertIn('1 of 2 checks passed', text)
        self.assertNotIn('/home', text)
        self.assertEqual(text.count('```'), 2)

    def test_the_page_reads_what_the_bot_writes(self):
        text = summary({'case': 'S1', 'state': 'PASS', 'seconds': 43, 'combo': {'name': '1.0.3', 'ran': 'a1', 'phy': 'b2', 'fivegc': 'c3'}, 'thirdparty': ['Open5GS v2.8.0', 'OpenAirInterface (OAI) 2026.w50'], 'checks': [
            {'status': 'PASS', 'text': 'one'}, {'status': 'INFO', 'text': 'two'}]})
        link = 'https://github.com/hahaliu2001/nrforge-online/actions/runs/12/artifacts/34'
        text += f'\n[Download the pcap]({link}) (sign in to GitHub; kept for 30 days)\n'
        source = (ROOT / 'web/online.js').read_text()
        function = source[source.index('  function read(text)'):source.index('  async function answer')]
        answer = subprocess.run(['node', '-e', f'const REPO = "hahaliu2001/nrforge-online"; {function}; console.log(JSON.stringify(read(process.argv[1])))', text], capture_output=True, text=True, check=True).stdout
        self.assertEqual(json.loads(answer), {'capture': link, 'combo': {'name': '1.0.3', 'ran': 'a1', 'phy': 'b2', 'fivegc': 'c3'}, 'thirdparty': ['Open5GS v2.8.0', 'OpenAirInterface (OAI) 2026.w50'], 'seconds': 43,
                                              'checks': [{'status': 'PASS', 'text': 'one'}, {'status': 'INFO', 'text': 'two'}]})

    def test_the_page_offers_the_open_cases(self):
        state = json.loads((ROOT / 'docs/state.json').read_text())
        self.assertEqual({c['id'] for c in state['cases'] if not c['blocked']}, set(OPEN))

    def test_the_site_has_nothing_of_this_computer(self):
        for path in (ROOT / 'docs').rglob('*'):
            if path.suffix in ('.html', '.js', '.json', '.css', '.svg'):
                text = path.read_text()
                self.assertIsNone(re.search(r'/home/(?!you|user|me/)\w+|[\w.]+@gmail|ghp_|github_pat_', text), path)
                self.assertIsNone(re.search(r'(href|src)="/(?!nrforge-online/)', text), path)

    def test_english_is_the_language_of_a_first_visit(self):
        self.assertIn("ENGLISH = localStorage.getItem(KEPT) !== 'zh'", (ROOT / 'docs/lang.js').read_text())

    def test_every_link_of_the_documents_has_a_page(self):
        for path in (ROOT / 'docs/docs').rglob('*.html'):
            for link in re.findall(r'(?:href|src)="(?!https?:)([^"#]+)', path.read_text()):
                target = ROOT / 'docs' / link.removeprefix('/nrforge-online/') if link.startswith('/') else path.parent / link
                self.assertTrue(target.exists(), f'{path.name}: {link}')

    def test_only_captures_are_published(self):
        with TemporaryDirectory() as home:
            run, to = Path(home) / 'run', Path(home) / 'capture'
            (run / 'out').mkdir(parents=True)
            for name in ('all.pcap', 'log.txt', 'out/core.pcap'):
                (run / name).write_text(name)
            with patch('request.subprocess.run', return_value=SimpleNamespace(returncode=1)):
                captures(run, ['all.pcap', 'out/core.pcap', 'missing.pcap'], to)
            self.assertEqual({p.name for p in to.iterdir()}, {'all.pcap', 'out-core.pcap'})

    def test_the_wireshark_profile(self):
        for name, button in ('files', '空口'), ('files/en', 'Air interface'):
            with zipfile.ZipFile(ROOT / 'docs' / name / 'nrforge-wireshark.zip') as archive:
                self.assertIn('plugins/nrforge_fapi.lua', archive.namelist())
                self.assertIn(button, archive.read('profiles/NRForge/dfilter_buttons').decode())

    def test_the_parts_of_a_trial(self):
        cases = load()
        parts = split('simulated', cases)
        self.assertEqual(sorted(sum(parts, [])), sorted(i for i, c in cases.items() if ':' not in i and 'phy' not in c['uses'] and not c['thirdparty']))
        times = [sum(cases[i]['seconds'] for i in p) for p in parts]
        self.assertLess(max(times), 5400)
        self.assertRaises(SystemExit, split, 'S1 $(id)', cases)
        self.assertEqual(len(sum(split('systems', cases), [])), len(systems.load()))
        self.assertEqual(sum(split('SIM-FDD-20M:open5gs', cases), []), ['SIM-FDD-20M:open5gs'])
        both = sum(split('open5gs+ueransim', cases), [])
        self.assertGreater(len(both), 90)
        self.assertTrue(all(set(cases[i]['thirdparty']) == {'open5gs', 'ueransim'} for i in both))

    def test_oai_of_one_processor_is_not_used_on_another(self):
        self.assertEqual(key(['ueransim', 'open5gs'], b'1', 'a'), '')
        self.assertEqual(key(['oai', 'open5gs'], b'1', 'a'), key(['oai'], b'1', 'a'))
        self.assertNotEqual(key(['oai'], b'1', 'a'), key(['oai'], b'1', 'b'))
        self.assertNotEqual(key(['oai'], b'1', 'a'), key(['oai'], b'2', 'a'))


if __name__ == '__main__':
    unittest.main()
