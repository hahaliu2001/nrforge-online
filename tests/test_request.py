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
        self.assertEqual(sorted(sum(parts, [])), sorted(i for i, c in cases.items() if 'phy' not in c['uses'] and not c['thirdparty']))
        times = [sum(cases[i]['seconds'] for i in p) for p in parts]
        self.assertLess(max(times), 5400)
        self.assertRaises(SystemExit, split, 'S1 $(id)', cases)
        both = sum(split('open5gs+ueransim', cases), [])
        self.assertGreater(len(both), 90)
        self.assertTrue(all(set(cases[i]['thirdparty']) == {'open5gs', 'ueransim'} for i in both))

    def test_what_is_built_for_a_processor_or_a_kernel_is_not_used_on_another(self):
        self.assertEqual(key(['ueransim', 'open5gs'], b'1', 'a', 'x'), key(['open5gs', 'ueransim'], b'1', 'b', 'y'))
        self.assertNotEqual(key(['oai'], b'1', 'a', 'x'), key(['oai'], b'1', 'b', 'x'))
        self.assertNotEqual(key(['free5gc'], b'1', 'a', 'x'), key(['free5gc'], b'1', 'a', 'y'))
        self.assertNotEqual(key(['open5gs'], b'1', 'a', 'x'), key(['open5gs'], b'2', 'a', 'x'))


if __name__ == '__main__':
    unittest.main()
