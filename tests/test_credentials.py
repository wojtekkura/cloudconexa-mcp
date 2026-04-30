from __future__ import annotations

import pytest

from cloudconnexa_mcp.credentials import Credentials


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
