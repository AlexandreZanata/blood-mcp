# Changelog

All notable changes to `blood-mcp` are documented here.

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
