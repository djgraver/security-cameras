"""Live view, only while someone is watching: ffmpeg decodes the stream and encodes JPEGs (in C).
Each feed stops 15 s after the last browser asked for a picture."""
from __future__ import annotations

import subprocess
import threading
import time


class LiveFeed(threading.Thread):
    def __init__(self, url: str, width: int, fps: float, quality: int):
        super().__init__(daemon=True)
        self.url, self.width, self.fps, self.quality = url, width, fps, quality
        self.jpeg: bytes | None = None
        self.jpeg_t = 0.0
        self.used = time.time()
        self.cond = threading.Condition()
        self._stop = threading.Event()
        self.proc: subprocess.Popen | None = None

    def get(self, timeout: float = 6.0) -> bytes | None:
        self.used = time.time()
        with self.cond:
            if self.jpeg is None or time.time() - self.jpeg_t > 10:
                self.cond.wait(timeout)
            return self.jpeg

    def stop(self):
        self._stop.set()
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()

    def run(self):
        src = ["-rtsp_transport", "tcp", "-timeout", "10000000"] if self.url.startswith("rtsp") else ["-re", "-stream_loop", "-1"]
        while not self._stop.is_set():
            self.proc = subprocess.Popen(
                ["ffmpeg", "-loglevel", "error", "-nostdin", "-fflags", "nobuffer", "-flags", "low_delay", *src,
                 "-i", self.url, "-an", "-vf", f"fps={self.fps},scale='min({self.width},iw)':-2",
                 "-q:v", str(self.quality), "-f", "mjpeg", "pipe:1"],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, bufsize=0)
            buf = b""
            out = self.proc.stdout
            while not self._stop.is_set():
                chunk = out.read(65536)
                if not chunk:
                    break
                buf += chunk
                while True:
                    s = buf.find(b"\xff\xd8")
                    e = buf.find(b"\xff\xd9", s + 2) if s >= 0 else -1
                    if s < 0 or e < 0:
                        break
                    with self.cond:
                        self.jpeg, self.jpeg_t = buf[s:e + 2], time.time()
                        self.cond.notify_all()
                    buf = buf[e + 2:]
                if len(buf) > 4_000_000:
                    buf = b""
            if self.proc.poll() is None:
                self.proc.terminate()
            if not self._stop.is_set():
                time.sleep(2)


class LiveFeeds:
    """Starts feeds on demand and stops idle ones."""

    def __init__(self):
        self.feeds: dict[tuple, LiveFeed] = {}
        self.lock = threading.Lock()
        threading.Thread(target=self._janitor, daemon=True).start()

    def get(self, key: tuple, url: str, width: int, fps: float, quality: int) -> bytes | None:
        with self.lock:
            f = self.feeds.get(key)
            if f is None or f.url != url or f._stop.is_set():
                if f:
                    f.stop()
                f = LiveFeed(url, width, fps, quality)
                self.feeds[key] = f
                f.start()
        return f.get()

    def active(self) -> int:
        return len(self.feeds)

    def stop_camera(self, cam_id: str):
        with self.lock:
            for k in [k for k in self.feeds if k[0] == cam_id]:
                self.feeds.pop(k).stop()

    def _janitor(self):
        while True:
            time.sleep(5)
            with self.lock:
                for k, f in list(self.feeds.items()):
                    if time.time() - f.used > 15:
                        f.stop()
                        del self.feeds[k]
