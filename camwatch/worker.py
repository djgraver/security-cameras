from __future__ import annotations

import logging
import threading
import time
from pathlib import Path

import cv2

from .camera import CameraReader
from .detector import ObjectDetector, draw
from .events import Event, EventTracker
from .recorder import ClipWriter
from .settings import SENSITIVITY, Settings
from .store import Store

log = logging.getLogger("camwatch.worker")


class CameraWorker(threading.Thread):
    """Reads one camera, runs detection, turns detections into events, records event clips."""

    def __init__(self, cam_id: str, settings: Settings, det: ObjectDetector, store: Store, on_event, data_dir: Path):
        super().__init__(daemon=True, name=f"work-{cam_id}")
        self.cam_id, self.settings, self.det, self.store, self.on_event = cam_id, settings, det, store, on_event
        self.data_dir = data_dir
        cam = settings.camera(cam_id)
        e = settings.get("events")
        self.url = cam["url"]
        # Detection, the live grid and event clips use the DVR's small sub stream when there is one:
        # decoding four 1080p streams costs far more CPU than the detector needs.
        use_sub = settings.get("detect", "stream") == "sub" and cam.get("sub_url")
        self.detect_url = cam["sub_url"] if use_sub else cam["url"]
        self.reader = CameraReader(cam_id, self.detect_url, buffer_s=e["pre_roll_s"], aspect=cam.get("aspect") or 0)
        self.main_reader: CameraReader | None = None
        self.main_used = 0.0
        self._main_lock = threading.Lock()
        if use_sub and not cam.get("aspect"):
            threading.Thread(target=self._learn_aspect, daemon=True).start()
        self.reader.add_listener(self._on_frame)
        self.tracker = EventTracker(cam_id, e["hits"], e["window"], e["end_after_s"], e["stationary_ignore_s"])
        self.writer: ClipWriter | None = None
        self.event_id: str | None = None
        self.event_dir: Path | None = None
        self.last_dets = []
        self.last_annotated = None
        self.detect_ms = 0.0
        self._stop = threading.Event()

    @property
    def cam(self) -> dict:
        return self.settings.camera(self.cam_id) or {}

    def _on_frame(self, t, frame):
        w = self.writer
        if w:
            w.write(t, frame)

    def stop(self):
        self._stop.set()
        self.reader.stop()
        if self.main_reader:
            self.main_reader.stop()

    def _learn_aspect(self):
        """Read one frame of the main stream to learn the camera's true shape."""
        import os

        os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp")
        cap = cv2.VideoCapture(self.url, cv2.CAP_FFMPEG)
        ok, frame = cap.read() if cap.isOpened() else (False, None)
        cap.release()
        if ok:
            h, w = frame.shape[:2]
            self.reader.aspect = w / h
            cam = self.settings.camera(self.cam_id)
            if cam:
                cam["aspect"] = round(w / h, 4)
                self.settings.put_camera(cam)

    def main_frame(self):
        """Full-quality frame for the full-screen live view. The main stream is only decoded
        while someone is watching it, and closed 20 s after they stop."""
        if self.detect_url == self.url:
            return self.reader.get()
        with self._main_lock:
            self.main_used = time.time()
            if self.main_reader is None:
                self.main_reader = CameraReader(self.cam_id + "-hd", self.url, buffer_s=0.5, buffer_fps=1)
                self.main_reader.start()
        t, f = self.main_reader.get()
        return (t, f) if f is not None else self.reader.get()

    def _close_idle_main(self):
        with self._main_lock:
            if self.main_reader and time.time() - self.main_used > 20:
                self.main_reader.stop()
                self.main_reader = None

    def run(self):
        self.reader.start()
        while not self._stop.is_set():
            t0 = time.time()
            self._close_idle_main()
            cam = self.cam
            d = self.settings.get("detect")
            period = 1.0 / max(0.2, float(d["analyze_fps"]))
            ft, frame = self.reader.get()
            if frame is None or t0 - ft > 5 or not cam.get("enabled", True):
                if self.tracker.current:
                    self._finish(self.tracker.flush(t0))
                time.sleep(0.5)
                continue
            sens = SENSITIVITY.get(cam.get("sensitivity", "medium"), SENSITIVITY["medium"])
            try:
                t1 = time.time()
                dets = self.det.detect(frame, cam.get("classes") or ["person"], sens["min_confidence"],
                                       sens["min_box_height"], cam.get("zone") or [])
                self.detect_ms = (time.time() - t1) * 1000
            except Exception:  # noqa: BLE001
                log.exception("detection failed on %s", self.cam_id)
                time.sleep(1)
                continue
            self.last_dets = dets
            annotated = draw(frame, dets, cam.get("zone") or [])
            self.last_annotated = annotated
            kind, ev = self.tracker.update(dets, ft)
            if kind == "start":
                self._start(ev, frame, annotated)
            elif kind == "update":
                if ev.best_frame_t == ft:
                    self._snapshot(annotated)
                self._save(ev)
                if ft - ev.start > self.settings.get("events", "max_clip_s"):
                    self._rotate_clip(ev, frame, annotated)
            elif kind == "end":
                self._finish(ev)
            time.sleep(max(0, period - (time.time() - t0)))
        if self.tracker.current:
            self._finish(self.tracker.flush(time.time()))

    def _start(self, ev, frame, annotated, fresh=True):
        day = time.strftime("%Y-%m-%d", time.localtime(ev.start))
        self.event_id = ev.id = f"{self.cam_id}-{time.strftime('%Y%m%d-%H%M%S', time.localtime(ev.start))}-{int(ev.start * 10) % 10}"
        self.event_dir = self.data_dir / "events" / day / self.cam_id
        self.event_dir.mkdir(parents=True, exist_ok=True)
        self.writer = ClipWriter(self.event_dir / f"{ev.id}.mp4", frame.shape, self.reader.buffer_fps)
        if fresh:  # pre-roll only for a fresh event, not a continuation
            for t, f in list(self.reader.buffer):
                self.writer.write(t, f)
        jpeg = self._snapshot(annotated)
        self._save(ev)
        log.info("%s: event start (%s)", self.cam_id, ev.summary)
        self.on_event("start", self.cam_id, self._row(ev), jpeg if fresh else None)

    def _rotate_clip(self, ev, frame, annotated):
        # Long events (someone working at the gate for an hour) are split into back-to-back
        # events of max_clip_s so clips stay small. Only the first one alerts.
        ev.end = time.time()
        self._finish(ev)
        nxt = Event(ev.camera, start=time.time(), labels=dict(ev.labels))
        self.tracker.current = nxt
        self._start(nxt, frame, annotated, fresh=False)

    def _snapshot(self, annotated) -> bytes:
        jpeg = cv2.imencode(".jpg", annotated, [cv2.IMWRITE_JPEG_QUALITY, 82])[1].tobytes()
        if self.event_dir and self.event_id:
            (self.event_dir / f"{self.event_id}.jpg").write_bytes(jpeg)
        return jpeg

    def _rel(self, suffix):
        return str((self.event_dir / f"{self.event_id}{suffix}").relative_to(self.data_dir))

    def _row(self, ev) -> dict:
        return dict(id=ev.id, camera=ev.camera, start=ev.start, end=ev.end, labels=ev.labels,
                    best_conf=ev.best_conf, snapshot=self._rel(".jpg"), clip=self._rel(".mp4"))

    def _save(self, ev):
        self.store.upsert(**self._row(ev))

    def _finish(self, ev):
        if ev is None:
            return
        ev.id = self.event_id or ev.id
        if self.writer:
            w, self.writer = self.writer, None
            threading.Thread(target=w.close, daemon=True).start()
        if self.event_id:
            self._save(ev)
            self.on_event("end", self.cam_id, self._row(ev), None)
        log.info("%s: event end (%s, %.0fs)", self.cam_id, ev.summary, (ev.end or ev.start) - ev.start)
        self.event_id = None
