"""Credential resolution for cloudconnexa-mcp.

Credentials are stored in the OS credential store via the ``keyring`` library
(Windows Credential Manager / macOS Keychain / Linux Secret Service).

Resolution order: environment variables first (for CI / one-off overrides),
then keyring. The Claude Desktop config never needs to contain secrets.
"""

from __future__ import annotations

import getpass
import logging
import os
import sys
from dataclasses import dataclass

import keyring
import keyring.backends.fail

logger = logging.getLogger(__name__)

# Each credential lives under its own target so a single ``cmdkey`` command
# per credential just works on Windows (cmdkey overwrites entries with the
# same target name, so multi-credential schemes need separate targets).
SERVICE_PREFIX = "cloudconnexa-mcp"
SERVICE_CLIENT_ID = f"{SERVICE_PREFIX}:client_id"
SERVICE_CLIENT_SECRET = f"{SERVICE_PREFIX}:client_secret"

# Username field is intentionally generic — only the target matters here.
KEYRING_USER = "api"

ENV_CLIENT_ID = "CLOUDCONNEXA_CLIENT_ID"
ENV_CLIENT_SECRET = "CLOUDCONNEXA_CLIENT_SECRET"

# OpenVPN Public API host suffix. The full host is "<tenant>.api.openvpn.com",
# where tenant is parsed from the client_id. Override only if OpenVPN moves the API.
ENV_API_HOST_SUFFIX = "CLOUDCONNEXA_API_HOST"
DEFAULT_API_HOST_SUFFIX = ".api.openvpn.com"


@dataclass(frozen=True)
class Credentials:
    client_id: str
    client_secret: str
    api_host_suffix: str

    @property
    def tenant(self) -> str:
        # client_id format: "<id>.<tenant>" — original CloudConnexa convention.
        parts = self.client_id.split(".", 1)
        if len(parts) != 2 or not parts[1]:
            raise ValueError(
                "Malformed CloudConnexa client_id: expected '<id>.<tenant>' "
                "(see CloudConnexa Admin > API & Logs > API)."
            )
        return parts[1]

    @property
    def api_base_url(self) -> str:
        return f"https://{self.tenant}{self.api_host_suffix}"


def _keyring_backend_available() -> bool:
    """True if a real OS keyring backend is available.

    On a headless Linux VM with no SecretService / KWallet daemon, ``keyring``
    falls back to ``keyring.backends.fail.Keyring`` which raises on every
    operation. The setup CLIs use this to short-circuit with a helpful message
    pointing at the env-var path instead.
    """
    try:
        backend = keyring.get_keyring()
    except Exception:
        return False
    return not isinstance(backend, keyring.backends.fail.Keyring)


def _keyring_get(service: str) -> str | None:
    """Read a credential, regardless of which username field was used to write it.

    ``cmdkey`` does not let users specify the same username we'd default to,
    so we look up by service alone and accept the first matching credential.
    """
    try:
        cred = keyring.get_credential(service, None)
        if cred and cred.password:
            return cred.password
    except Exception:
        pass
    try:
        # Fallback for keyring backends without get_credential support.
        return keyring.get_password(service, KEYRING_USER)
    except Exception:
        return None


def load_credentials() -> Credentials:
    env_id = os.environ.get(ENV_CLIENT_ID)
    env_secret = os.environ.get(ENV_CLIENT_SECRET)

    client_id = env_id or _keyring_get(SERVICE_CLIENT_ID)
    client_secret = env_secret or _keyring_get(SERVICE_CLIENT_SECRET)
    api_host_suffix = os.environ.get(ENV_API_HOST_SUFFIX, DEFAULT_API_HOST_SUFFIX)

    if not api_host_suffix.startswith("."):
        api_host_suffix = "." + api_host_suffix

    missing = []
    if not client_id:
        missing.append("client_id")
    if not client_secret:
        missing.append("client_secret")

    if missing or client_id is None or client_secret is None:
        joined = ", ".join(missing)
        raise RuntimeError(
            f"Missing CloudConnexa credentials: {joined}. "
            f"Run 'cloudconnexa-mcp-setup' or set "
            f"{ENV_CLIENT_ID} / {ENV_CLIENT_SECRET} environment variables."
        )

    logger.debug(
        "Loaded CloudConnexa credentials: client_id=%s client_secret=%s",
        "env" if env_id else "keyring",
        "env" if env_secret else "keyring",
    )

    return Credentials(
        client_id=client_id,
        client_secret=client_secret,
        api_host_suffix=api_host_suffix,
    )


def run_setup() -> None:
    if not _keyring_backend_available():
        sys.exit(
            "No OS keyring backend is available on this system "
            "(typical on a headless Linux VM with no SecretService/KWallet daemon).\n"
            f"Set {ENV_CLIENT_ID} and {ENV_CLIENT_SECRET} as environment variables instead — "
            "see the 'Linux VM / headless' section in the README."
        )

    print(f"cloudconnexa-mcp credential setup (prefix: {SERVICE_PREFIX})")
    print("Credentials are stored in your OS credential store. Press Enter to keep existing values.\n")

    current_id = _keyring_get(SERVICE_CLIENT_ID) or ""
    if current_id:
        masked = current_id[:6] + "..." if len(current_id) > 6 else "***"
        new_id = input(f"Public API Client ID [{masked}]: ").strip() or current_id
    else:
        new_id = input("Public API Client ID: ").strip()
    if not new_id:
        sys.exit("Aborted: client_id cannot be empty.")
    if "." not in new_id:
        sys.exit(
            "Aborted: CloudConnexa client_id must be in the form '<id>.<tenant>'. "
            "Copy it exactly from CloudConnexa Admin > API & Logs > API."
        )

    current_secret = _keyring_get(SERVICE_CLIENT_SECRET) or ""
    suffix = " [keep existing]" if current_secret else ""
    new_secret = getpass.getpass(f"Public API Client Secret (hidden){suffix}: ").strip() or current_secret
    if not new_secret:
        sys.exit("Aborted: client_secret cannot be empty.")

    keyring.set_password(SERVICE_CLIENT_ID, KEYRING_USER, new_id)
    keyring.set_password(SERVICE_CLIENT_SECRET, KEYRING_USER, new_secret)

    print(f"\nStored credentials under '{SERVICE_CLIENT_ID}' and '{SERVICE_CLIENT_SECRET}'.")
    print("You can now run cloudconnexa-mcp without secrets in the Claude Desktop config.")


def run_delete() -> None:
    if not _keyring_backend_available():
        print(
            "No OS keyring backend is available on this system — nothing to delete. "
            f"If you set credentials via env vars, unset {ENV_CLIENT_ID} and {ENV_CLIENT_SECRET} "
            "in your shell or systemd unit."
        )
        return

    print(f"cloudconnexa-mcp — deleting credentials (prefix: {SERVICE_PREFIX})")
    for service in (SERVICE_CLIENT_ID, SERVICE_CLIENT_SECRET):
        deleted = False
        # The credential may have been stored under any username; iterate.
        for username in (KEYRING_USER, "client_id", "client_secret"):
            try:
                keyring.delete_password(service, username)
                deleted = True
                break
            except keyring.errors.PasswordDeleteError:
                continue
            except Exception as exc:
                print(f"  Error deleting {service}: {exc}")
                break
        # Also try whatever username get_credential returns.
        if not deleted:
            try:
                cred = keyring.get_credential(service, None)
                if cred:
                    keyring.delete_password(service, cred.username)
                    deleted = True
            except Exception:
                pass
        print(f"  {'Deleted' if deleted else 'Not found'}: {service}")
    print("Done.")
