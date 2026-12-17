"""Preserve ELF dependencies before apt autoremove, then detect broken links.

Linux image build only. No application settings, secrets, network or model access.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
from typing import Callable

ROOTS = (Path('/opt/pintig-r/library'), Path('/usr/local/lib/R'), Path('/opt/venv'))
PACKAGE = re.compile(r'^[a-z0-9][a-z0-9+.-]*(?::[a-z0-9][a-z0-9-]*)?$')


def parse_ldd(output: str) -> set[str]:
    if re.search(r'=>\s+not found', output):
        raise RuntimeError('Unresolved shared library:\n' + output)
    return set(re.findall(r'(?:=>\s+|^\s*)(/[^\s]+)', output, re.MULTILINE))


def library_query_paths(library: str) -> set[str]:
    """Return lexical, canonical, and merged-/usr aliases for an ELF library."""
    source = PurePosixPath(library)
    if not source.is_absolute():
        raise RuntimeError(f'Expected an absolute shared-library path: {library}')
    if not os.path.exists(library):
        raise RuntimeError(f'ldd reported a missing shared-library path: {library}')
    try:
        canonical = PurePosixPath(os.path.realpath(library))
    except OSError as exc:
        raise RuntimeError(f'ldd reported a missing shared-library path: {library}') from exc

    paths = {str(source), str(canonical)}
    for candidate in tuple(paths):
        if candidate.startswith(('/lib/', '/bin/')):
            paths.add('/usr' + candidate)
        elif candidate.startswith(('/usr/lib/', '/usr/bin/')):
            paths.add(candidate[4:])
        elif candidate.startswith('/lib64/'):
            paths.add('/usr' + candidate)
        elif candidate.startswith('/usr/lib64/'):
            paths.add(candidate[4:])
    return paths


def parse_dpkg_owners(output: str) -> set[str]:
    """Parse dpkg-query -S, skipping diversion metadata and invalid owners.

    dpkg-query may emit records such as ``diversion by libc6 from: /path``
    alongside package ownership records. A real owner prefix can contain one
    or more comma-separated, architecture-qualified package names.
    """
    owners: set[str] = set()
    for raw_line in output.splitlines():
        line = raw_line.strip()
        if not line or line.startswith('diversion by '):
            continue
        owner_field, separator, owned_path = line.rpartition(': ')
        if not separator or not owned_path.startswith('/'):
            continue
        candidates = [item.strip() for item in owner_field.split(',')]
        if candidates and all(PACKAGE.fullmatch(item) for item in candidates):
            owners.update(candidates)
    return owners


def parse_installed_packages(output: str) -> set[str]:
    """Parse dpkg-query's binary-package and status fields."""
    installed: set[str] = set()
    for line in output.splitlines():
        package, separator, status = line.partition('\t')
        package = package.strip()
        if separator and status.strip() == 'installed' and PACKAGE.fullmatch(package):
            installed.add(package)
    return installed


def find_installed_owners(libraries: set[str], run: Callable = subprocess.run) -> set[str]:
    candidates: set[str] = set()
    for library in sorted(libraries):
        for spelling in sorted(library_query_paths(library)):
            result = run(['dpkg-query', '-S', spelling], text=True, capture_output=True)
            if result.returncode not in (0, 1):
                raise RuntimeError(f'dpkg-query failed while looking up runtime library: {spelling}')
            candidates.update(parse_dpkg_owners(result.stdout))

    if not candidates:
        raise RuntimeError('Could not determine any dpkg owners for runtime libraries.')

    result = run(
        ['dpkg-query', '-W', '-f=${binary:Package}\\t${db:Status-Status}\\n'],
        text=True,
        capture_output=True,
        check=True,
    )
    installed = parse_installed_packages(result.stdout)
    verified = candidates & installed
    if not verified:
        raise RuntimeError('dpkg-query found no runtime-library owners that are installed.')
    return verified


def mark_runtime_packages(libraries: set[str], run: Callable = subprocess.run) -> set[str]:
    packages = find_installed_owners(libraries, run=run)
    run(['apt-mark', 'manual', *sorted(packages)], check=True)
    return packages


def verify(retain: bool = False) -> None:
    env = {**os.environ, 'LD_LIBRARY_PATH': '/usr/local/lib/R/lib:' + os.environ.get('LD_LIBRARY_PATH', '')}
    files = {p.resolve() for root in ROOTS for p in root.rglob('*') if p.is_file() and '.so' in p.name}
    files.update((Path('/opt/venv/bin/python').resolve(), Path('/usr/local/lib/R/bin/exec/R')))
    libraries: set[str] = set()
    for file in sorted(files):
        result = subprocess.run(['ldd', str(file)], text=True, capture_output=True, env=env)
        if result.returncode:
            raise RuntimeError(f'ldd failed for runtime object: {file}')
        libraries.update(parse_ldd(result.stdout))
    if retain:
        mark_runtime_packages(libraries)
    print(f'Checked {len(files)} runtime ELF objects; no unresolved shared libraries.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--retain', action='store_true')
    verify(parser.parse_args().retain)
