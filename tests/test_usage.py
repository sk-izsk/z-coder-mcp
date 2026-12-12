from datetime import datetime, timezone
import unittest

from companion.usage import normalize_sessionwatcher


class UsageTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 12, 12, tzinfo=timezone.utc)

    def normalize(self, windows=None, **fields):
        return normalize_sessionwatcher({
            "updatedAt": "2026-12-12T11:59:00Z",
            "accounts": [{"id": "claude", "provider": "claude", "windows": windows or []}],
            **fields,
        }, "computer-a", now=self.now)

    def test_reported_zero_is_distinct_from_missing(self):
        result = self.normalize([{"id": "session", "usedPercent": 0}, {"id": "weekly"}])
        self.assertEqual(result["accounts"][0]["windows"][0]["usedPercent"], 0)
        self.assertIsNone(result["accounts"][0]["windows"][1]["usedPercent"])
        self.assertFalse(result["stale"])
        self.assertEqual(result["ageSeconds"], 60)

    def test_empty_windows_are_unavailable_not_unlimited(self):
        self.assertEqual(self.normalize()["accounts"][0]["availability"], "unavailable")

    def test_staleness_survives_source_flag_and_missing_timestamp(self):
        for fields in ({"stale": True}, {"updatedAt": None}, {"updatedAt": "bad"},
                       {"updatedAt": "2026-12-12T10:00:00Z"}):
            self.assertTrue(self.normalize(**fields)["stale"])

    def test_account_identity_is_scoped_and_api_billing_excluded(self):
        snapshot = {"accounts": [{"id": "same", "provider": "codex", "windows": []},
                                 {"id": "api", "provider": "openai", "windows": []}]}
        a = normalize_sessionwatcher(snapshot, "a", now=self.now)
        b = normalize_sessionwatcher(snapshot, "b", now=self.now)
        self.assertEqual(len(a["accounts"]), 1)
        self.assertNotEqual(a["accounts"][0]["accountKey"], b["accounts"][0]["accountKey"])

    def test_invalid_percentages_do_not_become_zero(self):
        for value in (True, -1, 101, float("nan"), "20"):
            result = self.normalize([{"id": "session", "usedPercent": value}])
            self.assertIsNone(result["accounts"][0]["windows"][0]["usedPercent"])
        result = self.normalize([{"id": "session", "usedPercent": 80, "remainingPercent": 80}])
        self.assertIsNone(result["accounts"][0]["windows"][0]["usedPercent"])

    def test_future_clock_and_malformed_lists_do_not_look_fresh(self):
        self.assertTrue(self.normalize(updatedAt="2026-12-12T13:00:00Z")["stale"])
        self.assertEqual(self.normalize(accounts=None)["accounts"], [])
        result = self.normalize(accounts=[{"provider": "claude", "id": "a", "windows": None}])
        self.assertEqual(result["accounts"][0]["availability"], "unavailable")


if __name__ == "__main__":
    unittest.main()
