"""Publish the results of `./lab regression`: the captures go to the releases, the results into the site.

    python3 tools/publish.py RESULTS LAB     RESULTS: the directory `results` of the regression; LAB: a clean checkout of NRForge-Lab as it is at GitHub

It uploads only what is new, builds and tests the site, and shows what to commit. It does not push.
"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import captures

HERE = Path(__file__).parent.parent


def whole(results: Path, to: Path) -> int:
    """Copies the pairs that belong together: a regression may be writing another one just now."""
    count = 0
    for file in results.glob('*.json'):
        archive = file.with_suffix('.zip')
        if archive.is_file() and archive.stat().st_size == json.loads(file.read_text())['size']:
            shutil.copy(file, to)
            shutil.copy(archive, to)
            count += 1
    return count


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    results, lab = Path(sys.argv[1]), Path(sys.argv[2])
    with tempfile.TemporaryDirectory(dir=results.parent) as there:
        print(whole(results, Path(there)), 'results')
        captures.upload(Path(there))
        captures.take(Path(there))
    subprocess.run([sys.executable, HERE / 'tools/build.py', lab], check=True)
    subprocess.run([sys.executable, HERE / 'tests/test_request.py'], check=True)
    subprocess.run(['git', 'status', '--short', '--', '.', ':!docs', ':!results'], cwd=HERE, check=True)
