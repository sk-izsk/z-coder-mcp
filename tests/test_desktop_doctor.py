import tempfile
from pathlib import Path
import plistlib
import unittest

from tools.desktop_doctor import (
    CommandResult, app_metadata, collect, listener_result, parse_processes,
    parse_socket_names, parse_tcp_listeners, sanitize, socket_state,
)


class DoctorTests(unittest.TestCase):
    def test_paths_with_spaces_and_nested_app_use_outer_host(self):
        result = parse_processes("12 /Applications/Paid/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex\n")
        self.assertEqual(result[0]["appPath"], "/Applications/Paid/ChatGPT.app")
        self.assertEqual(result[0]["kind"], "agent_runtime")

    def test_helpers_and_unrelated_programs_are_excluded(self):
        output = "1 /Applications/Claude.app/Contents/MacOS/Claude\n2 /Applications/Claude.app/Contents/Helpers/disclaimer\n3 /tmp/node\n4 /tmp/Claude Helper\n"
        self.assertEqual([p["pid"] for p in parse_processes(output)], [1])

    def test_malformed_process_rows_ignored(self):
        self.assertEqual(parse_processes("PID COMMAND\n123\nabc /bin/claude\n"), [])

    def test_unix_paths_exclude_anonymous_peers_and_deduplicate(self):
        self.assertEqual(parse_socket_names("p12\nf0\nn->0x123\nn/tmp/a.sock\nn/tmp/a.sock\n"), ["/tmp/a.sock"])

    def test_tcp_listeners_keep_loopback_address(self):
        self.assertEqual(parse_tcp_listeners("p12\nf0\nn127.0.0.1:12345\n"), ["127.0.0.1:12345"])

    def test_no_lsof_match_does_not_claim_absence(self):
        result = listener_result(CommandResult("failed", code=1), parse_socket_names)
        self.assertEqual(result["status"], "none_reported_or_inaccessible")

    def test_inspection_failure_is_not_empty_success(self):
        report = collect(lambda _: CommandResult("permission_denied"), Path("/nonexistent"), "darwin")
        self.assertEqual(report["processInspection"], "permission_denied")
        self.assertFalse(report["attachmentProven"])

    def test_unsupported_platform_does_not_execute_commands(self):
        def forbidden(_):
            self.fail("should not invoke host tools")
        self.assertEqual(collect(forbidden, platform="linux")["processInspection"], "unsupported_platform")

    def test_endpoint_is_never_promoted_to_control_support(self):
        commands = []
        def fake(argv):
            commands.append(argv)
            if argv[0] == "/bin/ps":
                return CommandResult("ok", "12 /tmp/claude\n")
            return CommandResult("ok", "p12\nn/tmp/control.sock\n")
        report = collect(fake, Path("/nonexistent"), "darwin")
        self.assertEqual(report["processes"][0]["controlProtocol"], "unverified")
        self.assertFalse(report["attachmentProven"])
        self.assertTrue(all("args=" not in part for cmd in commands for part in cmd))

    def test_nested_identity_redaction(self):
        report = sanitize({"a": ["/Users/alice/Library/a", "/Volumes/Secret Disk/Apps"]}, "/Users/alice")
        self.assertEqual(report, {"a": ["~/Library/a", "/Volumes/<redacted>/Apps"]})

    def test_non_home_user_redacted(self):
        self.assertEqual(sanitize("/Users/bob/a", "/Users/alice"), "/Users/<redacted>/a")

    def test_app_version_read_without_executing_app(self):
        with tempfile.TemporaryDirectory() as d:
            info = Path(d) / "App.app/Contents/Info.plist"
            info.parent.mkdir(parents=True)
            info.write_bytes(plistlib.dumps({"CFBundleShortVersionString": "1.2.3"}))
            self.assertEqual(app_metadata(str(info.parent.parent))["version"], "1.2.3")

    def test_regular_file_is_not_a_control_socket(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "fake.sock"
            path.touch()
            self.assertEqual(socket_state(path), "not_a_socket")
            self.assertEqual(socket_state(Path(d) / "absent"), "absent")


if __name__ == "__main__":
    unittest.main()
