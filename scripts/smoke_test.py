"""Smoke test for cloudconnexa-mcp.

Run AFTER storing credentials in WCM:

    uv run python scripts/smoke_test.py

Calls each MCP tool once against the real CloudConnexa API and prints a
concise pass/fail summary. Fails fast on first error.
"""

from __future__ import annotations

import sys
import traceback

from cloudconnexa_mcp import state
from cloudconnexa_mcp.tools.queries import (
    get_current_date,
    get_tenant,
    graphql_query,
    graphql_schema,
)


def _truncate(value: str, n: int = 200) -> str:
    one_line = value.replace("\n", " ").replace("\r", " ")
    return one_line if len(one_line) <= n else one_line[:n] + "..."


def _run(name: str, fn) -> bool:  # type: ignore[no-untyped-def]
    print(f"[ ] {name} ...", end=" ", flush=True)
    try:
        result = fn()
    except Exception as exc:
        print("FAIL")
        traceback.print_exc()
        print(f"    error: {exc}")
        return False

    if isinstance(result, str):
        print(f"OK -> {_truncate(result)}")
    elif isinstance(result, dict):
        keys = list(result.keys())
        print(f"OK -> dict with keys {keys[:5]}{'...' if len(keys) > 5 else ''}")
    else:
        print(f"OK -> {type(result).__name__}")
    return True


def main() -> int:
    print("Initialising cloudconnexa client...")
    state.init()
    try:
        ok = True
        ok &= _run("get_tenant", get_tenant)
        ok &= _run("get_current_date", get_current_date)
        ok &= _run("graphql_schema", graphql_schema)
        ok &= _run(
            "graphql_query (introspection: queryType.name)",
            lambda: graphql_query("query { __schema { queryType { name } } }"),
        )
        # Verify the read-only guard rejects mutations even when the API would.
        try:
            graphql_query("mutation { dummy }")
            print("[!] read-only guard FAILED to block mutation")
            ok = False
        except ValueError as exc:
            print(f"[OK] read-only guard blocked mutation: {_truncate(str(exc))}")

        print()
        print("RESULT:", "PASS" if ok else "FAIL")
        return 0 if ok else 1
    finally:
        state.shutdown()


if __name__ == "__main__":
    sys.exit(main())
