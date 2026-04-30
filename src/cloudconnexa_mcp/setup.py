"""Entry points for the credential setup / delete CLIs."""

from __future__ import annotations

import sys

from cloudconnexa_mcp.credentials import run_delete, run_setup


def main_setup() -> None:
    try:
        run_setup()
    except KeyboardInterrupt:
        print("\nAborted.")
        sys.exit(1)


def main_delete() -> None:
    try:
        run_delete()
    except KeyboardInterrupt:
        print("\nAborted.")
        sys.exit(1)
