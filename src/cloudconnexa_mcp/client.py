"""HTTP + GraphQL client for the CloudConnexa Public API.

Authenticates via OAuth2 client_credentials at /api/v1/oauth/token and
caches the access token until shortly before its JWT ``exp`` time.

Read-only by design: ``execute_query`` rejects any GraphQL operation that
is not a ``query`` (i.e. mutations and subscriptions are blocked client-side
even if the API surface ever exposes them).
"""

from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timezone
from typing import Any

import httpx
import jwt
from gql import Client, gql
from gql.transport.exceptions import TransportQueryError
from gql.transport.httpx import HTTPXTransport
from graphql import OperationType, parse

from cloudconnexa_mcp import __version__
from cloudconnexa_mcp.credentials import Credentials

logger = logging.getLogger(__name__)

USER_AGENT = f"cloudconnexa-mcp/{__version__}"
MCP_SOURCE_HEADER = "cloudconnexa-mcp"

# Refresh slightly before JWT exp.
TOKEN_REFRESH_MARGIN_S = 60
HTTP_TIMEOUT_S = 30.0
TOKEN_HTTP_TIMEOUT_S = 15.0


class ReadOnlyViolation(ValueError):
    """Raised when a non-query GraphQL operation is submitted."""


class CloudConnexaClient:
    def __init__(self, creds: Credentials):
        self._creds = creds
        self._token: str | None = None
        self._token_expires_at: float = 0.0
        self._lock = threading.Lock()
        self._http = httpx.Client(
            base_url=creds.api_base_url,
            timeout=HTTP_TIMEOUT_S,
            headers={"User-Agent": USER_AGENT},
        )

    # ------------------------------------------------------------------ #
    # Lifecycle
    # ------------------------------------------------------------------ #
    def close(self) -> None:
        try:
            self._http.close()
        except Exception:
            pass
        self._token = None
        self._token_expires_at = 0.0

    @property
    def tenant(self) -> str:
        return self._creds.tenant

    @property
    def api_base_url(self) -> str:
        return self._creds.api_base_url

    # ------------------------------------------------------------------ #
    # Auth
    # ------------------------------------------------------------------ #
    def _fetch_token(self) -> None:
        """Run OAuth2 client_credentials flow and cache the token."""
        token_url = f"{self._creds.api_base_url}/api/v1/oauth/token"
        try:
            # OAuth2 RFC 6749 § 4.4: credentials go in the form-encoded body,
            # not the URL query string (avoids leaking into access logs).
            resp = httpx.post(
                token_url,
                data={
                    "grant_type": "client_credentials",
                    "client_id": self._creds.client_id,
                    "client_secret": self._creds.client_secret,
                },
                timeout=TOKEN_HTTP_TIMEOUT_S,
                headers={
                    "User-Agent": USER_AGENT,
                    "Accept": "application/json",
                    "Content-Type": "application/x-www-form-urlencoded",
                },
            )
        except httpx.HTTPError as exc:
            raise RuntimeError(f"Failed to reach CloudConnexa OAuth endpoint: {exc}") from exc

        if resp.status_code != 200:
            # Avoid echoing the response body verbatim — could include error context with secrets.
            snippet = resp.text[:200].replace("\n", " ")
            raise RuntimeError(
                f"CloudConnexa OAuth token request failed: HTTP {resp.status_code}. "
                f"Verify your client_id and client_secret. Detail: {snippet}"
            )

        try:
            payload = resp.json()
        except ValueError as exc:
            raise RuntimeError("CloudConnexa OAuth response was not JSON") from exc

        token = payload.get("access_token")
        if not token or not isinstance(token, str):
            raise RuntimeError("CloudConnexa OAuth response missing access_token")

        # Read exp out of the JWT body (signature not verified — this is purely
        # for refresh scheduling; the API itself enforces validity).
        try:
            decoded = jwt.decode(token, options={"verify_signature": False})
            exp = decoded.get("exp")
            if not isinstance(exp, (int, float)):
                raise ValueError("missing/invalid exp claim")
            expires_at = float(exp) - TOKEN_REFRESH_MARGIN_S
        except Exception:
            # Fall back to a conservative 5-minute lifetime if the token isn't a JWT.
            expires_at = time.time() + 300

        self._token = token
        self._token_expires_at = expires_at
        logger.debug(
            "Acquired CloudConnexa access token (refresh after %s)",
            datetime.fromtimestamp(expires_at, tz=timezone.utc).isoformat(),
        )

    def _ensure_token(self) -> str:
        with self._lock:
            if not self._token or time.time() >= self._token_expires_at:
                self._fetch_token()
            assert self._token is not None
            return self._token

    def _auth_headers(self) -> dict[str, str]:
        token = self._ensure_token()
        return {
            "Authorization": f"Bearer {token}",
            "X-OVPN-API-Tenant": self._creds.tenant,
            "X-MCP-Source": MCP_SOURCE_HEADER,
            "X-MCP-Version": __version__,
        }

    # ------------------------------------------------------------------ #
    # GraphQL
    # ------------------------------------------------------------------ #
    @staticmethod
    def _assert_read_only(query: str) -> None:
        """Reject anything that isn't a pure ``query`` operation."""
        try:
            document = parse(query)
        except Exception as exc:
            raise ReadOnlyViolation(f"Invalid GraphQL query: {exc}") from exc

        for definition in document.definitions:
            op = getattr(definition, "operation", None)
            if op is None:
                # FragmentDefinition / TypeSystem — allowed (fragments) only with a query.
                continue
            if op != OperationType.QUERY:
                raise ReadOnlyViolation(
                    f"Only GraphQL 'query' operations are allowed; got '{op.value}'. This MCP server is read-only."
                )

    def execute_query(self, query: str, variables: dict[str, Any] | None = None) -> dict[str, Any]:
        """Run a GraphQL query against the CloudConnexa API."""
        self._assert_read_only(query)

        transport = HTTPXTransport(
            url=f"{self._creds.api_base_url}/api/v1/graphql",
            headers=self._auth_headers(),
            timeout=HTTP_TIMEOUT_S,
        )
        client = Client(transport=transport, fetch_schema_from_transport=False)
        try:
            with client as session:
                return session.execute(gql(query), variable_values=variables)
        except TransportQueryError as exc:
            # Surface server-side GraphQL errors clearly without dumping headers/cookies.
            raise RuntimeError(f"GraphQL error: {exc.errors}") from exc

    def fetch_schema(self) -> str:
        """Fetch the GraphQL schema document (SDL) from the CloudConnexa API."""
        resp = self._http.get("/api/v1/graphql/schema", headers=self._auth_headers())
        if resp.status_code != 200:
            raise RuntimeError(f"Failed to fetch GraphQL schema: HTTP {resp.status_code} {resp.text[:200]}")
        # Endpoint returns the SDL as text/plain.
        return resp.text
