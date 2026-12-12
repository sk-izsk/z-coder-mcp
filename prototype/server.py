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

from tools.codex_queue_test import execute
from prototype.questions import extract_questions
from prototype.question_bridge import QuestionBridge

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
        self.lock = threading.Lock()
        self.busy = set()
        self.bridge = QuestionBridge(self.directory)

    def history(self, key, before=None, limit=200):
        session = self.session(key)
        history = read_messages(session, before, limit)
        if session["provider"] == "claude":
            active = self.bridge.pending(session["id"])
            if active:
                history["questions"] = active
        return history

    def answer_question(self, key, request_id, body):
        session = self.session(key)
        if session["provider"] != "claude":
            raise Problem(409, "Native question responses are not connected for this provider.")
        try:
            return self.bridge.answer(session["id"], request_id, body.get("answers"))
        except (FileNotFoundError, ProcessLookupError):
            raise Problem(409, "This question is no longer active.")
        except FileExistsError:
            raise Problem(409, "An answer was already submitted.")
        except ValueError as error:
            raise Problem(400, str(error))

    def session(self, key):
        if key not in self.sessions:
            raise Problem(404, "Session not connected to this prototype.")
        return self.sessions[key]

    def list_sessions(self):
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
            try:
                recent = read_messages(s, limit=1)["messages"]
                preview = recent[-1]["text"][:200] if recent else ""
            except Problem:
                preview = "History currently unavailable"
            sessions.append({"key": key, "id": s["id"], "provider": s["provider"], "title": s["title"],
             "project": Path(s["workspace"]).name, "computerId": self.config["computer"]["id"],
             "preview": preview,
             "availability": "available" if active else "desktop_closed",
             "statusDetail": ("Keep this desktop chat open to receive replies." if active else "Reopen this Claude test chat on the Mac to send messages."),
             "capabilities": {"readMessages": True, "sendMessage": active,
                              "observeQuestions": True,
                              "resolveStructuredQuestion": s["provider"] == "claude" and bool(s.get("questionHookEnabled")),
                              "answerApproval": False},
             "experimental": s["provider"] == "claude"})
        return {"computer": self.config["computer"], "sessions": sessions}

    def send(self, key, body):
        session = self.session(key)
        text, command_id = body.get("text"), body.get("commandId")
        if not isinstance(text, str) or not text.strip() or len(text) > 8000:
            raise Problem(400, "Enter a message of 1–8,000 characters.")
        try:
            command_id = str(uuid.UUID(command_id))
        except (ValueError, TypeError, AttributeError):
            raise Problem(400, "A valid command ID is required.")
        digest = hashlib.sha256(json.dumps([key, text]).encode()).hexdigest()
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
            history = read_messages(session)
            if session["provider"] == "claude" and (self.bridge.pending(session["id"]) or any(q["state"] == "pending" for q in history["questions"])):
                raise Problem(409, "Claude is waiting for a question answer. Use its available answer form before sending another message.")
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
            encoded = json.dumps(data).encode() if content_type == "application/json" else data
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(encoded)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
            self.end_headers()
            self.wfile.write(encoded)

        def body(self):
            if self.headers.get("Transfer-Encoding"):
                raise Problem(400, "Unsupported transfer encoding.")
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                raise Problem(400, "Invalid request length.")
            if not 0 < length <= 40000:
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
            supplied = self.headers.get("Authorization", "")
            if not hmac.compare_digest(supplied.encode(), ("Bearer " + app.config["token"]).encode()):
                raise Problem(401, "Reconnect this browser using your Mac's connection link.")
            if path == "/api/sessions" and self.command == "GET" and not parsed.query:
                return self.respond(200, app.list_sessions())
            if path in ("/api/downloads/android", "/api/downloads/ipad") and self.command == "GET" and not parsed.query:
                name = "z-coder-debug.apk" if path.endswith("android") else "z-coder-unsigned.ipa"
                artifact = WEB.parent.parent / "dist" / name
                if not artifact.is_file():
                    raise Problem(404, "This test build has not been packaged yet.")
                return self.respond(200, artifact.read_bytes(), "application/octet-stream")
            parts = path.split("/")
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
    parser.add_argument("--directory", type=Path, default=Path("reports/prototype"))
    parser.add_argument("--port", type=int, default=47931)
    parser.add_argument("--lan-address", help="Optional private IPv4 address for same-Wi-Fi testing; never port-forward this prototype")
    args = parser.parse_args()
    config = load_config(args.directory)
    hosts = {f"localhost:{args.port}", f"127.0.0.1:{args.port}"}
    if args.lan_address:
        address = ipaddress.ip_address(args.lan_address)
        if address.version != 4 or not address.is_private or address.is_loopback:
            parser.error("Use this Mac's private LAN IPv4 address.")
        hosts.add(f"{address}:{args.port}")
    server = ThreadingHTTPServer(("0.0.0.0" if args.lan_address else "127.0.0.1", args.port),
                                 handler(App(config, args.directory), hosts))
    server.timeout = 10
    print(f"Prototype ready at http://127.0.0.1:{args.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
