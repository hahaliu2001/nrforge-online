"""A system with a preset of NRForge-Lab: `System <preset> <core>: <operations>`, the title of a request. Only known words count."""
from __future__ import annotations

import json
import subprocess
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).parent.parent
OPEN = (HERE / 'presets.txt').read_text().splitlines()  # `<preset> <core>`: the systems that everyone can start
MOST = 16  # operations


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


def read(title: str) -> tuple[str, list[str]] | None:
    """(`<preset> <core>`, the operations), if the title is exactly a request for a system that is open."""
    name, colon, codes = title.removeprefix('System ').partition(': ')
    if not title.startswith('System ') or not colon or name not in OPEN or name not in load():
        return None
    done: list[str] = []
    for code in codes.split(' '):
        if code not in allowed(done, load()[name]['able']):
            return None
        done.append(code)
    return name, done


def command(name: str, codes: list[str]) -> list[str]:
    preset, core = name.split(' ')
    return ['/usr/bin/python3', './lab', 'preset', preset, '--core', core, *(['--do', *codes] if codes else [])]


def verdict(run: Path) -> str:
    """PASS: every operation was done and worked. Nothing if the system was stopped from outside."""
    data = json.loads((run / 'run.json').read_text())
    try:
        done = json.loads((run / 'live.json').read_text())['replay']['state'] == 'DONE'
    except (OSError, ValueError, KeyError, TypeError):
        done = False
    return 'PASS' if data['state'] == 'DONE' and done else 'FAIL' if data['state'] in ('DONE', 'FAIL') else ''


def start(name: str, codes: list[str], log) -> None:
    subprocess.run(command(name, codes), cwd=Path.home() / 'lab', stdout=log, stderr=log)
