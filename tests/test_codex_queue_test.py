from pathlib import Path
import json
import subprocess
import tempfile
import unittest
from unittest.mock import Mock

from tools.codex_queue_test import execute, prepare

THREAD = "11111111-1111-4111-8111-111111111111"
MARKER = "Z_CODER_TEST_0123456789abcdef"


class QueueExperimentTests(unittest.TestCase):
    def test_target_must_be_uuid_not_an_ambiguous_title(self):
        with self.assertRaises(ValueError):
            prepare("Z Coder Test", "codex", MARKER)

    def test_command_has_no_resume_or_permission_changes(self):
        experiment = prepare(THREAD, "/Applications/App With Spaces/codex", MARKER)
        self.assertEqual(experiment["command"][:4], ["/Applications/App With Spaces/codex", "queue", "--thread", THREAD])
        self.assertNotIn("--resume", experiment["command"])
        self.assertEqual(len(experiment["command"]), 6)

    def test_marker_cannot_contain_arbitrary_instructions(self):
        with self.assertRaises(ValueError):
            prepare(THREAD, "codex", "run commands")

    def attempt(self, result=None, error=None):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name) / "receipt.json"
        run = Mock(return_value=result, side_effect=error)
        report = execute(prepare(THREAD, "codex", MARKER), path, run)
        return report, path, run

    def test_success_is_queued_not_delivered(self):
        report, path, run = self.attempt(subprocess.CompletedProcess([], 0, f"Queued message item-1 for thread {THREAD}.\n", ""))
        self.assertEqual(report["status"], "queued")
        self.assertFalse(report["deliveryConfirmed"])
        self.assertEqual(json.loads(path.read_text()), report)
        self.assertNotIn("shell", run.call_args.kwargs)

    def test_repeat_does_not_dispatch_again(self):
        _, path, _ = self.attempt(error=subprocess.TimeoutExpired("codex", 20))
        run = Mock()
        report = execute(prepare(THREAD, "codex", MARKER), path, run)
        self.assertEqual(report["status"], "attempt_already_exists")
        run.assert_not_called()

    def test_timeout_preserves_unknown_outcome(self):
        report, _, _ = self.attempt(error=subprocess.TimeoutExpired("codex", 20))
        self.assertEqual(report["status"], "unknown")

    def test_nonzero_exit_is_not_assumed_safe_to_repeat(self):
        report, _, _ = self.attempt(subprocess.CompletedProcess([], 1, "", "private error"))
        self.assertEqual(report["status"], "unknown")
        self.assertNotIn("private", str(report))

    def test_receipt_for_different_thread_is_rejected(self):
        report, _, _ = self.attempt(subprocess.CompletedProcess([], 0, "Queued message item-1 for thread wrong.\n", ""))
        self.assertEqual(report["status"], "unknown")

    def test_cli_success_without_receipt_is_not_delivery(self):
        report, _, _ = self.attempt(subprocess.CompletedProcess([], 0, "ok", ""))
        self.assertEqual(report["status"], "unknown")


if __name__ == "__main__":
    unittest.main()
