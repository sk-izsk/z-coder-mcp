"""Installed only for AskUserQuestion and explicitly enrolled Claude sessions."""
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from prototype.question_bridge import QuestionBridge
from companion.claude_hooks import allowed
from companion.paths import state_directory


def run(payload, directory):
    if payload.get("hook_event_name") != "PreToolUse" or payload.get("tool_name") != "AskUserQuestion":
        return {}
    # Local diagnostics contain routing metadata only, never prompts or secrets.
    Path(directory, "hook-seen.json").write_text(json.dumps({
        key: payload.get(key) for key in ("session_id", "cwd", "hook_event_name", "tool_name")}))
    config = json.loads((Path(directory) / "config.json").read_text())
    selected = next((s for s in config["sessions"] if s["provider"] == "claude"
                     and s["id"] == payload.get("session_id") and s["workspace"] == payload.get("cwd")), None)
    if not selected:
        if not allowed(payload,directory):return {}
        selected={"id":payload["session_id"]}
    bridge = QuestionBridge(directory)
    request = bridge.create(selected["id"], payload["tool_input"], payload.get("tool_use_id"))
    while time.time() < request["expiresAt"]:
        response = bridge.response(request)
        if response:
            bridge.finish(request, "answer_submitted")
            return response
        time.sleep(0.25)
    bridge.finish(request, "expired")
    return {}  # Fall back to the desktop question; never invent an answer.


if __name__ == "__main__":
    try:
        payload = json.loads(sys.stdin.buffer.read(65537))
        result = run(payload, state_directory())
    except Exception:
        result = {}
    print(json.dumps(result))
