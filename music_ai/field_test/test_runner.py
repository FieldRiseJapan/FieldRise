"""Offline-only regression tests for Cafe FIELD TEST reservation safety.

All provider adapters are mocked. These tests NEVER invoke Suno or consume credits.
The SQLite test is local to one shared host; it does NOT prove cross-host durability.
"""
import copy
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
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
from suno_request import build_request
from github_ledger import GitHubLedger
from research_pipeline import run_series
from unittest.mock import Mock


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
            "style": "Test-only instrumental original jazz, 82–84 BPM",
            "lyrics": "",
            "negative_style": "vocals",
            "bpm": [82, 84],
            "duration_seconds": 60,
            "weirdness": 4,
            "style_influence": 92,
            "safe_zone": False,
            "strong": False,
            "variety": 0,
            "personalize": False,
        },
        "policy": {
            "no_extra_purchase": True,
            "no_max_mode": True,
            "no_publish": True,
            "no_retry_generation": True,
            "no_download": True,
            "no_stem_extraction": True,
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


class RequestBoundaryTests(unittest.TestCase):
    def test_manifest_and_exact_allowlisted_request(self):
        root = Path(__file__).resolve().parent
        payloads = []
        for series in runner.SERIES:
            config = json.loads((root / f"cafe_{series}_config.json").read_text())
            # Approval is simulated solely to exercise the validated mapping.
            config.update(status="ready", blockers=[])
            key = runner.generation_key(series, FIXED_NOW)
            payload = build_request(config, series, key, cto_interface_approval=True)
            self.assertEqual(set(payload), {
                "model", "instrumental", "max_mode", "lyrics", "style", "negative_style",
                "duration", "duration_guidance", "duration_strict", "idempotency_key", "controls",
            })
            self.assertFalse(payload["max_mode"])
            self.assertEqual(payload["idempotency_key"], key)
            payloads.append(payload)
        self.assertNotEqual(payloads[0]["style"], payloads[1]["style"])

    def test_policy_cannot_be_disabled_at_request_boundary(self):
        for rule in runner.POLICIES:
            config = verified_fixture("001")
            config["policy"][rule] = False
            with self.subTest(rule=rule), self.assertRaises(ValueError):
                build_request(config, "001", runner.generation_key("001", FIXED_NOW),
                              cto_interface_approval=True)

    def test_production_rejects_mockless_unverified_ledger_and_sqlite(self):
        adapter = Mock()
        ledger = Mock(mock=False)
        with self.assertRaisesRegex(ValueError, "private production ledger"):
            runner.run_shared_generation("a" * 40, "001", ledger, adapter)
        with self.assertRaisesRegex(ValueError, "offline mocks"):
            runner.run_generation("a" * 40, "001", "dummy", adapter)
        adapter.assert_not_called()
        ledger.claim.assert_not_called()

    def test_jst_over_iso_week_boundary(self):
        before = datetime(2026, 12, 13, 14, 59, tzinfo=timezone.utc)
        self.assertEqual(runner.generation_key("001", before), "fieldrise-field-test-2026-W50-001")
        self.assertEqual(runner.generation_key("001", before + timedelta(minutes=1)),
                         "fieldrise-field-test-2026-W51-001")


class PipelineBoundaryTests(unittest.TestCase):
    def setUp(self):
        with patch.object(GitHubLedger, "_request", return_value={"private": True}):
            self.ledger = GitHubLedger("FieldRiseJapan/FieldRise-Cafe-Field-Test",
                                      "field-test-ledger", "production", "fixture")
        self.ledger.claim = Mock(return_value=True)
        self.ledger.transition = Mock()
        self.ledger.save_research = Mock()
        self.provider = Mock()
        self.provider.preflight.return_value = {
            "credits_remaining": 10, "required_credits": 10, "allowed_models": ["v6"],
        }
        self.provider.generate.return_value = {
            "tracks": [{"id": "a", "url": "https://example.invalid/a"},
                       {"id": "b", "url": "https://example.invalid/b"}],
            "credits_consumed": 10,
        }

    def invoke(self):
        with patch.object(runner, "load_config", return_value=(verified_fixture("001"), HASH)):
            return run_series("a" * 40, "001", self.ledger, self.provider, now=FIXED_NOW,
                              cto_interface_approval=True, president_approval=True)

    def test_no_generation_with_insufficient_credits_or_ledger_failure(self):
        self.provider.preflight.return_value["credits_remaining"] = 9
        with self.assertRaisesRegex(ValueError, "preflight blocked"):
            self.invoke()
        self.ledger.claim.assert_not_called()
        self.provider.preflight.return_value["credits_remaining"] = 10
        self.ledger.claim.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            self.invoke()
        self.provider.generate.assert_not_called()

    def test_save_failure_preserves_completed_generation_and_blocks_second_run(self):
        self.ledger.claim.side_effect = [True, False]
        self.ledger.save_research.side_effect = OSError()
        result = self.invoke()
        self.assertEqual(result["research_status"], "needs_readback")
        self.assertEqual(result["research"]["audio_analysis"]["a"]["status"], "unmeasured")
        self.assertEqual(self.invoke()["status"], "already_reserved")
        self.assertEqual([c.args[2] for c in self.ledger.transition.call_args_list],
                         ["GENERATING", "COMPLETED"])
        self.provider.generate.assert_called_once()
        self.provider.download.assert_not_called()
        self.provider.extract_stems.assert_not_called()


class ReservationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "same-host-ledger.sqlite3"

    def invoke(self, series, adapter):
        fixture = verified_fixture(series)
        with patch.object(runner, "load_config", return_value=(fixture, HASH)):
            return runner.run_generation(
                "a" * 40, series, self.db, adapter, now=FIXED_NOW, mock=True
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
                            "a" * 40, "001", p, self.dummy_result, now=FIXED_NOW, mock=True
                        )

class PrivateCutoverTests(unittest.TestCase):
    def test_empty_ledger_requires_matching_private_config_and_history(self):
        from hashlib import sha256
        from urllib.error import HTTPError

        key = runner.generation_key("001", FIXED_NOW)
        raw = b'{"approved_fixture":true}'
        meta = {"series": "001", "commit": "a" * 40, "config_sha256": sha256(raw).hexdigest(),
                "experiment_id": "001-V6-B01"}
        receipt = {"key": key, "decision": "clear_to_reserve",
                   **{k: meta[k] for k in ("commit", "config_sha256", "experiment_id")}}
        for field in ("suno_history_ref", "automation_history_ref", "github_history_ref",
                      "trial_history_ref", "cto_approval_ref", "president_approval_ref"):
            receipt[field] = "synthetic-test-reference"
        with patch.object(GitHubLedger, "_request", return_value={"private": True}):
            ledger = GitHubLedger("FieldRiseJapan/FieldRise-Cafe-Field-Test",
                                  "field-test-ledger", "production", "fixture")
        missing = HTTPError("https://example.invalid", 404, "missing", {}, None)
        with patch.object(ledger, "read", side_effect=missing), patch.object(ledger, "_write") as write:
            with patch.object(ledger, "_read_content", side_effect=missing), self.assertRaises(HTTPError):
                ledger.claim(key, "worker", meta)
            with patch.object(ledger, "_read_content", return_value=("sha", b"changed")), self.assertRaises(ValueError):
                ledger.claim(key, "worker", meta)
            mismatch = {**receipt, "decision": "already_generated"}
            with patch.object(ledger, "_read_content", side_effect=[
                ("sha", raw), ("sha", json.dumps(mismatch).encode()),
            ]), self.assertRaises(ValueError):
                ledger.claim(key, "worker", meta)
            write.assert_not_called()
            with patch.object(ledger, "_read_content", side_effect=[
                ("sha", raw), ("sha", json.dumps(receipt).encode()),
            ]):
                self.assertTrue(ledger.claim(key, "worker", meta))
            write.assert_called_once()

    def test_private_rehearsal_refuses_production_branch_and_public_visibility(self):
        repo = "FieldRiseJapan/FieldRise-Cafe-Field-Test"
        with self.assertRaises(ValueError):
            GitHubLedger(repo, "field-test-ledger", "mock-fixture", "fixture", mock=True)
        with patch.object(GitHubLedger, "_request", return_value={"private": False}):
            with self.assertRaises(ValueError):
                GitHubLedger(repo, "field-test-rehearsal", "mock-fixture", "fixture", mock=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
