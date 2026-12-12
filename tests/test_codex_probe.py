from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from tools.codex_probe import probe_proxy, probe_socket


class ProbeTests(unittest.TestCase):
    def child(self, body, timeout=2):
        return probe_proxy([sys.executable, "-c", body], timeout)

    def test_handshake_sends_only_initialize_and_initialized(self):
        body = '''
import json,sys,time
request=json.loads(sys.stdin.readline())
assert request['method']=='initialize'
assert request['id']==1
print(json.dumps({'id':1,'result':{'userAgent':'test'}}),flush=True)
assert json.loads(sys.stdin.readline())['method']=='initialized'
time.sleep(1)
'''
        report = self.child(body)
        self.assertEqual(report["status"], "initialized")
        self.assertFalse(report["attachmentProven"])
        self.assertFalse(report["sessionControlProven"])

    def test_fragmented_response_and_unrelated_notification(self):
        body = '''
import sys,time
sys.stdin.readline()
sys.stdout.write('{"method":"notice","params":{"private":"not logged"}}\\n{"id":1,')
sys.stdout.flush()
time.sleep(.02)
sys.stdout.write('"result":{"userAgent":"test"}}\\n')
sys.stdout.flush()
time.sleep(1)
'''
        report = self.child(body)
        self.assertEqual(report["status"], "initialized")
        self.assertNotIn("private", str(report))

    def test_protocol_error_message_is_not_exposed(self):
        report = self.child('import sys,time;sys.stdin.readline();print(\'{"id":1,"error":{"code":-1,"message":"secret"}}\',flush=True);time.sleep(1)')
        self.assertEqual(report["status"], "protocol_error")
        self.assertEqual(report["errorCode"], -1)
        self.assertNotIn("secret", str(report))

    def test_invalid_json(self):
        report = self.child('import sys,time;sys.stdin.readline();print("not json",flush=True);time.sleep(1)')
        self.assertEqual(report["status"], "invalid_json")

    def test_response_without_expected_schema_is_rejected(self):
        report = self.child('import sys,time;sys.stdin.readline();print(\'{"id":1,"result":{}}\',flush=True);time.sleep(1)')
        self.assertEqual(report["status"], "unexpected_response")

    def test_unbounded_output_stopped(self):
        report = self.child('import sys,time;sys.stdin.readline();print("x"*70000,flush=True);time.sleep(1)')
        self.assertEqual(report["status"], "response_too_large")

    def test_hanging_proxy_times_out(self):
        report = self.child('import time;time.sleep(5)', timeout=.1)
        self.assertEqual(report["status"], "timeout")

    def test_missing_executable(self):
        self.assertEqual(probe_proxy(["/nonexistent/z-coder-proxy"])["status"], "proxy_unavailable")

    def test_missing_socket_does_not_start_a_process(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch("tools.codex_probe.subprocess.Popen") as popen:
                report = probe_socket(Path(directory) / "absent.sock")
                self.assertEqual(report["status"], "absent")
                popen.assert_not_called()

    def test_regular_file_does_not_start_a_process(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "regular.sock"
            path.touch()
            with patch("tools.codex_probe.subprocess.Popen") as popen:
                self.assertEqual(probe_socket(path)["status"], "not_a_socket")
                popen.assert_not_called()

    def test_only_proxy_command_is_constructed(self):
        with patch("tools.codex_probe.socket_state", return_value="socket_present_unverified"):
            with patch("tools.codex_probe.probe_proxy", return_value={}) as probe:
                probe_socket(Path("/tmp/selected.sock"), "/tmp/matching-codex")
                probe.assert_called_once_with(["/tmp/matching-codex", "app-server", "proxy", "--sock", "/tmp/selected.sock"], 5)


if __name__ == "__main__":
    unittest.main()
