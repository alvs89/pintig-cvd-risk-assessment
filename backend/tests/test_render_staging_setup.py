"""Offline credential handling; synthetic inputs only."""
import importlib.util
from pathlib import Path
import unittest
from dotenv import dotenv_values
from io import StringIO

spec = importlib.util.spec_from_file_location('render_setup', Path(__file__).resolve().parents[2] / 'scripts/setup_render_staging.py')
setup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(setup)


class StagingSetupTests(unittest.TestCase):
    def test_pooler_normalization_and_encoding(self):
        url = setup.session_url('postgres://postgres.fake:a%40b%23c@aws-0-example.pooler.supabase.com:5432/postgres')
        self.assertTrue(url.startswith('postgresql+psycopg://'))
        self.assertIn('a%40b%23c@', url)
        self.assertTrue(url.endswith('?sslmode=require'))

    def test_refuses_other_database_targets(self):
        for url in ('postgres://u:p@localhost:5432/postgres', 'postgres://u:p@aws-0-example.pooler.supabase.com:6543/postgres', 'postgres://u:[YOUR-PASSWORD]@aws-0-example.pooler.supabase.com:5432/postgres'):
            with self.assertRaises(ValueError):
                setup.session_url(url)

    def test_no_privileged_keys_or_multiline_values(self):
        self.assertFalse(setup.public_key('sb_secret_synthetic'))
        self.assertFalse(setup.valid('PINTIG_MODEL_STORAGE_PASSWORD', 'synthetic\nOTHER=value'))
        self.assertTrue(setup.public_key('sb_publishable_synthetic'))

    def test_dotenv_preserves_special_characters(self):
        original = "synthetic$#'\\value"
        encoded = "'" + original.replace('\\', '\\\\').replace("'", "\\'") + "'"
        self.assertEqual(dotenv_values(stream=StringIO('KEY=' + encoded), interpolate=False)['KEY'], original)
