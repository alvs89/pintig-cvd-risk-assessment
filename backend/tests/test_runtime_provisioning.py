from __future__ import annotations

import csv
from pathlib import Path
import subprocess
import unittest

from backend.deployment.verify_shared_libraries import parse_ldd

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

    def test_linux_shell_entrypoint_has_lf_in_git(self):
        # On Windows the checkout can have CRLF; .gitattributes must normalize
        # the committed shell file so Linux's shebang remains executable.
        attrs = (ROOT / '.gitattributes').read_text()
        self.assertRegex(attrs, r'(?m)^\*\.sh text eol=lf$')
        committed = subprocess.check_output(['git', 'show', 'HEAD:docker-entrypoint.sh'], cwd=ROOT)
        self.assertNotIn(b'\r\n', committed)
