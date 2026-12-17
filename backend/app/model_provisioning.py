"""Provision the frozen research model from a private Supabase Storage bucket.

The Free Storage upload cap is below the model's size, so the object is stored
as two parts. Downloads are streamed to a temporary file, checked against the
pinned size and SHA-256, then atomically installed. Never put Supabase secret
keys in this process; use a dedicated Auth user with a narrowly scoped SELECT
policy on the two model objects.
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .settings import EXPECTED_MODEL_SHA256, MODEL_FILE

MODEL_SIZE = 77_982_201
PART_SIZE = 40 * 1024 * 1024
PART_NAMES = ("questionnaire_rsf_500.rds.part000", "questionnaire_rsf_500.rds.part001")
READ_SIZE = 1024 * 1024
TIMEOUT_SECONDS = 60


class _SameOriginRedirects(HTTPRedirectHandler):
    """Allow only HTTPS redirects back to the same host and port."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        original = urlparse(req.full_url)
        target = urlparse(newurl)
        if (original.scheme, original.hostname, original.port) != (target.scheme, target.hostname, target.port) or target.scheme != "https":
            raise HTTPError(req.full_url, code, "Cross-origin storage redirect refused", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_HTTP = build_opener(_SameOriginRedirects())


class ModelProvisioningError(RuntimeError):
    """A private model download failed or did not match the pinned release."""


def _request(url: str, *, headers: dict[str, str], data: bytes | None = None):
    request = Request(url, data=data, headers=headers, method="POST" if data is not None else "GET")
    try:
        return _HTTP.open(request, timeout=TIMEOUT_SECONDS)
    except (HTTPError, URLError, OSError) as exc:
        # Do not include response bodies, headers, or credentials in startup logs.
        raise ModelProvisioningError("Private RSF model storage request failed.") from exc


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(READ_SIZE), b""):
            digest.update(block)
    return digest.hexdigest()


def _get_access_token(base_url: str, anon_key: str, email: str, password: str) -> str:
    body = json.dumps({"email": email, "password": password}, separators=(",", ":")).encode("utf-8")
    with _request(
        f"{base_url}/auth/v1/token?grant_type=password",
        headers={"apikey": anon_key, "Content-Type": "application/json"},
        data=body,
    ) as response:
        try:
            payload = json.loads(response.read(1024 * 1024))
            token = payload.get("access_token") if isinstance(payload, dict) else None
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ModelProvisioningError("Private model storage authentication response was invalid.") from exc
    if not isinstance(token, str) or not token:
        raise ModelProvisioningError("Private model storage did not issue an access token.")
    return token


def provision_model(
    *,
    destination: Path = MODEL_FILE,
    environ: dict[str, str] | None = None,
) -> dict[str, object]:
    """Fetch, reconstruct, and verify the pinned artifact without buffering it.

    The caller must provide an Auth user whose JWT can read only these model
    chunks under Storage RLS. Public URLs and Supabase secret/service-role keys
    are intentionally not supported.
    """
    env = os.environ if environ is None else environ
    base_url = env.get("PINTIG_MODEL_STORAGE_URL", "").rstrip("/")
    anon_key = env.get("PINTIG_MODEL_STORAGE_ANON_KEY", "")
    email = env.get("PINTIG_MODEL_STORAGE_EMAIL", "")
    password = env.get("PINTIG_MODEL_STORAGE_PASSWORD", "")
    bucket = env.get("PINTIG_MODEL_STORAGE_BUCKET", "")
    if not all((base_url, anon_key, email, password, bucket)):
        raise ModelProvisioningError("Private model storage credentials and bucket are not fully configured.")
    parsed_base = urlparse(base_url)
    if (
        parsed_base.scheme != "https"
        or not parsed_base.hostname
        or parsed_base.username is not None
        or parsed_base.password is not None
        or parsed_base.path not in ("", "/")
        or parsed_base.query
        or parsed_base.fragment
    ):
        raise ModelProvisioningError("Private model storage requires HTTPS.")

    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.is_file() and destination.stat().st_size == MODEL_SIZE and _sha256(destination) == EXPECTED_MODEL_SHA256:
        return {"downloaded": False, "verified": True, "bytes": MODEL_SIZE}

    access_token = _get_access_token(base_url, anon_key, email, password)
    fd, temp_name = tempfile.mkstemp(prefix=".pintig-rsf-", suffix=".tmp", dir=destination.parent)
    temp_path = Path(temp_name)
    digest = hashlib.sha256()
    total = 0
    try:
        with os.fdopen(fd, "wb") as output:
            for index, object_name in enumerate(PART_NAMES):
                expected_part_size = min(PART_SIZE, MODEL_SIZE - total)
                object_path = f"{quote(bucket, safe='')}/{quote(object_name, safe='')}"
                url = f"{base_url}/storage/v1/object/authenticated/{object_path}"
                with _request(url, headers={"apikey": anon_key, "Authorization": f"Bearer {access_token}"}) as response:
                    part_total = 0
                    while True:
                        block = response.read(READ_SIZE)
                        if not block:
                            break
                        part_total += len(block)
                        total += len(block)
                        if part_total > expected_part_size or total > MODEL_SIZE:
                            raise ModelProvisioningError("Private RSF model part exceeded its pinned size.")
                        digest.update(block)
                        output.write(block)
                if part_total != expected_part_size:
                    raise ModelProvisioningError("Private RSF model part was incomplete.")
            output.flush()
            os.fsync(output.fileno())
        if total != MODEL_SIZE or digest.hexdigest() != EXPECTED_MODEL_SHA256:
            raise ModelProvisioningError("Reconstructed RSF model failed its pinned size or SHA-256 check.")
        os.chmod(temp_path, 0o440)
        os.replace(temp_path, destination)
        return {"downloaded": True, "verified": True, "bytes": total}
    except ModelProvisioningError:
        raise
    except (OSError, HTTPError, URLError) as exc:
        raise ModelProvisioningError("Private RSF model could not be reconstructed safely.") from exc
    finally:
        try:
            temp_path.unlink(missing_ok=True)
        except OSError:
            pass


def main() -> None:
    result = provision_model()
    print(f"Private research model provisioned and SHA-256 verified ({result['bytes']} bytes).")


if __name__ == "__main__":
    main()
