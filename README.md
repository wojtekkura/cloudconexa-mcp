# cloudconnexa-mcp

Read-only [Model Context Protocol](https://modelcontextprotocol.io/) server for the
[OpenVPN CloudConnexa](https://openvpn.net/cloud-vpn/) Public API.

This is an independent re-implementation of OpenVPN's
[`cloudconnexa-mcp-server`](https://github.com/OpenVPN/cloudconnexa-mcp-server),
focused on:

- **No secrets in config files** — `client_id` and `client_secret` are stored in the
  OS credential store (Windows Credential Manager / macOS Keychain / Linux Secret Service)
  via the `keyring` library.
- **Local stdio transport** — runs under `uvx`, no Docker or open ports required.
- **Strict read-only** — only GraphQL `query` operations are accepted; mutations and
  subscriptions are rejected client-side before any network call.

## Requirements

- [`uv`](https://docs.astral.sh/uv/) installed
- Python ≥ 3.10
- A CloudConnexa account with a **Public API Client ID** and **Public API Client Secret**
  (CloudConnexa Admin → **API & Logs → API → Create credentials**;
  ensure *Enable API for this Cloud ID* is **enabled**)

## 1. Store credentials in your OS credential store

### Windows (Credential Manager) — PowerShell

Each credential gets its own target so a single `cmdkey` call per credential
works without overwriting:

```powershell
cmdkey /generic:"cloudconnexa-mcp:client_id"     /user:"api" /pass:"<your client id>.<your tenant>"
cmdkey /generic:"cloudconnexa-mcp:client_secret" /user:"api" /pass:"<your client secret>"
```

To verify:

```powershell
cmdkey /list:"cloudconnexa-mcp:client_id"
cmdkey /list:"cloudconnexa-mcp:client_secret"
```

To delete:

```powershell
cmdkey /delete:"cloudconnexa-mcp:client_id"
cmdkey /delete:"cloudconnexa-mcp:client_secret"
```

Or use the bundled interactive setup:

```powershell
uvx --from "cloudconnexa-mcp @ https://github.com/wojtekkura/cloudconexa-mcp/archive/refs/heads/main.tar.gz" cloudconnexa-mcp setup
```

### macOS / Linux — interactive setup

```bash
uvx --from "cloudconnexa-mcp @ https://github.com/wojtekkura/cloudconexa-mcp/archive/refs/heads/main.tar.gz" cloudconnexa-mcp setup
```

This prompts for both values and stores them via `keyring` (Keychain on macOS,
Secret Service on Linux).

To remove them later:

```bash
uvx --from "cloudconnexa-mcp @ https://github.com/wojtekkura/cloudconexa-mcp/archive/refs/heads/main.tar.gz" cloudconnexa-mcp delete-credentials
```

> **Note** — the tenant is parsed automatically from the `client_id` (CloudConnexa
> issues IDs in the form `<id>.<tenant>`), so no extra config is needed.

### Linux VM / headless (no OS credential store)

A headless Linux VM typically has no `SecretService` daemon running (no
`gnome-keyring` / `kwallet`), so the OS credential store is unavailable. In that
case skip the `setup` command and inject the credentials as **environment
variables** — `load_credentials()` reads env vars first and silently ignores a
missing keyring backend.

For an ad-hoc shell:

```bash
export CLOUDCONNEXA_CLIENT_ID="<your client id>.<your tenant>"
export CLOUDCONNEXA_CLIENT_SECRET="<your client secret>"
cloudconnexa-mcp
```

For a systemd-managed install, use `EnvironmentFile` so the secrets stay off
the process command line and out of the unit file:

```ini
# /etc/systemd/system/cloudconnexa-mcp.service
[Service]
EnvironmentFile=/etc/cloudconnexa-mcp.env
ExecStart=/usr/local/bin/uvx --from "cloudconnexa-mcp @ https://github.com/wojtekkura/cloudconexa-mcp/archive/refs/heads/main.tar.gz" cloudconnexa-mcp
Restart=on-failure
```

The matching `/etc/cloudconnexa-mcp.env` (mode `0600`, owner = service user):

```
CLOUDCONNEXA_CLIENT_ID=<your client id>.<your tenant>
CLOUDCONNEXA_CLIENT_SECRET=<your client secret>
```

Notes:

- `cloudconnexa-mcp setup` needs an interactive TTY, so it isn't useful from a
  systemd unit. On a headless host it detects the missing keyring backend and
  exits with a pointer to this section.
- For a real OS keyring on **desktop** Linux (gnome-keyring / KWallet), install
  the optional extras: `uv pip install "cloudconnexa-mcp[linux-keyring]"`.
  Not needed on a headless VM — env vars cover it.
- Set `CLOUDCONNEXA_LOG_LEVEL=DEBUG` and the server logs at startup which
  source (`env` vs `keyring`) supplied each credential.

## 2. Add to Claude Desktop

Edit `%APPDATA%\Claude\claude_desktop_config.json` (Windows) or
`~/Library/Application Support/Claude/claude_desktop_config.json` (macOS):

```json
{
  "mcpServers": {
    "cloudconnexa": {
      "command": "uvx",
      "args": [
        "--from",
        "cloudconnexa-mcp @ https://github.com/wojtekkura/cloudconexa-mcp/archive/refs/heads/main.tar.gz",
        "cloudconnexa-mcp"
      ]
    }
  }
}
```

No `env:` block is needed — the only configuration is the credential pair stored in
your OS credential store.

Restart Claude Desktop fully after saving.

## Available tools

| Tool | Description |
|---|---|
| `get_tenant` | Return the active CloudConnexa tenant identifier (parsed from `client_id`). |
| `get_current_date` | Current UTC date/time, ISO-8601 — useful for time-windowed queries. |
| `graphql_schema` | Fetch the CloudConnexa GraphQL schema (SDL). Always call first to discover queryable fields. |
| `graphql_query` | Execute a read-only GraphQL `query`. Mutations and subscriptions are rejected. |

The CloudConnexa Public API exposes everything as GraphQL, so the four tools above
cover the full read-only surface (hosts, networks, users, devices, sessions,
DNS records, access groups, organisation settings, SCIM, etc.).

### Example LLM prompts

- *"Discover the CloudConnexa GraphQL schema and list the available query roots."*
- *"Show me all CloudConnexa hosts."*
- *"Which users were online in the last 6 hours?"*
- *"List all DNS records and their target addresses."*

## Environment variables (overrides)

These are normally **not** needed — the OS credential store is sufficient.

| Variable | Purpose |
|---|---|
| `CLOUDCONNEXA_CLIENT_ID` | Override the stored `client_id`. |
| `CLOUDCONNEXA_CLIENT_SECRET` | Override the stored `client_secret`. |
| `CLOUDCONNEXA_API_HOST` | Override API host suffix (default `.api.openvpn.com`). |
| `CLOUDCONNEXA_LOG_LEVEL` | `DEBUG` / `INFO` / `WARNING` (default `INFO`). |

## Development

```bash
uv sync --extra dev
uv run ruff format
uv run ruff check --fix
uv run mypy src/
uv run pytest
```

## Security notes

- Credentials never appear in the Claude Desktop config or process arguments — they
  are read from the OS credential store at startup.
- The OAuth2 access token is held in process memory only and refreshed automatically
  shortly before its JWT `exp` claim.
- All GraphQL operations are parsed locally and any non-`query` operation is rejected
  before any network call is made.
- Token / response bodies are never logged at INFO level. Set
  `CLOUDCONNEXA_LOG_LEVEL=DEBUG` only for local troubleshooting.

## License

Apache 2.0 — matches the upstream OpenVPN project. See [LICENSE](LICENSE).
