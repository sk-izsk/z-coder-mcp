"""Observe native question calls without pretending text replies resolve them."""
import json


def extract_questions(provider, rows, session_id):
    requests = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        if provider == "codex":
            payload = row.get("payload", {})
            if row.get("type") != "response_item" or not isinstance(payload, dict):
                continue
            if payload.get("type") != "function_call" or payload.get("name", "").split(".")[-1] not in (
                "request_user_input", "request_user_input_async"):
                continue
            try:
                arguments = json.loads(payload.get("arguments", "{}"))
            except (ValueError, TypeError):
                continue
            call_id = payload.get("call_id")
            questions = arguments.get("questions", []) if isinstance(arguments, dict) else []
            if not isinstance(call_id, str) or not isinstance(questions, list):
                continue
            normalized = []
            for question in questions:
                if not isinstance(question, dict):
                    continue
                options = question.get("options", [])
                normalized.append({"text": str(question.get("title") or question.get("question") or "Question"),
                                   "options": [option if isinstance(option, str) else option.get("label", "")
                                               for option in options if isinstance(option, (dict, str))]})
            requests[call_id] = {"id": call_id, "questions": normalized, "state": "resolution_unknown",
                                 "canResolve": False, "replyAsChat": True}
            # An accepted async request means the form was created, not answered.
        else:
            if row.get("sessionId") != session_id or row.get("type") not in ("assistant", "user"):
                continue
            parts = row.get("message", {}).get("content", [])
            if not isinstance(parts, list):
                continue
            for part in parts:
                if not isinstance(part, dict):
                    continue
                if part.get("type") == "tool_use" and part.get("name") == "AskUserQuestion":
                    call_id = part.get("id")
                    arguments = part.get("input", {})
                    if not isinstance(call_id, str) or not isinstance(arguments, dict):
                        continue
                    questions = arguments.get("questions", [])
                    if not isinstance(questions, list):
                        continue
                    normalized = [{"text": str(question.get("question", "Question")),
                                   "options": [option.get("label", "") for option in question.get("options", [])
                                               if isinstance(option, dict)]}
                                  for question in questions if isinstance(question, dict)]
                    requests[call_id] = {"id": call_id, "questions": normalized, "state": "pending",
                                         "canResolve": False, "replyAsChat": False}
                elif part.get("type") == "tool_result" and part.get("tool_use_id") in requests:
                    requests[part["tool_use_id"]]["state"] = "completed"
    return [value for value in requests.values() if value["questions"] and value["state"] != "completed"][-5:]
