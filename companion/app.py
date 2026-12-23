"""Chat, question and account operations behind the HTTP API."""
from __future__ import annotations

import base64
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import socket
import stat
import subprocess
import threading
import time
import uuid

from tools.codex_queue_test import execute
from companion.questions import extract_questions
from companion.question_bridge import QuestionBridge, save
from companion.runtime import DiscoveryRuntime
from companion.catalog import CODEX_OWN, Source
from companion.usage_collector import UsageCollector
from companion.events import EventStore, EventPump
from companion.attachments import AttachmentStore
from companion.pairing import PairingAuthority
from companion.push import PushDelivery
from companion.provider_tools import codex_binary
from companion.scope import accepts_messages, interaction_blocked
from companion import launch
from companion.health import Health
from companion import alerts, presence
from companion.thread_cost import ThreadCostCache

MAX_HISTORY = 8 * 1024 * 1024


class Problem(Exception):
    def __init__(self, status, message):
        self.status, self.message = status, message


def read_messages(session, before=None, limit=200):
    path = Path(session["transcript"])
    if not path.exists():
        raise Problem(503, "The conversation file is unavailable. Keep the desktop chat open.")
    if path.stat().st_size > MAX_HISTORY:
        raise Problem(413, "This conversation is too large to read before indexing finishes.")
    # Discard an unfinished JSONL record while the provider is still writing it.
    raw = path.read_bytes()
    lines = raw.split(b"\n")[:-1]
    items = []
    identity = False
    partial = False
    observed_rows = []
    for index, line in enumerate(lines):
        try:
            data = json.loads(line)
        except (ValueError, UnicodeError):
            partial = True
            continue
        if not isinstance(data, dict):
            continue
        observed_rows.append(data)
        if session["provider"] == "codex":
            if data.get("type") == "session_meta":
                identity = data.get("payload", {}).get("id") == session["id"]
            if data.get("type") != "response_item":
                continue
            message = data.get("payload", {})
            if message.get("type") != "message":
                continue
            role = message.get("role")
            parts = message.get("content", [])
            text = "\n".join(p.get("text", "") for p in parts
                             if isinstance(p, dict) and p.get("type") in ("input_text", "output_text"))
            if role == "user" and text.startswith(CODEX_OWN):
                continue
        else:
            if data.get("sessionId") == session["id"]:
                identity = True
            if data.get("type") not in ("user", "assistant") or data.get("sessionId") != session["id"]:
                continue
            message = data.get("message", {})
            role = message.get("role", data["type"])
            parts = message.get("content", [])
            text = parts if isinstance(parts, str) else "\n".join(
                p.get("text", "") for p in parts if isinstance(p, dict) and p.get("type") == "text"
                and not p.get("text", "").startswith("<system-reminder>"))
            peer_message = text.startswith("Another Claude session sent a message:")
            if (data.get("isMeta") and not peer_message) or (role == "user" and text.startswith("<system-reminder>")):
                continue
        if role not in ("user", "assistant") or not text.strip():
            continue
        if session["provider"] == "claude" and role == "user" and text.startswith("Another Claude session sent a message:"):
            wrapped = re.search(r"<cross-session-message\b[^>]*>\s*([\s\S]*?)\s*</cross-session-message>", text)
            if wrapped:
                text = wrapped[1]
            else:
                text = text.removeprefix("Another Claude session sent a message:\n").split(
                    "\n\nThis came from another Claude session", 1)[0]
        items.append({"id": str(message.get("id") or data.get("uuid") or "line") + f":{index}",
                      "role": role, "text": text, "timestamp": data.get("timestamp"), "sequence": index})
    if not identity:
        raise Problem(409, "The conversation identity no longer matches. Reconnect the test session.")
    eligible = [item for item in items if before is None or item["sequence"] < before]
    page = eligible[-limit:]
    more = len(eligible) > len(page)
    return {"messages": page, "questions": extract_questions(session["provider"], observed_rows, session["id"]),
            "partial": partial or bool(raw and not raw.endswith(b"\n")),
            "truncated": more, "nextBefore": page[0]["sequence"] if more and page else None}


def claude_send(session, text):
    metadata = json.loads(Path(session["registry"]).read_text())
    if metadata.get("sessionId") != session["id"] or metadata.get("cwd") != session["workspace"]:
        raise Problem(409, "Claude session changed. Reconnect it before sending.")
    if not accepts_messages(metadata):
        raise Problem(409, "This Claude session does not support the tested connection.")
    pid = metadata["pid"]
    # PID reuse must not redirect a message to a different conversation.
    start = subprocess.run(["/bin/ps", "-o", "lstart=", "-p", str(pid)],
                           capture_output=True, text=True, timeout=3,
                           env={**os.environ, "TZ": "UTC"})
    if start.returncode or " ".join(start.stdout.split()) != " ".join(metadata.get("procStart", "").split()):
        raise Problem(409, "Claude restarted. Reconnect the desktop chat.")
    target = Path(metadata["messagingSocketPath"])
    if target.is_symlink() or not stat.S_ISSOCK(target.stat().st_mode) or target.stat().st_uid != os.getuid():
        raise Problem(409, "Claude inbox is unavailable.")
    # Send plain peer text, never approval decisions or permission changes.
    payload = {"type": "user", "message": {"role": "user", "content": text},
               "priority": "next", "msgV": 1, "msg_id": "cc-msg-" + uuid.uuid4().hex}
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
        client.settimeout(5)
        client.connect(str(target))
        client.sendall(json.dumps(payload).encode() + b"\n")
    return {"status": "sent_to_inbox", "deliveryConfirmed": False}


class App:
    def __init__(self, config, directory):
        self.config, self.directory = config, Path(directory)
        self.sessions = {s["provider"] + ":" + s["id"]: s for s in config["sessions"]}
        self.codex_binary=codex_binary(config) if config.get("discoveryEnabled") else None
        self.thread_costs=ThreadCostCache(self.directory,self.codex_binary)
        self.lock = threading.Lock()
        self.busy = set()
        self.bridge = QuestionBridge(self.directory)
        self.runtime = None
        self.usage_collector = None
        self.codex = launch.CodexThreads(self.codex_binary, self.bridge)
        # Chats a phone started here, with the model and effort chosen for each.
        try: self.launched = json.loads((self.directory / "launched.json").read_text())
        except (OSError, ValueError): self.launched = {}
        self.sent = {}
        self.events = EventStore(self.directory)
        self.attachments = AttachmentStore(self.directory)
        self.pairing = PairingAuthority(self.directory)
        self.push = PushDelivery(self.directory,config["computer"]["id"])
        self.event_pump = EventPump(self)
        self.health = Health(self)
        if config.get("discoveryEnabled"):
            self.runtime = DiscoveryRuntime(self.directory, config["computer"]["id"], config["sessions"],
                protected_workspaces=config.get("protectedWorkspaces", []),protected_sessions=config.get("protectedSessions",[]))
            self.runtime.start()
            binary = self.codex_binary
            self.usage_collector = UsageCollector(self.directory, config["computer"]["id"], binary)
            self.usage_collector.start()
        if self.runtime: self.event_pump.start()

    def is_protected(self,session):
        return interaction_blocked(session.get("workspace"),self.config.get("protectedWorkspaces",[]),self.config.get("protectedSessions",[]),session.get("provider"),session.get("id"))

    def close(self):
        self.thread_costs.close()
        self.codex.close()
        self.event_pump.close()
        if self.runtime:
            self.runtime.close()
        if self.usage_collector:
            self.usage_collector.close()

    def history(self, key, before=None, limit=200):
        session = self.session(key)
        if self.runtime and self.runtime.catalog.session(session["provider"], session["id"]):
            history = self.runtime.catalog.page(session["provider"], session["id"], before, limit)
        else:
            history = read_messages(session, before, limit)
        if key in self.launched and not history["messages"] and before is None:
            entry = self.launched[key]
            # Its own stream, so that the real transcript replaces this copy of the first message.
            history.update(messages=[{"id": key + ":0", "role": "user", "text": entry["text"], "timestamp": entry["startedAt"], "sequence": 0}], streamId="starting")
        if session["provider"] == "claude":
            active = self.bridge.pending(session["id"])
            if active:
                history["questions"] = active
        if session["provider"]=="claude":
            history["activity"]=self.claude_activity(session)
        elif self.codex.live(session["id"]):history["activity"]="working" if session["id"] in self.codex.turns else "idle"
        portable=self.bridge.pending(key)
        if portable: history["questions"] = portable + history["questions"]
        if self.is_protected(session):
            history["questions"]=[{**question,"canResolve":False,"state":"protected"} for question in history["questions"]]
        if any(q.get("canResolve") and q.get("state")=="pending" for q in history["questions"]):history["activity"]="waiting_for_answer"
        return history

    def alert_wanted(self, device, event):
        return alerts.wanted(self.events.alerts(device),event,self.runtime.catalog.muted() if self.runtime else ())

    def inbox(self, device="default"):
        """Everything waiting for the user on this computer, then what ended since they last looked."""
        now=time.time();waiting=[];seen=set()
        def add(provider,sid,question):
            key=provider+":"+sid
            try:session=self.session(key)
            except Problem:return
            if self.is_protected(session):return
            seen.add(sid)
            waiting.append({**{k:v for k,v in question.items() if k!="sessionId"},"sessionKey":key,"provider":provider,
                "title":((catalog.session(provider,sid) if catalog else None) or session)["title"],"project":Path(session["workspace"]).name})
        catalog=self.runtime.catalog if self.runtime else None
        for question in self.bridge.pending():
            sid=question["sessionId"];provider,sid=sid.split(":",1) if ":" in sid else ("claude",sid)
            add(provider,sid,question)
        for sid,question in catalog.open_questions(now-12*3600) if catalog else []:
            if sid not in seen:add("claude",sid,{**question,"canResolve":False})
        recent=[]
        for event in self.events.recent(device,("finished","failed"),now-3*86400):
            key=event["sessionKey"];provider,sid=key.split(":",1)
            row=catalog.session(provider,sid) if catalog else None
            # Opening a chat is enough to clear it from here.
            if not row or catalog.has_read(device,provider,sid,event.get("messageSequence",0)):continue
            recent.append({"sequence":event["sequence"],"kind":event["kind"],"createdAt":event["createdAt"],"sessionKey":key,"provider":provider,
                "title":row["title"],"project":Path(row["cwd"]).name,"preview":row["preview"]})
        return {"computer":self.config["computer"],"presence":presence.report(self.directory),"waiting":sorted(waiting,key=lambda q:q.get("expiresAt") or now),"recent":recent}

    def claude_activity(self, session):
        """Claude's own live registry is exact; the hook file covers sessions without one."""
        started = self.launched.get("claude:" + session["id"], {}).get("at", 0)
        if time.time() - started < 180:
            # Claude calls itself idle while it loads, up to a minute before it takes the message.
            try: written = Path(session["transcript"]).stat().st_mtime if Path(session["transcript"]).is_file() else 0
            except OSError: written = 0
            if written < started: return "working"
        try:
            live=json.loads(Path(session["registry"]).read_text())
            if live["sessionId"]==session["id"] and live.get("status"):
                os.kill(live["pid"],0)
                # Anything but busy, such as waiting at a prompt on the Mac, must not leave an older "working" showing.
                return {"busy":"working","idle":"idle"}.get(live["status"],"unknown")
        except (OSError,ValueError,KeyError,TypeError):pass
        if time.time()-started<30:return "working"  # Picked up a moment ago and not registered yet.
        try:
            state=json.loads((self.directory/"activity"/(session["id"]+".json")).read_text())
            if 0<=time.time()-state["updatedAt"]<900:return state["state"]
        except (OSError,ValueError,KeyError,TypeError):pass
        return "unknown"

    def answer_question(self, key, request_id, body):
        session = self.session(key)
        if self.is_protected(session):
            raise Problem(403, "This project is protected from remote interaction.")
        portable=any(q["id"]==request_id for q in self.bridge.pending(key))
        if session["provider"] != "claude" and not portable:
            raise Problem(409, "This native form has no connected response callback. Portable MCP questions use their own answer form.")
        try:
            return self.bridge.answer(key if portable else session["id"], request_id, body.get("answers"), body.get("text"))
        except (FileNotFoundError, ProcessLookupError):
            raise Problem(409, "This question is no longer active.")
        except FileExistsError:
            raise Problem(409, "An answer was already submitted.")
        except ValueError as error:
            raise Problem(400, str(error))

    def session(self, key):
        if key not in self.sessions:
            if self.runtime and ":" in key:
                provider, sid = key.split(":", 1)
                binary = self.codex_binary
                found = self.runtime.session(provider, sid, binary)
                if found:
                    if provider == "codex" and self.codex.live(sid):
                        found.update(background=True, canSend=not self.is_protected(found), sendMode="inbox", statusDetail="Started from Z Coder and running on your Mac.")
                    return self.started_here(key, found)
            raise Problem(404, "Conversation not found on this computer.")
        enrolled=self.sessions[key]
        if self.runtime:
            live=self.runtime.session(enrolled["provider"],enrolled["id"],enrolled.get("binary") or self.codex_binary)
            return {**enrolled,**(live or {})}
        return enrolled

    def started_here(self, key, session):
        """A chat a phone started can be starting still, or let go so that the desktop app can open it."""
        entry = self.launched.get(key)
        if not entry or self.is_protected(session): return session
        if not Path(session["transcript"]).is_file():
            if session["provider"] == "codex": return session
            return {**session, "background": True, "statusDetail": "Claude is starting. If nothing happens within a few minutes, run this on the Mac: claude attach " + session["id"][:8]}
        if (not session["canSend"] or session["sendMode"] == "queued") and entry["project"] in launch.approved(load_config(self.directory)):
            return {**session, "canSend": True, "sendMode": "resume", "statusDetail": "Not running. You can continue it here or in the desktop app."}
        return session

    def remember(self, key, **changes):
        with self.lock:
            self.launched[key] = {**self.launched.get(key, {}), **changes}
            save(self.directory / "launched.json", self.launched)

    def can_choose_model(self, key, session):
        return key in self.launched and not self.is_protected(session) and bool(session.get("canSend")) and (session.get("background") or session.get("sendMode") == "resume")

    def resume_codex(self, session, entry, text, chosen):
        """False when the Codex app has the chat open, which then takes the message from its queue."""
        try: self.codex.resume(session["id"], entry["project"], text, *(reversed(chosen) if chosen else ()))
        except launch.OpenElsewhere:
            if chosen: raise Problem(409, "This chat is open in the Codex app on the Mac. Change its model there.")
            return False
        if chosen: self.remember("codex:" + session["id"], model=chosen[0], effort=chosen[1])
        return True

    def hand_back(self):
        """The desktop apps cannot continue a chat that runs in the background, so finished ones are let go while someone uses the Mac.

        While nobody is there they stay ready, because picking one up again takes Claude up to a minute.
        shortcut: this also ends `claude attach` in a terminal, check for one if people use both.
        """
        idle = presence.idle_seconds()
        if idle is not None and idle >= presence.AWAY_AFTER: return
        self.codex.let_go()
        waiting = []
        for key, entry in list(self.launched.items()):
            # A message just sent may not show as work yet.
            if not key.startswith("claude:") or time.time() - max(entry["at"], self.sent.get(key, 0)) < 30: continue
            session = self.session(key)
            if session["background"] and session["canSend"] and self.claude_activity(session) == "idle" and not self.bridge.pending(session["id"]) and not self.bridge.pending(key): waiting.append((key, session["id"]))
        states = {r.get("sessionId"): r.get("state") for r in launch.agents()} if waiting else {}
        for key, sid in waiting:
            if states.get(sid) != "done": continue
            with self.lock:
                if key in self.busy: continue
                self.busy.add(key)
            try: launch.stop_claude(sid)
            finally:
                with self.lock: self.busy.discard(key)

    def list_sessions(self, query="", provider=None, before=None, limit=50, device="default", only=None):
        if self.runtime:
            self.runtime.catalog.initialize_device(device)
            rows, cursor = self.runtime.catalog.list(query, provider, before, limit, device, only=only)
            sessions = []
            for row in rows:
                key = row["provider"] + ":" + row["id"]
                session = self.session(key)
                if "canSend" not in session:
                    live = self.runtime.session(row["provider"], row["id"], session.get("binary"))
                    session = {**session, **(live or {})}
                active = bool(session.get("canSend"))
                pending=[] if self.is_protected(session) else self.bridge.pending(key)+(self.bridge.pending(row["id"]) if row["provider"]=="claude" else [])
                preview=(("Needs your permission: " if pending[0].get("kind")=="approval" else "Needs your answer: ")+(pending[0].get("approval",{}).get("command") or pending[0]["questions"][0]["text"])[:200]) if pending else row["preview"]
                sessions.append({"key": key, "id": row["id"], "provider": row["provider"], "title": row["title"],
                    "project": Path(row["cwd"]).name or "Project unavailable", "projectPath": row["cwd"],
                    "computerId": self.config["computer"]["id"], "preview": preview, "model": row["model"] or self.launched.get(key, {}).get("model"), "effort": self.launched.get(key, {}).get("effort"),
                    "updatedAt": row["updated"], "pinned": bool(row["pinned"]), "muted": bool(row["muted"]), "renamed": bool(row["custom_title"]), "archived": bool(row["archived"]), "unread": bool(pending) or row["latest_sequence"] > row["read_sequence"],
                    "latestSequence": row["latest_sequence"], "availability": "available" if active else "read_only",
                    "statusDetail": session.get("statusDetail", "Read-only history"), "sendMode": session.get("sendMode", "unavailable"),
                    "capabilities": {"readMessages": True, "sendMessage": active, "observeQuestions": True, "stop": bool(session.get("background")) and not self.is_protected(session), "changeModel": self.can_choose_model(key, session),
                        "resolveStructuredQuestion": not self.is_protected(session) and (any(q.get("canResolve") and q.get("kind")!="approval" for q in pending) or row["provider"] == "claude" and bool(session.get("questionHookEnabled"))), "answerApproval": any(q.get("canResolve") and q.get("kind")=="approval" for q in pending)}})
            encoded = base64.urlsafe_b64encode(json.dumps(cursor).encode()).decode() if cursor else None
            return {"computer": self.config["computer"], "sessions": sessions, "nextCursor": encoded,
                    "discovery": {"running": self.runtime.running, "lastScan": self.runtime.last_scan, "issues": len(self.runtime.errors)}}
        sessions = []
        for key, s in self.sessions.items():
            active = True
            if s["provider"] == "claude":
                try:
                    metadata = json.loads(Path(s["registry"]).read_text())
                    active = metadata.get("sessionId") == s["id"] and metadata.get("cwd") == s["workspace"]
                    if active:
                        os.kill(metadata["pid"], 0)
                except (OSError, ValueError, KeyError, TypeError):
                    active = False
            blocked=self.is_protected(s)
            if blocked:active=False
            try:
                recent = read_messages(s, limit=1)["messages"]
                preview = recent[-1]["text"][:200] if recent else ""
            except Problem:
                preview = "History currently unavailable"
            sessions.append({"key": key, "id": s["id"], "provider": s["provider"], "title": s["title"],
             "project": Path(s["workspace"]).name, "computerId": self.config["computer"]["id"],
             "preview": preview,
             "availability": "available" if active else "desktop_closed",
             "statusDetail": ("Replies are disabled for this protected or unidentified project." if blocked else "Keep this desktop chat open to receive replies." if active else "Reopen this Claude test chat on the Mac to send messages."),
             "capabilities": {"readMessages": True, "sendMessage": active,
                              "observeQuestions": True,
                              "resolveStructuredQuestion": s["provider"] == "claude" and bool(s.get("questionHookEnabled")) and not blocked,
                              "answerApproval": False},
             "experimental": s["provider"] == "claude"})
        return {"computer": self.config["computer"], "sessions": sessions}

    def options(self):
        """What a phone may start here. Read from disk, so an approval on the Mac works at once."""
        config = load_config(self.directory)
        try: codex = self.codex.models() if self.codex_binary else []
        except (launch.LaunchError, TimeoutError): codex = []
        return {"projects": [{"path": p, "name": Path(p).name} for p in launch.approved(config)],
                "claude": launch.CLAUDE if launch.claude_binary() else [], "codex": codex}

    def launch(self, body):
        if not self.runtime: raise Problem(409, "Turn on discovery on this computer first.")
        try: command_id = str(uuid.UUID(body.get("commandId")))
        except (ValueError, TypeError, AttributeError): raise Problem(400, "A valid command ID is required.")
        try: provider, project, text, model, effort = launch.check(load_config(self.directory), body, self.options()[body["provider"]] if body.get("provider") in ("claude", "codex") else [])
        except launch.LaunchError as error: raise Problem(400, str(error))
        digest = hashlib.sha256(json.dumps([provider, project, text, model, effort]).encode()).hexdigest()
        receipt = self.directory / "commands" / (command_id + ".json"); receipt.parent.mkdir(exist_ok=True, mode=0o700)
        record = {"commandId": command_id, "digest": digest, "status": "unknown", "message": "The Mac may have started this chat. Check Chats before trying again."}
        with self.lock:
            if receipt.exists():
                previous = json.loads(receipt.read_text())
                if previous["digest"] != digest: raise Problem(409, "This command ID belongs to a different request.")
                return previous
            # Saved before anything starts, so a repeated request can never start a second chat.
            save(receipt, record)
        try:
            key = launch.start_claude(project, text, model, effort) if provider == "claude" else self.codex.start(project, text, model, effort)
            now = datetime.now(timezone.utc)
            self.remember(key, project=project, model=model, effort=effort, text=text, at=now.timestamp(), startedAt=now.isoformat())
            self.runtime.catalog.seed(provider, key.split(":", 1)[1], project, launch.title(text), text)
            record.update(status="started", sessionKey=key, message="Started on your Mac.")
        except launch.LaunchError as error: record.update(status="rejected", message=str(error))
        except (OSError, TimeoutError, KeyError, subprocess.TimeoutExpired): pass
        save(receipt, record); return record

    def stop(self, key):
        session = self.session(key)
        if self.is_protected(session): raise Problem(403, "This project is protected from remote interaction.")
        if not session.get("background"): raise Problem(409, "This chat belongs to the desktop app. Stop it there.")
        try:
            if session["provider"] == "codex": self.codex.stop(session["id"])
            else: launch.stop_claude(session["id"])
        except (launch.LaunchError, TimeoutError, subprocess.TimeoutExpired) as error: raise Problem(503, str(error) if isinstance(error, launch.LaunchError) else "No answer from the Mac's assistant. Try again.")
        return {"status": "stopped"}

    def send(self, key, body):
        session = self.session(key)
        if self.is_protected(session):
            raise Problem(403, "This project is protected from remote interaction.")
        if session.get("canSend") is False:
            raise Problem(409, session.get("statusDetail", "This conversation is read-only."))
        text, command_id = body.get("text"), body.get("commandId")
        chosen = None
        if body.get("model") or body.get("effort"):
            if not self.can_choose_model(key, session): raise Problem(409, "This chat belongs to the desktop app. Change its model there.")
            try: chosen = launch.choice(session["provider"], body.get("model"), body.get("effort"), launch.CLAUDE if session["provider"] == "claude" else self.codex.models())
            except (launch.LaunchError, TimeoutError) as error: raise Problem(400, str(error))
        if not isinstance(text, str) or not text.strip() or len(text) > 8000:
            raise Problem(400, "Enter a message of 1–8,000 characters.")
        try:
            command_id = str(uuid.UUID(command_id))
        except (ValueError, TypeError, AttributeError):
            raise Problem(400, "A valid command ID is required.")
        original_text=text
        attachment_ids=body.get("attachments", [])
        try: references = self.attachments.references(key, attachment_ids)
        except (ValueError, TypeError): raise Problem(400,"An attachment is unavailable or incomplete.")
        if references:
            text += "\n\nAttachments saved on this computer (use file-reading tools when needed):\n"+"\n".join(references)
        digest = hashlib.sha256(json.dumps(([key, original_text, attachment_ids] if attachment_ids else [key, original_text]) + (list(chosen) if chosen else [])).encode()).hexdigest()
        receipt = self.directory / "commands" / (command_id + ".json")
        receipt.parent.mkdir(exist_ok=True, mode=0o700)
        with self.lock:
            if receipt.exists():
                previous = json.loads(receipt.read_text())
                if previous["digest"] != digest:
                    raise Problem(409, "This command ID belongs to a different message.")
                return previous
            if key in self.busy:
                raise Problem(409, "A message is already being submitted to this session.")
            self.busy.add(key)
            record = {"commandId": command_id, "sessionKey": key, "digest": digest,
                      "status": "unknown", "deliveryConfirmed": False}
            try:
                with receipt.open("x") as handle:
                    os.chmod(receipt, 0o600)
                    json.dump(record, handle)
                    handle.flush()
                    os.fsync(handle.fileno())
            except Exception:
                self.busy.remove(key)
                raise
        try:
            # Read again now that nothing else can touch this chat: it may have been let go a moment ago.
            session = self.session(key)
            entry = self.launched.get(key, {})
            if chosen == (entry.get("model"), entry.get("effort")): chosen = None
            # Verify the configured transcript identity before any dispatch.
            if self.runtime and self.runtime.catalog.session(session["provider"], session["id"]):
                # Indexing validates Codex file identity and filters Claude records by session ID.
                # Dispatch also validates the original Claude runtime immediately before writing.
                source = self.runtime.sources.get((session["provider"], session["id"])) or Source(
                    session["provider"], session["id"], Path(session["transcript"]), session["workspace"], session["title"])
                self.runtime.catalog.ingest(source)
                history = self.runtime.catalog.page(session["provider"], session["id"])
            else:
                history = read_messages(session)
            if self.bridge.pending(key) or (session["provider"] == "claude" and (self.bridge.pending(session["id"]) or any(q["state"] == "pending" for q in history["questions"]))):
                raise Problem(409, "The assistant is waiting for a question answer. Use its available answer form before sending another message.")
            if session["provider"] == "codex" and self.codex.live(session["id"]):
                if chosen and session["id"] in self.codex.turns: raise Problem(409, "Codex is still working. Wait or stop it before changing the model.")
                self.codex.send(session["id"], text, *(reversed(chosen) if chosen else ()))
                if chosen: self.remember(key, model=chosen[0], effort=chosen[1])
                result = {"status": "sent_to_inbox"}
            elif session.get("sendMode") == "resume" and session["provider"] == "codex" and self.resume_codex(session, entry, text, chosen):
                result = {"status": "sent_to_inbox"}
            elif session["provider"] == "codex":
                experiment = {"threadId": session["id"], "marker": command_id,
                              "command": [session["binary"], "queue", "--thread", session["id"], "--message", text]}
                result = execute(experiment, self.directory / "commands" / (command_id + "-provider.json"))
            elif session.get("sendMode") == "resume" or chosen:
                if session.get("sendMode") != "resume" and self.claude_activity(session) != "idle": raise Problem(409, "Claude is still working. Wait or stop it before changing the model.")
                if time.time() - entry["at"] < 15: raise Problem(409, "Claude is still picking up the last message. Try again in a moment.")
                model, effort = chosen or (entry.get("model"), entry.get("effort"))
                launch.resume_claude(session["id"], entry["project"], text, model, effort)
                self.remember(key, model=model, effort=effort, at=time.time())
                result = {"status": "sent_to_inbox"}
            else:
                result = claude_send(session, text)
            self.sent[key] = time.time()
            record.update(status=result["status"], deliveryConfirmed=False)
        except Problem as error:
            record.update(status="rejected", message=error.message)
        except launch.LaunchError as error:
            record.update(status="rejected", message=str(error))
        except Exception:
            record.update(status="unknown", message="Delivery could not be confirmed. Check the conversation before sending again.")
        finally:
            temporary = receipt.with_suffix(".tmp")
            try:
                temporary.write_text(json.dumps(record))
                os.chmod(temporary, 0o600)
                temporary.replace(receipt)
            finally:
                with self.lock:
                    self.busy.remove(key)
        return record


def load_config(directory):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    file = directory / "config.json"
    if not file.exists():
        data = {"computer": {"id": str(uuid.uuid4()), "name": "My Mac"},
                "token": secrets.token_urlsafe(32), "sessions": []}
        with file.open("x") as handle:
            os.chmod(file, 0o600)
            json.dump(data, handle, indent=2)
    return json.loads(file.read_text())
