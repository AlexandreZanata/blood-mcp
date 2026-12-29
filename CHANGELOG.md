# Changelog

All notable changes to `blood-mcp` are documented here.

## [1.0.0] - 2026-12-29

### Added
- **`blood-mcp config [client] [bin_path]`** CLI subcommand emitting ready-to-paste snippets for `opencode`, `claude`, `codex`, and `cursor` (auto-resolves the binary path via `/proc/self/exe` on Linux, `PATH` lookup fallback elsewhere, or explicit `[bin_path]`).
- `CONTRIBUTING.md` (core zero-`.Net` / zero-lint invariants and verification commands) and `SECURITY.md` (offline threat model and advisory reporting).
- `format_client_config` unit test (**26/26 passed**, **0 lint findings**) and `config` CLI checks in `scripts/validate_product.py` (plus `blood-mcp config opencode` in CI).
- `case-studies/validation_v10_tasks.json`: full 3-task `/tmp` validation (`3/3` clean exits, `15/15` tests, `0` lint E/W, **`0` `blood-lint.json`**, `blood-mcp` `16.16–16.26 MB` RSS).

### Fixed
- `scripts/run_v04_task_suite.py`: reads structured `part.state.metadata.metadata.toolCalls` first so `mcp_blood_calls` is never missed when agents destructure/alias `tools.blood` in JS `execute`.
- Pinned GitHub Actions to current Node 24-ready releases (`actions/checkout@v7.0.1`, `actions/upload-artifact@v7.0.2`, `actions/download-artifact@v8.0.2`, `softprops/action-gh-release@v3.1.1`).

## [0.9.0] - 2026-12-29

### Added
- **Indexed `blood guide` search (`guide_sections` table in `bsqlite`):** indexes all **16** built-in Blood guide topics (**100** `## ` sections + whole-topic cards for `overview`/`std`) once per compiler version (`guide_count` meta key triggers automatic cache rebuild from `v0.8.0`).
- **Cross-topic `blood_guide({ query, limit, max_chars, format })`:** tokenized ranked search across all 100 sections in ONE SQLite call (zero subprocesses; compact Markdown default capped at `3,500` bytes). Normal topic/section reads also serve straight from SQLite with CLI fallback.
- `guide_count` added to `IndexStats` and `DoctorReport`; `known_guide_topics()` is now the single source of truth shared by indexing and `is_known_guide_topic`.
- 2 new Blood unit tests (**25/25 passed**, **0 lint findings**) and 3 new checks in `scripts/validate_product.py` (**66 assertions**).
- `case-studies/validation_v09_tasks.json`: isolated `/tmp` `deepseek-v4.1-flash` benchmark (`json_ledger`: **`blood_guide` calls `10 → 6`, CPU `10.38 s` [−76.1% vs `v0.4.0`]**; `semver_lite`: **CPU `5.82 s` [−63.9% vs `v0.4.0`], `1` shell call, `11` procs**).

## [0.8.0] - 2026-12-29

### Changed
- **Exact-segment multi-token ranking** in `store.blood` and `sig_parser.blood`: adds dot-segment and exact-leaf ranking tiers (`name_lc = q` → `leaf_lc = q` → all tokens exact dot-separated segments → all tokens in name + exact leaf → all tokens in name → signature match), with `scope = 'std'` and shorter `name_lc` tie-breakers. Fixes real corpus rankings without `pkg`:
  - `"json decode"` → **`std.json.decode`** #1 (was `jsonrpc.Notification.decode_params`)
  - `"json encode"` → **`std.json.encode`** #1 (was `decimal.Decimal.encode_json_number`)
  - `"map new"` → **`std.Map.new`** #1 (was `arrow.BitmapBuilder.new`)
  - `"sqlite open"` → **`sql.sqlite.Open`** #1 and **`bsqlite.Database.open`** #4 (was `bsqlite.c_bs_open`)
- `blood_get_symbol` now surfaces CLI errors in `project_show` instead of silently returning `""`.

### Added
- Dedicated exact-segment unit test (**23/23** Blood tests, **0 lint findings**) and 3 real-corpus multi-token ranking assertions in `scripts/validate_product.py` (**63 assertions**).
- `case-studies/validation_v08_tasks.json`: isolated `/tmp` `deepseek-v4.1-flash` benchmark (`json_ledger` **−40.7% total tokens / −68.0% CPU** and `semver_lite` **−42.4% input tokens / −55.3% CPU** vs `v0.4.0`; zero `blood-lint.json`).

## [0.7.0] - 2026-12-29

### Added
- **Multi-token `blood_search_symbols`:** space-separated queries (e.g. `"json decode"`, `"fs read_text malformed"`) match all tokens across symbol name, leaf, and signature with literal SQL `LIKE` escaping and aligned `score_symbol` ranking (capped to 8 unique tokens).
- **Structured `blood_lint` & lean `blood_verify`:** `parse_lint_json` parses `findings` (`rule`, `severity`, `file`, `line`, `col`, `message`, `suggestion`), omits raw JSON by default (`include_raw: false`, keeping fallback raw output only on unparsed failures), and skips redundant `blood lint` in `blood_verify` when `blood check` fails. **`compact_verify_bytes`: `2,217 B → 1,430 B` (−35.5% vs `v0.6.0`, −82.9% vs `v0.4.0`).**
- **`blood-mcp doctor` CLI subcommand:** prints JSON diagnostics for toolchain paths, index health/counts, `BLOOD_CC`/`clang` native readiness, and actionable setup hints.
- **`blood://SKILL.md` MCP resource** (6th resource) and UTF-8-safe **`max_chars`** parameter on `blood_project_map`.
- **Multi-platform release workflow** (`.github/workflows/release.yml`): matrix builds & validates `linux-x86_64`, `linux-arm64`, and `macos-arm64` with portable Python SHA-256 generation, followed by a single `publish` job attaching all assets atomically.
- 3 new Blood unit tests (**22/22 passed**, **0 lint findings**) and 6 new checks in `scripts/validate_product.py` (**60 assertions**).

## [0.6.0] - 2026-12-29

### Added
- `.github/workflows/release.yml`: automated release workflow on `v*` tags that verifies (`blood pkg update && blood check && blood test && blood lint && validate_product.py`), builds `blood-mcp-linux-x86_64`, generates `blood-mcp-linux-x86_64.sha256`, and attaches both to the GitHub Release.
- CI, Release, Blood compatibility (`0.0.25 | 0.0.26`), and MIT badges plus prebuilt binary install instructions in `README.md`.
- Cross-client MCP verification documented in `VALIDATION.md` (live tool calls verified on **OpenCode** and **Codex**; MCP stdio health check verified on **Claude Code**, while headless `claude -p` tool-call test could not run due to an expired local OAuth session).
- Fixed `README.md` prebuilt binary SHA-256 verification snippet to match `blood-mcp-linux-x86_64.sha256` target filename.

## [0.5.1] - 2026-12-29

### Fixed
- Declared `jsonrpc` directly in `package.blood` for Blood `0.0.26` (`undeclared_dep`).
- Added `$HOME/.blood/bin` to `$GITHUB_PATH` and `blood pkg update` in `.github/workflows/ci.yml`.
- Resolved binary path via `Path.resolve()` in `scripts/validate_product.py`.
- Validated green on GitHub Actions Ubuntu CI run `52620365521` (`blood 0.0.26`, `1m57s`).

## [0.5.0] - 2026-12-29

### Changed
- **Persistent read-only `bsqlite.Database` handle** inside `serve_stdio` with zero-unsafe atomic hot-swap on `blood_reindex` via `std.mem.replace`. Eliminates per-query reopening of the 9.8 MB SQLite index:
  - Cold reindex: `1,588.4 ms` → **`783.2 ms`** (**2.0× faster**)
  - Warm startup: `13.2 ms` → **`6.6 ms`** (**2.0× faster**)
  - 50-query latency: p50 `39.19 ms` → **`19.56 ms`** (**−50.1%**), p95 `45.65 ms` → **`25.78 ms`** (**−43.5%**)
- **Token-lean default responses:**
  - `blood_search_symbols` defaults to `format: "compact"` (one signature per line; **`2,898 B → 455 B` [−84.3%]**; pass `format: "json"` for full records).
  - `blood_check`, `blood_test`, and `blood_verify` add `include_raw: false` default (`@std.Json(omit_empty: true)` on `raw_json` / `lint_raw_json`; **`blood_verify`: `8,358 B → 2,217 B` [−73.5%]**). Lint JSON is still retained automatically when findings exist.
- Removed 4 unused path-based wrappers in `store.blood` so `blood lint` remains at **0 errors, 0 warnings, 0 advice**.

### Fixed
- **GitHub Actions CI (`.github/workflows/ci.yml`):** added `$HOME/.blood/bin` to `$GITHUB_PATH` (where `https://blood-lang.org/install.sh` installs `blood` on Ubuntu runners).

### Added
- `format_symbols_compact` unit test (total: **19/19** Blood tests) and 2 new assertions in `scripts/validate_product.py` (total: **54 assertions**).
- `case-studies/validation_v05_product.json` and `case-studies/validation_v05_tasks.json`.

## [0.4.0] - 2026-12-29

### Added
- `scripts/validate_product.py`: comprehensive product validation suite (protocol handshake, 12 tools, 5 resources, negative error cases, path traversal rejection, SQL injection & wildcard escaping, UTF-8 safety, corrupted cache recovery, 4-process concurrent reads, and 50-query latency/RSS benchmark) — wired into GitHub Actions CI.
- `escape_like_literal`: escapes SQL `LIKE` wildcards (`\`, `%`, `_`) with `ESCAPE '\'` so symbol and diagnostic searches match literally (e.g. `read_text` no longer matches `readXtext`).
- Smart `blood_guide` target resolution (`resolve_guide_target`): when `topic` is empty or `"list"` and `section` names a built-in guide topic, promotes `section` to `topic` (fixing the v0.3 trace mistake where DeepSeek V4.1 Flash called `blood_guide({ section: "overview" })`).
- 4 new Blood tests (total: **18/18**): `resolve_guide_target`, `escape_like_literal`, legacy `v0.2` cache auto-rebuild migration, and literal `LIKE` wildcard matching.
- Multi-task `/tmp`-isolated validation suite across 3 diverse Blood tasks with DeepSeek V4.1 Flash + OpenCode.

### Fixed
- `run_case_study.py`: `classify_proc` now inspects executable basename/`argv[0]` instead of substring matching `cmdline`, eliminating phantom `blood-mcp` RSS attribution in control runs.

## [0.3.0] - 2026-12-29

### Added
- Content-indexed `examples` table in `bsqlite` (`example_count`) with multi-word token search and ranked source snippets in `blood_examples`.
- Compact plain-Markdown default output for `blood_guide`, plus `section` (`## ` heading filter), UTF-8-safe `max_chars`, and optional `format: "json"`.
- `blood_verify` one-call verification tool combining enriched `blood check`, `blood test`, and `blood lint`.
- Sharper tool descriptions for `blood_check`, `blood_lint`, and `blood_test`, plus `/tmp`-isolated v0.3 case study report (`REPORT_V03.md`).

## [0.2.0] - 2026-12-29

### Added
- Global SQL-side ranking (`ORDER BY CASE ... END, name_lc LIMIT ?`) removing the pre-ranking `LIMIT 500` bottleneck across all 25,716 symbols.
- Structured `blood_test` MCP tool wrapping `blood --json test` (filters, tags, engine, seed, replay, refusals).
- Initial monitored A/B case study with DeepSeek V4.1 Flash + OpenCode (`REPORT.md`).

## [0.1.0] - 2026-12-29

### Added
- Initial Blood MCP stdio server using `mcp`, `mcp.stdio`, and `bsqlite` with explicit minimal capabilities (`caps: [.Clock, .Env, .Fs, .Process, .Stdio]` — no `.Net`).
