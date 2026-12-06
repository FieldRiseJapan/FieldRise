"""Cross-runner Actions probe using synthetic IDs and the dedicated mock branch."""
import argparse
from datetime import timedelta
import os
from unittest.mock import patch

from github_ledger import GitHubLedger
from runner import generation_key, run_shared_generation
from test_runner import FIXED_NOW, HASH, verified_fixture


class LostAcknowledgement(GitHubLedger):
    def _write(self, key, record, sha=None, **kwargs):
        super()._write(key, record, sha, **kwargs)
        if record["state"] == "RESERVED":
            raise TimeoutError("simulated response loss after durable reservation")


class SaveFailure(GitHubLedger):
    def _write(self, key, record, sha=None, **kwargs):
        if record["state"] == "GENERATING":
            raise OSError("simulated write failure before provider call")
        super()._write(key, record, sha, **kwargs)


def invoke(ledger, series, owner, adapter, now=FIXED_NOW):
    with patch("runner.load_config", return_value=(verified_fixture(series), HASH)):
        return run_shared_generation(os.environ["GITHUB_SHA"], series, ledger, adapter,
                                     now=now, owner=owner)


def generate(_config, key):
    print(f"MOCK ADAPTER INVOKED for {key}", flush=True)
    return {"track_ids": ["mock-a", "mock-b"], "source": "synthetic"}


def forbidden(*_args):
    raise AssertionError("duplicate or unsafe provider call")


def check():
    parser = argparse.ArgumentParser()
    parser.add_argument("worker", choices=("a", "b", "verify"))
    parser.add_argument("--private-rehearsal", action="store_true")
    options = parser.parse_args()
    worker = options.worker
    namespace = f"mock-{os.environ['GITHUB_RUN_ID']}-{os.environ['GITHUB_RUN_ATTEMPT']}"
    if options.private_rehearsal:
        args = ("FieldRiseJapan/FieldRise-Cafe-Field-Test", "field-test-rehearsal",
                namespace, os.environ["FIELD_TEST_REHEARSAL_TOKEN"])
    else:
        args = (os.environ["GITHUB_REPOSITORY"], "ayaka/cafe-field-test-mock-ledger",
                namespace, os.environ["GH_TOKEN"])
    ledger = GitHubLedger(*args, mock=True)
    if worker != "verify":
        print(invoke(ledger, "001", worker, generate)["status"])
        return

    key = generation_key("001", FIXED_NOW)
    _, _, record = ledger.read(key)
    assert record["state"] == "COMPLETED" and record["owner"] in ("a", "b")
    assert record["result"] == {"track_ids": ["mock-a", "mock-b"], "source": "synthetic"}
    ledger.save_research(key, record["owner"], {"fixture": "synthetic"})
    assert ledger.read(key, research=True)[2]["research"] == {"fixture": "synthetic"}
    assert invoke(ledger, "001", worker, forbidden)["status"] == "already_reserved"
    assert invoke(ledger, "002", worker, generate)["status"] == "completed"

    for offset, ledger_type, error, expected in (
        (1, LostAcknowledgement, TimeoutError, "RESERVED"),
        (2, SaveFailure, OSError, "RESERVED"),
    ):
        now = FIXED_NOW + timedelta(weeks=offset)
        try:
            invoke(ledger_type(*args, mock=True), "001", worker, forbidden, now)
        except error:
            pass
        else:
            raise AssertionError("expected injected ledger failure")
        assert ledger.read(generation_key("001", now))[2]["state"] == expected
        assert invoke(ledger, "001", worker, forbidden, now)["status"] == "already_reserved"

    now = FIXED_NOW + timedelta(weeks=4)
    with patch("runner.load_config", return_value=(
        {**verified_fixture("001"), "status": "blocked"}, HASH
    )):
        result = run_shared_generation(os.environ["GITHUB_SHA"], "001", ledger, forbidden, now=now)
    assert result["status"] == "blocked"
    assert ledger.read(generation_key("001", now))[2]["state"] == "BLOCKED"

    now = FIXED_NOW + timedelta(weeks=3)

    def timeout(*_args):
        raise TimeoutError("synthetic provider response loss")

    try:
        invoke(ledger, "001", worker, timeout, now)
    except RuntimeError as exc:
        assert "inspect provider" in str(exc)
    else:
        raise AssertionError("expected injected provider timeout")
    assert ledger.read(generation_key("001", now))[2]["state"] == "UNKNOWN"
    assert invoke(ledger, "001", worker, forbidden, now)["status"] == "already_reserved"
    print("Durable read-back, series isolation, lost acknowledgement, write failure, and UNKNOWN verified")


if __name__ == "__main__":
    check()
