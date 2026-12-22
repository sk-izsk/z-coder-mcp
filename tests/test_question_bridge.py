import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from companion.question_bridge import QuestionBridge, validate_answers
from companion.claude_hooks import question as run

QUESTIONS = [{"question": "Theme?", "options": [{"label": "Light"}, {"label": "Dark"}], "multiSelect": False}]


class QuestionBridgeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.bridge = QuestionBridge(self.temp.name)

    def test_choice_becomes_native_tool_input(self):
        request = self.bridge.create("s1", {"questions": QUESTIONS}, "tool1")
        self.bridge.answer("s1", request["id"], {"Theme?": ["Dark"]})
        result = self.bridge.response(request)["hookSpecificOutput"]
        self.assertEqual(result["updatedInput"]["answers"], {"Theme?": "Dark"})
        self.assertEqual(result["updatedInput"]["questions"], QUESTIONS)
        self.assertNotIn("updatedPermissions", result)

    def test_cannot_answer_another_session(self):
        request = self.bridge.create("s1", {"questions": QUESTIONS})
        with self.assertRaises(ValueError):
            self.bridge.answer("s2", request["id"], {"Theme?": ["Dark"]})

    def test_cannot_submit_twice(self):
        request = self.bridge.create("s1", {"questions": QUESTIONS})
        self.bridge.answer("s1", request["id"], {"Theme?": ["Dark"]})
        with self.assertRaises(FileExistsError):
            self.bridge.answer("s1", request["id"], {"Theme?": ["Light"]})

    def test_expired_question_rejected(self):
        request = self.bridge.create("s1", {"questions": QUESTIONS}, timeout=-1)
        with self.assertRaises(ValueError):
            self.bridge.answer("s1", request["id"], {"Theme?": ["Dark"]})
        self.assertEqual(self.bridge.pending("s1"), [])

    def test_all_questions_must_be_answered(self):
        with self.assertRaises(ValueError):
            validate_answers(QUESTIONS, {})

    def test_only_listed_options_and_cardinality_allowed(self):
        for selected in [["Other"], ["Dark", "Light"], [], ["Dark", "Dark"]]:
            with self.assertRaises(ValueError):
                validate_answers(QUESTIONS, {"Theme?": selected})

    def test_multiselect_supported(self):
        questions = [{**QUESTIONS[0], "multiSelect": True}]
        self.assertEqual(validate_answers(questions, {"Theme?": ["Light", "Dark"]}), {"Theme?": "Light, Dark"})

    def test_hook_ignores_permissions_and_other_tools(self):
        self.assertEqual(run({"hook_event_name": "PreToolUse", "tool_name": "Bash"}, self.temp.name), {})
        self.assertEqual(run({"hook_event_name": "PermissionRequest", "tool_name": "AskUserQuestion"}, self.temp.name), {})

    def test_hook_ignores_unenrolled_session(self):
        Path(self.temp.name, "config.json").write_text(json.dumps({"sessions": []}))
        self.assertEqual(run({"hook_event_name": "PreToolUse", "tool_name": "AskUserQuestion", "session_id": "s2"}, self.temp.name), {})

    def test_answer_digest_must_match_request(self):
        request = self.bridge.create("s1", {"questions": QUESTIONS})
        self.bridge.answer("s1", request["id"], {"Theme?": ["Dark"]})
        path = self.bridge.path(request["id"]).with_suffix(".answer")
        data = json.loads(path.read_text());data["digest"] = "wrong";path.write_text(json.dumps(data))
        self.assertIsNone(self.bridge.response(request))

    def test_waiting_hook_returns_only_after_ui_selection(self):
        Path(self.temp.name, "config.json").write_text(json.dumps({"sessions": [
            {"provider": "claude", "id": "s1", "workspace": "/test"}]}))
        results = []
        payload = {"hook_event_name": "PreToolUse", "tool_name": "AskUserQuestion",
                   "session_id": "s1", "cwd": "/test", "tool_input": {"questions": QUESTIONS}}
        thread = threading.Thread(target=lambda: results.append(run(payload, self.temp.name)), daemon=True)
        thread.start()
        deadline = time.monotonic() + 2
        pending = []
        while time.monotonic() < deadline:
            pending = self.bridge.pending("s1")
            if pending:
                break
            time.sleep(.01)
        self.assertTrue(pending)
        self.assertEqual(results, [])
        self.bridge.answer("s1", pending[0]["id"], {"Theme?": ["Light"]})
        thread.join(timeout=2)
        self.assertFalse(thread.is_alive())
        self.assertEqual(results[0]["hookSpecificOutput"]["updatedInput"]["answers"], {"Theme?": "Light"})
