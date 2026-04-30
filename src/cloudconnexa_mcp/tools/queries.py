"""Read-only MCP tools for CloudConnexa.

The CloudConnexa Public API is exposed as a single GraphQL endpoint, so the
core tool surface is:

* ``graphql_schema``  — fetch the SDL so the LLM can discover queryable types.
* ``graphql_query``   — execute an arbitrary GraphQL **query** (mutations and
  subscriptions are rejected client-side).
* ``get_tenant``      — return the active tenant string parsed from the client
  ID; useful for scoping prompts.
* ``get_current_date``— UTC ISO-8601 timestamp; helpful when the LLM needs to
  build relative time windows for ``sessions`` / ``visitedDomains`` queries.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from cloudconnexa_mcp import state
from cloudconnexa_mcp.client import ReadOnlyViolation


def get_tenant() -> str:
    """Return the active CloudConnexa tenant identifier.

    The tenant is parsed from the configured ``client_id`` (format
    ``<id>.<tenant>``). Use this to scope prompts when the user has access
    to multiple CloudConnexa orgs.
    """
    return state.client().tenant


def get_current_date() -> str:
    """Return the current UTC date and time in ISO-8601 format.

    Useful when constructing ``startHour`` / ``startDate`` / ``endDate``
    arguments for time-windowed CloudConnexa GraphQL queries
    (``sessions``, ``visitedDomains``, etc.).
    """
    return datetime.now(timezone.utc).isoformat()


def graphql_schema() -> str:
    """Return the CloudConnexa GraphQL schema (SDL).

    Always call this first when you do not yet know what fields are
    available. The schema lists every read-only query, type, and argument
    the API exposes (hosts, networks, users, sessions, DNS records, etc.).
    """
    return state.client().fetch_schema()


def graphql_query(
    query: str,
    variables: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Execute a read-only GraphQL query against the CloudConnexa Public API.

    Only ``query`` operations are accepted — mutations and subscriptions are
    rejected before any network call. Discover the available fields with
    ``graphql_schema`` first.

    Args:
        query: GraphQL query document, e.g.
            ``"query { hosts { id name } }"``.
        variables: Optional GraphQL variables dictionary.

    Returns:
        The ``data`` portion of the GraphQL response as a dict.
    """
    try:
        return state.client().execute_query(query, variables)
    except ReadOnlyViolation as exc:
        # Re-raise as a plain ValueError so MCP surfaces a clean message.
        raise ValueError(str(exc)) from exc
