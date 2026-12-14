# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""Access: bearer tokens from the server config file, each allowing a set of client names (ADR-020).

The server config file (config/pv-memory.yaml, or the path in PV_MEMORY_CONFIG) is per deployment and outside every
store. It lists tokens by label, as the SHA-256 of the token and the client names a call with that token may claim.
A presented token is hashed once and compared in constant time with every configured hash, so lookup time does not
depend on which entry matched. Tokens and hashes never reach a log, a refusal, the journal or the ledger.
pv-memory does no OAuth: a gateway in front may sign users in and send pv-memory one of these tokens.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pv_memory.core import records
from pv_memory.storage import server_config

CONFIG_ENV = "PV_MEMORY_CONFIG"
DEFAULT_CONFIG = "config/pv-memory.yaml"


class ConfigError(ValueError):
    """The server config file is missing or invalid; the server does not start."""


@dataclass(frozen=True)
class Token:
    """A configured token, as a request that presented it sees it: its label and the clients it allows."""

    label: str
    clients: frozenset[str]
    digest: bytes = field(default=b"", repr=False, compare=False)


class TokenTable:
    def __init__(self, tokens: Iterable[Token]):
        self.tokens = tuple(tokens)

    def resolve(self, presented: str | None) -> Token | None:
        """The token entry matching a presented bearer value, or None. Every entry is compared."""
        if not presented:
            return None
        digest = hashlib.sha256(presented.encode()).digest()
        found = None
        for token in self.tokens:
            if hmac.compare_digest(digest, token.digest) and found is None:
                found = token
        return found

    def unknown_clients(self, scopes: Mapping[str, Any]) -> list[tuple[str, str]]:
        """(label, client) for each listed client the scopes config does not define."""
        known = set((scopes.get("clients") or {}).keys())
        return [(t.label, c) for t in self.tokens for c in sorted(t.clients) if c not in known]


def config_path(environ: Mapping[str, str] | None = None) -> Path:
    environ = os.environ if environ is None else environ
    return Path(environ.get(CONFIG_ENV) or DEFAULT_CONFIG)


def _where(path: str, data: Mapping[str, Any]) -> str:
    """A schema error's location, with the token's label in place of its index when there is one."""
    parts = path.split("/")
    if len(parts) >= 2 and parts[0] == "tokens" and parts[1].isdigit():
        index = int(parts[1])
        tokens = data.get("tokens") or []
        label = tokens[index].get("label") if index < len(tokens) and isinstance(tokens[index], dict) else None
        return "/".join([f"token {label!r}" if label else f"token #{index + 1}", *parts[2:]])
    return path


def parse(data: Any, source: str = "server config") -> TokenTable:
    """A token table from the config file's contents. Raises ConfigError naming the problem."""
    if not isinstance(data, dict):
        raise ConfigError(f"{source}: expected a mapping with `tokens`")
    if problems := records.config_problems("server", data):
        path, message = problems[0]
        raise ConfigError(f"{source}: {_where(path, data)}: {message}")
    tokens, labels, digests = [], set(), set()
    for entry in data["tokens"]:
        label, digest = entry["label"], bytes.fromhex(entry["sha256"])
        if label in labels:
            raise ConfigError(f"{source}: token {label!r}: label: used by more than one token")
        if digest in digests:
            raise ConfigError(f"{source}: token {label!r}: sha256: the same hash as another token")
        labels.add(label)
        digests.add(digest)
        tokens.append(Token(label, frozenset(entry["clients"]), digest))
    return TokenTable(tokens)


def load(path: str | Path | None = None, environ: Mapping[str, str] | None = None) -> TokenTable:
    """The deployment's tokens. Raises ConfigError when the file is missing, unreadable or invalid."""
    location = Path(path) if path is not None else config_path(environ)
    try:
        data = server_config.read(location)
    except FileNotFoundError as e:
        raise ConfigError(f"no server config at {location}; copy config/pv-memory.example.yaml there, or set "
                          f"{CONFIG_ENV} to its path") from e
    except server_config.Unreadable as e:
        raise ConfigError(f"{location}: could not be read: {e}") from e
    return parse(data, str(location))


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_token() -> tuple[str, str]:
    """A new random token (32 bytes, URL-safe base64) and its SHA-256 hex digest."""
    token = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode().rstrip("=")
    return token, hash_token(token)
