# blood-mcp

**Local MCP server and SQLite-backed exact index for your installed [Blood](https://blood-lang.org) toolchain — written in Blood itself.**

Pre-alpha languages move fast: `blood 0.0.25` today, breaking changes next week. AI coding agents (OpenCode, Claude Code, Codex, Cursor) routinely hallucinate old syntax, wrong `needs`/`fails` effect rows, or removed stdlib functions.

`blood-mcp` runs **100% offline** (explicitly **no `.Net` capability** in `package.blood`), automatically indexes the exact `std.sig`, `pkg.sig`, `examples/`, and `references/errors.md` shipped with the Blood compiler on your machine into a local SQLite database (`bsqlite`), and exposes them — plus live `blood check`, `blood lint`, `blood map`, `blood show`, and `blood guide` bridges — over **MCP stdio**.

## Why Blood?

- **Built with Blood's own first-party stack:** [`mcp`](https://github.com/anomalyco/blood), `mcp.stdio`, and `bsqlite` (pure-Blood SQLite 3).
- **Minimal capability manifest:** `caps: [.Clock, .Env, .Fs, .Process, .Stdio]` — provably zero network access.
- **Compiler-version matched:** automatically keys its SQLite index to `blood --version` and rebuilds when you upgrade toolchains.
- **Fix-hint enrichment:** `blood_check` runs `blood --json check` and automatically attaches matching `Raised when` / `Fix` rows from the installed `references/errors.md`.

## Tools

| Tool | Description |
|---|---|
| `blood_info` | Installed compiler version, toolchain paths, and SQLite index counts. |
| `blood_search_symbols` | Global SQL-ranked, effect-aware search over all indexed `std.sig` + `pkg.sig` rows (no pre-ranking truncation; filter by `scope`, `kind`, `pkg`, `needs`, `fails`, `limit`). |
| `blood_get_symbol` | Exact indexed signatures for a symbol, plus optional `blood show --sig` in a project directory. |
| `blood_guide` | Live `blood --json guide <topic>` output straight from the installed compiler. |
| `blood_examples` | List, filter, or read bundled `share/skill/examples/*.blood` files. |
| `blood_diagnostics_ref` | Look up checker diagnostic codes (e.g. `view_escapes`, `service_wiring`, `moved_read_param`). |
| `blood_check` | Run `blood --json check` on a project and enrich diagnostics with `errors.md` fix hints. |
| `blood_lint` | Run `blood --json lint` (optional `--dead`) on a project. |
| `blood_test` | Run `blood --json test` with optional `targets`, `filter` (`-k`), `exact`, `tags`, `skip_tags`, `fail_fast`, `list_only`, `engine` (`auto`/`vm`/`native`), `seed`, and `replay`, returning structured counts and refusals. |
| `blood_project_map` | Run `blood --json map` (`--sig`, `--deps`, `--hotspots`, `--smells`, `--outline`). |
| `blood_reindex` | Rebuild the local SQLite index (handy right after `blood update`). |

## Resources

- `blood://info`
- `blood://references/errors.md`
- `blood://references/traps.md`
- `blood://references/language.md`
- `blood://migrations/UPGRADE.md`

## Build

Requires Blood (`0.0.25+`) and Clang 16+ (or `BLOOD_CC=/path/to/clang`):

```sh
blood check
blood test
blood lint
blood build --release -o ./blood-mcp
```

Quick CLI usage:

```sh
./blood-mcp --version
./blood-mcp reindex
./blood-mcp info
./blood-mcp search read_text
./blood-mcp serve   # default when run with no arguments (MCP stdio)
```

## Configure your MCP client

### OpenCode (`opencode.json`)

```json
{
  "mcp": {
    "blood": {
      "type": "local",
      "command": ["/path/to/blood-mcp"],
      "enabled": true
    }
  }
}
```

### Claude Code

```sh
claude mcp add blood -- /path/to/blood-mcp
```

### Codex (`~/.codex/config.toml`)

```toml
[mcp_servers.blood]
command = "/path/to/blood-mcp"
```

### Cursor / generic MCP stdio JSON

```json
{
  "mcpServers": {
    "blood": {
      "command": "/path/to/blood-mcp"
    }
  }
}
```

## Environment variables

| Variable | Purpose |
|---|---|
| `BLOOD_BIN` | Override the `blood` executable path (defaults to `blood` on `PATH`). |
| `BLOOD_TOOLCHAIN_DIR` | Override the toolchain root directory (must contain `share/skill/std.sig`). |
| `BLOOD_MCP_CACHE` | Override where `index-*.db` SQLite files are stored (defaults to `$XDG_CACHE_HOME/blood-mcp` or `~/.cache/blood-mcp`). |

## Case Study

See [case-studies/deepseek-v4.1-flash-validation/REPORT.md](case-studies/deepseek-v4.1-flash-validation/REPORT.md) for a monitored A/B run (`opencode v2.5.1` + `opencode-go/deepseek-v4.1-flash`, `blood-mcp` OFF vs ON) measuring wall time, CPU, continuous 50 ms process-tree RSS, tokens, and tool calls — including honest trade-offs and v0.3 takeaways.

## Status

Early MVP targeting Blood `0.0.25` (pre-alpha). Blood's first-party `mcp`, `mcp.stdio`, and `bsqlite` packages are marked early and may change before Blood 1.0.

## License

[MIT](LICENSE)
