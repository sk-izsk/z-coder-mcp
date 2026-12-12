#!/usr/bin/env python3
"""Read-only macOS runtime inventory. Requires Python 3.11+, no dependencies.

Only executable names (never process arguments) and local listener metadata are
read. No sockets are opened and no provider process is started or resumed.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import os
from pathlib import Path
import plistlib
import re
import stat
import subprocess
import sys
from typing import Callable


@dataclass(frozen=True)
class CommandResult:
    status: str
    stdout: str = ""
    code: int | None = None


def run_command(argv: list[str], timeout: float = 5) -> CommandResult:
    try:
        result = subprocess.run(
            argv, capture_output=True, text=True, errors="replace", timeout=timeout, check=False
        )
    except subprocess.TimeoutExpired:
        return CommandResult("timeout")
    except PermissionError:
        return CommandResult("permission_denied")
    except FileNotFoundError:
        return CommandResult("unavailable")
    return CommandResult("ok" if result.returncode == 0 else "failed",
                         result.stdout, result.returncode)


def parse_processes(output: str) -> list[dict]:
    """Accept only provider main apps and agent executables, not web helpers."""
    found = []
    for line in output.splitlines():
        parts = line.strip().split(None, 1)
        if len(parts) != 2 or not parts[0].isdigit():
            continue
        executable = parts[1]
        name = Path(executable).name
        lower = name.lower()
        if lower not in {"codex", "claude", "chatgpt"}:
            continue
        provider = "claude" if lower == "claude" else "codex"
        is_app_main = lower == "chatgpt" or executable.endswith(
            "/Claude.app/Contents/MacOS/Claude"
        )
        app_path = executable.split(".app/", 1)[0] + ".app" if ".app/" in executable else None
        found.append({"pid": int(parts[0]), "provider": provider,
                      "kind": "desktop_app" if is_app_main else "agent_runtime",
                      "executable": executable, "appPath": app_path})
    return found


def parse_socket_names(output: str) -> list[str]:
    # lsof's n fields also contain anonymous kernel socket peer addresses.
    return sorted({line[1:] for line in output.splitlines()
                   if line.startswith("n/")})


def parse_tcp_listeners(output: str) -> list[str]:
    return sorted({line[1:] for line in output.splitlines()
                   if line.startswith("n") and not line.startswith("n->")})


def listener_result(result: CommandResult, parser: Callable) -> dict:
    if result.status == "ok":
        return {"status": "observed", "values": parser(result.stdout)}
    # lsof returns 1 and no stdout for no matches. Permission failures can look
    # similar, so never assert that the process has no endpoints in that case.
    if result.status == "failed" and result.code == 1:
        return {"status": "none_reported_or_inaccessible", "values": []}
    return {"status": result.status, "values": []}


def app_metadata(app_path: str | None) -> dict | None:
    if not app_path:
        return None
    try:
        with (Path(app_path) / "Contents/Info.plist").open("rb") as handle:
            data = plistlib.load(handle)
        return {"status": "observed", "version": data.get("CFBundleShortVersionString"),
                "build": data.get("CFBundleVersion"),
                "bundleId": data.get("CFBundleIdentifier")}
    except PermissionError:
        return {"status": "permission_denied"}
    except (OSError, ValueError, plistlib.InvalidFileException):
        return {"status": "unavailable"}


def socket_state(path: Path) -> str:
    try:
        mode = path.stat().st_mode
    except FileNotFoundError:
        return "absent"
    except PermissionError:
        return "permission_denied"
    except OSError:
        return "unavailable"
    return "socket_present_unverified" if stat.S_ISSOCK(mode) else "not_a_socket"


def sanitize(value, home: str):
    """Redact path identities before writing any report to disk/stdout."""
    if isinstance(value, str):
        if home and home != "/":
            value = value.replace(home, "~")
        value = re.sub(r"/Users/[^/\s]+", "/Users/<redacted>", value)
        value = re.sub(r"/Volumes/[^/]+", "/Volumes/<redacted>", value)
        return value
    if isinstance(value, list):
        return [sanitize(item, home) for item in value]
    if isinstance(value, dict):
        return {key: sanitize(item, home) for key, item in value.items()}
    return value


def collect(run: Callable = run_command, home: Path | None = None,
            platform: str = sys.platform) -> dict:
    home = home or Path.home()
    report = {"schemaVersion": 1, "platform": platform,
              "scope": "executable-and-listener-metadata-only",
              "sessionsRead": False, "providerStateChanged": False,
              "attachmentProven": False, "processInspection": "not_run",
              "processes": [], "checks": []}
    if platform != "darwin":
        report["processInspection"] = "unsupported_platform"
        return report
    result = run(["/bin/ps", "-axo", "pid=,comm="])
    report["processInspection"] = result.status
    if result.status == "ok":
        for process in parse_processes(result.stdout):
            process["app"] = app_metadata(process["appPath"])
            pid = str(process["pid"])
            unix = run(["/usr/sbin/lsof", "-nP", "-a", "-p", pid, "-U", "-Fn"])
            tcp = run(["/usr/sbin/lsof", "-nP", "-a", "-p", pid,
                       "-iTCP", "-sTCP:LISTEN", "-Fn"])
            process["unixSockets"] = listener_result(unix, parse_socket_names)
            process["tcpListeners"] = listener_result(tcp, parse_tcp_listeners)
            # Endpoint presence says nothing about protocol or authorization.
            process["controlProtocol"] = "unverified"
            report["processes"].append(process)
    default_socket = home / ".codex/app-server-control/app-server-control.sock"
    report["checks"].append({"name": "codex_default_control_socket",
                             "path": str(default_socket),
                             "status": socket_state(default_socket)})
    return sanitize(report, str(home))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Optional local JSON report (use reports/)")
    args = parser.parse_args()
    report = collect()
    encoded = json.dumps(report, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        # Reports can contain local topology even after identity redaction.
        flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(args.output, flags, 0o600)
        with os.fdopen(fd, "w") as handle:
            os.fchmod(handle.fileno(), 0o600)
            handle.write(encoded)
    else:
        print(encoded, end="")
    return 0 if report["processInspection"] == "ok" else 2


if __name__ == "__main__":
    raise SystemExit(main())
