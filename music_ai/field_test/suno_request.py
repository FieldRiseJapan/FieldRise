"""Build a v6 Custom request from approved settings without sending it."""
from runner import validate


def build_request(config, series, key, *, cto_interface_approval=False):
    validate(config, series)
    if cto_interface_approval is not True:
        raise ValueError("CTO mapping approval for Safe Zone, Strong and BPM is required")
    settings = config["settings"]
    if settings["safe_zone"] or settings["strong"]:
        raise ValueError("the current interface cannot represent enabled Safe Zone or Strong")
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
        "idempotency_key": key,
        "controls": {
            "weirdness": settings["weirdness"] / 100,
            "style_influence": settings["style_influence"] / 100,
            "variety": variety,
        },
    }
