# Case Study v0.3: `/tmp`-Isolated Validation of `blood-mcp 0.3.0` (DeepSeek V4.1 Flash + OpenCode)

Follow-up to the [v0.2 baseline report](REPORT.md). In v0.3.0 we implemented every improvement revealed by the v0.2 trace:

1. **Content-indexed `blood_examples` in `bsqlite`** (`examples` table, `example_count`, multi-word token scoring + line snippets).
2. **Compact plain-Markdown `blood_guide`** (default `format="text"`, optional `section` `## ` heading filter, UTF-8-safe `max_chars`).
3. **One-call `blood_verify`** (enriched `blood check` + `blood test` + `blood lint` in one MCP call) plus sharper descriptions on `blood_check`, `blood_lint`, and `blood_test`.

This second A/B ran strictly inside `/tmp/blood-mcp-v03-bench/` so neither arm had a parent `blood-mcp` repo to `grep`.

---

## 1. Environment

| Field | Value |
|---|---|
| OS / Kernel | `Linux-7.3.9-76070309-generic-x86_64-with-glibc2.39` |
| CPU / RAM | 16 logical cores · 31.05 GiB total |
| Blood compiler | `blood 0.0.25 (store vintage #e480e909)` |
| `blood-mcp` | **`0.3.0`** (12 tools; `bsqlite` index: 6,620 `std` + 19,096 `pkg` + 92 diagnostics + **16 examples**) |
| OpenCode | `opencode v2.5.1` (`--standalone --archived --auto --format json`) |
| Model | `opencode-go/deepseek-v4.1-flash` |
| Isolation | `/tmp/blood-mcp-v03-bench/arm_{without_mcp,with_mcp}` |

---

## 2. Results

| Metric | `v03_without_mcp` (Control) | `v03_with_mcp` (Treatment) | Notes |
|---|---:|---:|---|
| Independent `check` / `test` / `lint` / `build` | **PASS** (4/4 tests) | **PASS** (4/4 tests) | Control added `blood-lint.json`; **treatment needed NO suppression file** (0 errors, 0 warnings, 2 advice) |
| Agent exit | `exit -9` (420.15 s) | **`exit 0` (146.02 s)** | **Important caveat:** control emitted `step_finish (stop)` earlier and hung on `background_wait` — NOT a coding failure |
| CPU time (user / sys / total) | 30.91 s / 43.96 s / 74.87 s | **26.02 s / 7.28 s / 33.30 s** | Control inflated by post-stop wait; treatment stayed low (`7.28 s` sys) |
| Peak process-tree RSS | 864.83 MB | 884.12 MB | Essentially tied (both ~870–885 MB) |
| Peak `blood` compiler RSS | 464.86 MB | 464.69 MB | Identical |
| Peak `blood-mcp` RSS | *(3.71 MB classifier match)* | **15.70 MB** | Only **+0.54 MB** vs v0.2 after adding `examples` content index |
| Processes spawned | 47 | **38** | **−19.1%** |
| Shell calls | 25 | **6** | **−76.0%** (down from 12 in v0.2!) |
| Steps / turns | 28 | **23** | **−17.9%** |
| Tokens: `input` / `output` / `reasoning` / `cache_read` | 49,739 / 4,309 / 3,094 / 832,256 | 52,914 / 5,166 / 14,785 / 1,020,672 | Total: 889,398 vs 1,093,537 (+23.0% — see note below) |
| Release binary size (`json_ledger`) | 151,000 B | 478,824 B | Treatment produced a larger binary on this run |
| Generated Blood LOC | 148 lines | 187 lines | Both pass `blood check` + `blood test` + `blood lint` |

### v0.3 MCP Tool Adoption (`v03_with_mcp`)

Every new v0.3 feature was picked up organically by DeepSeek V4.1 Flash:

* **`blood_verify` ×3** — replaced 3 separate `check`/`test`/`lint` shell loops with single MCP calls.
* **`blood_examples` ×9** — multi-word content queries (`"std.Json derive encode decode"`, `"provide MemFs"`, `"catch .Err"`, `"try validate catch"`) plus reading `memfs.blood` and `tour.blood`.
* **`blood_search_symbols` ×5**, **`blood_get_symbol` ×1**, **`blood_diagnostics_ref` ×1**.
* **`blood_guide` ×20** — *caused the token spike* (see honest finding below).

---

## 3. Honest Findings

1. **Shell churn collapsed to just 6 calls (−76% vs control, −50% vs v0.2)** — `blood_verify` and content-indexed `blood_examples` genuinely replaced almost all shell exploration.
2. **Cleaner lint result without suppressions:** Unlike both v0.2 arms and the v0.3 control arm (all three wrote `blood-lint.json` to suppress `unwired_export`), `v03_with_mcp` passed `blood lint` with 0 errors and 0 warnings without creating `blood-lint.json`.
3. **Why `blood_guide` spiked tokens (+23%):** On step 2, the model called `blood_guide({ section: "overview" })` 8 times in parallel *without* passing `topic`, so it received the default `"list"` menu 8 times with `"No section matched"`, then re-fetched the full guides anyway! That is a super clean **v0.3.1** UX fix: when `topic` is omitted/default `"list"` and `section` matches a topic name, treat `section` as `topic`.
4. **Control `background_wait` hang:** `events_v03_without_mcp.jsonl` shows the control arm already emitted `step_finish (stop)` after passing all 4 checks before hanging on `background_wait` until the 420 s timeout. (The `3.71 MB` `blood-mcp` RSS figure in control was a `classify_proc` substring match on a shell command containing the string `blood-mcp`, not an active MCP server.)

---

## 4. Artifacts

* [metrics_v03.json](metrics_v03.json)
* [events_v03_without_mcp.jsonl](events_v03_without_mcp.jsonl)
* [events_v03_with_mcp.jsonl](events_v03_with_mcp.jsonl)
* [v0.2 Baseline Report](REPORT.md)
