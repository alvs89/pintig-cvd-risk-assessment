"""Preserve ELF dependencies before apt autoremove, then detect broken links.

Linux image build only. No application settings, secrets, network or model access.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import re
import subprocess

ROOTS = (Path('/opt/pintig-r/library'), Path('/usr/local/lib/R'), Path('/opt/venv'))


def parse_ldd(output: str) -> set[str]:
    if re.search(r'=>\s+not found', output):
        raise RuntimeError('Unresolved shared library:\n' + output)
    return set(re.findall(r'(?:=>\s+|^\s*)(/[^\s]+)', output, re.MULTILINE))


def verify(retain: bool = False) -> None:
    env = {**os.environ, 'LD_LIBRARY_PATH': '/usr/local/lib/R/lib:' + os.environ.get('LD_LIBRARY_PATH', '')}
    files = {p.resolve() for root in ROOTS for p in root.rglob('*') if p.is_file() and ('.so' in p.name)}
    files.update((Path('/opt/venv/bin/python').resolve(), Path('/usr/local/lib/R/bin/exec/R')))
    libraries: set[str] = set()
    for file in sorted(files):
        result = subprocess.run(['ldd', str(file)], text=True, capture_output=True, env=env)
        if result.returncode:
            raise RuntimeError(f'ldd failed for runtime object: {file}')
        libraries.update(parse_ldd(result.stdout))
    if retain:
        packages: set[str] = set()
        for library in sorted(libraries):
            # Merged-/usr systems may record either spelling in dpkg's database.
            paths = {library, str(Path(library).resolve())}
            if library.startswith('/lib/'):
                paths.add('/usr' + library)
            for spelling in paths:
                owner = subprocess.run(['dpkg-query', '-S', spelling], text=True, capture_output=True)
                if owner.returncode == 0:
                    packages.update(line.split(': ', 1)[0] for line in owner.stdout.splitlines())
        if not packages:
            raise RuntimeError('Could not determine runtime library package ownership.')
        subprocess.run(['apt-mark', 'manual', *sorted(packages)], check=True)
    print(f'Checked {len(files)} runtime ELF objects; no unresolved shared libraries.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--retain', action='store_true')
    verify(parser.parse_args().retain)
