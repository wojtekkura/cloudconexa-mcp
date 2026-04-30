"""Process-wide singleton holding the live CloudConnexa client.

Initialised once at server start so each tool invocation reuses the same
authenticated session (and shared OAuth token cache).
"""

from __future__ import annotations

from cloudconnexa_mcp.client import CloudConnexaClient
from cloudconnexa_mcp.credentials import Credentials, load_credentials

_creds: Credentials | None = None
_client: CloudConnexaClient | None = None


def init() -> None:
    global _creds, _client
    _creds = load_credentials()
    _client = CloudConnexaClient(_creds)


def shutdown() -> None:
    global _creds, _client
    if _client is not None:
        _client.close()
    _creds = None
    _client = None


def creds() -> Credentials:
    if _creds is None:
        raise RuntimeError("cloudconnexa_mcp.state.init() has not been called")
    return _creds


def client() -> CloudConnexaClient:
    if _client is None:
        raise RuntimeError("cloudconnexa_mcp.state.init() has not been called")
    return _client
