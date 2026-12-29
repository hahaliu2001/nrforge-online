import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
from request import CASES, PER_DAY, PER_USER, decide, summary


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
        text = summary({'case': 'S1', 'state': 'FAIL', 'seconds': 5, 'combo': {'name': '1'}, 'checks': [
            {'status': 'PASS', 'text': 'a ``` b'}, {'status': 'FAIL', 'text': 'see /home/me/secret/x.log now'}]})
        self.assertIn('1 of 2 checks passed', text)
        self.assertNotIn('/home', text)
        self.assertEqual(text.count('```'), 2)

    def test_the_menu_has_all_cases(self):
        options = re.search(r'options: \[(.*)\]', (ROOT / '.github/workflows/run.yml').read_text())[1].split(', ')
        self.assertEqual(options, CASES)
