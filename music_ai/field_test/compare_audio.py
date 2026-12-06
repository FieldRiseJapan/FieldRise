"""Compare a locally acquired candidate to the series' read-only master."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[2]
ANALYZER = ROOT / "skills/fieldrise-cafe-reproduction-analysis/scripts/cafe_reproduction_analyzer.py"


def compare(series, reference, candidate):
    if series not in ("001", "002"):
        raise ValueError("invalid series")
    for label, path in (("master", reference), ("candidate", candidate)):
        if not path.is_file():
            raise FileNotFoundError(f"{label}: local audio unavailable at {path}")
    with TemporaryDirectory() as folder:
        subprocess.run([
            sys.executable, str(ANALYZER), "--profile", series, "--reference", str(reference),
            "--candidate", f"candidate={candidate}", "--output-dir", folder,
            "--run-id", "field-test",
        ], check=True, capture_output=True, text=True)
        plot_report = Path(folder) / f"field-test_{series}_analysis.json"
        report = json.loads(plot_report.read_text(encoding="utf-8"))
    for track in report["tracks"].values():
        track.pop("path", None)
    digests = {}
    for label, path in (("master", reference), ("candidate", candidate)):
        with path.open("rb") as handle:
            digests[label] = hashlib.file_digest(handle, "sha256").hexdigest()
    return {
        "measured": report,
        "audio_sha256": digests,
        "unmeasured": {
            "bass_harmonics": "requires isolated Bass or approved analysis protocol",
            "piano_onset": "requires stem or listening confirmation",
            "drums_onset": "requires stem or listening confirmation",
            "bpm": "requires verified beat analysis",
            "loop_suitability": "requires loop audition or approved measurement",
        },
        "listening_assessment": None,
        "verdict": "pending_review",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("series", choices=("001", "002"))
    parser.add_argument("candidate", type=Path)
    args = parser.parse_args()
    reference = ROOT / f"music_ai/reference_music/audio/{args.series}_reference_main.flac"
    print(json.dumps(compare(args.series, reference, args.candidate), ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()
