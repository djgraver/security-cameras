"""One ffmpeg process per camera does all the continuous work, in C, with one connection to the DVR:

- copies the main stream into 24/7 recording segments (no re-encoding), and
- decodes only the keyframes (about one a second on most DVRs) and hands them to Python,
  scaled down, for person/vehicle detection.

Python never touches the other ~95% of frames, which is what keeps camwatch light.
"""
from __future__ import annotations

import logging
import struct
import subprocess
import threading
import time
from collections import deque
from pathlib import Path

import cv2
import numpy as np

log = logging.getLogger("camwatch.pipeline")
DETECT_WIDTH = 960


class CameraPipeline(threading.Thread):
    def __init__(self, cam_id: str, url: str, data: Path, record: bool, segment_s: int = 300,
                 transcode: bool = False, max_fps: float = 1.0):
        super().__init__(daemon=True, name=f"pipe-{cam_id}")
        self.cam_id, self.url, self.data = cam_id, url, data
        self.record, self.segment_s, self.transcode, self.max_fps = record, segment_s, transcode, max_fps
        self.rec_root = data / "rec" / cam_id
        self.keyframes_only = True
        self.proc: subprocess.Popen | None = None
        self.frame: np.ndarray | None = None
        self.frame_t = 0.0
        self.frame_id = 0
        self.cond = threading.Condition()
        self.times: deque[float] = deque(maxlen=20)
        self.last_error = ""
        self.started_at = 0.0
        self._stop = threading.Event()

    # ---------- public ----------
    @property
    def connected(self) -> bool:
        return self.frame_t > 0 and time.time() - self.frame_t < 30

    @property
    def fps(self) -> float:
        t = list(self.times)
        return round((len(t) - 1) / (t[-1] - t[0]), 2) if len(t) > 2 and t[-1] > t[0] else 0.0

    def wait_frame(self, after_id: int, timeout: float):
        with self.cond:
            self.cond.wait_for(lambda: self.frame_id != after_id or self._stop.is_set(), timeout)
            return self.frame_id, self.frame_t, self.frame

    def stop(self):
        self._stop.set()
        p = self.proc
        if p and p.poll() is None:
            p.terminate()
        with self.cond:
            self.cond.notify_all()

    # ---------- internals ----------
    def _cmd(self) -> list[str]:
        cmd = ["ffmpeg", "-loglevel", "error", "-nostdin"]
        if self.url.startswith("rtsp"):
            cmd += ["-rtsp_transport", "tcp", "-timeout", "10000000"]
        else:
            cmd += ["-re", "-stream_loop", "-1"]  # local file, for testing
        if self.keyframes_only:
            cmd += ["-skip_frame", "nokey"]  # decoder skips everything but keyframes
        cmd += ["-i", self.url]
        if self.record:
            out = str(self.rec_root / "%Y-%m-%d" / "%Y%m%d-%H%M%S.mp4")
            codec = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "25"] if self.transcode else ["-c:v", "copy"]
            cmd += ["-map", "0:v:0", *codec, "-an", "-f", "segment", "-segment_time", str(self.segment_s),
                    "-segment_atclocktime", "1", "-reset_timestamps", "1", "-strftime", "1",
                    "-segment_format", "mp4",
                    "-segment_format_options", "movflags=+frag_keyframe+empty_moov+default_base_moof", out]
        vf = f"scale={DETECT_WIDTH}:-2"
        if not self.keyframes_only:
            vf = f"fps={self.max_fps}," + vf
        cmd += ["-map", "0:v:0", "-an", "-vf", vf, "-fps_mode", "passthrough", "-c:v", "bmp", "-f", "image2pipe", "pipe:1"]
        return cmd

    def _ensure_dirs(self):
        if self.record:
            for d in (0, 3600):
                (self.rec_root / time.strftime("%Y-%m-%d", time.localtime(time.time() + d))).mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _read_exact(out, n: int) -> bytes:
        buf = bytearray()
        while len(buf) < n:
            chunk = out.read(n - len(buf))
            if not chunk:
                break
            buf += chunk
        return bytes(buf)

    def _read_frames(self, out):
        min_gap = 1.0 / max(self.max_fps, 0.1)
        while not self._stop.is_set():
            head = self._read_exact(out, 6)
            if len(head) < 6 or head[:2] != b"BM":
                return
            size = struct.unpack("<I", head[2:6])[0]
            body = self._read_exact(out, size - 6)
            if len(body) < size - 6:
                return
            now = time.time()
            self.times.append(now)
            if now - self.frame_t < min_gap * 0.9:
                continue  # more frames than detection needs: drop without decoding
            img = cv2.imdecode(np.frombuffer(head + body, np.uint8), cv2.IMREAD_COLOR)
            if img is None:
                continue
            with self.cond:
                self.frame, self.frame_t = img, now
                self.frame_id += 1
                self.cond.notify_all()

    def _drain_stderr(self, err):
        lines = deque(maxlen=5)
        for line in iter(err.readline, b""):
            lines.append(line.decode(errors="replace").strip())
            self.last_error = " | ".join(lines)[-300:]

    def run(self):
        backoff = 2
        while not self._stop.is_set():
            self._ensure_dirs()
            self.started_at = time.time()
            self.times.clear()
            self.proc = subprocess.Popen(self._cmd(), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                         stdin=subprocess.DEVNULL, bufsize=0)
            threading.Thread(target=self._drain_stderr, args=(self.proc.stderr,), daemon=True).start()
            reader = threading.Thread(target=self._read_frames, args=(self.proc.stdout,), daemon=True)
            reader.start()
            n = 0
            while not self._stop.is_set() and self.proc.poll() is None and reader.is_alive():
                time.sleep(1)
                n += 1
                if n % 60 == 0:
                    self._ensure_dirs()
                since = time.time() - max(self.frame_t, self.started_at)
                if since > 30:
                    log.warning("%s: no picture for 30 s, reconnecting", self.cam_id)
                    break
                # Some DVRs send a keyframe only every few seconds. If so, decode a few frames a second instead.
                if self.keyframes_only and time.time() - self.started_at > 40 and len(self.times) < 4:
                    log.info("%s: keyframes too rare (%d in 40 s), decoding at %s fps instead", self.cam_id, len(self.times), self.max_fps)
                    self.keyframes_only = False
                    break
            if self.proc.poll() is None:
                self.proc.terminate()
                try:
                    self.proc.wait(10)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
            if self._stop.is_set():
                break
            ran = time.time() - self.started_at
            log.warning("%s: camera process ended after %.0fs (%s), restarting in %ss", self.cam_id, ran, self.last_error or "no error", backoff)
            time.sleep(backoff)
            backoff = 2 if ran > 60 else min(backoff * 2, 60)
