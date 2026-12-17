"""Runtime settings, edited from the browser and saved to <data_dir>/settings.json."""
from __future__ import annotations

import copy
import json
import os
import secrets
import threading
from pathlib import Path

DEFAULT_CLASSES = ["person", "car", "truck", "motorcycle", "bicycle"]

# Sensitivity presets shown in the UI. min_box_height = smallest object, as a fraction of frame height.
SENSITIVITY = {
    "low": {"min_confidence": 0.50, "min_box_height": 0.06},
    "medium": {"min_confidence": 0.35, "min_box_height": 0.04},
    "high": {"min_confidence": 0.25, "min_box_height": 0.02},
}

DEFAULTS = {
    "dvr": {"host": "192.168.1.23", "port": 554, "user": "admin", "password": "", "pattern": "/ch{c2}/{s}"},
    "cameras": [],
    "detect": {"model": "fast", "analyze_fps": 1.0, "threads": 1},
    "events": {"hits": 2, "window": 4, "end_after_s": 8.0, "stationary_ignore_s": 120.0,
               "pre_roll_s": 5.0, "max_clip_s": 300.0},
    "recording": {"enabled": True, "keep_days": 14, "max_gb": 200, "segment_s": 300, "transcode": False},
    "alerts": {"armed": True, "quiet_s": 60, "ntfy_url": "", "sound": True},
    "live": {"grid_fps": 2, "grid_width": 640, "full_fps": 5},
    "events_keep_days": 30,
    "auth": {"password_hash": "", "salt": "", "secret": ""},
    "push": {"vapid_private": "", "vapid_public": "", "subscriptions": []},
}

CAMERA_DEFAULTS = {
    "id": "", "name": "", "url": "", "sub_url": "", "enabled": True, "alerts": True, "record": True,
    "classes": ["person", "car"], "sensitivity": "medium", "zone": [],
}


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


class Settings:
    def __init__(self, data_dir: Path):
        self.path = data_dir / "settings.json"
        self.lock = threading.RLock()
        raw = json.loads(self.path.read_text()) if self.path.exists() else {}
        self.data = _merge(DEFAULTS, raw)
        self.data["cameras"] = [_merge(CAMERA_DEFAULTS, c) for c in self.data["cameras"]]
        if not self.data["auth"]["secret"]:
            self.data["auth"]["secret"] = secrets.token_hex(32)
        self._migrate()
        self._bootstrap_from_env()
        self.save()

    def _migrate(self):
        d = self.data["detect"]
        if str(d.get("model", "")).endswith(".pt"):  # v1-v3 used PyTorch model files
            d["model"] = "accurate" if "11s" in d["model"] else "fast"
        for k in ("imgsz", "stream"):
            d.pop(k, None)
        if d.get("analyze_fps", 1) > 2:
            d["analyze_fps"] = 2.0
        self.data["live"] = {**self.data["live"], "grid_fps": min(self.data["live"]["grid_fps"], 2),
                             "full_fps": min(self.data["live"]["full_fps"], 5)}
        self.data["events"]["max_clip_s"] = max(self.data["events"]["max_clip_s"], 300.0)

    def _bootstrap_from_env(self):
        # Allows first-run setup without the UI, e.g. in docker-compose.
        d = self.data["dvr"]
        if not d["host"] and os.environ.get("DVR_HOST"):
            d["host"] = os.environ["DVR_HOST"]
            d["password"] = os.environ.get("DVR_PASSWORD", "")

    def save(self):
        with self.lock:
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.data, indent=1))
            os.chmod(tmp, 0o600)
            tmp.replace(self.path)

    def get(self, *keys):
        with self.lock:
            v = self.data
            for k in keys:
                v = v[k]
            return copy.deepcopy(v)

    def update(self, section: str, values: dict):
        with self.lock:
            if isinstance(self.data.get(section), dict):
                self.data[section] = _merge(self.data[section], values)
            else:
                self.data[section] = values
            self.save()

    # cameras
    def cameras(self) -> list[dict]:
        return self.get("cameras")

    def camera(self, cam_id: str) -> dict | None:
        return next((c for c in self.cameras() if c["id"] == cam_id), None)

    def put_camera(self, cam: dict) -> dict:
        with self.lock:
            cam = _merge(CAMERA_DEFAULTS, cam)
            if not cam["id"]:
                n = 1
                ids = {c["id"] for c in self.data["cameras"]}
                while f"cam{n}" in ids:
                    n += 1
                cam["id"] = f"cam{n}"
            cams = self.data["cameras"]
            i = next((i for i, c in enumerate(cams) if c["id"] == cam["id"]), None)
            if i is None:
                cams.append(cam)
            else:
                cams[i] = cam
            self.save()
            return copy.deepcopy(cam)

    def delete_camera(self, cam_id: str):
        with self.lock:
            self.data["cameras"] = [c for c in self.data["cameras"] if c["id"] != cam_id]
            self.save()

    def public(self) -> dict:
        """Settings safe to send to the browser (no secrets)."""
        d = self.get()
        d.pop("auth")
        d["push"] = {"vapid_public": d["push"]["vapid_public"], "subscriptions": len(d["push"]["subscriptions"])}
        d["dvr"]["password"] = "********" if d["dvr"]["password"] else ""
        for c in d["cameras"]:
            c["url"] = mask_url(c["url"])
            c["sub_url"] = mask_url(c["sub_url"])
        return d


def mask_url(url: str) -> str:
    if "@" in url and "://" in url:
        scheme, rest = url.split("://", 1)
        cred, host = rest.rsplit("@", 1)
        user = cred.split(":", 1)[0]
        return f"{scheme}://{user}:********@{host}"
    return url


def unmask_url(new: str, old: str) -> str:
    """Keep the stored password when the browser sends back a masked URL."""
    from urllib.parse import urlsplit

    if "********" not in new:
        return new
    try:
        pw = urlsplit(old).password or ""
    except ValueError:
        pw = ""
    return new.replace("********", pw)


def dvr_url(dvr: dict, channel: int, sub: bool = False) -> str:
    from urllib.parse import quote

    path = dvr["pattern"].format(c=channel, c0=channel - 1, c2=f"{channel:02d}", s=1 if sub else 0,
                                 s1=2 if sub else 1, main_sub="sub" if sub else "main")
    auth = f"{quote(dvr['user'])}:{quote(dvr['password'])}@" if dvr["user"] else ""
    return f"rtsp://{auth}{dvr['host']}:{dvr['port']}{path}"


PATTERNS = [
    "/ch{c2}/{s}",
    "/{c0}{s}",
    "/ch{c}/{s}",
    "/cam/realmonitor?channel={c}&subtype={s}",
    "/Streaming/Channels/{c}0{s1}",
    "/h264/ch{c}/{main_sub}/av_stream",
    "/live/ch{c0}_{s}",
]
