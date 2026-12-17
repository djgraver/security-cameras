"""Event clips are cut out of the 24/7 recording with ffmpeg stream copy: no decoding, no
re-encoding, nearly free. Pre-roll comes for free too, because the video is already on disk."""
from __future__ import annotations

import logging
import subprocess
import tempfile
import time
from pathlib import Path

from .continuous import list_segments

log = logging.getLogger("camwatch.clips")


def cut_clip(data: Path, cam_id: str, start: float, end: float, out: Path) -> bool:
    segs = []
    for day in {time.strftime("%Y-%m-%d", time.localtime(t)) for t in (start, end)}:
        segs += list_segments(data, cam_id, day)
    segs = sorted((s for s in segs if s["end"] > start and s["start"] < end), key=lambda s: s["start"])
    if not segs:
        return False
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".part.mp4")
    if len(segs) == 1:
        s = segs[0]
        cmd = ["ffmpeg", "-loglevel", "error", "-nostdin", "-y", "-ss", f"{max(0, start - s['start']):.2f}",
               "-i", str(data / s["file"]), "-t", f"{end - max(start, s['start']):.2f}"]
    else:
        lst = tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False)
        for i, s in enumerate(segs):
            lst.write(f"file '{(data / s['file']).resolve()}'\n")
            if i == 0 and start > s["start"]:
                lst.write(f"inpoint {start - s['start']:.2f}\n")
            if i == len(segs) - 1 and end < s["end"]:
                lst.write(f"outpoint {end - s['start']:.2f}\n")
        lst.close()
        cmd = ["ffmpeg", "-loglevel", "error", "-nostdin", "-y", "-f", "concat", "-safe", "0", "-i", lst.name]
    cmd += ["-map", "0:v:0", "-c", "copy", "-movflags", "+faststart", str(tmp)]
    r = subprocess.run(cmd, capture_output=True, timeout=120)
    if r.returncode != 0 or not tmp.exists() or tmp.stat().st_size < 1000:
        log.warning("clip cut failed for %s: %s", out.name, r.stderr.decode(errors="replace")[-300:])
        tmp.unlink(missing_ok=True)
        return False
    tmp.replace(out)
    return True
