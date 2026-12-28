# Hosting the MCP server

The files that run `deweloperuch-mcp --http` on [Fly.io](https://fly.io) ([D24](../../docs/decisions.md)). What the server does over HTTP: [docs/mcp/README.md](../../docs/mcp/README.md#running-over-http).

## First deployment

From the root of the repository, signed in with `fly auth login`:

```
fly apps create deweloperuch-mcp
fly ips allocate-egress --app deweloperuch-mcp -r fra
fly deploy . --config packaging/hosting/fly.toml --dockerfile packaging/hosting/Dockerfile --ha=false
```

App names are global: with another name, change `app` in `fly.toml` and the commands. The server takes its public host from the name (`https://<app>.fly.dev/mcp`).

`--ha=false` matters: by default Fly.io starts two machines, and each would keep its own limit of 1 request per second. `fly scale count` must stay at 1.

The static egress address lets the authors of deweloperuch.pl recognize the server; without it the address changes.

## After each deployment

1. `fly status --config packaging/hosting/fly.toml` shows exactly one machine.
2. `https://<app>.fly.dev/status` answers `{"status": "ok"}`.
3. One call of `search_locations` returns places. A STOP here means that deweloperuch.pl refuses the hosting: stop, change nothing on the client's side to get around it, and write to the authors.

## Operation

- An uptime monitor watches `/status` (503 during a STOP).
- `fly logs` shows each tool, its outcome and its time, never what was asked.
- After a 401, a 403 or a challenge: find the cause first. Then remove the record as the server's user with `fly ssh console` and `setpriv --reuid=server --regid=server --init-groups /app/.venv/bin/deweloperuch stop clear`, and run `fly apps restart`.
- To take the server off the network: `fly scale count 0`.
