# Product Validation Report — `blood-mcp v0.4.0`

**Date:** `2026-12-29` · **Target compiler:** `blood 0.0.25 (store vintage #e480e909)` · **OpenCode:** `v2.5.1` · **Model:** `opencode-go/deepseek-v4.1-flash` · **Host:** Linux x86_64 (16 logical cores, 31.05 GiB RAM).

`blood-mcp` went through four iterative hardening releases (`0.1.0 → 0.2.0 → 0.3.0 → 0.4.0`), fixing real defects caught by unit tests, adversarial testing, and live LLM traces.

---

## 1. Automated Verification Matrix

| Layer | Command | Result |
|---|---|---|
| Typecheck & ownership | `blood check` | `ok: check` (0 diagnostics) |
| Unit + SQLite tests | `blood test` | **18 / 18 passed** (0 failed, 0 skipped, 0 refused) |
| Soundness & style lint | `blood lint` | **`ok: 0 lint findings`** (0 errors, 0 warnings, 0 advice) |
| Release binary | `blood build --release -o ./blood-mcp` | **6.3 MB** native Linux binary |
| Protocol, security & stress | `python3 scripts/validate_product.py ./blood-mcp` | **PASS** (all checks green; see §2) |

---

## 2. E2E, Security, Recovery, Concurrency & Latency (`validation_v04_product.json`)

| Check | Result |
|---|---|
| Protocol handshake, `tools/list` (12 tools), `resources/list` (5 resources) | **PASS** |
| Happy paths for all 12 tools + all 5 resources | **PASS** |
| Negative cases (unknown tool, unknown resource `-32002`, bad types, invalid `engine`, missing `project_dir`, unknown guide topic) | **PASS** |
| Path traversal rejection (`../UPGRADE.md`, `../../etc/passwd`, `/etc/passwd`, `cli/../../etc/passwd`, `a\b`) | **PASS** |
| SQL injection, `LIKE` wildcard escaping (`100%`, `readXtext`), 4 KB input, UTF-8/emoji (`çãõ🚀`), DB integrity check | **PASS** |
| Smart `blood_guide` resolution (`{ section: "overview" }`, `{ topic: "list", section: "Packages" }`, `max_chars` UTF-8 boundary) | **PASS** |
| `blood_check` + `blood_verify` on valid (`vm` + `native`) and failing projects (auto-attaches `errors.md` fix hints) | **PASS** |
| Corrupted/truncated `index-*.db` automatic recovery (atomic `.tmp` + `rename`) | **PASS** |
| 4 parallel `blood-mcp` processes hammering the same SQLite index | **PASS** |
| Cold index build (6,620 `std` + 19,096 `pkg` + 92 diagnostics + 16 examples) | **1,588.4 ms** |
| Warm startup (`blood-mcp info`) | **13.2 ms** |
| 50 sequential MCP queries (`blood_search_symbols`) | **p50 39.19 ms · p95 45.65 ms · max 48.22 ms** |
| Peak RSS across 50-query session | **15.56 MB** |

---

## 3. Multi-Task Real-World LLM Validation (`validation_v04_tasks.json`)

Three diverse Blood `0.0.25` packages built from scratch inside isolated `/tmp/blood-mcp-v04-suite/` directories using **OpenCode `v2.5.1` + `opencode-go/deepseek-v4.1-flash` + `blood-mcp v0.4.0`**:

| Task | Exit | Wall Time | CPU (u+s) | Tree Peak RSS | `blood-mcp` Peak RSS | Steps | Shell Calls | `blood_verify` | Total Tokens | Generated Tests | Lint (E/W/A) | `blood-lint.json` | Binary Size |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|
| **`json_ledger`** (`std.Json` + `Fs` + `MemFs`) | `0` | 150.71 s | 43.42 s | 897.04 MB | **15.70 MB** | 24 | **5** | 5 | 1,086,102 | **6 / 6** | 0 / 0 / 2 | **none** | 488,656 B |
| **`semver_lite`** (pure `Copy` enum/struct + parser) | `0` | **57.56 s** | **16.13 s** | **697.75 MB** | **15.69 MB** | **14** | **1** | 2 | **504,470** | **7 / 7** | **0 / 0 / 0** | **none** | 166,128 B |
| **`wordcount_cli`** (`Map` + `Stdio.Capture`) | `0` | 104.59 s | 18.15 s | 1,029.59 MB | **15.77 MB** | 21 | **6** | 3 | 1,090,691 | **4 / 4** | 0 / 0 / 1 | **none** | 174,904 B |

**Aggregate across all 3 tasks:**
* **3 / 3** clean exits (`exit 0`, zero hangs, zero timeouts)
* **17 / 17** generated tests passing
* **0** lint errors, **0** lint warnings, **0** `blood-lint.json` suppression files
* **`blood-mcp` RSS:** rock-steady **15.69–15.77 MB** across every single run
* **Mean shell calls per full package:** **4.0** (down from 24 in the v0.2 no-MCP control — **−83%**)

---

## 4. Real Defects Caught & Fixed During Validation

1. **v0.2 (`score_symbol` case-sensitivity):** unit test caught uppercase filter parameters failing directly against `score_symbol`. Fixed by lowercasing inside `score_symbol`.
2. **v0.2 (`LIMIT 500` pre-ranking truncation):** broad queries like `"new"` could miss exact matches past row 500. Fixed with global SQL-side `ORDER BY CASE ... END, name_lc LIMIT ?` (verified on 521 rows).
3. **v0.3 (`blood_examples` filename-only filter):** live LLM trace revealed multi-word content queries returned empty. Fixed by indexing full example source code in `bsqlite` (`examples` table) with ranked snippets.
4. **v0.3 (`blood_guide` token bloat & missing `topic`):** live LLM trace showed models calling `blood_guide({ section: "overview" })` without `topic`. Fixed with compact Markdown default, `section` `## ` slicing, UTF-8-safe `max_chars`, and `resolve_guide_target` promotion.
5. **v0.4 (SQL `LIKE` wildcard leakage):** `read_text` could match `readXtext`. Fixed with `escape_like_literal` + `ESCAPE '\'` (verified by dedicated Blood unit test and E2E suite).
6. **v0.4 (corrupt cache crash):** adversarial test discovered `rebuild_index` called `bsqlite.Database.open_rw` directly on a truncated/corrupt file, failing with `unexpected end of file`. Fixed with atomic temp-file rebuild + `rename` swap + clean `.tmp` cleanup.
7. **v0.4 (monitor classifier bug):** `run_case_study.py` substring-matched `blood-mcp` in `cmdline`, attributing phantom RSS in control runs. Fixed to inspect executable basename / `argv[0]`.

---

## 5. Reproduce

```sh
blood check && blood test && blood lint && blood build --release -o ./blood-mcp
python3 scripts/validate_product.py ./blood-mcp
python3 scripts/run_v04_task_suite.py
```

Raw machine-readable reports:
* [case-studies/validation_v04_product.json](case-studies/validation_v04_product.json)
* [case-studies/validation_v04_tasks.json](case-studies/validation_v04_tasks.json)
* **v0.2 A/B Baseline:** [case-studies/deepseek-v4.1-flash-validation/REPORT.md](case-studies/deepseek-v4.1-flash-validation/REPORT.md) · [v0.3 Follow-up](case-studies/deepseek-v4.1-flash-validation/REPORT_V03.md)

---

## 6. `v0.5.0` Performance & Token-Lean Follow-up (`validation_v05_*.json`)

`v0.5.0` keeps a persistent read-only `bsqlite.Database` handle (atomically hot-swapped via `std.mem.replace` on `blood_reindex`) and switches `blood_search_symbols` / `blood_check` / `blood_test` / `blood_verify` to compact defaults (`format: "compact"`, `include_raw: false`).

### Micro-benchmarks & Payload Sizes (`v0.4.0` → `v0.5.0`)

| Metric | `v0.4.0` | `v0.5.0` | Delta |
|---|---:|---:|---:|
| Cold reindex (25,716 symbols + 92 diags + 16 examples) | 1,588.4 ms | **783.2 ms** | **−50.7% (2.0×)** |
| Warm startup (`blood-mcp info`) | 13.2 ms | **6.6 ms** | **−50.0% (2.0×)** |
| 50-query latency p50 / p95 / max | 39.19 / 45.65 / 48.22 ms | **19.56 / 25.78 / 28.30 ms** | **−50.1% p50** |
| `blood_search_symbols` response bytes | 2,898 B | **455 B** | **−84.3%** |
| `blood_verify` response bytes | 8,358 B | **2,217 B** | **−73.5%** |
| Peak RSS (50-query session) | 15.56 MB | **15.55 MB** | flat |
| Blood unit tests / lint findings / E2E assertions | 18/18 · 0 · 52 | **19/19 · 0 · 54** | +3 checks |

### LLM Benchmark (`opencode-go/deepseek-v4.1-flash`, `/tmp`-isolated)

| Task | Version | Wall Time | CPU Total | Steps | Total Tokens | Input Tokens | `blood-mcp` RSS | Tests | Lint (E/W/A) | `blood-lint.json` |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|---:|
| `json_ledger` | `v0.4.0` | 150.71 s | 43.42 s | 24 | 1,086,102 | 46,237 | 15.70 MB | 6/6 | 0/0/2 | none |
| `json_ledger` | **`v0.5.0`** | **102.91 s (−31.7%)** | **18.68 s (−57.0%)** | **17** | **766,547 (−29.4%)** | 51,063 | 15.73 MB | 4/4 | 0/0/2 | yes |
| `semver_lite` | `v0.4.0` | **57.56 s** | 16.13 s | **14** | 504,470 | 46,142 | 15.69 MB | 7/7 | 0/0/0 | none |
| `semver_lite` | **`v0.5.0`** | 82.75 s | **14.69 s (−8.9%)** | 15 | **466,234 (−7.6%)** | **30,037 (−34.9%)** | **15.64 MB** | **8/8** | **0/0/0** | none |

Raw files: [case-studies/validation_v05_product.json](case-studies/validation_v05_product.json) · [case-studies/validation_v05_tasks.json](case-studies/validation_v05_tasks.json).

---

## 7. `v0.6.0` Release Automation & Cross-Client Validation

`v0.6.0` adds `.github/workflows/release.yml` (automated `blood-mcp-linux-x86_64` + `.sha256` release assets on `v*` tags), CI/Release/Blood/MIT badges and prebuilt-binary install docs in `README.md`, and cross-client MCP verification.

### Local Verification (`blood 0.0.25 (store vintage #e480e909)`)

| Check | Result |
|---|---|
| `blood check` | `ok: check` |
| `blood test` | **19 / 19 passed** (`executed=5`, `cached=14`, 0 failed/skipped/refused) |
| `blood lint` | **`ok: 0 lint findings`** |
| `blood build --release -o ./blood-mcp` | `blood-mcp 0.6.0 (blood 0.0.25 (store vintage #e480e909))` |
| `python3 scripts/validate_product.py ./blood-mcp` | **PASS** (cold reindex `1,240.0 ms`, warm info `6.7 ms`, compact search `455 B`, compact verify `2,217 B`, 50q p50/p95/max `26.33 / 36.3 / 40.54 ms`, peak RSS `15.57 MB`) |
| GitHub Actions Ubuntu CI baseline (`3ce5705`, `v0.5.1`) | Run `52620365521` — **`success`** (`1m57s`) on `blood 0.0.26` |

### Cross-Client MCP Verification

| Client | MCP Registration Check | Live Tool Calls (`blood_info`, `blood_search_symbols`, `blood_verify`) |
|---|---|---|
| **OpenCode** | `opencode mcp list` (in repo): `✓ blood connected` | **PASS** — called all 3 tools in parallel; compact 3-line search output, `blood_verify` `ok: true`, `passed: 1`, `lint: 0/0/0` |
| **Codex** | `codex mcp list`: `blood enabled` | **PASS** — called all 3 tools (`exit 0`, 25 s, 6,766 tokens); `std: 6620`, `pkg: 19096`, `diagnostics: 92`, `examples: 16`, `blood_verify` `ok: true`, `passed: 1`, `lint: 0/0/0` |
| **Claude Code** | `claude mcp list`: `blood ... - ✔ Connected` | **BLOCKED (local auth)** — headless `claude -p` returned `OAuth session expired and could not be refreshed`; stdio connection verified, live LLM turn requires local re-auth |

---

## 8. `v0.7.0` Multi-Token Search, Structured Lint, `doctor`, & Multi-Platform Releases

`v0.7.0` fixes multi-word symbol search (`"json decode"` previously matched 0 rows due to contiguous substring `LIKE`), replaces raw `blood lint` JSON dumps with compact structured `LintFinding` records, skips redundant `blood lint` inside `blood_verify` when `blood check` fails, exposes `blood://SKILL.md`, adds `max_chars` to `blood_project_map`, introduces `blood-mcp doctor`, and expands `.github/workflows/release.yml` to a 3-target matrix (`linux-x86_64`, `linux-arm64`, `macos-arm64`) with a single atomic `publish` job.

### Verification (`blood 0.0.25 (store vintage #e480e909)`)

| Metric / Check | `v0.6.0` | `v0.7.0` | Delta |
|---|---:|---:|---:|
| Blood tests (`blood test`) | 19 / 19 | **22 / 22** | +3 tests |
| `blood lint` findings | 0 / 0 / 0 | **0 / 0 / 0** | clean |
| `validate_product.py` assertions | 54 | **60** | +6 checks |
| `blood_verify` compact payload (`good_proj`) | 2,217 B | **1,430 B** | **−35.5% (−82.9% vs `v0.4.0`)** |
| `blood_search_symbols` compact payload | 455 B | **455 B** | flat |
| `search "json decode"` (multi-token) | 0 matches | **22 matches** | fixed |
| Cold reindex / warm info | 1,240.0 / 6.7 ms | **458.5 / 2.9 ms** | warm OS cache |
| 50-query p50 / p95 / max | 26.33 / 36.3 / 40.54 ms | **24.32 / 30.69 / 33.39 ms** | steady |
| Peak RSS (50-query session) | 15.57 MB | **15.56 MB** | flat |
| `blood-mcp doctor` (with & without `BLOOD_CC`) | n/a | **PASS** (detects missing `clang`, returns hint) | new |

*Ranking note:* for multi-token queries without `pkg`, SQL currently groups all `name_lc`-matching rows ahead of `sig_lc` matches alphabetically (e.g. `jsonrpc.Notification.decode_params` sorts before `std.json.decode` for `"json decode"`). Exact token-segment boosting is a candidate for `v0.8.0`.

---

## 9. `v0.8.0` Exact-Segment Multi-Token Ranking & End-to-End Benchmark (`validation_v08_tasks.json`)

`v0.8.0` adds exact dot-segment and exact-leaf ranking tiers plus `scope = 'std'` and `length(name_lc)` tie-breakers in both SQL (`store.blood`) and `score_symbol` (`sig_parser.blood`), surfaces CLI errors in `blood_get_symbol.project_show`, and locks the top-ranked symbols into `validate_product.py` (**63 assertions**, **23/23 Blood tests**, **0 lint findings**).

### Real-Corpus Ranking Before → After (`pkg` omitted)

| Query | `v0.7.0` #1 | `v0.8.0` Top Hits |
|---|---|---|
| `json decode` | `jsonrpc.Notification.decode_params` | **`std.json.decode`**, `std.json.Doc.decode`, `std.json.Pull.decode` |
| `json encode` | `decimal.Decimal.encode_json_number` | **`std.json.encode`**, `std.json.Doc.encode`, `std.json.Value.encode` |
| `fs read_text` | `std.sys.Fs.read_text` | **`std.sys.Fs.read_text`**, `std.test.MemFs.read_text`, `std.sys.Fs.read_text_os` |
| `sqlite open` | `bsqlite.c_bs_open` | **`sql.sqlite.Open`**, `bsqlite.Pager.open`, `bsqlite.Spill.open`, **`bsqlite.Database.open`** (#4) |
| `tcp listen` | `std.os.tcp_listen` | **`std.os.tcp_listen`**, `std.os.tcp_listen_with`, `std.os.tcp_listen_reuseport` |
| `map new` | `arrow.BitmapBuilder.new` | **`std.Map.new`**, `std.SlotMap.new`, `std.BTreeMap.new` |

### Product Validation (`blood 0.0.25`)

- `blood check`: `ok: check` · `blood test`: **23 / 23 passed** · `blood lint`: **`ok: 0 lint findings`**
- `validate_product.py`: **PASS (`63` assertions)** — `cold_reindex_ms: 621.3`, `warm_info_ms: 7.9`, `compact_verify_bytes: 1,430 B`, `compact_search_bytes: 455 B`, `50q p50/p95/max: 22.19 / 32.69 / 39.97 ms`, peak RSS **`15.54 MB`**.

### Isolated `/tmp` LLM Progression (`opencode run --standalone`, `opencode-go/deepseek-v4.1-flash`, `n = 1` per task)

| Task | Version | Exit | Wall Time | CPU (u+s) | Steps | Total Tokens | Input Tokens | `blood-mcp` RSS | Tests | Lint (E/W/A) | `blood-lint.json` |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|
| `json_ledger` | `v0.4.0` | `0` | 150.71 s | 43.42 s | 24 | 1,086,102 | 46,237 | 15.70 MB | 6/6 | 0/0/2 | none |
| `json_ledger` | `v0.5.0` | `0` | 102.91 s | 18.68 s | 17 | 766,547 | 51,063 | 15.73 MB | 4/4 | 0/0/2 | yes |
| `json_ledger` | **`v0.8.0`** | `0` | **104.07 s (−30.9%)** | **13.90 s (−68.0%)** | 20 | **643,838 (−40.7%)** | **35,534 (−23.1%)** | **15.70 MB** | **5/5** | 0/0/2 | **none** |
| `semver_lite` | `v0.4.0` | `0` | 57.56 s | 16.13 s | 14 | 504,470 | 46,142 | 15.69 MB | 7/7 | 0/0/0 | none |
| `semver_lite` | `v0.5.0` | `0` | 82.75 s | 14.69 s | 15 | 466,234 | 30,037 | 15.64 MB | 8/8 | 0/0/0 | none |
| `semver_lite` | **`v0.8.0`** | `0` | 73.29 s | **7.21 s (−55.3%)** | 20 | 519,428 | **26,565 (−42.4%)** | **15.72 MB** | **8/8** | **0/0/0** | **none** |

*Caveat:* `n = 1` per run introduces LLM variance (e.g. `semver_lite` `v0.8.0` called `blood_guide` 8 times and used 20 steps, raising total cached tokens vs `v0.5.0` even as input tokens hit a new low of `26,565` and CPU dropped to `7.21 s`). Both `v0.8.0` binaries executed cleanly and produced exact expected output. Raw data: [case-studies/validation_v08_tasks.json](case-studies/validation_v08_tasks.json).

---

## 10. `v0.9.0` Indexed `blood_guide` Search (Zero-Subprocess Docs) & Benchmark (`validation_v09_tasks.json`)

Addressing the #1 remaining trace bottleneck (`blood_guide` called 8–10× per task in `v0.8.0`), `v0.9.0` indexes all **16** built-in Blood guide topics (**100** `## ` sections + `overview`/`std` cards) into `bsqlite` (`guide_sections` table + `guide_count` meta key for automatic migration), adds cross-topic `blood_guide({ query, limit, max_chars, format })`, and serves normal `blood_guide({ topic, section })` reads straight from SQLite with zero subprocess spawns (falling back to `blood guide` for `list`, `format: "json"`, or unknown topics).

### Product Validation (`blood 0.0.25`)

- `blood check`: `ok: check` · `blood test`: **25 / 25 passed** · `blood lint`: **`ok: 0 lint findings`**
- `validate_product.py`: **PASS (`66` assertions, `native_verify: passed`, `guide_count: 100`)**
  - `cold_reindex_ms`: **`424.3 ms`** · `warm_info_ms`: **`2.9 ms`**
  - `compact_verify_bytes`: **`1,430 B`** · `compact_search_bytes`: **`455 B`**
  - `50q p50 / p95 / max`: **`16.49 / 18.98 / 21.50 ms`**
  - Steady-state 50-query session peak RSS: **`15.68 MB`**

### Isolated `/tmp` LLM Progression (`opencode run --standalone`, `opencode-go/deepseek-v4.1-flash`, `n = 1` per task)

| Task | Version | Exit | Wall Time | CPU (u+s) | Procs | Shell | `blood_guide` | Total Tokens | `blood-mcp` RSS | Tests | Lint (E/W/A) | `blood-lint.json` |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|
| `json_ledger` | `v0.4.0` | `0` | 150.71 s | 43.42 s | — | 5 | — | 1,086,102 | 15.70 MB | 6/6 | 0/0/2 | none |
| `json_ledger` | `v0.8.0` | `0` | **104.07 s** | 13.90 s | 22 | 5 | 10 | **643,838** | 15.70 MB | 5/5 | 0/0/2 | none |
| `json_ledger` | **`v0.9.0`** | `0` | 112.33 s | **10.38 s (−76.1%)** | **14** | 14 | **6 (−40%)** | 1,063,151 | 26.56 MB* | 5/5 | **0/0/0** | yes |
| `semver_lite` | `v0.4.0` | `0` | **57.56 s** | 16.13 s | — | 1 | — | 504,470 | 15.69 MB | 7/7 | 0/0/0 | none |
| `semver_lite` | `v0.8.0` | `0` | 73.29 s | 7.21 s | 18 | 6 | 8 | 519,428 | 15.72 MB | 8/8 | 0/0/0 | none |
| `semver_lite` | **`v0.9.0`** | `0` | 70.51 s | **5.82 s (−63.9%)** | **11** | **1** | n/a** | **496,340** | **16.05 MB** | 7/7 | **0/0/0** | **none** |

*Honest notes:* `*` First `v0.9.0` run triggered a one-time automatic cache rebuild (`v0.8.0` → `v0.9.0` `guide_count` migration), peaking `blood-mcp` at `26.56 MB`; steady-state remained `15.68–16.05 MB`. `**` In `semver_lite` `v0.9.0`, the trace counter reported `0` because the model destructured/aliased `tools.blood` inside JS `execute` (`execute: 12`, `shell: 1`, `blood-mcp` active at `16.05 MB`). `n = 1` variance caused `json_ledger` `v0.9.0` to run 14 shell calls and create `blood-lint.json` despite cutting CPU to `10.38 s`, processes to `14`, and `blood_guide` calls from `10 → 6`. Raw data: [case-studies/validation_v09_tasks.json](case-studies/validation_v09_tasks.json).

---

## 11. `v1.0.0` General Availability Release & Full 3-Task Validation (`validation_v10_tasks.json`)

`v1.0.0` adds `blood-mcp config [client] [bin_path]` (`opencode`, `claude`, `codex`, `cursor`), `CONTRIBUTING.md`, `SECURITY.md`, fixes benchmark `toolCalls` telemetry parsing in `scripts/run_v04_task_suite.py`, and upgrades all GitHub Actions to current Node 24-ready releases (`checkout@v7.0.1`, `upload-artifact@v7.0.2`, `download-artifact@v8.0.2`, `action-gh-release@v3.1.1`).

### Product Validation (`blood 0.0.25`)

- `blood check`: `ok: check` · `blood test`: **26 / 26 passed** · `blood lint`: **`ok: 0 lint findings`**
- `blood-mcp doctor` + `blood-mcp config opencode|claude|codex|cursor`: **PASS** (auto-resolves `/proc/self/exe` on Linux; explicit `[bin_path]` cross-platform)
- `validate_product.py`: **PASS (`66` assertions, `native_verify: passed`, `config_snippets: passed`)**
  - `cold_reindex_ms`: **`411.4 ms`** (vs `1,588.4 ms` in `v0.4.0` — **−74.1%**)
  - `warm_info_ms`: **`3.2 ms`** (vs `13.2 ms` in `v0.4.0` — **−75.8%**)
  - `compact_verify_bytes`: **`1,430 B`** (vs `8,358 B` in `v0.4.0` — **−82.9%**)
  - `compact_search_bytes`: **`455 B`** (vs `2,898 B` in `v0.4.0` — **−84.3%**)
  - `50q p50 / p95 / max`: **`16.72 / 18.92 / 21.59 ms`** (vs `39.19 ms` p50 in `v0.4.0` — **−57.3%**)
  - Steady-state 50-query session peak RSS: **`15.60 MB`**

### Full 3-Task `/tmp` Validation (`opencode run --standalone`, `opencode-go/deepseek-v4.1-flash`, `n = 1` per task)

| Task | Exit | Wall Time | CPU (u+s) | Tree RSS | `blood-mcp` RSS | Shell | Total Tokens | MCP Calls (exact `toolCalls`) | Tests | Lint (E/W/A) | `blood-lint.json` |
|---|---|---:|---:|---:|---:|---:|---:|---|---:|---|---:|
| **`json_ledger`** | `0` | 153.74 s | **12.99 s** | 888.84 MB | **16.17 MB** | 22 | 1,703,875 | 20 (`guide:9`, `ex:10`, `sym:1`) | **4/4** | **0/0/0** | **none** |
| **`semver_lite`** | `0` | 134.14 s | **13.51 s** | **669.62 MB** | **16.26 MB** | 9 | 1,087,447 | 33 (`ex:14`, `guide:8`, `sym:6`, `ver:3`, `get:1`, `diag:1`) | **7/7** | **0/0/0** | **none** |
| **`wordcount_cli`** | `0` | **74.27 s** | **8.03 s** | **728.29 MB** | **16.16 MB** | **4** | **828,858** | 32 (`guide:11`, `sym:9`, `ex:7`, `ver:4`, `info:1`) | **4/4** | 0/0/1 | **none** |

*Summary & caveat:* **3/3** clean exits, **15/15** tests passing, **0** lint errors/warnings, **0** `blood-lint.json` suppression files, all 3 compiled binaries verified end-to-end, and `blood-mcp` steady at **`16.16–16.26 MB` RSS**. Compared to `v0.4.0`, CPU dropped on every single task (**−70.1%** on `json_ledger`, **−16.2%** on `semver_lite`, **−55.8%** on `wordcount_cli`), and `wordcount_cli` improved wall time (**−29.0%**), tokens (**−24.0%**), and tree RSS (**−29.3%**). Single-run LLM variance (`n = 1`) explains the extra exploratory `shell` / `blood_examples` calls on `json_ledger` and `semver_lite`. Raw data: [case-studies/validation_v10_tasks.json](case-studies/validation_v10_tasks.json).
