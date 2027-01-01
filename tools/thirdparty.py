"""The third-party software of a case on a computer of GitHub: python3 tools/thirdparty.py key|install NAME ...

The Lab takes the programs from the private release. OAI is not there, since it is always built for the processor at hand:
GitHub keeps it in its cache, for the runs of this repository only. Nothing of this is offered for download."""
from __future__ import annotations

import hashlib
import os
import subprocess
import sys
from pathlib import Path

LAB = Path.home() / 'lab'


def key(names: list[str], installer: bytes, processor: str) -> str:
    """Nothing if there is nothing to keep."""
    return f'oai-{hashlib.sha256(installer + processor.encode()).hexdigest()[:16]}' if 'oai' in names else ''


def flags() -> str:
    return next((' '.join(sorted(line.split(':', 1)[1].split())) for line in Path('/proc/cpuinfo').read_text().splitlines() if line.startswith('flags')), '')


def install(names: list[str]) -> None:
    sys.path.insert(0, str(LAB))
    from nrlab import thirdparty
    from nrlab.config import load_local
    local = load_local()
    thirdparty.install_packages(names, lambda: True, print)  # also when OAI comes from the cache
    thirdparty.install(names, local, lambda: True, print)
    if 'free5gc' in names:
        subprocess.run(thirdparty.load_command(local), shell=True, check=True)


if __name__ == '__main__':
    action, *products = sys.argv[1:]
    if action == 'key':
        sys.path.insert(0, str(LAB))
        from nrlab.thirdparty import CATALOG, SIMDE
        with open(os.environ['GITHUB_OUTPUT'], 'a') as out:
            out.write(f"key={key(products, repr((CATALOG['oai'], SIMDE)).encode(), flags())}\n")
    else:
        install(products)
