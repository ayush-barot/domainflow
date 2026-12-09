# Nexora Developer CLI

`cli/nexora_cli.py` is a real HTTP command-line client that communicates with the `/api/v1/dev/*` endpoints using a scoped Developer API key (`X-API-Key`).

## Configuration
Set environment variables or pass `--url` and `--api-key`:
```bash
export NEXORA_API_URL=http://127.0.0.1:8000
export NEXORA_API_KEY=nxk_your_generated_key
```

## Supported Commands
- `python cli/nexora_cli.py whoami` — Verify key identity, scopes, and usage count
- `python cli/nexora_cli.py check my-app` — Check local registry availability (`tools:read` or `domains:read`)
- `python cli/nexora_cli.py domains list` — List owned domain reservations (`domains:read`)
- `python cli/nexora_cli.py domains reserve my-app` — Reserve a domain (`domains:write`)
- `python cli/nexora_cli.py dns list 1` — List desired DNS records (`dns:read`)
- `python cli/nexora_cli.py dns add 1 --type A --value 8.8.8.8 --ttl 300` — Save a desired DNS record (`dns:write`)

Pass `--json` to print structured JSON responses for scripting. Developer API keys cannot access administrator, billing, or password-management endpoints.
