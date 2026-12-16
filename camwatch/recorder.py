from __future__ import annotations

import logging
import subprocess
import threading
from pathlib import Path

import numpy as np

log = logging.getLogger("camwatch.recorder")


class ClipWriter:
    """Writes frames to an H.264 MP4 (plays on phones) by piping raw frames to ffmpeg."""

    def __init__(self, path: Path, shape, fps: float):
        h, w = shape[:2]
        self.path = path
        self.proc = subprocess.Popen(
            ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}",
             "-r", f"{fps}", "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "26",
             "-pix_fmt", "yuv420p", "-g", f"{max(1, int(fps * 2))}",
             # fragmented MP4: playable while the event is still being recorded
             "-movflags", "+frag_keyframe+empty_moov+default_base_moof", str(path)],
            stdin=subprocess.PIPE,
        )
        self.shape = shape
        self.fps = fps
        self.lock = threading.Lock()
        self.t0: float | None = None
        self.n = 0

    def write(self, t: float, frame: np.ndarray):
        """Write a frame captured at wall-clock time t. Frames are repeated or dropped so the
        clip plays back in real time even if the camera delivers frames unevenly."""
        if frame.shape != self.shape:
            return
        with self.lock:
            if not self.proc.stdin:
                return
            if self.t0 is None:
                self.t0 = t
            due = int((t - self.t0) * self.fps) + 1 - self.n
            if due <= 0:
                return
            data = frame.tobytes()
            try:
                for _ in range(min(due, int(self.fps * 5))):
                    self.proc.stdin.write(data)
                    self.n += 1
            except BrokenPipeError:
                log.error("ffmpeg pipe closed for %s", self.path)

    def close(self):
        with self.lock:
            if self.proc.stdin:
                self.proc.stdin.close()
                self.proc.stdin = None
        self.proc.wait(timeout=30)
