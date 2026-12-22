"""Local answer mailbox for an opt-in AskUserQuestion PreToolUse hook."""
import hashlib
import json
import os
from pathlib import Path
import time
import uuid


def validate_questions(value):
    if not isinstance(value, list) or not 1 <= len(value) <= 4:
        raise ValueError("Expected one to four questions.")
    seen = set()
    for question in value:
        if not isinstance(question, dict) or not isinstance(question.get("question"), str):
            raise ValueError("Invalid question.")
        text = question["question"]
        if not text or len(text) > 4000 or text in seen:
            raise ValueError("Question text must be unique and nonempty.")
        seen.add(text)
        options = question.get("options")
        if not isinstance(options, list) or not 1 <= len(options) <= 20:
            raise ValueError("Invalid options.")
        labels = [option.get("label") for option in options if isinstance(option, dict)]
        if len(labels) != len(options) or any(not isinstance(label, str) or not label for label in labels):
            raise ValueError("Invalid option label.")
        if len(set(labels)) != len(labels):
            raise ValueError("Duplicate options.")
    return value


def validate_answers(questions, answers):
    if not isinstance(answers, dict) or set(answers) != {q["question"] for q in questions}:
        raise ValueError("Answer every question.")
    result = {}
    for question in questions:
        selected = answers[question["question"]]
        if not isinstance(selected, list) or not selected or any(not isinstance(x, str) for x in selected):
            raise ValueError("Choose an option for every question.")
        allowed = {option["label"] for option in question["options"]}
        if len(set(selected)) != len(selected) or any(label not in allowed for label in selected):
            raise ValueError("Choose one of the displayed options.")
        if not question.get("multiSelect", False) and len(selected) != 1:
            raise ValueError("Choose exactly one option.")
        result[question["question"]] = ", ".join(selected)
    return result


def save(path, value):
    path = Path(path)
    temporary = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as handle:
        json.dump(value, handle)
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)


class QuestionBridge:
    def __init__(self, directory):
        self.directory = Path(directory) / "questions"
        self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)

    def create(self, session_id, tool_input, tool_use_id=None, timeout=540, kind="question"):
        questions = validate_questions(tool_input.get("questions"))
        request = {"id": str(uuid.uuid4()), "sessionId": session_id, "toolUseId": tool_use_id,
                   "questions": questions, "input": tool_input, "status": "pending",
                   "pid": os.getpid(), "expiresAt": time.time() + timeout, "kind": kind}
        request["digest"] = hashlib.sha256(json.dumps(tool_input, sort_keys=True).encode()).hexdigest()
        save(self.directory / (request["id"] + ".json"), request)
        return request

    def path(self, request_id):
        return self.directory / (str(uuid.UUID(request_id)) + ".json")

    def pending(self, session_id):
        result = []
        for path in self.directory.glob("*.json"):
            try:
                item = json.loads(path.read_text())
                if item["sessionId"] != session_id or item["status"] != "pending" or item["expiresAt"] <= time.time():
                    continue
                os.kill(item["pid"], 0)
                result.append({"id": item["id"], "questions": [
                    {"text": q["question"], "multiSelect": bool(q.get("multiSelect")),
                     "options": [o["label"] for o in q["options"]],
                     "descriptions": {o["label"]: str(o.get("description", "")) for o in q["options"]}}
                    for q in item["questions"]], "kind": item.get("kind","question"), "state": "pending", "canResolve": True,
                    "replyAsChat": False, "expiresAt": item["expiresAt"]})
            except (OSError, ValueError, KeyError):
                continue
        return result

    def answer(self, session_id, request_id, answers):
        path = self.path(request_id)
        item = json.loads(path.read_text())
        if item["sessionId"] != session_id:
            raise ValueError("This question belongs to another conversation.")
        if item["status"] != "pending" or item["expiresAt"] <= time.time():
            raise ValueError("This question has already been answered or expired.")
        os.kill(item["pid"], 0)
        validated = validate_answers(item["questions"], answers)
        # An exclusive answer file makes simultaneous phone submissions single-winner.
        answer_path = path.with_suffix(".answer")
        fd = os.open(answer_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as handle:
            json.dump({"id": item["id"], "sessionId": session_id, "digest": item["digest"], "answers": validated}, handle)
            handle.flush()
            os.fsync(handle.fileno())
        return {"status": "answer_submitted", "requestId": item["id"]}

    def response(self, request):
        path = self.path(request["id"]).with_suffix(".answer")
        if not path.exists():
            return None
        try:
            answer = json.loads(path.read_text())
        except ValueError:
            return None  # Writer may still be flushing its exclusive file.
        if any(answer.get(k) != request[k] for k in ("id", "sessionId", "digest")):
            return None
        # Only a question tool's input is rewritten. No permission rules are changed.
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "allow",
                "updatedInput": {**request["input"], "questions": request["questions"], "answers": answer["answers"]}}}

    def wait(self, request, released=lambda: False):
        """Block until answered. Returns None when it expires or `released` hands it back to the desktop."""
        checked = time.time()
        while time.time() < request["expiresAt"]:
            response = self.response(request)
            if response:
                self.finish(request, "answer_submitted")
                return response
            if time.time() - checked > 3:
                checked = time.time()
                if released():
                    self.finish(request, "released")
                    return None
            time.sleep(0.25)
        self.finish(request, "expired")
        return None

    def finish(self, request, status):
        save(self.path(request["id"]), {**request, "status": status})
