"""Run one authorized FIELD TEST series with injected Suno and audio access."""
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from compare_audio import ROOT, compare
from runner import JST, run_shared_generation


def run_series(commit, series, ledger, provider, *, cto_interface_approval=False, president_approval=False,
               local_audio_paths=None, now=None):
    """Provider supplies preflight() and generate(request). Audio inputs must already exist."""
    from suno_request import build_request

    if ledger.mock or cto_interface_approval is not True or president_approval is not True:
        raise ValueError("CTO and president approvals and a private production ledger are required")
    now = now or datetime.now(JST)
    owner = uuid4().hex
    prepared = {}

    def preflight(config, key):
        if any(config["policy"].get(rule) is not True
               for rule in ("no_download", "no_stem_extraction")):
            raise ValueError("download and extraction policy must be enabled")
        request = build_request(config, series, key, cto_interface_approval=cto_interface_approval)
        usage = provider.preflight()
        remaining = usage["credits_remaining"]
        required = usage["required_credits"]
        if (type(remaining) is not int or type(required) is not int or required <= 0
                or remaining < required or "v6" not in usage["allowed_models"]):
            raise ValueError("Suno preflight blocked")
        prepared.update(request=request, config=config, usage=usage)

    def generate(_config, _key):
        response = provider.generate(prepared["request"])
        return {
            "track_ids": [track["id"] for track in response["tracks"]],
            "tracks": [{"id": track["id"], "url": track["url"],
                        "duration_seconds": track.get("duration_seconds"),
                        "status": track.get("status")} for track in response["tracks"]],
            "credits_consumed": response.get("credits_consumed"),
        }

    generation = run_shared_generation(commit, series, ledger, generate, now,
                                       owner=owner, preflight=preflight)
    if generation["status"] != "completed":
        return generation
    key = generation["key"]
    config = prepared["config"]
    result = generation["result"]
    reference = ROOT / f"music_ai/reference_music/audio/{series}_reference_main.flac"
    report = {
        "experiment_id": config["experiment"], "generation_started_at": now.isoformat(),
        "series": series, "model": config["model"], "approved_settings": config["settings"],
        "commit": commit, "references": config.get("sources", []),
        "tracks": result["tracks"], "credits_consumed": result["credits_consumed"],
        "credits_before": prepared["usage"]["credits_remaining"],
        "audio_analysis": {}, "verdict": "pending_review", "errors": [],
    }
    try:
        report["credits_after"] = provider.preflight()["credits_remaining"]
    except Exception as exc:
        report["errors"].append({"stage": "post_generation_usage", "error": type(exc).__name__})
    for track_id in result["track_ids"]:
        path = (local_audio_paths or {}).get(track_id)
        if path is None or not Path(path).is_file():
            report["audio_analysis"][track_id] = {
                "status": "unmeasured", "reason": "preexisting local audio unavailable",
            }
            continue
        try:
            report["audio_analysis"][track_id] = compare(series, reference, Path(path))
        except Exception as exc:
            report["errors"].append({"stage": "master_comparison", "track_id": track_id,
                                     "error": type(exc).__name__})
    report["next_review"] = (
        "Compare existing local audio when available. Preserve the approved settings pending CTO review."
    )
    ledger.save_research(key, owner, report)
    return {**generation, "research_status": "saved_and_verified", "research": report}
