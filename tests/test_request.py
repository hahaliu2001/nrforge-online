import json
import re
import subprocess
import sys
import unittest
import zipfile
from concurrent.futures import ThreadPoolExecutor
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

    def test_changes(self):
        good = {'ran': {'arfcn': None, 'bandwidth_mhz': 50, 'rohc': True}, 'other': {'cell': 'TDD-40M'}, 'core': {'tac': 7, 'dnn2': 'ims', 'inactive': False}, 'phy': {'snr_db': 0, 'tdl': ''}, 'ues': [{'msin': '0000000001', 'wrong_key': True}]}
        self.assertEqual(systems.changes('Press "Create".\r\n\r\nChanges: ' + json.dumps(good) + '\r\n'), good)
        self.assertEqual(systems.changes('nothing'), {})
        for wrong in ('', '{', '[]', '1', '{"core": []}', '{"core": {"typo": 1}}', '{"core": {"tac": "7"}}', '{"core": {"tac": true}}', '{"core": {"tac": 7.0}}', '{"core": {"tac": 99999999}}', '{"core": {"dnn": "a b"}}', '{"core": {"dnn": "a\\n"}}',
                      '{"core": {"mcc": "00١"}}', '{"core": {"inactive": 1}}', '{"phy": {"kind": "real"}}', '{"phy": {"layers": 3}}', '{"phy": {"snr_db": NaN}}', '{"ran": {"tdd": "custom"}}', '{"ran": {"tdd_uplink_slots": 2}}', '{"ran": {"arfcn": "1"}}', '{"ran": {"band": true}}', '{"other": {"cell": "a b"}}', '{"parts": {}}', '{"ues": []}', '{"ues": [{"msin": "0000000001"}]}', '{"ues": [{"msin": "0000000001", "wrong_key": false, "k": ""}]}',
                      json.dumps({'ues': [{'msin': '0000000001', 'wrong_key': False}] * 9}), '{}\nChanges: {}', '[' * 1900):
            self.assertIsNone(systems.changes('Changes: ' + wrong), wrong)
        with patch('systems.OPEN', ['SIM-FDD-20M nrforge']):
            title = 'System SIM-FDD-20M nrforge: access session-2 ping-ul-2'
            self.assertEqual(decide(title, 'a', 99, [])[0], '')
            self.assertEqual(decide(title, 'a', 99, [], 'Changes: {"core": {"dnn2": "ims"}}')[0], title)
            self.assertEqual(decide('System SIM-FDD-20M nrforge: access', 'a', 99, [], 'Changes: {"core": {"x": 1}}')[0], '')
            self.assertEqual(systems.command(*systems.read(title, 'Changes: {"core": {"dnn2": "ims"}}'))[-2:], ['--change', '{"core": {"dnn2": "ims"}}'])

    def test_the_page_has_the_same_operations_and_rules_as_the_lab(self):
        """With the checkout of the Lab beside this one, as for tools/build.py."""
        lab = ROOT.parent / 'NRForge-Lab'
        if not (lab / 'nrlab').is_dir():
            self.skipTest('no Lab')
        sys.path.insert(0, str(lab))
        from nrlab import custom, custom_presets
        from nrlab.config import load_local
        ue = lambda n, size=10: {'msin': str(n).zfill(size), 'wrong_key': False}
        tries = [{}, {'core': {'dnn2': 'ims'}}, {'core': {'dnn2': ''}}, {'core': {'dnn2': 'nrforge-lab'}}, {'core': {'dnn': 'a_b'}}, {'core': {'dnn': ''}}, {'core': {'mcc': '31'}}, {'core': {'mnc': '260'}}, {'core': {'mnc': '260'}, 'ues': [ue(1, 9)]},
                 {'core': {'tac': 0}}, {'core': {'tac': 0xFFFFFE}}, {'core': {'sst': 256}}, {'core': {'ambr_dl': 0}}, {'ues': [ue(1), ue(1)]}, {'ues': [ue(n) for n in range(1, 3)]}, {'ues': [ue(n) for n in range(1, 6)]}, {'ues': [ue(n) for n in range(1, 9)]},
                 {'core': {'up_integrity': 'required'}}, {'core': {'up_ciphering': 'required'}}, {'core': {'up_integrity': 'preferred'}}]
        waves = [{'phy': {'layers': 2}}, {'phy': {'layers': 2, 'ul_layers': 2}, 'ues': [ue(1)]}, {'phy': {'layers': 1, 'ul_layers': 2}}, {'phy': {'snr_db': 51}}, {'phy': {'delay_us': 6}}, {'phy': {'tdl': 'A', 'doppler_hz': 301}}]
        gnb = [{'ran': one} for one in ({'bandwidth_mhz': 10}, {'bandwidth_mhz': 50, 'ssb_periodicity_ms': 40, 'prach_root': 7}, {'band': 1}, {'band': 78, 'bandwidth_mhz': 40}, {'band': 78, 'bandwidth_mhz': 100, 'tdd': '10+10', 'ssb_index': 7}, {'band': 78, 'bandwidth_mhz': 40, 'ssb_index': 7},
                                        {'band': 3, 'bandwidth_mhz': 20, 'ssb_index': 4}, {'band': 3, 'bandwidth_mhz': 20, 'arfcn': 1}, {'band': 78, 'bandwidth_mhz': 40, 'arfcn': 630001}, {'band': 78, 'bandwidth_mhz': 40, 'arfcn': 630000}, {'cells': 'du'}, {'cells': 'xn', 'gnb2_pci': 42, 'pci': 42},
                                        {'cells': 'one'}, {'cells': 'three'}, {'ciphering_algorithms': 'nea2', 'integrity_algorithms': ''}, {'integrity_algorithms': 'nia2', 'ciphering_algorithms': 'nea2'}, {'link_adaptation': False, 'rohc': True}, {'pci': 1008}, {'max_pdu_sessions': 4, 'drb_rlc_um': True})]
        gnb += [{'core': {'up_integrity': 'required', 'up_ciphering': 'required'}, 'ran': {'integrity_algorithms': 'nia2', 'ciphering_algorithms': cipher}} for cipher in ('', 'nea1')]
        ask, wanted, whole = [], [], []
        for name, one in systems.load().items():
            form = custom_presets.form(custom_presets.load()[one['id']], one['core'])
            own = one['id'] in ('SIM-FDD-20M', 'SIM-TDD-40M', 'REAL-FDD-20M', 'REAL-TDD-40M', 'REAL-MIMO-2X2') and one['core'] == 'nrforge'
            for other in tries + waves * bool(one['form']['phy']) + gnb * own:
                if one['form']['fixed']['protection'] and {'up_integrity', 'up_ciphering'} & set(other.get('core', {})) or one['form']['fixed']['network'] and {'mcc', 'mnc', 'tac', 'sst', 'dnn2'} & set(other.get('core', {})):
                    continue  # the page does not offer it
                made = custom_presets.changed(form, other)
                self.assertIsNotNone(systems.changes('Changes: ' + json.dumps(other)) if 'ran' in other and other['ran'] != {'pci': 1008} else {}, other)
                ask.append([one, {**one['form'], 'core': made['core'], 'phy': one['form']['phy'] and one['form']['phy'] | other.get('phy', {}), 'ran': one['form']['ran'] and one['form']['ran'] | other.get('ran', {}), 'ues': other.get('ues', one['form']['ues'])}])
                whole.append(made if 'ran' in other else None)
                wrong = custom.problems(made, False, False)
                wanted.append([bool(wrong), sorted({custom_presets.code(step) for step in custom_presets.steps(made)})])
                self.assertEqual(sorted(systems.able(one, other)), wanted[-1][1], (name, other))
        with ThreadPoolExecutor(4) as pool:  # with the radio, which takes longer
            for answer, errors in zip(wanted, pool.map(lambda made: made and custom.check(made, load_local())['errors'], whole)):
                answer[0] |= bool(errors)
        source = (ROOT / 'web/custom.js').read_text()
        parts = f"const radio = {(ROOT / 'docs/radio.json').read_text()};" + ''.join(source[source.index(a):source.index(b)] for a, b in (('const SECOND', '// The operations that make'), ('const POLICY', 'function changes()'), ('function problems(', 'function drawFields()')))
        answer = subprocess.run(['node', '-e', f"{parts}; console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(([one, form]) => [problems(one, form).length > 0, ableOf(one, form).sort()])))"], input=json.dumps(ask), capture_output=True, text=True, check=True).stdout
        different = [(asked[0]['id'], asked[0]['core'], asked[1]['ran'], page, lab_says) for asked, page, lab_says in zip(ask, json.loads(answer), wanted) if page != lab_says]
        self.assertEqual(different, [])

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
        with patch('request.in_english', lambda texts: ['Connect']):
            text = summary({'case': 'SIM-FDD-20M nrforge', 'state': 'PASS', 'seconds': 31, 'combo': {'name': '1.0.3', 'ran': 'a1', 'phy': 'b2', 'fivegc': 'c3'}, 'checks': [{'status': 'PASS', 'text': '接入'}]})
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
        for page in (ROOT / 'docs').glob('*.html'):  # a new file has a new address
            self.assertEqual(re.findall(r'(?:src|href)="[^"?]*\.(?:js|css)"', page.read_text()), [], page)
        self.assertRegex((ROOT / 'docs/lang.js').read_text(), r'english\.json\?[0-9a-f]{10}\'')
        self.assertRegex((ROOT / 'docs/online.js').read_text(), r'state\.json\?[0-9a-f]{10}`')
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

    def test_a_ready_result_and_its_capture(self):
        import captures
        every = captures.cases() | {captures.named(k): {'known': ''} for k in systems.load()}
        found = {f.stem: json.loads(f.read_text()) for f in captures.RESULTS.glob('*.json')}
        self.assertTrue(found)
        for case, one in found.items():
            self.assertTrue(one['case'] == case and case in every and 0 < one['size'] < captures.LARGEST and one['checks'])
            self.assertTrue(one['state'] == 'PASS' or one['state'] == 'FAIL' and every[case]['known'], case)
            self.assertNotRegex(json.dumps(one), r'/home/|/tmp/|/root/')
        sizes = {}
        for case in captures.cases().values():
            sizes[captures.release(case)] = sizes.get(captures.release(case), 0) + 1
        self.assertLess(max(sizes.values()), 1000)
        source = re.search(r'const capture = .*', (ROOT / 'docs/online.js').read_text())[0]
        answer = subprocess.run(['node', '-e', f"const REPO = '{captures.REPO}'; {source}\nconsole.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(capture)))"],
                                input=json.dumps(list(captures.cases().values())), capture_output=True, text=True, check=True).stdout
        self.assertEqual(json.loads(answer), [f"https://github.com/{captures.REPO}/releases/download/{captures.release(c)}/{c['id']}.zip" for c in captures.cases().values()])
        for one in systems.load().values():
            self.assertEqual('ready' in one, captures.named(f"{one['id']} {one['core']}") in found)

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
