"""24/7 recordings on disk: <data>/rec/<cam_id>/<YYYY-MM-DD>/<YYYYmmdd-HHMMSS>.mp4
(written by each camera's pipeline, see pipeline.py)."""
from __future__ import annotations

import os
import shutil
import time
from pathlib import Path



def list_segments(root: Path, cam_id: str, day: str) -> list[dict]:
    d = root / "rec" / cam_id / day
    if not d.is_dir():
        return []
    files = sorted(f for f in d.iterdir() if f.suffix == ".mp4" and f.stat().st_size > 1024)
    out = []
    for f in files:
        try:
            start = time.mktime(time.strptime(f.stem, "%Y%m%d-%H%M%S"))
        except ValueError:
            continue
        out.append({"start": start, "end": f.stat().st_mtime, "file": f"rec/{cam_id}/{day}/{f.name}"})
    for a, b in zip(out, out[1:]):  # a segment can't end after the next one starts
        a["end"] = min(a["end"], b["start"])
    return out


def recorded_days(root: Path, cam_id: str) -> list[str]:
    d = root / "rec" / cam_id
    return sorted((p.name for p in d.iterdir() if p.is_dir() and any(p.iterdir())), reverse=True) if d.is_dir() else []


_usage_cache: dict = {}


def disk_usage(root: Path) -> dict:
    """Cached for a minute: walking weeks of recordings on every status poll is expensive."""
    hit = _usage_cache.get(root)
    if hit and time.time() - hit[0] < 60:
        return hit[1]
    out = _disk_usage(root)
    _usage_cache[root] = (time.time(), out)
    return out


def _disk_usage(root: Path) -> dict:
    rec = root / "rec"
    used = sum(f.stat().st_size for f in rec.rglob("*.mp4")) if rec.exists() else 0
    total, _, free = shutil.disk_usage(root)
    return {"recordings_bytes": used, "disk_total": total, "disk_free": free}


def enforce_retention(root: Path, keep_days: int, max_gb: float):
    rec = root / "rec"
    if not rec.exists():
        return
    cutoff = time.strftime("%Y-%m-%d", time.localtime(time.time() - keep_days * 86400))
    days = sorted(p for cam in rec.iterdir() if cam.is_dir() for p in cam.iterdir() if p.is_dir())
    for p in days:
        if p.name < cutoff:
            shutil.rmtree(p, ignore_errors=True)
    # then delete oldest files until under the size cap (keep at least today's)
    files = sorted(rec.rglob("*.mp4"), key=lambda f: f.name)
    total = sum(f.stat().st_size for f in files)
    limit = max_gb * 1024**3
    today = time.strftime("%Y%m%d")
    for f in files:
        if total <= limit or f.name.startswith(today):
            break
        total -= f.stat().st_size
        try:
            os.remove(f)
        except OSError:
            pass
