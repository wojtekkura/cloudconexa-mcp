"""FastMCP server bootstrap for cloudconnexa-mcp."""

from __future__ import annotations

import logging
import os
import sys

from mcp.server.fastmcp import FastMCP

from cloudconnexa_mcp import state
from cloudconnexa_mcp.tools.queries import (
    get_current_date,
    get_tenant,
    graphql_query,
    graphql_schema,
)

mcp = FastMCP("cloudconnexa-mcp")
mcp.add_tool(get_tenant)
mcp.add_tool(get_current_date)
mcp.add_tool(graphql_schema)
mcp.add_tool(graphql_query)


def _configure_logging() -> None:
    # Logs go to stderr so they don't pollute the stdio MCP transport on stdout.
    level = os.environ.get("CLOUDCONNEXA_LOG_LEVEL", "INFO").upper()
    logging.basicConfig(
        level=getattr(logging, level, logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        stream=sys.stderr,
    )


def run_stdio() -> None:
    _configure_logging()
    state.init()
    try:
        mcp.run(transport="stdio")
    finally:
        state.shutdown()
