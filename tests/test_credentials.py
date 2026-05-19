from __future__ import annotations

import pytest

from cloudconnexa_mcp import credentials
from cloudconnexa_mcp.credentials import (
    ENV_API_HOST_SUFFIX,
    ENV_CLIENT_ID,
    ENV_CLIENT_SECRET,
    Credentials,
    load_credentials,
)


def test_tenant_parsed_from_client_id() -> None:
    creds = Credentials(
        client_id="abc123.acme",
        client_secret="s",
        api_host_suffix=".api.openvpn.com",
    )
    assert creds.tenant == "acme"
    assert creds.api_base_url == "https://acme.api.openvpn.com"


def test_malformed_client_id_raises() -> None:
    creds = Credentials(client_id="no-tenant-here", client_secret="s", api_host_suffix=".api.openvpn.com")
    with pytest.raises(ValueError):
        _ = creds.tenant


def test_empty_tenant_raises() -> None:
    creds = Credentials(client_id="abc.", client_secret="s", api_host_suffix=".api.openvpn.com")
    with pytest.raises(ValueError):
        _ = creds.tenant


def test_env_vars_load_when_keyring_backend_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    """Headless Linux VM scenario: no keyring backend, but env vars are set.

    `_keyring_get` swallows the exception, the `or` short-circuit picks the env
    value, and `load_credentials()` succeeds without ever needing the keyring.
    """

    def _broken(*_args: object, **_kwargs: object) -> object:
        raise RuntimeError("No keyring backend available")

    monkeypatch.setattr("keyring.get_credential", _broken)
    monkeypatch.setattr("keyring.get_password", _broken)
    monkeypatch.setenv(ENV_CLIENT_ID, "envid.envtenant")
    monkeypatch.setenv(ENV_CLIENT_SECRET, "env-secret")
    monkeypatch.delenv(ENV_API_HOST_SUFFIX, raising=False)

    creds = load_credentials()

    assert creds.client_id == "envid.envtenant"
    assert creds.client_secret == "env-secret"
    assert creds.tenant == "envtenant"
    assert creds.api_base_url == "https://envtenant.api.openvpn.com"


def test_env_vars_take_precedence_over_keyring(monkeypatch: pytest.MonkeyPatch) -> None:
    """Env var wins when both env and keyring would supply a value."""
    monkeypatch.setattr(credentials, "_keyring_get", lambda _service: "keyring-value")
    monkeypatch.setenv(ENV_CLIENT_ID, "envid.envtenant")
    monkeypatch.setenv(ENV_CLIENT_SECRET, "env-secret")
    monkeypatch.delenv(ENV_API_HOST_SUFFIX, raising=False)

    creds = load_credentials()

    assert creds.client_id == "envid.envtenant"
    assert creds.client_secret == "env-secret"


def test_missing_credentials_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    """No env vars and no keyring → clear error mentioning both fallbacks."""
    monkeypatch.setattr(credentials, "_keyring_get", lambda _service: None)
    monkeypatch.delenv(ENV_CLIENT_ID, raising=False)
    monkeypatch.delenv(ENV_CLIENT_SECRET, raising=False)
    monkeypatch.delenv(ENV_API_HOST_SUFFIX, raising=False)

    with pytest.raises(RuntimeError) as exc_info:
        load_credentials()

    msg = str(exc_info.value)
    assert ENV_CLIENT_ID in msg
    assert ENV_CLIENT_SECRET in msg
