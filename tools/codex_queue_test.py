"""Prepare or run one queue-delivery experiment against a disposable chat.

Default mode prints the experiment. --execute submits one harmless test prompt
through the official CLI. It never requests thread resume. A durable attempt
file prevents blind retry when the CLI's outcome is uncertain.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import uuid


def prepare(thread: str, binary: str, marker: str) -> dict:
    thread = str(uuid.UUID(thread))
    if not re.fullmatch(r"Z_CODER_TEST_[a-f0-9]{16}", marker):
        raise ValueError("invalid experiment marker")
    if not binary:
        raise ValueError("Codex executable is required")
    prompt = f"Reply exactly {marker}. Do not run tools, change files, or perform any other work."
    return {"threadId": thread, "marker": marker,
            "command": [binary, "queue", "--thread", thread, "--message", prompt]}


def execute(experiment: dict, attempt_file: Path, run=subprocess.run) -> dict:
    # Exclusive creation happens before dispatch. A process crash leaves a
    # dispatching record that must be reconciled, not automatically retried.
    attempt_file.parent.mkdir(parents=True, exist_ok=True)
    report = {"threadId": experiment["threadId"], "marker": experiment["marker"],
              "status": "dispatching", "deliveryConfirmed": False}
    try:
        fd = os.open(attempt_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return {"status": "attempt_already_exists", "deliveryConfirmed": False,
                "nextAction": "Reconcile the saved attempt with the desktop chat before another submission."}
    with os.fdopen(fd, "w") as handle:
        json.dump(report, handle)
        handle.flush()
        os.fsync(handle.fileno())
    try:
        result = run(experiment["command"], capture_output=True, text=True,
                     errors="replace", timeout=20, check=False)
    except (subprocess.TimeoutExpired, OSError):
        report["status"] = "unknown"
    else:
        # CLI success proves enqueueing at most; observe the marker in the
        # original desktop conversation separately to establish delivery.
        receipt = re.fullmatch(r"Queued message ([A-Za-z0-9_-]+) for thread ([a-f0-9-]+)\.",
                               result.stdout.strip())
        if result.returncode == 0 and receipt and receipt[2] == experiment["threadId"]:
            report.update(status="queued", queuedSubmissionId=receipt[1])
        else:
            report.update(status="unknown", exitCode=result.returncode)
    # Replace atomically; if interrupted, the initial record still blocks retry.
    temporary = attempt_file.with_name(attempt_file.name + ".tmp")
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as handle:
        json.dump(report, handle, indent=2)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(attempt_file)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--thread", required=True, help="UUID of an explicitly selected disposable desktop chat")
    parser.add_argument("--binary", default="codex", help="Prefer the runtime bundled with the desktop host")
    parser.add_argument("--execute", action="store_true", help="Submit the prepared experiment once")
    parser.add_argument("--attempt-file", type=Path, help="Local receipt file; default reports/queue-THREAD.json")
    args = parser.parse_args()
    try:
        experiment = prepare(args.thread, args.binary, "Z_CODER_TEST_" + uuid.uuid4().hex[:16])
    except ValueError as error:
        parser.error(str(error))
    if not args.execute:
        print(json.dumps({"status": "preview", **experiment}, indent=2))
        return 0
    attempt_file = args.attempt_file or Path("reports") / f"queue-{experiment['threadId']}.json"
    report = execute(experiment, attempt_file)
    print(json.dumps(report, indent=2))
    return 0 if report["status"] == "queued" else 2


if __name__ == "__main__":
    raise SystemExit(main())
