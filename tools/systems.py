"""A system with a preset of NRForge-Lab: `System <preset> <core>: <operations>`, the title of a request. Only known words count.

A line `Changes: {...}` of the text has other values for the core, the channel, the gNB and the UEs, as `./lab preset --change` takes them. Here each value
must have the form of FIELDS; the run asks the Lab whether they fit together, before it starts anything."""
from __future__ import annotations

import json
import re
import subprocess
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).parent.parent
OPEN = (HERE / 'presets.txt').read_text().splitlines()  # `<preset> <core>`: the systems that everyone can start
MOST = 16  # operations
NAME, POLICY = r'([A-Za-z0-9]([A-Za-z0-9-]{0,30}[A-Za-z0-9])?)', ('not_needed', 'preferred', 'required')
FLAG, PCI, SECOND = (True, False), range(1008), {'du': (2, 1), 'xn': (3, 1), 'ng': (3, 1), 'three': (2, 1, 3)}  # the cells to which UE 1 goes
# A text with this form, a whole number in this range, or one of these values. A list: any of them.
FIELDS = {'core': {'mcc': r'[0-9]{3}', 'mnc': r'[0-9]{2,3}', 'tac': range(1, 1 << 24), 'sst': range(1, 256), 'dnn': NAME, 'dnn2': NAME + '?', 'ambr_dl': range(1, 10001), 'ambr_ul': range(1, 10001),
                   'up_integrity': POLICY, 'up_ciphering': POLICY, 'inactive': (True, False)},
          'phy': {'layers': (1, 2, 4), 'ul_layers': (1, 2), 'snr_db': range(51), 'delay_us': range(6), 'tdl': ('', 'A', 'B', 'C', 'D', 'E'), 'delay_spread_ns': range(1, 1001),
                  'doppler_hz': range(301), 'correlation': ('none', 'low', 'medium', 'medium-a', 'high')},
          'ran': {'band': (1, 3, 78), 'bandwidth_mhz': range(5, 101), 'arfcn': [(None,), range(3279166)], 'gscn': [(None,), range(2, 26640)], 'ssb_periodicity_ms': (5, 10, 20, 40, 80, 160), 'ssb_index': range(8),
                  'prach_config_index': [(None,), range(263)], 'prach_root': range(838), 'cells': ('one', *SECOND), 'pci': PCI, 'du2_pci': PCI, 'gnb2_pci': PCI, 'tdd': ('7d2u', '4ul', '5+5', '10+10'),
                  'dl_256qam': FLAG, 'ul_256qam': FLAG, 'link_adaptation': FLAG, 'drb_rlc_um': FLAG, 'rohc': FLAG, 'integrity_algorithms': ('', 'nia1', 'nia2', 'nia2,nia1'),
                  'ciphering_algorithms': ('', 'nea1', 'nea2', 'nea2,nea1'), 'max_pdu_sessions': range(1, 5)},
          'other': {'cell': r'[A-Z0-9-]{0,20}', 'pci': PCI, 'simulator': ('', 'nrforge', 'oai'), 'channel': r'[A-Z0-9-]{0,20}', 'integrity': ('nia1', 'nia2'), 'ciphering': ('nea0', 'nea1', 'nea2'), 'up_integrity': FLAG},
          'ue': {'msin': r'[0-9]{9,10}', 'wrong_key': (True, False)}}
USERS = 8
REFUSED = 'refused.json'  # in the home directory of the run: why the Lab does not start it
ASK = '''import json, sys
from nrlab import custom_presets
from nrlab.config import load_local
preset, core = sys.argv[1].split()
print(json.dumps(custom_presets.refusals(preset, core, json.loads(sys.argv[2]), json.loads(sys.argv[3]), load_local())))
'''


@lru_cache(1)
def load() -> dict[str, dict]:
    """What tools/build.py has written: each preset with each core with which it was tried."""
    return {f"{one['id']} {one['core']}": one for one in json.loads((HERE / 'docs/state.json').read_text())['presets']}


def allowed(done: list[str], able: list[str]) -> list[str]:
    """The operations that make sense after those of `done`. The page has the same rules in web/custom.js."""
    if not done:
        return ['access']
    if len(done) == MOST:
        return []
    since = done[len(done) - done[::-1].index('reconnect'):] if 'reconnect' in done else done
    second = 'session-2' in since or 'session-2' not in able  # a UE of OAI has both sessions from the start
    cell = next((code for code in reversed(done) if code.startswith('handover-')), 'handover-1')
    return [code for code in able if code != 'access' and code != cell and (code != 'page' or done[-1] == 'idle') and (code != 'idle' or done[-1] != 'idle')
            and not (code.startswith('handover-') and done[-1] == 'idle') and (not code.endswith('-2') or code == 'handover-2' or second != (code == 'session-2'))]


def fits(value: object, form: object) -> bool:
    if isinstance(form, list):
        return any(fits(value, one) for one in form)
    if isinstance(form, str):
        return isinstance(value, str) and re.fullmatch(form, value) is not None
    if isinstance(form, range):
        return type(value) is int and value in form
    return any(type(value) is type(one) and value == one for one in form)


def changes(body: str) -> dict | None:
    """The changes in the text of a request, {} without any; None if they are not of the form that the page writes."""
    lines = [line.strip() for line in body.splitlines() if line.startswith('Changes:')]
    if not lines:
        return {}
    try:
        found = json.loads(lines[0].removeprefix('Changes:')) if len(lines) == 1 and len(lines[0]) < 2000 else None
    except (ValueError, RecursionError):
        return None
    if not isinstance(found, dict) or set(found) - {'core', 'phy', 'ran', 'other', 'ues'}:
        return None
    for name in {'core', 'phy', 'ran', 'other'} & set(found):
        if not isinstance(found[name], dict) or not all(key in FIELDS[name] and fits(value, FIELDS[name][key]) for key, value in found[name].items()):
            return None
    ues = found.get('ues', [{'msin': '0000000001', 'wrong_key': False}])
    if not isinstance(ues, list) or not 1 <= len(ues) <= USERS or not all(isinstance(ue, dict) and set(ue) == set(FIELDS['ue']) and all(fits(ue[key], form) for key, form in FIELDS['ue'].items()) for ue in ues):
        return None
    return found


def able(one: dict, changed: dict) -> list[str]:
    """The operations of a preset with these changes: those in a second data network and the handovers only if there is one to go to."""
    second = ['session-2'] * (not one['pair'].endswith('+oai')) + ['ping-ul-2', 'ping-dl-2']
    found = [code for code in one['able'] if code not in second]
    if changed.get('core', {}).get('dnn2', one['form']['core']['dnn2']):
        found[3:3] = second  # after access and the first pings
    if one['form']['ran']:
        found = [code for code in found if not code.startswith('handover-')]
        at = found.index('idle')
        found[at:at] = [f'handover-{n}' for n in SECOND.get(changed.get('ran', {}).get('cells', one['form']['ran']['cells']), ())]
    return found


def read(title: str, body: str = '') -> tuple[str, list[str], dict] | None:
    """(`<preset> <core>`, the operations, the changes), if this is exactly a request for a system that is open."""
    name, colon, codes = title.removeprefix('System ').partition(': ')
    if not title.startswith('System ') or not colon or name not in OPEN or name not in load():
        return None
    if (changed := changes(body)) is None:
        return None
    done: list[str] = []
    for code in codes.split(' '):
        if code not in allowed(done, able(load()[name], changed)):
            return None
        done.append(code)
    return name, done, changed


def command(name: str, codes: list[str], changed: dict) -> list[str]:
    preset, core = name.split(' ')
    return ['/usr/bin/python3', './lab', 'preset', preset, '--core', core, *(['--do', *codes] if codes else []), *(['--change', json.dumps(changed)] if changed else [])]


def verdict(run: Path) -> str:
    """PASS: every operation was done and worked. Nothing if the system was stopped from outside."""
    data = json.loads((run / 'run.json').read_text())
    try:
        done = json.loads((run / 'live.json').read_text())['replay']['state'] == 'DONE'
    except (OSError, ValueError, KeyError, TypeError):
        done = False
    return 'PASS' if data['state'] == 'DONE' and done else 'FAIL' if data['state'] in ('DONE', 'FAIL') else ''


def start(name: str, codes: list[str], changed: dict, log) -> None:
    if changed:
        why = json.loads(subprocess.run(['/usr/bin/python3', '-c', ASK, name, json.dumps(codes), json.dumps(changed)], cwd=Path.home() / 'lab', stdout=subprocess.PIPE, stderr=log, text=True, check=True).stdout)
        if why:
            (Path.home() / REFUSED).write_text(json.dumps(why))
            return
    subprocess.run(command(name, codes, changed), cwd=Path.home() / 'lab', stdout=log, stderr=log)
