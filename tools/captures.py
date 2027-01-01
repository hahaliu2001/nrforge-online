"""A result of each case that is there already, with its capture, so that nobody has to run the case to see it.

results/<case>.json has the verdict and the checks, and goes into the site. The captures are too large for it: they are files of the releases
RELEASES of this repository, `<case>.zip`. Both come from the same run. The name of a preset with a core is `system-<preset>-<core>`.

    captures.py pack RUN TO [LAB]   the zip and the result of one run of the Lab
    captures.py system 'ID CORE' RUN TO LAB     the same of a preset with all that is done to try it
    captures.py upload FROM         the zips to the releases, in the job `keep` of trial.yml, or by the owner
    captures.py take FROM           the results of packed runs to results/
    captures.py fetch TRIAL         the results of a trial to results/, when its captures are in the releases
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).parent.parent
RESULTS = HERE / 'results'
REPO = 'hahaliu2001/nrforge-online'
LARGEST = 2 * 1000 ** 3  # GitHub takes files below 2 GiB


def named(system: str) -> str:
    return f"system-{system.replace(' ', '-')}"


def release(case: dict) -> str:
    """A release can have 1000 files."""
    return f"captures-{'interop-' + case['core'] if case['thirdparty'] else 'nrforge'}"


def cases() -> dict[str, dict]:
    return {c['id']: c for c in json.loads((HERE / 'docs/state.json').read_text())['cases']}


def clean(text: str) -> str:
    return re.sub(r'/(home|tmp|root)/\S+', '<path>', ' '.join(text.split()))[:300]


def pack(run: Path, to: Path, lab: Path = Path.home() / 'lab') -> bool:
    """Only a result that says something about the case: it passed, or it failed for a reason that the page tells."""
    data, every = json.loads((run / 'run.json').read_text()), cases()
    case = every.get(data['case'])
    if not case or data['state'] != 'PASS' and not (data['state'] == 'FAIL' and case['known']):
        return False
    return keep(run, data, case['id'], to, lab)


def pack_system(system: str, run: Path, to: Path, lab: Path) -> bool:
    import systems
    data = json.loads((run / 'run.json').read_text()) | {'case': named(system), 'state': systems.verdict(run)}
    data['checks'] = [c for c in data.get('checks', []) if c['status'] != 'INFO']
    return data['state'] == 'PASS' and keep(run, data, data['case'], to, lab)


def keep(run: Path, data: dict, name: str, to: Path, lab: Path) -> bool:
    import request
    to.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=to) as there:
        found = Path(there) / 'capture'
        there_are = [name for name in data.get('pcap', []) if (run / name).is_file()]
        request.captures(run, ['all.pcap'] if 'all.pcap' in there_are else there_are, found, lab)  # the first one has all the others
        if not any(found.iterdir()):
            return False
        file = to / f'{name}.zip'
        with zipfile.ZipFile(file, 'w', zipfile.ZIP_DEFLATED) as archive:
            for capture in sorted(found.iterdir()):
                archive.write(capture, capture.name)
    if file.stat().st_size >= LARGEST:
        file.unlink()
        return False
    checks = [{'status': c['status'], 'text': clean(c['text'])} for c in data.get('checks', [])[:150]]
    result = {k: data[k] for k in ('case', 'state', 'started', 'seconds', 'thirdparty') if k in data} | {
        'combo': {k: data['combo'][k] for k in ('name', 'ran', 'phy', 'fivegc')}, 'size': file.stat().st_size, 'checks': checks, 'problems': [clean(p) for p in data.get('problems', [])]}
    (to / f'{name}.json').write_text(json.dumps(result, ensure_ascii=False, separators=(',', ':')) + '\n')
    return True


def upload(files: Path) -> None:
    every, groups = cases(), {}
    for file in sorted(files.rglob('*.zip')):
        groups.setdefault('captures-systems' if file.stem.startswith('system-') else release(every[file.stem]), []).append(str(file))
    for tag, names in groups.items():
        if subprocess.run(['gh', 'release', 'view', tag, '--repo', REPO], capture_output=True).returncode:
            subprocess.run(['gh', 'release', 'create', tag, '--repo', REPO, '--latest=false', '--title', tag.replace('-', ' ').capitalize(),
                            '--notes', 'The capture of one run of each case. The page of the case has the result and the link.'], check=True)
        there = json.loads(subprocess.run(['gh', 'api', f"repos/{REPO}/releases/tags/{tag}"], capture_output=True, text=True, check=True).stdout)['id']
        pages = subprocess.run(['gh', 'api', '--paginate', f'repos/{REPO}/releases/{there}/assets?per_page=100', '--jq', '.[]|[.name,.digest]|@tsv'], capture_output=True, text=True, check=True).stdout
        same = dict(line.split('\t') for line in pages.splitlines())
        names = [name for name in names if same.get(Path(name).name) != 'sha256:' + hashlib.sha256(Path(name).read_bytes()).hexdigest()]
        for i in range(0, len(names), 20):
            subprocess.run(['gh', 'release', 'upload', tag, *names[i:i + 20], '--repo', REPO, '--clobber'], check=True)
        print(f'{tag}: {len(names)}')


def fetch(trial: str) -> None:
    with tempfile.TemporaryDirectory() as there:
        subprocess.run(['gh', 'run', 'download', trial, '--repo', REPO, '--pattern', 'results-*', '--dir', there], check=True)
        print(take(Path(there)))


def take(files: Path) -> int:
    RESULTS.mkdir(exist_ok=True)
    found = list(files.rglob('*.json'))
    for file in found:
        (RESULTS / file.name).write_bytes(file.read_bytes())
    return len(found)


if __name__ == '__main__':
    match sys.argv[1:]:
        case ['pack', run, to, *lab]:
            print('kept' if pack(Path(run), Path(to), *map(Path, lab)) else 'not kept')
        case ['system', system, run, to, lab]:
            print('kept' if pack_system(system, Path(run), Path(to), Path(lab)) else 'not kept')
        case ['upload', files]:
            upload(Path(files))
        case ['take', files]:
            print(take(Path(files)))
        case ['fetch', trial]:
            fetch(trial)
        case _:
            sys.exit(__doc__)
