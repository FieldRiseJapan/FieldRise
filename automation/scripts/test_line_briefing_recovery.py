import io
import tempfile
import unittest
from datetime import date, datetime
from email.message import Message
from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError, URLError

import monitor_line_briefing as monitor
import send_line_notification as sender


class LineBriefingRecoveryTest(unittest.TestCase):
    day = date(2026, 12, 3)
    at_delivery = monitor.parse_now("2026-12-02T22:00:00Z")

    def test_jst_date_and_delivery_window(self):
        for utc, eligible in [
            ("2026-12-02T14:59:59Z", False),
            ("2026-12-02T15:00:00Z", False),
            ("2026-12-02T21:59:59Z", False),
            ("2026-12-02T22:00:00Z", True),
            ("2026-12-03T01:27:00Z", True),
            ("2026-12-03T15:00:00Z", False),
        ]:
            with self.subTest(utc=utc):
                self.assertEqual(sender.can_send(self.day, monitor.parse_now(utc)), eligible)

    def test_transient_errors_reuse_key_with_bounded_backoff(self):
        accepted = MagicMock()
        accepted.__enter__.return_value.status = 200
        with (
            patch.object(sender, "datetime") as clock,
            patch.object(sender.time, "sleep") as sleep,
            patch.object(sender.urllib.request, "urlopen", side_effect=[
                URLError("timeout"), self.http_error(503), accepted,
            ]) as urlopen,
        ):
            clock.now.return_value = self.at_delivery
            self.assertTrue(sender.send_broadcast("test", "message", self.day, 3))
        self.assertEqual(urlopen.call_count, 3)
        keys = {call.args[0].get_header("X-line-retry-key") for call in urlopen.call_args_list}
        self.assertEqual(len(keys), 1)
        self.assertTrue(next(iter(keys)))
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [2, 4])

    def test_record_failure_replay_uses_same_key_and_requires_accept_receipt(self):
        receipts = [self.http_error(409, "accepted-id"), self.http_error(409)]
        accepted = MagicMock()
        accepted.__enter__.return_value.status = 200
        with (
            patch.object(sender, "datetime") as clock,
            patch.object(sender.urllib.request, "urlopen", side_effect=[
                accepted, *receipts,
            ]) as urlopen,
        ):
            clock.now.return_value = self.at_delivery
            self.assertTrue(sender.send_broadcast("test", "original", self.day, 1))
            self.assertTrue(sender.send_broadcast("test", "original", self.day, 1))
            self.assertFalse(sender.send_broadcast("test", "original", self.day, 1))
        keys = {call.args[0].get_header("X-line-retry-key") for call in urlopen.call_args_list}
        self.assertEqual(len(keys), 1)

    def test_monitor_defers_before_window_and_alerts_only_on_final_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            marker = Path(directory) / "marker"
            briefing = Path(directory) / "2026-12-03.md"
            early = monitor.parse_now("2026-12-02T21:59:59Z")
            final = monitor.parse_now("2026-12-02T22:15:00Z")
            self.assertEqual(monitor.check_delivery(marker, briefing, early, True)["status"], "pending")
            self.assertEqual(monitor.check_delivery(marker, briefing, final)["status"], "pending")
            self.assertEqual(monitor.check_delivery(marker, briefing, final, True)["reason"], "briefing_missing")
            briefing.write_text("report", encoding="utf-8")
            self.assertEqual(monitor.check_delivery(marker, briefing, final, True)["status"], "attention_required")
            marker.write_text(f"{self.day}\n", encoding="utf-8")
            self.assertEqual(monitor.check_delivery(marker, briefing, final, True)["status"], "pass")

    @staticmethod
    def http_error(code, accepted_id=None):
        headers = Message()
        if accepted_id:
            headers["X-Line-Accepted-Request-Id"] = accepted_id
        return HTTPError(sender.API_URL, code, "", headers, io.BytesIO())


if __name__ == "__main__":
    unittest.main()
