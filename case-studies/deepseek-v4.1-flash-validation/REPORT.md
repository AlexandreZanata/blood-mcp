# Case Study: Building `json_ledger` in Blood `0.0.25` with DeepSeek V4.1 Flash + OpenCode (`blood-mcp` OFF vs ON)

> **TL;DR (single-run exploratory A/B, `n = 1` per arm):** Both arms passed `blood check`, `blood test`, `blood lint` (0 errors, 0 warnings), and `blood build --release`. With `blood-mcp` enabled, the **`blood-mcp` server itself peaked at only 15.16 MB RSS** (serving a 9.81 MB SQLite index of 25,716 symbols + 92 diagnostics), **shell calls dropped 50%** (24 → 12), **spawned processes dropped 50%** (42 → 21), **total CPU time dropped 15.3%** (35.58 s → 30.14 s), and **peak process-tree RSS dropped 32.0%** (1,300.19 MB → 883.90 MB). Wall-clock time was virtually tied (114.97 s vs 117.47 s, −2.1%). Total tokens were **+7.1% higher** with MCP (736,848 vs 688,176) due to tool schemas and large `blood_guide` payloads getting truncated and re-fetched — revealing concrete v0.3 improvements.

---

## 1. Environment & Methodology

| Field | Value |
|---|---|
| Timestamp (UTC) | `2026-12-29T19:46:21Z` |
| OS / Kernel | `Linux-7.3.9-76070309-generic-x86_64-with-glibc2.39` |
| CPU | 13th Gen Intel Core i7-13620H (16 logical cores) |
| RAM | 31.05 GiB total (15.55 GiB available at start) |
| Blood compiler | `blood 0.0.25 (store vintage #e480e909)` |
| `blood-mcp` | `0.2.0` (`bsqlite` index: 9,814,016 bytes; 6,620 `std` + 19,096 `pkg` + 92 diagnostics) |
| Clang (`BLOOD_CC`) | Android NDK `clang 18.0.2` (`x86_64-unknown-linux-gnu`) |
| OpenCode | `opencode v2.5.1` (`--standalone --archived --auto --format json`) |
| Model | `opencode-go/deepseek-v4.1-flash` |
| Sampling | `psutil` process-tree sampler every 50 ms (`VmRSS` + cumulative CPU `user + sys`) |

### Task (`prompt.txt`)

Build a clean Blood `0.0.25` package named **`json_ledger`** from scratch with:
* `package.blood` declaring `caps: [.Fs, .Stdio]` (no `.Net`).
* `Entry` and `Summary` structs with `@derive(std.Eq, std.Show, std.Json)` and a typed error enum `LedgerError`.
* Pure `validate_entry` and `summarize_entries` functions.
* Effectful `load_ledger` and `append_entry` functions (`needs { std.sys.Fs }`).
* At least 4 unit tests including `provide { std.sys.MemFs }` round-trip and missing-file tests.
* Passing `blood check`, `blood test`, `blood lint`, and `blood build --release -o ./json_ledger`.

### Control vs Treatment

* **Control (`without_mcp`):** local `opencode.json` sets `"mcp.blood.enabled": false`; `opencode --standalone mcp list` confirmed zero MCP servers.
* **Treatment (`with_mcp`):** global `blood-mcp` enabled via `~/.config/opencode/opencode.jsonc`; prompt instructs the agent to use `blood` MCP tools.

Both arms ran sequentially via [run_case_study.py](run_case_study.py) and were independently verified after completion.

---

## 2. Results

### Execution, CPU, Memory & Output Metrics

| Metric | `without_mcp` (Control) | `with_mcp` (Treatment) | Delta |
|---|---:|---:|---:|
| Agent exit code | `0` | `0` | — |
| Independent `check` / `test` / `lint` / `build` | **PASS** | **PASS** | — |
| Tests passing | 4 / 4 | **5 / 5** | +1 test |
| Lint findings (errors / warnings / advice) | 0 / 0 / 0 | 0 / 0 / 0 | — |
| Generated Blood LOC | 200 lines | 206 lines | +3.0% |
| Release binary size (`json_ledger`) | 151,000 B | **144,984 B** | −4.0% |
| Wall-clock time | 117.47 s | **114.97 s** | −2.1% |
| CPU time (user / sys / total) | 25.88 s / 9.70 s / 35.58 s | **24.96 s / 5.18 s / 30.14 s** | **−15.3%** (sys **−46.6%**) |
| Peak process-tree RSS | 1,300.19 MB | **883.90 MB** | **−32.0%** (−416.3 MB) |
| Average process-tree RSS | 430.64 MB | **417.88 MB** | −3.0% |
| Peak `opencode` RSS | 484.91 MB | **446.64 MB** | −7.9% |
| Peak `blood` compiler RSS | 905.86 MB | **464.99 MB** | **−48.7%** |
| Peak `clang` RSS | 86.95 MB | 85.50 MB | −1.7% |
| Peak `blood-mcp` RSS | 0.00 MB | **15.16 MB** | +15.16 MB |
| Processes spawned | 42 | **21** | **−50.0%** |
| Samples collected (50 ms interval) | 1,604 | 1,453 | — |
| Steps / turns | 18 | 18 | 0 |
| Tokens: `input` | 46,390 | 50,537 | +8.9% |
| Tokens: `output` | 5,269 | **5,204** | −1.2% |
| Tokens: `reasoning` | 6,629 | **6,291** | −5.1% |
| Tokens: `cache_read` | 629,888 | 674,816 | +7.1% |
| **Total tokens** | **688,176** | 736,848 | +7.1% |
| Cost reported by OpenCode | `$0.00` (subscription) | `$0.00` (subscription) | — |

### Peak RSS Breakdown by Process Role (MB)

```mermaid
xychart-beta
    title "Peak RSS by Process Role (MB) — lower is better"
    x-axis ["Tree Peak", "opencode", "blood", "clang", "blood-mcp"]
    y-axis "MB" 0 --> 1400
    bar [1300.19, 484.91, 905.86, 86.95, 0]
    bar [883.90, 446.64, 464.99, 85.50, 15.16]
```

*(First bar: `without_mcp`; second bar: `with_mcp`.)*

### Tool Call Breakdown

* **`without_mcp`:** `shell` ×24, `write` ×5, `edit` ×3, `grep` ×1.
* **`with_mcp`:** `execute` (MCP batch) ×10, `shell` ×12, `write` ×5, `edit` ×5.
  * MCP calls made inside `execute`: `blood_guide` ×4, `blood_search_symbols` ×2, `blood_get_symbol` ×2, `blood_examples` ×2.

### Independent Post-Run Verification Timings

| Command | `without_mcp` | `with_mcp` |
|---|---:|---:|
| `blood --json check` | `0.031 s` (ok) | `0.018 s` (ok) |
| `blood --json test` | `1.445 s` (4 passed, 2 cached) | `0.663 s` (5 passed, 3 cached) |
| `blood --json lint` | `0.275 s` (0 findings) | `0.126 s` (0 findings) |
| `blood build --release -o ./json_ledger` | `0.026 s` (151,000 B) | `0.010 s` (144,984 B) |
| `./json_ledger` stdout | `{"count":3,"total_cents":246350,"positive_cents":250000,"negative_cents":-3650}` | `{"count":3,"total_cents":125500,"positive_cents":250000,"negative_cents":-124500}` |

---

## 3. Honest Analysis: What Worked and What Didn't

### What worked well
1. **Tiny server footprint:** `blood-mcp` (including its embedded pure-Blood SQLite 3 engine and 25,716-symbol index) peaked at just **15.16 MB RSS**.
2. **Half the shell churn & 32% lower peak RAM:** Replacing ad-hoc `blood map` / `blood show` / `blood guide` shell fan-outs with single-process SQLite queries cut spawned processes from **42 → 21**, shell calls from **24 → 12**, system CPU from **9.70 s → 5.18 s**, and peak `blood` compiler RSS from **905.86 MB → 464.99 MB**.
3. **Blood's own CLI is already strong:** Without MCP, DeepSeek V4.1 Flash still succeeded cleanly in 18 steps because `blood guide`, `blood map --sig`, and `blood show --sig` are bundled right in the toolchain.

### Friction & concrete v0.3 improvements spotted in the real trace
1. **Token overhead (+7.1%):** In `with_mcp`, OpenCode truncated large JSON `blood_guide` batch responses, prompting the model to re-fetch `packages`, `style`, and `traps`. Returning compact plain-text/Markdown (or supporting `sections` filtering) in `blood_guide` will cut token usage meaningfully.
2. **`blood_examples` query mismatch:** The model called `blood_examples({ query: "json encode derive std.Json example" })` expecting **content** search, but `blood_examples` currently filters only **filenames**. Indexing example contents in `bsqlite` (with snippet matches) will fix this immediately.
3. **Model still fell back to `shell` for `blood check` / `blood lint` / `blood test`:** Even with `blood_check`, `blood_lint`, and `blood_test` available, the model ran `shell("blood check")` during iteration. Adding a compact `blood_verify` combo tool (or sharper tool descriptions highlighting `errors.md` auto-enrichment) can close that gap.

### Methodology caveats
* **Single run (`n = 1` per arm):** LLM latency and step counts vary across runs; treat timing deltas like −2.1% as noise, while structural counts (15.16 MB server RSS, 21 vs 42 processes, 12 vs 24 shell calls) are much stronger signals.
* **Parent repo leakage:** Both arms ran inside subdirectories of `blood-mcp/`, and each arm ran one `grep`/`rg` against the parent directory while researching `unwired_export` / `blood-lint.json`. Running future trials in `/tmp` will make isolation stricter.
* **Both arms added `blood-lint.json`:** Because `json_ledger` is a binary+library whose exported functions are exercised only by tests, both arms independently created an identical `blood-lint.json` allowing `unwired_export` and marking `Summary`/`LedgerError` affine.

---

## 4. Reproduce

```sh
cd case-studies/deepseek-v4.1-flash-validation
python3 run_case_study.py
```

Raw metrics and generated projects are committed right here:
* [metrics.json](metrics.json) (includes downsampled 50 ms RSS timelines)
* [prompt.txt](prompt.txt)
* [arm_without_mcp/](arm_without_mcp/) (control output + `opencode.json`)
* [arm_with_mcp/](arm_with_mcp/) (treatment output)
* [events_without_mcp.jsonl](events_without_mcp.jsonl) & [events_with_mcp.jsonl](events_with_mcp.jsonl)
