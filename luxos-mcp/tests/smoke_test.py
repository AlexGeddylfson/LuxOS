#!/usr/bin/env python3
"""Smoke test: drive the luxos_mcp stdio server with raw JSON-RPC.

Usage: PYTHONPATH=/workspace/LuxOS/luxos-driver python3 tests/smoke_test.py
Exits non-zero if any expected response is missing or malformed.
"""
import json
import os
import subprocess
import sys

DRIVER_DIR = "/workspace/LuxOS/luxos-driver"
PKG_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main() -> int:
    msgs = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "smoke-test", "version": "0"},
        }},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "get_model", "arguments": {}}},
        {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "get_product_info", "arguments": {}}},
        {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "get_driver_status", "arguments": {}}},
        {"jsonrpc": "2.0", "id": 6, "method": "no/such/method"},
    ]

    env = dict(os.environ)
    env["PYTHONPATH"] = DRIVER_DIR + os.pathsep + PKG_DIR + os.pathsep + env.get("PYTHONPATH", "")

    p = subprocess.run(
        [sys.executable, "-m", "luxos_mcp.server"],
        input="".join(json.dumps(m) + "\n" for m in msgs).encode(),
        capture_output=True, cwd=PKG_DIR, timeout=60, env=env,
    )

    print("RC:", p.returncode)
    if p.stderr:
        print("--- STDERR ---")
        print(p.stderr.decode()[:2000])

    responses = {}
    for line in p.stdout.decode().splitlines():
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if "id" in d:
            responses[d["id"]] = d

    failures = []
    expected_tools = {"get_model", "get_product_info", "get_driver_status"}

    # 1. initialize must echo protocolVersion + serverInfo
    r1 = responses.get(1)
    if not r1 or "result" not in r1:
        failures.append("initialize failed")
    else:
        print("[1] initialize OK:", json.dumps(r1["result"])[:200])

    # 2. tools/list must expose exactly the 3 read-only tools
    r2 = responses.get(2)
    if not r2 or "result" not in r2:
        failures.append("tools/list failed")
    else:
        names = {t["name"] for t in r2["result"]["tools"]}
        print("[2] tools:", sorted(names))
        if names != expected_tools:
            failures.append(f"tool set mismatch: {sorted(names)}")

    # 3-5. each tool call must return content (or a clean isError, not a JSON-RPC error)
    for rid, name in ((3, "get_model"), (4, "get_product_info"), (5, "get_driver_status")):
        r = responses.get(rid)
        if not r:
            failures.append(f"{name}: no response")
            continue
        if "error" in r:
            print(f"[{rid}] {name} JSON-RPC ERROR:", json.dumps(r["error"]))
            # acceptable only for driver-unavailable on this dev box? No — we want clean results.
            failures.append(f"{name}: JSON-RPC error")
        else:
            res = r["result"]
            text = "".join(c.get("text", "") for c in res.get("content", []))
            print(f"[{rid}] {name} isError={res.get('isError', False)} ({len(text)} chars):", text[:300])

    # 6. unknown method must be a JSON-RPC error, not a crash
    r6 = responses.get(6)
    if r6 and "error" in r6:
        print("[6] unknown-method error OK:", json.dumps(r6["error"]))
    else:
        failures.append("unknown method did not produce a JSON-RPC error")

    if p.returncode != 0:
        failures.append(f"server exited with code {p.returncode}")

    print()
    if failures:
        print("SMOKE TEST FAILED:")
        for f in failures:
            print(" -", f)
        return 1
    print("SMOKE TEST PASSED")
    return 0


def test_smoke() -> None:
    """pytest entry point: run the full JSON-RPC smoke script and require success."""
    assert main() == 0, "smoke test reported failures (see captured output above)"


if __name__ == "__main__":
    sys.exit(main())
