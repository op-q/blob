"""Server-side credential encryption for user connector keys and OAuth tokens.

The server holds BLOB_ENCRYPTION_KEY (a Fernet key). It never logs or returns
raw user credentials. Connectors receive decrypted credentials at call time and
discard them immediately after use.

Each credential is encrypted with a unique per-record key derived from:
  BLOB_ENCRYPTION_KEY + random 16-byte salt + user_id  (via PBKDF2-SHA256)

This means a database leak alone reveals nothing — the master key is required.
And even with the master key, each credential requires its own PBKDF2 pass —
bulk decryption is expensive, not instant.

Generate a master key once:
    python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"

Set it as BLOB_ENCRYPTION_KEY in your server environment (e.g. /etc/blob/server.env,
chmod 600, owned by the service user). Never put it in the repo or Docker image.
"""

from __future__ import annotations

import base64
import json
import os

_MISSING_KEY_MSG = (
    "BLOB_ENCRYPTION_KEY is not set. "
    "Generate one with: "
    "python3 -c \"from cryptography.fernet import Fernet; "
    "print(Fernet.generate_key().decode())\""
)

_PBKDF2_ITERATIONS = 100_000


def _master_key_bytes() -> bytes:
    raw = os.environ.get("BLOB_ENCRYPTION_KEY", "").strip()
    if not raw:
        raise RuntimeError(_MISSING_KEY_MSG)
    # Fernet keys are URL-safe base64; decode to raw bytes for PBKDF2 input.
    return base64.urlsafe_b64decode(raw + "==")


def _derive_key(master_bytes: bytes, salt: bytes, user_id: str) -> bytes:
    """Derive a 32-byte Fernet key from master + salt + user_id via PBKDF2."""
    try:
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "cryptography package is not installed. Run: pip install cryptography"
        ) from exc

    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt + user_id.encode("utf-8"),
        iterations=_PBKDF2_ITERATIONS,
    )
    return base64.urlsafe_b64encode(kdf.derive(master_bytes))


def encrypt_credentials_with_salt(
    credentials: dict, user_id: str
) -> tuple[str, str]:
    """Encrypt credentials dict; return (fernet_token, salt_hex).

    The salt_hex must be stored alongside the token to decrypt later.
    """
    try:
        from cryptography.fernet import Fernet
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "cryptography package is not installed. Run: pip install cryptography"
        ) from exc

    salt = os.urandom(16)
    key = _derive_key(_master_key_bytes(), salt, user_id)
    token = Fernet(key).encrypt(json.dumps(credentials).encode()).decode()
    return token, salt.hex()


def decrypt_credentials_with_salt(
    token: str, salt_hex: str, user_id: str
) -> dict:
    """Decrypt a salted credential token back to a dict."""
    try:
        from cryptography.fernet import Fernet
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "cryptography package is not installed. Run: pip install cryptography"
        ) from exc

    salt = bytes.fromhex(salt_hex)
    key = _derive_key(_master_key_bytes(), salt, user_id)
    raw = Fernet(key).decrypt(token.encode())
    return json.loads(raw)


def safe_decrypt_with_salt(
    token: str | None,
    salt_hex: str | None,
    user_id: str | None,
) -> dict:
    """Decrypt salted credentials, falling back to legacy (no-salt) for old tokens."""
    if not token:
        return {}
    if salt_hex and user_id:
        try:
            return decrypt_credentials_with_salt(token, salt_hex, user_id)
        except Exception:
            pass
    # Legacy fallback: tokens stored before salt was introduced.
    return safe_decrypt(token)


# ── Legacy (no-salt) API — kept for backward compatibility ───────────────────

def _fernet_legacy():
    try:
        from cryptography.fernet import Fernet
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "cryptography package is not installed. Run: pip install cryptography"
        ) from exc

    raw_key = os.environ.get("BLOB_ENCRYPTION_KEY", "").strip()
    if not raw_key:
        raise RuntimeError(_MISSING_KEY_MSG)
    return Fernet(raw_key.encode())


def encrypt_credentials(credentials: dict) -> str:
    """Encrypt a credentials dict (legacy, no salt). Prefer encrypt_credentials_with_salt."""
    raw = json.dumps(credentials).encode()
    return _fernet_legacy().encrypt(raw).decode()


def decrypt_credentials(token: str) -> dict:
    """Decrypt a legacy (no-salt) credentials token."""
    raw = _fernet_legacy().decrypt(token.encode())
    return json.loads(raw)


def encryption_available() -> bool:
    """Return True if BLOB_ENCRYPTION_KEY is set and cryptography is installed."""
    try:
        _fernet_legacy()
        return True
    except Exception:
        return False


def safe_decrypt(token: str | None) -> dict:
    """Decrypt legacy credentials, returning {} on any failure."""
    if not token:
        return {}
    try:
        return decrypt_credentials(token)
    except Exception:
        return {}
