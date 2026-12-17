from __future__ import annotations

import hashlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request
from unittest.mock import patch

from backend.app import model_provisioning as provisioning


class Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.close()


def configure_small_test_artifact():
    artifact = b"frozen-model"
    return artifact


def fake_storage(artifact: bytes, *, corrupt_part: bool = False):
    chunks = {"part000": artifact[:7], "part001": artifact[7:]}

    def request(url, *, headers, data=None):
        if data is not None:
            assert url.endswith("/auth/v1/token?grant_type=password")
            return Response(b'{"access_token":"test-token"}')
        assert headers["Authorization"] == "Bearer test-token"
        object_name = url.rsplit("/", 1)[-1]
        body = chunks[object_name]
        if corrupt_part and object_name == "part001":
            body = body + b"tamper"
        return Response(body)

    return request


def storage_env():
    return {
        "PINTIG_MODEL_STORAGE_URL": "https://project.supabase.co",
        "PINTIG_MODEL_STORAGE_ANON_KEY": "publishable-test-key",
        "PINTIG_MODEL_STORAGE_EMAIL": "model-runtime@example.test",
        "PINTIG_MODEL_STORAGE_PASSWORD": "test-only-password",
        "PINTIG_MODEL_STORAGE_BUCKET": "pintig-rsf-private",
    }


class ModelProvisioningTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(self.temp.cleanup)
        self.temp_path = Path(self.temp.name)
        self.artifact = configure_small_test_artifact()
        self.patches = [
            patch.object(provisioning, "MODEL_SIZE", len(self.artifact)),
            patch.object(provisioning, "PART_SIZE", 7),
            patch.object(provisioning, "PART_NAMES", ("part000", "part001")),
            patch.object(provisioning, "EXPECTED_MODEL_SHA256", hashlib.sha256(self.artifact).hexdigest()),
        ]
        for active_patch in self.patches:
            active_patch.start()
            self.addCleanup(active_patch.stop)

    def test_provisions_private_chunks_streams_and_verifies_checksum(self):
        request_patch = patch.object(provisioning, "_request", fake_storage(self.artifact))
        request_patch.start()
        self.addCleanup(request_patch.stop)
        destination = self.temp_path / "model.rds"

        result = provisioning.provision_model(destination=destination, environ=storage_env())

        self.assertEqual(result, {"downloaded": True, "verified": True, "bytes": len(self.artifact)})
        self.assertEqual(destination.read_bytes(), self.artifact)
        self.assertEqual(provisioning._sha256(destination), hashlib.sha256(self.artifact).hexdigest())
        if os.name != "nt":
            self.assertEqual(destination.stat().st_mode & 0o777, 0o440)
        self.assertEqual(list(self.temp_path.glob(".pintig-rsf-*.tmp")), [])


    def test_rejects_corrupt_chunks_without_installing_model(self):
        request_patch = patch.object(provisioning, "_request", fake_storage(self.artifact, corrupt_part=True))
        request_patch.start()
        self.addCleanup(request_patch.stop)
        destination = self.temp_path / "model.rds"

        with self.assertRaisesRegex(provisioning.ModelProvisioningError, "exceeded its pinned size"):
            provisioning.provision_model(destination=destination, environ=storage_env())

        self.assertFalse(destination.exists())
        self.assertEqual(list(self.temp_path.glob(".pintig-rsf-*.tmp")), [])


    def test_requires_https_and_never_accepts_incomplete_credentials(self):
        environment = storage_env()
        environment["PINTIG_MODEL_STORAGE_URL"] = "http://project.supabase.co"
        with self.assertRaisesRegex(provisioning.ModelProvisioningError, "requires HTTPS"):
            provisioning.provision_model(destination=self.temp_path / "model.rds", environ=environment)

        with self.assertRaisesRegex(provisioning.ModelProvisioningError, "not fully configured"):
            provisioning.provision_model(destination=self.temp_path / "model.rds", environ={})

        environment = storage_env()
        environment["PINTIG_MODEL_STORAGE_URL"] = "https://user:password@project.supabase.co"
        with self.assertRaisesRegex(provisioning.ModelProvisioningError, "requires HTTPS"):
            provisioning.provision_model(destination=self.temp_path / "model.rds", environ=environment)

    def test_refuses_cross_origin_redirects_for_private_storage_requests(self):
        request = Request(
            "https://project.supabase.co/storage/v1/object/authenticated/private/model",
            headers={"Authorization": "Bearer secret-test-token"},
        )
        with self.assertRaises(HTTPError):
            provisioning._SameOriginRedirects().redirect_request(
                request, None, 302, "Found", {}, "https://attacker.example/collect"
            )


if __name__ == "__main__":
    unittest.main()
