"""Build a v6 Custom request from approved settings without sending it."""
from runner import validate
import re


def build_request(config, series, key, *, cto_interface_approval=False):
    validate(config, series)
    if cto_interface_approval is not True:
        raise ValueError("CTO mapping approval for Safe Zone, Strong and BPM is required")
    settings = config["settings"]
    if not re.fullmatch(rf"fieldrise-field-test-\d{{4}}-W(?:0[1-9]|[1-4]\d|5[0-3])-{series}", key):
        raise ValueError("invalid series-specific idempotency key")
    low, high = settings["bpm"]
    if f"{low}–{high} BPM" not in settings["style"]:
        raise ValueError("prompt tempo range must match the manifest")
    variety = settings.get("variety")
    if (config["model"] != "v6" or type(variety) is not int or not 0 <= variety <= 4
            or not 15 <= settings["duration_seconds"] <= 360
            or any(len(settings[field]) > 1000 for field in ("style", "negative_style"))):
        raise ValueError("invalid v6 Custom request settings")
    return {
        "model": "v6",
        "instrumental": True,
        "max_mode": False,
        "lyrics": settings["lyrics"],
        "style": settings["style"],
        "negative_style": settings["negative_style"],
        "duration": settings["duration_seconds"],
        "duration_guidance": True,
        "duration_strict": False,
        "idempotency_key": key,
        "controls": {
            "weirdness": settings["weirdness"] / 100,
            "style_influence": settings["style_influence"] / 100,
            "variety": variety,
        },
    }
