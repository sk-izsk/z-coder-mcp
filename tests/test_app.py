import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import uuid

from companion.app import App, Problem, load_config, read_messages


class PrototypeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.path = self.root / "transcript.jsonl"
        self.sid = str(uuid.uuid4())
        self.session = {"provider": "codex", "id": self.sid, "title": "Test",
                        "workspace": "/test", "transcript": str(self.path), "binary": "/unused"}

    def write(self, rows):
        self.path.write_text("".join(json.dumps(row) + "\n" for row in rows))

    def codex(self, role, content):
        return {"type": "response_item", "payload": {"type": "message", "role": role,
                "content": [{"type": "output_text" if role == "assistant" else "input_text", "text": content}]}}

    def header(self):
        return {"type": "session_meta", "payload": {"id": self.sid}}

    def app(self):
        config = load_config(self.root)
        config["sessions"] = [self.session]
        return App(config, self.root)

    def test_only_public_messages_are_returned(self):
        self.write([self.header(), {"type": "response_item", "payload": {"type": "reasoning", "content": "hidden"}},
                    self.codex("user", "# AGENTS.md instructions for /test\n<environment_context></environment_context>"),
                    self.codex("user", "hello"), self.codex("assistant", "reply")])
        result = read_messages(self.session)
        self.assertEqual([m["text"] for m in result["messages"]], ["hello", "reply"])

    def test_incomplete_record_is_deferred(self):
        self.write([self.header(), self.codex("assistant", "complete")])
        with self.path.open("a") as handle:
            handle.write('{"type":')
        result = read_messages(self.session)
        self.assertTrue(result["partial"])
        self.assertEqual(len(result["messages"]), 1)

    def test_wrong_identity_is_rejected(self):
        self.write([{"type": "session_meta", "payload": {"id": "different"}}, self.codex("assistant", "private")])
        with self.assertRaises(Problem) as error:
            read_messages(self.session)
        self.assertEqual(error.exception.status, 409)

    def test_claude_filters_thinking_and_other_sessions(self):
        self.session["provider"] = "claude"
        self.write([{"type": "assistant", "sessionId": self.sid, "message": {"content": [
            {"type": "thinking", "thinking": "private"}, {"type": "text", "text": "visible"}]}},
            {"type": "assistant", "sessionId": "other", "message": {"content": "wrong"}}])
        self.assertEqual([m["text"] for m in read_messages(self.session)["messages"]], ["visible"])

    def test_same_command_id_dispatches_once(self):
        self.write([self.header()])
        app = self.app()
        key = "codex:" + self.sid
        body = {"commandId": str(uuid.uuid4()), "text": "hello"}
        with patch("companion.app.execute", return_value={"status": "queued"}) as execute:
            first = app.send(key, body)
            self.assertEqual(app.send(key, body), first)
            execute.assert_called_once()

    def test_claude_peer_messages_visible_without_internal_instructions(self):
        self.session["provider"] = "claude"
        self.write([{"type": "user", "sessionId": self.sid, "isMeta": True,
                     "message": {"role": "user", "content": "Another Claude session sent a message:\nhello\n\nThis came from another Claude session — internal instructions"}},
                    {"type": "user", "sessionId": self.sid, "message": {"role": "user", "content": [
                        {"type": "text", "text": "<system-reminder>Internal</system-reminder>"},
                        {"type": "text", "text": "READY request"}]}}])
        self.assertEqual([m["text"] for m in read_messages(self.session)["messages"]], ["hello", "READY request"])

    def test_pending_claude_question_blocks_ordinary_message_dispatch(self):
        self.session["provider"] = "claude"
        self.write([{"type": "assistant", "sessionId": self.sid, "message": {"content": [
            {"type": "tool_use", "id": "q1", "name": "AskUserQuestion", "input": {"questions": [
                {"question": "Theme?", "options": [{"label": "Dark"}]}]}}]}}])
        app = self.app()
        with patch("companion.app.claude_send") as send:
            result = app.send("claude:" + self.sid, {"commandId": str(uuid.uuid4()), "text": "Dark"})
            self.assertEqual(result["status"], "rejected")
            send.assert_not_called()

    def test_command_id_cannot_be_reused_for_another_message(self):
        self.write([self.header()])
        app = self.app()
        key = "codex:" + self.sid
        body = {"commandId": str(uuid.uuid4()), "text": "hello"}
        with patch("companion.app.execute", return_value={"status": "queued"}):
            app.send(key, body)
            with self.assertRaises(Problem):
                app.send(key, {**body, "text": "different"})

    def test_uncertain_outcome_is_not_retried(self):
        self.write([self.header()])
        app = self.app()
        body = {"commandId": str(uuid.uuid4()), "text": "hello"}
        with patch("companion.app.execute", side_effect=OSError()) as execute:
            self.assertEqual(app.send("codex:" + self.sid, body)["status"], "unknown")
            self.assertEqual(app.send("codex:" + self.sid, body)["status"], "unknown")
            execute.assert_called_once()

    def test_unenrolled_session_is_rejected(self):
        with self.assertRaises(Problem) as error:
            self.app().session("codex:unrelated")
        self.assertEqual(error.exception.status, 404)

    def test_machine_identity_survives_restart_and_secrets_are_not_in_list(self):
        first = load_config(self.root)
        second = load_config(self.root)
        self.assertEqual(first["computer"], second["computer"])
        listed = self.app().list_sessions()
        self.assertNotIn(first["token"], json.dumps(listed))
        self.assertFalse(listed["sessions"][0]["capabilities"]["answerApproval"])


if __name__ == "__main__":
    unittest.main()
