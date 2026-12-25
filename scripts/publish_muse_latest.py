#!/usr/bin/env python3
"""Append one authenticated Muse MARKET section to the fixed ledger."""
import base64
import binascii
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from datetime import date
from pathlib import Path

TARGET = "docs/muse/reports/latest_report.md"
REMOTE = "refs/remotes/origin/main"
MAIN = "refs/heads/main"
MAX_BYTES = 45_000
MAX_ATTEMPTS = 3
IDS = rb"FR-MUSE-(?:WEEKLY-[0-9]{8}|MONTHLY-[0-9]{6})"
MARKER = re.compile(rb"REPORT_ID: (" + IDS + rb")")
RESERVED = re.compile(rb"^\s*(?:REPORT_ID\s*:|<!--\s*MUSE_LATEST_)", re.I)
FRAME = re.compile(rb"<!-- MUSE_LATEST_V1 ([1-9][0-9]{0,4}) ([0-9a-f]{64}) -->\n")
END = b"<!-- MUSE_LATEST_END -->\n"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def section_id(data):
    try:
        data.decode("utf-8", errors="strict")
    except UnicodeError:
        raise ValueError("invalid UTF-8") from None
    first, separator, body = data.partition(b"\n")
    marker = MARKER.fullmatch(first)
    if not marker or not separator or not body.strip() or not data.endswith(b"\n"):
        raise ValueError("invalid section marker or body")
    if b"\r" in data or b"\0" in data or any(RESERVED.match(line) for line in body.split(b"\n")):
        raise ValueError("invalid line ending or reserved marker in body")
    report_id = marker[1].decode("ascii")
    fields = report_id.split("-")
    stamp = fields[3] if fields[2] in {"WEEKLY", "MONTHLY"} else fields[2]
    date(int(stamp[:4]), int(stamp[4:6]), int(stamp[6:] or "1"))
    return report_id


def decode(event, allowed):
    sender = str(event.get("sender", {}).get("id", ""))
    if allowed != {"294176008"} or sender not in allowed or sender != os.environ.get("GITHUB_ACTOR_ID"):
        raise ValueError("dispatch actor is not authorized")
    if event.get("action") != "muse_latest_report_append_v1":
        raise ValueError("invalid dispatch event")
    payload = event.get("client_payload")
    if not isinstance(payload, dict) or set(payload) != {"metadata", "content_b64"}:
        raise ValueError("invalid payload keys")
    metadata, encoded = payload["metadata"], payload["content_b64"]
    if not isinstance(metadata, dict) or set(metadata) != {
        "report_id", "stream", "target", "content_sha256", "source"
    }:
        raise ValueError("invalid metadata keys")
    if (metadata["stream"], metadata["target"], metadata["source"]) != ("MARKET", "latest_report", "muse"):
        raise ValueError("invalid stream, target or source")
    if not isinstance(encoded, str) or len(encoded) > 4 * ((MAX_BYTES + 2) // 3):
        raise ValueError("oversized or invalid encoded section")
    try:
        data = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error):
        raise ValueError("invalid base64") from None
    if len(data) > MAX_BYTES or base64.b64encode(data).decode("ascii") != encoded:
        raise ValueError("oversized or noncanonical section")
    report_id = section_id(data)
    if metadata["report_id"] != report_id or metadata["content_sha256"] != digest(data):
        raise ValueError("report ID or SHA-256 mismatch")
    return report_id, data


def ledger(data):
    records = {}
    offset = 0
    while offset < len(data):
        frame = FRAME.match(data, offset)
        if frame:
            size = int(frame[1])
            end = frame.end() + size
            section = data[frame.end():end]
            if size > MAX_BYTES or not data.startswith(END, end) or digest(section) != frame[2].decode():
                raise ValueError("damaged ledger frame")
            report_id = section_id(section)
            if report_id in records:
                raise ValueError("duplicate ledger marker")
            records[report_id] = section
            offset = end + len(END)
            continue
        end = data.find(b"\n", offset)
        end = len(data) if end == -1 else end + 1
        if RESERVED.match(data[offset:end]):
            raise ValueError("unframed or damaged ledger marker")
        offset = end
    return records


def source_path(report_id):
    fields = report_id.split("-")
    cadence = fields[2].lower()
    stamp = fields[3]
    period = f"{stamp[:4]}-{stamp[4:6]}" + (f"-{stamp[6:8]}" if cadence == "weekly" else "")
    return f"docs/muse/research/{cadence}/{period}_tiktok_jazz_{cadence}.md"


def legacy_exists(previous, report_id):
    # Historical sections predate the framed format. Do not duplicate their sources.
    path = source_path(report_id).encode("ascii")
    key = report_id.encode("ascii")
    # Only inspect the unframed historical prefix, not newer framed summaries.
    historical = previous.split(b"<!-- MUSE_LATEST_V1 ", 1)[0]
    return key in historical or path in historical


def append(previous, report_id, data):
    found = ledger(previous).get(report_id)
    if found is not None:
        if found != data:
            raise ValueError("report ID already has different content")
        return previous
    if legacy_exists(previous, report_id):
        raise ValueError("report already referenced in historical ledger; manual duplicate reconciliation required")
    separator = b"\n" if previous.endswith(b"\n") else b"\n\n"
    frame = f"<!-- MUSE_LATEST_V1 {len(data)} {digest(data)} -->\n".encode()
    return previous + (separator if previous else b"") + frame + data + END


def git(*args, data=None, remote=False, check=True):
    env = os.environ.copy()
    token = env.pop("GH_TOKEN", None)
    if remote and token:
        auth = base64.b64encode(f"x-access-token:{token}".encode()).decode()
        env.update(GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="http.extraheader",
                   GIT_CONFIG_VALUE_0=f"Authorization: Basic {auth}")
    result = subprocess.run(["git", *args], input=data, capture_output=True, env=env, timeout=45)
    if check and result.returncode:
        raise RuntimeError(f"git {args[0]} failed")
    return result


def fetch():
    try:
        return git("fetch", "--no-tags", "origin", f"{MAIN}:{REMOTE}", remote=True, check=False).returncode == 0
    except subprocess.TimeoutExpired:
        return False


def read(ref):
    entry = git("ls-tree", "-z", ref, "--", TARGET).stdout
    if not entry:
        return b""
    if not entry.startswith(b"100644 blob "):
        raise ValueError("ledger path is not a regular file")
    return git("show", f"{ref}:{TARGET}").stdout


def verify(ref, expected, report_id, data):
    current = read(ref)
    if not current.startswith(expected) or ledger(current).get(report_id) != data:
        raise ValueError("read-back integrity check failed")
    head = git("rev-parse", ref).stdout.decode().strip()
    print(f"verified head={head} id={report_id} section_sha256={digest(data)} ledger_sha256={digest(current)}")


def publish(report_id, data):
    acknowledged = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        if fetch():
            if acknowledged is not None:
                verify(REMOTE, acknowledged, report_id, data)
                return
            before = read(REMOTE)
            if not before:
                raise ValueError("existing production ledger missing or empty")
            source = git("show", f"{REMOTE}:{source_path(report_id)}").stdout
            if source.splitlines()[0:1] != [f"REPORT_ID: {report_id}".encode("ascii")]:
                raise ValueError("formal source report marker mismatch")
            after = append(before, report_id, data)
            if before == after:
                verify(REMOTE, before, report_id, data)
                return
            if ledger(after).get(report_id) != data:
                raise ValueError("staged ledger integrity check failed")
            git("read-tree", REMOTE)
            blob = git("hash-object", "-w", "--stdin", data=after).stdout.decode().strip()
            git("update-index", "--add", "--cacheinfo", f"100644,{blob},{TARGET}")
            tree = git("write-tree").stdout.decode().strip()
            commit = git("-c", "user.name=github-actions[bot]", "-c",
                         "user.email=41898282+github-actions[bot]@users.noreply.github.com",
                         "commit-tree", tree, "-p", REMOTE,
                         "-m", f"docs(muse): append {report_id}").stdout.decode().strip()
            try:
                pushed = git("push", "origin", f"{commit}:{MAIN}", remote=True, check=False).returncode == 0
            except subprocess.TimeoutExpired:
                pushed = False
            if pushed:
                acknowledged = after
                print(f"saved commit={commit}")
                if fetch():
                    verify(REMOTE, after, report_id, data)
                    return
                print("write acknowledged; retrying remote read-back")
        print(f"remote operation incomplete on attempt {attempt}/{MAX_ATTEMPTS}")
        if attempt < MAX_ATTEMPTS:
            time.sleep(attempt)
    raise RuntimeError("publish could not be verified within three attempts")


if __name__ == "__main__":
    try:
        event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
        actors = set(os.environ.get("MUSE_LATEST_ACTOR_IDS", "").split())
        publish(*decode(event, actors))
    except (ValueError, RuntimeError, KeyError, OSError, subprocess.TimeoutExpired) as exc:
        print(f"Muse latest report failed: {exc}", file=sys.stderr)
        sys.exit(1)
