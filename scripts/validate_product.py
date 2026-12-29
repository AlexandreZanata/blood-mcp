#!/usr/bin/env python3
"""Comprehensive product validation suite for blood-mcp.

Covers:
  1. MCP protocol handshake, tools/list (12 tools), resources/list (5 resources)
  2. Happy paths for all 12 tools and all 5 resources
  3. Negative/error handling (unknown tool, unknown resource, bad args, invalid engine)
  4. Path traversal rejection on blood_examples
  5. SQL injection, wildcard escaping, huge input, and UTF-8 safety checks
  6. Smart blood_guide target resolution regression (v0.3 trace bug fix)
  7. End-to-end blood_check / blood_verify on both passing and failing temp projects (vm + native)
  8. Recovery from corrupted and stale SQLite cache files
  9. Concurrent multi-process read hammering (4 parallel processes)
 10. Cold-start vs warm-cache startup and 50-query latency / RSS stability benchmark
"""

from __future__ import annotations

import concurrent.futures
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_BIN = REPO_ROOT / "blood-mcp"
EXPECTED_TOOLS = [
    "blood_info",
    "blood_search_symbols",
    "blood_get_symbol",
    "blood_guide",
    "blood_examples",
    "blood_diagnostics_ref",
    "blood_check",
    "blood_lint",
    "blood_project_map",
    "blood_test",
    "blood_verify",
    "blood_reindex",
]
EXPECTED_RESOURCES = [
    "blood://info",
    "blood://references/errors.md",
    "blood://references/traps.md",
    "blood://references/language.md",
    "blood://migrations/UPGRADE.md",
    "blood://SKILL.md",
]


def make_env() -> dict[str, str]:
    env = os.environ.copy()
    env.setdefault("BLOOD_TOOLCHAIN_AUTO", "1")
    return env


def run_mcp_batch(
    bin_path: Path,
    requests: list[dict[str, Any]],
    cache_dir: Path | None = None,
    timeout: int = 120,
) -> dict[int, dict[str, Any]]:
    cmd = [str(bin_path)]
    if cache_dir is not None:
        cmd.extend(["--cache-dir", str(cache_dir)])
    init = [
        {
            "jsonrpc": "2.0",
            "id": 0,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "validate-product", "version": "1.0.0"},
            },
        },
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
    ]
    payload = "\n".join(json.dumps(r) for r in (init + requests)) + "\n"
    proc = subprocess.run(
        cmd,
        input=payload,
        text=True,
        capture_output=True,
        env=make_env(),
        timeout=timeout,
    )
    assert proc.returncode == 0, f"blood-mcp exited {proc.returncode}: {proc.stderr}"
    by_id: dict[int, dict[str, Any]] = {}
    for line in proc.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        msg = json.loads(line)
        if "id" in msg:
            by_id[msg["id"]] = msg
    assert 0 in by_id and by_id[0]["result"]["serverInfo"]["name"] == "blood-mcp", by_id.get(0)
    return by_id


def call_tool(req_id: int, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "method": "tools/call", "params": {"name": name, "arguments": arguments}}


def run_suite(bin_path: Path) -> dict[str, Any]:
    report: dict[str, Any] = {"bin": str(bin_path), "checks": {}, "timings": {}}

    with tempfile.TemporaryDirectory(prefix="blood_mcp_val_") as td_s:
        td = Path(td_s)
        cache_dir = td / "cache"
        good_proj = td / "good_proj"
        bad_proj = td / "bad_proj"
        good_proj.mkdir()
        bad_proj.mkdir()

        # Minimal valid Blood project
        (good_proj / "package.blood").write_text(
            'Package { name: "val_good"\n    entry: "val_good.main"\n    caps: [.Stdio]\n}\n',
            encoding="utf-8",
        )
        (good_proj / "main.blood").write_text(
            'namespace val_good\n'
            'pub fn add(a: u64, b: u64) -> u64 { a + b }\n'
            'pub fn main() -> u8 needs { std.sys.Stdio } {\n'
            '    let _ = try std.sys.Stdio.write_out("${add(2, 3)}\\n")\n'
            '    0\n'
            '}\n'
            'test "adds" { assert add(2, 3) == 5 }\n',
            encoding="utf-8",
        )
        # Broken Blood project
        (bad_proj / "package.blood").write_text('Package { name: "val_bad" }\n', encoding="utf-8")
        (bad_proj / "main.blood").write_text(
            'namespace val_bad\npub fn main() { let x: u64 = "wrong" }\n',
            encoding="utf-8",
        )

        # 1. Cold-start index build timing
        t0 = time.monotonic()
        r_cold = subprocess.run(
            [str(bin_path), "--cache-dir", str(cache_dir), "reindex"],
            text=True,
            capture_output=True,
            env=make_env(),
            timeout=60,
        )
        cold_ms = round((time.monotonic() - t0) * 1000, 1)
        assert r_cold.returncode == 0, r_cold.stderr
        cold_stats = json.loads(r_cold.stdout)
        assert cold_stats["rebuilt"] is True
        assert cold_stats["std_count"] > 5000 and cold_stats["pkg_count"] > 10000
        assert cold_stats["diag_count"] > 50 and cold_stats["example_count"] >= 10 and cold_stats["guide_count"] >= 16
        report["timings"]["cold_reindex_ms"] = cold_ms
        report["checks"]["cold_index"] = cold_stats

        # 2. Warm-cache startup timing
        t0 = time.monotonic()
        r_warm = subprocess.run(
            [str(bin_path), "--cache-dir", str(cache_dir), "info"],
            text=True,
            capture_output=True,
            env=make_env(),
            timeout=30,
        )
        warm_ms = round((time.monotonic() - t0) * 1000, 1)
        assert r_warm.returncode == 0, r_warm.stderr
        warm_info = json.loads(r_warm.stdout)
        assert warm_info["index"]["rebuilt"] is False
        report["timings"]["warm_info_ms"] = warm_ms

        # 2b. Doctor subcommand check
        r_doc = subprocess.run(
            [str(bin_path), "--cache-dir", str(cache_dir), "doctor"],
            text=True,
            capture_output=True,
            env=make_env(),
            timeout=30,
        )
        assert r_doc.returncode == 0, f"doctor failed: {r_doc.stderr} {r_doc.stdout}"
        doc_rep = json.loads(r_doc.stdout)
        assert doc_rep["ok"] is True and doc_rep["index_healthy"] is True
        assert doc_rep["std_count"] == cold_stats["std_count"]
        assert doc_rep["pkg_count"] == cold_stats["pkg_count"]
        assert doc_rep["guide_count"] == cold_stats["guide_count"]
        report["checks"]["doctor"] = {
            "native_ready": doc_rep["native_ready"],
            "blood_cc_set": doc_rep["blood_cc_set"],
        }

        # 2c. Config snippet generator checks
        for client, needle in (
            ("opencode", '"mcp"'),
            ("claude", "claude mcp add blood -- "),
            ("codex", "[mcp_servers.blood]"),
            ("cursor", '"mcpServers"'),
        ):
            r_cfg = subprocess.run([str(bin_path), "config", client], text=True, capture_output=True, env=make_env(), timeout=15)
            assert r_cfg.returncode == 0 and needle in r_cfg.stdout, (client, r_cfg.returncode, r_cfg.stdout, r_cfg.stderr)
            if sys.platform.startswith("linux"):
                assert str(bin_path) in r_cfg.stdout, (client, r_cfg.stdout)
        r_exp = subprocess.run([str(bin_path), "config", "codex", "/opt/blood-mcp"], text=True, capture_output=True, env=make_env(), timeout=15)
        assert r_exp.returncode == 0 and 'command = "/opt/blood-mcp"' in r_exp.stdout, r_exp.stdout
        r_bad_cfg = subprocess.run([str(bin_path), "config", "unknown_client"], text=True, capture_output=True, env=make_env(), timeout=15)
        assert r_bad_cfg.returncode == 2
        report["checks"]["config_snippets"] = "passed"

        # 3. Protocol, happy paths, smart blood_guide, adversarial security, and negative tests
        reqs: list[dict[str, Any]] = [
            {"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 2, "method": "resources/list"},
            call_tool(3, "blood_info", {}),
            call_tool(4, "blood_search_symbols", {"query": "read_text", "pkg": "std", "fails": "Malformed", "limit": 5, "format": "json"}),
            call_tool(5, "blood_search_symbols", {"query": "new", "limit": 10, "format": "json"}),
            call_tool(6, "blood_get_symbol", {"symbol": "bsqlite.Database.open_rw"}),
            call_tool(7, "blood_get_symbol", {"symbol": "add", "project_dir": str(good_proj)}),
            call_tool(8, "blood_diagnostics_ref", {"code": "view_escapes"}),
            call_tool(9, "blood_diagnostics_ref", {}),
            call_tool(10, "blood_examples", {}),
            call_tool(11, "blood_examples", {"query": "json encode derive std.Json example", "limit": 3}),
            call_tool(12, "blood_examples", {"name": "memfs.blood"}),
            # Smart blood_guide tests (including v0.3 trace regression)
            call_tool(13, "blood_guide", {"section": "overview"}),
            call_tool(14, "blood_guide", {"topic": "list", "section": "Packages"}),
            call_tool(15, "blood_guide", {"topic": "packages", "section": "Workspace"}),
            call_tool(16, "blood_guide", {"topic": "packages", "section": "does_not_exist_xyz"}),
            call_tool(17, "blood_guide", {"topic": "std", "max_chars": 180}),
            call_tool(18, "blood_guide", {"topic": "overview", "format": "json"}),
            # Project tools
            call_tool(19, "blood_check", {"project_dir": str(good_proj)}),
            call_tool(20, "blood_check", {"project_dir": str(bad_proj)}),
            call_tool(21, "blood_lint", {"project_dir": str(good_proj)}),
            call_tool(22, "blood_project_map", {"project_dir": str(good_proj), "sig": True, "deps": True}),
            call_tool(23, "blood_test", {"project_dir": str(good_proj), "list_only": True}),
            call_tool(24, "blood_test", {"project_dir": str(good_proj), "engine": "vm"}),
            call_tool(25, "blood_verify", {"project_dir": str(good_proj), "engine": "vm"}),
            call_tool(26, "blood_verify", {"project_dir": str(bad_proj), "engine": "vm"}),
            call_tool(27, "blood_reindex", {}),
            # Resources
            {"jsonrpc": "2.0", "id": 28, "method": "resources/read", "params": {"uri": "blood://info"}},
            {"jsonrpc": "2.0", "id": 29, "method": "resources/read", "params": {"uri": "blood://references/errors.md"}},
            {"jsonrpc": "2.0", "id": 30, "method": "resources/read", "params": {"uri": "blood://references/traps.md"}},
            {"jsonrpc": "2.0", "id": 31, "method": "resources/read", "params": {"uri": "blood://references/language.md"}},
            {"jsonrpc": "2.0", "id": 32, "method": "resources/read", "params": {"uri": "blood://migrations/UPGRADE.md"}},
            {"jsonrpc": "2.0", "id": 33, "method": "resources/read", "params": {"uri": "blood://missing"}},
            # Negative & error handling
            call_tool(34, "does_not_exist", {}),
            call_tool(35, "blood_search_symbols", {"limit": "not_an_int"}),
            call_tool(36, "blood_test", {"project_dir": str(good_proj), "engine": "bogus"}),
            call_tool(37, "blood_check", {}),
            call_tool(38, "blood_guide", {"topic": "no_such_topic_xyz"}),
            # Path traversal attempts
            call_tool(39, "blood_examples", {"name": "../UPGRADE.md"}),
            call_tool(40, "blood_examples", {"name": "../../etc/passwd"}),
            call_tool(41, "blood_examples", {"name": "/etc/passwd"}),
            call_tool(42, "blood_examples", {"name": "cli/../../etc/passwd"}),
            call_tool(43, "blood_examples", {"name": "a\\b"}),
            # SQL injection, wildcard escaping, huge input, UTF-8
            call_tool(44, "blood_search_symbols", {"query": "' OR '1'='1", "format": "json"}),
            call_tool(45, "blood_search_symbols", {"query": "x'); DROP TABLE symbols; --", "format": "json"}),
            call_tool(46, "blood_search_symbols", {"query": "100%", "format": "json"}),
            call_tool(47, "blood_search_symbols", {"query": "readXtext", "format": "json"}),
            call_tool(48, "blood_search_symbols", {"query": "çãõ🚀", "format": "json"}),
            call_tool(49, "blood_search_symbols", {"query": "a" * 4096, "format": "json"}),
            call_tool(50, "blood_diagnostics_ref", {"code": "' OR '1'='1"}),
            call_tool(51, "blood_examples", {"query": "' OR '1'='1 -- % _ çãõ"}),
            # Integrity check + v0.5 compact defaults + post-reindex hot-swap query
            call_tool(52, "blood_info", {}),
            call_tool(54, "blood_search_symbols", {"query": "read_text", "pkg": "std", "limit": 5}),
            # v0.7/v0.8 multi-token search (with exact-segment ranking), project_map cap, and SKILL.md resource
            call_tool(55, "blood_search_symbols", {"query": "json decode", "limit": 5, "format": "json"}),
            call_tool(56, "blood_project_map", {"project_dir": str(good_proj), "sig": True, "deps": True, "max_chars": 80}),
            {"jsonrpc": "2.0", "id": 57, "method": "resources/read", "params": {"uri": "blood://SKILL.md"}},
            call_tool(58, "blood_search_symbols", {"query": "json encode", "limit": 5, "format": "json"}),
            call_tool(59, "blood_search_symbols", {"query": "map new", "limit": 5, "format": "json"}),
            call_tool(60, "blood_search_symbols", {"query": "sqlite open", "limit": 5, "format": "json"}),
            # v0.9 indexed cross-topic blood_guide search
            call_tool(61, "blood_guide", {"query": "MemFs TempDir", "limit": 2}),
            call_tool(62, "blood_guide", {"query": "MemFs TempDir", "limit": 2, "format": "json"}),
        ]
        # Only test native engine when Clang is available
        if os.environ.get("BLOOD_CC") or shutil.which("clang"):
            reqs.append(call_tool(53, "blood_verify", {"project_dir": str(good_proj), "engine": "native"}))

        by_id = run_mcp_batch(bin_path, reqs, cache_dir=cache_dir, timeout=180)

        tools = [t["name"] for t in by_id[1]["result"]["tools"]]
        assert tools == EXPECTED_TOOLS, f"tools mismatch: {tools}"
        resources = [r["uri"] for r in by_id[2]["result"]["resources"]]
        assert resources == EXPECTED_RESOURCES, f"resources mismatch: {resources}"

        assert not by_id[3]["result"].get("isError")
        rt_hits = by_id[4]["result"]["structuredContent"]["matches"]
        assert rt_hits and rt_hits[0]["name"] == "std.sys.Fs.read_text"
        new_hits = by_id[5]["result"]["structuredContent"]["matches"]
        assert len(new_hits) == 10 and all(h["leaf"] == "new" for h in new_hits)
        assert by_id[6]["result"]["structuredContent"]["indexed_matches"]
        assert by_id[8]["result"]["structuredContent"]["diagnostics"][0]["code"] == "view_escapes"
        assert by_id[9]["result"]["structuredContent"]["count"] >= 80
        assert len(by_id[10]["result"]["structuredContent"]["examples"]) >= 10
        assert len(by_id[11]["result"]["structuredContent"]["matches"]) >= 1
        assert "MemFs" in by_id[12]["result"]["structuredContent"]["content"]

        # Smart guide assertions
        assert "Blood guide" in by_id[13]["result"]["content"][0]["text"]
        assert "# Packages" in by_id[14]["result"]["content"][0]["text"]
        ws_sec = by_id[15]["result"]["content"][0]["text"]
        assert "## Workspace" in ws_sec and len(ws_sec) < 3000
        assert "Available sections:" in by_id[16]["result"]["content"][0]["text"]
        assert "truncated" in by_id[17]["result"]["content"][0]["text"]
        assert json.loads(by_id[18]["result"]["content"][0]["text"])["text"]

        # Project checks
        assert by_id[19]["result"]["structuredContent"]["ok"] is True
        bad_chk = by_id[20]["result"]["structuredContent"]
        assert bad_chk["ok"] is False and any(h["code"] == "type_mismatch" for h in bad_chk["matched_hints"])
        lint_res = by_id[21]["result"]["structuredContent"]
        assert lint_res["ok"] is True and lint_res["errors"] == 0 and isinstance(lint_res["findings"], list)
        assert "raw_json" not in lint_res
        assert "val_good.add" in by_id[22]["result"]["content"][0]["text"]
        assert by_id[23]["result"]["structuredContent"]["listed"] == 1
        assert by_id[24]["result"]["structuredContent"]["passed"] == 1
        good_ver = by_id[25]["result"]["structuredContent"]
        assert good_ver["ok"] is True and isinstance(good_ver["lint_findings"], list)
        assert "lint_raw_json" not in good_ver
        compact_verify_bytes = len(json.dumps(by_id[25]["result"]))
        assert compact_verify_bytes < 3000, f"expected compact blood_verify < 3000B, got {compact_verify_bytes}"
        report["timings"]["compact_verify_bytes"] = compact_verify_bytes
        bad_ver = by_id[26]["result"]["structuredContent"]
        assert bad_ver["ok"] is False and bad_ver["check"]["ok"] is False
        assert bad_ver["test_result"]["executed"] == 0 and bad_ver["lint_ok"] is False
        assert "lint_raw_json" not in bad_ver
        assert by_id[27]["result"]["structuredContent"]["rebuilt"] is True

        # Resources
        for rid in (28, 29, 30, 31, 32):
            assert by_id[rid]["result"]["contents"][0]["text"]
        assert "error" in by_id[33]

        # Error handling & traversal (unknown tool may return JSON-RPC error or isError=true)
        assert ("error" in by_id[34]) or (by_id[34]["result"].get("isError") is True), f"id=34: {by_id[34]}"
        for rid in (35, 36, 37, 38, 39, 40, 41, 42, 43):
            resp = by_id[rid]
            is_err = ("error" in resp) or (resp["result"].get("isError") is True)
            assert is_err, f"id={rid} expected error: {resp}"

        # SQL injection / wildcard / UTF-8 / integrity
        for rid in (44, 45, 46, 47, 48, 49, 50, 51):
            assert not by_id[rid]["result"].get("isError"), f"id={rid} failed: {by_id[rid]}"
        assert by_id[44]["result"]["structuredContent"]["count"] == 0
        assert by_id[45]["result"]["structuredContent"]["count"] == 0
        assert by_id[46]["result"]["structuredContent"]["count"] == 0
        post_idx = by_id[52]["result"]["structuredContent"]["index"]
        assert post_idx["std_count"] == cold_stats["std_count"]
        assert post_idx["pkg_count"] == cold_stats["pkg_count"]
        compact_txt = by_id[54]["result"]["content"][0]["text"]
        assert "fn std.sys.Fs.read_text" in compact_txt and "structuredContent" not in by_id[54]["result"]
        compact_search_bytes = len(json.dumps(by_id[54]["result"]))
        assert compact_search_bytes < 1000, f"expected compact search < 1000B, got {compact_search_bytes}"
        report["timings"]["compact_search_bytes"] = compact_search_bytes
        mt_hits = by_id[55]["result"]["structuredContent"]["matches"]
        assert mt_hits and mt_hits[0]["name"] == "std.json.decode", mt_hits
        assert "truncated" in by_id[56]["result"]["content"][0]["text"]
        assert by_id[57]["result"]["contents"][0]["text"]
        je_hits = by_id[58]["result"]["structuredContent"]["matches"]
        assert je_hits and je_hits[0]["name"] == "std.json.encode", je_hits
        mn_hits = by_id[59]["result"]["structuredContent"]["matches"]
        assert mn_hits and mn_hits[0]["name"] == "std.Map.new", mn_hits
        so_hits = by_id[60]["result"]["structuredContent"]["matches"]
        so_names = [h["name"] for h in so_hits]
        assert so_names and so_names[0] == "sql.sqlite.Open" and "bsqlite.Database.open" in so_names, so_hits
        gq_txt = by_id[61]["result"]["content"][0]["text"]
        assert "topic:" in gq_txt and "MemFs" in gq_txt, gq_txt
        gq_json = by_id[62]["result"]["structuredContent"]
        assert gq_json["count"] >= 1 and gq_json["hits"][0]["topic"], gq_json

        if 53 in by_id:
            nat_ver = by_id[53]["result"]["structuredContent"]
            assert nat_ver["ok"] is True and nat_ver["test_result"]["passed"] == 1
            report["checks"]["native_verify"] = "passed"
        else:
            report["checks"]["native_verify"] = "skipped_no_clang"

        report["checks"]["protocol_security_regression"] = "passed_66_assertions"

        # 4. Corrupted cache recovery
        corrupt_dir = td / "corrupt_cache"
        corrupt_dir.mkdir()
        db_name = Path(cold_stats["index_db_path"]).name
        (corrupt_dir / db_name).write_bytes(b"not a valid sqlite database at all!!!")
        r_rec = subprocess.run(
            [str(bin_path), "--cache-dir", str(corrupt_dir), "info"],
            text=True,
            capture_output=True,
            env=make_env(),
            timeout=60,
        )
        assert r_rec.returncode == 0, f"corrupt recovery failed: {r_rec.stderr}"
        rec_info = json.loads(r_rec.stdout)
        assert rec_info["index"]["rebuilt"] is True
        assert rec_info["index"]["std_count"] == cold_stats["std_count"]
        report["checks"]["corrupt_cache_recovery"] = "passed"

        # 5. Concurrent multi-process read hammering (4 parallel blood-mcp processes)
        def worker(idx: int) -> bool:
            batch = [call_tool(i + 1, "blood_search_symbols", {"query": q, "limit": 5})
                     for i, q in enumerate(["read_text", "decode", "open_rw", "Session", "new"])]
            res = run_mcp_batch(bin_path, batch, cache_dir=cache_dir, timeout=60)
            return all(not res[i + 1]["result"].get("isError") for i in range(5))

        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
            results = list(ex.map(worker, range(4)))
        assert all(results), f"concurrent read failure: {results}"
        report["checks"]["concurrent_4proc_reads"] = "passed"

        # 6. Persistent session 50-query latency & RSS stability benchmark
        proc = subprocess.Popen(
            [str(bin_path), "--cache-dir", str(cache_dir)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=make_env(),
        )
        assert proc.stdin and proc.stdout
        proc.stdin.write(json.dumps({
            "jsonrpc": "2.0", "id": 0, "method": "initialize",
            "params": {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "lat", "version": "1"}},
        }) + "\n")
        proc.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
        proc.stdin.flush()
        _ = json.loads(proc.stdout.readline())

        queries = ["read_text", "decode", "open_rw", "new", "Map", "Fs", "Json", "Http", "Error", "parse"]
        lat_ms: list[float] = []
        for i in range(50):
            q = queries[i % len(queries)]
            t_q = time.monotonic()
            proc.stdin.write(json.dumps(call_tool(i + 1, "blood_search_symbols", {"query": q, "limit": 10})) + "\n")
            proc.stdin.flush()
            resp = json.loads(proc.stdout.readline())
            lat_ms.append((time.monotonic() - t_q) * 1000)
            assert not resp["result"].get("isError")
        # Read VmHWM/VmRSS on Linux if available
        peak_rss_mb = None
        status_path = Path(f"/proc/{proc.pid}/status")
        if status_path.exists():
            for line in status_path.read_text().splitlines():
                if line.startswith("VmHWM:"):
                    peak_rss_mb = round(int(line.split()[1]) / 1024, 2)
        proc.stdin.close()
        proc.wait(timeout=10)

        lat_sorted = sorted(lat_ms)
        report["timings"]["query_50_p50_ms"] = round(statistics.median(lat_sorted), 2)
        report["timings"]["query_50_p95_ms"] = round(lat_sorted[int(0.95 * (len(lat_sorted) - 1))], 2)
        report["timings"]["query_50_max_ms"] = round(lat_sorted[-1], 2)
        report["timings"]["session_peak_rss_mb"] = peak_rss_mb
        report["checks"]["latency_rss_50q"] = "passed"

    return report


def main() -> int:
    bin_path = (Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_BIN).resolve()
    if not bin_path.exists():
        print(f"error: binary not found: {bin_path}", file=sys.stderr)
        return 1
    rep = run_suite(bin_path)
    print(json.dumps(rep, indent=2))
    print("\nALL PRODUCT VALIDATION CHECKS PASSED!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
