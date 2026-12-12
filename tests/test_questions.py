import json
import unittest
from prototype.questions import extract_questions


class QuestionTests(unittest.TestCase):
    def codex(self):
        return {"type": "response_item", "payload": {"type": "function_call", "name": "request_user_input_async",
                "call_id": "question1", "arguments": json.dumps({"questions": [{"title": "Theme?", "options": ["Light", "Dark"]}]})}}

    def claude(self):
        return {"type": "assistant", "sessionId": "session1", "message": {"content": [{"type": "tool_use", "id": "question1", "name": "AskUserQuestion", "input": {"questions": [{"question": "Theme?", "options": [{"label": "Light"}, {"label": "Dark"}]}]}}]}}

    def test_codex_async_acceptance_is_not_resolution(self):
        accepted = {"type": "response_item", "payload": {"type": "function_call_output", "call_id": "question1", "output": '{"accepted":true}'}}
        result = extract_questions("codex", [self.codex(), accepted], "session1")
        self.assertEqual(result[0]["state"], "resolution_unknown")
        self.assertFalse(result[0]["canResolve"])

    def test_ordinary_chat_does_not_fake_native_resolution(self):
        message = {"type": "response_item", "payload": {"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": "I selected Dark"}]}}
        result = extract_questions("codex", [self.codex(), message], "session1")
        self.assertEqual(result[0]["state"], "resolution_unknown")

    def test_claude_pending_question_and_labels(self):
        result = extract_questions("claude", [self.claude()], "session1")
        self.assertEqual(result[0]["questions"][0]["options"], ["Light", "Dark"])
        self.assertEqual(result[0]["state"], "pending")
        self.assertFalse(result[0]["replyAsChat"])

    def test_actual_tool_result_completes_claude_question(self):
        response = {"type": "user", "sessionId": "session1", "message": {"content": [{"type": "tool_result", "tool_use_id": "question1", "content": "Dark"}]}}
        self.assertEqual(extract_questions("claude", [self.claude(), response], "session1"), [])

    def test_other_claude_session_is_ignored(self):
        self.assertEqual(extract_questions("claude", [self.claude()], "different"), [])

    def test_malformed_arguments_are_ignored(self):
        call = self.codex()
        call["payload"]["arguments"] = "not JSON"
        self.assertEqual(extract_questions("codex", [call], "session1"), [])
