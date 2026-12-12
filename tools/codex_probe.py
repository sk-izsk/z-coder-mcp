#!/usr/bin/env python3
"""Check a supplied Codex control socket using initialization only.

This invokes `app-server proxy`, never `app-server` itself. It does not start a
daemon, list conversations, resume threads, send prompts, or answer approvals.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import selectors
import subprocess
import sys
import time

from tools.desktop_doctor import socket_state

INITIALIZE = {"id": 1, "method": "initialize", "params": {
    "clientInfo": {"name": "z_coder_feasibility", "title": "Z Coder probe", "version": "0.1.0"}
}}
MAX_BYTES = 65536


def probe_proxy(command: list[str], timeout: float = 5) -> dict:
    """Bounded JSONL reader; raw responses and stderr are never returned."""
    if timeout <= 0 or timeout > 30:
        raise ValueError("timeout must be greater than zero and at most 30 seconds")
    report = {"status": "not_started", "attachmentProven": False,
              "sessionControlProven": False}
    try:
        child = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL)
    except (OSError, ValueError):
        return {**report, "status": "proxy_unavailable"}
    try:
        assert child.stdin is not None and child.stdout is not None
        try:
            child.stdin.write(json.dumps(INITIALIZE).encode() + b"\n")
            child.stdin.flush()
        except (OSError, ValueError):
            return {**report, "status": "proxy_closed"}
        deadline = time.monotonic() + timeout
        pending = b""
        total = 0
        with selectors.DefaultSelector() as selector:
            selector.register(child.stdout, selectors.EVENT_READ)
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return {**report, "status": "timeout"}
                if not selector.select(remaining):
                    return {**report, "status": "timeout"}
                chunk = child.stdout.read1(4096)
                if not chunk:
                    return {**report, "status": "proxy_closed"}
                total += len(chunk)
                if total > MAX_BYTES:
                    return {**report, "status": "response_too_large"}
                pending += chunk
                while b"\n" in pending:
                    line, pending = pending.split(b"\n", 1)
                    if not line.strip():
                        continue
                    try:
                        response = json.loads(line)
                    except (ValueError, UnicodeError):
                        return {**report, "status": "invalid_json"}
                    if not isinstance(response, dict):
                        return {**report, "status": "invalid_message"}
                    if response.get("id") != 1:
                        # Ignore unrelated notifications without logging content.
                        continue
                    if isinstance(response.get("error"), dict):
                        code = response["error"].get("code")
                        return {**report, "status": "protocol_error",
                                "errorCode": code if isinstance(code, int) else None}
                    result = response.get("result")
                    if not isinstance(result, dict) or not isinstance(result.get("userAgent"), str):
                        return {**report, "status": "unexpected_response"}
                    try:
                        child.stdin.write(b'{"method":"initialized","params":{}}\n')
                        child.stdin.flush()
                    except OSError:
                        return {**report, "status": "proxy_closed"}
                    return {**report, "status": "initialized",
                            "meaning": "protocol handshake only; existing-session access remains untested"}
    finally:
        # Terminate only our proxy child, never the server it connects to.
        if child.poll() is None:
            child.terminate()
        try:
            child.wait(timeout=1)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()
        if child.stdin:
            child.stdin.close()
        if child.stdout:
            child.stdout.close()


def probe_socket(path: Path, binary: str = "codex", timeout: float = 5) -> dict:
    state = socket_state(path)
    if state != "socket_present_unverified":
        return {"status": state, "attachmentProven": False, "sessionControlProven": False}
    return probe_proxy([binary, "app-server", "proxy", "--sock", str(path)], timeout)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--socket", required=True, type=Path,
                        help="Explicit existing desktop-owned Codex control socket")
    parser.add_argument("--binary", default="codex", help="Codex executable matching the host")
    parser.add_argument("--timeout", default=5, type=float)
    args = parser.parse_args()
    if not 0 < args.timeout <= 30:
        parser.error("timeout must be greater than zero and at most 30 seconds")
    report = probe_socket(args.socket.expanduser(), args.binary, args.timeout)
    print(json.dumps(report, indent=2))
    return 0 if report["status"] == "initialized" else 2


if __name__ == "__main__":
    raise SystemExit(main())
