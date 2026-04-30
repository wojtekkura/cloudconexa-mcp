"""CLI entry point for cloudconnexa-mcp."""

from __future__ import annotations

import argparse
import sys


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="cloudconnexa-mcp",
        description="Read-only MCP server for OpenVPN CloudConnexa.",
    )
    parser.add_argument(
        "--mode",
        choices=["stdio"],
        default="stdio",
        help="Transport mode (only 'stdio' is implemented).",
    )
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("serve", help="Run the MCP server (default).")
    sub.add_parser(
        "setup",
        help="Interactively store CloudConnexa client_id/secret in the OS credential store.",
    )
    sub.add_parser(
        "delete-credentials",
        help="Delete stored CloudConnexa credentials from the OS credential store.",
    )

    args = parser.parse_args()
    command = args.command or "serve"

    if command == "setup":
        from cloudconnexa_mcp.setup import main_setup

        main_setup()
        return

    if command == "delete-credentials":
        from cloudconnexa_mcp.setup import main_delete

        main_delete()
        return

    if command == "serve":
        from cloudconnexa_mcp.server import run_stdio

        run_stdio()
        return

    parser.error(f"unknown command: {command}")
    sys.exit(2)
