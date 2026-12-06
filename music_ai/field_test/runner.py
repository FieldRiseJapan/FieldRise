"""Validate pinned FIELD TEST settings and reserve each weekly generation once."""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import subprocess
from uuid import uuid4
from zoneinfo import ZoneInfo


SERIES = ("001", "002")
REQUIRED = (
    "style", "lyrics", "negative_style", "bpm", "duration_seconds",
    "weirdness", "style_influence", "safe_zone", "strong", "variety", "personalize",
)
POLICIES = ("no_extra_purchase", "no_max_mode", "no_publish", "no_retry_generation",
            "no_download", "no_stem_extraction")
JST = ZoneInfo("Asia/Tokyo")


def unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate JSON key")
    return result


def load_config(commit, series):
    if series not in SERIES or not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("series or pinned commit is invalid")
    path = f"music_ai/field_test/cafe_{series}_config.json"
    root = Path(__file__).resolve().parents[2]
    raw = subprocess.check_output(["git", "show", f"{commit}:{path}"], cwd=root)
    config = json.loads(raw, object_pairs_hook=unique_object)
    return config, hashlib.sha256(raw).hexdigest()


def validate(config, series):
    if (
        config["schema_version"] != 1 or config["stream"] != "FIELD TEST"
        or config["series"] != series or not re.fullmatch(series + r"-(?:E|V6-B)[0-9]{2}", config["experiment"])
        or config["instrumental"] is not True or config["generations_per_week"] != 1
        or config["expected_tracks"] != 2 or not config["change_variable"]
        or any(config["policy"].get(key) is not True for key in POLICIES)
    ):
        raise ValueError("invalid FIELD TEST identity or generation policy")
    settings = config["settings"]
    missing = [key for key in REQUIRED if settings.get(key) is None]
    if config["status"] != "ready" or config["blockers"] or missing:
        raise ValueError("generation blocked: " + ", ".join(dict.fromkeys(config["blockers"] + missing)))
    if (
        not all(isinstance(settings[key], str) and settings[key].strip() for key in ("style", "negative_style"))
        or settings["lyrics"] != "" or not isinstance(config["model"], str) or not config["model"].strip()
        or not isinstance(settings["bpm"], list) or len(settings["bpm"]) != 2
        or any(type(bpm) is not int or not 1 <= bpm <= 400 for bpm in settings["bpm"])
        or settings["bpm"][0] > settings["bpm"][1]
        or type(settings["duration_seconds"]) is not int or not 15 <= settings["duration_seconds"] <= 360
        or type(settings["variety"]) is not int or not 0 <= settings["variety"] <= 4
        or any(type(settings[key]) not in (int, float) or not 0 <= settings[key] <= 100
               for key in ("weirdness", "style_influence"))
        or any(settings[key] is not False for key in ("safe_zone", "strong", "personalize"))
    ):
        raise ValueError("invalid generation setting")
    evidence = config["evidence"]
    for key in (*REQUIRED, "model", "instrumental", "change_variable"):
        item = evidence.get(key, {})
        if (not re.fullmatch(r"[0-9a-f]{40}", item.get("source_blob_sha", ""))
                or not item.get("basis") or not item.get("updated_on")):
            raise ValueError(f"missing provenance: {key}")


def generation_key(series, now=None):
    if series not in SERIES:
        raise ValueError("unknown series")
    now = now or datetime.now(JST)
    if now.tzinfo is None:
        raise ValueError("timestamp must include a timezone")
    year, week, _ = now.astimezone(JST).isocalendar()
    return f"fieldrise-field-test-{year}-W{week:02d}-{series}"


def check_track_ids(result, expected):
    ids = result.get("track_ids") if isinstance(result, dict) else None
    if (not isinstance(ids, list) or len(ids) != expected
            or any(not isinstance(track, str) or not track for track in ids)
            or len(set(ids)) != expected):
        raise ValueError("adapter did not return the expected track IDs")


def run_shared_generation(commit, series, ledger, generate, now=None, *, owner=None, preflight=None,
                          cto_interface_approval=False, president_approval=False):
    """Reserve and verify each state before calling an injected generation adapter."""
    if not ledger.mock:
        from github_ledger import GitHubLedger
        if (not isinstance(ledger, GitHubLedger) or ledger.namespace != "production"
                or cto_interface_approval is not True or president_approval is not True
                or preflight is None):
            raise ValueError("approved preflight and dedicated private production ledger required")
    now = now or datetime.now(JST)
    key = generation_key(series, now)
    owner = owner or uuid4().hex
    config, digest = load_config(commit, series)
    metadata = {"commit": commit, "config_sha256": digest, "series": series,
                "experiment_id": config["experiment"], "recorded_at": now.isoformat()}
    try:
        validate(config, series)
    except ValueError as exc:
        if not str(exc).startswith("generation blocked:"):
            raise
        metadata["stop_reason"] = str(exc)
        claimed = ledger.claim(key, owner, metadata, state="BLOCKED")
        return {"key": key, "status": "blocked" if claimed else "already_reserved"}
    if not ledger.mock:
        from suno_request import build_request
        request = build_request(config, series, key, cto_interface_approval=cto_interface_approval)
    if preflight is not None:
        preflight(config, key)
    if not ledger.mock:
        metadata["config"] = config
    if not ledger.claim(key, owner, metadata):
        return {"key": key, "status": "already_reserved"}
    ledger.transition(key, owner, "GENERATING")
    try:
        result = generate(config, key) if ledger.mock else generate(request)
        check_track_ids(result, config["expected_tracks"])
        ledger.transition(key, owner, "COMPLETED", result)
    except Exception as exc:
        try:
            ledger.transition(key, owner, "UNKNOWN", {"error": type(exc).__name__})
        except Exception:
            # A surviving GENERATING or COMPLETED record still blocks automatic retry.
            pass
        raise RuntimeError(f"{key}: inspect provider and ledger before any further action") from None
    return {"key": key, "status": "completed", "result": result}


def run_generation(commit, series, ledger_path, generate, now=None, *, mock=False):
    """Keep the legacy SQLite route available for offline synthetic regression only."""
    if mock is not True:
        raise ValueError("SQLite generation route is restricted to offline mocks")
    config, config_hash = load_config(commit, series)
    validate(config, series)
    key = generation_key(series, now)
    if str(ledger_path) in ("", ":memory:"):
        raise ValueError("a durable shared ledger is required")
    # All scheduler processes must use the same persistent SQLite file.
    from contextlib import closing

    with closing(sqlite3.connect(ledger_path, timeout=15)) as db:
        with db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS generations (
                    key TEXT PRIMARY KEY, commit_sha TEXT NOT NULL, config_sha256 TEXT NOT NULL,
                    config TEXT NOT NULL, status TEXT NOT NULL, result TEXT
                )
            """)
            claimed = db.execute(
                "INSERT INTO generations VALUES (?, ?, ?, ?, 'reserved', NULL) ON CONFLICT(key) DO NOTHING",
                (key, commit, config_hash, json.dumps(config, ensure_ascii=False)),
            ).rowcount
        if not claimed:
            return {"key": key, "status": "already_reserved"}
        try:
            result = generate(config, key)
            check_track_ids(result, config["expected_tracks"])
            with db:
                db.execute("UPDATE generations SET status='completed', result=? WHERE key=?",
                           (json.dumps(result, ensure_ascii=False, allow_nan=False), key))
        except Exception as exc:
            with db:
                db.execute("UPDATE generations SET status='needs_reconciliation', result=? WHERE key=?",
                           (type(exc).__name__, key))
            raise RuntimeError(f"{key}: inspect provider history before any further action") from None
        return {"key": key, "status": "completed", "result": result}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Validate FIELD TEST settings without generating")
    parser.add_argument("commit")
    parser.add_argument("series", choices=SERIES)
    args = parser.parse_args()
    try:
        config, digest = load_config(args.commit, args.series)
        validate(config, args.series)
    except (ValueError, KeyError, TypeError, OSError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Cafe {args.series}: {exc}\n")
    print(f"Cafe {args.series}: ready, config SHA-256 {digest}")
