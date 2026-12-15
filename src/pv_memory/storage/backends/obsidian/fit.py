# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""Encrypted mode's format: password encryption compatible with the Fit plugin for Obsidian
(github.com/joshuakto/fit, MIT).

Matches Fit's `src/encryption.ts` byte for byte, so a remote that Fit devices sync can be read and,
from the write path on, written by pv-memory:

- Key: PBKDF2-HMAC-SHA256 of the UTF-8 password, salt b"salt", 100,000 iterations, AES-256-GCM.
- Content: the file's bytes are base64-encoded, then encrypted under a random 12-byte IV. The blob
  is IV || ciphertext || tag.
- Paths: each segment is encrypted under an all-zero IV and written as unpadded base64url.

Fit's format protects file contents from the Git host. It does not hide file or folder names: every
segment shares one keystream, so a known name reveals the others. Nor does it stop a writer to the
remote from forging files. Those are properties of Fit's format, kept here for compatibility.
"""
from __future__ import annotations

import base64
import os
from functools import lru_cache

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

SALT = b"salt"
ITERATIONS = 100_000
IV_BYTES = 12
PATH_IV = bytes(IV_BYTES)


@lru_cache(maxsize=4)
def _cipher(password: str) -> AESGCM:
    key = PBKDF2HMAC(hashes.SHA256(), 32, SALT, ITERATIONS).derive(password.encode("utf-8"))
    return AESGCM(key)


def encrypt_content(password: str, data: bytes) -> bytes:
    iv = os.urandom(IV_BYTES)
    return iv + _cipher(password).encrypt(iv, base64.b64encode(data), None)


def decrypt_content(password: str, blob: bytes) -> bytes:
    """Raises cryptography's InvalidTag for a wrong password or an unencrypted blob."""
    return base64.b64decode(_cipher(password).decrypt(blob[:IV_BYTES], blob[IV_BYTES:], None), validate=True)


def encrypt_path(password: str, path: str) -> str:
    def segment(seg: str) -> str:
        sealed = _cipher(password).encrypt(PATH_IV, seg.encode("utf-8"), None)
        return base64.urlsafe_b64encode(sealed).decode("ascii").rstrip("=")

    return "/".join(segment(seg) if seg else "" for seg in path.split("/"))


def decrypt_path(password: str, path: str) -> str:
    """Raises InvalidTag (or ValueError for malformed base64) when a segment does not decrypt."""
    def segment(seg: str) -> str:
        sealed = base64.urlsafe_b64decode(seg + "=" * (-len(seg) % 4))
        return _cipher(password).decrypt(PATH_IV, sealed, None).decode("utf-8")

    return "/".join(segment(seg) if seg else "" for seg in path.split("/"))
