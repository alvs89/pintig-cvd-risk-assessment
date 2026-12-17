"""Offline staging env preparation. Never connects, resets, seeds or deploys."""
from __future__ import annotations

import argparse
import base64
import getpass
import json
import os
from pathlib import Path
import secrets
import subprocess
import warnings
from urllib.parse import quote, unquote, urlsplit

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / ".env.render.staging"
MISSING = "__REQUIRED_LOCAL_INPUT__"
PASSWORDS = ("PINTIG_DEMO_ADMIN_PASSWORD", "PINTIG_DEMO_WORKER_PASSWORD", "PINTIG_DEMO_JOEL_PASSWORD")
STORAGE = ("PINTIG_MODEL_STORAGE_URL", "PINTIG_MODEL_STORAGE_ANON_KEY", "PINTIG_MODEL_STORAGE_EMAIL", "PINTIG_MODEL_STORAGE_PASSWORD")


def session_url(value: str) -> str:
    """Normalize a dashboard URI, refusing local/direct/transaction connections."""
    try:
        u = urlsplit(value)
        if (u.scheme not in ("postgres", "postgresql", "postgresql+psycopg")
                or not (u.hostname or "").endswith(".pooler.supabase.com")
                or u.port != 5432 or u.path != "/postgres" or not u.username
                or not u.password or u.fragment):
            raise ValueError
        password = unquote(u.password)
        if any(s in password.lower() for s in ("your-password", "your_password", "replace", "[", "__required")):
            raise ValueError
        return f"postgresql+psycopg://{quote(unquote(u.username), safe='')}:{quote(password, safe='')}@{u.hostname}:5432/postgres?sslmode=require"
    except (ValueError, TypeError):
        raise ValueError("Use the staging Session pooler URI: port 5432, database postgres, actual password URL-encoded.") from None


def public_key(value: str) -> bool:
    if value.startswith("sb_publishable_"):
        return True
    try:
        payload = value.split(".")[1]
        return json.loads(base64.urlsafe_b64decode(payload + '=' * (-len(payload) % 4))).get('role') == 'anon'
    except (ValueError, IndexError, UnicodeError):
        return False


def valid(key: str, value: str) -> bool:
    if not value or MISSING in value or any(c in value for c in "\r\n\x00"):
        return False
    if key == "PINTIG_DATABASE_URL":
        try:
            session_url(value)
            return True
        except ValueError:
            return False
    if key == "PINTIG_MODEL_STORAGE_ANON_KEY":
        return public_key(value)
    if key in ("PINTIG_MODEL_STORAGE_URL", "PINTIG_FRONTEND_ORIGINS"):
        u = urlsplit(value)
        return bool(u.scheme == "https" and u.hostname and not u.username and not u.password and not u.query and not u.fragment and u.path in ("", "/"))
    if key == "PINTIG_MODEL_STORAGE_EMAIL":
        return '@' in value and ' ' not in value
    return True


def prepare(interactive: bool = True) -> list[str]:
    if subprocess.run(['git', 'check-ignore', '-q', str(TARGET)], cwd=ROOT, capture_output=True).returncode:
        raise ValueError("Target must be Git-ignored before writing.")
    values = {
        "PINTIG_ENVIRONMENT": "production",
        "PINTIG_DATABASE_URL": MISSING,
        "PINTIG_TOKEN_SECRET": secrets.token_urlsafe(48),
        **{k: secrets.token_urlsafe(24) for k in PASSWORDS},
        "PINTIG_RSCRIPT": "/usr/local/bin/Rscript",
        "PINTIG_RSF_MODEL_DIR": "/var/data",
        "PINTIG_RSF_MODEL_FILE": "/var/data/questionnaire_rsf_500.rds",
        "PINTIG_RSF_MODEL_MANIFEST": "/app/backend/deployment/research_model_manifest.json",
        "PINTIG_RSF_INFERENCE_SCRIPT": "/app/backend/deployment/infer_7p_rsf.R",
        "PINTIG_FRONTEND_DIST": "/app/frontend",
        "PINTIG_FRONTEND_ORIGINS": "https://pintig-staging.onrender.com",
        **{k: MISSING for k in STORAGE},
        "PINTIG_MODEL_STORAGE_BUCKET": "pintig-models",
    }
    # Only the separate staging file can supply staging credentials. The existing
    # .env is local development; silently reusing it could target the wrong DB.
    if TARGET.exists():
        previous = dotenv_values(TARGET, interpolate=False)
        for key in values:
            if previous.get(key) and previous[key] != MISSING:
                values[key] = previous[key]
    for key in ("PINTIG_DATABASE_URL", *STORAGE):
        if not valid(key, values[key]) and interactive:
            print(f"Enter {key} from the STAGING project (hidden; blank leaves pending).")
            with warnings.catch_warnings():
                warnings.simplefilter('error', getpass.GetPassWarning)
                while True:
                    value = getpass.getpass('Value: ')
                    if not value:
                        break
                    if valid(key, value):
                        values[key] = session_url(value) if key == 'PINTIG_DATABASE_URL' else value
                        break
                    print('Invalid format or disallowed credential type; try again.')
    if interactive:
        origin = input('Confirm staging HTTPS origin [https://pintig-staging.onrender.com]: ').strip()
        if origin:
            if not valid('PINTIG_FRONTEND_ORIGINS', origin):
                raise ValueError('Invalid HTTPS origin.')
            values['PINTIG_FRONTEND_ORIGINS'] = origin.rstrip('/')
    missing = [k for k, v in values.items() if not valid(k, v)]
    # Single-quoted dotenv values preserve $, #, spaces and literal backslashes.
    def encode(value: str) -> str:
        return "'" + value.replace('\\', '\\\\').replace("'", "\\'") + "'"
    content = '# PRIVATE: do not commit, share, log or import until all pending fields are filled.\n'
    content += ''.join(f'{k}={encode(v)}\n' for k, v in values.items())
    with open(TARGET, 'w', encoding='utf-8', newline='\n', opener=lambda p, flags: os.open(p, flags, 0o600)) as stream:
        stream.write(content)
    if os.name == 'nt':
        # Remove inherited access; retain only the current Windows account.
        identity = subprocess.run(['whoami'], capture_output=True, text=True, check=True).stdout.strip()
        result = subprocess.run(['icacls', str(TARGET), '/inheritance:r', '/grant:r', f'{identity}:(F)'], capture_output=True)
        if result.returncode:
            raise ValueError('Could not restrict file permissions; review its Windows ACL before continuing.')
    else:
        TARGET.chmod(0o600)
    print('Environment file written. Secret values were not printed.')
    print('Pending fields: ' + (', '.join(missing) if missing else 'none (offline format checks only)'))
    return missing


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prepare-only', action='store_true', help='Generate local secrets and pending fields without prompts.')
    args = parser.parse_args()
    try:
        pending = prepare(not args.prepare_only)
        raise SystemExit(2 if pending else 0)
    except (ValueError, OSError, EOFError, KeyboardInterrupt, getpass.GetPassWarning):
        raise SystemExit('Setup stopped safely. No credential values displayed; run again in an interactive terminal.') from None
