from __future__ import annotations

import csv
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

from backend.deployment.verify_shared_libraries import (
    library_query_paths,
    mark_runtime_packages,
    parse_dpkg_owners,
    parse_installed_packages,
    parse_ldd,
)

ROOT = Path(__file__).resolve().parents[2]


class RuntimeProvisioningTest(unittest.TestCase):
    def test_missing_shared_libraries_fail(self):
        with self.assertRaises(RuntimeError):
            parse_ldd('libgomp.so.1 => not found\n')
        with self.assertRaises(RuntimeError):
            parse_ldd('libuv.so.1 => not found\n')

    def test_runtime_dependencies_include_dynamic_loader(self):
        output = '\tlibgomp.so.1 => /lib/x86_64-linux-gnu/libgomp.so.1 (0x1234)\n\t/lib64/ld-linux-x86-64.so.2 (0x5678)\n'
        self.assertEqual(parse_ldd(output), {'/lib/x86_64-linux-gnu/libgomp.so.1', '/lib64/ld-linux-x86-64.so.2'})

    def test_dpkg_diversions_architectures_and_multiple_owners_are_parsed(self):
        output = (
            'diversion by libc6 from: /lib/x86_64-linux-gnu/libc.so.6\n'
            'diversion by libc6 to: /lib/x86_64-linux-gnu/libc.so.6\n'
            'diversion by libreadline8t64 from: /lib/x86_64-linux-gnu/libreadline.so.8\n'
            'diversion by libreadline8t64 to: /lib/x86_64-linux-gnu/libreadline.so.8\n'
            'libc6:amd64: /usr/lib/x86_64-linux-gnu/libc.so.6\n'
            'libc6:amd64, libc6:i386: /usr/share/doc/libc6/copyright\n'
        )
        self.assertEqual(parse_dpkg_owners(output), {'libc6:amd64', 'libc6:i386'})

    def test_only_verified_installed_owners_are_marked_manual(self):
        library = '/usr/lib/x86_64-linux-gnu/libc.so.6'
        calls = []

        def fake_run(command, **kwargs):
            calls.append(command)
            if command[:2] == ['dpkg-query', '-S']:
                output = (
                    'diversion by libc6 from: /lib/x86_64-linux-gnu/libc.so.6\n'
                    'diversion by libc6 to: /lib/x86_64-linux-gnu/libc.so.6\n'
                    f'libc6:amd64: {library}\n'
                    f'not-installed:amd64: {library}\n'
                )
                return subprocess.CompletedProcess(command, 0, output, '')
            if command[:2] == ['dpkg-query', '-W']:
                return subprocess.CompletedProcess(
                    command, 0, 'libc6:amd64\tinstalled\nnot-installed:amd64\tconfig-files\n', ''
                )
            if command[:2] == ['apt-mark', 'manual']:
                return subprocess.CompletedProcess(command, 0, '', '')
            self.fail(f'unexpected command: {command}')

        with patch('backend.deployment.verify_shared_libraries.os.path.exists', return_value=True), \
             patch('backend.deployment.verify_shared_libraries.os.path.realpath', side_effect=lambda path: path):
            packages = mark_runtime_packages({library}, run=fake_run)
        self.assertEqual(packages, {'libc6:amd64'})
        apt_mark = next(command for command in calls if command[:2] == ['apt-mark', 'manual'])
        self.assertEqual(apt_mark, ['apt-mark', 'manual', 'libc6:amd64'])
        self.assertFalse(any('diversion by' in item for item in apt_mark))

    def test_symbolic_link_owner_lookup_includes_target(self):
        alias = '/opt/pintig/libalias.so.1'
        target = '/opt/pintig/libtarget.so.1'
        with patch('backend.deployment.verify_shared_libraries.os.path.exists', return_value=True), \
             patch('backend.deployment.verify_shared_libraries.os.path.realpath', return_value=target):
            self.assertEqual(library_query_paths(alias), {alias, target})

    def test_merged_usr_lookup_covers_both_symlink_spellings(self):
        alias = '/lib/x86_64-linux-gnu/libexample.so.1'
        target = '/usr/lib/x86_64-linux-gnu/libexample.so.1'
        with patch('backend.deployment.verify_shared_libraries.os.path.exists', return_value=True), \
             patch('backend.deployment.verify_shared_libraries.os.path.realpath', return_value=target):
            self.assertEqual(library_query_paths(alias), {alias, target})

    def test_installed_package_parser_excludes_residual_configs(self):
        self.assertEqual(
            parse_installed_packages('libc6:amd64\tinstalled\nold-package\tconfig-files\n'),
            {'libc6:amd64'},
        )

    def test_tcl_tk_runtime_libraries_are_installed_for_rocker_r(self):
        dockerfile = (ROOT / 'Dockerfile').read_text()
        install = dockerfile.split('RUN apt-get update', 1)[1].split('    && Rscript', 1)[0]
        cleanup = dockerfile.split('apt-get purge -y --auto-remove', 1)[1].split('&&', 1)[0]
        self.assertIn('libtcl8.6', install)
        self.assertIn('libtk8.6', install)
        self.assertNotIn('libtcl8.6', cleanup)
        self.assertNotIn('libtk8.6', cleanup)

    def test_lock_is_complete_ordered_and_hash_pinned(self):
        with (ROOT / 'backend/deployment/r-packages.lock').open() as stream:
            rows = list(csv.DictReader(stream, delimiter='\t'))
        seen = {}
        for row in rows:
            self.assertNotIn(row['Package'], seen)
            self.assertRegex(row['SHA256'], r'^[a-f0-9]{64}$')
            for dependency in filter(None, row['Dependencies'].split(',')):
                self.assertIn(dependency, seen, f"Missing or late dependency of {row['Package']}")
            seen[row['Package']] = row['Version']
        self.assertEqual(seen['randomForestSRC'], '3.9.0')
        self.assertEqual(seen['jsonlite'], '2.0.0')
        for name in ('fs', 'sass', 'bslib', 'rmarkdown', 'htmlwidgets', 'visNetwork', 'DiagrammeR', 'igraph', 'stringi', 'Matrix'):
            self.assertIn(name, seen)

    def test_python_runtime_lock_is_exact_and_docker_layers_are_cacheable(self):
        lock = (ROOT / 'backend/requirements.lock').read_text().splitlines()
        self.assertTrue(lock)
        self.assertTrue(all('==' in line and not line.startswith('#') for line in lock))
        self.assertEqual(len(lock), len(set(line.split('==', 1)[0].lower() for line in lock)))
        self.assertIn('httpx2==2.18.1', lock)
        self.assertIn('httpcore2==2.18.1', lock)
        self.assertIn('truststore==0.10.5', lock)

        dockerfile = (ROOT / 'Dockerfile').read_text()
        r_copy = dockerfile.index('COPY backend/deployment/install_r_dependencies.R')
        r_install = dockerfile.index('RUN Rscript --vanilla /opt/pintig-r/install_r_dependencies.R')
        python_copy = dockerfile.index('COPY backend/requirements.lock')
        python_install = dockerfile.index('pip install --no-cache-dir -r /app/backend/requirements.lock')
        verifier_copy = dockerfile.index('COPY backend/deployment/verify_shared_libraries.py')
        verifier_run = dockerfile.index('verify_shared_libraries.py --retain')
        app_copy = dockerfile.index('COPY backend/app ./backend/app')
        self.assertLess(r_copy, r_install)
        self.assertLess(r_install, python_copy)
        self.assertLess(python_install, verifier_copy)
        self.assertLess(verifier_copy, verifier_run)
        self.assertLess(verifier_run, app_copy)

        workflow = (ROOT / '.github/workflows/verify-staging-docker.yml').read_text()
        self.assertIn('PINTIG_INFERENCE_MODE=disabled', workflow)
        self.assertIn('--memory=512m --memory-swap=512m', workflow)
        self.assertIn('test_local_research_api.py', workflow)
        self.assertNotIn('backend.app.model_provisioning', workflow)
        entrypoint = (ROOT / 'docker-entrypoint.sh').read_text()
        self.assertIn('if [ "$inference_mode" = "live" ]', entrypoint)
        self.assertIn('python -m backend.app.model_provisioning', entrypoint)

    def test_linux_shell_entrypoint_has_lf_in_git(self):
        # On Windows the checkout can have CRLF; .gitattributes must normalize
        # the committed shell file so Linux's shebang remains executable.
        attrs = (ROOT / '.gitattributes').read_text()
        self.assertRegex(attrs, r'(?m)^\*\.sh text eol=lf$')
        committed = subprocess.check_output(['git', 'show', 'HEAD:docker-entrypoint.sh'], cwd=ROOT)
        self.assertNotIn(b'\r\n', committed)
