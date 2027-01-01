"""Cases tried on computers of GitHub, in 8 parts that take about the same time; see .github/workflows/trial.yml."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

PARTS = 8


def load() -> dict[str, dict]:
    """The cases of the page that can run at all; one of ours with another core has the time of the original."""
    state = json.loads((Path(__file__).parent.parent / 'docs/state.json').read_text())
    every = {c['id']: c for c in state['cases']}
    return {i: every.get(c['base'], {}) | c for i, c in every.items() if not c['unable']}


def split(text: str, cases: dict[str, dict]) -> list[list[str]]:
    text = text.strip()
    if text == 'simulated':
        wanted = [i for i, c in cases.items() if not c['thirdparty'] and 'phy' not in c['uses']]
    elif text and set(text.split('+')) <= {p for c in cases.values() for p in c['thirdparty']}:
        wanted = [i for i, c in cases.items() if set(c['thirdparty']) == set(text.split('+')) and not c['known']]
    else:
        wanted = list(dict.fromkeys(text.split()))
    if unknown := [i for i in wanted if i not in cases]:
        sys.exit(f"No such case: {', '.join(unknown)}")
    parts: list[list[str]] = [[] for _ in range(PARTS)]
    for i in sorted(wanted, key=lambda i: -cases[i]['seconds']):  # the longest first, each to the part with the least time
        min(parts, key=lambda p: sum(cases[k]['seconds'] for k in p)).append(i)
    return parts


def choose() -> None:
    cases = load()
    part = split(os.environ['CASES'], cases)[int(os.environ['PART'])]
    with open(os.environ['GITHUB_OUTPUT'], 'a') as out:
        out.write(f"cases={' '.join(part)}\nproducts={' '.join(sorted({p for i in part for p in cases[i]['thirdparty']}))}\n")


def run() -> None:
    lines = []
    for case in os.environ['CASES'].split():
        start = time.time()
        with (Path.home() / 'run.txt').open('a') as log:
            subprocess.run(['/usr/bin/python3', './lab', 'run', case], cwd=Path.home() / 'lab', stdout=log, stderr=log)
        found = sorted(Path.home().glob(f'nrforge-lab/runs/*-{case}/run.json'))
        data = json.loads(found[-1].read_text()) if found else {'state': 'NOT RUN'}
        found = [f"{data['state']:8} {case} {time.time() - start:.0f} s"]
        if data['state'] != 'PASS':  # what the page shows of a result, too
            found += [f"    - {c['text']}" for c in data.get('checks', []) if c['status'] == 'FAIL'] + [f'    - {p}' for p in data.get('problems', [])]
        print('\n'.join(found), flush=True)
        lines += found
    with open(os.environ['GITHUB_STEP_SUMMARY'], 'a') as out:
        out.write('```\n' + '\n'.join(lines) + '\n```\n')


if __name__ == '__main__':
    {'choose': choose, 'run': run}[sys.argv[1]]()
