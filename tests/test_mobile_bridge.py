import http.client
import json
from pathlib import Path
import tempfile
import threading
import unittest

from http.server import ThreadingHTTPServer
from prototype.server import App, handler, load_config, read_messages


class MobileBridgeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.sid = "00000000-0000-4000-8000-000000000001"
        self.path = self.root / "conversation.jsonl"
        rows = [{"type": "session_meta", "payload": {"id": self.sid}}]
        for n in range(125):
            rows.append({"type": "response_item", "payload": {"type": "message", "id": "repeated-provider-id",
                         "role": "assistant", "content": [{"type": "output_text", "text": f"Message {n}"}]}})
        self.path.write_text("".join(json.dumps(row) + "\n" for row in rows))
        self.session = {"provider": "codex", "id": self.sid, "title": "Mobile test", "workspace": "/test",
                        "transcript": str(self.path), "binary": "/unused"}
        self.config = load_config(self.root)
        self.config["sessions"] = [self.session]

    def test_cursor_walk_has_no_gaps_and_stable_unique_ids(self):
        pages = []; before = None
        while True:
            page = read_messages(self.session, before, 50)
            pages.insert(0, page["messages"])
            before = page["nextBefore"]
            if before is None:
                break
        messages = [item for page in pages for item in page]
        self.assertEqual([m["text"] for m in messages], [f"Message {n}" for n in range(125)])
        self.assertEqual(len({m["id"] for m in messages}), 125)
        self.assertEqual(read_messages(self.session, limit=50)["messages"], pages[-1])

    def test_closed_claude_history_is_readable_but_sending_is_not_advertised(self):
        session = {**self.session, "provider": "claude", "registry": str(self.root / "missing.json")}
        app = App({**self.config, "sessions": [session]}, self.root)
        listed = app.list_sessions()["sessions"][0]
        self.assertFalse(listed["capabilities"]["sendMessage"])
        self.assertEqual(listed["availability"], "desktop_closed")

    def test_native_http_auth_paging_validation_and_download_auth(self):
        app = App(self.config, self.root)
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler(app, set()))
        host = "127.0.0.1:" + str(server.server_port)
        # Configure the exact accepted host after the OS chooses an ephemeral port.
        server.RequestHandlerClass = handler(app, {host})
        thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
        def get(path, authenticated=True, extra=None):
            client = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=3)
            headers = {"Authorization": "Bearer " + self.config["token"]} if authenticated else {}
            headers.update(extra or {})
            try:
                client.request("GET", path, headers=headers)
                response = client.getresponse()
                return response.status, response.read()
            finally:
                client.close()
        try:
            route = f"/api/sessions/codex:{self.sid}/messages"
            status, body = get(route + "?limit=50")
            self.assertEqual(status, 200)
            self.assertEqual(len(json.loads(body)["messages"]), 50)
            for query in ("limit=201", "before=-1", "before=oops", "limit=1&limit=2", "unknown=1"):
                self.assertEqual(get(route + "?" + query)[0], 400)
            self.assertEqual(get("/api/sessions", False)[0], 401)
            self.assertEqual(get("/api/downloads/android", False)[0], 401)
            self.assertEqual(get("/api/sessions", extra={"Origin": "http://elsewhere"})[0], 403)
            self.assertEqual(get("/mobile", False)[0], 200)
        finally:
            server.shutdown(); server.server_close(); thread.join(timeout=2)
