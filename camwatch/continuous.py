"""24/7 recording: one ffmpeg per camera copies the stream (no re-encoding) into
time-stamped MP4 segments: <data>/rec/<cam_id>/<YYYY-MM-DD>/<YYYYmmdd-HHMMSS>.mp4"""
from __future__ import annotations

import logging
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path

log = logging.getLogger("camwatch.rec")


class ContinuousRecorder(threading.Thread):
    def __init__(self, cam_id: str, url: str, root: Path, segment_s: int = 300, transcode: bool = False):
        super().__init__(daemon=True, name=f"rec-{cam_id}")
        self.cam_id, self.url, self.root = cam_id, url, root / "rec" / cam_id
        self.segment_s, self.transcode = segment_s, transcode
        self.proc: subprocess.Popen | None = None
        self._stop = threading.Event()
        self.running = False
        self.last_error = ""

    def _cmd(self) -> list[str]:
        out = str(self.root / "%Y-%m-%d" / "%Y%m%d-%H%M%S.mp4")
        codec = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "25"] if self.transcode else ["-c:v", "copy"]
        src = ["-rtsp_transport", "tcp"] if self.url.startswith("rtsp") else ["-re", "-stream_loop", "-1"]
        return ["ffmpeg", "-loglevel", "error", "-nostdin", *src, "-i", self.url, "-map", "0:v:0", *codec, "-an",
                "-f", "segment", "-segment_time", str(self.segment_s), "-segment_atclocktime", "1",
                "-reset_timestamps", "1", "-strftime", "1",
                "-segment_format", "mp4",
                "-segment_format_options", "movflags=+frag_keyframe+empty_moov+default_base_moof",
                out]

    def run(self):
        backoff = 2
        while not self._stop.is_set():
            # ffmpeg's strftime doesn't create directories: make today's and tomorrow's.
            for d in (0, 86400):
                (self.root / time.strftime("%Y-%m-%d", time.localtime(time.time() + d))).mkdir(parents=True, exist_ok=True)
            t0 = time.time()
            self.proc = subprocess.Popen(self._cmd(), stderr=subprocess.PIPE, stdin=subprocess.DEVNULL)
            self.running = True
            # ffmpeg won't create the next day's folder itself, so keep it ready ahead of midnight
            n = 0
            while self.proc.poll() is None and not self._stop.is_set():
                if n % 30 == 0:
                    (self.root / time.strftime("%Y-%m-%d", time.localtime(time.time() + 3600))).mkdir(parents=True, exist_ok=True)
                n += 1
                time.sleep(2)
            self.running = False
            if self.proc.poll() is None:
                self.proc.terminate()
                try:
                    self.proc.wait(10)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
            err = (self.proc.stderr.read() or b"").decode(errors="replace").strip() if self.proc.stderr else ""
            if self._stop.is_set():
                break
            self.last_error = err[-300:]
            log.warning("%s: recorder stopped (%s), restarting in %ss", self.cam_id, self.last_error or "no error", backoff)
            time.sleep(backoff)
            backoff = min(backoff * 2, 60) if time.time() - t0 < 60 else 2

    def stop(self):
        self._stop.set()
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()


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
