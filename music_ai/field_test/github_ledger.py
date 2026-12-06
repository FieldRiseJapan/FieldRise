"""GitHub-backed FIELD TEST ledger. A missing acknowledgement never grants a claim."""
import base64
import hashlib
import json
import re
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class GitHubLedger:
    def __init__(self, repository, branch, namespace, token, *, mock=False):
        if not re.fullmatch(r"[\w.-]+/[\w.-]+", repository):
            raise ValueError("invalid ledger repository")
        if not token or branch in ("", "main", "master") or not re.fullmatch(r"[\w-]+", namespace):
            raise ValueError("dedicated ledger branch and credentials are required")
        if mock and repository == "FieldRiseJapan/FieldRise-Cafe-Field-Test":
            if branch != "field-test-rehearsal" or not namespace.startswith("mock-"):
                raise ValueError("private rehearsals require the isolated rehearsal branch and namespace")
        if not mock and (repository != "FieldRiseJapan/FieldRise-Cafe-Field-Test"
                         or branch != "field-test-ledger" or namespace != "production"):
            raise ValueError("production requires the single dedicated FIELD TEST repository and branch")
        self.base = f"https://api.github.com/repos/{repository}"
        self.branch = branch
        self.namespace = namespace
        self.token = token
        self.mock = mock
        self.opener = build_opener(NoRedirect())
        if (not mock or repository == "FieldRiseJapan/FieldRise-Cafe-Field-Test") and (
            self._request("GET", self.base).get("private") is not True
        ):
            raise ValueError("real research requires a private ledger repository")

    def _request(self, method, url, data=None):
        request = Request(url, data=data, method=method, headers={
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
        })
        with self.opener.open(request, timeout=20) as response:
            return json.load(response)

    def _url(self, key, *, research=False):
        if not re.fullmatch(r"fieldrise-field-test-\d{4}-W(?:0[1-9]|[1-4]\d|5[0-3])-00[12]", key):
            raise ValueError("invalid generation key")
        folder = "research" if research else "ledger"
        return f"{self.base}/contents/{folder}/{self.namespace}/{quote(key)}.json"

    def _read_content(self, url):
        obj = self._request("GET", url + "?" + urlencode({"ref": self.branch}))
        raw = base64.b64decode("".join(obj["content"].split()), validate=True)
        return obj["sha"], raw

    def read(self, key, *, research=False):
        sha, raw = self._read_content(self._url(key, research=research))
        return sha, raw, json.loads(raw)

    def verify_cutover(self, key, metadata):
        """Require private configuration and per-key reconciliation before a new claim."""
        self._url(key)  # Validate the key before building a private evidence path.
        series = key.rsplit("-", 1)[-1]
        if series != metadata["series"]:
            raise ValueError("series does not match the ledger key")
        _, raw = self._read_content(f"{self.base}/contents/configs/cafe_{series}_config.json")
        if hashlib.sha256(raw).hexdigest() != metadata["config_sha256"]:
            raise ValueError("private configuration does not match the pinned approved configuration")
        _, raw = self._read_content(f"{self.base}/contents/recovery/{quote(key)}.json")
        record = json.loads(raw)
        expected = {
            "key": key, "decision": "clear_to_reserve", "commit": metadata["commit"],
            "config_sha256": metadata["config_sha256"], "experiment_id": metadata["experiment_id"],
        }
        if (any(record.get(k) != v for k, v in expected.items())
                or any(not isinstance(record.get(k), str) or not record[k].strip()
                       for k in ("suno_history_ref", "automation_history_ref", "github_history_ref",
                                 "trial_history_ref", "cto_approval_ref", "president_approval_ref"))):
            raise ValueError("missing matching approval or generation history reconciliation")

    def _write(self, key, record, sha=None, *, research=False):
        raw = json.dumps(record, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()
        body = {
            "message": f"FIELD TEST ledger: {key} {record['state']}",
            "branch": self.branch,
            "content": base64.b64encode(raw).decode(),
        }
        if sha is not None:
            body["sha"] = sha
        response = self._request("PUT", self._url(key, research=research), json.dumps(body).encode())
        stored_sha, stored_raw, _ = self.read(key, research=research)
        if stored_raw != raw or stored_sha != response["content"]["sha"]:
            raise RuntimeError("ledger read-back mismatch")

    def claim(self, key, owner, metadata, state="RESERVED"):
        if state not in ("RESERVED", "BLOCKED"):
            raise ValueError("invalid initial ledger state")
        try:
            self.read(key)
        except HTTPError as exc:
            if exc.code != 404:
                raise
        else:
            return False
        if not self.mock and state == "RESERVED":
            self.verify_cutover(key, metadata)
        record = {"key": key, "owner": owner, "state": state, "metadata": metadata}
        try:
            self._write(key, record)
        except HTTPError as exc:
            if exc.code not in (409, 422):
                raise
            # A conflict never authorizes this caller. Confirm there is a durable record.
            self.read(key)
            return False
        return True

    def transition(self, key, owner, state, result=None):
        sha, _, record = self.read(key)
        allowed = {"RESERVED": {"GENERATING"}, "GENERATING": {"COMPLETED", "UNKNOWN"}}
        if record["owner"] != owner or state not in allowed.get(record["state"], set()):
            raise RuntimeError("ledger owner or state mismatch")
        record["state"] = state
        if result is not None:
            record["result"] = result
        self._write(key, record, sha)

    def save_research(self, key, owner, research):
        """Create a separate immutable report and verify its stored bytes."""
        _, _, generation = self.read(key)
        if generation["owner"] != owner or generation["state"] != "COMPLETED":
            raise RuntimeError("research requires a completed generation owned by the caller")
        if self.mock and research != {"fixture": "synthetic"}:
            raise ValueError("public mock ledger accepts only a synthetic research fixture")
        self._write(key, {"key": key, "state": "RESEARCH", "owner": owner,
                          "research": research}, research=True)
