"""Optional SessionWatcher MCP + direct Codex usage collection, independent of chats."""
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import selectors
import subprocess
import threading
import time
import tomllib

from companion.account_usage import CodexUsageReader
from companion.usage import normalize_sessionwatcher


def sessionwatcher_snapshot(home, timeout=10):
    path = Path(home) / ".codex/config.toml"
    config = tomllib.loads(path.read_text())
    server = config.get("mcp_servers", {}).get("sessionwatcher", {})
    if not isinstance(server.get("command"), str) or not isinstance(server.get("args", []), list):
        raise RuntimeError("SessionWatcher stdio is not configured")
    process = subprocess.Popen([server["command"], *server.get("args", [])], stdin=subprocess.PIPE,
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, bufsize=1)
    selector = selectors.DefaultSelector(); selector.register(process.stdout, selectors.EVENT_READ)
    def request(identifier, method, params):
        process.stdin.write(json.dumps({"jsonrpc": "2.0", "id": identifier, "method": method, "params": params}) + "\n"); process.stdin.flush()
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if not selector.select(max(0, deadline - time.monotonic())): break
            line = process.stdout.readline(2 * 1024 * 1024)
            if not line: break
            try: value = json.loads(line)
            except ValueError: continue
            if value.get("id") == identifier:
                if "error" in value: raise RuntimeError("Usage MCP read unavailable")
                return value.get("result", {})
        raise TimeoutError("Usage MCP timed out")
    try:
        request(1, "initialize", {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "zcoder-readonly-usage", "version": "1.0"}})
        process.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n"); process.stdin.flush()
        result = request(2, "tools/call", {"name": "get_limits", "arguments": {}})
        if isinstance(result.get("structuredContent"), dict): return result["structuredContent"]
        for item in result.get("content", []):
            if item.get("type") == "text":
                parsed = json.loads(item["text"])
                if isinstance(parsed, dict): return parsed
        raise RuntimeError("Usage MCP returned no snapshot")
    finally:
        selector.close(); process.terminate()
        try: process.wait(timeout=2)
        except subprocess.TimeoutExpired: process.kill(); process.wait(timeout=2)
        process.stdin.close(); process.stdout.close()


def forecast(window, now):
    """Straight-line pace over the window so far. Early or tiny readings say nothing useful."""
    try:
        used, length = float(window["usedPercent"]), float(window["windowSeconds"])
        left = (datetime.fromisoformat(window["resetsAt"].replace("Z", "+00:00")) - now).total_seconds()
    except (KeyError, TypeError, ValueError, AttributeError): return {}
    elapsed = length - left
    if left <= 0 or used < 5 or elapsed < length * .05: return {}
    if used >= 100: return {"pace": "used_up"}
    until = (100 - used) / (used / elapsed)
    return {"pace": "runs_out", "runsOutAt": (now + timedelta(seconds=until)).isoformat()} if until < left else {"pace": "lasts"}


def suggestion(accounts):
    """Names the provider with room when the other one is nearly used up."""
    room = {}
    for account in accounts:
        left = [w["remainingPercent"] for w in account.get("windows", []) if isinstance(w.get("remainingPercent"), (int, float))]
        if left and not account.get("stale"): room[account["provider"]] = max(min(left), room.get(account["provider"], 0))
    if set(room) != {"claude", "codex"}: return None
    low, high = sorted(room, key=room.get)
    if room[low] > 20 or room[high] < 40: return None
    name = {"claude": "Claude", "codex": "Codex"}
    return f"{name[low]} has {room[low]:.0f}% left. {name[high]} has more room, with {room[high]:.0f}% left."


def load_usage(path):
    try:
        data = json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return {"accounts": [], "stale": True, "availability": "unavailable"}
    now = datetime.now(timezone.utc)
    for account in data.get("accounts", []):
        try:
            stamp = datetime.fromisoformat(account.get("sourceUpdatedAt", data.get("sourceUpdatedAt", "")).replace("Z", "+00:00"))
            age = (now - stamp).total_seconds()
            account["ageSeconds"] = max(0, age)
            account["stale"] = bool(account.get("stale")) or age > 300 or age < -60
        except (ValueError, TypeError):
            account["stale"] = True
        if not account["stale"]:
            for window in account.get("windows", []): window.update(forecast(window, now))
    data["suggestion"] = suggestion(data.get("accounts", []))
    data["stale"] = any(a.get("stale") for a in data.get("accounts", [])) or not data.get("accounts")
    return data


class UsageCollector:
    def __init__(self, directory, computer_id, codex_binary=None, home=None):
        self.path = Path(directory) / "account-usage.json"
        self.computer_id, self.codex_binary = computer_id, codex_binary
        self.home = Path(home) if home else Path.home()
        self.stop_event = threading.Event(); self.thread = None
        self.collect_lock = threading.Lock()

    def start(self):
        self.thread = threading.Thread(target=self._loop, name="zcoder-usage", daemon=True); self.thread.start()

    def close(self):
        self.stop_event.set()
        if self.thread: self.thread.join(timeout=2)

    def _loop(self):
        while not self.stop_event.is_set():
            self.collect(); self.stop_event.wait(90)

    def collect(self):
        with self.collect_lock:
            return self._collect()

    def _collect(self):
        previous = load_usage(self.path)
        accounts = []
        if self.codex_binary:
            try:
                direct = CodexUsageReader(self.codex_binary).read(self.computer_id)
                accounts.extend({**a, "source": direct["source"], "sourceUpdatedAt": direct["sourceUpdatedAt"], "stale": False} for a in direct["accounts"])
            except (OSError, RuntimeError, ValueError, TimeoutError):
                pass
        try:
            watched = normalize_sessionwatcher(sessionwatcher_snapshot(self.home), self.computer_id)
            covered = {a["provider"] for a in accounts}
            accounts.extend({**a, "source": "sessionwatcher", "sourceUpdatedAt": watched["sourceUpdatedAt"], "stale": watched["stale"]}
                            for a in watched["accounts"] if a["provider"] not in covered)
        except (OSError, RuntimeError, ValueError, TimeoutError):
            pass
        covered = {a["provider"] for a in accounts}
        accounts.extend({**a, "stale": True} for a in previous.get("accounts", []) if a["provider"] not in covered)
        result = {"schemaVersion": 1, "observedAt": datetime.now(timezone.utc).isoformat(), "accounts": accounts,
                  "stale": any(a.get("stale") for a in accounts) or not accounts}
        temporary = self.path.with_suffix(".tmp")
        fd = os.open(temporary, os.O_CREAT | os.O_TRUNC | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "w") as handle: json.dump(result, handle)
        temporary.replace(self.path)
        return result
