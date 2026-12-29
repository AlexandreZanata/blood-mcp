#!/usr/bin/env python3
"""Runs 3 diverse real-world Blood 0.0.25 package validation tasks using OpenCode + DeepSeek V4.1 Flash
with blood-mcp v0.4.0 enabled, strictly isolated under /tmp/blood-mcp-v04-suite/.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
import time
from collections import Counter
from pathlib import Path
from typing import Any

import psutil

REPO_ROOT = Path(__file__).resolve().parent.parent
CS_DIR = REPO_ROOT / "case-studies" / "deepseek-v4.1-flash-validation"
sys.path.insert(0, str(CS_DIR))
import run_case_study as rcs  # noqa: E402

TMP_ROOT = Path("/tmp/blood-mcp-v04-suite")
TASKS = [
    (
        "json_ledger",
        "json_ledger",
        (CS_DIR / "prompt.txt").read_text(encoding="utf-8").strip(),
    ),
    (
        "semver_lite",
        "semver_lite",
        """Create a complete, clean Blood 0.0.25 package in the current working directory named `semver_lite` (do NOT modify files outside the current directory).

Requirements:
1. `package.blood`: `name: "semver_lite"`, `version: "0.1.0"`, `entry: "semver_lite.main"`, `caps: [.Stdio]`.
2. `semver.blood` (`namespace semver_lite`):
   - `@derive(Copy, std.Eq, std.Show)` struct `SemVer` with public fields `major: u64`, `minor: u64`, `patch: u64`.
   - `@derive(Copy, std.Eq, std.Show)` error enum `ParseError` with variants `Empty`, `BadPartCount`, `InvalidNumber`.
   - Pure `pub fn parse_semver(text: str) -> SemVer fails { ParseError }`: trims ASCII whitespace, strips optional leading `v`, expects exactly 3 dot-separated non-empty decimal segments.
   - Pure `pub fn compare_semver(a: SemVer, b: SemVer) -> i64`: returns `-1`, `0`, or `1`.
   - Pure `pub fn is_compatible(required: SemVer, candidate: SemVer) -> bool`: caret-style compatibility (`major == required.major && compare_semver(candidate, required) >= 0` for `major > 0`; `major == 0 && minor == required.minor && candidate.patch >= required.patch` for `major == 0`).
3. `main.blood` (`namespace semver_lite`): prints sample parse + compatibility result.
4. `semver_tests.blood` (`namespace semver_lite`): at least 5 tests covering valid parsing (with and without `v`), every `ParseError` variant, ordering, and `is_compatible` for both `major == 0` and `major > 0`.
5. All must pass: `blood check`, `blood test`, `blood lint` (0 errors, 0 warnings), `blood build --release -o ./semver_lite`.
Stop immediately once all 4 pass and output a short JSON summary.""",
    ),
    (
        "wordcount_cli",
        "wordcount_cli",
        """Create a complete, clean Blood 0.0.25 package in the current working directory named `wordcount_cli` (do NOT modify files outside the current directory).

Requirements:
1. `package.blood`: `name: "wordcount_cli"`, `version: "0.1.0"`, `entry: "wordcount_cli.main"`, `caps: [.Env, .Stdio]`.
2. `wc.blood` (`namespace wordcount_cli`):
   - `@derive(std.Eq, std.Show, std.Json)` struct `Stats` with public fields `lines: u64`, `words: u64`, `bytes: u64`.
   - Pure `pub fn count_text(text: str) -> Stats` (counts lines, ASCII-whitespace-delimited words, and UTF-8 byte length).
   - Pure `pub fn word_frequencies(text: str) -> Map<str, u64>` (ASCII lowercase words split on spaces/tabs/newlines).
   - Effectful `pub fn run_summary(text: str) -> () needs { std.sys.Stdio } fails { std.sys.IoError }` that writes `std.json.encode(count_text(text))` followed by `\n` to stdout.
3. `main.blood` (`namespace wordcount_cli`): uses `std.sys.Stdio` to read a small sample (or args) and calls `run_summary`.
4. `wc_tests.blood` (`namespace wordcount_cli`): at least 4 tests covering empty text, multiline ASCII/UTF-8 text, `word_frequencies` counts, and `run_summary` inside `provide { std.sys.Stdio.Capture }`.
5. All must pass: `blood check`, `blood test`, `blood lint` (0 errors, 0 warnings), `blood build --release -o ./wordcount_cli`.
Stop immediately once all 4 pass and output a short JSON summary.""",
    ),
]


def verify_task(work_dir: Path, bin_name: str, env: dict[str, str]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, cmd in (
        ("check", ["blood", "--json", "check"]),
        ("test", ["blood", "--json", "test"]),
        ("lint", ["blood", "--json", "lint"]),
        ("build", ["blood", "build", "--release", "-o", f"./{bin_name}"]),
    ):
        t0 = time.monotonic()
        r = subprocess.run(cmd, cwd=str(work_dir), env=env, text=True, capture_output=True, timeout=180)
        entry: dict[str, Any] = {"ok": r.returncode == 0, "exit_code": r.returncode, "elapsed_s": round(time.monotonic() - t0, 3)}
        if key == "test" and r.stdout.strip().startswith("{"):
            tj = json.loads(r.stdout)
            for f in ("picked", "passed", "failed", "refused", "cached"):
                entry[f] = tj.get(f)
        elif key == "lint" and r.stdout.strip().startswith("{"):
            lj = json.loads(r.stdout)
            for f in ("count", "errors", "warnings", "advice"):
                entry[f] = lj.get(f)
        out[key] = entry
    bf = work_dir / bin_name
    out["binary_bytes"] = bf.stat().st_size if bf.exists() else 0
    if bf.exists():
        try:
            rr = subprocess.run([str(bf)], cwd=str(work_dir), input="hello world\nhello blood\n", text=True, capture_output=True, timeout=15)
            out["binary_run_ok"] = rr.returncode == 0
            out["binary_stdout"] = rr.stdout.strip()[:240]
        except subprocess.TimeoutExpired:
            out["binary_run_ok"] = False
            out["binary_stdout"] = "timeout"
    else:
        out["binary_run_ok"] = False
    out["has_blood_lint_json"] = (work_dir / "blood-lint.json").exists()
    out["total_blood_lines"] = sum(
        len(p.read_text(encoding="utf-8", errors="replace").splitlines())
        for p in work_dir.glob("*.blood")
    )
    return out


def run_task(task_id: str, bin_name: str, base_prompt: str) -> dict[str, Any]:
    work_dir = TMP_ROOT / task_id
    if work_dir.exists():
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True)

    prompt = (
        base_prompt
        + "\n\nTool instruction: Use the `blood` MCP server tools (`blood_search_symbols`, `blood_get_symbol`, `blood_guide` passing `topic` explicitly, `blood_examples` content search, `blood_diagnostics_ref`, and `blood_verify` to run check+test+lint in one call)."
    )
    env = os.environ.copy()
    env["BLOOD_CC"] = rcs.BLOOD_CC
    env["BLOOD_TOOLCHAIN_AUTO"] = "1"

    cmd = [
        "opencode", "run", "--standalone", "--archived", "--auto",
        "--format", "json", "--model", rcs.MODEL, prompt,
    ]
    peak_tree_rss = 0
    peak_by_role = {"opencode": 0, "blood-mcp": 0, "blood": 0, "clang": 0, "other": 0}
    seen_pids: dict[int, str] = {}
    cpu_by_pid: dict[int, tuple[float, float]] = {}
    stop_ev = threading.Event()
    t0 = time.monotonic()

    proc = subprocess.Popen(cmd, cwd=str(work_dir), env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    def sampler() -> None:
        nonlocal peak_tree_rss
        try:
            root_p = psutil.Process(proc.pid)
        except psutil.NoSuchProcess:
            return
        while not stop_ev.is_set():
            try:
                tree = [root_p] + root_p.children(recursive=True)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                break
            total = 0
            per_role = {k: 0 for k in peak_by_role}
            for p in tree:
                try:
                    pid = p.pid
                    role = seen_pids.get(pid)
                    if role is None:
                        role = rcs.classify_proc(p)
                        seen_pids[pid] = role
                    rss = rcs.safe_rss_bytes(p)
                    total += rss
                    per_role[role] = per_role.get(role, 0) + rss
                    u, s = rcs.safe_cpu_times(p)
                    prev = cpu_by_pid.get(pid, (0.0, 0.0))
                    cpu_by_pid[pid] = (max(prev[0], u), max(prev[1], s))
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
            if total > peak_tree_rss:
                peak_tree_rss = total
            for k, v in per_role.items():
                if v > peak_by_role.get(k, 0):
                    peak_by_role[k] = v
            time.sleep(0.05)

    th = threading.Thread(target=sampler, daemon=True)
    th.start()

    stdout_lines: list[str] = []
    finished_stop = False
    timed_out = False

    def reader() -> None:
        nonlocal finished_stop
        assert proc.stdout is not None
        for line in proc.stdout:
            stdout_lines.append(line)
            if '"reason":"stop"' in line and '"type":"step_finish"' in line:
                finished_stop = True

    rth = threading.Thread(target=reader, daemon=True)
    rth.start()

    stop_grace_deadline: float | None = None
    while proc.poll() is None:
        now = time.monotonic()
        if finished_stop:
            if stop_grace_deadline is None:
                stop_grace_deadline = now + 8.0
            elif now > stop_grace_deadline:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                break
        if now - t0 > 300:
            proc.kill()
            timed_out = True
            break
        time.sleep(0.2)

    rth.join(timeout=3.0)
    stop_ev.set()
    th.join(timeout=2.0)
    elapsed_s = round(time.monotonic() - t0, 3)

    tool_counts: Counter[str] = Counter()
    mcp_calls: Counter[str] = Counter()
    steps = 0
    tokens = {"input": 0, "output": 0, "reasoning": 0, "cache_read": 0, "cache_write": 0}
    mcp_names = (
        "blood_info", "blood_search_symbols", "blood_get_symbol", "blood_guide",
        "blood_examples", "blood_diagnostics_ref", "blood_check", "blood_lint",
        "blood_project_map", "blood_test", "blood_verify", "blood_reindex",
    )
    for line in stdout_lines:
        s = line.strip()
        if not s.startswith("{"):
            continue
        try:
            ev = json.loads(s)
        except json.JSONDecodeError:
            continue
        if ev.get("type") == "tool_use":
            part = ev.get("part") or {}
            tool_counts[part.get("tool") or "unknown"] += 1
            meta_calls = (((part.get("state") or {}).get("metadata") or {}).get("metadata") or {}).get("toolCalls") or []
            if meta_calls:
                for tc in meta_calls:
                    tname = str(tc.get("tool") or "")
                    if tname.startswith("blood."):
                        tname = tname[len("blood."):]
                    if tname in mcp_names:
                        mcp_calls[tname] += 1
            else:
                raw_in = json.dumps(part.get("state", {}).get("input", {}))
                for fn in mcp_names:
                    c = raw_in.count(f"tools.blood.{fn}")
                    if c:
                        mcp_calls[fn] += c
        elif ev.get("type") == "step_finish":
            steps += 1
            tk = (ev.get("part") or {}).get("tokens") or {}
            tokens["input"] += int(tk.get("input") or 0)
            tokens["output"] += int(tk.get("output") or 0)
            tokens["reasoning"] += int(tk.get("reasoning") or 0)
            cache = tk.get("cache") or {}
            tokens["cache_read"] += int(cache.get("read") or 0)
            tokens["cache_write"] += int(cache.get("write") or 0)

    verify = verify_task(work_dir, bin_name, env)
    cpu_u = round(sum(u for u, _ in cpu_by_pid.values()), 3)
    cpu_s = round(sum(s for _, s in cpu_by_pid.values()), 3)
    return {
        "task": task_id,
        "exit_code": proc.returncode,
        "agent_stopped_cleanly": finished_stop,
        "timed_out": timed_out,
        "elapsed_s": elapsed_s,
        "cpu_user_s": cpu_u,
        "cpu_sys_s": cpu_s,
        "cpu_total_s": round(cpu_u + cpu_s, 3),
        "processes_observed": len(seen_pids),
        "peak_tree_rss_mb": round(peak_tree_rss / (1024 * 1024), 2),
        "peak_rss_by_role_mb": {k: round(v / (1024 * 1024), 2) for k, v in peak_by_role.items()},
        "steps": steps,
        "tokens": tokens,
        "total_tokens": sum(tokens.values()),
        "tool_counts": dict(tool_counts),
        "mcp_blood_calls": dict(mcp_calls),
        "verification": verify,
    }


def main() -> int:
    if TMP_ROOT.exists():
        shutil.rmtree(TMP_ROOT)
    TMP_ROOT.mkdir(parents=True)

    meta = rcs.env_metadata()
    meta["isolation"] = str(TMP_ROOT)
    results: dict[str, Any] = {"environment": meta, "tasks": {}}
    for task_id, bin_name, prompt in TASKS:
        print(f"\n=== v0.4 task: {task_id} ===", flush=True)
        res = run_task(task_id, bin_name, prompt)
        results["tasks"][task_id] = res
        print(json.dumps(res, indent=2), flush=True)

    out_path = REPO_ROOT / "case-studies" / "validation_v04_tasks.json"
    out_path.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    shutil.rmtree(TMP_ROOT, ignore_errors=True)
    print(f"\nSaved {out_path}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
