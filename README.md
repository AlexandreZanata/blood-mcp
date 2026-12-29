# blood-mcp

[![CI](https://github.com/AlexandreZanata/blood-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/AlexandreZanata/blood-mcp/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/AlexandreZanata/blood-mcp)](https://github.com/AlexandreZanata/blood-mcp/releases)
[![Blood](https://img.shields.io/badge/Blood-0.0.25%20%7C%200.0.26-b91c1c)](https://blood-lang.org)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

**Local MCP server and SQLite-backed exact index for your installed [Blood](https://blood-lang.org) toolchain — written in Blood itself.**

Pre-alpha languages move fast: `blood 0.0.25` today, breaking changes next week. AI coding agents (OpenCode, Claude Code, Codex, Cursor) routinely hallucinate old syntax, wrong `needs`/`fails` effect rows, or removed stdlib functions.

`blood-mcp` runs **100% offline** (explicitly **no `.Net` capability** in `package.blood`), automatically indexes the exact `std.sig`, `pkg.sig`, `examples/`, and `references/errors.md` shipped with the Blood compiler on your machine into a local SQLite database (`bsqlite`), and exposes them — plus live `blood check`, `blood lint`, `blood test`, `blood verify`, `blood map`, `blood show`, and compact `blood guide` bridges — over **MCP stdio**.

## Why Blood?

- **Built with Blood's own first-party stack:** [`mcp`](https://github.com/anomalyco/blood), `mcp.stdio`, and `bsqlite` (pure-Blood SQLite 3).
- **Minimal capability manifest:** `caps: [.Clock, .Env, .Fs, .Process, .Stdio]` — provably zero network access.
- **Compiler-version matched:** automatically keys its SQLite index to `blood --version` and rebuilds when you upgrade toolchains.
- **Fix-hint enrichment:** `blood_check` runs `blood --json check` and automatically attaches matching `Raised when` / `Fix` rows from the installed `references/errors.md`.

## Tools

| Tool | Description |
|---|---|
| `blood_info` | Installed compiler version, toolchain paths, and SQLite index counts. |
| `blood_search_symbols` | Multi-token, exact-segment-ranked, effect-aware SQL search over all indexed `std.sig` + `pkg.sig` rows (`scope`, `kind`, `pkg`, `needs`, `fails`, `limit`). Defaults to `format="compact"` (1 line per signature, −84% bytes); pass `format="json"` for full records. |
| `blood_get_symbol` | Exact indexed signatures for a symbol, plus optional `blood show --sig` in a project directory. |
| `blood_guide` | Search or read all 16 `blood guide` topics (**100 indexed `## ` sections** in `bsqlite`, zero subprocesses). Pass `query` to find matching sections across all topics in ONE call, or `topic` (+ optional `section` heading filter, UTF-8-safe `max_chars`, or `format="json"`). |
| `blood_examples` | Search bundled `share/skill/examples/*.blood` by **both filename and full source content** (multi-word queries with snippets from `bsqlite`), list all, or read one via `name`. |
| `blood_diagnostics_ref` | Look up checker diagnostic codes (e.g. `view_escapes`, `service_wiring`, `moved_read_param`). |
| `blood_check` | Prefer over shell: run `blood --json check` and auto-attach matching `Raised when` / `Fix` hints from `errors.md` (`include_raw: false` default). |
| `blood_lint` | Prefer over shell: run `blood --json lint` (optional `--dead`) and return compact structured `findings` (`include_raw: false` default). |
| `blood_test` | Prefer over shell: run `blood --json test` (`targets`, `filter`, `exact`, `tags`, `skip_tags`, `fail_fast`, `list_only`, `engine`, `seed`, `replay`, `include_raw`) returning structured counts and refusals. |
| `blood_verify` | One-call verification: runs enriched `blood check`, then `blood test` and `blood lint` (both skipped if check fails), returning one compact structured verdict with parsed `lint_findings` (`include_raw: false` default). |
| `blood_project_map` | Run `blood --json map` (`--sig`, `--deps`, `--hotspots`, `--smells`, `--outline`, optional UTF-8-safe `max_chars`). |
| `blood_reindex` | Rebuild the local SQLite index (handy right after `blood update`). |

## Resources

- `blood://info`
- `blood://references/errors.md`
- `blood://references/traps.md`
- `blood://references/language.md`
- `blood://migrations/UPGRADE.md`
- `blood://SKILL.md`

## Install

### Prebuilt binaries (Linux `x86_64`, Linux `arm64`, macOS `arm64`)

Download the latest release binary matching your platform and verify its SHA-256 checksum (no Clang required to run MCP index/search/VM checks):

```sh
# Target: linux-x86_64 | linux-arm64 | macos-arm64
TARGET=linux-x86_64
curl -fsSL -o "blood-mcp-$TARGET" "https://github.com/AlexandreZanata/blood-mcp/releases/latest/download/blood-mcp-$TARGET"
curl -fsSL -o "blood-mcp-$TARGET.sha256" "https://github.com/AlexandreZanata/blood-mcp/releases/latest/download/blood-mcp-$TARGET.sha256"
sha256sum -c "blood-mcp-$TARGET.sha256"   # macOS: shasum -a 256 -c "blood-mcp-$TARGET.sha256"
chmod +x "blood-mcp-$TARGET"
mkdir -p ~/.local/bin && mv "blood-mcp-$TARGET" ~/.local/bin/blood-mcp
rm -f "blood-mcp-$TARGET.sha256"
```

### Build from source

Requires Blood (`0.0.25+`) and Clang 16+ (or `BLOOD_CC=/path/to/clang`):

```sh
# If your installed Blood version differs from package.lock (e.g. 0.0.26 vs 0.0.25):
blood pkg update

blood check
blood test
blood lint
blood build --release -o ./blood-mcp
```

Quick CLI usage:

```sh
./blood-mcp --version
./blood-mcp doctor          # check toolchain, index health, and Clang/BLOOD_CC
./blood-mcp config opencode # print ready-to-paste snippet (opencode|claude|codex|cursor)
./blood-mcp reindex
./blood-mcp info
./blood-mcp search "json decode"
./blood-mcp serve           # default when run with no arguments (MCP stdio)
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

## Validation & Case Studies

* **Full Validation Report (`v0.4.0` → `v1.0.0`):** [VALIDATION.md](VALIDATION.md) — **26/26 Blood tests**, **0 lint findings**, **66 adversarial/protocol/ranking/guide/security checks**, **100 indexed guide sections** (zero subprocesses), **3.2 ms** warm startup, **16.72 ms p50**, **15.60 MB steady-state RSS**, compact defaults (−84.3% search bytes, −82.9% verify bytes vs `v0.4.0`), and 3-task `/tmp` LLM validation (**3/3 clean exits, 15/15 tests, 0 lint E/W, 0 `blood-lint.json`**).
* **v0.2 baseline (`blood-mcp` OFF vs ON):** [case-studies/deepseek-v4.1-flash-validation/REPORT.md](case-studies/deepseek-v4.1-flash-validation/REPORT.md)
* **v0.3 `/tmp`-isolated follow-up:** [case-studies/deepseek-v4.1-flash-validation/REPORT_V03.md](case-studies/deepseek-v4.1-flash-validation/REPORT_V03.md)
* **Changelog:** [CHANGELOG.md](CHANGELOG.md)

## Contributing & Security

* [CONTRIBUTING.md](CONTRIBUTING.md) — core invariants (zero `.Net`, zero lint findings) and verification commands
* [SECURITY.md](SECURITY.md) — offline threat model, path traversal defense, and reporting advisories

## Status

**`v1.0.0`** — validated on Blood `0.0.25` (local) and `0.0.26` (GitHub Actions CI/Release matrix for `linux-x86_64`, `linux-arm64`, and `macos-arm64`). Blood's first-party `mcp`, `mcp.stdio`, and `bsqlite` packages are marked early and may evolve before Blood 1.0. Run `python3 scripts/validate_product.py ./blood-mcp` after upgrading toolchains.

## License

[MIT](LICENSE)
