from __future__ import annotations

import logging
import os
import threading
import time
from collections import deque

import cv2
import numpy as np

log = logging.getLogger("camwatch.camera")
os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp|stimeout;5000000")


class CameraReader(threading.Thread):
    """Reads an RTSP stream (or a file, looped) on its own thread, reconnecting on failure.

    Keeps the latest frame plus a short ring buffer used as clip pre-roll.
    """

    def __init__(self, name: str, url: str, buffer_s: float = 5.0, buffer_fps: float = 8.0, aspect: float = 0):
        super().__init__(daemon=True, name=f"cam-{name}")
        self.cam_name, self.url = name, url
        self.buffer_fps = buffer_fps
        # Sub streams are often 704x480 for a 16:9 camera. If set, frames are resized to this
        # width/height ratio so pictures and clips aren't squashed.
        self.aspect = aspect
        self.buffer: deque[tuple[float, np.ndarray]] = deque(maxlen=int(buffer_s * buffer_fps) + 1)
        self.latest: np.ndarray | None = None
        self.latest_t = 0.0
        self.fps = 0.0
        self.connected = False
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._listeners: list = []

    def add_listener(self, fn):
        """fn(t, frame) is called for frames at buffer_fps (used by the clip recorder)."""
        self._listeners.append(fn)

    def get(self) -> tuple[float, np.ndarray | None]:
        with self._lock:
            return self.latest_t, self.latest

    def run(self):
        is_file = not self.url.startswith(("rtsp://", "rtmp://", "http://", "https://"))
        backoff = 2
        while not self._stop.is_set():
            cap = cv2.VideoCapture(self.url, cv2.CAP_FFMPEG)
            if not cap.isOpened():
                self.connected = False
                log.warning("%s: cannot open stream, retrying in %ss", self.cam_name, backoff)
                time.sleep(backoff)
                backoff = min(backoff * 2, 60)
                continue
            log.info("%s: connected", self.cam_name)
            self.connected, backoff = True, 2
            src_fps = cap.get(cv2.CAP_PROP_FPS) or 15
            last_buf, n, t_fps = 0.0, 0, time.time()
            while not self._stop.is_set():
                ok, frame = cap.read()
                if not ok:
                    if is_file:
                        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                        continue
                    log.warning("%s: stream dropped", self.cam_name)
                    break
                now = time.time()
                if self.aspect:
                    fh, fw = frame.shape[:2]
                    want_h = int(round(fw / self.aspect / 2) * 2)
                    if abs(want_h - fh) > fh * 0.03:
                        frame = cv2.resize(frame, (fw, want_h), interpolation=cv2.INTER_LINEAR)
                with self._lock:
                    self.latest, self.latest_t = frame, now
                n += 1
                if now - t_fps >= 5:
                    self.fps, n, t_fps = n / (now - t_fps), 0, now
                if now - last_buf >= 1 / self.buffer_fps:
                    last_buf = now
                    self.buffer.append((now, frame))
                    for fn in self._listeners:
                        try:
                            fn(now, frame)
                        except Exception:  # noqa: BLE001
                            log.exception("listener failed")
                if is_file:
                    time.sleep(1 / src_fps)
            cap.release()
            self.connected = False
            time.sleep(1)

    def stop(self):
        self._stop.set()
