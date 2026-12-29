#!/usr/bin/env python3
"""Reproducible A/B case study runner for blood-mcp with OpenCode + DeepSeek V4.1 Flash.

Monitors per-arm wall time, CPU time, continuous process-tree memory (RSS/HWM)
broken down by process role (opencode, blood-mcp, blood, clang), OpenCode token
usage, tool calls, and independent post-run verification of check/test/lint/build.
"""

from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
import threading
import time
from collections import Counter
from pathlib import Path
from typing import Any

import psutil

ROOT = Path(__file__).resolve().parent
MODEL = os.environ.get("CASE_STUDY_MODEL", "opencode-go/deepseek-v4.1-flash")
BLOOD_CC = os.environ.get(
    "BLOOD_CC",
    "/home/iiii/Android/Sdk/ndk/27.1.12297006/toolchains/llvm/prebuilt/linux-x86_64/bin/clang",
)
SAMPLE_INTERVAL_S = 0.05
TIMEOUT_S = 420


def classify_proc(proc: psutil.Process) -> str:
    try:
        name = proc.name().lower()
        exe = os.path.basename(proc.exe()).lower()
        argv = proc.cmdline()
        argv0 = os.path.basename(argv[0]).lower() if argv else ""
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        return "other"
    if exe == "blood-mcp" or argv0 == "blood-mcp" or name == "blood-mcp":
        return "blood-mcp"
    if exe in ("blood", "blood-dev") or argv0 in ("blood", "blood-dev") or name in ("blood", "blood-dev"):
        return "blood"
    if "clang" in exe or "lld" in exe or exe == "ld" or "clang" in name:
        return "clang"
    if exe == "opencode" or argv0 == "opencode" or name == "opencode":
        return "opencode"
    return "other"


def safe_rss_bytes(proc: psutil.Process) -> int:
    try:
        return proc.memory_info().rss
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        return 0


def safe_cpu_times(proc: psutil.Process) -> tuple[float, float]:
    try:
        ct = proc.cpu_times()
        return ct.user, ct.system
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        return 0.0, 0.0


def run_monitored_arm(arm_name: str, work_dir: Path, prompt: str, disable_mcp: bool) -> dict[str, Any]:
    if work_dir.exists():
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)

    if disable_mcp:
        (work_dir / "opencode.json").write_text(
            json.dumps(
                {
                    "$schema": "https://opencode.ai/config.json",
                    "mcp": {
                        "blood": {
                            "type": "local",
                            "command": ["/home/iiii/PESSOAL-PROJETOS-ALEXANDRE/blood-mcp/blood-mcp"],
                            "enabled": False,
                        }
                    },
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )

    env = os.environ.copy()
    env["BLOOD_CC"] = BLOOD_CC
    env["BLOOD_TOOLCHAIN_AUTO"] = "1"

    cmd = [
        "opencode",
        "run",
        "--standalone",
        "--archived",
        "--auto",
        "--format",
        "json",
        "--model",
        MODEL,
        prompt,
    ]

    rss_timeline: list[tuple[float, int, dict[str, int]]] = []
    peak_tree_rss = 0
    peak_by_role: dict[str, int] = {
        "opencode": 0,
        "blood-mcp": 0,
        "blood": 0,
        "clang": 0,
        "other": 0,
    }
    seen_pids: dict[int, str] = {}
    cpu_by_pid: dict[int, tuple[float, float]] = {}
    stop_event = threading.Event()
    t0 = time.monotonic()

    proc = subprocess.Popen(
        cmd,
        cwd=str(work_dir),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    def sampler() -> None:
        nonlocal peak_tree_rss
        try:
            root_p = psutil.Process(proc.pid)
        except psutil.NoSuchProcess:
            return
        while not stop_event.is_set():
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
                        role = classify_proc(p)
                        seen_pids[pid] = role
                    rss = safe_rss_bytes(p)
                    total += rss
                    per_role[role] = per_role.get(role, 0) + rss
                    u, s = safe_cpu_times(p)
                    prev = cpu_by_pid.get(pid, (0.0, 0.0))
                    cpu_by_pid[pid] = (max(prev[0], u), max(prev[1], s))
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
            if total > peak_tree_rss:
                peak_tree_rss = total
            for k, v in per_role.items():
                if v > peak_by_role.get(k, 0):
                    peak_by_role[k] = v
            rss_timeline.append((round(time.monotonic() - t0, 3), total, per_role))
            time.sleep(SAMPLE_INTERVAL_S)

    th = threading.Thread(target=sampler, daemon=True)
    th.start()

    try:
        stdout, stderr = proc.communicate(timeout=TIMEOUT_S)
        timed_out = False
        rc = proc.returncode
    except subprocess.TimeoutExpired:
        proc.kill()
        stdout, stderr = proc.communicate()
        timed_out = True
        rc = -9
    finally:
        stop_event.set()
        th.join(timeout=2.0)

    elapsed_s = round(time.monotonic() - t0, 3)

    # Parse OpenCode JSON events
    events = []
    tool_counts: Counter[str] = Counter()
    mcp_tool_calls: Counter[str] = Counter()
    steps = 0
    tokens = {"input": 0, "output": 0, "reasoning": 0, "cache_read": 0, "cache_write": 0}
    cost_usd = 0.0
    final_text = ""

    for line in stdout.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        events.append(ev)
        etype = ev.get("type")
        part = ev.get("part") or {}
        if etype == "tool_use":
            tname = part.get("tool") or "unknown"
            tool_counts[tname] += 1
            raw_in = json.dumps(part.get("state", {}).get("input", {}))
            for mcp_fn in (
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
                "blood_reindex",
            ):
                if f"tools.blood.{mcp_fn}" in raw_in or tname == mcp_fn:
                    mcp_tool_calls[mcp_fn] += raw_in.count(f"tools.blood.{mcp_fn}") or 1
        elif etype == "step_finish":
            steps += 1
            tk = part.get("tokens") or {}
            tokens["input"] += int(tk.get("input") or 0)
            tokens["output"] += int(tk.get("output") or 0)
            tokens["reasoning"] += int(tk.get("reasoning") or 0)
            cache = tk.get("cache") or {}
            tokens["cache_read"] += int(cache.get("read") or 0)
            tokens["cache_write"] += int(cache.get("write") or 0)
            cost_usd += float(part.get("cost") or 0.0)
        elif etype == "text":
            txt = part.get("text") or ""
            if txt:
                final_text = txt

    # Independent verification
    verify = independent_verify(work_dir, env)

    total_cpu_user = round(sum(u for u, _ in cpu_by_pid.values()), 3)
    total_cpu_sys = round(sum(s for _, s in cpu_by_pid.values()), 3)
    avg_tree_rss_mb = (
        round((sum(x[1] for x in rss_timeline) / len(rss_timeline)) / (1024 * 1024), 2)
        if rss_timeline
        else 0.0
    )

    # Save raw sanitized event stream summary (no env/secrets)
    (ROOT / f"events_{arm_name}.jsonl").write_text(
        "\n".join(json.dumps(e) for e in events) + ("\n" if events else ""),
        encoding="utf-8",
    )
    if stderr.strip():
        (ROOT / f"stderr_{arm_name}.txt").write_text(stderr, encoding="utf-8")

    # Compact downsampled RSS timeline (up to ~60 points for plotting)
    step = max(1, len(rss_timeline) // 60)
    compact_timeline = [
        {
            "t_s": t,
            "total_mb": round(total / (1024 * 1024), 2),
            "opencode_mb": round(roles.get("opencode", 0) / (1024 * 1024), 2),
            "blood_mcp_mb": round(roles.get("blood-mcp", 0) / (1024 * 1024), 2),
            "blood_mb": round(roles.get("blood", 0) / (1024 * 1024), 2),
            "clang_mb": round(roles.get("clang", 0) / (1024 * 1024), 2),
        }
        for t, total, roles in rss_timeline[::step]
    ]

    return {
        "arm": arm_name,
        "mcp_blood_enabled": not disable_mcp,
        "model": MODEL,
        "exit_code": rc,
        "timed_out": timed_out,
        "elapsed_s": elapsed_s,
        "cpu_user_s": total_cpu_user,
        "cpu_sys_s": total_cpu_sys,
        "cpu_total_s": round(total_cpu_user + total_cpu_sys, 3),
        "samples_taken": len(rss_timeline),
        "processes_observed": len(seen_pids),
        "peak_tree_rss_mb": round(peak_tree_rss / (1024 * 1024), 2),
        "avg_tree_rss_mb": avg_tree_rss_mb,
        "peak_rss_by_role_mb": {k: round(v / (1024 * 1024), 2) for k, v in peak_by_role.items()},
        "steps": steps,
        "tokens": tokens,
        "total_tokens": sum(tokens.values()),
        "cost_usd_reported": round(cost_usd, 6),
        "tool_counts": dict(tool_counts),
        "mcp_blood_calls": dict(mcp_tool_calls),
        "verification": verify,
        "rss_timeline": compact_timeline,
        "final_text_preview": final_text[:1500],
    }


def independent_verify(work_dir: Path, env: dict[str, str]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, cmd in (
        ("check", ["blood", "--json", "check"]),
        ("test", ["blood", "--json", "test"]),
        ("lint", ["blood", "--json", "lint"]),
        ("build", ["blood", "build", "--release", "-o", "./json_ledger"]),
    ):
        t0 = time.monotonic()
        r = subprocess.run(cmd, cwd=str(work_dir), env=env, text=True, capture_output=True, timeout=180)
        dt = round(time.monotonic() - t0, 3)
        entry: dict[str, Any] = {"ok": r.returncode == 0, "exit_code": r.returncode, "elapsed_s": dt}
        if key == "test" and r.stdout.strip().startswith("{"):
            try:
                tj = json.loads(r.stdout)
                for f in ("listed", "picked", "executed", "cached", "passed", "failed", "skipped", "refused"):
                    entry[f] = tj.get(f)
            except json.JSONDecodeError:
                pass
        elif key == "lint" and r.stdout.strip().startswith("{"):
            try:
                lj = json.loads(r.stdout)
                for f in ("count", "errors", "warnings", "advice"):
                    entry[f] = lj.get(f)
            except json.JSONDecodeError:
                pass
        elif key == "check" and r.stdout.strip().startswith("{"):
            try:
                cj = json.loads(r.stdout)
                entry["diagnostics_count"] = len(cj.get("diagnostics") or [])
            except json.JSONDecodeError:
                pass
        if not entry["ok"]:
            entry["stderr_tail"] = (r.stderr or r.stdout)[-400:]
        out[key] = entry

    bin_file = work_dir / "json_ledger"
    out["binary_bytes"] = bin_file.stat().st_size if bin_file.exists() else 0
    if bin_file.exists():
        rr = subprocess.run([str(bin_file)], cwd=str(work_dir), text=True, capture_output=True, timeout=15)
        out["binary_run"] = {"ok": rr.returncode == 0, "exit_code": rr.returncode, "stdout": rr.stdout.strip()[:400]}
    else:
        out["binary_run"] = {"ok": False}

    blood_files = sorted(p for p in work_dir.glob("*.blood") if p.is_file())
    out["blood_files"] = [p.name for p in blood_files]
    out["total_blood_lines"] = sum(len(p.read_text(encoding="utf-8", errors="replace").splitlines()) for p in blood_files)
    return out


def env_metadata() -> dict[str, Any]:
    def cmd_out(args: list[str]) -> str:
        try:
            return subprocess.check_output(args, text=True, timeout=10).strip()
        except Exception as e:
            return f"error: {e}"

    return {
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "os": platform.platform(),
        "machine": platform.machine(),
        "cpu_count_logical": os.cpu_count(),
        "ram_total_gb": round(psutil.virtual_memory().total / (1024**3), 2),
        "ram_available_gb_start": round(psutil.virtual_memory().available / (1024**3), 2),
        "blood_version": cmd_out(["blood", "--version"]),
        "blood_mcp_version": cmd_out(["/home/iiii/PESSOAL-PROJETOS-ALEXANDRE/blood-mcp/blood-mcp", "--version"]),
        "opencode_version": cmd_out(["opencode", "--version"]),
        "clang_version": cmd_out([BLOOD_CC, "--version"]).splitlines()[0],
        "model": MODEL,
        "cache_db_bytes": sum(
            p.stat().st_size for p in Path.home().joinpath(".cache/blood-mcp").glob("*.db")
        ),
    }


def main() -> int:
    base_prompt = (ROOT / "prompt.txt").read_text(encoding="utf-8").strip()
    prompt_no_mcp = (
        base_prompt
        + "\n\nTool constraint: Do NOT use MCP servers. Use standard file and shell tools only."
    )
    prompt_with_mcp = (
        base_prompt
        + "\n\nTool instruction: Use the `blood` MCP server tools (`blood_info`, `blood_search_symbols`, `blood_get_symbol`, `blood_guide`, `blood_examples`, `blood_diagnostics_ref`, `blood_check`, `blood_lint`, `blood_test`) to look up exact APIs/diagnostics and verify your code."
    )

    meta = env_metadata()
    print("ENV:", json.dumps(meta, indent=2), flush=True)

    results = {"environment": meta, "arms": {}}
    # Run control first, then treatment (both cold workspace dirs!)
    for arm_name, disable_mcp, prompt in (
        ("without_mcp", True, prompt_no_mcp),
        ("with_mcp", False, prompt_with_mcp),
    ):
        print(f"\n=== Running arm: {arm_name} (disable_mcp={disable_mcp}) ===", flush=True)
        res = run_monitored_arm(arm_name, ROOT / f"arm_{arm_name}", prompt, disable_mcp)
        results["arms"][arm_name] = res
        print(
            json.dumps(
                {k: v for k, v in res.items() if k not in ("rss_timeline", "final_text_preview")},
                indent=2,
            ),
            flush=True,
        )

    (ROOT / "metrics.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print("\nSaved metrics.json", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
