"""Dependency-free prototype for explicitly enrolled desktop test sessions."""
from __future__ import annotations

import argparse
import hashlib
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import socket
import stat
import subprocess
import threading
import uuid
from urllib.parse import urlsplit, parse_qs
import base64

from tools.codex_queue_test import execute
from prototype.questions import extract_questions
from prototype.question_bridge import QuestionBridge
from companion.runtime import DiscoveryRuntime
from companion.telemetry import chat_telemetry
from companion.catalog import Source
from companion.usage_collector import UsageCollector, load_usage
from companion.account_usage import CodexUsageReader,AccountChanged
from companion.events import EventStore, EventPump
from companion.attachments import AttachmentStore
from companion.pairing import PairingAuthority, PairingError, qr_svg
from companion.push import PushDelivery
from companion.provider_tools import codex_binary
from companion.paths import state_directory
from companion.scope import interaction_blocked
from companion.thread_cost import ThreadCostCache

WEB = Path(__file__).parent / "web"
MAX_HISTORY = 8 * 1024 * 1024


class Problem(Exception):
    def __init__(self, status, message):
        self.status, self.message = status, message


def read_messages(session, before=None, limit=200):
    path = Path(session["transcript"])
    if not path.exists():
        raise Problem(503, "The conversation file is unavailable. Keep the desktop chat open.")
    if path.stat().st_size > MAX_HISTORY:
        raise Problem(413, "This prototype supports test conversations up to 8 MB.")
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
    if metadata.get("entrypoint") != "claude-desktop" or metadata.get("peerProtocol") != 1:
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
    # The prototype sends plain peer text, never approval decisions or permission changes.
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
        self.events = EventStore(self.directory)
        self.attachments = AttachmentStore(self.directory)
        self.pairing = PairingAuthority(self.directory)
        self.push = PushDelivery(self.directory,config["computer"]["id"])
        self.event_pump = EventPump(self)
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
        if session["provider"] == "claude":
            active = self.bridge.pending(session["id"])
            if active:
                history["questions"] = active
        if session["provider"]=="claude":
            try:
                state=json.loads((self.directory/"activity"/(session["id"]+".json")).read_text())
                import time
                if 0<=time.time()-state["updatedAt"]<120:history["activity"]=state["state"]
            except (OSError,ValueError,KeyError,TypeError):pass
        portable=self.bridge.pending(key)
        if portable: history["questions"] = portable + history["questions"]
        if self.is_protected(session):
            history["questions"]=[{**question,"canResolve":False,"state":"protected"} for question in history["questions"]]
        if any(q.get("canResolve") and q.get("state")=="pending" for q in history["questions"]):history["activity"]="waiting_for_answer"
        return history

    def answer_question(self, key, request_id, body):
        session = self.session(key)
        if self.is_protected(session):
            raise Problem(403, "This project is protected from remote interaction.")
        portable=any(q["id"]==request_id for q in self.bridge.pending(key))
        if session["provider"] != "claude" and not portable:
            raise Problem(409, "This native form has no connected response callback. Portable MCP questions use their own answer form.")
        try:
            return self.bridge.answer(key if portable else session["id"], request_id, body.get("answers"))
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
                    return found
            raise Problem(404, "Session not connected to this prototype.")
        enrolled=self.sessions[key]
        if self.runtime:
            live=self.runtime.session(enrolled["provider"],enrolled["id"],enrolled.get("binary") or self.codex_binary)
            return {**enrolled,**(live or {})}
        return enrolled

    def list_sessions(self, query="", provider=None, before=None, limit=50, device="default"):
        if self.runtime:
            self.runtime.catalog.initialize_device(device)
            rows, cursor = self.runtime.catalog.list(query, provider, before, limit, device)
            sessions = []
            for row in rows:
                key = row["provider"] + ":" + row["id"]
                session = self.session(key)
                if "canSend" not in session:
                    live = self.runtime.session(row["provider"], row["id"], session.get("binary"))
                    session = {**session, **(live or {})}
                active = bool(session.get("canSend"))
                pending=[] if self.is_protected(session) else self.bridge.pending(key)+(self.bridge.pending(row["id"]) if row["provider"]=="claude" else [])
                preview=("Needs your answer · "+pending[0]["questions"][0]["text"][:200]) if pending else row["preview"]
                sessions.append({"key": key, "id": row["id"], "provider": row["provider"], "title": row["title"],
                    "project": Path(row["cwd"]).name or "Project unavailable", "projectPath": row["cwd"],
                    "computerId": self.config["computer"]["id"], "preview": preview, "model": row["model"] or None,
                    "updatedAt": row["updated"], "archived": bool(row["archived"]), "unread": bool(pending) or row["latest_sequence"] > row["read_sequence"],
                    "latestSequence": row["latest_sequence"], "availability": "available" if active else "read_only",
                    "statusDetail": session.get("statusDetail", "Read-only history"), "sendMode": session.get("sendMode", "unavailable"),
                    "capabilities": {"readMessages": True, "sendMessage": active, "observeQuestions": True,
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

    def send(self, key, body):
        session = self.session(key)
        if self.is_protected(session):
            raise Problem(403, "This project is protected from remote interaction.")
        if session.get("canSend") is False:
            raise Problem(409, session.get("statusDetail", "This conversation is read-only."))
        text, command_id = body.get("text"), body.get("commandId")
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
        digest = hashlib.sha256(json.dumps([key, original_text, attachment_ids] if attachment_ids else [key, original_text]).encode()).hexdigest()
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
            if session["provider"] == "codex":
                experiment = {"threadId": session["id"], "marker": command_id,
                              "command": [session["binary"], "queue", "--thread", session["id"], "--message", text]}
                result = execute(experiment, self.directory / "commands" / (command_id + "-provider.json"))
            else:
                result = claude_send(session, text)
            record.update(status=result["status"], deliveryConfirmed=False)
        except Problem as error:
            record.update(status="rejected", message=error.message)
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


def handler(app, allowed_hosts):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass  # No chat bodies, credentials, or request paths in logs.

        def respond(self, status, data, content_type="application/json"):
            encoded = json.dumps(data,ensure_ascii=False).encode() if content_type == "application/json" else data
            tag=None
            if self.command=="GET" and status==200 and content_type=="application/json":
                tag='"'+hashlib.sha256(encoded).hexdigest()+'"'
                if self.headers.get("If-None-Match")==tag:status=304;encoded=b""
            self.send_response(status)
            if tag:self.send_header("ETag",tag)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(encoded)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'")
            self.end_headers()
            self.wfile.write(encoded)

        def body(self, maximum=40000):
            if self.headers.get("Transfer-Encoding"):
                raise Problem(400, "Unsupported transfer encoding.")
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                raise Problem(400, "Invalid request length.")
            if not 0 < length <= maximum:
                raise Problem(413, "Request is too large or empty.")
            try:
                data = json.loads(self.rfile.read(length))
            except (ValueError, UnicodeError):
                raise Problem(400, "Invalid JSON.")
            if not isinstance(data, dict):
                raise Problem(400, "Expected a JSON object.")
            return data

        def route(self):
            host = self.headers.get("Host", "")
            if host not in allowed_hosts:
                raise Problem(403, "Unknown host.")
            origin = self.headers.get("Origin")
            if origin and origin != "http://" + host:
                raise Problem(403, "Cross-site requests are refused.")
            parsed = urlsplit(self.path)
            path = parsed.path
            if path in ("/", "/app.js", "/style.css", "/mobile", "/mobile.js") and self.command == "GET" and not parsed.query:
                file = {"/": ("index.html", "text/html; charset=utf-8"),
                        "/app.js": ("app.js", "text/javascript; charset=utf-8"),
                        "/style.css": ("style.css", "text/css; charset=utf-8"),
                        "/mobile": ("mobile.html", "text/html; charset=utf-8"),
                        "/mobile.js": ("mobile.js", "text/javascript; charset=utf-8")}[path]
                return self.respond(200, (WEB / file[0]).read_bytes(), file[1])
            device = self.headers.get("X-ZCoder-Device", "default")
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", device): raise Problem(400,"Invalid device identity.")
            if path=="/api/pair" and self.command=="POST" and not parsed.query:
                body=self.body()
                try: result=app.pairing.redeem(body.get("code"),device,body.get("name","Mobile device"))
                except PairingError as error: raise Problem(429,str(error))
                return self.respond(200,{**result,"computer":app.config["computer"]})
            supplied = self.headers.get("Authorization", "")
            token=supplied.removeprefix("Bearer ") if supplied.startswith("Bearer ") else ""
            legacy=hmac.compare_digest(supplied.encode(),("Bearer "+app.config["token"]).encode())
            if not legacy and not app.pairing.verify(token,device):
                raise Problem(401,"Device trust expired or was revoked. Pair again with a new QR or connection code.")
            if path=="/api/pairing/invite" and self.command=="POST":
                self.body();invite=app.pairing.invite()
                payload="zcoder-pair:http://"+host+"#code="+invite["code"]
                try:invite["qrSvg"]=qr_svg(payload)
                except ImportError:invite["qrSvg"]=None
                return self.respond(200,{**invite,"address":"http://"+host,"qrPayload":payload})
            if path=="/api/push/config" and self.command=="GET":
                return self.respond(200,app.push.configuration())
            if path=="/api/push/register" and self.command=="POST":
                body=self.body()
                try:app.push.register(device,body.get("platform"),body.get("token"),app.events.page()["cursor"])
                except ValueError as error:raise Problem(400,str(error))
                return self.respond(200,{"status":"registered"})
            if path=="/api/pairing/devices" and self.command=="GET":
                return self.respond(200,{"devices":app.pairing.devices()})
            if path=="/api/pairing/revoke" and self.command=="POST":
                body=self.body();target=body.get("deviceId")
                if not isinstance(target,str):raise Problem(400,"Choose a device.")
                app.pairing.revoke(target);return self.respond(200,{"status":"revoked"})
            if path == "/api/sessions" and self.command == "GET":
                query = parse_qs(parsed.query, keep_blank_values=True)
                if set(query) - {"query", "provider", "before", "limit"} or any(len(v) != 1 for v in query.values()):
                    raise Problem(400, "Invalid conversation query.")
                try:
                    limit = int(query.get("limit", ["50"])[0])
                    provider = query.get("provider", [None])[0]
                    search = query.get("query", [""])[0]
                    if len(search) > 500 or not 1 <= limit <= 200 or provider not in (None, "claude", "codex"):
                        raise ValueError()
                    cursor = None
                    if "before" in query:
                        raw = query["before"][0]
                        if len(raw) > 1000:
                            raise ValueError()
                        cursor = json.loads(base64.urlsafe_b64decode(raw.encode()))
                        if not isinstance(cursor, list) or len(cursor) != 2 or not isinstance(cursor[0], (float, int)) or not isinstance(cursor[1], str):
                            raise ValueError()
                except (ValueError, TypeError, UnicodeError):
                    raise Problem(400, "Invalid conversation cursor or filter.")
                return self.respond(200, app.list_sessions(search, provider, cursor, limit, device))
            if path == "/api/health" and self.command == "GET":
                return self.respond(200, {"protocolVersion": 1, "computer": app.config["computer"],
                    "discovery": bool(app.runtime), "localNetworkOnly": True})
            if path == "/api/visibility/restore" and self.command == "POST" and app.runtime:
                self.body()
                app.runtime.catalog.restore_visibility(device)
                return self.respond(200, {"status": "updated"})
            if path == "/api/events" and self.command == "GET":
                query = parse_qs(parsed.query)
                try:
                    if set(query)-{"after"} or any(len(v)!=1 for v in query.values()): raise ValueError()
                    after = int(query["after"][0]) if "after" in query else None
                    result = app.events.page(after)
                except ValueError: raise Problem(400,"Invalid event cursor.")
                return self.respond(200,result)
            if path == "/api/usage/codex/redeem-reset" and self.command == "POST":
                body = self.body()
                if body.get("confirmed") is not True: raise Problem(400,"Review and confirm using this banked reset first.")
                try: command_id = str(uuid.UUID(body.get("commandId")))
                except (ValueError, TypeError, AttributeError): raise Problem(400,"A command ID is required.")
                binding=body.get("accountBinding")
                if not isinstance(binding,str) or not re.fullmatch(r"[0-9a-f]{64}",binding):raise Problem(400,"Refresh Usage and review the account before using a saved reset.")
                credit_id = body.get("creditId")
                if credit_id is not None and (not isinstance(credit_id,str) or not 1<=len(credit_id)<=512): raise Problem(400,"Invalid reset ID.")
                if not app.usage_collector or not app.usage_collector.codex_binary: raise Problem(409,"Codex account integration unavailable.")
                receipts=app.directory/"reset-commands";receipts.mkdir(exist_ok=True,mode=0o700)
                receipt=receipts/(command_id+".json")
                digest=hashlib.sha256(json.dumps([device,credit_id,binding]).encode()).hexdigest()
                with app.lock:
                    previous=json.loads(receipt.read_text()) if receipt.exists() else None
                    if previous and previous["digest"]!=digest:raise Problem(409,"This request ID belongs to another reset operation.")
                    if previous and previous.get("outcome")!="unknown":return self.respond(200,previous)
                    if not previous:
                        current=load_usage(app.directory/"account-usage.json")
                        if not any(a.get("provider")=="codex" and a.get("accountBinding")==binding and not a.get("stale") and (a.get("resets") or {}).get("availableCount",0) for a in current.get("accounts",[])):
                            raise Problem(409,"Refresh Usage to verify an available reset first.")
                        record={"outcome":"unknown","commandId":command_id,"digest":digest}
                        with receipt.open("x") as handle:os.chmod(receipt,0o600);json.dump(record,handle);handle.flush();os.fsync(handle.fileno())
                try:result=CodexUsageReader(app.usage_collector.codex_binary).consume_reset(credit_id,command_id,binding)
                except AccountChanged as error:raise Problem(409,str(error))
                record={"outcome":result.get("outcome","unknown"),"commandId":command_id,"digest":digest}
                temporary=receipt.with_name(receipt.name+"."+uuid.uuid4().hex+".tmp")
                temporary.write_text(json.dumps(record));os.chmod(temporary,0o600);temporary.replace(receipt)
                threading.Thread(target=app.usage_collector.collect,daemon=True).start()
                return self.respond(200,record)
            if path == "/api/usage" and self.command == "GET":
                return self.respond(200, load_usage(app.directory / "account-usage.json"))
            if path in ("/api/downloads/android", "/api/downloads/ipad") and self.command == "GET" and not parsed.query:
                name = "z-coder-debug.apk" if path.endswith("android") else "z-coder-unsigned.ipa"
                artifact = WEB.parent.parent / "dist" / name
                if not artifact.is_file():
                    raise Problem(404, "This test build has not been packaged yet.")
                return self.respond(200, artifact.read_bytes(), "application/octet-stream")
            parts = path.split("/")
            if len(parts) == 5 and parts[1:3] == ["api", "sessions"] and app.runtime:
                session = app.session(parts[3])
                if parts[4] == "details" and self.command == "GET":
                    try:
                        details = chat_telemetry(app.runtime.catalog, session["provider"], session["id"])
                    except KeyError:
                        raise Problem(404, "This conversation is still being indexed.")
                    if session["provider"]=="codex":
                        cost=app.thread_costs.get(session["id"])
                        if cost:details["cost"]=cost
                    return self.respond(200, details)
                if parts[4] in ("read", "visibility") and self.command == "POST":
                    body = self.body()
                    try:
                        if parts[4] == "read":
                            app.runtime.catalog.read(device, session["provider"], session["id"], body.get("sequence"))
                        else:
                            if not isinstance(body.get("hidden"), bool):
                                raise ValueError("Expected a hidden flag.")
                            app.runtime.catalog.visibility(device, session["provider"], session["id"], body["hidden"])
                    except ValueError as error:
                        raise Problem(400, str(error))
                    return self.respond(200, {"status": "updated"})
            if len(parts) in (5,6,7) and parts[1:3]==["api","sessions"] and parts[4]=="attachments":
                session=app.session(parts[3]);key=parts[3]
                if app.is_protected(session): raise Problem(403,"This project is protected from remote interaction.")
                try:
                    if len(parts)==5 and self.command=="POST":
                        body=self.body();result=app.attachments.create(body.get("id"),key,body.get("name"),body.get("size"),body.get("sha256"))
                    elif len(parts)==6 and self.command=="GET": result=app.attachments.get(parts[5],key)
                    elif len(parts)==7 and self.command=="POST":
                        body=self.body(360000)
                        if parts[6]=="chunk": result=app.attachments.chunk(parts[5],key,body.get("offset"),base64.b64decode(body.get("data",""),validate=True))
                        elif parts[6]=="finish": result=app.attachments.finish(parts[5],key)
                        elif parts[6]=="remove": app.attachments.remove(parts[5],key);result={"status":"removed"}
                        else: raise Problem(404,"Unknown attachment operation.")
                    else: raise Problem(404,"Unknown attachment operation.")
                except (ValueError,TypeError,AttributeError) as error: raise Problem(400,str(error) if isinstance(error,ValueError) else "Invalid attachment request.")
                return self.respond(200,result)
            if (len(parts) == 7 and parts[1:3] == ["api", "sessions"] and parts[4] == "questions"
                    and parts[6] == "answer" and self.command == "POST" and not parsed.query):
                return self.respond(202, app.answer_question(parts[3], parts[5], self.body()))
            if len(parts) == 5 and parts[1:3] == ["api", "sessions"] and parts[4] == "messages":
                key = parts[3]
                if self.command == "GET":
                    query = parse_qs(parsed.query, keep_blank_values=True)
                    if set(query) - {"before", "limit"} or any(len(v) != 1 for v in query.values()):
                        raise Problem(400, "Invalid history cursor.")
                    try:
                        before = int(query["before"][0]) if "before" in query else None
                        limit = int(query.get("limit", ["200"])[0])
                        if not 1 <= limit <= 200 or (before is not None and not 0 <= before < 2 ** 63):
                            raise ValueError()
                    except ValueError:
                        raise Problem(400, "Invalid history cursor.")
                    return self.respond(200, app.history(key, before, limit))
                if self.command == "POST" and not parsed.query:
                    return self.respond(202, app.send(key, self.body()))
            raise Problem(404, "Not found.")

        def do_GET(self):
            try:
                self.route()
            except Problem as error:
                self.respond(error.status, {"error": error.message})
            except (BrokenPipeError, ConnectionResetError):
                pass
            except Exception:
                self.respond(503, {"error": "The desktop connection is unavailable. Try again."})

        do_POST = do_GET

    return Handler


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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=state_directory())
    parser.add_argument("--port", type=int, default=47931)
    parser.add_argument("--vpn-address", help="Optional Tailscale IPv4 address; the private VPN supplies encryption")
    parser.add_argument("--lan-address", help="Optional private IPv4 address for same-Wi-Fi testing; never port-forward this prototype")
    args = parser.parse_args()
    config = load_config(args.directory)
    hosts = {f"localhost:{args.port}", f"127.0.0.1:{args.port}"}
    if args.lan_address:
        address = ipaddress.ip_address(args.lan_address)
        if address.version != 4 or not address.is_private or address.is_loopback:
            parser.error("Use this Mac's private LAN IPv4 address.")
        hosts.add(f"{address}:{args.port}")
    if args.vpn_address:
        try: vpn=ipaddress.ip_address(args.vpn_address)
        except ValueError: parser.error("Invalid VPN address.")
        if vpn not in ipaddress.ip_network("100.64.0.0/10"): parser.error("Use this computer's Tailscale IPv4 address.")
        hosts.add(f"{vpn}:{args.port}")
    app = App(config, args.directory)
    server = ThreadingHTTPServer(("0.0.0.0" if args.lan_address or args.vpn_address else "127.0.0.1", args.port),
                                 handler(app, hosts))
    server.timeout = 10
    print(f"Prototype ready at http://127.0.0.1:{args.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        app.close()


if __name__ == "__main__":
    main()
