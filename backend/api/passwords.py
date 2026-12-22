"""Password hashing helpers for preview login accounts."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets

PBKDF2_ALGORITHM = "pbkdf2_sha256"
PBKDF2_ITERATIONS = 390000
SALT_BYTES = 16


def hash_password(password: str) -> str:
    """Return an adaptive salted hash for a submitted password."""
    if not password:
        raise ValueError("Password is required.")
    salt = secrets.token_bytes(SALT_BYTES)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        PBKDF2_ITERATIONS,
    )
    return "$".join(
        [
            PBKDF2_ALGORITHM,
            str(PBKDF2_ITERATIONS),
            _encode(salt),
            _encode(digest),
        ]
    )


def verify_password(submitted_password: str, stored_hash: str) -> bool:
    """Verify a submitted password against the stored salted hash."""
    try:
        algorithm, iterations_text, salt_text, digest_text = (
            stored_hash.split("$", 3)
        )
        if algorithm != PBKDF2_ALGORITHM:
            return False
        iterations = int(iterations_text)
        salt = _decode(salt_text)
        expected_digest = _decode(digest_text)
    except (ValueError, TypeError):
        return False

    submitted_digest = hashlib.pbkdf2_hmac(
        "sha256",
        submitted_password.encode("utf-8"),
        salt,
        iterations,
    )
    return hmac.compare_digest(submitted_digest, expected_digest)


def _encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def _decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(f"{value}{padding}".encode("ascii"))
