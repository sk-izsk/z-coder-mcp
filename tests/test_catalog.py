import json
from pathlib import Path
import tempfile
import unittest
import uuid

from companion.catalog import Catalog, Source, discover


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name); self.sid = str(uuid.uuid4())
        self.path = self.root / "rollout.jsonl"
        self.catalog = Catalog(self.root / "catalog.sqlite3", "computer-a")
        self.source = Source("codex", self.sid, self.path, "/projects/demo", "Example chat")
        self.rows = [{"type": "session_meta", "payload": {"id": self.sid}}]

    def message(self, n, role="assistant"):
        return {"type": "response_item", "payload": {"type": "message", "id": "reused-id", "role": role,
                "content": [{"type": "output_text", "text": f"message {n}"}]}}

    def write(self):
        self.path.write_text("".join(json.dumps(row) + "\n" for row in self.rows))

    def test_incremental_restart_and_duplicate_ids(self):
        self.rows += [self.message(n) for n in range(125)]; self.write()
        self.assertEqual(self.catalog.ingest(self.source), 125)
        self.assertEqual(self.catalog.ingest(self.source), 0)
        self.catalog = Catalog(self.root / "catalog.sqlite3", "computer-a")
        self.assertEqual(self.catalog.ingest(self.source), 0)
        messages = []; before = None
        while True:
            page = self.catalog.page("codex", self.sid, before, 50)
            messages = page["messages"] + messages; before = page["nextBefore"]
            if before is None: break
        self.assertEqual([m["text"] for m in messages], [f"message {n}" for n in range(125)])
        self.assertEqual(len({m["id"] for m in messages}), 125)

    def test_partial_row_survives_until_finished(self):
        self.rows += [self.message(1)]; self.write()
        tail = json.dumps(self.message(2))
        with self.path.open("a") as h: h.write(tail[:20])
        self.catalog.ingest(self.source)
        self.assertTrue(self.catalog.page("codex", self.sid)["partial"])
        with self.path.open("a") as h: h.write(tail[20:] + "\n")
        self.catalog.ingest(self.source)
        page = self.catalog.page("codex", self.sid)
        self.assertFalse(page["partial"]); self.assertEqual(len(page["messages"]), 2)

    def test_short_transcript_rewrite_does_not_keep_old_content(self):
        self.rows += [self.message("old")]; self.write(); self.catalog.ingest(self.source)
        self.rows[-1] = self.message("a replacement longer than the old record"); self.write()
        self.catalog.ingest(self.source)
        self.assertEqual([m["text"] for m in self.catalog.page("codex", self.sid)["messages"]], ["message a replacement longer than the old record"])

    def test_wrong_identity_never_indexes_another_conversation(self):
        self.rows[0]["payload"]["id"] = str(uuid.uuid4()); self.rows.append(self.message("private")); self.write()
        self.assertEqual(self.catalog.ingest(self.source), 0)
        self.assertIsNone(self.catalog.session("codex", self.sid))

    def test_hidden_tombstone_and_read_marker_survive_resync(self):
        self.rows.append(self.message(1)); self.write(); self.catalog.ingest(self.source)
        page = self.catalog.page("codex", self.sid)
        self.catalog.read("phone", "codex", self.sid, page["messages"][-1]["sequence"])
        self.catalog.read("phone", "codex", self.sid, 0)
        chats, _ = self.catalog.list(device="phone")
        self.assertEqual(chats[0]["read_sequence"], chats[0]["latest_sequence"])
        self.catalog.visibility("phone", "codex", self.sid, True)
        self.catalog.ingest(self.source)
        self.assertEqual(self.catalog.list(device="phone")[0], [])
        self.assertEqual(len(self.catalog.list(device="ipad")[0]), 1)
        self.catalog.visibility("phone", "codex", self.sid, False)
        self.assertEqual(len(self.catalog.list(device="phone")[0]), 1)

    def test_cursor_and_literal_search(self):
        for n in range(3):
            sid = str(uuid.uuid4()); path = self.root / f"{sid}.jsonl"
            path.write_text(json.dumps({"type": "session_meta", "payload": {"id": sid}}) + "\n")
            self.catalog.ingest(Source("codex", sid, path, "/projects/100%", f"chat {n}"))
        one, cursor = self.catalog.list(query="100% chat", limit=2)
        two, _ = self.catalog.list(query="100% chat", before=cursor, limit=2)
        self.assertEqual(len(one + two), 3); self.assertEqual(len({r["id"] for r in one + two}), 3)
        self.assertEqual(self.catalog.list(query="missing_")[0], [])

    def test_claude_usage_deduplicates_streamed_requests_and_hides_thinking(self):
        self.path.write_text("".join(json.dumps({"type": "assistant", "sessionId": self.sid,
            "message": {"id": "request-1", "model": "test-model", "usage": {"output_tokens": n},
                        "content": [{"type": "thinking", "thinking": "hidden"}, {"type": "text", "text": "visible"}]}}) + "\n" for n in (10, 20)))
        self.catalog.ingest(Source("claude", self.sid, self.path))
        usage = self.catalog.telemetry("claude", self.sid)
        self.assertEqual(len(usage), 1); self.assertEqual(usage[0]["usage"]["output_tokens"], 20)
        self.assertTrue(all(m["text"] == "visible" for m in self.catalog.page("claude", self.sid)["messages"]))

    def test_claude_discovery_skips_subagents_and_symlinks(self):
        project = self.root / ".claude/projects/example"; project.mkdir(parents=True)
        main = project / (self.sid + ".jsonl")
        main.write_text(json.dumps({"type": "user", "sessionId": self.sid, "cwd": "/example", "message": {"role": "user", "content": "Build an app"}}) + "\n")
        child = project / "subagents"; child.mkdir()
        (child / (str(uuid.uuid4()) + ".jsonl")).write_text(main.read_text())
        found = discover(self.root)
        self.assertEqual(len(found), 1); self.assertEqual(found[0].title, "Build an app")

    def test_history_search_is_scoped_and_rewrite_updates_fts(self):
        self.rows.append(self.message("needle")); self.write(); self.catalog.ingest(self.source)
        self.assertEqual(len(self.catalog.search_messages("codex", self.sid, "needle")), 1)
        self.assertEqual(self.catalog.search_messages("claude", self.sid, "needle"), [])
        self.rows[-1] = self.message("replacement"); self.write(); self.catalog.ingest(self.source)
        self.assertEqual(self.catalog.search_messages("codex", self.sid, "needle"), [])
        self.assertEqual(len(self.catalog.search_messages("codex", self.sid, "replacement")), 1)


class MalformedDiscoveryTests(unittest.TestCase):
    def test_non_object_registry_and_transcript_records_do_not_break_discovery(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);registries=root/'.claude/sessions';registries.mkdir(parents=True);(registries/'1.json').write_text('[]')
            project=root/'.claude/projects/p';project.mkdir(parents=True);sid=str(uuid.uuid4())
            (project/(sid+'.jsonl')).write_text('[]\n'+json.dumps({'type':'user','sessionId':sid,'cwd':'/project','message':{'role':'user','content':'Valid conversation'}})+'\n')
            found=discover(root);self.assertEqual(len(found),1);self.assertEqual(found[0].cwd,'/project')

class BoundedHistoryTests(unittest.TestCase):
    def test_large_messages_page_by_bytes_without_losing_history(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);sid=str(uuid.uuid4());path=root/'chat.jsonl'
            rows=[{'type':'session_meta','payload':{'id':sid}}]
            rows.extend({'type':'response_item','payload':{'type':'message','role':'assistant','content':[{'type':'output_text','text':str(n)+'x'*200000}]}} for n in range(12))
            path.write_text(''.join(json.dumps(row)+'\n' for row in rows));catalog=Catalog(root/'index.sqlite','mac');catalog.ingest(Source('codex',sid,path))
            all_messages=[];before=None
            while True:
                page=catalog.page('codex',sid,before,50);all_messages=page['messages']+all_messages;before=page['nextBefore']
                self.assertLessEqual(len(page['messages']),2)
                if before is None:break
            self.assertEqual(len(all_messages),12);self.assertEqual(len({m['id'] for m in all_messages}),12)
