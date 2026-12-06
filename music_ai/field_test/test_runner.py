"""Offline-only regression tests for Cafe FIELD TEST reservation safety.

All provider adapters are mocked. These tests NEVER invoke Suno or consume credits.
The SQLite test is local to one shared host; it does NOT prove cross-host durability.
"""
import copy
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
import runner


FIXED_NOW = datetime(2026, 12, 11, 10, 0, tzinfo=ZoneInfo("Asia/Tokyo"))
HASH = "f" * 64


def verified_fixture(series):
    """Synthetic approved configuration ONLY for offline tests."""
    evidence_keys = (*runner.REQUIRED, "model", "instrumental", "change_variable")
    return {
        "schema_version": 1,
        "stream": "FIELD TEST",
        "series": series,
        "experiment": f"{series}-E01",
        "instrumental": True,
        "generations_per_week": 1,
        "expected_tracks": 2,
        "model": "v6",
        "status": "ready",
        "blockers": [],
        "change_variable": "offline test fixture only",
        "settings": {
            "style": "Test-only instrumental original jazz",
            "lyrics": "",
            "negative_style": "vocals",
            "bpm": 83,
            "duration_seconds": 60,
            "weirdness": 4,
            "style_influence": 92,
            "safe_zone": False,
            "strong": False,
        },
        "policy": {
            "no_extra_purchase": True,
            "no_max_mode": True,
            "no_publish": True,
            "no_retry_generation": True,
        },
        "evidence": {
            key: {
                "source_blob_sha": "a" * 40,
                "basis": "synthetic fixture, not real source evidence",
                "updated_on": "2026-12-06",
            } for key in evidence_keys
        },
    }


class ValidationTests(unittest.TestCase):
    def test_both_real_configs_are_blocked(self):
        root = Path(__file__).resolve().parent
        for series in runner.SERIES:
            with self.subTest(series=series):
                config = json.loads(
                    (root / f"cafe_{series}_config.json").read_text(encoding="utf-8")
                )
                with self.assertRaisesRegex(ValueError, "generation blocked"):
                    runner.validate(config, series)

    def test_missing_value_blocks_even_if_status_falsely_ready(self):
        cfg = verified_fixture("001")
        cfg["settings"]["bpm"] = None
        with self.assertRaisesRegex(ValueError, "generation blocked"):
            runner.validate(cfg, "001")

    def test_wrong_series_and_instrumental_policy_fail_closed(self):
        cfg = verified_fixture("001")
        with self.assertRaises(ValueError):
            runner.validate(cfg, "002")
        cfg["instrumental"] = False
        with self.assertRaises(ValueError):
            runner.validate(cfg, "001")

    def test_duplicate_json_key_rejected(self):
        with self.assertRaisesRegex(ValueError, "duplicate JSON key"):
            json.loads('{"model":"v6","model":"v5"}', object_pairs_hook=runner.unique_object)

    def test_fixture_is_valid_only_for_offline_mocking(self):
        runner.validate(verified_fixture("001"), "001")
        runner.validate(verified_fixture("002"), "002")


class ReservationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "same-host-ledger.sqlite3"

    def invoke(self, series, adapter):
        fixture = verified_fixture(series)
        with patch.object(runner, "load_config", return_value=(fixture, HASH)):
            return runner.run_generation(
                "a" * 40, series, self.db, adapter, now=FIXED_NOW
            )

    @staticmethod
    def dummy_result(_cfg, _key):
        return {"track_ids": ["mock-track-a", "mock-track-b"], "source": "offline-test"}

    def test_duplicate_week_does_not_generate_twice(self):
        calls = []
        def adapter(cfg, key):
            calls.append(key)
            return self.dummy_result(cfg, key)
        first = self.invoke("001", adapter)
        second = self.invoke("001", adapter)
        self.assertEqual(first["status"], "completed")
        self.assertEqual(second["status"], "already_reserved")
        self.assertEqual(len(calls), 1)

    def test_series_have_separate_keys(self):
        a = self.invoke("001", self.dummy_result)
        b = self.invoke("002", self.dummy_result)
        self.assertNotEqual(a["key"], b["key"])
        self.assertEqual(a["status"], "completed")
        self.assertEqual(b["status"], "completed")

    def test_timeout_requires_reconciliation_and_does_not_retry(self):
        calls = 0
        def timeout(_cfg, _key):
            nonlocal calls
            calls += 1
            raise TimeoutError("response lost")
        with self.assertRaisesRegex(RuntimeError, "inspect provider history"):
            self.invoke("001", timeout)
        self.assertEqual(self.invoke("001", timeout)["status"], "already_reserved")
        self.assertEqual(calls, 1)

    def test_same_host_concurrent_claim_allows_one_adapter_call(self):
        n = 12
        barrier = threading.Barrier(n)
        calls = []
        lock = threading.Lock()
        def adapter(cfg, key):
            with lock:
                calls.append(key)
            return self.dummy_result(cfg, key)
        def worker(_):
            barrier.wait(timeout=15)
            return self.invoke("001", adapter)
        with ThreadPoolExecutor(max_workers=n) as pool:
            results = list(pool.map(worker, range(n)))
        self.assertEqual(sum(x["status"] == "completed" for x in results), 1)
        self.assertEqual(sum(x["status"] == "already_reserved" for x in results), n - 1)
        self.assertEqual(len(calls), 1)

    def test_empty_or_memory_ledger_is_rejected(self):
        fixture = verified_fixture("001")
        with patch.object(runner, "load_config", return_value=(fixture, HASH)):
            for p in ("", ":memory:"):
                with self.subTest(path=p):
                    with self.assertRaises(ValueError):
                        runner.run_generation(
                            "a" * 40, "001", p, self.dummy_result, now=FIXED_NOW
                        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
