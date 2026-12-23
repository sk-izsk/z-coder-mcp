"""Read-only provider discovery and an incremental, paged SQLite conversation index.

Provider files are never modified. Every database operation owns its connection so
HTTP handlers and the discovery worker cannot accidentally share transactions.
"""
from __future__ import annotations
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import threading
import time
import uuid

from companion.events import stamp
from companion.questions import extract_questions
from companion.steps import extract

UUID = re.compile(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$")
MAX_LINE = 4 * 1024 * 1024
CHUNK_BYTES = 8 * 1024 * 1024


@dataclass(frozen=True)
class Source:
    provider: str
    session_id: str
    path: Path
    cwd: str = ""
    title: str = ""
    model: str = ""
    archived: bool = False
    origin: str = ""
    registry: str = ""


def _text(parts):
    if isinstance(parts, str):
        return parts
    if not isinstance(parts, list):
        return ""
    return "\n".join(p.get("text", "") for p in parts if isinstance(p, dict)
                     and p.get("type") in ("text", "input_text", "output_text")
                     and isinstance(p.get("text"), str)
                     and not p["text"].startswith("<system-reminder>"))


# Codex records what it tells itself as if the user had written it.
CODEX_OWN = ("# AGENTS.md instructions", "<environment_context>", "<skill>", "<turn_aborted>")


def public_message(provider, row, session_id):
    if not isinstance(row, dict):
        return None
    if provider == "codex":
        msg = row.get("payload")
        if row.get("type") != "response_item" or not isinstance(msg, dict) or msg.get("type") != "message":
            return None
    else:
        if row.get("sessionId") != session_id or row.get("type") not in ("user", "assistant"):
            return None
        msg = row.get("message")
        if not isinstance(msg, dict):
            return None
    role = msg.get("role", row.get("type"))
    text = _text(msg.get("content"))
    peer = text.startswith("Another Claude session sent a message:")
    if provider == "claude" and ((row.get("isMeta") and not peer) or text.startswith("<system-reminder>")):
        return None
    if peer:
        wrapped = re.search(r"<cross-session-message\b[^>]*>\s*([\s\S]*?)\s*</cross-session-message>", text)
        text = wrapped[1] if wrapped else text.removeprefix("Another Claude session sent a message:\n").split("\n\nThis came from another Claude session", 1)[0]
    if provider == "codex" and role == "user" and text.startswith(CODEX_OWN):
        return None
    if role not in ("user", "assistant") or not text.strip():
        return None
    timestamp = row.get("timestamp")
    return {"role": role, "text": text, "timestamp": timestamp if isinstance(timestamp, str) else None,
            "externalId": str(msg.get("id") or row.get("uuid") or "")}


def _question_rows(provider, row, sid):
    """Retain only public question calls/results, never unrelated tool output."""
    if provider == "codex":
        payload = row.get("payload", {})
        if isinstance(payload, dict) and payload.get("type") == "function_call" and payload.get("name", "").split(".")[-1] in ("request_user_input", "request_user_input_async"):
            return [row]
        return []
    msg = row.get("message", {})
    parts = msg.get("content", []) if isinstance(msg, dict) else []
    if row.get("sessionId") != sid or not isinstance(parts, list):
        return []
    relevant = [p for p in parts if isinstance(p, dict) and
                ((p.get("type") == "tool_use" and p.get("name") == "AskUserQuestion") or p.get("type") == "tool_result")]
    return [{"type": row.get("type"), "sessionId": sid, "message": {"content": relevant}}] if relevant else []


def discover(home: Path, metadata_cache=None):
    """Metadata discovery covers terminal/desktop/extension records; no execution."""
    home = Path(home)
    metadata_cache = metadata_cache if metadata_cache is not None else {}
    results = {}
    codex = home / ".codex"
    for database in sorted(codex.glob("state*.sqlite"), reverse=True):
        try:
            with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as db:
                db.row_factory = sqlite3.Row
                fields = {r[1] for r in db.execute("PRAGMA table_info(threads)")}
                wanted = [f for f in ("id", "rollout_path", "cwd", "title", "model", "archived", "source", "originator") if f in fields]
                if not {"id", "rollout_path"}.issubset(wanted):
                    continue
                for record in db.execute("SELECT " + ",".join(wanted) + " FROM threads"):
                    d = dict(record)
                    if not UUID.fullmatch(str(d["id"])) or "subagent" in str(d.get("source", "")):
                        continue
                    path = Path(d.get("rollout_path") or "")
                    if not path.is_absolute() or path.is_symlink():
                        continue
                    results[("codex", d["id"])] = Source("codex", d["id"], path, d.get("cwd") or "",
                        d.get("title") or "", d.get("model") or "", bool(d.get("archived")), d.get("originator") or d.get("source") or "")
            break
        except (sqlite3.Error, OSError, ValueError):
            continue
    for parent in (codex / "sessions", codex / "archived_sessions"):
        for path in parent.glob("**/*.jsonl"):
            if path.is_symlink() or not path.resolve().is_relative_to(parent.resolve()):
                continue
            try:
                with path.open("rb") as handle:
                    first = json.loads(handle.readline(MAX_LINE))
                meta = first.get("payload", {})
                sid = meta.get("id")
                if first.get("type") != "session_meta" or not isinstance(sid, str) or not UUID.fullmatch(sid):
                    continue
                if "subagent" in str(meta.get("source", "")):
                    continue
                results.setdefault(("codex", sid), Source("codex", sid, path, meta.get("cwd", ""),
                    archived=parent.name == "archived_sessions", origin=str(meta.get("originator", ""))))
            except (ValueError, OSError, AttributeError):
                continue
    registries = {}
    for registry in (home / ".claude/sessions").glob("*.json"):
        try:
            d = json.loads(registry.read_text())
            if not isinstance(d,dict):continue
            if isinstance(d.get("sessionId"), str):
                registries[d["sessionId"]] = (str(registry), d.get("cwd", ""))
        except (ValueError, OSError):
            continue
    for path in (home / ".claude/projects").glob("*/*.jsonl"):
        sid = path.stem
        if not UUID.fullmatch(sid) or path.is_symlink() or not path.resolve().is_relative_to((home / ".claude/projects").resolve()):
            continue
        registry,cwd = registries.get(sid,("",""))
        try:
            info=path.stat();fingerprint=(info.st_size,info.st_mtime_ns,registry,cwd)
            cached=metadata_cache.get(str(path))
            if cached and cached[0]==fingerprint:
                results[("claude",sid)]=cached[1];continue
        except OSError:continue
        title = ""
        try:
            with path.open("rb") as handle:
                for _ in range(40):
                    line = handle.readline(MAX_LINE)
                    if not line:
                        break
                    try:
                        row = json.loads(line)
                    except ValueError:
                        continue
                    if not isinstance(row,dict) or row.get("sessionId") != sid:
                        continue
                    reported_cwd=row.get("cwd", "")
                    cwd = cwd or (reported_cwd if isinstance(reported_cwd,str) else "")
                    msg = public_message("claude", row, sid)
                    if msg and msg["role"] == "user" and not title:
                        title = msg["text"].splitlines()[0][:100]
                    if cwd and title:
                        break
        except OSError:
            continue
        results[("claude", sid)] = Source("claude", sid, path, cwd, title or "Claude conversation",
            origin="claude-desktop" if sid in registries else "claude", registry=registries.get(sid, ("", ""))[0])
    for source in results.values():
        if source.provider=="claude":
            try:
                info=source.path.stat();registry,cwd=registries.get(source.session_id,("",""))
                metadata_cache[str(source.path)]=((info.st_size,info.st_mtime_ns,registry,cwd),source)
            except OSError:pass
    return list(results.values())


PREFS = "COALESCE(p.pinned,0) AS pinned,COALESCE(p.muted,0) AS muted,COALESCE(p.title,'') AS custom_title"


def renamed(row):
    row = dict(row)
    return {**row, "title": row["custom_title"] or row["title"]}


class Catalog:
    def __init__(self, path, computer_id):
        self.path = str(path)
        self.computer_id = computer_id
        self.lock = threading.RLock()
        with self.db() as db:
            db.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS sessions(
              provider TEXT NOT NULL, id TEXT NOT NULL, path TEXT NOT NULL, cwd TEXT NOT NULL,
              title TEXT NOT NULL, model TEXT NOT NULL DEFAULT '', archived INTEGER NOT NULL DEFAULT 0,
              origin TEXT NOT NULL DEFAULT '', registry TEXT NOT NULL DEFAULT '', updated REAL NOT NULL,
              preview TEXT NOT NULL DEFAULT '', available INTEGER NOT NULL DEFAULT 1,
              PRIMARY KEY(provider,id));
            CREATE TABLE IF NOT EXISTS sources(
              provider TEXT NOT NULL, id TEXT NOT NULL, inode INTEGER NOT NULL, offset INTEGER NOT NULL DEFAULT 0,
              line INTEGER NOT NULL DEFAULT 0, generation INTEGER NOT NULL DEFAULT 0, prefix TEXT NOT NULL DEFAULT '',
              damaged INTEGER NOT NULL DEFAULT 0,
              PRIMARY KEY(provider,id));
            CREATE TABLE IF NOT EXISTS messages(
              sequence INTEGER PRIMARY KEY AUTOINCREMENT, provider TEXT NOT NULL, session TEXT NOT NULL,
              external_id TEXT NOT NULL, source_line INTEGER NOT NULL, generation INTEGER NOT NULL,
              role TEXT NOT NULL, text TEXT NOT NULL, timestamp TEXT,
              UNIQUE(provider,session,generation,source_line));
            CREATE INDEX IF NOT EXISTS message_page ON messages(provider,session,sequence);
            CREATE INDEX IF NOT EXISTS session_recent ON sessions(updated DESC,provider,id);
            CREATE TABLE IF NOT EXISTS questions(
              provider TEXT NOT NULL, session TEXT NOT NULL, id TEXT NOT NULL, payload TEXT NOT NULL,
              PRIMARY KEY(provider,session,id));
            CREATE TABLE IF NOT EXISTS telemetry(
              provider TEXT NOT NULL, session TEXT NOT NULL, request TEXT NOT NULL, payload TEXT NOT NULL,
              PRIMARY KEY(provider,session,request));
            CREATE INDEX IF NOT EXISTS telemetry_time ON telemetry(json_extract(payload,'$.observedAt'));
            CREATE TABLE IF NOT EXISTS steps(
              provider TEXT NOT NULL, session TEXT NOT NULL, id TEXT NOT NULL, after INTEGER NOT NULL, payload TEXT NOT NULL,
              PRIMARY KEY(provider,session,id));
            CREATE INDEX IF NOT EXISTS step_page ON steps(provider,session,after);
            CREATE TABLE IF NOT EXISTS visibility(
              device TEXT NOT NULL, provider TEXT NOT NULL, session TEXT NOT NULL, hidden INTEGER NOT NULL,
              PRIMARY KEY(device,provider,session));
            CREATE TABLE IF NOT EXISTS reads(
              device TEXT NOT NULL, provider TEXT NOT NULL, session TEXT NOT NULL, sequence INTEGER NOT NULL,
              PRIMARY KEY(device,provider,session));
            CREATE TABLE IF NOT EXISTS chat_prefs(
              provider TEXT NOT NULL, session TEXT NOT NULL, pinned INTEGER NOT NULL DEFAULT 0,
              muted INTEGER NOT NULL DEFAULT 0, title TEXT NOT NULL DEFAULT '', PRIMARY KEY(provider,session));
            CREATE VIRTUAL TABLE IF NOT EXISTS message_search USING fts5(text,content='messages',content_rowid='sequence');
            CREATE TRIGGER IF NOT EXISTS message_search_insert AFTER INSERT ON messages BEGIN
              INSERT INTO message_search(rowid,text) VALUES(new.sequence,new.text);
            END;
            CREATE TRIGGER IF NOT EXISTS message_search_delete AFTER DELETE ON messages BEGIN
              INSERT INTO message_search(message_search,rowid,text) VALUES('delete',old.sequence,old.text);
            END;
            CREATE VIRTUAL TABLE IF NOT EXISTS session_search USING fts5(text);
            """)
            # Imported before these were recognized.
            db.execute("DELETE FROM messages WHERE provider='codex' AND role='user' AND (" + " OR ".join(["text GLOB ?"] * len(CODEX_OWN)) + ")", [start + "*" for start in CODEX_OWN])
            db.commit()
        os.chmod(self.path, 0o600)

    def db(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return closing(db)

    def seed(self, provider, sid, cwd, title, preview):
        """List a chat that was just started, before its provider has written a transcript."""
        with self.lock, self.db() as db:
            db.execute("INSERT OR IGNORE INTO sessions(provider,id,path,cwd,title,preview,updated) VALUES(?,?,'',?,?,?,?)", (provider, sid, cwd, title, preview[:300], time.time()))
            db.commit()

    def ingest(self, source: Source):
        """Import one bounded chunk; unfinished rows are retried without advancing."""
        if source.provider not in ("codex", "claude") or not UUID.fullmatch(source.session_id):
            raise ValueError("Invalid provider conversation identity")
        path = Path(source.path)
        if path.is_symlink():
            return 0
        try:
            info = path.stat()
        except OSError:
            return 0
        if source.provider == "codex":
            try:
                with path.open("rb") as identity_file:
                    meta = json.loads(identity_file.readline(MAX_LINE))
                if meta.get("type") != "session_meta" or meta.get("payload", {}).get("id") != source.session_id:
                    return 0
            except (ValueError, OSError, AttributeError):
                return 0
        with self.lock, self.db() as db:
            db.execute("INSERT INTO sessions(provider,id,path,cwd,title,model,archived,origin,registry,updated) VALUES(?,?,?,?,?,?,?,?,?,?) "
                "ON CONFLICT(provider,id) DO UPDATE SET path=excluded.path,cwd=excluded.cwd,"
                "title=CASE WHEN excluded.title<>'' THEN excluded.title ELSE sessions.title END,model=CASE WHEN excluded.model<>'' THEN excluded.model ELSE sessions.model END,"
                "archived=excluded.archived,origin=excluded.origin,registry=excluded.registry,available=1",
                (source.provider, source.session_id, str(path), source.cwd, source.title or "Conversation", source.model,
                 int(source.archived), source.origin, source.registry, info.st_mtime))
            old = db.execute("SELECT * FROM sources WHERE provider=? AND id=?", (source.provider, source.session_id)).fetchone()
            with path.open("rb") as handle:
                # A prefix bounded by the previous offset remains stable as a short file grows.
                prefix_size = min(1024, old["offset"] if old else 0)
                prefix = hashlib.sha256(handle.read(prefix_size)).hexdigest()
                reset = old is not None and (old["inode"] != info.st_ino or old["offset"] > info.st_size or
                    prefix != old["prefix"])
                generation = (old["generation"] + int(reset)) if old else 0
                damaged = bool(old["damaged"]) if old and not reset else False
                offset, line_number = (0, 0) if old is None or reset else (old["offset"], old["line"])
                if reset:
                    for table in ("messages", "questions", "telemetry", "steps"):
                        db.execute(f"DELETE FROM {table} WHERE provider=? AND session=?", (source.provider, source.session_id))
                handle.seek(offset)
                imported = 0
                start_offset = offset
                while offset - start_offset < CHUNK_BYTES:
                    raw = handle.readline(MAX_LINE + 1)
                    if not raw:
                        break
                    if len(raw) > MAX_LINE:
                        damaged = True
                        # Skip an oversized complete record without ever allocating the entire line.
                        while raw and not raw.endswith(b"\n"):
                            raw = handle.readline(MAX_LINE)
                        if not raw.endswith(b"\n"):
                            handle.seek(offset); break
                        line_number += 1; offset = handle.tell(); continue
                    if not raw.endswith(b"\n"):
                        break
                    try:
                        row = json.loads(raw)
                    except (ValueError, UnicodeError):
                        damaged = True
                        line_number += 1; offset = handle.tell(); continue
                    if not isinstance(row, dict):
                        line_number += 1; offset = handle.tell(); continue
                    msg = public_message(source.provider, row, source.session_id)
                    if msg:
                        db.execute("INSERT OR IGNORE INTO messages(provider,session,external_id,source_line,generation,role,text,timestamp) VALUES(?,?,?,?,?,?,?,?)",
                            (source.provider, source.session_id, msg["externalId"], line_number, generation, msg["role"], msg["text"], msg["timestamp"]))
                        db.execute("UPDATE sessions SET preview=?,updated=? WHERE provider=? AND id=?",
                                   (msg["text"][:300], info.st_mtime, source.provider, source.session_id))
                        imported += 1
                    self._metadata(db, source, row, line_number)
                    self._questions(db, source, row)
                    self._steps(db, source, row)
                    line_number += 1; offset = handle.tell()
                handle.seek(0)
                new_prefix = hashlib.sha256(handle.read(min(1024, offset))).hexdigest()
            db.execute("INSERT INTO sources VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(provider,id) DO UPDATE SET inode=excluded.inode,offset=excluded.offset,line=excluded.line,generation=excluded.generation,prefix=excluded.prefix,damaged=excluded.damaged",
                       (source.provider, source.session_id, info.st_ino, offset, line_number, generation, new_prefix, int(damaged)))
            current = db.execute("SELECT rowid,title,cwd,preview FROM sessions WHERE provider=? AND id=?", (source.provider, source.session_id)).fetchone()
            db.execute("DELETE FROM session_search WHERE rowid=?", (current["rowid"],))
            db.execute("INSERT INTO session_search(rowid,text) VALUES(?,?)", (current["rowid"], " ".join((current["title"], current["cwd"], current["preview"])) ))
            db.commit()
            return imported

    def _metadata(self, db, source, row, line):
        if source.provider == "codex":
            payload = row.get("payload", {})
            if not isinstance(payload, dict):
                return
            if row.get("type")=="event_msg" and payload.get("type") in ("task_started","task_complete","turn_aborted","error"):
                activity={"state":"working" if payload["type"]=="task_started" else "idle","observedAt":row.get("timestamp"),
                    "outcome":"failed" if payload.get("error") else {"task_complete":"done","error":"failed"}.get(payload["type"])}
                db.execute("INSERT INTO telemetry VALUES(?,?,?,?) ON CONFLICT(provider,session,request) DO UPDATE SET payload=excluded.payload",(source.provider,source.session_id,"activity",json.dumps(activity)))
            if row.get("type") == "turn_context" and payload.get("model"):
                db.execute("UPDATE sessions SET model=? WHERE provider=? AND id=?", (str(payload["model"]), source.provider, source.session_id))
            if row.get("type") == "event_msg" and payload.get("type") == "token_count" and isinstance(payload.get("info"), dict):
                value = {"kind": "codex_cumulative", "info": payload["info"], "observedAt": row.get("timestamp"), "source": "provider_transcript"}
                db.execute("INSERT INTO telemetry VALUES(?,?,?,?) ON CONFLICT(provider,session,request) DO UPDATE SET payload=excluded.payload",
                           (source.provider, source.session_id, "latest", json.dumps(value)))
                self._codex_day(db, source, payload["info"], row.get("timestamp"))
        else:
            msg = row.get("message", {})
            if row.get("sessionId") != source.session_id or row.get("type") != "assistant" or not isinstance(msg, dict):
                return
            # Only a finished turn or a provider error ends work; tool steps in between do not.
            outcome = "failed" if row.get("isApiErrorMessage") else "done" if msg.get("stop_reason") == "end_turn" else None
            db.execute("INSERT INTO telemetry VALUES(?,?,?,?) ON CONFLICT(provider,session,request) DO UPDATE SET payload=excluded.payload",
                       (source.provider, source.session_id, "activity", json.dumps({"state": "unknown", "outcome": outcome, "observedAt": row.get("timestamp")})))
            model = msg.get("model")
            if isinstance(model, str) and not model.startswith("<"):
                db.execute("UPDATE sessions SET model=? WHERE provider=? AND id=?", (model, source.provider, source.session_id))
            if isinstance(msg.get("usage"), dict) and msg.get("id"):
                value = {"kind": "claude_request", "usage": msg["usage"], "model": model, "observedAt": row.get("timestamp"), "source": "provider_transcript"}
                db.execute("INSERT INTO telemetry VALUES(?,?,?,?) ON CONFLICT(provider,session,request) DO UPDATE SET payload=excluded.payload",
                           (source.provider, source.session_id, msg["id"], json.dumps(value)))

    def _codex_day(self, db, source, info, observed):
        """Codex reports running totals, so each day keeps where it started and where it ended."""
        total, last = ((info.get(name) or {}).get("total_tokens") for name in ("total_token_usage", "last_token_usage"))
        if not isinstance(total, int) or not stamp(observed):
            return
        key = (source.provider, source.session_id, "day:" + datetime.fromtimestamp(stamp(observed)).date().isoformat())
        old = db.execute("SELECT payload FROM telemetry WHERE provider=? AND session=? AND request=?", key).fetchone()
        start = json.loads(old[0])["start"] if old else max(0, total - (last if isinstance(last, int) else total))
        model = db.execute("SELECT model FROM sessions WHERE provider=? AND id=?", key[:2]).fetchone()[0]
        db.execute("INSERT OR REPLACE INTO telemetry VALUES(?,?,?,?)", (*key, json.dumps({"start": start, "end": total, "model": model, "observedAt": observed})))

    def _steps(self, db, source, row):
        new, results = extract(source.provider, row, source.session_id)
        key = (source.provider, source.session_id)
        if new:
            after = db.execute("SELECT COALESCE(MAX(sequence),0) FROM messages WHERE provider=? AND session=?", key).fetchone()[0]
            db.executemany("INSERT OR IGNORE INTO steps VALUES(?,?,?,?,?)", [(*key, step["id"], after, json.dumps(step)) for step in new])
        for result in results:
            row = db.execute("SELECT payload FROM steps WHERE provider=? AND session=? AND id=?", (*key, result["id"])).fetchone()
            if row:
                db.execute("UPDATE steps SET payload=? WHERE provider=? AND session=? AND id=?", (json.dumps({**json.loads(row[0]), **result}), *key, result["id"]))

    def _questions(self, db, source, row):
        rows = _question_rows(source.provider, row, source.session_id)
        if not rows:
            return
        questions = extract_questions(source.provider, rows, source.session_id)
        for question in questions:
            db.execute("INSERT INTO questions VALUES(?,?,?,?) ON CONFLICT(provider,session,id) DO UPDATE SET payload=excluded.payload",
                       (source.provider, source.session_id, question["id"], json.dumps(question)))
        if source.provider == "claude":
            for record in rows:
                for part in record["message"]["content"]:
                    if part.get("type") == "tool_result":
                        db.execute("DELETE FROM questions WHERE provider=? AND session=? AND id=?", (source.provider, source.session_id, part.get("tool_use_id", "")))

    def session(self, provider, sid):
        with self.db() as db:
            row = db.execute("SELECT s.*," + PREFS + " FROM sessions s LEFT JOIN chat_prefs p ON p.provider=s.provider AND p.session=s.id WHERE s.provider=? AND s.id=?", (provider, sid)).fetchone()
            return renamed(row) if row else None

    def prefs(self, provider, sid, changes):
        """Pin, mute and rename are shared by all of the user's devices. An empty title restores the original."""
        if not isinstance(changes, dict) or not changes or set(changes) - {"pinned", "muted", "title"}:
            raise ValueError("Choose what to change.")
        if any(not isinstance(changes[k], bool) for k in changes if k != "title") or not isinstance(changes.get("title", ""), str) or len(changes.get("title", "")) > 120:
            raise ValueError("Use a name of up to 120 characters.")
        with self.lock, self.db() as db:
            db.execute("INSERT OR IGNORE INTO chat_prefs(provider,session) VALUES(?,?)", (provider, sid))
            for name, value in changes.items():
                db.execute(f"UPDATE chat_prefs SET {name}=? WHERE provider=? AND session=?", (" ".join(value.split()) if name == "title" else int(value), provider, sid))
            db.commit()

    def muted(self):
        with self.db() as db:
            return {r[0] for r in db.execute("SELECT provider||':'||session FROM chat_prefs WHERE muted=1")}

    def around(self, provider, sid, sequence, limit=50):
        """The page cursor that puts this message in the middle."""
        with self.db() as db:
            row = db.execute("SELECT sequence FROM messages WHERE provider=? AND session=? AND sequence>? ORDER BY sequence LIMIT 1 OFFSET ?", (provider, sid, sequence, limit // 2)).fetchone()
        return row[0] if row else None

    def page(self, provider, sid, before=None, limit=50):
        if not 1 <= limit <= 200 or (before is not None and (not isinstance(before, int) or before < 0)):
            raise ValueError("Invalid history page")
        with self.db() as db:
            sql = "SELECT * FROM messages WHERE provider=? AND session=?"
            values = [provider, sid]
            if before is not None:
                sql += " AND sequence<?"; values.append(before)
            candidates=db.execute(sql.replace("SELECT *","SELECT sequence,length(CAST(text AS BLOB)) AS bytes")+" ORDER BY sequence DESC LIMIT ?",(*values,limit+1)).fetchall()
            selected=[];used=0
            for candidate in candidates[:limit]:
                if selected and used+candidate["bytes"]*6>2*1024*1024:break
                selected.append(candidate["sequence"]);used+=candidate["bytes"]*6
            rows=db.execute("SELECT * FROM messages WHERE sequence IN ("+",".join("?" for _ in selected)+") ORDER BY sequence DESC",selected).fetchall() if selected else []
            more=len(candidates)>len(rows)
            messages = [{"id": f"{r['provider']}:{r['session']}:{r['sequence']}", "role": r["role"], "text": r["text"],
                         "timestamp": r["timestamp"], "sequence": r["sequence"]} for r in reversed(rows)]
            # Work done before the first message belongs to the page that has no earlier one.
            first, last = (messages[0]["sequence"] if more else 0, messages[-1]["sequence"] if before is not None else 2 ** 62) if messages else (0, 2 ** 62)
            steps = [{**json.loads(r[1]), "after": r[0]} for r in db.execute("SELECT after,payload FROM steps WHERE provider=? AND session=? AND after BETWEEN ? AND ? ORDER BY rowid DESC LIMIT 300", (provider, sid, first, last))][::-1]
            questions = [json.loads(r[0]) for r in db.execute("SELECT payload FROM questions WHERE provider=? AND session=?", (provider, sid))]
            state = db.execute("SELECT so.offset,so.damaged,s.path FROM sources so JOIN sessions s ON s.provider=so.provider AND s.id=so.id WHERE so.provider=? AND so.id=?", (provider, sid)).fetchone()
            try:
                partial = bool(state and (state["damaged"] or Path(state["path"]).stat().st_size > state["offset"]))
            except OSError:
                partial = True
            generation = db.execute("SELECT generation FROM sources WHERE provider=? AND id=?", (provider, sid)).fetchone()
            activity_row=db.execute("SELECT payload FROM telemetry WHERE provider=? AND session=? AND request='activity'",(provider,sid)).fetchone()
            activity=json.loads(activity_row[0]) if activity_row else {}
            from companion.events import stamp
            activity_stamp=stamp(activity.get("observedAt"))
            activity_state="unknown"
            if activity_stamp:
                # A long command writes nothing for minutes, so trust a started turn for a while,
                # and for as long as the transcript keeps growing.
                try:growing=time.time()-Path(state["path"]).stat().st_mtime<120
                except (OSError,TypeError):growing=False
                if abs(time.time()-activity_stamp)<900 or growing:activity_state=activity.get("state","unknown")
            return {"messages": messages, "steps": steps, "questions": questions, "activity":activity_state,"outcome":activity.get("outcome"),"outcomeAt":activity.get("observedAt"),"partial": partial, "truncated": more,
                    "streamId": f"{provider}:{sid}:{generation[0]}" if generation else None,
                    "nextBefore": messages[0]["sequence"] if more and messages else None}

    def list(self, query="", provider=None, before=None, limit=50, device="default", include_hidden=False, only=None):
        if provider not in (None, "claude", "codex") or not 1 <= limit <= 200:
            raise ValueError("Invalid conversation query")
        conditions = []; values = []
        if only:
            conditions.append("s.provider=? AND s.id=?"); values += only; include_hidden = True
        if provider:
            conditions.append("s.provider=?"); values.append(provider)
        if not include_hidden:
            conditions.append("NOT EXISTS(SELECT 1 FROM visibility v WHERE v.device=? AND v.provider=s.provider AND v.session=s.id AND v.hidden=1)"); values.append(device)
        terms = query.casefold().split()[:12]
        if terms:
            # Match what the provider recorded, or the name the user gave the chat.
            likes = ["%" + word.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%" for word in terms]
            recorded = ["LOWER(s.title||' '||s.cwd||' '||s.preview) LIKE ? ESCAPE '\\'"] * len(terms)
            if all(any(c.isalnum() for c in word) for word in terms):
                recorded.insert(0, "s.rowid IN (SELECT rowid FROM session_search WHERE session_search MATCH ?)")
                values.append(" AND ".join('"' + word.replace('"', '""') + '"*' for word in terms))
            conditions.append("((" + " AND ".join(recorded) + ") OR (" + " AND ".join(["LOWER(p.title||' '||s.cwd) LIKE ? ESCAPE '\\'"] * len(terms)) + "))")
            values += likes + likes
        if before:
            conditions.append("(COALESCE(p.pinned,0),s.updated,s.provider||':'||s.id)<(?,?,?)"); values += before
        where = " WHERE " + " AND ".join(conditions) if conditions else ""
        with self.db() as db:
            rows = db.execute("SELECT s.*,COALESCE((SELECT MAX(sequence) FROM messages m WHERE m.provider=s.provider AND m.session=s.id),0) AS latest_sequence,"
                "COALESCE((SELECT sequence FROM reads r WHERE r.device=? AND r.provider=s.provider AND r.session=s.id),0) AS read_sequence," + PREFS + " FROM sessions s LEFT JOIN chat_prefs p ON p.provider=s.provider AND p.session=s.id" +
                where + " ORDER BY COALESCE(p.pinned,0) DESC,s.updated DESC,s.provider||':'||s.id DESC LIMIT ?", [device, *values, limit + 1]).fetchall()
            result = [renamed(r) for r in rows[:limit]]
            cursor = [result[-1]["pinned"], result[-1]["updated"], result[-1]["provider"] + ":" + result[-1]["id"]] if len(rows) > limit else None
            return result, cursor

    def open_questions(self, since):
        """Unanswered Claude questions in chats used since then."""
        with self.db() as db:
            rows = db.execute("SELECT q.session,q.payload FROM questions q JOIN sessions s ON s.provider=q.provider AND s.id=q.session WHERE q.provider='claude' AND s.updated>?", (since,)).fetchall()
        return [(r[0], json.loads(r[1])) for r in rows]

    def has_read(self, device, provider, sid, sequence):
        with self.db() as db:
            row = db.execute("SELECT sequence FROM reads WHERE device=? AND provider=? AND session=?", (device, provider, sid)).fetchone()
        return bool(row and row[0] >= sequence)

    def visibility(self, device, provider, sid, hidden):
        with self.db() as db:
            db.execute("INSERT INTO visibility VALUES(?,?,?,?) ON CONFLICT(device,provider,session) DO UPDATE SET hidden=excluded.hidden", (device, provider, sid, int(hidden)))
            db.commit()

    def restore_visibility(self, device):
        with self.db() as db:
            db.execute("UPDATE visibility SET hidden=0 WHERE device=?", (device,)); db.commit()

    def initialize_device(self,device):
        # Imported history starts read; messages arriving after the first successful sync become unread.
        with self.lock,self.db() as db:
            db.execute("CREATE TABLE IF NOT EXISTS device_baselines(device TEXT PRIMARY KEY)")
            if not db.execute("SELECT 1 FROM device_baselines WHERE device=?",(device,)).fetchone():
                db.execute("INSERT OR IGNORE INTO reads(device,provider,session,sequence) SELECT ?,provider,session,MAX(sequence) FROM messages GROUP BY provider,session",(device,))
                db.execute("INSERT INTO device_baselines VALUES(?)",(device,));db.commit()

    def read(self, device, provider, sid, sequence):
        if not isinstance(sequence, int) or isinstance(sequence, bool) or sequence < 0:
            raise ValueError("Invalid read marker")
        with self.db() as db:
            actual = db.execute("SELECT MAX(sequence) FROM messages WHERE provider=? AND session=?", (provider, sid)).fetchone()[0] or 0
            db.execute("INSERT INTO reads VALUES(?,?,?,?) ON CONFLICT(device,provider,session) DO UPDATE SET sequence=MAX(reads.sequence,excluded.sequence)", (device, provider, sid, min(sequence, actual)))
            db.commit()

    def telemetry(self, provider, sid):
        with self.db() as db:
            return [json.loads(r[0]) for r in db.execute("SELECT payload FROM telemetry WHERE provider=? AND session=? AND request != 'activity' AND request NOT LIKE 'day:%'", (provider, sid))]

    def token_records(self, since):
        """(provider, folder, request, payload) of every token report since a UTC timestamp."""
        with self.db() as db:
            return [(r[0], r[1], r[2], json.loads(r[3])) for r in db.execute("SELECT t.provider,s.cwd,t.request,t.payload FROM telemetry t JOIN sessions s ON s.provider=t.provider AND s.id=t.session "
                "WHERE json_extract(t.payload,'$.observedAt')>=? AND t.request NOT IN ('activity','latest')", (since,))]

    def search(self, query, device="default", limit=50):
        """Messages from every visible chat, newest first."""
        words = query.split()[:12]
        if not words or len(query) > 500 or not any(c.isalnum() for c in query):
            raise ValueError("Enter a word to search for.")
        expression = " AND ".join('"' + word.replace('"', '""') + '"*' for word in words)
        # CROSS JOIN keeps the text index in front. It then reads matches newest first and stops at the limit.
        with self.db() as db:
            rows = db.execute("SELECT m.sequence,m.role,m.timestamp,s.provider,s.id,s.title,s.cwd,s.updated," + PREFS + ",snippet(message_search,0,'','','…',28) AS snippet FROM message_search f "
                "CROSS JOIN messages m ON m.sequence=f.rowid JOIN sessions s ON s.provider=m.provider AND s.id=m.session LEFT JOIN chat_prefs p ON p.provider=s.provider AND p.session=s.id "
                "WHERE message_search MATCH ? AND NOT EXISTS(SELECT 1 FROM visibility v WHERE v.device=? AND v.provider=s.provider AND v.session=s.id AND v.hidden=1) ORDER BY f.rowid DESC LIMIT ?", (expression, device, limit)).fetchall()
        return [{"sessionKey": r["provider"] + ":" + r["id"], "provider": r["provider"], "title": renamed(r)["title"], "project": Path(r["cwd"]).name, "sequence": r["sequence"],
                 "role": r["role"], "timestamp": r["timestamp"], "snippet": r["snippet"]} for r in rows]

    def search_messages(self, provider, sid, query, limit=50):
        words = query.split()[:12]
        if not words or len(query) > 500 or not 1 <= limit <= 100:
            raise ValueError("Enter a bounded history search.")
        expression = " AND ".join('"' + word.replace('"', '""') + '"*' for word in words)
        with self.db() as db:
            rows = db.execute("SELECT m.* FROM message_search f CROSS JOIN messages m ON m.sequence=f.rowid WHERE message_search MATCH ? AND m.provider=? AND m.session=? ORDER BY f.rowid DESC LIMIT ?", (expression, provider, sid, limit)).fetchall()
            return [{"id": f"{provider}:{sid}:{r['sequence']}", "sequence": r["sequence"], "role": r["role"], "text": r["text"], "timestamp": r["timestamp"]} for r in rows]
