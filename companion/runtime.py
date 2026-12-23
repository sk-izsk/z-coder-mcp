"""Background read-only discovery worker and provider-safe session routing."""
from dataclasses import replace
import json
import os
from pathlib import Path
import subprocess
import threading
import time
import sqlite3

from companion.catalog import Catalog, Source, discover
from companion.scope import accepts_messages, interaction_blocked


class DiscoveryRuntime:
    def __init__(self, directory, computer_id, enrolled, home=None, protected_workspaces=(), protected_sessions=()):
        self.catalog = Catalog(Path(directory) / "catalog.sqlite3", computer_id)
        self.home = Path(home) if home else Path.home()
        self.enrolled = {(s["provider"], s["id"]): s for s in enrolled}
        self.protected_sessions=tuple(protected_sessions)
        self.protected = tuple(str(Path(p).resolve()) for p in protected_workspaces)
        self.sources = {}; self.fingerprints = {}; self.errors = []; self.metadata_cache = {}
        self.running = False; self.last_scan = None
        self.lock = threading.RLock(); self.stop_event = threading.Event()
        self.thread = None

    def start(self):
        self.thread = threading.Thread(target=self._loop, name="zcoder-discovery", daemon=True)
        self.thread.start()

    def close(self):
        self.stop_event.set()
        if self.thread:
            self.thread.join(timeout=5)

    def _loop(self):
        self.running = True
        try:
            while not self.stop_event.is_set():
                self.scan()
                self.stop_event.wait(3)
        finally:
            self.running = False

    def scan(self):
        failures = []
        try:
            found = discover(self.home,self.metadata_cache)
        except (OSError, ValueError):
            self.errors = ["Provider metadata discovery is currently unavailable."]
            return
        by_key = {(s.provider, s.session_id): s for s in found}
        for key, enrolled in self.enrolled.items():
            original = by_key.get(key)
            by_key[key] = Source(key[0], key[1], original.path if original else Path(enrolled["transcript"]), original.cwd if original and original.cwd else enrolled["workspace"], enrolled["title"],
                original.model if original else "", original.archived if original else False,
                original.origin if original else "", original.registry if original else enrolled.get("registry", ""))
        for key, source in by_key.items():
            if self.stop_event.is_set():
                break
            try:
                stat = source.path.stat()
                fingerprint = (stat.st_ino, stat.st_size, stat.st_mtime_ns, source.cwd, source.title, source.registry, source.model)
                if self.fingerprints.get(key) != fingerprint:
                    self.catalog.ingest(source)
                    with self.catalog.db() as db:
                        state = db.execute("SELECT offset FROM sources WHERE provider=? AND id=?", key).fetchone()
                    if state and state[0] == stat.st_size:
                        self.fingerprints[key] = fingerprint
            except (OSError, ValueError, sqlite3.Error):
                failures.append({"provider": source.provider, "sessionId": source.session_id, "error": "History unavailable"})
        with self.lock:
            self.sources = by_key
            self.errors = failures[:20]
            self.last_scan = time.time()

    def is_protected(self,cwd,provider=None,sid=None):
        return interaction_blocked(cwd,self.protected,self.protected_sessions,provider,sid)

    def session(self, provider, sid, codex_binary=None):
        with self.lock:
            source = self.sources.get((provider, sid))
        if not source:
            row = self.catalog.session(provider, sid)
            if not row:
                return None
            source = Source(provider, sid, Path(row["path"]), row["cwd"], row["title"], row["model"], bool(row["archived"]), row["origin"], row["registry"])
        background = False
        base = {"provider": provider, "id": sid, "workspace": source.cwd, "title": source.title,
                "transcript": str(source.path), "registry": source.registry, "binary": codex_binary or ""}
        can_send = False; mode = "unavailable"
        reason = "Read-only history. Open this conversation in the desktop app to continue."
        if self.is_protected(source.cwd,provider,sid):
            reason = "Replies are disabled for this protected project."
        elif not source.path.is_file():
            reason="Cached history only. The provider transcript is currently unavailable."
        elif provider == "codex" and codex_binary and source.path.is_file():
            can_send = True; mode = "queued"
            reason = "Messages go to the original Codex queue. Open this desktop chat to run them."
        elif provider == "claude" and source.registry:
            try:
                metadata = json.loads(Path(source.registry).read_text())
                start = subprocess.run(["/bin/ps", "-o", "lstart=", "-p", str(metadata["pid"])], capture_output=True, text=True,
                    timeout=2, env={**os.environ, "TZ": "UTC"})
                can_send = metadata.get("sessionId") == sid and metadata.get("cwd") == source.cwd and accepts_messages(metadata) and start.returncode == 0 and " ".join(start.stdout.split()) == " ".join(metadata.get("procStart", "").split())
                if can_send:
                    mode = "inbox"; background = metadata.get("kind") == "bg"
                    reason = "Running in the background on your Mac." if background else "Connected to the original Claude desktop session."
            except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.TimeoutExpired):
                pass
        base.update(canSend=can_send, sendMode=mode, statusDetail=reason, background=background)
        return base
