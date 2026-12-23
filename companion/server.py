"""HTTP API for paired devices, plus the setup page."""
from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import threading
import uuid
from urllib.parse import urlsplit, parse_qs

from companion import changes, presence
from companion.account_usage import CodexUsageReader, AccountChanged
from companion.health import addresses, reachable
from companion.liveness import announce
from companion.app import App, Problem, load_config
from companion.pairing import PairingError, qr_svg
from companion.paths import state_directory
from companion.telemetry import chat_telemetry, week
from companion.tls import SecureServer, identity
from companion.usage_collector import load_usage

WEB = Path(__file__).parent / "web"


def handler(app, allowed_hosts, phones=None):
    """`phones` is the (port, certificate fingerprint) of the encrypted server that paired devices use."""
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
            # The address a request arrived on is always this computer, whatever the router assigned today.
            # Names stay refused, which is what stops a web page from rebinding DNS to the companion.
            local = self.connection.getsockname()
            if host not in allowed_hosts and not (reachable(local[0]) and host == f"{local[0]}:{local[1]}"):
                raise Problem(403, "Unknown host.")
            origin = self.headers.get("Origin")
            if origin and origin not in ("http://" + host, "https://" + host):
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
                return self.respond(200,{**result,"computer":app.config["computer"],"addresses":addresses()})
            supplied = self.headers.get("Authorization", "")
            token=supplied.removeprefix("Bearer ") if supplied.startswith("Bearer ") else ""
            legacy=hmac.compare_digest(supplied.encode(),("Bearer "+app.config["token"]).encode())
            if not legacy and not app.pairing.verify(token,device):
                raise Problem(401,"Device trust expired or was revoked. Pair again with a new QR or connection code.")
            if path=="/api/pairing/invite" and self.command=="POST":
                self.body();invite=app.pairing.invite()
                # Without --lan only a simulator on this Mac can connect.
                base=f"https://{(addresses() or ['127.0.0.1'])[0]}:{phones[0]}" if phones else "http://127.0.0.1:"+host.rsplit(":",1)[1]
                pin="&fp="+phones[1] if phones else ""
                payload="zcoder-pair:"+base+"#code="+invite["code"]+pin
                return self.respond(200,{**invite,"qrSvg":qr_svg(payload),"address":base.removeprefix("https://"),"qrPayload":payload,"link":base+"/#key="+token+pin})
            if path=="/api/push/config" and self.command=="GET":
                return self.respond(200,app.push.configuration())
            if path=="/api/push/register" and self.command=="POST":
                body=self.body()
                try:app.push.register(device,body.get("platform"),body.get("token"),app.events.page()["cursor"])
                except ValueError as error:raise Problem(400,str(error))
                return self.respond(200,{"status":"registered"})
            if path=="/api/pairing/devices" and self.command=="GET":
                return self.respond(200,{"devices":[{**d,"current":d["id"]==device} for d in app.pairing.devices() if not d["revoked"]]})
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
                        if not isinstance(cursor, list) or len(cursor) != 3 or cursor[0] not in (0, 1) or not isinstance(cursor[1], (float, int)) or not isinstance(cursor[2], str):
                            raise ValueError()
                except (ValueError, TypeError, UnicodeError):
                    raise Problem(400, "Invalid conversation cursor or filter.")
                return self.respond(200, app.list_sessions(search, provider, cursor, limit, device))
            if path == "/api/health" and self.command == "GET":
                return self.respond(200, app.health.details() if parsed.query == "details=1" else app.health.report())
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
                return self.respond(200,{**result,"events":[e for e in result["events"] if app.alert_wanted(device,e)]})
            if path == "/api/alerts" and self.command in ("GET", "POST"):
                try: return self.respond(200, app.events.alerts(device, self.body() if self.command == "POST" else None))
                except ValueError as error: raise Problem(400, str(error))
            if path == "/api/inbox" and self.command == "GET":
                return self.respond(200, app.inbox(device))
            if path in ("/api/inbox/dismiss", "/api/presence") and self.command == "POST":
                body = self.body()
                try:
                    if path == "/api/presence": presence.set_mode(app.directory, body.get("mode"))
                    else: app.events.dismiss(device, body.get("sequences"))
                except ValueError as error: raise Problem(400, str(error))
                return self.respond(200, presence.report(app.directory))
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
            if path == "/api/search" and self.command == "GET" and app.runtime:
                query = parse_qs(parsed.query, keep_blank_values=True)
                if set(query) != {"query"} or len(query["query"]) != 1: raise Problem(400, "Enter a word to search for.")
                try: return self.respond(200, {"results": app.runtime.catalog.search(query["query"][0], device)})
                except ValueError as error: raise Problem(400, str(error))
            if path == "/api/launch" and self.command in ("GET", "POST") and not parsed.query:
                return self.respond(200, app.options() if self.command == "GET" else app.launch(self.body()))
            if path == "/api/usage" and self.command == "GET":
                return self.respond(200, load_usage(app.directory / "account-usage.json"))
            if path == "/api/usage/history" and self.command == "GET" and app.runtime:
                return self.respond(200, week(app.runtime.catalog))
            if path in ("/api/downloads/android", "/api/downloads/ipad") and self.command == "GET" and not parsed.query:
                name = "z-coder.apk" if path.endswith("android") else "z-coder-unsigned.ipa"
                artifact = WEB.parent.parent / "dist" / name
                if not artifact.is_file():
                    raise Problem(404, "This app has not been built on the Mac yet.")
                return self.respond(200, artifact.read_bytes(), "application/octet-stream")
            parts = path.split("/")
            if len(parts) == 4 and parts[1:3] == ["api", "sessions"] and self.command == "GET" and app.runtime:
                found = app.list_sessions(device=device, only=parts[3].split(":", 1))["sessions"] if ":" in parts[3] else []
                if not found: raise Problem(404, "Conversation not found on this computer.")
                return self.respond(200, found[0])
            if len(parts) == 5 and parts[1:3] == ["api", "sessions"] and parts[4] == "stop" and self.command == "POST":
                self.body(); return self.respond(200, app.stop(parts[3]))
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
                if parts[4] in ("changes", "image") and self.command == "GET":
                    if app.is_protected(session): raise Problem(403, "Files of this protected project stay on the Mac.")
                    if parts[4] == "changes": return self.respond(200, changes.report(session["workspace"]))
                    asked = parse_qs(parsed.query).get("path", [""])[0]
                    uploads = [app.attachments.root / i for i in app.attachments.ready(parts[3])]
                    found = changes.image(asked if asked.startswith("/") else Path(session["workspace"]) / asked, [session["workspace"], *uploads]) if asked else None
                    if not found: raise Problem(404, "This image is not available.")
                    return self.respond(200, *found)
                if parts[4] in ("read", "visibility", "prefs") and self.command == "POST":
                    body = self.body()
                    try:
                        if parts[4] == "read":
                            app.runtime.catalog.read(device, session["provider"], session["id"], body.get("sequence"))
                        elif parts[4] == "prefs":
                            app.runtime.catalog.prefs(session["provider"], session["id"], body)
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
                        body=self.body(710000) # 256 KiB as base64 is 350 KB, or twice that when every character is an escaped slash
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
                    if set(query) - {"before", "limit", "around"} or any(len(v) != 1 for v in query.values()):
                        raise Problem(400, "Invalid history cursor.")
                    try:
                        before = int(query["before"][0]) if "before" in query else None
                        limit = int(query.get("limit", ["200"])[0])
                        around = int(query["around"][0]) if "around" in query else None
                        if around is not None:
                            if not 0 <= around < 2 ** 63 or not app.runtime: raise ValueError()
                            before = app.runtime.catalog.around(*key.split(":", 1), around, limit)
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=state_directory())
    parser.add_argument("--port", type=int, default=47931)
    parser.add_argument("--lan", action="store_true", help="Accept paired devices on the local network and Tailscale, not only this computer")
    # Accepted for login agents installed before 0.4. Addresses are now detected as the network changes.
    parser.add_argument("--vpn-address", help=argparse.SUPPRESS)
    parser.add_argument("--lan-address", help=argparse.SUPPRESS)
    args = parser.parse_args()
    config = load_config(args.directory)
    hosts = {f"localhost:{args.port}", f"127.0.0.1:{args.port}"}
    app = App(config, args.directory)
    phones = secure = None
    if args.lan or args.lan_address or args.vpn_address:
        certificate, key, fingerprint = identity(args.directory)
        phones = (args.port + 1, fingerprint)
        secure = SecureServer(("0.0.0.0", phones[0]), handler(app, set(), phones), certificate, key)
        threading.Thread(target=secure.serve_forever, name="zcoder-phones", daemon=True).start()
    # Plain HTTP never leaves this computer: hooks, the pairing page and simulators use it.
    server = ThreadingHTTPServer(("127.0.0.1", args.port), handler(app, hosts, phones))
    announce(args.directory, args.port)
    print(f"Z Coder companion ready at http://127.0.0.1:{args.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        if secure: secure.shutdown(); secure.server_close()
        app.close()


if __name__ == "__main__":
    main()
