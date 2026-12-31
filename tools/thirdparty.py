"""The third-party software of a case on a computer of GitHub: python3 tools/thirdparty.py key|install NAME ...

GitHub keeps what was built in its cache, for the runs of this repository only; nothing of it is offered for download."""
from __future__ import annotations

import hashlib
import os
import platform
import subprocess
import sys
from pathlib import Path

LAB = Path.home() / 'lab'


def key(names: list[str], installer: bytes, processor: str, kernel: str) -> str:
    """OAI and OCUDU are built for the processor they are built on, the module of free5GC for the kernel."""
    parts = [installer]
    if {'oai', 'ocudu'} & set(names):
        parts.append(processor.encode())
    if 'free5gc' in names:
        parts.append(kernel.encode())
    return f"thirdparty-{'-'.join(sorted(names))}-{hashlib.sha256(b'|'.join(parts)).hexdigest()[:16]}"


def flags() -> str:
    return next((' '.join(sorted(line.split(':', 1)[1].split())) for line in Path('/proc/cpuinfo').read_text().splitlines() if line.startswith('flags')), '')


def install(names: list[str]) -> None:
    sys.path.insert(0, str(LAB))
    from nrlab import thirdparty
    from nrlab.config import load_local
    local = load_local()
    thirdparty.install_packages(names, lambda: True, print)  # also when the programs come from the cache
    thirdparty.install(names, local, lambda: True, print)
    if 'free5gc' in names:
        subprocess.run(thirdparty.load_command(local), shell=True, check=True)


if __name__ == '__main__':
    action, *products = sys.argv[1:]
    if action == 'key':
        with open(os.environ['GITHUB_OUTPUT'], 'a') as out:
            out.write(f"key={key(products, (LAB / 'nrlab/thirdparty.py').read_bytes(), flags(), platform.release())}\n")
    else:
        install(products)
