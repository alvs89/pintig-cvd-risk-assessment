"""Rotate only the three fictional staging account passwords.

Run from an interactive local terminal. Passwords are read with echo disabled,
hashed by the backend's PBKDF2 implementation, committed in one transaction,
and copied to the ignored staging env file. The deployed login API is checked
without printing any credential or token.
"""
from __future__ import annotations

import getpass
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request

from dotenv import dotenv_values
from sqlalchemy import create_engine, select

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
ENV_PATH = ROOT / ".env.render.staging"
API_URL = "https://pintig-staging.onrender.com/api/auth/login"
ACCOUNTS = (
    ("admin@pintig.demo", "admin", "PINTIG_DEMO_ADMIN_PASSWORD"),
    ("worker@pintig.demo", "worker", "PINTIG_DEMO_WORKER_PASSWORD"),
    ("joel@pintig.demo", "worker", "PINTIG_DEMO_JOEL_PASSWORD"),
)


def _check_ignored() -> None:
    result = subprocess.run(
        ["git", "check-ignore", "-q", str(ENV_PATH)], cwd=ROOT,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    if result.returncode:
        raise RuntimeError("The staging env file is not Git-ignored; refusing to continue.")


def _collect_passwords() -> dict[str, str]:
    result: dict[str, str] = {}
    for email, _role, key in ACCOUNTS:
        while True:
            first = getpass.getpass(f"New memorable password for {email} (hidden, 15+ characters): ")
            second = getpass.getpass("Confirm passphrase (hidden): ")
            if first != second:
                print("The entries did not match. Try again.")
                continue
            if len(first) < 15 or first != first.strip() or any(c in first for c in "\r\n\x00"):
                print("Use at least 15 characters, with no leading/trailing spaces or line breaks.")
                continue
            if first in result.values():
                print("Each account needs a different passphrase.")
                continue
            result[key] = first
            break
    return result


def _dotenv_value(value: str) -> str:
    return "'" + value.replace("\\", "\\\\").replace("'", "\\'") + "'"


def _replace_env_passwords(original: str, passwords: dict[str, str]) -> str:
    lines = original.splitlines(keepends=True)
    for key, value in passwords.items():
        matches = [i for i, line in enumerate(lines) if re.match(rf"^{re.escape(key)}\s*=", line)]
        if len(matches) != 1:
            raise RuntimeError("Expected exactly one configured entry for each demo password in the staging env file.")
        index = matches[0]
        newline = "\r\n" if lines[index].endswith("\r\n") else "\n" if lines[index].endswith("\n") else ""
        lines[index] = f"{key}={_dotenv_value(value)}{newline}"
    updated = "".join(lines)
    parsed = dotenv_values(stream=__import__("io").StringIO(updated), interpolate=False)
    if any(parsed.get(key) != value for key, value in passwords.items()):
        raise RuntimeError("Could not safely encode the new values in dotenv format.")
    return updated


def _atomic_write_env(content: str, prior_mode: int | None) -> None:
    fd, temporary = tempfile.mkstemp(prefix=".env.render.staging.", dir=ROOT)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        if prior_mode is not None:
            os.chmod(temporary, prior_mode)
        elif os.name != "nt":
            os.chmod(temporary, 0o600)
        if os.name == "nt":
            who = subprocess.run(["whoami"], capture_output=True, text=True, check=True).stdout.strip()
            acl = subprocess.run(
                ["icacls", temporary, "/inheritance:r", "/grant:r", f"{who}:(F)"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            if acl.returncode:
                raise RuntimeError("Could not restrict permissions on the updated env file.")
        os.replace(temporary, ENV_PATH)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _api_login(email: str, password: str) -> int:
    import json

    body = json.dumps({"email": email, "password": password}).encode("utf-8")
    request = urllib.request.Request(API_URL, data=body, headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=25) as response:
            return response.status
    except urllib.error.HTTPError as error:
        return error.code
    except Exception:
        return 0


def _load_accounts_and_env():
    if not ENV_PATH.is_file():
        raise RuntimeError("The ignored .env.render.staging file is missing.")
    values = dotenv_values(ENV_PATH, interpolate=False)
    if any(not values.get(key) for _email, _role, key in ACCOUNTS):
        raise RuntimeError("The staging env file is missing one or more demo password entries.")
    from backend.app.models import User
    from backend.app.security import verify_password
    return values, User, verify_password


def check_status() -> int:
    """Read-only diagnostic: compare local configured passwords to DB and API."""
    _check_ignored()
    values, User, verify_password = _load_accounts_and_env()
    try:
        engine = create_engine(values["PINTIG_DATABASE_URL"], pool_pre_ping=True, connect_args={"connect_timeout": 10})
        with engine.connect() as connection:
            from sqlalchemy.orm import Session
            session = Session(bind=connection)
            try:
                rows = {row.email: row for row in session.scalars(select(User).where(
                    User.email.in_([email for email, _role, _key in ACCOUNTS])
                ))}
                db_matches = len(rows) == len(ACCOUNTS) and all(
                    rows[email].active and rows[email].role == role and verify_password(values[key], rows[email].password_hash)
                    for email, role, key in ACCOUNTS
                )
            finally:
                session.close()
        engine.dispose()
    except Exception:
        print("Status check could not reach or read the staging database. No changes were made.")
        return 2
    print("Local env passwords match all three active database accounts." if db_matches
          else "Local env passwords do not match all three active database accounts.")
    statuses = [_api_login(email, values[key]) for email, _role, key in ACCOUNTS]
    if all(status == 200 for status in statuses):
        print("The deployed login API accepts all three passwords currently stored in the local env file.")
    else:
        summary = ", ".join(str(status or "unreachable") for status in statuses)
        print(f"The deployed API check did not pass for all three accounts (HTTP statuses: {summary}).")
    print("This check is read-only; it did not change passwords or environment variables.")
    return 0 if db_matches and all(status == 200 for status in statuses) else 2


def repair_env_only() -> int:
    """Recover after a DB commit if env-file writing was interrupted."""
    _check_ignored()
    values, User, verify_password = _load_accounts_and_env()
    original = ENV_PATH.read_text(encoding="utf-8")
    passwords = _collect_passwords()
    try:
        engine = create_engine(values["PINTIG_DATABASE_URL"], pool_pre_ping=True, connect_args={"connect_timeout": 10})
        with engine.connect() as connection:
            from sqlalchemy.orm import Session
            session = Session(bind=connection)
            try:
                rows = {row.email: row for row in session.scalars(select(User).where(
                    User.email.in_([email for email, _role, _key in ACCOUNTS])
                ))}
                match = len(rows) == len(ACCOUNTS) and all(
                    rows[email].active and rows[email].role == role and verify_password(passwords[key], rows[email].password_hash)
                    for email, role, key in ACCOUNTS
                )
            finally:
                session.close()
        engine.dispose()
    except Exception:
        print("Recovery check could not reach or read the staging database. No changes were made.")
        return 2
    if not match:
        print("Entered passwords do not match all three active database hashes. Nothing was changed.")
        return 2
    updated = _replace_env_passwords(original, passwords)
    _atomic_write_env(updated, ENV_PATH.stat().st_mode & 0o777 if os.name != "nt" else None)
    statuses = [_api_login(email, passwords[key]) for email, _role, key in ACCOUNTS]
    if all(status == 200 for status in statuses):
        print("Local env file repaired from passwords verified against the database; deployed API accepts all three.")
        return 0
    print("Local env file repaired, but deployed API verification did not pass for all accounts.")
    print("The database was not changed by recovery mode. API statuses: " + ", ".join(str(s or "unreachable") for s in statuses))
    return 2


def rotate() -> bool:
    phase = "starting"
    env_updated = False
    db_committed = False
    original_text: str | None = None
    previous_mode: int | None = None
    _check_ignored()
    if not ENV_PATH.is_file():
        raise RuntimeError("The ignored .env.render.staging file is missing.")
    original_text = ENV_PATH.read_text(encoding="utf-8")
    old_values = dotenv_values(ENV_PATH, interpolate=False)
    if any(not old_values.get(key) for _email, _role, key in ACCOUNTS):
        raise RuntimeError("The staging env file is missing one or more current demo passwords.")
    phase = "hidden password prompts"
    passwords = _collect_passwords()
    new_text = _replace_env_passwords(original_text, passwords)

    # Import after .env values have been read; hashing uses the exact backend
    # mechanism used by normal sign-in and account bootstrap.
    phase = "loading backend password hasher"
    from backend.app.models import User
    from backend.app.security import password_hash, verify_password

    database_url = old_values.get("PINTIG_DATABASE_URL", "")
    if not database_url:
        raise RuntimeError("The staging database URL is absent from the local staging env file.")
    phase = "updating the local ignored env file"
    previous_mode = ENV_PATH.stat().st_mode & 0o777 if os.name != "nt" else None
    _atomic_write_env(new_text, previous_mode)
    env_updated = True

    phase = "connecting to staging PostgreSQL"
    engine = create_engine(database_url, pool_pre_ping=True, connect_args={"connect_timeout": 10})
    hashes = {email: password_hash(passwords[key]) for email, _role, key in ACCOUNTS}
    try:
        phase = "checking existing demo accounts and updating their hashes"
        with engine.begin() as connection:
            from sqlalchemy.orm import Session
            session = Session(bind=connection, expire_on_commit=False)
            try:
                rows = {
                    row.email: row
                    for row in session.scalars(
                        select(User).where(User.email.in_([email for email, _role, _key in ACCOUNTS])).with_for_update()
                    )
                }
                if set(rows) != {email for email, _role, _key in ACCOUNTS}:
                    raise RuntimeError("One or more expected demo accounts are missing; nothing was changed.")
                for email, role, key in ACCOUNTS:
                    row = rows[email]
                    old_password = old_values[key]
                    if row.role != role or not row.active or not verify_password(old_password, row.password_hash):
                        raise RuntimeError("Current staging credentials or account state do not match; nothing was changed.")
                for email, _role, _key in ACCOUNTS:
                    rows[email].password_hash = hashes[email]
                session.flush()
            finally:
                session.close()

        db_committed = True
    except Exception:
        engine.dispose()
        if env_updated and not db_committed:
            try:
                _atomic_write_env(original_text, previous_mode)
                env_updated = False
            except Exception:
                raise RuntimeError("Database update failed and local env rollback failed; keep the entered values private and inspect local file state.") from None
        raise
    engine.dispose()

    # Live auth reads the persisted hash. Check new success and old rejection;
    # do not parse, print, or retain returned access tokens.
    phase = "deployed API verification"
    outcomes = []
    for email, _role, key in ACCOUNTS:
        outcomes.append((_api_login(email, passwords[key]), _api_login(email, old_values[key])))
    passed = all(new_status == 200 and old_status in (401, 403) for new_status, old_status in outcomes)
    if passed:
        print("Rotation complete: all three new passphrases signed in; all three previous passphrases were rejected by the deployed API.")
        print("Update the three matching PINTIG_DEMO_*_PASSWORD variables in Render from the ignored local env file; never paste them in chat.")
    else:
        print("Database hashes and local staging env file were updated, but deployed API verification did not fully pass.")
        print("Do not retry old passphrases. Update the three Render password variables from the local file, then rerun the verification step.")
        for index, (new_status, old_status) in enumerate(outcomes, 1):
            print(f"Account {index} API status: new={new_status or 'unreachable'}, old={old_status or 'unreachable'}")
    return passed


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check-only", action="store_true", help="Read-only check of local env, staging DB, and deployed API.")
    mode.add_argument("--repair-env-only", action="store_true", help="Verify hidden entries against DB hashes and repair local env only.")
    args = parser.parse_args()
    try:
        if args.check_only:
            raise SystemExit(check_status())
        if args.repair_env_only:
            raise SystemExit(repair_env_only())
        success = rotate()
    except KeyboardInterrupt:
        print("Stopped; no credential values were displayed.")
        raise SystemExit(130) from None
    except Exception as exc:
        print(f"Operation stopped safely ({type(exc).__name__}). No credentials were displayed.")
        print("If this was a rotation attempt, run --check-only before trying again; the database status is not assumed.")
        raise SystemExit(1) from None
    raise SystemExit(0 if success else 2)
